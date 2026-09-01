"""Schema and application rules for buyer-authorised census corrections.

`merge_route_reports.py` is the only sanctioned writer of the canonical census
layer, and until now it consumed route reports and nothing else.  A buyer who
authorised a correction -- "this row is a range, not a product", "these two rows
are one tent in two colours" -- had no input that expressed it.  The only ways
through were hand-editing the inventory, which breaks the producer seal, or
rewriting a route report, which falsifies evidence.  The workflow permitted the
act; no tool performed it.  This module is that missing input, in the same shape
as `_route_report.py`: a closed schema, validated before anything is written,
applied by the sanctioned writer while it rebuilds and re-seals.

Only positive evidence may remove a row.  Every removing kind names a source
that shows what the row actually is -- a manufacturer page listing the family's
capacities, two product pages with identical specifications.  There is no kind
that removes a row for not being found, and there never may be: an agent that
searched and failed produces a gap, never a deletion.  Two "does not exist"
verdicts were produced against the third pilot by a fact-collecting agent and
both were wrong -- Browning Camping Spartan 4 has a live manufacturer page at
browningcamping.com/spartan-4.html, and Husky Baren 4 Classic is sold by
Sportisimo across CZ and SK.  A rule that deleted on failure to find would have
removed two real tents from the census and nobody would have seen them go.
`unconfirmed` is where a failed search lands: it marks the row and leaves it
standing.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from _semantic_contract import (
        CATALOGUE_SURFACE_TYPES, GENERIC_NAME_TOKENS, VERSION_SUFFIXES,
        brand_alias_candidates, brand_identity, brand_tokens,
        is_mention_provenance, model_identity,
    )
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    from ._semantic_contract import (
        CATALOGUE_SURFACE_TYPES, GENERIC_NAME_TOKENS, VERSION_SUFFIXES,
        brand_alias_candidates, brand_identity, brand_tokens,
        is_mention_provenance, model_identity,
    )


REQUIRED = {"schema_version", "corrections_id", "resolutions"}
RESOLUTION_REQUIRED = {
    "resolution_id", "kind", "brand", "model", "generation", "evidence", "decision_id",
}
EVIDENCE_REQUIRED = {"source", "checked", "observed"}
DUPLICATE_TARGET_REQUIRED = {"brand", "model", "generation"}

# Every kind here removes or marks a row on the strength of evidence that says
# what the row *is*.  Nothing here removes a row for absence of evidence.
KINDS = {
    "range": "the name denotes a family of products, not one product",
    "duplicate-of": "this row and a named other row are the same product",
    "not-this-category": "the row is a real product outside the category boundary",
    "unconfirmed": "the row could not be confirmed as a distinct product; it stays",
}
REMOVING_KINDS = {"range", "duplicate-of", "not-this-category"}

# Every kind that takes a product out of the census, or leaves it in unresolved,
# writes a gap.  Only `duplicate-of` writes none, and only because the product is
# still there under the surviving row -- nothing left the census, so there is
# nothing to recover and nothing to see.
#
# `not-this-category` was outside this set once, on the argument that a real
# product outside the boundary leaves nothing to find.  That argument does not
# survive an adversarial resolution.  A boundary judgment can be wrong -- that is
# why `boundary-unclear` exists -- so a row removed on category grounds is
# recoverable work; and without a gap this was the one removing kind that left no
# trace in the table the buyer actually reads, which made deleting an
# inconvenient row the cheapest way to turn a red freeze gate green.
GAP_KINDS = {"range", "not-this-category", "unconfirmed"}
GAP_SCOPE = {
    "range": "range resolved out of the census",
    "not-this-category": "removed as outside the category boundary",
    "unconfirmed": "kept in the census, not confirmed as a distinct product",
}
GAP_REASON_TAIL = {
    "range": "members were never enumerated separately and stay to be recovered",
    "not-this-category": (
        "recoverable if the boundary judgment is revisited; the row was enumerated "
        "in class and left the census on this evidence alone"
    ),
    "unconfirmed": "the row stays a candidate; confirming or resolving it is still open work",
}

# Names an agent reaches for when a search failed.  They are refused by name
# rather than by falling through `census-correction-kind-invalid`, so the
# refusal says why: a failed search is a gap, not a deletion.
ABSENCE_KINDS = {
    "not-found", "does-not-exist", "no-such-product", "phantom", "unverifiable",
    "not-in-any-channel", "discontinued-not-found",
}

# A marketplace title is not a model name.  `Coleman 4/6/8/10 Person Instant
# Camping` is one Amazon listing and four products, and the third pilot's census
# took it as one model with one band and one candidate row.  These patterns
# detect a name that collapses several products into one string.
#
# The owner's decision of 2026-08-20 reversed the half of R1-4 that removed such
# a row: a flagged row **stays a candidate**.  It keeps its status and its band,
# gains a visible flag in its note, and raises an enumeration task against the
# maker's own catalogue, which is where canonical names come from.  Nothing is
# lost on a regular expression; the reader sees the flag and decides.  Because
# nothing is lost, the detector can afford the two-item list -- `Kari 20/30`,
# `Khan Light 400/500` -- that the three-number rule used to miss.
#
# It is scanned over every row, whatever surface the name came from.  R1.1
# narrowed it to marketplace titles on the argument that a manufacturer
# catalogue writes canonical names; the third pilot refuted that on its own
# fixture -- `Coleman Instant Camping Tent (4/6/8/10 Person)` is a title
# Coleman's own site prints, and the narrowing turned the detector off on all
# 531 rows, leaving R1-4's motivating case out of scope by construction.  The
# owner settled it on 2026-08-20: check everywhere, and the result is only ever
# a note.  Since a flag removes nothing, a false one costs a reader one glance;
# a missed one costs a whole family of products.
LINE_NAME_PATTERNS = (
    (
        "capacity-list-person",
        re.compile(r"\b\d+(?:\s*/\s*\d+)+\s*-?\s*(?:person|persons|people|man|men|pax)\b", re.IGNORECASE),
    ),
    (
        "capacity-range-person",
        re.compile(r"\b\d+\s*[-\u2013\u2014]\s*\d+\s*-?\s*(?:person|persons|people|man|men|pax)\b", re.IGNORECASE),
    ),
    (
        "size-list",
        re.compile(r"\b(?:size\s*)?(?:xs|s|m|l|xl|xxl)(?:\s*/\s*(?:xs|s|m|l|xl|xxl))+\b", re.IGNORECASE),
    ),
    (
        # Two items are enough: `Nordisk Kari 20/30 Mesh` and `KingCamp Khan
        # Light 400/500 Canvas Bell Tent` are both line titles in the third
        # pilot's own census, and the three-number rule saw neither.
        "capacity-list-bare",
        re.compile(r"\b\d+(?:\s*/\s*\d+)+\b"),
    ),
)
LINE_NAME_PATTERN_LABELS = tuple(label for label, _ in LINE_NAME_PATTERNS)
# Every catalogue surface, plus rows whose surface cannot be resolved at merge
# time -- a promoted mention carries the source it was mentioned on, not a
# catalogue ID.  Printed with every merge, so the blast radius stays one visible
# line rather than a claim in a comment.
LINE_NAME_UNRESOLVED_SURFACE = "unresolved-surface"
LINE_NAME_SOURCE_SURFACE_TYPES = tuple(
    sorted(CATALOGUE_SURFACE_TYPES) + [LINE_NAME_UNRESOLVED_SURFACE]
)
LINE_NAME_FLAG = "looks like a product line \u2014 check"
LINE_NAME_TASK = (
    "enumerate this line on the manufacturer's catalogue: a title that collapses "
    "several capacities into one string is not a canonical model name"
)
# The flag is written into the row's note in one fixed shape so a validator can
# find it again and report the row without re-running the detector over a name
# whose surface it can no longer see.
LINE_NAME_NOTE_RE = re.compile(
    r"Line name \(([a-z-]+)\): " + LINE_NAME_FLAG.replace("(", r"\(")
)


def line_name_match(value: object) -> str | None:
    """Return the label of the size-collapsing pattern in a name, or None.

    The first matching label wins, and it is the label the census row and the
    enumeration task both carry, so a disputed flag can be argued about by name.
    """
    text = str(value)
    for label, pattern in LINE_NAME_PATTERNS:
        if pattern.search(text):
            return label
    return None


def line_name_note(label: str) -> str:
    """The visible flag a flagged census row carries, in its one fixed shape."""
    return f"Line name ({label}): {LINE_NAME_FLAG}; {LINE_NAME_TASK}"


def line_name_note_label(note: object) -> str | None:
    """Return the pattern label recorded in a row's note, or None."""
    match = LINE_NAME_NOTE_RE.search(str(note))
    return match.group(1) if match else None


