#!/usr/bin/env python3
"""Merge validated route reports into managed canonical inventory sections."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path

from _census_corrections import (
    CORRECTION_COLUMNS, LINE_NAME_PATTERN_LABELS, LINE_NAME_SOURCE_SURFACE_TYPES,
    LINE_NAME_UNRESOLVED_SURFACE,
    LINE_NAME_TASK, apply_corrections, close_range_gaps, line_name_match,
    line_name_note, load_corrections, read_correction_gaps,
)
from _collection_depth import collection_depth_report
from _agent_brief_contract import resolve_dispatch_binding
from _project_files import load_project_markdown
from _route_report import identity, load_route_report, validate_route_set_binding
from _semantic_contract import (
    CAPACITY_RANGE_BAND_RULE, CAPACITY_RANGE_REFUSALS,
    band_for_capacity_range, brand_alias_candidates, brand_identity,
    capacity_range_note, capacity_range_note_bounds, compact_identity, markdown_row,
    capacity_range_refusals, mention_provenance,
    model_sort_key, parse_band_values, span_collapsed_to_one_number,
    parse_capacity_range_detail,
    parse_markdown_cells,
)


DECISION_ID = re.compile(r"D-\d{3,}")


def _one_document(files: dict[str, str], document_id: str) -> str:
    marker = f"research-purchase:id={document_id}"
    matches = [content for content in files.values() if marker in content]
    if len(matches) != 1:
        raise ValueError(
            f"Project requires exactly one {document_id!r} note; found {len(matches)}"
        )
    return matches[0]


def _state_value(state: str, pattern: str, label: str) -> str:
    matches = re.findall(pattern, state, flags=re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"State must declare exactly one {label}; found {len(matches)}")
    return matches[0].strip()


def project_dispatch_binding(files: dict[str, str]) -> dict[str, object]:
    """Resolve the only brief identity this project's merge may consume."""
    state = _one_document(files, "state")
    decision = _one_document(files, "decision-contract")
    profile = _state_value(
        state, r"research-purchase:profile=([a-z]+)", "artifact profile"
    )
    agent_mode = _state_value(
        state, r"research-purchase:agent-mode=([a-z-]+)", "agent mode"
    )
    target = state if profile == "quick" else _one_document(files, "agent-brief")
    return resolve_dispatch_binding(decision, state, target, agent_mode, profile)


def mention_model_text(brand: str, model_text: str) -> str:
    """Drop a leading brand name from a mention so it dedupes like a model row.

    A source writes `Pinguin Campus 4`, and a census row is `Pinguin | Campus 4`.
    Kept verbatim, the two are different identities, the mention is promoted
    beside the model it names, and the next merge drops the duplicate -- which
    the drift guard then reports as a row deleted by omission.  Only the leading
    brand tokens are removed, and only when they match the row's own brand; the
    verbatim text the source wrote is preserved in the row's note.
    """
    brand_key = brand_identity(brand)
    words = model_text.split()
    accumulated = ""
    index = 0
    while index < len(words) and accumulated != brand_key:
        candidate = accumulated + compact_identity(words[index])
        if not brand_key.startswith(candidate):
            break
        accumulated = candidate
        index += 1
    if accumulated == brand_key and index < len(words):
        return " ".join(words[index:])
    return model_text


def replace_table(content: str, marker: str, header: str, rows: list[str]) -> str:
    token = f"research-purchase:section={marker}"
    start = content.find(token)
    if start < 0:
        raise ValueError(f"Managed section missing: {marker}")
    table_start = content.find("\n|", start)
    if table_start < 0:
        raise ValueError(f"Managed table missing: {marker}")
    table_start += 1
    lines = content[table_start:].splitlines(keepends=True)
    consumed = 0
    for line in lines:
        if not line.startswith("|"):
            break
        consumed += len(line)
    separator = "|" + "|".join("---" for _ in header.strip("|").split("|")) + "|"
    block = header + "\n" + separator + "\n" + ("\n".join(rows) + "\n" if rows else "")
    return content[:table_start] + block + content[table_start + consumed:]


def replace_or_insert_table(
    content: str, marker: str, header: str, rows: list[str], *,
    before_marker: str, heading: str,
) -> str:
    if f"research-purchase:section={marker}" in content:
        return replace_table(content, marker, header, rows)
    anchor = f"<!-- research-purchase:section={before_marker} -->"
    position = content.find(anchor)
    if position < 0:
        raise ValueError(f"Managed insertion anchor missing: {before_marker}")
    separator = "|" + "|".join("---" for _ in header.strip("|").split("|")) + "|"
    block = (
        f"<!-- research-purchase:section={marker} -->\n"
        f"### {heading}\n\n"
        f"{header}\n{separator}\n"
        + ("\n".join(rows) + "\n" if rows else "")
        + "\n"
    )
    return content[:position] + block + content[position:]


def existing_table_rows(content: str, marker: str) -> list[list[str]]:
    """Parse the data rows of a managed table as it stands before this merge."""
    token = f"research-purchase:section={marker}"
    start = content.find(token)
    if start < 0:
        return []
    table_start = content.find("\n|", start)
    if table_start < 0:
        return []
    rows: list[list[str]] = []
    for index, line in enumerate(content[table_start + 1 :].splitlines()):
        if not line.startswith("|"):
            break
        if index >= 2:
            rows.append(parse_markdown_cells(line))
    return rows


