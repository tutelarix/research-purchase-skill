"""Semantic coverage and availability rules shared by project validators."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

try:
    from _semantic_contract import (
        BLOCKED_CATALOGUE_ACCESS, BRAND_STATUSES, CATALOGUE_ACCESS,
        MODEL_STATUSES, bounded_absence_claim, unavailability_prose_claim,
        brand_identity, compact_identity,
        is_mention_provenance,
        model_identity, mention_provenance_route, parse_markdown_cells, parse_surface_claim,
    )
except ModuleNotFoundError:
    from ._semantic_contract import (
        BLOCKED_CATALOGUE_ACCESS, BRAND_STATUSES, CATALOGUE_ACCESS,
        MODEL_STATUSES, bounded_absence_claim, unavailability_prose_claim,
        brand_identity, compact_identity,
        is_mention_provenance,
        model_identity, mention_provenance_route, parse_markdown_cells, parse_surface_claim,
    )
try:
    from _census_corrections import line_name_note_label
except ModuleNotFoundError:
    from ._census_corrections import line_name_note_label


ENUMERATION_SURFACE_TYPES = {
    "retailer-brand-facet",
    "independent-test-index",
    "industry-directory",
    "editorial-category-roundup",
    "manufacturer-directory",
    # The brand list is built from the buyer's market before any open search:
    # the national aggregator, the national distributor, then the two largest
    # national retailers.  A US-localised index returns the brands a US retailer
    # stocks, and the third pilot's buyer shops in Ukraine.
    "marketplace",
    "retailer",
    "distributor",
}
# Retail channels.  Before R1 exactly one of these existed -- `retailer-brand-facet`
# -- so "three different surface types" forced at least two non-retail surfaces.
# R1 added three more retail types and, with them, three retail channels could
# satisfy the rule on their own.  They therefore count as one type for the
# different-type rule; the ladder still requires them separately in the buyer's
# own market, which is a different rule with a different purpose.
RETAIL_CHANNEL_SURFACE_TYPES = {
    "marketplace", "retailer", "distributor", "retailer-brand-facet",
}
RETAIL_CHANNEL_DIVERSITY_TOKEN = "retail-channel"
# Surface types that count as a channel in the buyer's own market.  A retailer
# brand facet is a retailer channel under its older name, so a project that
# recorded one is not asked to relabel it.
NATIONAL_CHANNEL_SURFACE_TYPES = set(RETAIL_CHANNEL_SURFACE_TYPES)
# The ladder, as the work order writes it: (1) the national aggregator's brand
# list, (2) the national distributor's, (3) the category pages of the two
# largest national retailers.  Each class is a separate recorded surface in the
# buyer's own market, and each is named in the refusal when it is missing.  The
# counts are printed with the gate so the requirement can be argued with.
NATIONAL_LADDER_CLASSES = (
    ("national-aggregator", ("marketplace",), 1),
    ("national-distributor", ("distributor",), 1),
    ("national-retailer", ("retailer", "retailer-brand-facet"), 2),
)
# Owner-approved country set for the international enumeration step, asked once
# at intake so the buyer can add or remove.  Czechia is deliberately absent: the
# tent that was missed should have been found by searching Ukraine.
INTERNATIONAL_MARKET_SET = ("US", "UK", "DE", "IT", "PL")
#: The buyer's locale, asked together at the first gate: the market code the
#: enumeration surfaces use, the BCP-47 tag search queries are written in, and
#: the currency prices are compared in.  A4's "local market" is the first of
#: these, and A5 is why all three are one question -- a US-localised index
#: answering a transliterated query is a different market, and the third pilot's
#: five wholly missing brands are what that cost.
BUYER_LOCALE_ROWS = (
    ("market", "buyer market code"),
    ("search_language", "search language"),
    ("comparison_currency", "comparison currency"),
)
# Brand catalogue completeness: models the census holds for a brand over the
# models the maker's own catalogue publishes.  1.0 means "the maker's catalogue
# was enumerated to its end"; every brand under it is named in the gate report.
# The number is printed with the report -- a hidden constant is how the 3000 mm
# floor rule happened.
#: Field ids this check is about: what a thing costs and whether it can be had.
#: Named here rather than inferred, because "a bounded absence" is a shape many
#: honest facts have and only these two are answered by a table of shops.
AVAILABILITY_FIELD = re.compile(
    r"price|cost|availab|stock|offer|\u0446\u0456\u043d|\u043d\u0430\u044f\u0432\u043d", re.IGNORECASE | re.UNICODE
)
BRAND_CATALOGUE_COMPLETENESS_THRESHOLD = 1.0
# The two brand statuses that make a claim about the maker's catalogue, and the
# refusal each earns when the catalogue behind the claim was never enumerated.
# `relevant-models-found` says the brand's relevant models were found;
# `no-models-in-class` says the brand has none at all.  Both are claims about a
# catalogue, and both need its published count, its source and the date it was
# read -- or the honest `catalogue-not-enumerated` instead.
CATALOGUE_CLAIM_BRAND_STATUSES = {
    "relevant-models-found": "relevant-models-found-without-catalogue-enumeration",
    "no-models-in-class": "no-models-in-class-without-catalogue-enumeration",
}
ACCESS_STATUSES = {"accessible", "403", "channel-not-enumerable", "blocked-other"}
BLOCKED_ACCESS_STATUSES = BLOCKED_CATALOGUE_ACCESS
# A8: `to-order` is a fourth thing a page says and the vocabulary had no word
# for it.  Without it a tent the shop will order in becomes `out-of-stock` and
# then reads as "cannot be bought" -- and the third pilot's own finalist table
# records `\u043f\u0456\u0434 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f` for Big Agnes Bunk House 4, which is exactly this state.
OFFER_STATUSES = {
    "in-stock", "to-order", "out-of-stock", "discontinued", "not-found", "unknown",
}
#: The four states A8 asks for, and the derived token each is spelled with.
#: `not-found-in-accessible-channels` is the "could not be checked" state: some
#: relevant channel exists and would not open, so the buyer is told to look
#: himself rather than told the product is gone.
AVAILABILITY_STATES = {
    "available": "in stock",
    "to-order": "to order",
    "not-found-in-checked-channels": "not available in the channels checked",
    "not-found-in-accessible-channels": "could not be checked",
    "unknown": "no channel checked",
}
CHANNEL_TYPES = {
    "manufacturer-shop",
    "authorized-dealer",
    "retailer",
    "marketplace",
    "price-comparison",
    "used-market",
    "other",
}
CHANNEL_TYPE_ALIASES = {
    "manufacturer shop": "manufacturer-shop",
    "local retailer": "retailer",
}


def _cells(line: str) -> list[str]:
    return parse_markdown_cells(line)


def _separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells)


def section_marker_pattern(marker: str) -> "re.Pattern[str]":
    """`research-purchase:section=<marker>` that stops where the marker stops.

    C4-3. R13 fixed the two table parsers and left the same substring match in
    six other places, one of them the phase digest -- so the class was closed
    where it had been noticed and open everywhere else. This is the one matcher;
    everything that looks for a section marker asks for it here.
    """
    return re.compile(
        rf"research-purchase:section={re.escape(marker)}(?![A-Za-z0-9_-])"
    )


def _marker_line(lines: list[str], marker: str) -> int:
    """Index of the line carrying this section marker, and not a longer one.

    R12 matched the marker as a bare substring. The audit of that round swept
    all 91 shipped markers under both readings and found the fault real and the
    example wrong: the pair R12 named was a draft name that never shipped, and
    the only pair the package actually carries is `coverage-contract` /
    `coverage-contract-snapshot`, which never bit because the two live in
    different documents. So this is a guard against the class, not a fix for a
    bug anyone had hit -- which is worth saying plainly, because a comment that
    claims a scalp it did not take is how a package acquires folklore.
    """
    pattern = section_marker_pattern(marker)
    return next(
        (index for index, line in enumerate(lines) if pattern.search(line)), -1
    )


def parse_markdown_table_after_marker(content: str, marker: str) -> list[list[str]]:
    """Return data rows from the first Markdown table following a hidden marker."""
    lines = content.splitlines()
    start = _marker_line(lines, marker)
    if start < 0:
        return []
    table_lines: list[str] = []
    for line in lines[start + 1 :]:
        if line.lstrip().startswith("|"):
            table_lines.append(line)
        elif table_lines:
            break
    if len(table_lines) < 2:
        return []
    parsed = [_cells(line) for line in table_lines]
    if not _separator(parsed[1]):
        return []
    return parsed[2:]


def parse_markdown_table_with_header_after_marker(
    content: str, marker: str
) -> tuple[list[str], list[list[str]]]:
    """Return the declared header and rows; column meaning must not depend on position."""
    lines = content.splitlines()
    start = _marker_line(lines, marker)
    if start < 0:
        return [], []
    table_lines: list[str] = []
    for line in lines[start + 1 :]:
        if line.lstrip().startswith("|"):
            table_lines.append(line)
        elif table_lines:
            break
    if len(table_lines) < 2:
        return [], []
    parsed = [_cells(line) for line in table_lines]
    if not _separator(parsed[1]):
        return [], []
    return [cell.strip().lower() for cell in parsed[0]], parsed[2:]


def _summary_int(content: str, label: str) -> int | None:
    match = re.search(rf"^-[ \t\r]*{re.escape(label)}:[ \t\r]*(\d+)[ \t\r]*$", content, re.MULTILINE)
    return int(match.group(1)) if match else None


def _surface_ids(raw: str) -> set[str]:
    return {item.strip() for item in raw.split(",") if item.strip()}


def _depth_evidenced_brands(inventory_content: str) -> set[str]:
    """Brands whose maker catalogue carries a recorded depth trace.

    `models_catalogue: not-published` says the catalogue was walked to its end
    and publishes no total of its own.  That is a claim about how far someone
    walked, and the depth-evidence table is where it is proved: terminal
    pagination, the last page reached, or a second surface.  Without it the token
    is an assertion that costs nothing and closes the completeness check.
    """
    surface_header, surface_rows = parse_markdown_table_with_header_after_marker(
        inventory_content, "model-catalogue-surfaces"
    )
    depth_header, depth_rows = parse_markdown_table_with_header_after_marker(
        inventory_content, "catalogue-depth-evidence"
    )
    if not surface_header or not depth_header:
        return set()

    def column(header: list[str], name: str) -> int | None:
        return header.index(name) if name in header else None

    surface_id_index = column(surface_header, "catalogue id")
    brand_index = column(surface_header, "brand")
    depth_id_index = column(depth_header, "catalogue id")
    if surface_id_index is None or brand_index is None or depth_id_index is None:
        return set()
    evidence_indexes = [
        index for index in (
            column(depth_header, "pagination trace"),
            column(depth_header, "last page reached"),
            column(depth_header, "second surface id"),
        ) if index is not None
    ]
    evidenced_ids = {
        row[depth_id_index].strip()
        for row in depth_rows
        if len(row) == len(depth_header)
        and row[depth_id_index].strip()
        and any(row[index].strip() for index in evidence_indexes)
    }
    return {
        brand_identity(row[brand_index])
        for row in surface_rows
        if len(row) == len(surface_header) and row[surface_id_index].strip() in evidenced_ids
    }


def measured_brand_catalogue_counts(inventory_content: str) -> dict[str, dict[str, Any]]:
    """`ours N against M in the maker's catalogue`, computed from the census itself.

    A6's title is that brand completeness is *measured*, not declared, and until
    R8 both numbers were hand-authored columns that the third pilot's own brand
    table does not even have: all 84 of its brands read `not-recorded`, so the
    freeze gate had nothing to read and the truncation stayed invisible.

    Both numbers are already in the census.  `ours` is the rows it holds for the
    brand's own manufacturer surfaces; `catalogue` is the total that surface
    publishes about itself.  The measurement is the same rule the merge and the
    buyer's page use -- one comparison, three readers.

    **What a measured pair does not license.** A published `products: 34` may be
    counting accessories (`CAT-BOCAMP` says so in its own scope note), so a
    measured shortfall names a brand and never blocks a freeze on its own.  What
    blocks is a brand claiming a catalogue nobody measured at all.
    """
    from _collection_depth import census_collection_depth

    report = census_collection_depth(inventory_content)
    if report is None:
        return {}
    measured: dict[str, dict[str, Any]] = {}
    for item in report["published_count_shortfalls"]:
        measured[brand_identity(item["brand"])] = {
            "brand": item["brand"],
            "models_ours": item["recorded"],
            "models_catalogue": item["published"],
            "catalogue_id": item["catalogue_id"],
            "catalogue_source": item["catalogue_source"],
            "catalogue_checked": item["catalogue_checked"],
            "complete": False,
        }
    for item in report["catalogues_meeting_their_published_count"]:
        measured.setdefault(brand_identity(item["brand"]), {
            "brand": item["brand"],
            "models_ours": item["recorded"],
            "models_catalogue": item["published"],
            "catalogue_id": item["catalogue_id"],
            "catalogue_source": item["catalogue_source"],
            "catalogue_checked": item["catalogue_checked"],
            "complete": True,
        })
    return measured


def _validate_brand_inventory_freeze(inventory_content: str) -> dict[str, Any]:
    """Validate manufacturer enumeration and brand coverage at the E2 freeze gate."""
    issues: list[str] = []
    surfaces = parse_markdown_table_after_marker(inventory_content, "enumeration-surfaces")
    brands = parse_markdown_table_after_marker(inventory_content, "brand-coverage")

    if not surfaces:
        issues.append("enumeration-surfaces-missing")
    surface_ids: set[str] = set()
    surface_types: set[str] = set()
    markets: set[str] = set()
    accessible_surface_brand_counts: list[int] = []
    has_non_local = False
    for row in surfaces:
        if len(row) != 8:
            issues.append("enumeration-surface-row-invalid")
            continue
        surface_id, surface_type, source, market, locality, date, access, brands_found = row
        if not surface_id or surface_id in surface_ids:
            issues.append("enumeration-surface-id-invalid")
        surface_ids.add(surface_id)
        if surface_type not in ENUMERATION_SURFACE_TYPES:
            issues.append("enumeration-surface-type-invalid")
        surface_types.add(surface_type)
        if not source or not market or not date or not access or not brands_found:
            issues.append("enumeration-surface-evidence-incomplete")
        if access == "accessible":
            brand_count_match = re.fullmatch(r"(\d+)(?:\s+.+)?", brands_found)
            if brand_count_match:
                accessible_surface_brand_counts.append(int(brand_count_match.group(1)))
            else:
                issues.append("enumeration-surface-brand-count-invalid")
        markets.add(market)
        if locality == "non-local":
            has_non_local = True
        elif locality != "local":
            issues.append("enumeration-surface-locality-invalid")

    if len(surfaces) < 3:
        issues.append("enumeration-surfaces-insufficient")
    diversity_types = {
        RETAIL_CHANNEL_DIVERSITY_TOKEN if item in RETAIL_CHANNEL_SURFACE_TYPES else item
        for item in surface_types
    }
    if len(diversity_types) < 3:
        issues.append("enumeration-surface-types-not-distinct")
    if len(markets) < 2:
        issues.append("enumeration-markets-insufficient")
    if not has_non_local:
        issues.append("enumeration-non-local-missing")

    if not brands:
        issues.append("brand-coverage-empty")
    status_counts = {status: 0 for status in BRAND_STATUSES}
    seen_brands: set[str] = set()
    warnings: list[str] = []
    completeness: list[dict[str, Any]] = []
    declared_models_ours: dict[str, int] = {}
    depth_evidenced = _depth_evidenced_brands(inventory_content)
    # A6: the pair the census can compute about itself, for the brands whose
    # own maker surface publishes a total. A declared column always wins -- a
    # human who counted the maker's catalogue by hand knows something this
    # arithmetic does not -- and this fills the silence everywhere else.
    measured_counts = measured_brand_catalogue_counts(inventory_content)
    for row in brands:
        # Six columns is the pre-R1 table.  It carries no completeness data at
        # all, so every brand in it is reported as `not-recorded` rather than
        # quietly passing: an unmeasured brand must not read as a complete one.
        if len(row) == 6:
            brand, raw_surface_ids, status, triage_source, checked_date, note = row
            models_ours = models_catalogue = catalogue_source = catalogue_checked = ""
            measured = False
        elif len(row) == 10:
            (
                brand, raw_surface_ids, status, triage_source, checked_date,
                models_ours, models_catalogue, catalogue_source, catalogue_checked, note,
            ) = row
            measured = True
        else:
            issues.append("brand-coverage-row-invalid")
            continue
        if not brand or brand in seen_brands:
            issues.append("brand-name-invalid")
        seen_brands.add(brand)
        if status not in BRAND_STATUSES:
            issues.append("brand-status-invalid")
            continue
        status_counts[status] += 1
        if not _surface_ids(raw_surface_ids) or not _surface_ids(raw_surface_ids) <= surface_ids:
            issues.append("brand-surface-reference-invalid")
        if status == "no-models-in-class" and not triage_source:
            issues.append("no-models-in-class-without-source")
        if status == "out-of-category-scope" and (not triage_source or not note):
            issues.append("out-of-category-scope-without-evidence")
        if status in {"relevant-models-found", "no-models-in-class"} and not checked_date:
            issues.append("checked-brand-without-date")
        entry: dict[str, Any] = {
            "brand": brand, "status": status, "models_ours": None,
            "models_catalogue": None, "ratio": None, "state": "not-recorded",
            "catalogue_source": catalogue_source.strip() or None,
            "catalogue_checked": catalogue_checked.strip() or None,
        }
        if measured:
            ours_raw = models_ours.strip()
            catalogue_raw = models_catalogue.strip()
            if ours_raw and not ours_raw.isdigit():
                issues.append("brand-models-ours-invalid")
            elif ours_raw:
                entry["models_ours"] = int(ours_raw)
                declared_models_ours[brand] = int(ours_raw)
            # `not-published` is the same token the catalogue surface uses: the
            # maker's catalogue was walked and exposes no total of its own.  It
            # is not the same statement as `catalogue-not-enumerated`, and the
            # census may not fill the gap by counting the rows it entered.
            published_absent = catalogue_raw == "not-published"
            if catalogue_raw and not published_absent and not catalogue_raw.isdigit():
                issues.append("brand-models-catalogue-invalid")
            elif catalogue_raw and not published_absent:
                entry["models_catalogue"] = int(catalogue_raw)
            if published_absent:
                entry["models_catalogue"] = "not-published"
            if status == "catalogue-not-enumerated" and entry["models_catalogue"] is not None:
                issues.append("catalogue-not-enumerated-with-catalogue-count")
            if entry["models_catalogue"] is not None and entry["models_ours"] is None:
                issues.append("brand-models-ours-missing")
            if published_absent:
                # Visible as unmeasurable rather than quietly complete, and only
                # when the depth-evidence table shows the catalogue was walked to
                # its end.  Unproved, the token is a free pass out of the ratio.
                entry["state"] = "catalogue-count-not-published"
                entry["depth_evidence"] = brand_identity(brand) in depth_evidenced
                if not entry["depth_evidence"]:
                    issues.append("catalogue-count-not-published-without-depth-evidence")
            elif isinstance(entry["models_catalogue"], int) and entry["models_catalogue"] and entry["models_ours"] is not None:
                entry["ratio"] = entry["models_ours"] / entry["models_catalogue"]
                entry["state"] = (
                    "complete"
                    if entry["ratio"] >= BRAND_CATALOGUE_COMPLETENESS_THRESHOLD
                    else "below-threshold"
                )
            elif status == "catalogue-not-enumerated":
                entry["state"] = "catalogue-not-enumerated"
        elif status == "catalogue-not-enumerated":
            entry["state"] = "catalogue-not-enumerated"
        if entry["models_catalogue"] is None:
            # Nothing declared. The census still holds both numbers for every
            # brand whose maker surface published a total, and A6 asks for the
            # pair to be *measured* rather than waited for.
            found = measured_counts.get(brand_identity(brand))
            if found is not None:
                entry["models_ours"] = found["models_ours"]
                entry["models_catalogue"] = found["models_catalogue"]
                entry["measured_from"] = found["catalogue_id"]
                entry["catalogue_source"] = (
                    entry["catalogue_source"] or found["catalogue_source"] or None
                )
                entry["catalogue_checked"] = (
                    entry["catalogue_checked"] or found["catalogue_checked"] or None
                )
                entry["ratio"] = (
                    found["models_ours"] / found["models_catalogue"]
                    if found["models_catalogue"] else None
                )
                entry["state"] = (
                    "complete"
                    if entry["ratio"] is not None
                    and entry["ratio"] >= BRAND_CATALOGUE_COMPLETENESS_THRESHOLD
                    else "below-threshold"
                )
        # Every triaged brand, not only the ones written in a table that has the
        # columns.  A six-column pre-R1 row carries no completeness data at all,
        # so a claim made from one is a claim about a catalogue nobody walked --
        # and `no-models-in-class` is the strongest absence claim a brand row can
        # make, so it is held to the same evidence as `relevant-models-found`.
        # The honest status for either without that evidence is
        # `catalogue-not-enumerated`.
        # R8-4: read the entry, not the row.  A brand whose pair was *measured*
        # from its own manufacturer surface has a catalogue count, a source and
        # a date -- they are on the surface row, which is where the census
        # already records them -- and requiring a second table to repeat them is
        # what left all 84 of the third pilot's brands reading `not-recorded`.
        #
        # R9-1, and this is the half R8 got backwards.  A *measured* pair is
        # arithmetic over the rows this census happens to hold; it is evidence
        # that the catalogue was walked only when it says the walk reached the
        # end.  Under R8 the mere existence of a maker page that publishes a
        # number counted as proof the page had been enumerated, so a forged
        # `Husky | husky.cz | products: 90` row took Husky off the blocked list
        # carrying `ours 0 against 90`, and Coleman stopped blocking at 3 of 62
        # with a scope note saying only a handful of names ever rendered.
        # A *declared* pair is a different kind of evidence and keeps its old
        # standing: someone went and counted the maker's catalogue by hand, and
        # that is a claim a person made, not a ratio this file computed.
        measured_pair = bool(entry.get("measured_from"))
        unevidenced = (
            entry["models_catalogue"] is None
            or not str(entry["catalogue_source"] or "").strip()
            or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}", str(entry["catalogue_checked"] or "").strip()
            )
            or (measured_pair and entry["state"] != "complete")
        )
        if status in CATALOGUE_CLAIM_BRAND_STATUSES and unevidenced:
            issues.append(CATALOGUE_CLAIM_BRAND_STATUSES[status])
            entry["catalogue_claim_unevidenced"] = True
        completeness.append(entry)
    if any(item["state"] == "not-recorded" for item in completeness):
        warnings.append("brand-catalogue-completeness-not-recorded")
    # A6's teeth, and the shape of them.  A brand that was *measured* and came
    # up short is named here and does not block the freeze: a published total
    # can be counting accessories -- `CAT-BOCAMP`'s own scope note says most of
    # its 34 items are -- so refusing a freeze on that number would be refusing
    # on a number that is measuring the wrong things.  What blocks is upstream
    # and unchanged: a brand claiming a catalogue nobody measured at all.
    below = [item["brand"] for item in completeness if item["state"] == "below-threshold"]
    if below:
        warnings.append("brand-catalogue-incomplete:" + ",".join(sorted(below)))
    if any(item["state"] == "catalogue-not-enumerated" for item in completeness):
        warnings.append("brand-catalogue-not-enumerated")
    if any(item["state"] == "catalogue-count-not-published" for item in completeness):
        warnings.append("brand-catalogue-count-not-published")

    enumerated = len(brands)
    max_accessible_surface_brands_found = max(accessible_surface_brand_counts, default=0)
    if enumerated < max_accessible_surface_brands_found:
        issues.append("brand-table-smaller-than-surface-claim")
    checked = status_counts["relevant-models-found"] + status_counts["no-models-in-class"]
    unchecked = status_counts["unchecked"]
    unavailable = status_counts["channel-unavailable"]
    catalogue_not_enumerated = status_counts["catalogue-not-enumerated"]
    if unavailable:
        issues.append("channel-unavailable-blocks-inventory-freeze")
    out_of_scope = status_counts["out-of-category-scope"]
    in_scope = enumerated - out_of_scope
    expected = {
        "Enumerated total": enumerated,
        "Checked total": checked,
        "Unchecked": unchecked,
        "Channel unavailable": unavailable,
    }
    for label, actual in expected.items():
        if _summary_int(inventory_content, label) != actual:
            issues.append("brand-coverage-summary-mismatch")
            break

    if catalogue_not_enumerated and _summary_int(
        inventory_content, "Catalogue not enumerated"
    ) != catalogue_not_enumerated:
        # Checked only when the state is used, so a project written before this
        # column existed keeps validating without a summary line for zero.
        issues.append("brand-coverage-summary-mismatch")

    if out_of_scope:
        scoped_expected = {
            "Out of category scope": out_of_scope,
            "In-scope total": in_scope,
        }
        for label, actual in scoped_expected.items():
            if _summary_int(inventory_content, label) != actual:
                issues.append("brand-coverage-summary-mismatch")
                break
        enumerated_fraction = re.search(
            r"^-[ \t\r]*Enumerated coverage fraction:[ \t\r]*(\d+)[ \t\r]*/[ \t\r]*(\d+)[ \t\r]*$",
            inventory_content,
            re.MULTILINE,
        )
        in_scope_fraction = re.search(
            r"^-[ \t\r]*In-scope coverage fraction:[ \t\r]*(\d+)[ \t\r]*/[ \t\r]*(\d+)[ \t\r]*$",
            inventory_content,
            re.MULTILINE,
        )
        if not enumerated_fraction or (
            int(enumerated_fraction.group(1)), int(enumerated_fraction.group(2))
        ) != (checked, enumerated):
            issues.append("brand-enumerated-coverage-fraction-mismatch")
        if not in_scope_fraction or (
            int(in_scope_fraction.group(1)), int(in_scope_fraction.group(2))
        ) != (checked, in_scope):
            issues.append("brand-in-scope-coverage-fraction-mismatch")
    else:
        fraction = re.search(
            r"^-[ \t\r]*Coverage fraction:[ \t\r]*(\d+)[ \t\r]*/[ \t\r]*(\d+)[ \t\r]*$",
            inventory_content,
            re.MULTILINE,
        )
        if not fraction or (int(fraction.group(1)), int(fraction.group(2))) != (
            checked,
            enumerated,
        ):
            issues.append("brand-coverage-fraction-mismatch")

    basis = re.search(
        r"^-[ \t\r]*Freeze gaps (?:basis|decision) ID:[ \t\r]*([^\n]+?)[ \t\r]*$",
        inventory_content,
        re.MULTILINE,
    )
    basis_id = basis.group(1).strip() if basis else ""
    # A brand whose maker's catalogue nobody walked is open work like an
    # unchecked one: it needs the same recorded freeze basis.
    has_open_gaps = unchecked + unavailable + catalogue_not_enumerated > 0
    confirmed = bool(re.fullmatch(r"D-\d{3,}", basis_id))
    provisional = has_open_gaps and bool(re.fullmatch(r"H-\d{3,}", basis_id))
    if has_open_gaps and not (confirmed or provisional):
        issues.append("open-brand-gaps-without-decision")

    return {
        "valid": not issues,
        "provisional": provisional,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": {
            "brand_catalogue_completeness": {
                "threshold": BRAND_CATALOGUE_COMPLETENESS_THRESHOLD,
                "threshold_constant": (
                    "BRAND_CATALOGUE_COMPLETENESS_THRESHOLD in scripts/_coverage_rules.py"
                ),
                "measure": "models_ours / models_catalogue",
                "per_brand": completeness,
                "below_threshold": [
                    item["brand"] for item in completeness if item["state"] == "below-threshold"
                ],
                "catalogue_not_enumerated": [
                    item["brand"] for item in completeness
                    if item["state"] == "catalogue-not-enumerated"
                ],
                "count_not_published": [
                    item["brand"] for item in completeness
                    if item["state"] == "catalogue-count-not-published"
                ],
                "not_recorded": [
                    item["brand"] for item in completeness if item["state"] == "not-recorded"
                ],
                "claim_without_catalogue_enumeration": [
                    item["brand"] for item in completeness
                    if item.get("catalogue_claim_unevidenced")
                ],
                "count_not_published_without_depth_evidence": [
                    item["brand"] for item in completeness
                    if item["state"] == "catalogue-count-not-published"
                    and not item.get("depth_evidence")
                ],
            },
            "declared_models_ours": declared_models_ours,
            "enumeration_surface_count": len(surfaces),
            "enumeration_surface_type_count": len(surface_types),
            # The retail channels count once here; three retail surfaces are one
            # kind of look at the market, not three.
            "enumeration_surface_diversity_count": len(diversity_types),
            "retail_channel_surface_types": sorted(RETAIL_CHANNEL_SURFACE_TYPES),
            "enumeration_market_count": len(markets),
            "has_non_local_surface": has_non_local,
            "max_accessible_surface_brands_found": max_accessible_surface_brands_found,
            "freeze_gaps_basis_id": basis_id or None,
            "brand_counts": {
                "enumerated": enumerated,
                "checked": checked,
                "unchecked": unchecked,
                "channel_unavailable": unavailable,
                "catalogue_not_enumerated": catalogue_not_enumerated,
                "out_of_category_scope": out_of_scope,
                "in_scope": in_scope,
            },
            "coverage_fraction": [checked, enumerated],
            "enumerated_coverage_fraction": [checked, enumerated],
            "in_scope_coverage_fraction": [checked, in_scope],
        },
    }


CATALOGUE_ACCESS_STATUSES = CATALOGUE_ACCESS
CANDIDATE_ELIGIBILITY = {"eligible", "pending-verification", "excluded"}
RESEARCH_PRIORITIES = {"target", "watchlist", "not-prioritized"}

#: Below this many candidates a single enumeration surface says nothing: a
#: three-model list from one catalogue is a small category, not a narrow search.
CONCENTRATION_FLOOR = 5


def _leading_int(value: str) -> int | None:
    match = re.fullmatch(r"\s*(\d+)(?:\s+.+)?\s*", value)
    return int(match.group(1)) if match else None


def _normalized_identity(brand: str, model: str, generation: str = "") -> str:
    return model_identity(brand, model, generation)


def _section_content(content: str, marker: str) -> str:
    marker_text = f"research-purchase:section={marker}"
    start = content.rfind(marker_text)
    if start < 0:
        return ""
    tail = content[start:]
    next_marker = re.search(
        r"\n<!--\s*research-purchase:section=", tail[len(marker_text) :]
    )
    if not next_marker:
        return tail
    return tail[: len(marker_text) + next_marker.start()]


def _summary_text(content: str, label: str) -> str | None:
    match = re.search(
        rf"^[ \t\r]*-[ \t\r]*{re.escape(label)}:[ \t\r]*([^\n]*?)[ \t\r]*$",
        content,
        re.MULTILINE,
    )
    return match.group(1).strip() if match else None


def _contract_constraints(content: str) -> dict[str, str]:
    constraints: dict[str, str] = {}
    for row in parse_markdown_table_after_marker(content, "requirements"):
        if len(row) >= 4 and re.fullmatch(r"H-\d{3,}", row[0]):
            constraints[row[0]] = row[3]
    return constraints


def _hard_product_constraint_ids(content: str) -> set[str]:
    return {
        row[0]
        for row in parse_markdown_table_after_marker(content, "requirements")
        if len(row) >= 4
        and re.fullmatch(r"H-\d{3,}", row[0])
        and row[2].strip().lower() == "hard"
        and row[3].strip().lower() == "product"
    }


def _hard_constraint_impact_confirmations(
    decision_contract: str, decision_log: str, constraint_ids: set[str]
) -> tuple[list[str], int]:
    if not constraint_ids:
        return [], 0
    issues: list[str] = []
    decisions = set(
        re.findall(r"^###\s+(D-\d{3,})\b", decision_log, re.MULTILINE)
    )
    confirmations: set[str] = set()
    for row in parse_markdown_table_after_marker(
        decision_contract, "hard-constraint-impact-confirmations"
    ):
        if len(row) != 6:
            issues.append("hard-constraint-impact-confirmation-row-invalid")
            continue
        constraint_id, before_raw, after_raw, strongest_lost, decision_id, status = map(
            str.strip, row
        )
        if (
            status == "deferred"
            and before_raw.isdigit()
            and after_raw.isdigit()
            and (
                int(after_raw) < int(before_raw)
                or strongest_lost.strip().lower() != "none"
            )
        ):
            issues.append("hard-constraint-deferred-after-elimination")
            continue
        if (
            constraint_id not in constraint_ids
            or constraint_id in confirmations
            or not before_raw.isdigit()
            or not after_raw.isdigit()
            or int(after_raw) > int(before_raw)
            or not strongest_lost
            or decision_id not in decisions
            or status not in {"confirmed", "deferred"}
        ):
            issues.append("hard-constraint-impact-confirmation-row-invalid")
            continue
        confirmations.add(constraint_id)
    if confirmations != constraint_ids:
        issues.append("hard-constraint-impact-confirmation-missing")
    return issues, len(confirmations)


def _constraint_results(raw: str) -> dict[str, str] | None:
    if not raw.strip():
        return {}
    results: dict[str, str] = {}
    for item in raw.split(","):
        match = re.fullmatch(
            r"\s*(H-\d{3,})\s*=\s*(pass|fail|not-published)\s*", item
        )
        if not match:
            return None
        results[match.group(1)] = match.group(2)
    return results


def _hard_constraint_boundaries(content: str) -> dict[str, dict[str, Any]]:
    boundaries: dict[str, dict[str, Any]] = {}
    for row in parse_markdown_table_after_marker(content, "hard-constraint-boundaries"):
        if len(row) == 7:
            constraint_id, boundary_id, policy, accepted, excluded, edges, basis_id = row
            conditional_raw = ""
        elif len(row) == 8:
            (
                constraint_id,
                boundary_id,
                policy,
                accepted,
                excluded,
                edges,
                conditional_raw,
                basis_id,
            ) = row
        else:
            continue
        if not re.fullmatch(r"H-\d{3,}", constraint_id):
            continue
        conditional: dict[str, str] = {}
        conditional_invalid = False
        for item in conditional_raw.split(";"):
            if not item.strip():
                continue
            match = re.fullmatch(r"\s*(.+?)\s*=>\s*(.+?)\s*", item)
            if not match:
                conditional_invalid = True
                continue
            conditional[_normalized_markdown_enum(match.group(1))] = (
                _normalized_markdown_enum(match.group(2))
            )
        boundaries[constraint_id] = {
            "boundary_id": boundary_id,
            "policy": policy,
            "accepted": {_normalized_markdown_enum(item) for item in accepted.split(";") if item.strip()},
            "excluded": {_normalized_markdown_enum(item) for item in excluded.split(";") if item.strip()},
            "edges": {_normalized_markdown_enum(item) for item in edges.split(";") if item.strip()},
            "conditional": conditional,
            "conditional_invalid": conditional_invalid,
            "basis_id": basis_id,
        }
    return boundaries


def _constraint_evidence(raw: str) -> dict[str, tuple[str, str]] | None:
    if not raw.strip():
        return {}
    evidence: dict[str, tuple[str, str]] = {}
    for item in raw.split(","):
        match = re.fullmatch(
            r"\s*(H-\d{3,})@(B-[A-Z0-9-]+)=([^,]+?)\s*", item
        )
        if not match:
            return None
        evidence[match.group(1)] = (
            match.group(2),
            _normalized_markdown_enum(match.group(3)),
        )
    return evidence


def _qualified_evidence_label(raw: str) -> tuple[str, str | None]:
    marker = "+contrast:"
    if marker not in raw:
        return raw, None
    label, contrast = raw.split(marker, 1)
    return label.strip(), contrast.strip() or None


def _normalized_markdown_enum(raw: str) -> str:
    return re.sub(r"^[\s*_\x60~]+|[\s*_\x60~]+$", "", raw).strip().lower()


def _matching_reopen_record(
    content: str, *, basis_id: str, changed_fields: list[str]
) -> str | None:
    if not basis_id or not changed_fields:
        return None
    records = re.finditer(
        r"(?ms)^###\s+([DH]-\d{3,})(?:\s+[^\n]*)?\n(.*?)(?=^###\s+|^<!--\s*research-purchase:section=|\Z)",
        content,
    )
    required = set(changed_fields)
    for match in records:
        record = match.group(0)
        if not re.search(r"(?im)^-[ \t\r]*Coverage impact:[ \t\r]*reopen[ \t\r]*$", record):
            continue
        target = re.search(r"(?im)^-[ \t\r]*Reopens freeze basis:[ \t\r]*(\S+)[ \t\r]*$", record)
        fields = re.search(r"(?im)^-[ \t\r]*Changed coverage fields:[ \t\r]*(.+?)[ \t\r]*$", record)
        if not target or target.group(1) != basis_id or not fields:
            continue
        declared = {item.strip() for item in fields.group(1).split(",") if item.strip()}
        if required <= declared:
            return match.group(1)
    return None


def _field_table(content: str, marker: str) -> dict[str, str]:
    marker_text = f"research-purchase:section={marker}"
    last = content.rfind(marker_text)
    scoped = content[last:] if last >= 0 else content
    rows = parse_markdown_table_after_marker(scoped, marker)
    return {row[0].strip(): row[1].strip() for row in rows if len(row) == 2 and row[0].strip()}


def _decision_record(content: str, basis_id: str) -> str:
    match = re.search(
        rf"(?ms)^###\s+{re.escape(basis_id)}(?:\s+[^\n]*)?\n(.*?)(?=^###\s+|^<!--\s*research-purchase:section=|\Z)",
        content,
    )
    return match.group(0).strip() if match else ""


def _freeze_basis_details(
    basis_id: str | None, decision_log_content: str, *, schema_version: int
) -> tuple[dict[str, Any], list[str]]:
    details: dict[str, Any] = {
        "freeze_basis_kind": None,
        "freeze_basis_record_excerpt": None,
        "freeze_basis_user_words": None,
    }
    issues: list[str] = []
    if not basis_id or basis_id == "none":
        return details, issues
    record = _decision_record(decision_log_content, basis_id)
    details["freeze_basis_record_excerpt"] = record or None
    if basis_id.startswith("D-"):
        details["freeze_basis_kind"] = "user-decision"
    elif basis_id.startswith("H-"):
        details["freeze_basis_kind"] = "agent-hypothesis"
    if not record:
        issues.append("freeze-basis-record-missing")
        return details, issues
    if schema_version < 2:
        details["freeze_basis_user_words"] = "not-structured-legacy"
        return details, issues
    if basis_id.startswith("D-"):
        marker = "research-purchase:field=user-words"
        if marker not in record:
            issues.append("freeze-basis-user-words-missing")
        else:
            words = re.search(r"(?m)^-[ \t\r]*User(?:'s|’s)? words:[ \t\r]*(.+?)[ \t\r]*$", record)
            if words:
                details["freeze_basis_user_words"] = words.group(1).strip()
            else:
                issues.append("freeze-basis-user-words-missing")
    return details, issues


def _validate_schema_two_model_coverage(
    inventory_content: str,
    decision_contract_content: str = "",
    decision_log_content: str = "",
    *,
    schema_version: int = 2,
) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    count_errors: list[dict[str, str]] = []
    identity_matches: list[dict[str, str]] = []
    brand_rows_raw = parse_markdown_table_after_marker(inventory_content, "brand-coverage")
    catalogue_raw = parse_markdown_table_after_marker(
        inventory_content, "model-catalogue-surfaces"
    )
    model_raw = parse_markdown_table_after_marker(inventory_content, "model-coverage")
    candidate_header, candidate_raw = parse_markdown_table_with_header_after_marker(
        inventory_content, "candidate-inventory"
    )
    provenance_raw = parse_markdown_table_after_marker(
        inventory_content, "candidate-provenance"
    )

    relevant_brand_display = {
        brand_identity(row[0]): row[0]
        for row in brand_rows_raw
        if len(row) in {6, 10} and row[2] == "relevant-models-found"
    }
    relevant_brands = set(relevant_brand_display)
    catalogues: dict[str, dict[str, Any]] = {}
    by_brand: dict[str, list[dict[str, Any]]] = {}
    non_manufacturer_claims: list[dict[str, Any]] = []
    for row in catalogue_raw:
        surface_type = "manufacturer"
        if len(row) == 8:
            catalogue_id, brand, market, source, checked, access, claim_raw, reason = row
        elif len(row) == 10 and schema_version >= 4:
            (
                catalogue_id, brand, market, surface_type, source, checked, access,
                claim_raw, reason, _alternative_scope,
            ) = row
        else:
            issues.append("model-catalogue-row-invalid")
            continue
        if not re.fullmatch(r"CAT-[A-Z0-9-]+", catalogue_id) or catalogue_id in catalogues:
            issues.append("model-catalogue-id-invalid")
        if access not in CATALOGUE_ACCESS_STATUSES:
            issues.append("model-catalogue-access-invalid")
        claim_not_published = claim_raw.strip().lower() == "not-published"
        if schema_version >= 4:
            typed = parse_surface_claim(claim_raw)
            claim = (
                typed[1]
                if typed and typed[0] == "models" and surface_type == "manufacturer"
                else None
            )
            claim_valid = bool(typed)
        else:
            claim = None if claim_not_published else _leading_int(claim_raw)
            claim_valid = claim is not None or claim_not_published
        if not claim_valid:
            issues.append("model-catalogue-count-invalid")
            count_errors.append(
                {
                    "catalogue_id": catalogue_id,
                    "raw_value": claim_raw,
                    "expected_format": "typed count or not-published" if schema_version >= 4 else "leading integer + optional space and text",
                }
            )
        if not brand or not market or not source or not checked:
            issues.append("model-catalogue-evidence-incomplete")
        if access in BLOCKED_ACCESS_STATUSES and not reason:
            issues.append("model-catalogue-unavailable-without-reason")
        if access == "accessible" and claim_not_published and schema_version < 4:
            if not reason:
                issues.append("model-catalogue-not-published-without-reason")
            elif "pages:" not in reason.lower() or "cross-check:" not in reason.lower():
                issues.append("model-catalogue-not-published-without-census-evidence")
        item = {
            "id": catalogue_id,
            "brand": brand,
            "access": access,
            "surface_type": surface_type,
            "claim": claim,
            "claim_not_published": claim_not_published,
            "reason": reason,
        }
        catalogues[catalogue_id] = item
        by_brand.setdefault(brand_identity(brand), []).append(item)

    model_counts: dict[str, int] = {}
    unchecked_model_counts: dict[str, int] = {}
    in_class_models: list[tuple[str, str, str, str]] = []
    evidenced_model_identities: set[str] = set()
    evidenced_model_base_identities: set[str] = set()
    seen_model_identities: dict[str, str] = {}
    census_model_base_identities: set[str] = set()
    line_name_flagged: list[dict[str, str]] = []
    census_models_by_brand: dict[str, int] = {}
    # The lead namespace is only worth the route it names: a row that writes
    # `MEN-FOO-999` for a route that never ran would otherwise buy itself
    # exemption from `model-catalogue-reference-invalid`.
    merged_route_ids = {
        row[0].strip()
        for row in parse_markdown_table_after_marker(inventory_content, "route-report-runs")
        if row and row[0].strip()
    }
    unpublished_model_identities: dict[str, set[str]] = {}
    unpublished_model_base_identities: dict[str, set[str]] = {}
    hard_product_ids = _hard_product_constraint_ids(decision_contract_content)
    impact_issues, impact_confirmation_count = _hard_constraint_impact_confirmations(
        decision_contract_content, decision_log_content, hard_product_ids
    )
    issues.extend(impact_issues)
    hard_boundaries = _hard_constraint_boundaries(decision_contract_content)
    boundary_basis_ids = sorted(
        boundary["basis_id"] for boundary in hard_boundaries.values()
    )
    for constraint_id in hard_product_ids:
        boundary = hard_boundaries.get(constraint_id)
        if not boundary:
            issues.append("hard-constraint-boundary-missing")
        elif (
            not re.fullmatch(r"B-[A-Z0-9-]+", boundary["boundary_id"])
            or not boundary["policy"]
            or not boundary["accepted"]
            or not boundary["excluded"]
            or boundary["conditional_invalid"]
            or not set(boundary["conditional"]) <= boundary["accepted"]
            or not re.fullmatch(r"[DH]-\d{3,}", boundary["basis_id"])
        ):
            issues.append("hard-constraint-boundary-invalid")
    legacy_model_rows_without_boundary_evidence = 0
    for row in model_raw:
        legacy_row = len(row) < 10
        if legacy_row:
            legacy_model_rows_without_boundary_evidence += 1
        if len(row) == 7:
            brand, model, catalogue_id, status, source, checked, note = row
            generation = ""
            constraint_results_raw = ""
            constraint_evidence_raw = ""
        elif len(row) == 8:
            brand, model, generation, catalogue_id, status, source, checked, note = row
            constraint_results_raw = ""
            constraint_evidence_raw = ""
        elif len(row) == 9:
            (
                brand,
                model,
                generation,
                catalogue_id,
                status,
                constraint_results_raw,
                source,
                checked,
                note,
            ) = row
            constraint_evidence_raw = ""
        elif len(row) == 10:
            (
                brand,
                model,
                generation,
                catalogue_id,
                status,
                constraint_results_raw,
                constraint_evidence_raw,
                source,
                checked,
                note,
            ) = row
        elif len(row) == 11 and schema_version >= 4:
            (
                brand, model, generation, catalogue_id, status, _census_band,
                constraint_results_raw, constraint_evidence_raw, source, checked, note,
            ) = row
            legacy_row = False
        elif len(row) == 12 and schema_version >= 4:
            (
                brand, model, generation, catalogue_id, _category_fit, status,
                _census_band, constraint_results_raw, constraint_evidence_raw,
                source, checked, note,
            ) = row
            legacy_row = False
        else:
            issues.append("model-coverage-row-invalid")
            continue
        if status not in MODEL_STATUSES:
            issues.append("model-status-invalid")
            continue
        mentioned = is_mention_provenance(catalogue_id)
        if mentioned:
            # A promoted mention names no catalogue surface, so it links none:
            # it can never make a brand look enumerated.
            if status == "in-class-candidate":
                issues.append("mentioned-model-treated-as-candidate")
            if mention_provenance_route(catalogue_id) not in merged_route_ids:
                issues.append("mentioned-model-route-unknown")
        elif catalogue_id not in catalogues:
            issues.append("model-catalogue-reference-invalid")
        else:
            linked = by_brand.setdefault(brand_identity(brand), [])
            surface = catalogues[catalogue_id]
            if all(item["id"] != catalogue_id for item in linked):
                linked.append(surface)
        if not brand or not model or not source or not checked:
            issues.append("model-evidence-incomplete")
        if status in {"out-of-class", "discontinued"} and (not source or not note):
            issues.append("negative-model-status-without-evidence")
        constraint_results = _constraint_results(constraint_results_raw)
        if constraint_results is None:
            issues.append("model-hard-constraint-results-invalid")
            constraint_results = {}
        constraint_evidence = _constraint_evidence(constraint_evidence_raw)
        if constraint_evidence is None:
            issues.append("model-hard-constraint-evidence-invalid")
            constraint_evidence = {}
        evidence_complete = True
        legacy_unverified_classification = bool(
            legacy_row
            and hard_product_ids
            and status in {"in-class-candidate", "out-of-class"}
        )
        if legacy_unverified_classification:
            issues.append("legacy-class-verdict-still-present")
            evidence_complete = False
            if status == "in-class-candidate" and any(
                constraint_results.get(item) != "pass" for item in hard_product_ids
            ):
                issues.append("in-class-model-hard-constraints-unchecked")
            if status == "out-of-class" and not any(
                constraint_results.get(item) == "fail" for item in hard_product_ids
            ):
                issues.append("out-of-class-model-without-failed-product-constraint")
        if (
            status in {"in-class-candidate", "out-of-class"}
            and hard_product_ids
            and not legacy_unverified_classification
        ):
            for constraint_id in hard_product_ids:
                result = constraint_results.get(constraint_id)
                boundary = hard_boundaries.get(constraint_id)
                evidence = constraint_evidence.get(constraint_id)
                if result == "not-published":
                    if evidence:
                        issues.append("model-unpublished-hard-fact-has-boundary-evidence")
                        evidence_complete = False
                    if not re.search(r"\bopen question\s*:", note, re.IGNORECASE):
                        issues.append("model-unpublished-hard-fact-question-missing")
                        evidence_complete = False
                    continue
                if not evidence:
                    issues.append("model-hard-constraint-evidence-missing")
                    evidence_complete = False
                    continue
                boundary_id, label = evidence
                base_label, contrast = _qualified_evidence_label(label)
                expected_labels = (
                    boundary["accepted"]
                    if result == "pass" and boundary
                    else boundary["excluded"]
                    if result == "fail" and boundary
                    else set()
                )
                if (
                    not boundary
                    or boundary_id != boundary["boundary_id"]
                    or base_label not in expected_labels
                ):
                    issues.append("model-hard-constraint-evidence-mismatch")
                    evidence_complete = False
                elif (
                    base_label in boundary["conditional"]
                    and contrast != boundary["conditional"][base_label]
                ):
                    issues.append(
                        "model-hard-constraint-evidence-qualification-missing"
                    )
                    evidence_complete = False
        if status == "in-class-candidate" and hard_product_ids and not legacy_unverified_classification:
            if any(
                constraint_results.get(item) not in {"pass", "not-published"}
                for item in hard_product_ids
            ):
                issues.append("in-class-model-hard-constraints-unchecked")
        if status == "out-of-class" and hard_product_ids and not legacy_unverified_classification:
            if not any(constraint_results.get(item) == "fail" for item in hard_product_ids):
                issues.append("out-of-class-model-without-failed-product-constraint")
        identity = _normalized_identity(brand, model, generation)
        base_identity = _normalized_identity(brand, model)
        census_model_base_identities.add(base_identity)
        unpublished_ids = {
            constraint_id
            for constraint_id, result in constraint_results.items()
            if result == "not-published"
        }
        if unpublished_ids:
            unpublished_model_identities[identity] = unpublished_ids
            unpublished_model_base_identities.setdefault(base_identity, set()).update(
                unpublished_ids
            )
        raw_identity = f"{brand} {model} {generation}".strip()
        if identity in seen_model_identities:
            issues.append("model-identity-duplicate")
            identity_matches.append(
                {
                    "normalized_identity": identity,
                    "first": seen_model_identities[identity],
                    "duplicate": raw_identity,
                }
            )
        else:
            seen_model_identities[identity] = raw_identity
        if evidence_complete and status == "in-class-candidate":
            evidenced_model_identities.add(identity)
            evidenced_model_base_identities.add(_normalized_identity(brand, model))
        effective_status = "unchecked" if legacy_unverified_classification else status
        line_name_label = line_name_note_label(note)
        if line_name_label:
            # The name may collapse several products into one title.  The row
            # keeps its status and its candidacy -- the owner's decision of
            # 2026-08-20 -- and the flag is reported so the reader can act on it
            # or disagree with it.
            line_name_flagged.append({
                "identity": identity,
                "model": f"{brand} {model}".strip(),
                "pattern": line_name_label,
                "status": effective_status,
            })
        if mentioned or effective_status == "unchecked":
            # A promoted lead is a model whose data nobody collected yet, and it
            # is counted as exactly that.  It is not a special category and it
            # earns no exemption at the freeze gate: it joins the ordinary
            # data-collection queue, and the blocker and unknown-value machinery
            # decides its fate like any other model's.
            unchecked_model_counts[catalogue_id] = unchecked_model_counts.get(catalogue_id, 0) + 1
        else:
            model_counts[catalogue_id] = model_counts.get(catalogue_id, 0) + 1
        if not mentioned:
            # `models_ours` counts the rows this census holds for the brand,
            # whatever their verdict.  A promoted mention is not one of them --
            # nobody enumerated it.
            census_models_by_brand[brand_identity(brand)] = (
                census_models_by_brand.get(brand_identity(brand), 0) + 1
            )
        if effective_status == "in-class-candidate":
            in_class_models.append((brand, model, generation, catalogue_id))

    if line_name_flagged:
        # A visible flag, not a removal: the reader sees the rows the detector
        # doubts and decides, and the enumeration task is raised beside them.
        warnings.append("model-name-looks-like-a-product-line")

    for row in brand_rows_raw:
        # Measured, not asserted: `models_ours` has to equal the model rows the
        # census actually holds for that brand.  Promoted mentions are excluded
        # from the count, so a lead can never inflate a brand's half of the
        # completeness ratio.
        if len(row) != 10 or not row[5].strip().isdigit():
            continue
        if int(row[5].strip()) != census_models_by_brand.get(brand_identity(row[0]), 0):
            issues.append("brand-models-ours-mismatch")

    for row in parse_markdown_table_after_marker(inventory_content, "census-corrections"):
        # A correction removes model rows, not the enumeration behind them.  The
        # brand was still opened on a real catalogue surface -- the correction
        # row names it -- and the route gap records what is left to recover.
        # Without this the last resolved row would make an enumerated brand look
        # like one nobody ever checked.
        if len(row) == 10 and row[6] in catalogues:
            linked = by_brand.setdefault(brand_identity(row[2]), [])
            if all(item["id"] != row[6] for item in linked):
                linked.append(catalogues[row[6]])

    # R17-2.1: `relevant-models-found` is a claim about the maker's own
    # catalogue, and this asks the one question nobody asked -- whether the
    # surface behind it was the maker's.
    #
    # Ten of the motorcycle run's eleven checked brands carried the status with
    # an independent review index as their catalogue source: the agent recorded
    # `manufacturer catalogue not walked in this pass` in its own reason column
    # and the brand still read as checked. Every one of the twenty-five
    # candidates then came from a single editorial roundup, while a 194-row
    # census produced none, and nothing anywhere said so. The rule was already
    # written down one table above -- "Only `models: N` from a manufacturer
    # surface binds coverage" -- and nothing read it.
    #
    # A blocked maker page is a different statement and keeps its own status;
    # what this refuses is the silent substitution of somebody else's list.
    for identity, display in sorted(relevant_brand_display.items()):
        rows = by_brand.get(identity) or []
        if not rows:
            # A brand with no catalogue row at all is a different fault, and
            # `relevant-brand-without-model-coverage` below already names it.
            continue
        # The question is whose list was walked, not whether the walk got
        # through. A maker page that refuses is a recorded state this package
        # already handles, and demanding access here failed a fixture whose
        # twenty-one manufacturer catalogues were all blocked -- which is a
        # different fault with a different name. What has no name until now is
        # a brand triaged from somebody else's index.
        if not any(
            str(row.get("surface_type") or "").strip().casefold() == "manufacturer"
            for row in rows
        ):
            issues.append("relevant-models-found-without-manufacturer-surface")
            non_manufacturer_claims.append(
                {
                    "brand": display,
                    "surface_types": sorted(
                        {str(row.get("surface_type") or "") for row in rows}
                    ),
                    "catalogues": sorted(str(row["id"]) for row in rows),
                }
            )


    catalogue_unavailable = 0
    catalogues_enumerated = 0
    catalogues_with_published_claim = 0
    unchecked_catalogues = 0
    per_brand_coverage: list[dict[str, Any]] = []
    for brand_key in sorted(relevant_brands):
        brand = relevant_brand_display[brand_key]
        surfaces = by_brand.get(brand_key, [])
        accessible = [item for item in surfaces if item["access"] == "accessible"]
        unavailable = [item for item in surfaces if item["access"] in BLOCKED_ACCESS_STATUSES]
        unchecked = [item for item in surfaces if item["access"] == "unchecked"]
        if not surfaces or (not accessible and not unavailable):
            issues.append("relevant-brand-without-model-coverage")
        if unchecked:
            unchecked_catalogues += len(unchecked)
        if unavailable and not accessible:
            catalogue_unavailable += 1
            coverage: str = "not-evaluated-catalogue-unavailable"
        elif accessible:
            ratios: list[str] = []
            for item in accessible:
                actual = model_counts.get(item["id"], 0)
                unchecked_actual = unchecked_model_counts.get(item["id"], 0)
                claim = item["claim"]
                if claim is not None and actual + unchecked_actual < claim:
                    issues.append("model-table-smaller-than-catalogue-claim")
                denominator = (
                    "not-published"
                    if item["claim_not_published"]
                    else str(claim if claim is not None else "?")
                )
                ratios.append(
                    f"{actual}/{denominator}"
                    + (f" (+{unchecked_actual} unchecked)" if unchecked_actual else "")
                )
            catalogues_enumerated += 1
            catalogues_with_published_claim += sum(
                1 for item in accessible if item["claim"] is not None
            )
            coverage = ", ".join(ratios)
        else:
            coverage = "unchecked"
        per_brand_coverage.append({"brand": brand, "model_coverage_fraction": coverage})

    candidates: dict[str, dict[str, str]] = {}
    candidate_identity: dict[str, str] = {}
    candidate_base_identity: dict[str, list[str]] = {}
    invalid_candidate_ids: set[str] = set()
    candidate_identity_ambiguities: list[dict[str, str]] = []
    known_constraints = _contract_constraints(decision_contract_content)
    for row in candidate_raw:
        if candidate_header and len(row) != len(candidate_header):
            issues.append("candidate-row-width-unexpected")
            continue
        if len(row) < 11:
            issues.append("candidate-row-invalid")
            continue
        header_index = {name: index for index, name in enumerate(candidate_header)}
        def candidate_cell(name: str, fallback: int) -> str:
            index = header_index.get(name, fallback)
            return row[index] if index < len(row) else ""
        candidate_id = candidate_cell("id", 0)
        brand = candidate_cell("brand", 1)
        model = candidate_cell("model", 2)
        generation = candidate_cell("generation", 4)
        identity = _normalized_identity(brand, model, generation)
        base_identity = _normalized_identity(brand, model)
        if not candidate_id or candidate_id in candidates:
            issues.append("candidate-identity-duplicate")
            invalid_candidate_ids.add(candidate_id)
        if identity in candidate_identity:
            issues.append("candidate-identity-duplicate")
            prior_id = candidate_identity[identity]
            prior = candidates.get(prior_id, {})
            invalid_candidate_ids.update({candidate_id, prior_id})
            identity_matches.append(
                {
                    "normalized_identity": identity,
                    "first": f"{prior.get('brand', '')} {prior.get('model', '')}".strip(),
                    "duplicate": f"{brand} {model} {generation}".strip(),
                }
            )
        base_matches = candidate_base_identity.get(base_identity, [])
        for prior_id in base_matches:
            prior = candidates[prior_id]
            if not generation or not prior.get("generation"):
                issues.append("candidate-generation-missing-or-ambiguous")
                invalid_candidate_ids.update({candidate_id, prior_id})
                candidate_identity_ambiguities.append(
                    {
                        "normalized_base_identity": base_identity,
                        "first_candidate_id": prior_id,
                        "first_generation": prior.get("generation", ""),
                        "second_candidate_id": candidate_id,
                        "second_generation": generation,
                    }
                )
        eligibility = _normalized_markdown_enum(candidate_cell("eligibility", 8))
        review_state = _normalized_markdown_enum(candidate_cell("review state", 10))
        if eligibility not in CANDIDATE_ELIGIBILITY:
            issues.append("candidate-eligibility-invalid")
        if "research priority" in candidate_header and len(row) == len(candidate_header):
            priority_index = candidate_header.index("research priority") if "research priority" in candidate_header else 9
            failed_index = candidate_header.index("failed constraint ids") if "failed constraint ids" in candidate_header else 11
            reason_index = candidate_header.index("exclusion/reserve reason") if "exclusion/reserve reason" in candidate_header else 12
            research_priority = _normalized_markdown_enum(row[priority_index])
            failed_constraints = row[failed_index]
            reason = row[reason_index]
        elif len(row) == 12:
            research_priority = ""
            failed_constraints = row[10]
            reason = row[11]
        else:
            research_priority = ""
            failed_constraints = ""
            reason = row[10]
        if research_priority and research_priority not in RESEARCH_PRIORITIES:
            issues.append("candidate-research-priority-invalid")
        candidates[candidate_id] = {
            "id": candidate_id,
            "brand": brand,
            "model": model,
            "generation": generation,
            "eligibility": eligibility,
            "review_state": review_state,
            "research_priority": research_priority,
            "failed_constraints": failed_constraints,
            "reason": reason,
        }
        candidate_identity[identity] = candidate_id
        candidate_base_identity.setdefault(base_identity, []).append(candidate_id)
        if identity not in seen_model_identities and base_identity not in census_model_base_identities:
            issues.append("candidate-without-census-row")

    unpublished_candidate_ids: set[str] = set()
    for identity, constraint_ids in unpublished_model_identities.items():
        candidate_id = candidate_identity.get(identity)
        if not candidate_id:
            continue
        unpublished_candidate_ids.add(candidate_id)
        candidate = candidates[candidate_id]
        if candidate["eligibility"] != "pending-verification":
            issues.append("unpublished-hard-fact-candidate-not-pending")
        if candidate["review_state"] != "needs-spec-check":
            issues.append("unpublished-hard-fact-review-state-invalid")
        if any(
            item.strip() in constraint_ids
            for item in candidate["failed_constraints"].split(",")
            if item.strip()
        ):
            issues.append("unpublished-hard-fact-recorded-as-failed")

    target_hard_class_total = 0
    target_hard_class_ready = 0
    for candidate in candidates.values():
        if candidate["research_priority"] == "target":
            target_hard_class_total += 1
            identity = _normalized_identity(
                candidate["brand"], candidate["model"], candidate["generation"]
            )
            base_identity = _normalized_identity(candidate["brand"], candidate["model"])
            if (
                identity not in evidenced_model_identities
                and base_identity not in evidenced_model_base_identities
            ):
                issues.append("target-hard-class-evidence-missing")
            else:
                target_hard_class_ready += 1
        if candidate["eligibility"] != "excluded":
            continue
        failed_ids = {
            value.strip()
            for value in candidate["failed_constraints"].split(",")
            if value.strip()
        }
        valid_exclusion = bool(failed_ids) and all(
            known_constraints.get(value) in {"product", "non-functional"}
            for value in failed_ids
        )
        if not valid_exclusion:
            issues.append("candidate-excluded-without-verified-constraint")
            issues.append("candidate-excluded-before-product-or-nonfunctional-check")

    provenance: dict[str, dict[str, str]] = {}
    for row in provenance_raw:
        if len(row) != 5:
            issues.append("candidate-provenance-row-invalid")
            continue
        candidate_id, first_step, first_source, source_catalogues, identity_key = row
        if candidate_id in provenance or candidate_id not in candidates:
            issues.append("candidate-provenance-id-invalid")
        if first_step not in {"E2", "E2.1"}:
            issues.append("candidate-first-seen-step-invalid")
        provenance[candidate_id] = {
            "first_step": first_step,
            "first_source": first_source,
            "source_catalogues": source_catalogues,
            "identity_key": identity_key,
        }

    # A1 in note 116. Twenty-five candidates, one editorial roundup, and a
    # 194-row census that produced none of them. The run wrote the concentration
    # into a report and froze the list anyway. No count of models can show this
    # fault -- a list can be long and still inherit one surface's blind spots --
    # only the spread of where each candidate was first seen can, which is the
    # column below.
    #
    # Two numbers here are choices, and both are stated rather than tuned. The
    # floor: under five candidates a single source is unremarkable and a share
    # is noise. The share: above four fifths, whatever second surface was walked
    # has contributed too little to have changed the shape of the list, which is
    # the thing the freeze is about to seal.
    # The population is every candidate with a provenance row, blank source or
    # not, so emptying the column cannot shrink the denominator quietly; a blank
    # is its own finding instead. Surfaces are compared case-folded: `Bennetts`
    # and `bennetts` are one list, and an audit drove the share from 25/25 to
    # 13/25 by respelling half the rows.
    provenance_candidates = [
        candidate_id for candidate_id in provenance if candidate_id in candidates
    ]
    first_sources = [
        provenance[candidate_id]["first_source"].strip().casefold()
        for candidate_id in provenance_candidates
        if provenance[candidate_id]["first_source"].strip()
    ]
    if len(first_sources) != len(provenance_candidates):
        issues.append("candidate-first-source-missing")
    dominant_surface = ""
    dominant_count = 0
    for surface in sorted(set(first_sources)):
        count = first_sources.count(surface)
        if count > dominant_count:
            dominant_count = count
            dominant_surface = next(
                provenance[candidate_id]["first_source"].strip()
                for candidate_id in provenance_candidates
                if provenance[candidate_id]["first_source"].strip().casefold() == surface
            )
    provenance_concentrated = (
        len(provenance_candidates) >= CONCENTRATION_FLOOR
        and dominant_count * 5 > len(provenance_candidates) * 4
    )
    if provenance_concentrated:
        issues.append("candidates-concentrated-in-one-enumeration-surface")

    matched_existing = 0
    new_candidates = 0
    new_priority_counts = {priority: 0 for priority in RESEARCH_PRIORITIES}
    per_brand_delta: list[dict[str, Any]] = []
    brand_delta: dict[str, dict[str, int | str]] = {
        brand_key: {
            "brand": relevant_brand_display[brand_key], "new": 0,
            "matched_existing": 0,
        }
        for brand_key in relevant_brands
    }
    for brand, model, generation, catalogue_id in in_class_models:
        candidate_id = candidate_identity.get(
            _normalized_identity(brand, model, generation)
        )
        if not candidate_id and not generation:
            matches = candidate_base_identity.get(_normalized_identity(brand, model), [])
            if len(matches) == 1:
                candidate_id = matches[0]
            elif len(matches) > 1:
                issues.append("in-class-model-generation-ambiguous")
        if not candidate_id:
            issues.append("in-class-model-missing-candidate")
            continue
        if candidate_id in invalid_candidate_ids:
            continue
        candidate = candidates[candidate_id]
        item = provenance.get(candidate_id)
        if not item:
            issues.append("in-class-candidate-missing-provenance")
            continue
        if catalogue_id not in {
            value.strip() for value in item["source_catalogues"].split(",") if value.strip()
        }:
            issues.append("candidate-catalogue-confirmation-missing")
        if item["first_step"] == "E2.1":
            new_candidates += 1
            priority = candidate["research_priority"]
            if priority not in RESEARCH_PRIORITIES:
                issues.append("e21-candidate-research-priority-missing")
            else:
                new_priority_counts[priority] += 1
            if item["first_source"] != catalogue_id:
                issues.append("e21-first-source-invalid")
            brand_key = brand_identity(brand)
            if brand_key in brand_delta:
                brand_delta[brand_key]["new"] = int(brand_delta[brand_key]["new"]) + 1
        else:
            matched_existing += 1
            brand_key = brand_identity(brand)
            if brand_key in brand_delta:
                brand_delta[brand_key]["matched_existing"] = int(
                    brand_delta[brand_key]["matched_existing"]
                ) + 1
    per_brand_delta = [brand_delta[brand] for brand in sorted(brand_delta)]

    checks = parse_availability_checks([inventory_content])
    checks_by_model: dict[str, list[dict[str, str]]] = {}
    for check in checks:
        checks_by_model.setdefault(check["model"], []).append(check)
    candidate_readiness: list[dict[str, str]] = []
    for candidate in candidates.values():
        model_key = f"{candidate['brand']} {candidate['model']}".strip()
        model_checks = checks_by_model.get(model_key, []) or checks_by_model.get(
            candidate["model"], []
        )
        if not model_checks:
            readiness = "unknown"
        else:
            derived = derive_availability(model_checks)
            readiness = "ready" if derived == "available" else "pending-verification"
        candidate_readiness.append(
            {"candidate_id": candidate["id"], "channel_readiness": readiness}
        )

    terminal_catalogues = sum(
        1 for item in catalogues.values() if item["access"] != "unchecked"
    )
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": {
            "census_models_by_brand": dict(sorted(census_models_by_brand.items())),
            "line_name_flagged_models": line_name_flagged,
            "triaged_relevant_brands": len(relevant_brands),
            "catalogues_terminal_count": terminal_catalogues,
            "catalogues_enumerated": catalogues_enumerated,
            "unchecked_catalogue_count": unchecked_catalogues,
            "catalogue_unavailable_count": catalogue_unavailable,
            "catalogue_coverage_fraction": f"{catalogues_enumerated}/{len(relevant_brands)}",
            "catalogues_with_published_claim": (
                f"{catalogues_with_published_claim}/{catalogues_enumerated}"
            ),
            "model_metric_semantics": "boundary-evidence-v1",
            "legacy_model_rows_without_boundary_evidence": (
                legacy_model_rows_without_boundary_evidence
            ),
            "hard_constraint_boundary_basis_ids": boundary_basis_ids,
            "hard_constraint_impact_confirmations": impact_confirmation_count,
            "target_class_evidence_readiness": (
                f"{target_hard_class_ready}/{target_hard_class_total}"
            ),
            "model_rows_total": len(model_raw),
            "census_rows_total": len(model_raw),
            "classified_rows_total": sum(model_counts.values()),
            "candidate_provenance_rows_read": len(provenance_candidates),
            "candidate_enumeration_surfaces": len(set(first_sources)),
            "dominant_enumeration_surface": dominant_surface or None,
            "dominant_enumeration_surface_share": (
                f"{dominant_count}/{len(provenance_candidates)}"
                if provenance_candidates else "0/0"
            ),
            "candidates_without_a_recorded_first_source": (
                len(provenance_candidates) - len(first_sources)
            ),
            "candidates_from_a_single_surface": (
                dominant_count if provenance_concentrated else 0
            ),
            "candidates_with_census_provenance": sum(
                1 for item in candidates.values()
                if _normalized_identity(item["brand"], item["model"], item["generation"]) in seen_model_identities
                or _normalized_identity(item["brand"], item["model"]) in census_model_base_identities
            ),
            "models_class_evidenced_total": sum(model_counts.values()),
            "models_without_class_evidence_total": sum(unchecked_model_counts.values()),
            "models_with_unpublished_hard_facts_total": len(
                unpublished_model_identities
            ),
            "pending_candidates_with_unpublished_hard_facts_total": len(
                unpublished_candidate_ids
            ),
            "has_open_model_gaps": bool(sum(unchecked_model_counts.values())),
            "model_catalogue_count_errors": count_errors,
            "catalogue_claims_without_manufacturer_surface": non_manufacturer_claims,
            "per_brand_model_coverage": per_brand_coverage,
            "new_class_evidenced_candidate_count": new_candidates,
            "new_target_class_evidenced_candidate_count": new_priority_counts["target"],
            "new_watchlist_class_evidenced_candidate_count": new_priority_counts["watchlist"],
            "new_not_prioritized_class_evidenced_candidate_count": (
                new_priority_counts["not-prioritized"]
            ),
            "matched_existing_class_evidenced_candidate_count": matched_existing,
            "candidate_delta_review_required": (
                len(relevant_brands) > 2
                and terminal_catalogues >= len(relevant_brands)
                and new_priority_counts["target"] <= 2
            ),
            "per_brand_candidate_delta": per_brand_delta,
            "candidate_readiness": candidate_readiness,
            "identity_matches_after_normalization": identity_matches,
            "candidate_identity_ambiguities": candidate_identity_ambiguities,
        },
    }


def _triage_yield(inventory_content: str) -> dict[str, int] | None:
    rows = parse_markdown_table_after_marker(inventory_content, "triage-yield")
    if not rows or len(rows[-1]) != 4:
        return None
    _, brand_ids, candidate_ids, unchecked = rows[-1]
    unchecked_count = _leading_int(unchecked)
    if unchecked_count is None:
        return None
    return {
        "brand_count": len([item for item in brand_ids.split(",") if item.strip()]),
        "candidates_added": len(
            [item for item in candidate_ids.split(",") if item.strip() and item.strip() != "none"]
        ),
        "unchecked_remaining": unchecked_count,
    }


def validate_inventory_freeze(
    inventory_content: str,
    *,
    schema_version: int = 1,
    decision_contract_content: str = "",
    decision_log_content: str = "",
) -> dict[str, Any]:
    """Validate the brand gate and, for schema 2, model-level E2.1 coverage."""
    base = _validate_brand_inventory_freeze(inventory_content)
    issues = list(base["issues"])
    base_warnings = list(base.get("warnings", []))
    details = dict(base["details"])
    basis_details, basis_issues = _freeze_basis_details(
        details.get("freeze_gaps_basis_id"),
        decision_log_content,
        schema_version=schema_version,
    )
    details.update(basis_details)
    issues.extend(basis_issues)

    if schema_version >= 2:
        model_report = _validate_schema_two_model_coverage(
            inventory_content, decision_contract_content, decision_log_content,
            schema_version=schema_version,
        )
        issues.extend(model_report["issues"])
        warnings = base_warnings + list(model_report.get("warnings", []))
        details.update(model_report["details"])
        if schema_version >= 4:
            try:
                from _census_contract import validate_schema_four_census_contract
            except ModuleNotFoundError:
                from ._census_contract import validate_schema_four_census_contract
            census_contract = validate_schema_four_census_contract(
                inventory_content, decision_log_content
            )
            issues.extend(census_contract["issues"])
            warnings.extend(census_contract.get("warnings", []))
            details["schema_four_census_contract"] = census_contract["details"]
            model_gaps_contract_provisional = bool(census_contract.get("provisional"))
            issues = [issue for issue in issues if issue != "channel-unavailable-blocks-inventory-freeze"]
        else:
            model_gaps_contract_provisional = False
        has_open_model_gaps = bool(details.get("has_open_model_gaps"))
        gap_basis_id = str(details.get("freeze_gaps_basis_id") or "")
        if has_open_model_gaps and not re.fullmatch(r"[DH]-\d{3,}", gap_basis_id):
            issues.append("open-model-gaps-without-decision")
        model_gaps_provisional = has_open_model_gaps and bool(
            re.fullmatch(r"H-\d{3,}", gap_basis_id)
        )
        boundary_provisional = any(
            re.fullmatch(r"H-\d{3,}", value)
            for value in details.get("hard_constraint_boundary_basis_ids", [])
        )
        current_contract = _field_table(decision_contract_content, "coverage-contract")
        snapshot = _field_table(inventory_content, "coverage-contract-snapshot")
        snapshot_section = _section_content(inventory_content, "coverage-contract-snapshot")
        snapshot_basis = _summary_text(snapshot_section, "Freeze basis ID") or ""
        snapshot_date = _summary_text(snapshot_section, "Freeze date") or ""
        details["coverage_snapshot_basis_id"] = snapshot_basis or None
        details["coverage_snapshot_date"] = snapshot_date or None
        if not re.fullmatch(r"[DH]-\d{3,}", snapshot_basis) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}", snapshot_date
        ):
            issues.append("coverage-snapshot-metadata-missing")
        # A row the *template* gained is not a scope the buyer changed. An empty
        # value adds nothing to the contract, so a field present on one side,
        # absent from the other and blank where it is present is a migration,
        # not a reopen. Without this, adding `Search language` to the template
        # reopens coverage on every project already frozen -- the hazard this
        # package recorded when `Buyer market code` was added and did not fix.
        for key in set(current_contract) | set(snapshot):
            if key in current_contract and key not in snapshot and not current_contract[key].strip():
                snapshot = {**snapshot, key: current_contract[key]}
        if current_contract and snapshot and current_contract != snapshot:
            changed_fields = sorted(
                key
                for key in set(current_contract) | set(snapshot)
                if current_contract.get(key) != snapshot.get(key)
            )
            reopen_id = _matching_reopen_record(
                decision_log_content,
                basis_id=snapshot_basis,
                changed_fields=changed_fields,
            )
            details["coverage_contract_changed_fields"] = changed_fields
            details["coverage_reopen_decision_id"] = reopen_id
            if not reopen_id:
                issues.append("criterion-added-after-freeze-without-reopen")
        details["triage_yield"] = _triage_yield(inventory_content)
        if details["triage_yield"] is None:
            warnings.append("triage-yield-not-recorded")
    else:
        warnings = base_warnings
        model_gaps_provisional = False
        boundary_provisional = False
        model_gaps_contract_provisional = False

    return {
        "valid": not issues,
        "provisional": (
            base.get("provisional", False)
            or model_gaps_provisional
            or boundary_provisional
            or model_gaps_contract_provisional
        ),
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": details,
    }


def parse_availability_checks(contents: list[str]) -> list[dict[str, str]]:
    """Parse and merge availability-check rows from applicable canonical notes."""
    checks: list[dict[str, str]] = []
    keys = (
        "model",
        "channel_id",
        "channel_type",
        "source",
        "relevant",
        "access_status",
        "offer_status",
        "checked",
        "user_help",
        "relevance_evidence",
    )
    for content in contents:
        for row in parse_markdown_table_after_marker(content, "availability-checks"):
            if len(row) == len(keys) - 1:
                row = [*row, ""]
            if len(row) == len(keys):
                item = dict(zip(keys, row))
                item["channel_type"] = CHANNEL_TYPE_ALIASES.get(
                    item["channel_type"], item["channel_type"]
                )
                checks.append(item)
    return checks


def derive_availability(checks: list[dict[str, str]]) -> str:
    """Derive a bounded evidence status; never claim universal unavailability.

    A8, four states in one order: what a shop has, what a shop will get, what
    nobody could look at, and what nobody found.  `to-order` sits above the
    blocked case deliberately -- a channel that told us it will order the thing
    in has answered the buyer's question, whatever a second channel did.
    """
    relevant = [item for item in checks if item.get("relevant", "").lower() in {"yes", "true"}]
    if not relevant:
        return "unknown"
    accessible = [
        item for item in relevant if item.get("access_status") == "accessible"
    ]
    if any(item.get("offer_status") == "in-stock" for item in accessible):
        return "available"
    if any(item.get("offer_status") == "to-order" for item in accessible):
        return "to-order"
    # Twice in the third pilot a page that would not open became "cannot be
    # bought", and the buyer found Gemini 210 and Ancona 4.0 in seconds. This
    # branch is the one that must never collapse into the next one.
    if any(item.get("access_status") in BLOCKED_ACCESS_STATUSES for item in relevant):
        return "not-found-in-accessible-channels"
    return "not-found-in-checked-channels"


def availability_basis(checks: list[dict[str, str]]) -> str:
    """The "how established" line that travels beside the state.

    A state with no basis is the same claim the third pilot made twice.  This
    says which channels were looked at, which would not open, and what each
    said -- so `could not be checked` reads as an instruction rather than as a
    verdict.
    """
    relevant = [item for item in checks if item.get("relevant", "").lower() in {"yes", "true"}]
    if not relevant:
        return "no relevant channel was checked"
    parts: list[str] = []
    for item in relevant:
        access = item.get("access_status", "")
        channel = item.get("channel_id", "") or item.get("channel_type", "")
        if access in BLOCKED_ACCESS_STATUSES:
            parts.append(f"{channel}: page exists, access {access} \u2014 check it yourself")
        else:
            parts.append(f"{channel}: {item.get('offer_status', '')}")
    return "; ".join(parts)


def validate_availability_review(
    contents: list[str], buyer_notes: Sequence[str] = ()
) -> dict[str, Any]:
    """Validate channel rows and return derived availability by exact model/SKU."""
    checks = parse_availability_checks(contents)
    issues: list[str] = []
    by_model: dict[str, list[dict[str, str]]] = {}
    seen_channels: set[tuple[str, str]] = set()
    for item in checks:
        model = item["model"]
        key = (model, item["channel_id"])
        if not model or not item["channel_id"] or key in seen_channels:
            issues.append("availability-channel-id-invalid")
        seen_channels.add(key)
        if item["access_status"] not in ACCESS_STATUSES:
            issues.append("availability-access-status-invalid")
        if item["offer_status"] not in OFFER_STATUSES:
            issues.append("availability-offer-status-invalid")
        if item["channel_type"] not in CHANNEL_TYPES:
            issues.append("availability-channel-type-invalid")
        relevance = item["relevant"].strip().lower()
        if relevance not in {"yes", "true", "no", "false"}:
            issues.append("availability-relevance-invalid")
        if relevance in {"no", "false"} and not item["relevance_evidence"].strip():
            issues.append("availability-relevant-no-without-evidence")
        if not item["source"] or not item["checked"]:
            issues.append("availability-evidence-incomplete")
        by_model.setdefault(model, []).append(item)
    if not checks:
        issues.append("availability-checks-empty")

    # R17-2.2: a bounded absence is honest only if the bound exists.
    #
    # R9-2 taught the record to stop writing a flat `unavailable` and to write
    # instead "not found in the channels checked". The motorcycle run obeyed the
    # wording and kept the claim: it wrote that phrase fourteen times having
    # checked no channel at all -- every model carries `channels: 0` and this
    # table has not one row. On that record the buyer was told a motorcycle was
    # not on sale in his country. He bought it the next day.
    #
    # A phrase that names a search asserts the search happened. Here both halves
    # are visible at once -- the sentence in the fact row and the table saying
    # what was looked at -- so here is where they are compared.
    #
    # The join is by identity, not by the strings as written. The fact table
    # keys rows by `M-001`; every real availability table keys them by the
    # model's name, because that is what a shop page shows. Comparing the two
    # columns directly matched nothing on the tent pilot's 98 checks, which
    # would have failed a project that did everything right.
    checked_identities: set[str] = set()
    for model in by_model:
        checked_identities.add(model.strip())
        checked_identities.add(compact_identity(model))
    inventory_names: dict[str, set[str]] = {}
    inventory_display: dict[str, set[str]] = {}
    for content in contents:
        for row in parse_markdown_table_after_marker(content, "candidate-inventory"):
            if len(row) < 4 or not row[0].strip():
                continue
            brand, model, version = row[1], row[2], row[3]
            names = {
                compact_identity(model),
                compact_identity(f"{brand} {model}"),
                compact_identity(f"{model} {version}"),
                compact_identity(f"{brand} {model} {version}"),
            }
            inventory_names.setdefault(row[0].strip(), set()).update(
                name for name in names if name
            )
            inventory_display.setdefault(row[0].strip(), set()).update(
                value for value in (
                    model.strip(), f"{brand.strip()} {model.strip()}".strip()
                ) if value
            )

    def _checked(model_key: str) -> bool:
        if model_key in checked_identities:
            return True
        return bool(inventory_names.get(model_key, set()) & checked_identities)

    fact_rows = [
        row
        for content in contents
        for row in parse_markdown_table_after_marker(content, "category-facts")
        if len(row) >= 3 and row[0].strip()
    ]
    # Only availability and price fields. A bounded claim about a specification
    # catalogue is a true statement about a different kind of search, and asking
    # a shop table to vouch for it is the same category error one level down.
    claimed_without_check = sorted(
        {
            f"{row[0].strip()}/{row[1].strip()}"
            for row in fact_rows
            if AVAILABILITY_FIELD.search(row[1])
            and bounded_absence_claim(row[2])
            and not _checked(row[0].strip())
        }
    )
    if claimed_without_check:
        issues.append("absence-claimed-with-no-channel-checked")

    # R17-2.3: the half of the record no gate has ever read.
    #
    # The sentence that decided the motorcycle run -- "but it is not in the
    # Ukrainian listings right now" -- sat in the buyer's own note, in prose, in
    # no table, under no marker. Every check this package owns reads cells, so
    # the one line the buyer acted on was the one line nothing could see. He
    # bought the bike the next day.
    #
    # Two ways a sentence like that is unsupported, and both are read here. If
    # it names a model, that model has to have been looked for. If it names
    # none -- the real one said "it" -- then the project has to have looked for
    # something, and the motorcycle project had not: no channel row exists at
    # all. What this does NOT close: a sentence naming a model only by nickname
    # falls through to the weaker second rule.
    def _sections(note: str) -> list[list[str]]:
        """One buyer note, split at its headings, each section as sentences."""
        sections: list[list[str]] = [[]]
        for line in str(note).splitlines():
            if line.lstrip().startswith("<!--"):
                continue
            if re.match(r"\s*#{1,6}\s", line):
                sections.append([])
            for sentence in re.split(r"[.!?\u2026]+", line):
                if sentence.strip():
                    sections[-1].append(sentence.strip())
        return [section for section in sections if section]

    def _named_in(sentence: str) -> list[str]:
        folded = sentence.casefold()
        return sorted(
            candidate_id
            for candidate_id, names in inventory_display.items()
            if any(name.casefold() in folded for name in names)
        )

    buyer_sentences: list[str] = []
    prose_claims: list[str] = []
    for note in buyer_notes:
        sections = _sections(note)
        note_candidates: set[str] = set()
        for section in sections:
            buyer_sentences.extend(section)
            named_by_sentence = [_named_in(sentence) for sentence in section]
            section_candidates = {
                candidate_id
                for named in named_by_sentence
                for candidate_id in named
            }
            note_candidates |= section_candidates
            # The subject of "but it is not in the Ukrainian listings right
            # now" is the model the section is about, and prose names it once
            # and then writes "it". A section naming exactly one candidate
            # lends it to the sentences that name none -- which is the shape of
            # the sentence this check exists for, three lines under a heading
            # whose only model is `Honda CB750 Hornet`.
            #
            # Exactly one, deliberately. Carrying the nearest earlier name
            # instead put the tent pilot's summary about eight tents onto
            # whichever model its section had mentioned last, which is a
            # sentence that check has no business touching.
            subject_of_section = (
                sorted(section_candidates) if len(section_candidates) == 1 else []
            )
            for sentence, named in zip(section, named_by_sentence):
                if not unavailability_prose_claim(sentence):
                    continue
                subject = named or subject_of_section
                if subject:
                    for item in subject:
                        if not _checked(item):
                            prose_claims.append(f"{item}: {sentence}")
                    continue
                # No subject. Then the weakest honest support is that
                # something this note is about was looked for at all -- and if
                # the note names no candidate, that the project looked for
                # anything.
                supported = (
                    any(_checked(item) for item in note_candidates)
                    if note_candidates else bool(checks)
                )
                if not supported:
                    prose_claims.append(f"-: {sentence}")
    prose_claims = sorted(set(prose_claims))
    if prose_claims:
        issues.append("availability-stated-in-buyer-prose-without-check")

    derived = {model: derive_availability(items) for model, items in sorted(by_model.items())}
    basis = {model: availability_basis(items) for model, items in sorted(by_model.items())}
    for model, status in derived.items():
        if status.startswith("not-found-in-") and not any(
            item["channel_type"] == "manufacturer-shop" for item in by_model[model]
        ):
            issues.append("availability-manufacturer-shop-not-checked")
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "availability_by_model": derived,
            # A8: never a state on its own. The line beside it says how it was
            # established, and `could not be checked` says so in words.
            "availability_basis_by_model": basis,
            "availability_states": dict(AVAILABILITY_STATES),
            "check_count": len(checks),
            "absence_claimed_without_check": claimed_without_check,
            # The population the claim check reads: every recorded fact row.
            # Named because a measurement over it has to say what it saw.
            "fact_rows_read": len(fact_rows),
            "availability_stated_in_buyer_prose": prose_claims,
            # The population the prose check reads: every sentence in every
            # buyer-facing note this gate was handed. Zero here means the gate
            # was pointed at the workspace rather than at the project.
            "buyer_sentences_read": len(buyer_sentences),
        },
    }