CORRECTIONS_ID_RE = re.compile(r"[A-Z0-9-]+")
RESOLUTION_ID_RE = re.compile(r"RES-[A-Z0-9-]+")
DECISION_RE = re.compile(r"D-\d{3,}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
URL_RE = re.compile(r"https?://\S+")
CATALOGUE_RE = re.compile(r"CAT-[A-Z0-9-]+")

CORRECTION_COLUMNS = (
    "Resolution ID", "Kind", "Brand", "Model", "Generation", "Decision ID",
    "Source", "Checked", "Observed", "Effect",
)


def is_source_reference(value: object, catalogue_ids: set[str] | None = None) -> bool:
    """True when the evidence points at something a reader can open or find.

    A source reference is a URL, or a catalogue surface ID already recorded in
    this census.  Prose is not a source reference, however confident it sounds:
    "verified by search" and "agent could not find it" are the two sentences
    this check exists to refuse.
    """
    raw = str(value).strip()
    if URL_RE.fullmatch(raw):
        return True
    return bool(CATALOGUE_RE.fullmatch(raw)) and (
        catalogue_ids is None or raw in catalogue_ids
    )


def validate_corrections_payload(
    payload: object, catalogue_ids: set[str] | None = None
) -> dict[str, Any]:
    """Validate the corrections file on its own terms, before any census lookup."""
    issues: list[str] = []
    if not isinstance(payload, dict):
        return {"valid": False, "issues": ["corrections-not-object"], "details": {}}
    if set(payload) != REQUIRED:
        issues.append("corrections-fields-invalid")
    if payload.get("schema_version") != 1:
        issues.append("corrections-schema-invalid")
    if not CORRECTIONS_ID_RE.fullmatch(str(payload.get("corrections_id", ""))):
        issues.append("corrections-id-invalid")
    resolutions = payload.get("resolutions")
    if not isinstance(resolutions, list) or not resolutions:
        issues.append("corrections-resolutions-invalid")
        resolutions = []
    seen_ids: set[str] = set()
    for item in resolutions:
        if not isinstance(item, dict):
            issues.append("census-correction-not-object")
            continue
        kind = str(item.get("kind", ""))
        expected = RESOLUTION_REQUIRED | ({"duplicate_of"} if kind == "duplicate-of" else set())
        if set(item) != expected:
            issues.append("census-correction-fields-invalid")
        resolution_id = str(item.get("resolution_id", ""))
        if not RESOLUTION_ID_RE.fullmatch(resolution_id) or resolution_id in seen_ids:
            issues.append("census-correction-resolution-id-invalid")
        seen_ids.add(resolution_id)
        if kind in ABSENCE_KINDS:
            issues.append("census-correction-absence-kind-refused")
        elif kind not in KINDS:
            issues.append("census-correction-kind-invalid")
        if not str(item.get("brand", "")).strip() or not str(item.get("model", "")).strip():
            issues.append("census-correction-candidate-name-missing")
        if not DECISION_RE.fullmatch(str(item.get("decision_id", "")).strip()):
            issues.append("census-correction-decision-invalid")
        evidence = item.get("evidence")
        if not isinstance(evidence, dict) or set(evidence) != EVIDENCE_REQUIRED or not str(
            evidence.get("source", "")
        ).strip():
            # No evidence, no removal.  A resolution that cannot say what the
            # row is has not earned the right to take it out of the census.
            issues.append("census-correction-evidence-missing")
        else:
            if not is_source_reference(evidence.get("source"), catalogue_ids):
                issues.append("census-correction-evidence-not-a-source")
            if not str(evidence.get("observed", "")).strip():
                issues.append("census-correction-evidence-observation-missing")
            if not DATE_RE.fullmatch(str(evidence.get("checked", "")).strip()):
                issues.append("census-correction-evidence-date-invalid")
        if kind == "duplicate-of":
            target = item.get("duplicate_of")
            if (
                not isinstance(target, dict)
                or set(target) != DUPLICATE_TARGET_REQUIRED
                or not str(target.get("brand", "")).strip()
                or not str(target.get("model", "")).strip()
            ):
                issues.append("census-correction-duplicate-target-invalid")
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {"resolution_count": len(resolutions)},
    }