def census_drift(
    content: str, models: dict[str, dict[str, object]],
    brand_findings: dict[str, dict[str, object]], corrected: set[str],
) -> dict[str, object]:
    """Say what this merge changes in the census it is about to replace.

    A re-merge is a full rewrite of the canonical layer, so a row can appear or
    vanish and a status can flip without anything in the project saying so.
    That is how the third pilot lost two real rows in silence.  The corrections
    table records removals the buyer authorised; this records everything else
    the rewrite does, so no part of the change arrives unannounced.
    """
    previous_models: dict[str, str] = {}
    for cells in existing_table_rows(content, "model-coverage"):
        if len(cells) == 12:
            previous_models[identity(cells[0], cells[1], cells[2])] = cells[5]
        elif len(cells) == 11:
            previous_models[identity(cells[0], cells[1], cells[2])] = cells[4]
    previous_brands = {
        cells[0]: cells[1]
        for cells in existing_table_rows(content, "route-brand-findings")
        if len(cells) == 4
    }
    if not previous_models and not previous_brands:
        return {"previous_census_rows": 0, "first_merge": True}

    def label(key: str) -> str:
        item = models.get(key, {})
        return " ".join(
            part for part in (
                str(item.get("brand", "")), str(item.get("model", "")),
                str(item.get("generation", "")),
            ) if part
        ) or key

    current_status = {key: str(item.get("status", "")) for key, item in models.items()}
    # Identity as well as name: two rows can read the same and be different
    # rows, which is exactly the case that lost the third pilot two models.
    added = [
        {"identity": key, "model": label(key)}
        for key in sorted(set(current_status) - set(previous_models))
    ]
    removed = set(previous_models) - set(current_status)
    current_brands = {
        str(item["display"]): str(item["status"]) for item in brand_findings.values()
    }
    return {
        "previous_census_rows": len(previous_models),
        "first_merge": False,
        "models_added": added,
        "models_removed_by_correction": sorted(corrected & removed),
        "models_removed_without_a_correction": sorted(removed - corrected),
        "model_status_relabelled": [
            {"identity": key, "from": previous_models[key], "to": current_status[key]}
            for key in sorted(set(previous_models) & set(current_status))
            if previous_models[key] != current_status[key]
        ],
        "brands_added": sorted(set(current_brands) - set(previous_brands)),
        "brands_no_longer_listed": sorted(set(previous_brands) - set(current_brands)),
        "brand_status_relabelled": [
            {"brand": name, "from": previous_brands[name], "to": current_brands[name]}
            for name in sorted(set(previous_brands) & set(current_brands))
            if previous_brands[name] != current_brands[name]
        ],
    }


#: The census columns a collector writes a quoted value into, and the column
#: whose single number would be their reading of it.
SPAN_QUOTE_COLUMNS = ("note", "hard_results")


def collection_span_errors(
    models: Iterable[Mapping[str, object]]
) -> list[dict[str, object]]:
    """Rows whose own quoted wording gives a span and whose value gives one number.

    A11's third rule, named out loud.  `Pinguin Tornado 4 Duralu` is recorded
    `5 osob` where the maker writes `4-5`: the collector saw a span and wrote a
    reading instead of the quote, and the range was gone before any classifier
    could see it -- which is why A10 taught the classifier to read a range that
    the census no longer held.

    **What this can and cannot reach.** It compares what a row *quotes* with what
    the same row *carries*, so it fires wherever the quote survived collection.
    Where the span was thrown away at collection there is nothing left to
    compare, and no check below the collector can recover it; that hole is the
    reason rule 1 -- the field carries what the source wrote -- is a rule about
    collecting rather than a check about merging.
    """
    errors: list[dict[str, object]] = []
    for item in models:
        for column in SPAN_QUOTE_COLUMNS:
            quoted = str(item.get(column, "") or "")
            for carried in ("hard_results", "boundary_evidence"):
                if carried == column:
                    continue
                value = str(item.get(carried, "") or "")
                if not value or not span_collapsed_to_one_number(quoted, value):
                    continue
                errors.append({
                    "brand": str(item.get("brand", "")),
                    "model": str(item.get("model", "")),
                    "quoted_in": column,
                    "quoted": quoted,
                    "carried_in": carried,
                    "carried": value,
                })
    return errors


