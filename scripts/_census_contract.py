"""Schema-4 census, funnel, and canonical-producer contracts."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from typing import Any

try:
    from _census_corrections import (
        CORRECTION_COLUMNS, KINDS, RANGE_GAP_BRAND_CLAIM_ISSUE,
        RANGE_GAP_CLOSER_REJECTED_WARNING, close_range_gaps,
        is_source_reference, line_name_note_label, read_correction_gaps,
    )
    from _coverage_rules import (
        parse_markdown_table_with_header_after_marker,
        section_marker_pattern,
    )
    from _semantic_contract import (
        BLOCKED_CATALOGUE_ACCESS, CATALOGUE_ACCESS, CATALOGUE_SURFACE_TYPES,
        CATEGORY_FITS, CENSUS_BANDS, MODEL_STATUSES, band_for_capacity_range,
        brand_alias_candidates, brand_identity, capacity_range_note_bounds,
        is_mention_provenance, is_reserved_catalogue_id, markdown_row,
        mention_provenance_route, model_sort_key, parse_band_values,
        parse_capacity_range_detail, parse_surface_claim,
        scope_denies_catalogue_walk,
    )
except ModuleNotFoundError:
    from ._census_corrections import (
        CORRECTION_COLUMNS, KINDS, RANGE_GAP_BRAND_CLAIM_ISSUE,
        RANGE_GAP_CLOSER_REJECTED_WARNING, close_range_gaps,
        is_source_reference, line_name_note_label, read_correction_gaps,
    )
    from ._coverage_rules import (
        parse_markdown_table_with_header_after_marker,
        section_marker_pattern,
    )
    from ._semantic_contract import (
        BLOCKED_CATALOGUE_ACCESS, CATALOGUE_ACCESS, CATALOGUE_SURFACE_TYPES,
        CATEGORY_FITS, CENSUS_BANDS, MODEL_STATUSES, band_for_capacity_range,
        brand_alias_candidates, brand_identity, capacity_range_note_bounds,
        is_mention_provenance, is_reserved_catalogue_id, markdown_row,
        mention_provenance_route, model_sort_key, parse_band_values,
        parse_capacity_range_detail, parse_surface_claim,
        scope_denies_catalogue_walk,
    )


BASIS_RE = re.compile(r"[DH]-\d{3,}")
BLOCKED = BLOCKED_CATALOGUE_ACCESS
ACCESS = CATALOGUE_ACCESS
SURFACE_TYPES = CATALOGUE_SURFACE_TYPES


E2_SECTION_HEADERS: dict[str, tuple[tuple[str, ...], ...]] = {
    "category-boundary": (("boundary id", "comparison unit", "included", "excluded", "basis id"),),
    "census-facet-plan": (("facet", "visible on", "purpose"),),
    "capacity-bands": (("band", "values", "walk rule", "terminal", "basis id"),),
    "census-search-log": (
        ("pass: census / classification", "lane", "query family", "surface", "query/partition", "constraint ids applied", "rows found"),
        ("pass: census / classification", "lane", "surface", "query/partition", "constraint ids applied", "rows found"),
    ),
    "execution-metrics": (("route", "surfaces", "pages/partitions", "unique models", "duplicates", "elapsed minutes", "token usage", "stop reason"),),
    "model-catalogue-surfaces": (("catalogue id", "brand", "market", "surface type", "source", "date", "access", "claim", "access reason", "alternative scope"),),
    "catalogue-depth-evidence": (("catalogue id", "pagination trace", "last page reached", "second surface id", "gap basis id", "reason"),),
    "catalogue-shortfall-waivers": (("catalogue id", "recorded", "published", "reason", "basis id"),),
    "target-band-coverage": (("catalogue id", "target band", "expected", "recorded", "terminal", "basis id", "reason"),),
    "model-coverage": (
        ("brand", "model", "generation", "catalogue id", "category fit", "status", "census band", "hard results", "boundary evidence", "source", "checked", "note"),
        ("brand", "model", "generation", "catalogue id", "status", "census band", "hard results", "boundary evidence", "source", "checked", "note"),
    ),
    "canonical-producer": (("tool", "run id", "input digests", "managed digest", "date"),),
    "route-report-runs": (
        ("route", "brief", "lanes", "surfaces", "brands", "models", "pages/partitions", "duplicates", "elapsed minutes", "token usage", "stop reason", "unnamed volume", "input digest", "mentions recorded", "mentions promoted"),
        ("route", "brief", "lanes", "surfaces", "brands", "models", "pages/partitions", "duplicates", "elapsed minutes", "token usage", "stop reason", "unnamed volume", "input digest"),
        ("route", "brief", "lanes", "surfaces", "brands", "models", "pages/partitions", "duplicates", "elapsed minutes", "token usage", "stop reason", "input digest"),
    ),
    "route-brand-findings": (("brand", "status", "route ids", "source ids"),),
    "route-report-gaps": (("gap id", "route", "scope", "reason", "basis id"),),
    "route-report-conflicts": (("conflict id", "routes", "identity", "field", "values"),),
    "route-reconciliation": (("route", "models found only by this route"),),
    "unnamed-segments": (
        ("segment id", "route ids", "market", "estimated size", "why not enumerated", "basis id"),
        ("segment id", "market", "estimated size", "why not enumerated", "basis id"),
    ),
    "candidate-inventory": (("id", "brand", "model", "version/sku", "generation", "new/used", "discovery lane", "budget status", "eligibility", "review state", "research priority", "failed constraint ids", "exclusion/reserve reason"),),
    "candidate-provenance": (("candidate id", "first seen step", "first seen source id", "source catalogue ids", "identity key"),),
    "reference-regression-choice": (("choice", "registry id / none", "decision id", "note"),),
    "reference-regression-source": (("registry id", "source", "declared by", "date"),),
    "reference-regression-results": (
        # A model recovered as an enumerated row and a model recovered only as an
        # unchecked lead are two different states; recall is the first column
        # alone.  The older three-number shape is still read, because a project
        # written before the split says nothing false -- it had no leads.
        ("registry id", "expected", "recovered enumerated", "recovered as lead", "missing", "basis id"),
        ("registry id", "expected", "recovered", "missing", "basis id"),
    ),
    "reference-regression-misses": (("registry id", "model", "reason", "basis id"),),
}


def _table(content: str, marker: str, expected: tuple[str, ...]) -> list[dict[str, str]]:
    header, rows = parse_markdown_table_with_header_after_marker(content, marker)
    if tuple(header) != tuple(item.lower() for item in expected):
        return []
    return [dict(zip(expected, row)) for row in rows if len(row) == len(expected)]


def _section_contract_issues(content: str) -> list[str]:
    issues: list[str] = []
    for marker, allowed_headers in E2_SECTION_HEADERS.items():
        token = f"research-purchase:section={marker}"
        if token not in content:
            issues.append(f"e2-section-missing:{marker}")
            continue
        header, _ = parse_markdown_table_with_header_after_marker(content, marker)
        if tuple(header) not in allowed_headers:
            issues.append(f"e2-section-columns-invalid:{marker}")
    return issues


def _basis_exists(value: str, decision_log: str) -> bool:
    return bool(BASIS_RE.fullmatch(value) and re.search(rf"^###\s+{re.escape(value)}\b", decision_log, re.MULTILINE))


def validate_schema_four_census_contract(
    inventory_content: str, decision_log_content: str
) -> dict[str, Any]:
    """Validate the schema-4 coverage layer without reinterpreting buyer requirements."""
    issues: list[str] = []
    warnings: list[str] = []
    provisional = False
    issues.extend(_section_contract_issues(inventory_content))

    catalogue_columns = (
        "Catalogue ID", "Brand", "Market", "Surface type", "Source", "Date",
        "Access", "Claim", "Access reason", "Alternative scope",
    )
    model_columns = (
        "Brand", "Model", "Generation", "Catalogue ID", "Category fit", "Status",
        "Census band", "Hard results", "Boundary evidence", "Source", "Checked", "Note",
    )
    legacy_model_columns = (
        "Brand", "Model", "Generation", "Catalogue ID", "Status", "Census band",
        "Hard results", "Boundary evidence", "Source", "Checked", "Note",
    )
    depth_columns = (
        "Catalogue ID", "Pagination trace", "Last page reached", "Second surface ID",
        "Gap basis ID", "Reason",
    )
    waiver_columns = ("Catalogue ID", "Recorded", "Published", "Reason", "Basis ID")
    target_columns = (
        "Catalogue ID", "Target band", "Expected", "Recorded", "Terminal", "Basis ID", "Reason",
    )
    source_columns = ("Registry ID", "Source", "Declared by", "Date")
    result_columns = ("Registry ID", "Expected", "Recovered", "Missing", "Basis ID")
    split_result_columns = (
        "Registry ID", "Expected", "Recovered enumerated", "Recovered as lead",
        "Missing", "Basis ID",
    )
    miss_columns = ("Registry ID", "Model", "Reason", "Basis ID")
    choice_columns = ("Choice", "Registry ID / none", "Decision ID", "Note")

    catalogues = _table(inventory_content, "model-catalogue-surfaces", catalogue_columns)
    models = _table(inventory_content, "model-coverage", model_columns)
    if not models:
        models = _table(inventory_content, "model-coverage", legacy_model_columns)
        for row in models:
            row["Category fit"] = ""
    depth_rows = _table(inventory_content, "catalogue-depth-evidence", depth_columns)
    waivers = _table(inventory_content, "catalogue-shortfall-waivers", waiver_columns)
    target_rows = _table(inventory_content, "target-band-coverage", target_columns)
    registry_sources = _table(inventory_content, "reference-regression-source", source_columns)
    registry_results = _table(inventory_content, "reference-regression-results", split_result_columns)
    for row in registry_results:
        row["Recovered"] = row["Recovered enumerated"]
    if not registry_results:
        registry_results = _table(inventory_content, "reference-regression-results", result_columns)
        for row in registry_results:
            row["Recovered as lead"] = "0"
    registry_misses = _table(inventory_content, "reference-regression-misses", miss_columns)
    registry_choices = _table(inventory_content, "reference-regression-choice", choice_columns)

    boundary_columns = ("Boundary ID", "Comparison unit", "Included", "Excluded", "Basis ID")
    facet_columns = ("Facet", "Visible on", "Purpose")
    band_columns = ("Band", "Values", "Walk rule", "Terminal", "Basis ID")
    segment_columns = ("Segment ID", "Route IDs", "Market", "Estimated size", "Why not enumerated", "Basis ID")
    legacy_segment_columns = ("Segment ID", "Market", "Estimated size", "Why not enumerated", "Basis ID")
    boundaries = _table(inventory_content, "category-boundary", boundary_columns)
    facets = _table(inventory_content, "census-facet-plan", facet_columns)
    capacity_bands = _table(inventory_content, "capacity-bands", band_columns)
    unnamed_segments = _table(inventory_content, "unnamed-segments", segment_columns)
    if not unnamed_segments:
        unnamed_segments = _table(inventory_content, "unnamed-segments", legacy_segment_columns)
        for row in unnamed_segments:
            row["Route IDs"] = "legacy"
    producer_columns = ("Tool", "Run ID", "Input digests", "Managed digest", "Date")
    producer_rows = _table(inventory_content, "canonical-producer", producer_columns)
    mention_run_columns = ("Route", "Brief", "Lanes", "Surfaces", "Brands", "Models", "Pages/partitions", "Duplicates", "Elapsed minutes", "Token usage", "Stop reason", "Unnamed volume", "Input digest", "Mentions recorded", "Mentions promoted")
    run_columns = ("Route", "Brief", "Lanes", "Surfaces", "Brands", "Models", "Pages/partitions", "Duplicates", "Elapsed minutes", "Token usage", "Stop reason", "Unnamed volume", "Input digest")
    legacy_run_columns = ("Route", "Brief", "Lanes", "Surfaces", "Brands", "Models", "Pages/partitions", "Duplicates", "Elapsed minutes", "Token usage", "Stop reason", "Input digest")
    brand_finding_columns = ("Brand", "Status", "Route IDs", "Source IDs")
    alias_columns = ("Kind", "Canonical brand", "Observed spellings", "Route IDs", "Status")
    gap_columns = ("Gap ID", "Route", "Scope", "Reason", "Basis ID")
    conflict_columns = ("Conflict ID", "Routes", "Identity", "Field", "Values")
    reconciliation_columns = ("Route", "Models found only by this route")
    run_records = _table(inventory_content, "route-report-runs", mention_run_columns)
    # The digest is over the rows as the file holds them, so the rendering
    # columns follow whichever table shape actually matched.
    run_columns_present = mention_run_columns
    if not run_records:
        run_records = _table(inventory_content, "route-report-runs", run_columns)
        run_columns_present = run_columns
    if not run_records:
        run_records = _table(inventory_content, "route-report-runs", legacy_run_columns)
        run_columns_present = run_columns
        for row in run_records:
            row["Unnamed volume"] = "legacy-not-recorded"
    brand_findings = _table(inventory_content, "route-brand-findings", brand_finding_columns)
    brand_alias_rows = _table(inventory_content, "route-brand-alias-review", alias_columns)
    correction_rows = _table(inventory_content, "census-corrections", CORRECTION_COLUMNS)
    route_gaps = _table(inventory_content, "route-report-gaps", gap_columns)
    route_conflicts = _table(inventory_content, "route-report-conflicts", conflict_columns)
    reconciliation = _table(inventory_content, "route-reconciliation", reconciliation_columns)

    brand_alias_candidates_detail: list[dict[str, str]] = []
    for row in brand_alias_rows:
        kind = row["Kind"].strip()
        canonical = row["Canonical brand"].strip()
        spellings = [item.strip() for item in row["Observed spellings"].split(";") if item.strip()]
        route_ids = row["Route IDs"].strip()
        status = row["Status"].strip()
        exact_valid = (
            kind == "exact-normalized" and canonical and len(spellings) >= 2
            and route_ids and status == "auto-merged"
            and len({brand_identity(item) for item in spellings}) == 1
        )
        candidate_valid = (
            kind == "candidate" and canonical == "none" and len(spellings) == 2
            and route_ids and status == "needs-review"
            and brand_identity(spellings[0]) != brand_identity(spellings[1])
        )
        if not (exact_valid or candidate_valid):
            issues.append("brand-alias-review-row-invalid")
        if candidate_valid:
            warnings.append("brand-alias-candidate-unresolved")
            brand_alias_candidates_detail.append(
                {"brand_a": spellings[0], "brand_b": spellings[1], "route_ids": route_ids}
            )
    for row in correction_rows:
        # A correction row is a removal or a mark that already happened.  The
        # freeze gate re-reads its evidence rather than trusting that whatever
        # wrote it checked: only positive evidence may remove a row, and the
        # buyer's decision must be findable in the decision log.
        if (
            row["Kind"].strip() not in KINDS
            or not row["Resolution ID"].strip()
            or not row["Brand"].strip()
            or not row["Model"].strip()
            or not row["Observed"].strip()
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["Checked"].strip())
            or not is_source_reference(row["Source"].strip())
        ):
            issues.append("census-correction-row-invalid")
        decision_id = row["Decision ID"].strip()
        if not decision_id.startswith("D-") or not _basis_exists(decision_id, decision_log_content):
            issues.append("census-correction-without-buyer-decision")

    # A `range` correction removes a name that turned out to be a family and
    # leaves a gap saying its members "stay to be recovered".  Until R2 nothing
    # read that sentence back, so the third pilot lost thirteen families and ten
    # of them are still missing while their brands went on reporting that their
    # relevant models had been found.  The gap is now read, answered or not
    # answered by the census itself, and a brand may not claim
    # `relevant-models-found` while one of its families stands open.
    correction_gaps = read_correction_gaps(route_gaps, correction_rows)
    range_gap_closure = close_range_gaps(correction_gaps, models)
    range_gaps_open = [
        {
            "gap_id": item["gap_id"], "brand": item["brand"], "family": item["family"],
            "decision_id": item["decision_id"],
            # Open *because of something*.  Either nothing in the census carries
            # the family's tokens, or the only rows that do are leads, unchecked
            # rows or rows outside the boundary -- and those are two different
            # jobs for whoever reads this.
            "reason": item.get("reason", ""),
            "rejected_candidates": item.get("rejected", []),
            "indeterminate": bool(item.get("indeterminate")),
            "candidate_rows_scanned": item.get("rows_scanned", 0),
            "candidate_rows_examined": item.get("rows_examined", 0),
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
    brands_with_open_range_gap = set(range_gap_closure["brands_with_open_range_gap"])
    brands_claiming_models_with_open_range_gap = sorted(
        {
            row["Brand"].strip()
            for row in brand_findings
            if row["Status"].strip() == "relevant-models-found"
            and brand_identity(row["Brand"]) in brands_with_open_range_gap
        }
    )
    if brands_claiming_models_with_open_range_gap:
        issues.append(RANGE_GAP_BRAND_CLAIM_ISSUE)
    if range_gap_closure["candidate_rows_rejected"]:
        # A warning, not an issue: the gap this refusal belongs to is already
        # reported open, and the brand claim over it is already refused.  What
        # this adds is the name of the row somebody may mistake for the family.
        warnings.append(RANGE_GAP_CLOSER_REJECTED_WARNING)
    if any(item.get("matched") != "yes" for item in correction_gaps):
        # The gap is in the census and the correction row that authorised it is
        # not: the removal has lost its evidence, and no reader can tell what was
        # taken out or on whose decision.
        issues.append("correction-gap-without-correction-row")

    recorded_candidate_keys = {
        frozenset((brand_identity(item["brand_a"]), brand_identity(item["brand_b"])))
        for item in brand_alias_candidates_detail
    }
    finding_routes = {
        row["Brand"].strip(): row["Route IDs"].strip()
        for row in brand_findings if row["Brand"].strip()
    }
    for left, right in brand_alias_candidates(finding_routes):
        key = frozenset((brand_identity(left), brand_identity(right)))
        if key in recorded_candidate_keys:
            continue
        routes = sorted(
            {
                route.strip()
                for brand in (left, right)
                for route in finding_routes[brand].split(",")
                if route.strip()
            }
        )
        warnings.append("brand-alias-candidate-unrecorded")
        brand_alias_candidates_detail.append(
            {"brand_a": left, "brand_b": right, "route_ids": ",".join(routes)}
        )

    segments_by_route: Counter[str] = Counter()
    for segment in unnamed_segments:
        for route_id in re.split(r"\s*,\s*", segment["Route IDs"].strip()):
            if route_id:
                segments_by_route[route_id] += 1
    for run in run_records:
        route_id = run["Route"].strip()
        declaration = run["Unnamed volume"].strip()
        expected = 0
        if declaration.startswith("recorded:") and declaration.split(":", 1)[1].isdigit():
            expected = int(declaration.split(":", 1)[1])
        elif declaration not in {"none-found", "legacy-not-recorded"}:
            issues.append("route-unnamed-volume-declaration-invalid")
            continue
        if declaration != "legacy-not-recorded" and segments_by_route[route_id] != expected:
            issues.append("route-unnamed-volume-mismatch")

    if len(boundaries) != 1:
        issues.append("category-boundary-missing")
    else:
        boundary = boundaries[0]
        if (
            not re.fullmatch(r"BND-[A-Z0-9-]+", boundary["Boundary ID"].strip())
            or not all(boundary[key].strip() for key in ("Comparison unit", "Included", "Excluded"))
            or not _basis_exists(boundary["Basis ID"].strip(), decision_log_content)
        ):
            issues.append("category-boundary-invalid")

    allowed_facets = {"product-category", "sleeper-count", "capacity", "season"}
    if not facets:
        issues.append("census-facet-plan-missing")
    for row in facets:
        if (
            row["Visible on"].strip() not in {"listing-tile", "catalogue-facet"}
            or row["Purpose"].strip() != "census-priority"
            or row["Facet"].strip() not in allowed_facets
        ):
            issues.append("census-facet-not-tile-visible")

    bands_by_name = {row["Band"].strip(): row for row in capacity_bands}
    target_band = bands_by_name.get("target")
    if not target_band:
        issues.append("target-capacity-band-missing")
    elif (
        target_band["Walk rule"].strip() != "exhaustive"
        or target_band["Terminal"].strip().lower() != "yes"
        or not _basis_exists(target_band["Basis ID"].strip(), decision_log_content)
    ):
        issues.append("target-capacity-band-not-terminal")
    if capacity_bands and not {"adjacent-lower", "adjacent-upper"} <= set(bands_by_name):
        issues.append("adjacent-capacity-band-missing")

    # A capacity written as a range bands by its lower bound, or by the nearer
    # band its span reaches; whichever it is, the row says so where the buyer
    # reads.  The third pilot recorded `Pinguin Tornado 4 Duralu` as five-person
    # from a maker's `4-5` and narrowed it out, and no rule anywhere noticed.
    band_values = {
        name: parse_band_values(row["Values"]) for name, row in bands_by_name.items()
    }
    capacity_range_rows: list[dict[str, Any]] = []
    capacity_range_band_conflicts: list[str] = []
    capacity_range_markers_missing: list[str] = []
    capacity_range_refused: list[dict[str, Any]] = []
    if any(band_values.values()):
        for row in models:
            note = row.get("Note", "")
            reading = parse_capacity_range_detail(note)
            if reading["refusals"]:
                # R3-4: reported, both refusals, rather than silently taking the
                # first pair of a dash chain.
                capacity_range_refused.append({
                    "model": " ".join(
                        part for part in (row["Brand"].strip(), row["Model"].strip(),
                                          row["Generation"].strip()) if part
                    ),
                    "reasons": list(reading["refusals"]),
                    "candidates": [list(pair) for pair in reading["candidates"]],
                })
            bounds = reading["range"]
            if not bounds:
                continue
            low, high = bounds
            decision = band_for_capacity_range(low, high, band_values)
            display = " ".join(
                part for part in (row["Brand"].strip(), row["Model"].strip(),
                                  row["Generation"].strip()) if part
            )
            capacity_range_rows.append({
                "model": display, "capacity": f"{low}\u2013{high}",
                "band": row["Census band"].strip(), "band_by_range": decision["band"],
                "lower_bound_band": decision["lower_bound_band"],
            })
            if row["Census band"].strip() != decision["band"]:
                capacity_range_band_conflicts.append(
                    f"{display}: recorded {row['Census band'].strip()}, "
                    f"capacity {low}\u2013{high} bands {decision['band']}"
                )
            if capacity_range_note_bounds(note) != (low, high):
                capacity_range_markers_missing.append(display)
    if capacity_range_band_conflicts:
        issues.append("census-band-ignores-capacity-range")
    if capacity_range_refused:
        # A note this rule refuses to read is not a failure of the census; it is
        # a row somebody has to look at, and the reader is told rather than the
        # gate being closed on them.
        warnings.append("capacity-range-note-refused")
    if capacity_range_markers_missing:
        # R3-5.  This was an issue, and it blocked the freeze gate on the third
        # pilot for all nine of its range rows -- three of which already agree
        # with the band the merge would give them.  The only writer of the marker
        # is `merge_route_reports.py`, so the only way to clear the block is a
        # full re-merge, which the project's archived route reports do not
        # survive without repair.  A gate a reader cannot clear teaches them to
        # ignore the gate.
        #
        # It stays reported, and it stops blocking.  It is not deleted either:
        # deleting it was the other option in the work order -- "accept a note
        # that already states the range in readable form" -- and every note that
        # reaches this line does state the range in readable form, because that
        # is where `low` and `high` were just read from. Accepting on that
        # condition would not weaken the check, it would remove it.
        warnings.append("capacity-range-marker-missing")

    for row in unnamed_segments:
        if (
            not re.fullmatch(r"SEG-[A-Z0-9-]+", row["Segment ID"].strip())
            or not row["Route IDs"].strip()
            or not row["Market"].strip()
            or not re.fullmatch(r"\d+(?:\s*[-–]\s*\d+)?", row["Estimated size"].strip())
            or not row["Why not enumerated"].strip()
            or not _basis_exists(row["Basis ID"].strip(), decision_log_content)
        ):
            issues.append("unnamed-segment-invalid")

    managed_markers_present = any(
        bool(section_marker_pattern(marker).search(inventory_content))
        for marker in (
            "model-catalogue-surfaces", "model-coverage", "route-report-runs",
            "route-brand-findings", "route-report-gaps", "route-report-conflicts",
            "route-reconciliation", "unnamed-segments",
        )
    )
    if managed_markers_present:
        if len(producer_rows) != 1:
            issues.append("canonical-producer-seal-missing")
        else:
            producer = producer_rows[0]
            if (
                producer["Tool"].strip() != "merge_route_reports.py"
                or not re.fullmatch(r"RUN-[0-9a-f]{12}", producer["Run ID"].strip())
                or not re.fullmatch(r"[0-9a-f]{64}(?:,[0-9a-f]{64})*", producer["Input digests"].strip())
                or not re.fullmatch(r"[0-9a-f]{64}", producer["Managed digest"].strip())
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", producer["Date"].strip())
            ):
                issues.append("canonical-producer-seal-invalid")
            else:
                def rendered(rows: list[dict[str, str]], columns: tuple[str, ...]) -> list[str]:
                    return [markdown_row(row[column] for column in columns) for row in rows]
                catalogue_rendered = rendered(
                    sorted(catalogues, key=lambda row: row["Catalogue ID"]), catalogue_columns
                )
                model_rendered = rendered(
                    sorted(models, key=model_sort_key),
                    model_columns if models and "Category fit" in models[0] else legacy_model_columns,
                )
                managed_rows = (
                    catalogue_rendered + model_rendered
                    + rendered(run_records, run_columns_present)
                    + rendered(brand_findings, brand_finding_columns)
                    + rendered(brand_alias_rows, alias_columns)
                    + rendered(correction_rows, CORRECTION_COLUMNS)
                    + rendered(route_gaps, gap_columns)
                    + rendered(route_conflicts, conflict_columns) + rendered(reconciliation, reconciliation_columns)
                    + rendered(unnamed_segments, segment_columns)
                )
                expected_digest = hashlib.sha256("\n".join(managed_rows).encode()).hexdigest()
                if producer["Managed digest"].strip() != expected_digest:
                    issues.append("canonical-producer-managed-digest-mismatch")

    catalogue_ids: set[str] = set()
    catalogue_by_id: dict[str, dict[str, str]] = {}
    binding_claims: dict[str, int] = {}
    catalogues_by_brand: dict[str, list[dict[str, str]]] = defaultdict(list)
    brand_display: dict[str, str] = {}
    for row in catalogues:
        catalogue_id = row["Catalogue ID"].strip()
        surface_type = row["Surface type"].strip()
        access = row["Access"].strip()
        claim_raw = row["Claim"].strip()
        if not catalogue_id or catalogue_id in catalogue_ids:
            issues.append("model-catalogue-id-invalid")
        if is_reserved_catalogue_id(catalogue_id):
            # `MEN-` says "lead, not enumeration".  A surface that took the
            # namespace would turn every model enumerated on it into a lead.
            issues.append("model-catalogue-id-reserved")
        catalogue_ids.add(catalogue_id)
        if surface_type not in SURFACE_TYPES:
            issues.append("model-catalogue-surface-type-invalid")
        if access not in ACCESS:
            issues.append("model-catalogue-access-invalid")
        claim = parse_surface_claim(claim_raw)
        if not claim:
            issues.append("catalogue-claim-invalid")
        if claim and claim[0] == "models" and surface_type == "manufacturer":
            binding_claims[catalogue_id] = int(claim[1])
        if not all(row[key].strip() for key in ("Brand", "Market", "Source", "Date")):
            issues.append("model-catalogue-evidence-incomplete")
        if access in BLOCKED and not row["Access reason"].strip():
            issues.append("model-catalogue-unavailable-without-reason")
        catalogue_by_id[catalogue_id] = row
        raw_brand = row["Brand"].strip()
        normalized_brand = brand_identity(raw_brand)
        brand_display.setdefault(normalized_brand, raw_brand)
        catalogues_by_brand[normalized_brand].append(row)

    model_counts: Counter[str] = Counter()
    target_counts: Counter[str] = Counter()
    # The provenance is only worth the route it names: without this, a hand-edited
    # row writes `MEN-FOO-999` for a route that never ran and buys itself
    # exemption from `model-catalogue-reference-invalid`.
    merged_route_ids = {row["Route"].strip() for row in run_records if row["Route"].strip()}
    mention_rows = 0
    line_name_flagged_rows = 0
    for row in models:
        catalogue_id = row["Catalogue ID"].strip()
        mentioned = is_mention_provenance(catalogue_id)
        if mentioned:
            # A promoted mention is a lead: it names no catalogue surface, and it
            # may never be counted as one brand's enumerated model.
            mention_rows += 1
        if line_name_note_label(row.get("Note", "")):
            line_name_flagged_rows += 1
        if not mentioned and catalogue_id not in catalogue_by_id:
            issues.append("model-catalogue-reference-invalid")
        elif not mentioned:
            raw_brand = row["Brand"].strip()
            normalized_brand = brand_identity(raw_brand)
            brand_display.setdefault(normalized_brand, raw_brand)
            brand_surfaces = catalogues_by_brand[normalized_brand]
            surface = catalogue_by_id[catalogue_id]
            if all(item["Catalogue ID"].strip() != catalogue_id for item in brand_surfaces):
                brand_surfaces.append(surface)
        if mentioned:
            # Never in a per-catalogue count, so a lead can never raise a
            # surface's recorded models or close a published-count shortfall.
            if row["Status"].strip() == "in-class-candidate":
                issues.append("mentioned-model-treated-as-candidate")
            if row["Census band"].strip() != "unknown":
                issues.append("mentioned-model-carries-a-band")
            if mention_provenance_route(catalogue_id) not in merged_route_ids:
                issues.append("mentioned-model-route-unknown")
        else:
            model_counts[catalogue_id] += 1
        band = row["Census band"].strip()
        if band not in CENSUS_BANDS:
            issues.append("census-band-invalid")
        if band == "target" and not mentioned:
            target_counts[catalogue_id] += 1
        category_fit = row.get("Category fit", "").strip()
        if not category_fit:
            issues.append("model-category-fit-missing")
        elif category_fit not in CATEGORY_FITS:
            issues.append("model-category-fit-invalid")
        if row["Status"].strip() not in MODEL_STATUSES:
            issues.append("model-status-invalid")
        if category_fit == "outside" and row["Status"].strip() == "in-class-candidate":
            issues.append("outside-boundary-model-treated-as-candidate")

    depth_by_catalogue = {row["Catalogue ID"].strip(): row for row in depth_rows}
    waivers_by_catalogue = {row["Catalogue ID"].strip(): row for row in waivers}
    target_by_catalogue = {row["Catalogue ID"].strip(): row for row in target_rows}
    shortfalls: list[dict[str, Any]] = []

    for catalogue_id, row in catalogue_by_id.items():
        if row["Access"].strip() != "accessible":
            continue
        claim_raw = row["Claim"].strip()
        if claim_raw == "not-published" and model_counts[catalogue_id] <= 3:
            depth = depth_by_catalogue.get(catalogue_id, {})
            second_id = str(depth.get("Second surface ID", "")).strip()
            gap_id = str(depth.get("Gap basis ID", "")).strip()
            attested = str(depth.get("Last page reached", "")).strip().lower() == "yes"
            # R6-5: the attestation and the surface's own scope note are two
            # statements about one fact, and this census holds both for
            # `CAT-WECHSEL` ("homepage sample only, dedicated /zelte catalogue
            # page not walked") and for `CAT-ROBENS` ("no individual model grid
            # captured") -- while attesting, for both, that the catalogue was
            # walked to the end of its list. The admission is the observation;
            # it wins, and the brand stays incomplete.
            denied = scope_denies_catalogue_walk(row.get("Alternative scope", ""))
            terminal = attested and not denied
            if attested and denied:
                issues.append("depth-attestation-contradicted-by-scope")
            second_surface = bool(second_id and second_id != "none" and second_id in catalogue_by_id)
            gap = _basis_exists(gap_id, decision_log_content)
            if gap_id.startswith("H-") and gap:
                provisional = True
            if not (terminal or second_surface or gap):
                issues.append("thin-catalogue-without-objective-depth-exit")
        claim = binding_claims.get(catalogue_id)
        if claim is not None and model_counts[catalogue_id] < claim:
            waiver = waivers_by_catalogue.get(catalogue_id, {})
            basis_id = str(waiver.get("Basis ID", "")).strip()
            visible = (
                str(waiver.get("Recorded", "")).strip() == str(model_counts[catalogue_id])
                and str(waiver.get("Published", "")).strip() == str(claim)
                and bool(str(waiver.get("Reason", "")).strip())
            )
            accepted = visible and _basis_exists(basis_id, decision_log_content)
            shortfalls.append(
                {
                    "catalogue_id": catalogue_id,
                    "recorded": model_counts[catalogue_id],
                    "published": claim,
                    "reason": str(waiver.get("Reason", "")).strip() or None,
                    "basis_id": basis_id or None,
                }
            )
            if not accepted:
                issues.append("catalogue-model-shortfall-without-basis")
            elif basis_id.startswith("H-"):
                provisional = True

    brand_reachability: dict[str, str] = {}
    for normalized_brand, surfaces in sorted(catalogues_by_brand.items()):
        brand = brand_display.get(normalized_brand, normalized_brand)
        accessible = [row for row in surfaces if row["Access"].strip() == "accessible"]
        blocked = [row for row in surfaces if row["Access"].strip() in BLOCKED]
        unchecked = [row for row in surfaces if row["Access"].strip() == "unchecked"]
        if accessible:
            status = "enumerated"
        elif blocked and len(surfaces) == 1:
            status = "route-stopped-early"
            issues.append("brand-route-stopped-early")
        elif blocked and len(blocked) == len(surfaces):
            status = "unavailable"
            warnings.append("brand-unavailable-after-alternative-surfaces")
            basis_ids = {
                depth_by_catalogue.get(row["Catalogue ID"].strip(), {}).get("Gap basis ID", "").strip()
                for row in blocked
            }
            valid_bases = {
                basis_id for basis_id in basis_ids
                if _basis_exists(basis_id, decision_log_content)
            }
            if not valid_bases:
                issues.append("brand-unavailable-without-basis")
            elif any(basis_id.startswith("H-") for basis_id in valid_bases):
                provisional = True
        elif unchecked:
            status = "unchecked"
        else:
            status = "unchecked"
        brand_reachability[brand] = status

    target_band_incomplete: list[str] = []
    for catalogue_id, row in target_by_catalogue.items():
        expected_raw = row["Expected"].strip()
        recorded_raw = row["Recorded"].strip()
        terminal = row["Terminal"].strip().lower() == "yes"
        basis_id = row["Basis ID"].strip()
        if not recorded_raw.isdigit() or int(recorded_raw) != target_counts[catalogue_id]:
            issues.append("target-band-recorded-count-mismatch")
            continue
        incomplete = not terminal
        if expected_raw.isdigit() and int(recorded_raw) < int(expected_raw):
            incomplete = True
        if incomplete:
            accepted = _basis_exists(basis_id, decision_log_content) and bool(row["Reason"].strip())
            if not accepted:
                # Name it: "some catalogue is incomplete" sends the reader
                # through forty-odd rows to find which one.
                target_band_incomplete.append(catalogue_id)
                issues.append("target-band-incomplete-without-basis")
            elif basis_id.startswith("H-"):
                provisional = True

    required_target_catalogues = {
        catalogue_id for catalogue_id, count in target_counts.items()
        if count > 0
        and catalogue_by_id.get(catalogue_id, {}).get("Access", "").strip() == "accessible"
    }
    target_band_missing = sorted(required_target_catalogues - set(target_by_catalogue))
    if target_band_missing:
        issues.append("target-band-coverage-missing")

    source_ids = {row["Registry ID"].strip() for row in registry_sources}
    if len(registry_choices) != 1:
        issues.append("reference-regression-choice-missing")
    else:
        choice = registry_choices[0]
        choice_name = choice["Choice"].strip()
        registry_id = choice["Registry ID / none"].strip()
        decision_id = choice["Decision ID"].strip()
        valid_decision = _basis_exists(decision_id, decision_log_content) and decision_id.startswith("D-")
        valid_choice = (
            choice_name in {"supplied", "none-exists"}
            and valid_decision
            and bool(choice["Note"].strip())
            and (
                (choice_name == "supplied" and registry_id in source_ids)
                or (choice_name == "none-exists" and registry_id == "none" and not source_ids)
            )
        )
        if not valid_choice:
            issues.append("reference-regression-choice-invalid")
    results_by_id = {row["Registry ID"].strip(): row for row in registry_results}
    misses_by_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in registry_misses:
        misses_by_id[row["Registry ID"].strip()].append(row)
    for registry_id in source_ids:
        result = results_by_id.get(registry_id)
        if not result:
            issues.append("reference-regression-result-missing")
            continue
        numbers = [
            result[key].strip()
            for key in ("Expected", "Recovered", "Recovered as lead", "Missing")
        ]
        if not all(number.isdigit() for number in numbers):
            issues.append("reference-regression-result-invalid")
            continue
        expected, recovered, as_lead, missing = map(int, numbers)
        # Every expected model is in exactly one of the three states, and the
        # recall number is `recovered`, which counts enumerated rows only.
        if recovered + as_lead + missing != expected:
            issues.append("reference-regression-total-mismatch")
        named = misses_by_id.get(registry_id, [])
        if len(named) != missing or any(not row["Model"].strip() or not row["Reason"].strip() for row in named):
            issues.append("reference-regression-miss-count-mismatch")
        if missing:
            basis_id = result["Basis ID"].strip()
            valid_result_basis = _basis_exists(basis_id, decision_log_content)
            valid_miss_bases = all(
                row["Basis ID"].strip() == basis_id for row in named
            )
            if not valid_result_basis or not valid_miss_bases:
                issues.append("reference-regression-miss-without-basis")
            elif basis_id.startswith("H-"):
                provisional = True

    return {
        "valid": not issues,
        "provisional": provisional,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": {
            "binding_model_claims": binding_claims,
            "catalogue_shortfalls": shortfalls,
            "brand_reachability": brand_reachability,
            "brand_alias_candidates": brand_alias_candidates_detail,
            "target_band_counts": dict(target_counts),
            "target_band_rows_missing": target_band_missing,
            "target_band_rows_incomplete": sorted(set(target_band_incomplete)),
            "reference_registry_count": len(source_ids),
            "near_miss_models": sum(
                1 for row in models
                if row["Census band"].strip() in {"adjacent-lower", "adjacent-upper"}
            ),
            "unnamed_segment_count": len(unnamed_segments),
            "census_correction_count": len(correction_rows),
            # Read back, not merely written: every family a `range` correction
            # removed, and whether the census has since enumerated it.  An open
            # one names the brand, the family and the buyer decision that
            # authorised the removal, so the reader can go and get it.
            # Every row whose capacity is a range, what the range says its band
            # is, and every row where the recorded band disagrees with it.
            "capacity_range_rows": capacity_range_rows,
            "capacity_range_band_conflicts": capacity_range_band_conflicts,
            "capacity_range_markers_missing": capacity_range_markers_missing,
            # R3-4: the notes whose number pair this rule refused to read, with
            # which refusal it was.
            "capacity_range_refused": capacity_range_refused,
            "range_gaps_open": range_gaps_open,
            "range_gaps_closed": range_gaps_closed,
            # R3-7: a gap this rule cannot decide is not an ordinary open gap.
            "range_gaps_indeterminate": range_gap_closure["indeterminate_gaps"],
            # R3-6: the brand spellings closure had to hop to find candidates.
            "range_gap_alias_brands_used": range_gap_closure["alias_brands_used"],
            # Rows seen and rows fired on, for the closure rule itself.  R3-9:
            # `scanned` is every row of the gap's brand the rule looked at,
            # `examined` only those that already carried the family's
            # distinctive tokens.  One number could not tell an empty brand from
            # a token filter that is too narrow.
            "range_gap_candidate_rows_scanned": range_gap_closure["candidate_rows_scanned"],
            "range_gap_candidate_rows_examined": range_gap_closure["candidate_rows_examined"],
            "range_gap_candidate_rows_rejected": range_gap_closure["candidate_rows_rejected"],
            "range_gap_rejected_candidates": range_gap_closure["rejected_candidates"],
            "range_gap_brands_claiming_models": brands_claiming_models_with_open_range_gap,
            "mentioned_model_rows": mention_rows,
            # A flagged row keeps its status and its candidacy; the count is here
            # so the flag is visible in the report rather than only in a note.
            "line_name_flagged_rows": line_name_flagged_rows,
        },
    }