def load_corrections(path: Path) -> tuple[dict[str, Any], str]:
    """Read the corrections file and return it with its own input digest."""
    raw = path.read_bytes()
    payload = json.loads(raw)
    report = validate_corrections_payload(payload)
    if not report["valid"]:
        raise ValueError(",".join(report["issues"]))
    return payload, hashlib.sha256(raw).hexdigest()


def _display(item: dict[str, Any]) -> str:
    parts = [str(item.get("brand", "")).strip(), str(item.get("model", "")).strip()]
    generation = str(item.get("generation", "")).strip()
    return " ".join(part for part in parts + [generation] if part)


def apply_corrections(
    payload: dict[str, Any],
    *,
    models: dict[str, dict[str, Any]],
    model_routes: dict[str, set[str]],
    brand_findings: dict[str, dict[str, Any]],
    catalogue_ids: set[str],
    decision_log: str,
) -> dict[str, Any]:
    """Resolve every correction against the census, or refuse the whole file.

    Nothing is applied while any issue stands.  A partially applied corrections
    file would leave the canonical layer in a state no input describes, which is
    the condition the sanctioned writer exists to prevent.
    """
    report = validate_corrections_payload(payload, catalogue_ids)
    issues = list(report["issues"])
    resolutions = payload.get("resolutions") if isinstance(payload.get("resolutions"), list) else []

    identities: dict[str, str] = {}
    removals: dict[str, dict[str, Any]] = {}
    plans: list[dict[str, Any]] = []
    for item in resolutions:
        if not isinstance(item, dict):
            continue
        key = model_identity(item.get("brand", ""), item.get("model", ""), item.get("generation", ""))
        if key not in models:
            # Refused, never ignored: a resolution nobody can match is a sign
            # the census or the correction is wrong, and both need a human.
            issues.append("census-correction-candidate-not-in-census")
        if key in identities:
            issues.append("census-correction-candidate-resolved-twice")
        identities[key] = str(item.get("resolution_id", ""))
        decision_id = str(item.get("decision_id", "")).strip()
        if DECISION_RE.fullmatch(decision_id) and not re.search(
            rf"^###\s+{re.escape(decision_id)}\b", decision_log, re.MULTILINE
        ):
            issues.append("census-correction-decision-not-in-log")
        target_key = ""
        if str(item.get("kind", "")) == "duplicate-of" and isinstance(item.get("duplicate_of"), dict):
            target = item["duplicate_of"]
            target_key = model_identity(
                target.get("brand", ""), target.get("model", ""), target.get("generation", "")
            )
            if target_key not in models:
                issues.append("census-correction-duplicate-target-not-in-census")
            if target_key == key:
                issues.append("census-correction-duplicate-target-is-candidate")
        plans.append({"resolution": item, "key": key, "target_key": target_key})
        if str(item.get("kind", "")) in REMOVING_KINDS:
            removals[key] = item

    for plan in plans:
        target_key = plan["target_key"]
        if target_key and target_key in removals:
            # Collapsing into a row that another resolution deletes would lose
            # both rows and leave the survivor nowhere.
            issues.append("census-correction-duplicate-target-removed")

    if issues:
        return {
            "valid": False, "issues": sorted(set(issues)), "models": models,
            "model_routes": model_routes, "correction_rows": [], "gap_rows": [],
            "removed": [], "brands_downgraded": [],
        }

    surviving = dict(models)
    surviving_routes = {key: set(value) for key, value in model_routes.items()}
    correction_rows: list[dict[str, str]] = []
    gap_rows: list[dict[str, str]] = []
    touched_brands: set[str] = set()
    unconfirmed: set[str] = set()
    removed: list[str] = []
    gap_index = 0

    for plan in plans:
        item = plan["resolution"]
        key = plan["key"]
        kind = str(item["kind"])
        evidence = item["evidence"]
        decision_id = str(item["decision_id"]).strip()
        routes = ",".join(sorted(model_routes.get(key, set())))
        display = _display(item)
        touched_brands.add(brand_identity(item["brand"]))
        effect = ""
        gap_id = ""
        if kind in GAP_KINDS:
            gap_index += 1
            gap_id = f"GAP-COR-{gap_index:03d}"
            gap_rows.append({
                "gap_id": gap_id,
                "route": routes,
                "scope": f"{display} — {GAP_SCOPE[kind]}",
                "reason": (
                    f"{str(evidence['observed']).strip()} "
                    f"(source: {str(evidence['source']).strip()}, "
                    f"checked: {str(evidence['checked']).strip()}); "
                    f"{GAP_REASON_TAIL[kind]}"
                ),
                "basis_id": decision_id,
            })
        if kind == "range":
            effect = f"row removed; recorded as {gap_id}"
        if kind == "duplicate-of":
            target_key = plan["target_key"]
            survivor = surviving[target_key]
            variant = (
                f"Variant collapsed: {display} "
                f"({item['resolution_id']}, {decision_id})"
            )
            note = str(survivor.get("note", "")).strip()
            survivor = dict(survivor)
            survivor["note"] = f"{note}; {variant}" if note else variant
            surviving[target_key] = survivor
            surviving_routes[target_key] = surviving_routes.get(target_key, set()) | model_routes.get(key, set())
            effect = f"collapsed into {_display(survivor)}"
        if kind == "not-this-category":
            effect = f"row removed as outside the category boundary; recorded as {gap_id}"
        if kind == "unconfirmed":
            marked = dict(surviving[key])
            note = str(marked.get("note", "")).strip()
            mark = (
                f"Unconfirmed: {str(evidence['observed']).strip()} "
                f"({item['resolution_id']}, {decision_id})"
            )
            marked["note"] = f"{note}; {mark}" if note else mark
            marked["status"] = "unchecked"
            surviving[key] = marked
            unconfirmed.add(key)
            effect = f"row kept and marked unchecked; recorded as {gap_id}"
        if kind in REMOVING_KINDS:
            surviving.pop(key, None)
            surviving_routes.pop(key, None)
            removed.append(key)
        correction_rows.append({
            "Resolution ID": str(item["resolution_id"]),
            "Kind": kind,
            "Brand": str(item["brand"]),
            "Model": str(item["model"]),
            "Generation": str(item["generation"]),
            "Decision ID": decision_id,
            "Source": str(evidence["source"]).strip(),
            "Checked": str(evidence["checked"]).strip(),
            "Observed": str(evidence["observed"]).strip(),
            "Effect": effect,
        })

    # A row marked `unconfirmed` is still in the census, but it is not a model
    # anyone confirmed, so it cannot hold up a brand-level claim that models were
    # found.  Otherwise the census would say both "this brand's models were
    # found" and "this brand's only model could not be confirmed".
    confirmed_brands = {
        brand_identity(row["brand"])
        for key, row in surviving.items() if key not in unconfirmed
    }
    downgraded: list[str] = []
    for brand_key in sorted(touched_brands - confirmed_brands):
        finding = brand_findings.get(brand_key)
        if finding and finding.get("status") == "relevant-models-found":
            # The brand's only rows were resolutions, so no model of this brand
            # was ever enumerated.  Leaving `relevant-models-found` would let the
            # census keep a claim that the correction just took away.
            finding["status"] = "unchecked"
            downgraded.append(str(finding.get("display", brand_key)))

    return {
        "valid": True, "issues": [], "models": surviving, "model_routes": surviving_routes,
        "correction_rows": correction_rows, "gap_rows": gap_rows, "removed": removed,
        "brands_downgraded": downgraded,
    }