def sync_target_band(
    content: str, target_counts: dict[str, int], accessible: set[str],
    previously_target: set[str],
) -> tuple[str, int, list[str]]:
    """Recount recorded target-band rows, and open a row for a catalogue that has none.

    Only `Recorded` is recomputed, and only where the number actually changed,
    so a merge that changes nothing writes nothing.  A catalogue that gains its
    first target model gets a row with the count filled and `Expected`,
    `Terminal`, `Basis ID` and `Reason` left blank.

    A catalogue whose target band this run emptied gets a row too, with
    `Recorded` at zero.  Without it the catalogue simply drops out of the set
    the freeze gate requires rows for, so removing the last target row from a
    catalogue with no row yet would clear the gate's complaint instead of
    answering it -- the cheapest way to turn a red gate green would be to delete
    the inconvenient row.  With the row opened, the gate stays red and names the
    catalogue until someone states whether that band was walked to its end.

    **What this cannot do.** It cannot say whether the target facet was walked
    to its end.  Terminality is an observation of the census agent's own walk,
    not something the merged rows contain, so the added row is deliberately
    incomplete and the freeze gate reports it as incomplete until the agent
    fills it in.  The count is the part the writer knows; the walk is not.
    """
    token = "research-purchase:section=target-band-coverage"
    start = content.find(token)
    if start < 0:
        return content, 0, []
    table_start = content.find("\n|", start)
    if table_start < 0:
        return content, 0, []
    table_start += 1
    lines = content[table_start:].splitlines(keepends=True)
    rewritten: list[str] = []
    consumed = 0
    changed = 0
    seen: set[str] = set()
    for index, line in enumerate(lines):
        if not line.startswith("|"):
            break
        consumed += len(line)
        cells = parse_markdown_cells(line.rstrip("\n"))
        if index < 2 or len(cells) != 7:
            rewritten.append(line)
            continue
        seen.add(cells[0])
        recorded = str(target_counts.get(cells[0], 0))
        if cells[3] == recorded:
            rewritten.append(line)
            continue
        cells[3] = recorded
        rewritten.append(markdown_row(cells) + "\n")
        changed += 1
    opened = sorted(
        catalogue_id
        for catalogue_id in set(target_counts) | previously_target
        if (target_counts.get(catalogue_id, 0) > 0 or catalogue_id in previously_target)
        and catalogue_id in accessible and catalogue_id not in seen
    )
    for catalogue_id in opened:
        rewritten.append(
            markdown_row((
                catalogue_id, "target", "", str(target_counts.get(catalogue_id, 0)), "", "", "",
            ))
            + "\n"
        )
    return (
        content[:table_start] + "".join(rewritten) + content[table_start + consumed:],
        changed,
        opened,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--report", action="append", required=True)
    parser.add_argument(
        "--check-binding-only",
        action="store_true",
        help="validate report Brief IDs and minimum route lanes without writing",
    )
    parser.add_argument(
        "--corrections",
        help=(
            "JSON file of buyer-authorised census resolutions; every resolution "
            "carries positive evidence and the decision that authorises it"
        ),
    )
    parser.add_argument(
        "--accept-dropped-rows",
        help=(
            "D-### authorising rows the previous census held and this merge's "
            "inputs no longer carry; each becomes a recorded route gap"
        ),
    )
    args = parser.parse_args()
    try:
        _, files = load_project_markdown(args.project)
        inventory_names = [name for name, content in files.items() if "research-purchase:id=inventory" in content]
        if len(inventory_names) != 1:
            raise ValueError("Project requires exactly one canonical inventory")
        inventory_path = Path(args.project).resolve() / inventory_names[0]
        loaded = [load_route_report(Path(path).resolve()) for path in args.report]
        payloads = [item[0] for item in loaded]
        input_digests = sorted(item[1] for item in loaded)
        binding = project_dispatch_binding(files)
        binding_report = validate_route_set_binding(payloads, binding)
        if args.check_binding_only:
            print(json.dumps(binding_report, ensure_ascii=False, indent=2))
            return 0 if binding_report["valid"] else 1
        if not binding_report["valid"]:
            raise ValueError(
                "route-report-binding-invalid:" + ",".join(binding_report["issues"])
            )
        surfaces: dict[str, dict[str, object]] = {}
        models: dict[str, dict[str, object]] = {}
        model_routes: dict[str, set[str]] = defaultdict(set)
        conflicts: list[dict[str, str]] = []
        brand_findings: dict[str, dict[str, object]] = {}
        run_data: dict[str, tuple[object, ...]] = {}
        gap_rows: list[str] = []
        unnamed_segments: dict[str, dict[str, object]] = {}
        segment_routes: dict[str, set[str]] = defaultdict(set)
        for payload in sorted(payloads, key=lambda item: str(item["route_id"])):
            route_id = str(payload["route_id"])
            digest = next(item[1] for item in loaded if item[0] is payload)
            metrics = payload["metrics"]
            run_data[route_id] = (
                route_id, payload["brief_id"], ",".join(payload["lane_ids"]),
                metrics["surfaces"], len(payload["brands"]), metrics["unique_models"],
                metrics["pages_partitions"], metrics["duplicates"], metrics["elapsed_minutes"],
                metrics["token_usage"], metrics["stop_reason"],
                (
                    "none-found" if payload["unnamed_volume_declaration"] == "none-found"
                    else f"recorded:{len(payload['unnamed_segments'])}"
                ),
                digest,
            )
            for segment in payload["unnamed_segments"]:
                segment_id = str(segment["segment_id"])
                segment_routes[segment_id].add(route_id)
                if segment_id in unnamed_segments and unnamed_segments[segment_id] != segment:
                    conflicts.append({"identity": segment_id, "field": "unnamed-segment", "routes": route_id})
                else:
                    unnamed_segments[segment_id] = segment
            for brand in payload["brands"]:
                name = str(brand["brand"])
                brand_key = brand_identity(name)
                existing = brand_findings.setdefault(
                    brand_key,
                    {
                        "display": name, "status": str(brand["status"]),
                        "routes": set(), "sources": set(), "spellings": set(),
                        "spelling_routes": defaultdict(set),
                    },
                )
                if existing["status"] != str(brand["status"]):
                    conflicts.append({"identity": name, "field": "brand-status", "routes": route_id})
                existing["routes"].add(route_id)
                existing["sources"].update(map(str, brand["source_ids"]))
                existing["spellings"].add(name)
                existing["spelling_routes"][name].add(route_id)
            for gap in payload["gaps"]:
                gap_rows.append(markdown_row((gap["gap_id"], route_id, gap["scope"], gap["reason"], gap["basis_id"])))
            for conflict in payload["conflicts"]:
                conflicts.append(
                    {"identity": str(conflict["identity"]), "field": str(conflict["field"]), "routes": route_id, "values": json.dumps(conflict["values"], ensure_ascii=False, sort_keys=True)}
                )
            for surface in payload["surfaces"]:
                surface_id = str(surface["catalogue_id"])
                if surface_id in surfaces and surfaces[surface_id] != surface:
                    conflicts.append({"identity": surface_id, "field": "surface", "routes": route_id})
                else:
                    surfaces[surface_id] = surface
            for model in payload["models"]:
                key = identity(str(model["brand"]), str(model["model"]), str(model["generation"]))
                model_routes[key].add(route_id)
                if key in models and models[key] != model:
                    conflicts.append({"identity": key, "field": "model-record", "routes": ",".join(sorted(model_routes[key]))})
                    continue
                models[key] = model
        # A name a route read in a source becomes a census row.  `Pinguin Campus 4`
        # -- the tent the third pilot's buyer finally chose -- was quoted in a
        # source route A read and never became a candidate, because the contract
        # had nowhere to put a name that was not enumerated.  It is promoted as a
        # lead, never as a finding: `unchecked`, band `unknown`, fit
        # `boundary-unclear`, and a catalogue cell in the `MEN-` namespace no
        # catalogue surface can occupy, so no per-catalogue count and no brand
        # claim can ever pick it up.  This pass runs after every model row from
        # every route is in hand, so a mention that matches something another
        # route enumerated is dropped rather than doubling it.
        # A mention carries no generation -- a source writes a name, not a
        # catalogue field -- so it is deduplicated on the generation-insensitive
        # base identity every enumerated row also has.  Keying on the full
        # identity made every enumerated row that carries a generation invisible
        # to the check, and 38 distinct generations exist in the third pilot's
        # census: `Pinguin Campus 4 Duralu` and `Tramp Grot 3` were both promoted
        # beside their own enumerated twins, and every later merge dropped the
        # duplicate again, which the drift guard then read as a deletion.
        enumerated_base_identities: dict[str, str] = {}
        for enumerated_key, enumerated in models.items():
            enumerated_brand = str(enumerated["brand"])
            enumerated_model = str(enumerated["model"])
            enumerated_generation = str(enumerated.get("generation", "")).strip()
            enumerated_base_identities.setdefault(
                identity(enumerated_brand, enumerated_model, ""), enumerated_key
            )
            if enumerated_generation:
                # The source writes the generation into the name it prints:
                # `Pinguin Campus 4 Duralu` is one string for a row whose model
                # is `Campus 4` and whose generation is `Duralu`.
                enumerated_base_identities.setdefault(
                    identity(
                        enumerated_brand,
                        f"{enumerated_model} {enumerated_generation}",
                        "",
                    ),
                    enumerated_key,
                )
        mentions_recorded: dict[str, int] = defaultdict(int)
        mentions_promoted: dict[str, int] = defaultdict(int)
        mentions_already_enumerated = 0
        mentions_already_mentioned = 0
        promoted_mentions: dict[str, dict[str, object]] = {}
        for payload in sorted(payloads, key=lambda item: str(item["route_id"])):
            route_id = str(payload["route_id"])
            for mention in payload["mentioned_models"]:
                mentions_recorded[route_id] += 1
                brand = str(mention["brand"]).strip()
                verbatim = str(mention["model_text"]).strip()
                model_text = mention_model_text(brand, verbatim)
                key = identity(brand, model_text, "")
                if key in enumerated_base_identities:
                    mentions_already_enumerated += 1
                    continue
                if key in promoted_mentions:
                    mentions_already_mentioned += 1
                    model_routes[key].add(route_id)
                    continue
                context = str(mention["context"]).strip()
                source = str(mention["source"]).strip()
                promoted_mentions[key] = {
                    "brand": brand, "model": model_text, "generation": "",
                    "catalogue_id": mention_provenance(route_id),
                    "category_fit": "boundary-unclear",
                    "category_fit_reason": (
                        "named in a source this route read; not enumerated on any "
                        "catalogue surface"
                    ),
                    "status": "unchecked", "census_band": "unknown",
                    "hard_results": "", "boundary_evidence": "",
                    "source": source, "checked": str(mention["checked"]).strip(),
                    "note": (
                        f"Mentioned, not enumerated: {context}"
                        + (f" (as written: {verbatim})" if verbatim != model_text else "")
                    ),
                }
                models[key] = promoted_mentions[key]
                model_routes[key].add(route_id)
                mentions_promoted[route_id] += 1

        # A title that collapses several products into one string is not a
        # canonical model name.  The row is flagged and the enumeration task is
        # raised beside it -- and, since the owner's decision of 2026-08-20, the
        # row **keeps its status, its band and its candidacy**.  A regular
        # expression may not remove a real product from the candidate list;
        # recall beats tidiness.  Every row is scanned, whatever surface it came
        # from: makers print line titles too -- `Coleman Instant Camping Tent
        # (4/6/8/10 Person)` is Coleman's own -- and a flag that removes nothing
        # cannot be worth withholding.  The surfaces actually scanned are
        # counted and printed beside the flagged rows.
        line_name_rows: list[dict[str, str]] = []
        line_name_surfaces_scanned: Counter[str] = Counter()
        for key in sorted(models):
            item = models[key]
            surface = surfaces.get(str(item.get("catalogue_id", "")), {})
            surface_type = str(surface.get("surface_type", "")) or LINE_NAME_UNRESOLVED_SURFACE
            line_name_surfaces_scanned[surface_type] += 1
            label = line_name_match(item.get("model", ""))
            if not label:
                continue
            marked = dict(item)
            display = " ".join(
                part for part in (str(marked.get("brand", "")), str(marked.get("model", ""))) if part
            )
            note = str(marked.get("note", "")).strip()
            mark = line_name_note(label)
            marked["note"] = f"{note}; {mark}" if note else mark
            models[key] = marked
            line_name_rows.append({
                "identity": key, "model": display, "pattern": label,
                "status_kept": str(marked.get("status", "")),
                "routes": ",".join(sorted(model_routes.get(key, set()))) or "none",
            })

        for index, record in enumerate(line_name_rows, 1):
            gap_rows.append(
                markdown_row((
                    f"GAP-LINE-{index:03d}", record["routes"],
                    f"{record['model']} \u2014 marketplace title that may name a product line",
                    (
                        f"the name matches the size-collapsing pattern `{record['pattern']}`; "
                        f"the row stays a candidate and carries the flag; {LINE_NAME_TASK}"
                    ),
                    "none",
                ))
            )

        previously_target = {
            str(item["catalogue_id"]) for item in models.values()
            if str(item["census_band"]) == "target"
        }
        correction_records: list[dict[str, str]] = []
        correction_gaps: list[dict[str, str]] = []
        corrections_applied = 0
        brands_downgraded: list[str] = []
        removed_identities: list[str] = []
        if args.corrections:
            corrections_payload, corrections_digest = load_corrections(
                Path(args.corrections).resolve()
            )
            decision_log = next(
                (c for c in files.values() if "research-purchase:id=decision-log" in c), ""
            )
            applied = apply_corrections(
                corrections_payload,
                models=models,
                model_routes=model_routes,
                brand_findings=brand_findings,
                catalogue_ids=set(surfaces),
                decision_log=decision_log,
            )
            if not applied["valid"]:
                raise ValueError(",".join(applied["issues"]))
            models = applied["models"]
            model_routes = defaultdict(set, applied["model_routes"])
            correction_records = applied["correction_rows"]
            correction_gaps = applied["gap_rows"]
            brands_downgraded = applied["brands_downgraded"]
            removed_identities = applied["removed"]
            corrections_applied = len(correction_records)
            input_digests = sorted(input_digests + [corrections_digest])
        for gap in correction_gaps:
            gap_rows.append(
                markdown_row((
                    gap["gap_id"], gap["route"], gap["scope"], gap["reason"], gap["basis_id"],
                ))
            )
        content = inventory_path.read_text(encoding="utf-8")

        # A capacity written as a range is not one number.  The third pilot read
        # `4-5` as five, banded `Pinguin Tornado 4 Duralu` adjacent-upper and
        # narrowed it out.  Here the range decides the band -- by its lower
        # bound, or by the nearer band its span reaches -- and the row carries a
        # visible marker saying the capacity is a range, so a reband is never
        # silent and a reader can see what the maker actually wrote.
        band_values = {
            cells[0].strip(): parse_band_values(cells[1])
            for cells in existing_table_rows(content, "capacity-bands")
            if len(cells) == 5 and cells[0].strip()
        }
        capacity_range_rows: list[dict[str, object]] = []
        capacity_rebanded: list[dict[str, str]] = []
        # R3-4: a note whose number pair is a link in a longer dash chain, or
        # which states two ranges, or whose pair descends, states no capacity
        # range this rule can read.  Reported, never resolved by taking the first
        # pair: `4-6-8 person` gave (6, 8) and `4-2 person` gave the target band.
        capacity_range_refused: list[dict[str, object]] = []
        if band_values:
            for key in sorted(models):
                item = models[key]
                note = str(item.get("note", "")).strip()
                statement = " ".join(
                    part for part in (note, str(item.get("category_fit_reason", "")).strip()) if part
                )
                reading = parse_capacity_range_detail(statement)
                display_early = " ".join(
                    part for part in (str(item.get("brand", "")), str(item.get("model", "")),
                                      str(item.get("generation", ""))) if part
                )
                refusals = capacity_range_refusals(statement)
                if refusals:
                    capacity_range_refused.append({
                        "model": display_early,
                        "reasons": refusals,
                        "candidates": [list(pair) for pair in reading["candidates"]],
                        "statement": statement,
                    })
                bounds = reading["range"]
                if not bounds:
                    continue
                low, high = bounds
                decision = band_for_capacity_range(low, high, band_values)
                display = " ".join(
                    part for part in (str(item.get("brand", "")), str(item.get("model", "")),
                                      str(item.get("generation", ""))) if part
                )
                previous = str(item.get("census_band", ""))
                marked = dict(item)
                if capacity_range_note_bounds(note) != (low, high):
                    mark = capacity_range_note(low, high, decision["band"])
                    marked["note"] = f"{note}; {mark}" if note else mark
                marked["census_band"] = decision["band"]
                models[key] = marked
                capacity_range_rows.append({
                    "model": display, "low": low, "high": high,
                    "band": decision["band"],
                    "lower_bound_band": decision["lower_bound_band"],
                })
                if previous != decision["band"]:
                    capacity_rebanded.append({
                        "model": display, "from": previous, "to": decision["band"],
                        "capacity": f"{low}\u2013{high}",
                    })
        drift = census_drift(content, models, brand_findings, set(removed_identities))
        dropped = list(drift.get("models_removed_without_a_correction", []))
        declared = str(args.accept_dropped_rows or "").strip()
        if dropped and not declared:
            # A row the previous census held and this merge's inputs do not is a
            # deletion by omission: no correction, no evidence, no trace.  Print
            # it once and exit 0 and it is announced to nobody who was not
            # watching the console.  The merge refuses instead, and a declared
            # drop leaves a gap row where the buyer reads.
            raise ValueError(
                "census-rows-dropped-without-declaration: "
                + ",".join(dropped)
                + " — these rows are in the census this merge replaces and in none of its "
                "inputs. Re-run with --accept-dropped-rows D-### once the buyer has "
                "recorded why, or restore the route report that carried them"
            )
        if dropped:
            if not DECISION_ID.fullmatch(declared):
                raise ValueError(
                    "census-dropped-rows-declaration-invalid: --accept-dropped-rows needs "
                    "the user decision that authorises the drop, as D-###"
                )
            decision_log = next(
                (c for c in files.values() if "research-purchase:id=decision-log" in c), ""
            )
            if not re.search(rf"^###\s+{re.escape(declared)}\b", decision_log, re.MULTILINE):
                raise ValueError(
                    f"census-dropped-rows-decision-not-in-log: {declared} is not recorded "
                    "in the decision log"
                )
            for index, key in enumerate(dropped, 1):
                gap_rows.append(
                    markdown_row((
                        f"GAP-DROP-{index:03d}", "none",
                        f"{key} — held by the previous census, absent from this merge's inputs",
                        "declared by the buyer; the route report that carried this row no "
                        "longer does, so the row is unenumerated rather than resolved",
                        declared,
                    ))
                )
        run_rows = [
            markdown_row(
                run_data[route_id]
                + (mentions_recorded.get(route_id, 0), mentions_promoted.get(route_id, 0))
            )
            for route_id in sorted(run_data)
        ]
        surface_rows = [
            markdown_row(item[key] for key in (
                "catalogue_id", "brand", "market", "surface_type", "source", "date", "access",
                "claim", "access_reason", "alternative_scope",
            ))
            for item in sorted(surfaces.values(), key=lambda row: str(row["catalogue_id"]))
        ]
        def merged_note(item: dict[str, object]) -> str:
            reason = str(item.get("category_fit_reason", "")).strip()
            note = str(item.get("note", "")).strip()
            # A repaired report copies the reason out of the note, so the two are
            # often the same sentence.  Printing it twice reads as two findings.
            parts = ([f"Category fit: {reason}"] if reason else []) + (
                [note] if note and note != reason else []
            )
            return "; ".join(parts)

        model_rows = [
            markdown_row((
                item["brand"], item["model"], item["generation"], item["catalogue_id"],
                item["category_fit"], item["status"], item["census_band"], item["hard_results"],
                item["boundary_evidence"], item["source"], item["checked"], merged_note(item),
            ))
            for item in sorted(models.values(), key=model_sort_key)
        ]
        content = replace_table(
            content, "model-catalogue-surfaces",
            "| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |",
            surface_rows,
        )
        content = replace_table(
            content, "model-coverage",
            "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |",
            model_rows,
        )
        route_ids = sorted(str(item["route_id"]) for item in payloads)
        route_only = {
            route_id: sorted(
                f"{models[key]['brand']} {models[key]['model']}" for key, routes in model_routes.items()
                if routes == {route_id}
            )
            for route_id in route_ids
        }
        brand_rows = [
            markdown_row((item["display"], item["status"], ",".join(sorted(item["routes"])), ",".join(sorted(item["sources"]))))
            for _, item in sorted(brand_findings.items())
        ]
        alias_rows: list[str] = []
        for _, item in sorted(brand_findings.items()):
            spellings = sorted(item["spellings"])
            if len(spellings) > 1:
                alias_rows.append(
                    markdown_row((
                        "exact-normalized", item["display"], "; ".join(spellings),
                        ",".join(sorted(item["routes"])), "auto-merged",
                    ))
                )
        display_to_item = {str(item["display"]): item for item in brand_findings.values()}
        for left, right in brand_alias_candidates(display_to_item):
            routes = set(display_to_item[left]["routes"]) | set(display_to_item[right]["routes"])
            alias_rows.append(
                markdown_row((
                    "candidate", "none", f"{left}; {right}",
                    ",".join(sorted(routes)), "needs-review",
                ))
            )
        conflict_rows = [
            markdown_row((f"CF-MERGE-{index:03d}", item.get("routes", ""), item["identity"], item["field"], item.get("values", "different route records")))
            for index, item in enumerate(conflicts, 1)
        ]
        reconciliation_rows = [
            markdown_row((route_id, ", ".join(items) if items else "none"))
            for route_id, items in sorted(route_only.items())
        ]
        segment_rows = [
            markdown_row((
                segment_id,
                ",".join(sorted(segment_routes[segment_id])),
                str(item["market"]),
                str(item["estimated_size"]),
                str(item["reason"]),
                str(item["basis_id"]),
            ))
            for segment_id, item in sorted(unnamed_segments.items())
        ]
        content = replace_table(content, "route-report-runs", "| Route | Brief | Lanes | Surfaces | Brands | Models | Pages/partitions | Duplicates | Elapsed minutes | Token usage | Stop reason | Unnamed volume | Input digest | Mentions recorded | Mentions promoted |", run_rows)
        content = replace_table(content, "route-brand-findings", "| Brand | Status | Route IDs | Source IDs |", brand_rows)
        content = replace_or_insert_table(
            content, "route-brand-alias-review",
            "| Kind | Canonical brand | Observed spellings | Route IDs | Status |",
            alias_rows, before_marker="route-report-gaps",
            heading="Route brand alias review",
        )
        correction_rows = [
            markdown_row(record[column] for column in CORRECTION_COLUMNS)
            for record in correction_records
        ]
        if correction_rows or "research-purchase:section=census-corrections" in content:
            content = replace_or_insert_table(
                content, "census-corrections",
                "| " + " | ".join(CORRECTION_COLUMNS) + " |",
                correction_rows, before_marker="route-report-gaps",
                heading="Census corrections",
            )
        range_gap_closure = close_range_gaps(
            read_correction_gaps(correction_gaps, correction_records), list(models.values())
        )
        range_gaps_open = [
            {
                "gap_id": item["gap_id"], "brand": item["brand"], "family": item["family"],
                "decision_id": item["decision_id"],
                "reason": item.get("reason", ""),
                "rejected_candidates": item.get("rejected", []),
                # R3-7 again, where a reader of the open list will meet it: an
                # indeterminate gap is not an ordinary "go and find the family".
                "indeterminate": bool(item.get("indeterminate")),
                # R3-9, per gap.
                "candidate_rows_scanned": item.get("rows_scanned", 0),
                "candidate_rows_examined": item.get("rows_examined", 0),
                # R4-6/R5: the unaccepted brand spellings this gap's closure
                # scanned, and how many rows under them carry the family's
                # tokens.  Neither closes the gap; both say what to confirm.
                "alias_brands_scanned": item.get("alias_brands_scanned", []),
                "alias_candidate_rows": item.get("alias_candidate_rows", 0),
            }
            for item in range_gap_closure["open"]
        ]
        range_gaps_closed = [
            {
                "gap_id": item["gap_id"], "brand": item["brand"], "family": item["family"],
                "closed_by": item["members"],
            }
            for item in range_gap_closure["closed"]
        ]
        content = replace_table(content, "route-report-gaps", "| Gap ID | Route | Scope | Reason | Basis ID |", gap_rows)
        content = replace_table(content, "route-report-conflicts", "| Conflict ID | Routes | Identity | Field | Values |", conflict_rows)
        content = replace_table(content, "route-reconciliation", "| Route | Models found only by this route |", reconciliation_rows)
        content = replace_table(content, "unnamed-segments", "| Segment ID | Route IDs | Market | Estimated size | Why not enumerated | Basis ID |", segment_rows)
        target_counts: dict[str, int] = defaultdict(int)
        for item in models.values():
            if str(item["census_band"]) == "target":
                target_counts[str(item["catalogue_id"])] += 1
        # Every merge, not only a corrected one.  A re-merge that recovers a row
        # a previous identity rule dropped changes the target band just as surely
        # as a correction does, and the ordinary recovery path -- repair the
        # reports, merge again, no corrections -- was the one left with a stale
        # table and a gate complaining about a row the run could have opened.
        content, target_band_updates, target_band_opened = sync_target_band(
            content, dict(target_counts),
            {
                str(item["catalogue_id"]) for item in surfaces.values()
                if str(item["access"]) == "accessible"
            },
            previously_target,
        )
        # Read from the depth table as it stands *before* this merge rewrites
        # the note: the attestation is the census agent's own observation and
        # nothing here produces it.  The rule itself lives in
        # `_collection_depth`, so this run and the buyer's table apply one rule
        # -- R7 moved these findings onto the page and a second copy of the
        # comparison would be a second answer.
        # A11: a row that quotes a span and carries one number is a collection
        # error, and it is named rather than counted.
        span_errors = collection_span_errors(models.values())
        depth = collection_depth_report(
            surfaces.values(),
            [str(item["catalogue_id"]) for item in models.values()],
            brand_findings.values(),
            [
                {
                    "catalogue_id": cells[0].strip(),
                    "attested": cells[2].strip().casefold() == "yes",
                    "trace": cells[1].strip(),
                }
                for cells in existing_table_rows(content, "catalogue-depth-evidence")
                if len(cells) == 6
            ],
        )
        producer_header = "| Tool | Run ID | Input digests | Managed digest | Date |"
        managed_digest = hashlib.sha256(("\n".join(surface_rows + model_rows + run_rows + brand_rows + alias_rows + correction_rows + gap_rows + conflict_rows + reconciliation_rows + segment_rows)).encode()).hexdigest()
        run_id = hashlib.sha256("\n".join(input_digests).encode()).hexdigest()[:12]
        producer_row = markdown_row(("merge_route_reports.py", f"RUN-{run_id}", ",".join(input_digests), managed_digest, max(str(item["surfaces"][0]["date"]) for item in payloads)))
        content = replace_table(content, "canonical-producer", producer_header, [producer_row])
        inventory_path.write_text(content, encoding="utf-8")
        output = {
            "valid": True, "unique_models": len(models), "route_only": route_only,
            "conflicts": len(conflicts), "brand_alias_rows": len(alias_rows),
            "producer_run_id": f"RUN-{run_id}",
            "route_report_binding": binding_report["details"],
            "corrections_applied": corrections_applied,
            "rows_removed": len(removed_identities),
            "correction_gaps": [gap["gap_id"] for gap in correction_gaps],
            # A `range` correction deletes a family and promises its members
            # will be recovered.  The merge reads its own gaps back against the
            # census it just wrote and says which promises this run kept, so an
            # open one is visible where the removal happened rather than only at
            # the freeze gate.
            "range_gaps_closed": range_gaps_closed,
            "range_gaps_open": range_gaps_open,
            # R3-9: two numbers.  `examined` counts rows that already carried the
            # family's distinctive tokens, so on its own it cannot tell a census
            # with nothing of that brand in it from a token filter that is too
            # narrow -- and "no row carries the family's distinctive tokens" is
            # what all of the third pilot's open gaps say.
            "range_gap_candidate_rows_scanned": range_gap_closure["candidate_rows_scanned"],
            "range_gap_candidate_rows_examined": range_gap_closure["candidate_rows_examined"],
            "range_gap_candidate_rows_rejected": range_gap_closure["candidate_rows_rejected"],
            "range_gap_rejected_candidates": range_gap_closure["rejected_candidates"],
            # R3-7: a family whose name carries no distinctive token cannot be
            # decided by this rule at all, and said so only inside the function.
            "range_gaps_indeterminate": range_gap_closure["indeterminate_gaps"],
            # R3-6: the brand spellings closure had to hop to find candidates.
            # R4-6: hopping one leaves the gap open, so these are spellings a
            # reader has to confirm rather than closures already made.
            "range_gap_alias_brands_used": range_gap_closure["alias_brands_used"],
            "brands_no_longer_reporting_models": brands_downgraded,
            # R6-4/5/6: what this census records about how far its own
            # collection went. Reported beside the population each was drawn
            # from, so a run that finds nothing says so.
            **depth,
            "collection_span_errors": span_errors,
            "collection_span_rows_scanned": len(models),
            "target_band_rows_recounted": target_band_updates,
            "target_band_rows_opened": target_band_opened,
            "dropped_rows_declared": dropped if dropped else [],
            "target_band_models": sum(target_counts.values()),
            "mentioned_models_recorded": sum(mentions_recorded.values()),
            "mentioned_models_promoted": sum(mentions_promoted.values()),
            "mentioned_models_dropped_as_already_enumerated": mentions_already_enumerated,
            "mentioned_models_dropped_as_already_mentioned": mentions_already_mentioned,
            "mentioned_models_by_route": {
                route_id: {
                    "recorded": mentions_recorded.get(route_id, 0),
                    "promoted": mentions_promoted.get(route_id, 0),
                }
                for route_id in sorted(run_data)
            },
            # Printed, not hidden: the reader sees which rule fired on what, on
            # which surfaces the detector ran, and that the row was kept.
            "line_name_patterns_applied": list(LINE_NAME_PATTERN_LABELS),
            "line_name_source_surface_types": list(LINE_NAME_SOURCE_SURFACE_TYPES),
            "line_name_rows_scanned_by_surface_type": dict(
                sorted(line_name_surfaces_scanned.items())
            ),
            "line_name_rows": line_name_rows,
            # A range capacity decides its own band, and every reband is named.
            # A census that quietly changes bands is a census nobody can audit.
            "capacity_range_rule": CAPACITY_RANGE_BAND_RULE,
            "capacity_range_rows": capacity_range_rows,
            "capacity_range_rows_rebanded": capacity_rebanded,
            # R3-4: both refusals, by name and by row.
            "capacity_range_refused": capacity_range_refused,
            "capacity_range_refusal_reasons": list(CAPACITY_RANGE_REFUSALS),
            "census_drift": drift,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