# ---------------------------------------------------------------------------
# Reading correction gaps back
#
# `apply_corrections` writes a `GAP-COR-###` row for every kind that takes a
# product out of the census or leaves it unresolved.  Until R2 nothing read one
# back, so the gap said "members were never enumerated separately and stay to be
# recovered" and no tool ever asked whether they had been.  The third pilot
# removed thirteen families this way and ten of them are still missing, while
# their brands went on claiming `relevant-models-found`.  These functions are the
# missing half: the reader, and the rule that decides whether a `range` gap has
# been answered by the census.
# ---------------------------------------------------------------------------

CORRECTION_GAP_ID_RE = re.compile(r"GAP-COR-\d{3,}")
# The scope text `apply_corrections` writes, read backwards.  The map is derived
# from the writer's own table, so a new kind cannot be written and left
# unreadable.
GAP_SCOPE_TO_KIND = {value: key for key, value in GAP_SCOPE.items()}
GAP_SCOPE_SEPARATOR = " — "
# The refusal a brand earns when it claims its relevant models were found while
# a family removed from its census rows has never been enumerated.  Named for
# what the reader must do about it: enumerate the family, or stop claiming.
RANGE_GAP_BRAND_CLAIM_ISSUE = "relevant-models-found-with-open-range-gap"


def _gap_cell(row: Any, *names: str) -> str:
    """Read one cell whichever shape the gap row arrives in.

    `apply_corrections` returns `gap_id`/`scope`/`basis_id`; the canonical table
    holds `Gap ID`/`Scope`/`Basis ID`.  Both are the same row, and the reader
    round-trips with the writer only if it accepts the writer's own keys.
    """
    if not isinstance(row, dict):
        return ""
    for name in names:
        for key in (name, name.replace("_", " ").title(), name.upper()):
            if key in row:
                return str(row[key]).strip()
    lowered = {str(key).strip().lower().replace(" ", "_"): value for key, value in row.items()}
    for name in names:
        if name in lowered:
            return str(lowered[name]).strip()
    return ""


def parse_correction_gap(row: Any) -> dict[str, str] | None:
    """Return the resolution one `GAP-COR-###` row records, or None.

    The gap carries the family display name and the kind in its scope, the
    buyer's decision in its basis, and the route in its route cell.  Brand and
    model are not separable from the display text alone -- `_display` joins them
    with a space -- so they are filled in from the corrections table by
    `read_correction_gaps`, which is the writer's other output for the same
    resolution.
    """
    gap_id = _gap_cell(row, "gap_id")
    if not CORRECTION_GAP_ID_RE.fullmatch(gap_id):
        return None
    scope = _gap_cell(row, "scope")
    display, kind = scope, ""
    if GAP_SCOPE_SEPARATOR in scope:
        head, _, tail = scope.rpartition(GAP_SCOPE_SEPARATOR)
        kind = GAP_SCOPE_TO_KIND.get(tail.strip(), "")
        if kind:
            display = head.strip()
    return {
        "gap_id": gap_id,
        "kind": kind,
        "display": display,
        "brand": "",
        "model": "",
        "generation": "",
        "route": _gap_cell(row, "route"),
        "decision_id": _gap_cell(row, "basis_id"),
        "reason": _gap_cell(row, "reason"),
        "resolution_id": "",
    }


def read_correction_gaps(
    gap_rows: Any, correction_rows: Any = ()
) -> list[dict[str, str]]:
    """Read every correction gap out of a census, joined to its resolution.

    The corrections table names the gap it produced in its `Effect` cell, which
    is the join the writer already prints.  A gap with no matching correction row
    is returned with an empty brand and `matched: no`: it is a census that
    records a removal whose evidence row is gone, and silently dropping it would
    hide exactly the state this reader exists to find.
    """
    by_gap_id: dict[str, dict[str, str]] = {}
    by_display: dict[str, dict[str, str]] = {}
    for row in correction_rows or ():
        if not isinstance(row, dict):
            continue
        record = {
            "brand": str(row.get("Brand", row.get("brand", ""))).strip(),
            "model": str(row.get("Model", row.get("model", ""))).strip(),
            "generation": str(row.get("Generation", row.get("generation", ""))).strip(),
            "kind": str(row.get("Kind", row.get("kind", ""))).strip(),
            "resolution_id": str(row.get("Resolution ID", row.get("resolution_id", ""))).strip(),
            "decision_id": str(row.get("Decision ID", row.get("decision_id", ""))).strip(),
        }
        display = _display(record)
        by_display.setdefault(display, record)
        effect = str(row.get("Effect", row.get("effect", "")))
        for gap_id in CORRECTION_GAP_ID_RE.findall(effect):
            by_gap_id[gap_id] = record
    gaps: list[dict[str, str]] = []
    for row in gap_rows or ():
        gap = parse_correction_gap(row)
        if gap is None:
            continue
        record = by_gap_id.get(gap["gap_id"]) or by_display.get(gap["display"])
        if record:
            gap.update({
                "brand": record["brand"],
                "model": record["model"],
                "generation": record["generation"],
                "resolution_id": record["resolution_id"],
                "matched": "yes",
            })
            if record["kind"]:
                gap["kind"] = record["kind"]
        else:
            gap["matched"] = "no"
        gaps.append(gap)
    return gaps


def family_distinctive_tokens(brand: object, model: object, generation: object = "") -> list[str]:
    """The tokens that make a removed family's name that family and no other.

    A capacity number, a product-class word and a version suffix are all carried
    by half the brand's catalogue, so none of them can decide whether a census
    row is a member of the removed family.  What is left is the family name
    itself: `Keron`, `Kaitum GT`, `Khan Light Canvas Bell`.

    R6-1: the comparison folds diacritics, as the back-test's does.  The two
    rules share `VERSION_SUFFIXES` so that a name matching for one cannot fail
    to match for the other, and they were splitting on the mark instead --
    `Fj\u00e4llr\u00e4ven` and `Fjallraven` are one brand to one rule and two to the
    other.
    """
    brand_key = brand_identity(brand)
    tokens: list[str] = []
    for token in brand_tokens(f"{model} {generation}"):
        if token.isdigit() or token in GENERIC_NAME_TOKENS or token in VERSION_SUFFIXES:
            continue
        if brand_key and brand_key.startswith(token) and token in brand_tokens(brand):
            # The correction may repeat the brand inside the model cell --
            # `KingCamp | KingCamp Khan Light ...` -- and the brand is not what
            # distinguishes one of its families from another.
            continue
        if token not in tokens:
            tokens.append(token)
    return tokens


# What a row must be before it may close a family's gap.
#
# R2 let any census row of the brand close a `range` gap, with no filter on
# status, category fit or provenance.  A pole set closes the tent family whose
# name it repeats; an awning carpet closes the awning; and -- the one the package
# contradicted itself over -- a promoted mention closes it too.
# `references/route-report-schema.md` states that a lead "cannot make a brand
# `relevant-models-found`", and under R2 it could, indirectly, by closing the one
# gap that was withholding that status.
#
# A closing row must therefore be an enumerated in-class model, and that is read
# as an **allowlist**: a catalogue ID outside the lead namespace, the status
# `in-class-candidate`, and the category fit `inside`.  R2.1 shipped the same
# sentence over a denylist of three literal strings -- `MEN-`, `unchecked`,
# `outside` -- which let through everything it had not thought of.  The one that
# matters is `out-of-class`: a row classified `out-of-class` is a row that was
# looked at and **failed** the class boundary, and under the denylist it closed
# the family's gap and released the brand claim the gap was withholding.  On the
# third pilot's census the denylist admitted 468 of 515 rows, 264 of them
# `out-of-class`; the allowlist admits 204, and closes the same three families.
#
# `discontinued` is not on the allowlist either.  A discontinued row is a row
# somebody enumerated, but it is not an in-class candidate, and a family whose
# only trace in the census is a discontinued model is a family the buyer still
# has to be told about rather than one the census has answered.  It is refused
# by name, so the refusal is visible in the gap's `rejected` list.
RANGE_GAP_CLOSER_STATUS = "in-class-candidate"
RANGE_GAP_CLOSER_FIT = "inside"
RANGE_GAP_CLOSER_LEAD = "a promoted mention is a lead, never an enumerated model"
RANGE_GAP_CLOSER_UNCHECKED = "the row's status is unchecked; nobody has confirmed it is a model"
RANGE_GAP_CLOSER_OUTSIDE = "the row's category fit is outside the category boundary"
RANGE_GAP_CLOSER_NOT_IN_CLASS = (
    "the row's status is not in-class-candidate; it is not an enumerated in-class model"
)
RANGE_GAP_CLOSER_NOT_INSIDE = (
    "the row's category fit is not inside the category boundary"
)
# Fail closed.  R2.1 admitted a row that carried neither column, and its
# acceptance test asserted that as correct.  A row that says nothing about its
# own status or fit has not been classified, and an unclassified row cannot be
# the enumerated in-class model that answers a family.
RANGE_GAP_CLOSER_NO_PROVENANCE = (
    "the row records no status or no category fit, so nothing says it is an "
    "enumerated in-class model"
)
# The reason an open gap carries when nothing in the census even resembles the
# family.  R2 reported such a gap as open with no reason at all.
RANGE_GAP_NO_CANDIDATE = "no census row of this brand carries the family's distinctive tokens"
# R4-6.  A token-prefix alias is a *candidate*: the merge writes it into the
# census's own alias-review table as `candidate` / `needs-review`, and the freeze
# gate warns while it is unresolved.  R3 let closure consume one as though it
# were confirmed, so a gap recorded under `Terra` would close against both
# `Terra Nova` and `Terra Incognita` -- two real and distinct brands in this
# census.  The rows are still found and still named; what they no longer do is
# close the gap on the reader's behalf.
RANGE_GAP_ALIAS_CANDIDATE_ONLY = (
    "the only rows carrying the family's distinctive tokens stand under a brand "
    "spelling this census records as a review candidate rather than an accepted "
    "alias; confirm the spelling and re-run closure"
)
RANGE_GAP_ONLY_INELIGIBLE = (
    "the only census rows carrying the family's tokens are not enumerated in-class models"
)
# The warning a gate raises when a closure was refused on these grounds.  It is a
# warning, not an issue: the gap it belongs to is already reported open, and the
# brand claim is already refused by RANGE_GAP_BRAND_CLAIM_ISSUE.
RANGE_GAP_CLOSER_REJECTED_WARNING = "range-gap-closer-not-an-enumerated-model"


def _row_cell(row: Any, *names: str) -> str:
    """Read one census cell whichever spelling the caller's rows use.

    The freeze gate reads `Catalogue ID`/`Status`/`Category fit` from the
    markdown table; the merge holds the same row as `catalogue_id`/`status`/
    `category_fit` before it writes it.  Both are the same row.
    """
    if not isinstance(row, dict):
        return ""
    for name in names:
        if name in row:
            return str(row[name]).strip()
    lowered = {str(key).strip().lower().replace(" ", "_"): value for key, value in row.items()}
    for name in names:
        key = name.strip().lower().replace(" ", "_")
        if key in lowered:
            return str(lowered[key]).strip()
    return ""


def range_gap_closer_refusal(row: Any) -> str:
    """Return why this census row may not close a family's gap, or an empty string.

    An allowlist, not a denylist: the row has to *be* an enumerated in-class
    model, rather than merely fail to be one of three things somebody listed.
    Compared case-folded and stripped, because `In-Class-Candidate ` and
    `in-class-candidate` are the same classification and a census written by hand
    contains both.
    """
    if is_mention_provenance(_row_cell(row, "Catalogue ID", "catalogue_id")):
        return RANGE_GAP_CLOSER_LEAD
    status = _row_cell(row, "Status", "status").strip().casefold()
    fit = _row_cell(row, "Category fit", "category_fit").strip().casefold()
    if not status or not fit:
        return RANGE_GAP_CLOSER_NO_PROVENANCE
    # The order is fixed and it is the order of usefulness to whoever reads the
    # open gap.  A row outside the boundary is an accessory or another category's
    # product -- `Tatonka | Mountain Dome Pole Set` -- and saying so is more use
    # than saying its status is not `in-class-candidate`, which follows from it.
    if fit != RANGE_GAP_CLOSER_FIT:
        return (
            RANGE_GAP_CLOSER_OUTSIDE if fit == "outside"
            else f"{RANGE_GAP_CLOSER_NOT_INSIDE} ({fit})"
        )
    if status != RANGE_GAP_CLOSER_STATUS:
        # `unchecked` keeps its own sentence: it tells the reader to go and
        # classify the row, which is a different job from finding the family.
        return (
            RANGE_GAP_CLOSER_UNCHECKED if status == "unchecked"
            else f"{RANGE_GAP_CLOSER_NOT_IN_CLASS} ({status})"
        )
    return ""


def close_range_gaps(gaps: Any, model_rows: Any) -> dict[str, Any]:
    """Decide which `range` gaps the census has answered and which stand open.

    A `range` gap is closed when the census holds at least one **enumerated
    in-class model** row of the same brand whose name -- model and generation
    together, because `Kaitum 4 / GT` writes half the name in the generation
    column -- carries every distinctive token of the removed family.  The removed
    row can never close its own gap, and a family whose name has no distinctive
    token left is reported as indeterminate rather than closed by a vacuous
    match.

    A row that carries the tokens but is not an enumerated in-class model -- a
    lead, an unchecked row, a row the classification put out of class, a row
    outside the category boundary, or a row that records neither status nor fit
    -- does not close the gap; it is recorded against the gap as a refused
    candidate with the reason, so the family reads as open *because of
    something*, not merely open.
    """
    rows_by_brand: dict[str, list[dict[str, str]]] = {}
    brand_spellings: list[str] = []
    for row in model_rows or ():
        if not isinstance(row, dict):
            continue
        brand = str(row.get("Brand", row.get("brand", ""))).strip()
        model = str(row.get("Model", row.get("model", ""))).strip()
        generation = str(row.get("Generation", row.get("generation", ""))).strip()
        brand_spellings.append(brand)
        rows_by_brand.setdefault(brand_identity(brand), []).append(
            {
                "brand": brand, "model": model, "generation": generation,
                "catalogue_id": _row_cell(row, "Catalogue ID", "catalogue_id"),
                "refusal": range_gap_closer_refusal(row),
            }
        )
    # R3-6.  Closure matched a gap's brand to a census row's brand by exact
    # normalised identity, and ignored the alias machinery this package already
    # ships and already prints in the census's own alias-review table.  Rewriting
    # the third pilot's Hilleberg rows to `Hilleberg AB` -- one legitimate
    # catalogue spelling of one brand -- and re-running closure over its own
    # merged 524-row census takes it from 3 closed / 10 open to **0 closed / 13
    # open**: all three of its closures are Hilleberg families.  (The R2.2 audit
    # reported 2/11 for the same experiment on a narrower run; measured here on
    # the full census it is 0/13.  After this fix it stays 3/10.)  No reader of
    # the resulting freeze-gate block could have cleared it: the rows that answer
    # the gap are in the census, under a name the rule would not look at.  The candidates are the same conservative token-prefix pairs the
    # merge records for review, so nothing is merged here that the package would
    # not already have put in front of the buyer.
    brand_spellings.extend(
        str(gap.get("brand", "")) for gap in gaps or () if isinstance(gap, dict)
    )
    alias_of: dict[str, set[str]] = {}
    for left, right in brand_alias_candidates(brand_spellings):
        left_key, right_key = brand_identity(left), brand_identity(right)
        alias_of.setdefault(left_key, set()).add(right_key)
        alias_of.setdefault(right_key, set()).add(left_key)
    closed: list[dict[str, Any]] = []
    open_gaps: list[dict[str, Any]] = []
    indeterminate: list[dict[str, Any]] = []
    for gap in gaps or ():
        if str(gap.get("kind", "")) != "range":
            continue
        brand = str(gap.get("brand", ""))
        removed_key = model_identity(brand, gap.get("model", ""), gap.get("generation", ""))
        distinctive = family_distinctive_tokens(brand, gap.get("model", ""), gap.get("generation", ""))
        brand_key = brand_identity(brand)
        alias_keys = sorted(alias_of.get(brand_key, set()))
        record = {
            "gap_id": gap.get("gap_id", ""),
            "brand": brand,
            "family": str(gap.get("model", "")) or str(gap.get("display", "")),
            "decision_id": gap.get("decision_id", ""),
            "distinctive_tokens": distinctive,
            "members": [],
            "rejected": [],
            # R3-9: what the rule looked at, and what it looked at *closely*.
            # `rows_examined` counted only rows that had already passed the
            # distinctive-token filter, so the metric could not detect the case
            # where that filter is itself too narrow -- which is exactly what all
            # ten of the third pilot's open gaps say happened.  Two numbers, so
            # "nothing carried the tokens" is separable from "there was nothing
            # of this brand to look at".
            "rows_scanned": 0,
            "rows_examined": 0,
            "brands_scanned": [brand] if brand else [],
            "alias_brands_scanned": [],
            # R4-6/R5: how many rows under an unaccepted brand spelling carry
            # the family's tokens.  A count, not a roster: R4 walked those rows
            # through the whole candidate loop to reject every one of them at
            # the end, because a token-prefix alias is a review candidate by
            # construction and this census records no accepted alias at all.
            "alias_candidate_rows": 0,
            "indeterminate": False,
        }
        if not distinctive:
            record["reason"] = "the removed name carries no distinctive token; closure cannot be decided"
            # R3-7: computed with a reason and then dropped. To a buyer this
            # read as an ordinary open gap -- "go and find the family" -- when
            # what it actually says is that this rule cannot decide the question
            # at all, and somebody has to look at the name.
            record["indeterminate"] = True
            indeterminate.append(record)
            open_gaps.append(record)
            continue
        for alias_key in alias_keys:
            alias_rows = rows_by_brand.get(alias_key, [])
            if not alias_rows:
                continue
            record["alias_brands_scanned"].append(alias_rows[0]["brand"])
            record["alias_candidate_rows"] += sum(
                1 for row in alias_rows
                if set(distinctive) <= set(
                    brand_tokens(f"{row['model']} {row['generation']}")
                )
                and model_identity(
                    row["brand"], row["model"], row["generation"]
                ) != removed_key
            )
        for row in rows_by_brand.get(brand_key, []):
            if model_identity(row["brand"], row["model"], row["generation"]) == removed_key:
                continue
            record["rows_scanned"] += 1
            row_tokens = set(brand_tokens(f"{row['model']} {row['generation']}"))
            if not set(distinctive) <= row_tokens:
                continue
            record["rows_examined"] += 1
            member = " ".join(part for part in (row["model"], row["generation"]) if part)
            if row["refusal"]:
                record["rejected"].append({
                    "row": member,
                    "catalogue_id": row["catalogue_id"],
                    "reason": row["refusal"],
                })
                continue
            record["members"].append(member)
        if record["members"]:
            closed.append(record)
        else:
            # Open with a reason.  Which of the three reasons it is decides what
            # the reader has to do: find the family, go and enumerate the row
            # that already names it, or confirm a brand spelling.
            record["reason"] = (
                RANGE_GAP_ALIAS_CANDIDATE_ONLY if record["alias_candidate_rows"]
                else RANGE_GAP_ONLY_INELIGIBLE if record["rejected"]
                else RANGE_GAP_NO_CANDIDATE
            )
            open_gaps.append(record)
    rejected_total = sum(len(item["rejected"]) for item in closed + open_gaps)
    return {
        "closed": closed,
        "open": open_gaps,
        "indeterminate": indeterminate,
        # R3-7: named where a reader of the payload will meet it, not only
        # inside a list nobody downstream read.
        "indeterminate_gaps": [
            {
                "gap_id": item["gap_id"], "brand": item["brand"],
                "family": item["family"], "decision_id": item["decision_id"],
                "reason": item.get("reason", ""),
            }
            for item in indeterminate
        ],
        # R3-6: which gaps had to hop a brand spelling to find their candidates.
        # R4-6: hopping one no longer closes a gap, so this is a list of
        # spellings a reader has to confirm, not of closures already made.
        "alias_brands_used": sorted(
            {
                name
                for item in closed + open_gaps
                for name in item.get("alias_brands_scanned", [])
            }
        ),
        "candidate_rows_scanned": sum(
            item["rows_scanned"] for item in closed + open_gaps
        ),
        # How many candidate rows the rule looked at and how many it refused.
        # A guard that refuses nothing on a given census is a fact about that
        # census, and it is reported rather than left to be assumed.
        "candidate_rows_examined": sum(
            item["rows_examined"] for item in closed + open_gaps
        ),
        "candidate_rows_rejected": rejected_total,
        "rejected_candidates": [
            {
                "gap_id": item["gap_id"], "brand": item["brand"], "family": item["family"],
                **rejection,
            }
            for item in closed + open_gaps
            for rejection in item["rejected"]
        ],
        "brands_with_open_range_gap": sorted(
            {brand_identity(item["brand"]) for item in open_gaps if item["brand"]}
        ),
    }
