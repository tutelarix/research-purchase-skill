#!/usr/bin/env python3
"""Generate the buyer-facing interactive category table from canonical artefacts.

The table is the official presentation of collected evidence. Columns, filters
and analytics are derived from the agreed category fact profile and from value
shapes measured in the data, so the same command produces a usable table for any
product category. The file embeds its rows as JSON so
`validate_project.py --gate category-profile-review` can compare what the buyer
was shown with canonical evidence without rendering anything.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path, PurePath
from urllib.parse import quote
from typing import Any

try:
    from _category_profile import (
        FACT_STATUSES,
        TABLE_PAYLOAD_ID,
        TABLE_PAYLOAD_SCHEMA,
        TABLE_VIEW_MARKER,
    )
    from _collection_depth import (
        BRAND_STATE_ATTESTED_NOT_WALKED, BRAND_STATE_NOT_OPENED,
        BRAND_STATE_SHORT_OF_PUBLISHED, brand_states, census_collection_depth,
    )
    from _coverage_rules import (
        AVAILABILITY_STATES, availability_basis, derive_availability,
        parse_availability_checks, parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from _project_files import load_project_markdown
    from _semantic_contract import (
        MATERIAL_COLUMN_MIN_NAMING, MATERIAL_COLUMN_SHARE, MATERIAL_CONFLICT_KIND,
        MATERIAL_MARKER_SENTENCE, MATERIAL_SOURCE_NAME, MATERIAL_VALUES,
        absolute_unavailability_verdict, brand_identity, compact_identity,
        material_column_evidence, material_derived_note, normalize_material,
        physical_measurement_tuple, source_span, value_filter_report,
    )
except ModuleNotFoundError:  # Support `python -m scripts.build_category_table`.
    from ._category_profile import (
        FACT_STATUSES,
        TABLE_PAYLOAD_ID,
        TABLE_PAYLOAD_SCHEMA,
        TABLE_VIEW_MARKER,
    )
    from ._collection_depth import (
        BRAND_STATE_ATTESTED_NOT_WALKED, BRAND_STATE_NOT_OPENED,
        BRAND_STATE_SHORT_OF_PUBLISHED, brand_states, census_collection_depth,
    )
    from ._coverage_rules import (
        AVAILABILITY_STATES, availability_basis, derive_availability,
        parse_availability_checks, parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from ._project_files import load_project_markdown
    from ._semantic_contract import (
        MATERIAL_COLUMN_MIN_NAMING, MATERIAL_COLUMN_SHARE, MATERIAL_CONFLICT_KIND,
        MATERIAL_MARKER_SENTENCE, MATERIAL_SOURCE_NAME, MATERIAL_VALUES,
        absolute_unavailability_verdict, brand_identity, compact_identity,
        material_column_evidence, material_derived_note, normalize_material,
        physical_measurement_tuple, source_span, value_filter_report,
    )


UNRESOLVED_STATUSES = {"unknown", "conflicting"}
# How many unread spellings a below-threshold column names in one line.  A column
# that did not qualify can hold hundreds of distinct values, and a notice that
# printed all of them would be unreadable; the notice carries the full count
# beside the list, so nobody has to guess that the list was cut.  A material
# column that *did* qualify names every one of its unread spellings, because
# there the unread set is by construction the small half.
UNREAD_SPELLINGS_SHOWN = 12
# A grouping space only counts between digit triples, so the space that
# separates an amount from its unit never disappears into the number.
LEADING_NUMBER_PATTERN = re.compile(
    r"^[~≈<>≥≤+]?\s*(-?\d+(?:[ ’',]\d{3})*(?:[.,]\d+)?)"
)
# A space, apostrophe or comma before exactly three digits groups thousands. A
# comma before one or two digits is a decimal point, which is how this project's
# languages write one. A full stop is always a decimal point.
GROUPING_PATTERN = re.compile(r"[ ’',](\d{3})(?![\d])")
URL_PATTERN = re.compile(r"https?://\S+")
CURRENCY_LINE = re.compile(
    r"^-\s*Comparison currency[^:]*:\s*(.*)$", re.MULTILINE | re.IGNORECASE
)
CURRENCY_CODE = re.compile(r"\b([A-Z]{3})\b")
LANGUAGE_MARKER = re.compile(r"research-purchase:user-language=([A-Za-z0-9-]+)")
# A recorded user decision. Research priority is assigned by an agent and never
# removes an option; only the buyer's own decision sets one aside.
DECISION_PATTERN = re.compile(r"\bD-\d{3,}\b")
MAX_CATEGORY_VALUES = 15
CATEGORY_SHARE = 0.5
NUMERIC_SHARE = 0.6
BAND_COUNT = 5

# Structural inventory columns. These come from this package's own inventory
# schema, never from a product category, so they are safe to name here.
INVENTORY_COLUMNS = (
    ("brand", "brand"),
    ("model", "model"),
    ("version/sku", "version"),
    ("generation", "generation"),
    ("new/used", "condition"),
    ("budget status", "budget"),
    ("eligibility", "eligibility"),
    ("review state", "review_state"),
    ("research priority", "priority"),
    ("exclusion/reserve reason", "reason"),
)
DEFAULT_LABELS = {
    "title": "Working table",
    "subtitle": (
        "Every collected fact for every researched option. Click a column heading to "
        "sort; Shift+click adds a second and third sort key. Filter in the row under "
        "the headings or by clicking a bar in the analytics panel. The checkbox on the "
        "left discards an option; the checkbox in the heading marks everything "
        "currently shown. Click the model name to open every field with its source."
    ),
    "footnote": (
        "An empty cell means the value was not found in the source, not that the "
        "product lacks the feature. Discard marks live until the page is reloaded — "
        "copy or export them to keep them."
    ),
    "search": "Search brand or model…",
    "columns": "Columns",
    "hide_discarded": "Hide discarded",
    "show_discarded": "Show discarded",
    "clear": "Clear filters",
    "data_as_of": "Data as of {built_at}",
    "back_to_note": "Back to the note",
    "filter_values": "Values",
    "filter_all": "All",
    "filter_none": "None",
    "filter_selected": "{n} of {total} selected",
    "csv": "Export CSV",
    "discard_all": "Discard all shown",
    "restore_all": "Restore all",
    "copy_discarded": "Copy discarded",
    "copied": "Copied",
    "shown": "Shown",
    "of": "of",
    "discarded": "Discarded",
    "index": "#",
    "identifier": "ID",
    "link": "Product page",
    "price": "Price",
    "original_price": "Price as listed",
    "seller": "Seller",
    "verdict": "My verdict",
    "verdict_kept": "in play",
    "verdict_dropped": "discarded",
    "known": "Data, %",
    "empty": "(no data)",
    "no_data": "no data found",
    "not_found": "no data found",
    "all": "all",
    "from": "from",
    "to": "to",
    "contains": "contains",
    "analytics_hint": "Click a bar to filter by that value",
    "derived_from_name": "read from the model name, not from a spec",
    "no_record_at_all": "have no record at all",
    "show_them_separately": "show them separately?",
    "records": "records",
    # The third number. Until R2.2 it existed in the payload, in stderr and in
    # Python, and nowhere the buyer looks.
    "cannot_read": "record something the dictionary cannot read",
    # R3-1: a value naming two frame kinds is not a value the dictionary failed
    # to read; it is a value that says two things, and the buyer is told which.
    "names_two": "name more than one material and are left as recorded",
    # R3-3, R4-10: a value that denies a material, compares two, or names an
    # inflatable frame is not a record of a material -- and those are three
    # different sentences, not one.  R3 printed the first over all of them.
    # Taken from the marker vocabulary rather than restated, so the page and the
    # payload cannot drift apart.
    "refused_reasons": dict(MATERIAL_MARKER_SENTENCE),
    # R3-8.
    "single_value_column": (
        "holds one recorded value, which cannot establish what a column is; "
        "no material filter is offered over it"
    ),
    "material_readable": "recorded values name a material",
    "below_threshold": "below the share needed to filter by material,",
    "no_material_filter": "no material filter is offered over this column",
    "evidence": "Evidence",
    "checked": "checked",
    "median": "median",
    "select_all_title": "mark everything shown",
    "discard_title": "I will not buy this",
    # R17-5.2: the ranking says which is ahead; the comparison says by what.
    "compare": "Compare",
    "compare_title": "Put this one side by side",
    "compare_heading": "Side by side",
    "compare_field": "Field",
    "compare_close": "Close",
    "compare_only_differences": "Only what differs",
    "compare_none": "Tick up to four options on the left, then press Compare.",
    "compare_full": "Four is the most that fits side by side. Untick one first.",
    "status_verified-primary": "checked at the source",
    "status_corroborated": "confirmed by two sources",
    "status_anecdotal": "from user reports",
    "status_conflicting": "sources disagree",
    "status_unknown": "not established",
    "attr_brand": "Brand",
    "attr_model": "Model",
    "attr_version": "Version / SKU",
    "attr_generation": "Generation",
    "attr_condition": "New / used",
    "attr_budget": "Budget",
    "attr_eligibility": "Eligibility",
    "attr_review_state": "Review state",
    "attr_priority": "Research priority",
    "attr_reason": "Why it was set aside",
    # Values of the closed enumerations this package defines. Only these are
    # translated; a recorded fact value is data and is never rewritten.
    "value_target": "researched",
    "value_watchlist": "on the watchlist",
    "value_not-prioritized": "set aside",
    "value_eligible": "eligible",
    "value_pending-verification": "awaiting confirmation",
    "value_excluded": "ruled out",
    "value_discovered": "found",
    "value_facts-partial": "facts partly collected",
    "value_ready-to-score": "ready to score",
    "value_needs-spec-check": "specification to check",
    "value_in-band": "within budget",
    "value_above-band": "above budget",
    "value_above-budget": "above budget",
    "value_new": "new",
    "value_used": "used",
    "reading_note": "How to read this table:",
    "parsed_as_numbers": "values could be read as numbers and sort by amount; the rest sort last",
    "sorted_as_numbers": "values that could be read as a number, out of the values recorded; "
    "the rest are shown as written and sort last",
    "not_sortable": "— shown as recorded; it does not open with a number, so it sorts last",
    "mixed_currency": "amounts are recorded in more than one currency and are sorted "
    "against each other unconverted —",
    "recorded_as": "recorded as",
    "converted_to": "converted to",
    "converted_from": "recorded as",
    "at_rate": "converted at",
    "unconverted": "amounts in the buyer's currency can be ranked; the rest are shown "
    "as recorded and sort last —",
    "recorded_not_ranked": "recorded, not comparable",
    # R7: what this list does not contain. The buyer meets it before the list,
    # because "is anything missing?" is a question he asks before he starts
    # comparing, not after. The wording is about provenance, never an
    # accusation: a brand carried only by shops may be a shop's own label with
    # no maker catalogue behind it, and no census can tell which.
    "gap_title": "What this list does not contain",
    "gap_lead": "The list is known to be incomplete. Three things the census records about its own collection:",
    "gap_brands_shops_only": "brands are in this table only because a shop listed them; no maker's own "
    "catalogue was walked for any of them",
    "gap_brands_shops_only_census": "of the whole census, {total} of {scanned} brands",
    "gap_brands_shops_caveat": "Some of these are a shop's own label with no separate maker catalogue to "
    "walk. The census does not record which, so all of them are listed. Named after the shop that sells "
    "them: {named}",
    "gap_short_title": "Maker catalogues that published more than was collected",
    "gap_short_summary": "{short} of {compared} maker catalogues that state their own total gave fewer "
    "models than they publish; {in_table} of them are brands in this table",
    "gap_short_more": "and {n} more",
    "gap_attested_title": "Completeness that the same page denies",
    "gap_attested_summary": "{refused} of {scanned} records saying the catalogue was walked to its last "
    "page are contradicted by that surface's own note",
    "gap_no_gap": "The census records no collection gap for this list",
    # R9-2: the four states A8 names, in the buyer's own column.
    "availability": "Availability",
    "availability_state_available": "in stock",
    "availability_state_to-order": "to order",
    "availability_state_not-found-in-checked-channels": "not available in the channels checked",
    "availability_state_not-found-in-accessible-channels": "could not be checked \u2014 the page exists and would not open",
    "availability_state_unknown": "no channel checked",
    "availability_basis": "How established",
    "brand_coverage": "Brand coverage",
    "brand_state_" + BRAND_STATE_NOT_OPENED: "maker's catalogue never opened",
    "brand_state_" + BRAND_STATE_ATTESTED_NOT_WALKED: "attested complete, its own note says otherwise",
    "brand_state_" + BRAND_STATE_SHORT_OF_PUBLISHED: "fewer collected than the maker publishes",
    "brand_state_detail_shops": "reached only through",
    "brand_state_detail_published": "the maker's catalogue publishes",
    "brand_state_detail_recorded": "collected here",
    # A11: the cell shows what the source wrote; this says what the ranking did
    # with it. Both, never one instead of the other.
    "span_collapsed": "values name a span and are ranked by one end of it; the cell shows what the "
    "source wrote and the sort uses",
    "span_collapsed_title": "Ranked by one end of a span",
    # A8.
    "absolute_unavailability": "values declare the product unavailable outright, which a bounded "
    "search cannot establish; record what was checked and what could not be opened instead",
    "no_prices": "No price was recorded in the price tables, so there is no price column",
    "no_currency": "No comparison currency is recorded in the decision contract",
}


def one_document(files: dict[str, str], document_id: str) -> str:
    marker = f"research-purchase:id={document_id}"
    found = [content for content in files.values() if marker in content]
    if len(found) > 1:
        raise ValueError(f"Project carries more than one {document_id} note")
    return found[0] if found else ""


def read_profile(decision_contract: str) -> list[dict[str, str]]:
    """Return the agreed category fact profile in its recorded order."""
    fields: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in parse_markdown_table_after_marker(decision_contract, "category-fact-profile"):
        if len(row) != 5 or not all(cell.strip() for cell in row):
            continue
        field_id, label, unit, relevance, basis = (cell.strip() for cell in row)
        if field_id in seen:
            continue
        seen.add(field_id)
        fields.append(
            {
                "id": field_id,
                "label": label,
                "unit": "" if unit in {"-", "—"} else unit,
                "relevance": relevance,
                "basis": basis,
            }
        )
    return fields


def read_candidates(inventory: str) -> list[dict[str, str]]:
    """Return candidate rows keyed by the structural inventory columns."""
    header, rows = parse_markdown_table_with_header_after_marker(
        inventory, "candidate-inventory"
    )
    if not header:
        return []
    index = {name: position for position, name in enumerate(header)}
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        if len(row) != len(header):
            continue
        model_key = row[0].strip()
        if not model_key or model_key in seen:
            continue
        seen.add(model_key)
        attributes: dict[str, str] = {}
        for column, key in INVENTORY_COLUMNS:
            position = index.get(column)
            if position is not None and position < len(row):
                attributes[key] = row[position].strip()
        candidates.append({"model_key": model_key, **attributes})
    return candidates


PART_COLUMN_TYPES = {
    "number": "num",
    "money": "num",
    "flag": "cat",
    "enum": "cat",
    "text": "text",
}
PART_SEPARATOR = "::"


def read_parts(decision_contract: str) -> dict[str, list[dict[str, str]]]:
    """Return the parts each field declares, in the order they were agreed."""
    declared: dict[str, list[dict[str, str]]] = {}
    for row in parse_markdown_table_after_marker(decision_contract, "category-fact-parts"):
        if len(row) != 5 or not all(cell.strip() for cell in row):
            continue
        field_id, part_id, label, unit, part_type = (cell.strip() for cell in row)
        if part_type not in PART_COLUMN_TYPES:
            continue
        if PART_SEPARATOR in part_id or any(
            item["id"] == part_id for item in declared.get(field_id, [])
        ):
            continue
        declared.setdefault(field_id, []).append(
            {
                "id": part_id,
                "label": label,
                "unit": "" if unit in {"-", "—"} else unit,
                "type": part_type,
            }
        )
    return declared


def read_vocabulary(decision_contract: str) -> dict[tuple[str, str], dict[str, str]]:
    """Return the agreed buyer wording for each value of a closed set."""
    vocabulary: dict[tuple[str, str], dict[str, str]] = {}
    for row in parse_markdown_table_after_marker(
        decision_contract, "category-fact-vocabulary"
    ):
        if len(row) != 4:
            continue
        field_id, part_id, value, label = (cell.strip() for cell in row)
        if not field_id or not value or not label:
            continue
        vocabulary.setdefault((field_id, part_id), {}).setdefault(value, label)
    return vocabulary


def read_part_values(
    facts_note: str, part_types: dict[tuple[str, str], str] | None = None
) -> dict[str, list[dict[str, str]]]:
    """Return recorded part facts grouped by model key, order preserved."""
    part_types = part_types or {}
    grouped: dict[str, list[dict[str, str]]] = {}
    seen: set[tuple[str, str, str]] = set()
    for row in parse_markdown_table_after_marker(facts_note, "category-fact-part-values"):
        if len(row) != 8:
            continue
        model_key, field_id, part_id, value, unit, status, source, checked = (
            cell.strip() for cell in row
        )
        key = (model_key, field_id, part_id)
        # Accepted on exactly the terms the gate accepts, so the table can
        # never show a cell the gate treats as absent, and never omit one it
        # treats as present. A money part states its currency unless it is
        # explicitly unknown, and an unknown one may not carry a figure.
        money = part_types.get((field_id, part_id)) == "money"
        if (
            not model_key
            or not field_id
            or not part_id
            or not value
            or status not in FACT_STATUSES
            or not source
            or not checked
            or key in seen
            or (
                money
                and (
                    not unit
                    if status not in UNRESOLVED_STATUSES
                    else parse_leading_number(value)[0] is not None
                )
            )
        ):
            continue
        seen.add(key)
        grouped.setdefault(model_key, []).append(
            {
                "field_id": field_id,
                "part_id": part_id,
                "value": value,
                "unit": unit,
                "status": status,
                "source": source,
                "checked": checked,
            }
        )
    return grouped


def read_conversions(facts_note: str) -> dict[tuple[str, str, str], dict[str, str]]:
    """Return each converted amount with the rate that produced it.

    The part row keeps what the source said. This is the arithmetic performed
    on it, and it travels with its rate and the source of that rate so the
    buyer can see a derived number is derived and where it came from.
    """
    conversions: dict[tuple[str, str, str], dict[str, str]] = {}
    for row in parse_markdown_table_after_marker(facts_note, "category-fact-conversions"):
        if len(row) != 8:
            continue
        model_key, field_id, part_id, converted, unit, rate, rate_source, checked = (
            cell.strip() for cell in row
        )
        key = (model_key, field_id, part_id)
        if not all((model_key, field_id, part_id, converted, unit, rate, rate_source)):
            continue
        conversions.setdefault(
            key,
            {
                "value": converted,
                "unit": unit,
                "rate": rate,
                "rate_source": rate_source,
                "checked": checked,
            },
        )
    return conversions


def read_facts(facts_note: str) -> dict[str, list[dict[str, str]]]:
    """Return canonical category facts grouped by model key, order preserved.

    A row is accepted on exactly the terms the gate accepts it on, so the table
    can never show a cell the gate treats as absent. A rejected row leaves the
    pair missing here too; the gate then names the malformed row itself rather
    than only its shadow in the buyer's view.
    """
    grouped: dict[str, list[dict[str, str]]] = {}
    seen: set[tuple[str, str]] = set()
    for row in parse_markdown_table_after_marker(facts_note, "category-facts"):
        if len(row) != 7:
            continue
        model_key, field_id, value, unit, status, source, checked = (
            cell.strip() for cell in row
        )
        key = (model_key, field_id)
        if (
            not model_key
            or not field_id
            or not value
            or status not in FACT_STATUSES
            or not source
            or not checked
            or key in seen
        ):
            continue
        seen.add(key)
        grouped.setdefault(model_key, []).append(
            {
                "field_id": field_id,
                "part_id": "",
                "value": value,
                "unit": unit,
                "status": status,
                "source": source,
                "checked": checked,
            }
        )
    return grouped


def read_prices(contents: list[str], currency: str) -> dict[str, dict[str, Any]]:
    """Return one delivered price per model, keeping foreign amounts unconverted."""
    prices: dict[str, dict[str, Any]] = {}
    for content in contents:
        header, rows = parse_markdown_table_with_header_after_marker(
            content, "current-prices"
        )
        if not header:
            continue
        index = {name: position for position, name in enumerate(header)}
        amount_column = index.get("delivered cost", index.get("price"))
        currency_column = index.get("currency")
        for row in rows:
            if len(row) != len(header) or amount_column is None:
                continue
            model_key = row[0].strip()
            raw_amount = row[amount_column].strip() if amount_column < len(row) else ""
            row_currency = (
                row[currency_column].strip() if currency_column is not None and currency_column < len(row) else ""
            )
            if not model_key or not raw_amount:
                continue
            amount, written_currency = parse_amount(raw_amount)
            row_currency = row_currency or written_currency
            entry: dict[str, Any] = {
                "amount": None,
                "currency": row_currency,
                "original": "",
                "seller": _cell(row, index.get("seller")),
                "checked": _cell(row, index.get("checked")),
            }
            # An amount in another currency stays as it was written. Converting
            # it would invent a rate, which this package never does.
            if amount is not None and (not currency or not row_currency or row_currency == currency):
                entry["amount"] = amount
                entry["currency"] = row_currency or currency
            else:
                entry["original"] = f"{row_currency} {raw_amount}".strip()
            existing = prices.get(model_key)
            if existing is None or (existing.get("amount") is None and entry["amount"] is not None):
                prices[model_key] = entry
    return prices


def _cell(row: list[str], position: int | None) -> str:
    return row[position].strip() if position is not None and position < len(row) else ""


def parse_leading_number(raw: str) -> tuple[float | None, bool]:
    """Return the amount a cell opens with, and whether that is the whole cell.

    A recorded value is often a number with something attached: an approximation
    mark, a unit, a currency token, a parenthesised qualification. The leading
    amount was written down, so it is read and used to sort. A cell that does
    not open with a number returns None and stays unresolved rather than guessed
    at. A digit run only counts when what follows it is neither a letter nor a
    digit, so a part code such as ``190T`` is never mistaken for the number 190.
    """
    text = str(raw).strip()
    for space in ("\u00a0", "\u202f"):
        text = text.replace(space, " ")
    match = LEADING_NUMBER_PATTERN.match(text)
    if not match:
        return None, False
    rest = text[match.end():]
    if rest[:1].isalpha() or rest[:1].isdigit():
        return None, False
    cleaned = GROUPING_PATTERN.sub(lambda found: found.group(1), match.group(1))
    try:
        value = float(cleaned.replace(",", "."))
    except ValueError:
        return None, False
    return value, not rest.strip()


def parse_number(raw: str) -> float | None:
    """Return a number when the whole cell is one plain number, else None."""
    value, exact = parse_leading_number(raw)
    return value if exact else None


def parse_amount(raw: str) -> tuple[float | None, str]:
    """Return the leading amount of a cell and the currency written beside it.

    Only the head of the cell is read. A conversion note in brackets names other
    currencies, and taking one of those would attach the wrong currency to the
    amount the value opens with.
    """
    value, _exact = parse_leading_number(raw)
    if value is None:
        return None, ""
    head = str(raw).split("(")[0]
    code = CURRENCY_CODE.search(head)
    return value, code.group(1) if code else ""


def column_parse_stats(values: list[str], unit: str = "") -> tuple[int, int]:
    """Return how many of a column's recorded values read as a number."""
    resolved = [value for value in values if value]
    parsed = sum(
        1
        for value in resolved
        if not physical_measurement_tuple(value, unit)
        and parse_leading_number(value)[0] is not None
    )
    return parsed, len(resolved) - parsed


def infer_type(values: list[str], unit: str = "") -> str:
    """Classify one column from the shape of its resolved values.

    A column is numeric when most of its values open with an amount. The
    minority that does not is shown as unresolved and sorts last, because one
    annotated cell is a gap in one row, not a reason to sort the whole column
    as text and put 1000 before 250.

    A column is categorical when its values genuinely repeat across the set: at
    most MAX_CATEGORY_VALUES distinct values, and no more distinct values than
    CATEGORY_SHARE of the recorded ones. Two cells that happen to match do not
    turn ten sentences into a dropdown.

    Everything else is free text with a substring filter. Nothing here knows
    what the product is.
    """
    resolved = [value for value in values if value]
    if not resolved:
        return "text"
    parsed, _unparsed = column_parse_stats(resolved, unit)
    if parsed >= 2 and parsed >= NUMERIC_SHARE * len(resolved):
        return "num"
    distinct = {value for value in resolved}
    if len(distinct) <= MAX_CATEGORY_VALUES and len(distinct) <= max(
        2, CATEGORY_SHARE * len(resolved)
    ):
        return "cat"
    return "text"


def numeric_bands(values: list[float], count: int = BAND_COUNT) -> list[dict[str, Any]]:
    """Return equal-width bands that partition one column's numbers exactly once.

    Every band but the last excludes its upper edge; the last one includes it.
    The bands travel in the payload so that the bar the buyer counts and the
    filter the buyer clicks are one interval, not two descriptions of one.
    """
    numbers = sorted(values)
    if len(numbers) < 2:
        return []
    low, high = numbers[0], numbers[-1]
    if low == high:
        return []
    return [
        {
            "min": low + (high - low) * index / count,
            "max": low + (high - low) * (index + 1) / count,
            "max_inclusive": index == count - 1,
        }
        for index in range(count)
    ]


def band_contains(value: float, band: dict[str, Any]) -> bool:
    """The one rule that decides whether a number belongs to a band."""
    if value < band["min"]:
        return False
    if band.get("max_inclusive"):
        return value <= band["max"]
    return value < band["max"]


def load_scores(path: str | None) -> dict[str, Any]:
    """Load optional score columns produced by a later scoring phase."""
    if not path:
        return {"columns": [], "rows": {}}
    with Path(path).expanduser().open(encoding="utf-8") as handle:
        payload = json.load(handle)
    columns = payload.get("columns", [])
    rows = payload.get("rows", {})
    if not isinstance(columns, list) or not isinstance(rows, dict):
        raise ValueError("Score input needs a columns list and a rows object")
    normalized: list[dict[str, str]] = []
    for column in columns:
        if not isinstance(column, dict) or not str(column.get("id", "")).strip():
            raise ValueError("Every score column needs an id")
        normalized.append(
            {
                "id": str(column["id"]).strip(),
                "label": str(column.get("label", column["id"])).strip(),
                "unit": str(column.get("unit", "")).strip(),
                "type": "num",
            }
        )
    return {"columns": normalized, "rows": rows}


#: The state note's declaration of the language the buyer reads.
USER_LANGUAGE = re.compile(
    r"<!--\s*research-purchase:user-language=([A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*)\s*-->"
)


def project_user_language(files: dict[str, str]) -> tuple[str, str]:
    """The language the buyer reads, and why it could not be read when it could not.

    Two declarations are worse than none: an audit put `uk` and `de` in one
    state note and this returned the empty string, which the caller read as "no
    language declared" and shipped English in silence -- the exact fault this
    whole path exists to stop. Ambiguity is now its own answer and the caller
    refuses on it.
    """
    for content in files.values():
        if "research-purchase:id=state" not in content:
            continue
        found = {value.strip().lower() for value in USER_LANGUAGE.findall(content)}
        if len(found) == 1:
            return next(iter(found)), ""
        if found:
            return "", (
                "this project's state note declares "
                + ", ".join(sorted(found))
                + " as the buyer's language. One project, one language: fix the "
                "state note, or pass --labels to say which wording to use."
            )
    return "", ""


def _labels_from(candidate: Path) -> dict[str, str]:
    """One wording file, loaded, with the keys it does not translate named.

    A key the project's file does not carry falls back to English, which is the
    same fault one word at a time. It is said out loud rather than left to be
    noticed on the page: this package adds interface wording between rounds,
    and a file written two rounds ago cannot know about it.
    """
    labels = load_labels(str(candidate))
    with candidate.open(encoding="utf-8") as handle:
        supplied = set(json.load(handle))
    missing = sorted(set(DEFAULT_LABELS) - supplied)
    if missing:
        print(
            f"{candidate.name} does not translate {len(missing)} interface "
            f"key(s); they will read in English: {', '.join(missing)}",
            file=sys.stderr,
        )
    return labels


def labels_for(
    project: Path, files: dict[str, str], supplied: str | None,
    allow_untranslated: bool = False,
) -> dict[str, str]:
    """Interface wording for this project, found rather than remembered.

    R17-4.3. The first table of the second real run came out in English and its
    buyer asked for his own language twice. The rule existed; nothing enforced
    it, because the localized wording was an optional flag somebody had to
    remember on a command line.

    So the flag is no longer the only way in. When the project declares a
    language that is not English, this looks for `table-labels-<lang>.json`
    beside the notes and uses it; and when there is none, it refuses to build
    rather than quietly shipping the defaults. An explicit `--labels` still
    wins -- it is somebody saying which file, which is more specific than a
    convention.
    """
    if supplied:
        return load_labels(supplied)
    language, ambiguous = project_user_language(files)
    if ambiguous:
        raise ValueError(ambiguous)
    if not language or language.split("-")[0] == "en":
        return load_labels(None)
    # `uk-UA`, `pt-BR`, `zh-Hans`: `init_project.py` accepts a full BCP-47 tag
    # and an audit found this looking only for `table-labels-uk-ua.json`, a
    # filename nothing in this package has ever mentioned. The region is asked
    # for first and the bare language second, so a project may localize per
    # region and need not.
    names = [f"table-labels-{language}.json"]
    primary = language.split("-")[0]
    if primary != language:
        names.append(f"table-labels-{primary}.json")
    for name in names:
        for folder in (project / "90 \u2014 Agent workspace", project):
            candidate = folder / name
            if not candidate.is_file():
                continue
            return _labels_from(candidate)
    if allow_untranslated:
        # The escape, and it is loud. Every acceptance module in this package
        # takes it, because those runs are about what the table does with data
        # and not about its wording; a real run taking it is a run that has
        # decided to hand the buyer an interface he did not ask for.
        print(
            f"--allow-untranslated: this project's notes say the buyer reads "
            f"{language!r} and none of {', '.join(names)} was found, so the "
            f"interface will read "
            f"in English",
            file=sys.stderr,
        )
        return load_labels(None)
    raise ValueError(
        f"This project's notes say the buyer reads {language!r}, and the "
        f"interface wording for that language was not found. Write "
        f"{names[0]} "
        f"beside the technical notes -- a JSON object replacing the keys in "
        f"DEFAULT_LABELS -- or pass --labels explicitly. A buyer-facing page "
        f"is not shipped in a language the buyer did not ask for; "
        f"--allow-untranslated overrides this and says so on stderr."
    )


def load_labels(path: str | None) -> dict[str, str]:
    """Return interface wording; a project may replace any key in its language."""
    labels = dict(DEFAULT_LABELS)
    if not path:
        return labels
    with Path(path).expanduser().open(encoding="utf-8") as handle:
        supplied = json.load(handle)
    if not isinstance(supplied, dict):
        raise ValueError("Label input must be a JSON object")
    for key, value in supplied.items():
        # `refused_reasons` is a mapping of marker to sentence, so a project
        # translating it hands back an object; everything else is one string.
        labels[str(key)] = value if isinstance(value, dict) else str(value)
    return labels


def comparison_currency(decision_contract: str) -> str:
    match = CURRENCY_LINE.search(decision_contract)
    if not match:
        return ""
    code = CURRENCY_CODE.search(match.group(1))
    return code.group(1) if code else ""


MATERIAL_SPEC_VALUES = tuple(value for value in MATERIAL_VALUES if value != "other")


def annotate_materials(
    rows: list[dict[str, Any]], fact_columns: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Normalise material columns, read the model name, and count what is unseen.

    A column is a material column when *most of what is recorded in it names a
    material*, or when the project's own contract declares its unit to be a
    material.  Nothing here looks at the inferred column shape any more: R2
    gated this whole pass on the column being inferred `cat`, while the real
    project the pass exists for declares its material part `text` and would be
    inferred `text` regardless -- 81 distinct spellings over 185 recorded values
    against a 15-value category ceiling.  The pass therefore ran over zero
    columns of the only real data available, and its acceptance test passed by
    rewriting the fixture field to `cat`.

    Prose is still excluded, but by length rather than by column type: a frame
    description that says "aluminium twin-spar, cast swingarm" is a sentence
    about a frame, and `value_names_material` refuses it because the material
    word is not what the value is about.

    An empty cell stays empty.  `other` is the one recorded value a name may
    overrule, because `other` and a blank are both "nobody read a spec that says
    aluminium", and the alloy in the product's own name is better evidence than
    either.  Every value taken from a name is written into the row marked as
    such, never into the recorded fact.
    """
    notices: list[dict[str, Any]] = []
    for column in fact_columns:
        recorded: dict[str, str] = {}
        for row in rows:
            value = ""
            for fact in row["facts"]:
                if (
                    fact["field_id"] == column["field_id"]
                    and fact.get("part_id", "") == column["part_id"]
                    and fact["status"] not in UNRESOLVED_STATUSES
                ):
                    value = str(fact["value"]).strip()
                    break
            recorded[row["model_key"]] = value
        # Content, and only content.  The declared-unit branch R2.1 added fired
        # on 0 of this project's 21 columns, and inheriting the parent field's
        # unit -- the obvious repair -- turns a prose note column into a material
        # column; see `_semantic_contract.material_column_evidence`.
        evidence = material_column_evidence(recorded.values())
        column["material_evidence"] = evidence
        if not evidence["material"]:
            # Where the dictionary is mostly blind the column fails the share
            # test, and R2.1 then reported nothing at all -- not even "N values I
            # could not read".  The same pilot data respelled in German scored
            # 0.281 and produced zero lines, leaving 133 of 185 values silently
            # unreported and the dictionary with nowhere to grow from.  The
            # report is now decoupled from the verdict: the column is still not a
            # material column, and the values nobody could read are still named.
            if evidence["readable_but_below_threshold"]:
                notices.append({
                    "kind": "material-column-below-threshold",
                    "column": column["key"],
                    "label": column["label"],
                    # R3-2: what the column is judged on is what the dictionary
                    # could read, and that is the number the reader is shown.
                    "parsed": evidence["readable"],
                    "unparsed": evidence["unread"],
                    "naming": evidence["naming"],
                    "conflicting": evidence["conflicting"],
                    "refused": evidence["refused"],
                    "non_empty": evidence["non_empty"],
                    "scored": evidence["scored"],
                    "share": evidence["share"],
                    "naming_share": evidence["naming_share"],
                    "threshold": MATERIAL_COLUMN_SHARE,
                    "unread_values": evidence["unread_values"][:UNREAD_SPELLINGS_SHOWN],
                    "unread_values_total": len(evidence["unread_values"]),
                })
            elif evidence["single_recorded_value"]:
                # R3-8. A finalists-only or re-buy table can hold one recorded
                # value, and one value cannot establish what a column is: the
                # rule needs two, and said so only in a constant. The column
                # keeps its plain text and the buyer is told why, so the missing
                # filter is a decision somebody can argue with rather than a
                # silence.
                notices.append({
                    "kind": "material-column-single-value",
                    "column": column["key"],
                    "label": column["label"],
                    "parsed": evidence["readable"],
                    "unparsed": evidence["unread"],
                    "non_empty": evidence["non_empty"],
                    "value": (evidence["unread_values"] or [""])[0],
                    "minimum": MATERIAL_COLUMN_MIN_NAMING,
                })
            continue
        column["material"] = True
        derived: list[dict[str, str]] = []
        conflicts: list[dict[str, str]] = []
        naming_conflicts: list[dict[str, Any]] = []
        normalized: list[dict[str, Any]] = []
        for row in rows:
            name = " ".join(
                part for part in (
                    row["attributes"].get("brand", ""), row["attributes"].get("model", ""),
                    row["attributes"].get("version", ""), row["attributes"].get("generation", ""),
                ) if part
            )
            item = normalize_material(recorded[row["model_key"]], name)
            normalized.append(item)
            if item["normalized"]:
                # One filter value collects every spelling.  Without this the
                # column holds two vocabularies at once -- what each source
                # wrote, and what the dictionary read -- and "aluminium only"
                # answers about whichever half the buyer happened to click.
                row.setdefault("normalized", {})[column["key"]] = item["value"]
            if item["derived_from_name"]:
                row.setdefault("derived", {})[column["key"]] = {
                    "value": item["value"],
                    "token": item["token"],
                    "source": MATERIAL_SOURCE_NAME,
                    "recorded": item["raw"],
                    "marker": material_derived_note(item["value"], item["token"]),
                }
                derived.append({
                    "model_key": row["model_key"], "value": item["value"],
                    "token": item["token"], "recorded": item["raw"],
                })
            if item["conflict"]:
                conflicts.append({
                    "model_key": row["model_key"], "recorded": item["value"],
                    "model_name_says": item.get("name_value", ""),
                })
            if item.get("refused") == MATERIAL_CONFLICT_KIND:
                # R3-1: the row records a value naming two frame kinds. It is
                # left exactly as the source wrote it -- no normalised value, no
                # filter membership -- and named here so the buyer can see that
                # the column holds a question rather than an answer.
                naming_conflicts.append({
                    "model_key": row["model_key"],
                    "recorded": item["raw"],
                    "names": list(item.get("names", [])),
                })
        counts = {
            value: value_filter_report(normalized, value) for value in MATERIAL_VALUES
        }
        first = counts[MATERIAL_SPEC_VALUES[0]]
        column["material_summary"] = {
            "derived_from_name": derived,
            "conflicts": conflicts,
            # Three numbers, because two of them hid a whole class of row: what
            # the dictionary read, what it could not read, and what was never
            # recorded.  The unreadable spellings are printed by name so the
            # dictionary has somewhere to grow from.
            "recorded": first["recorded"],
            "readable": first["readable"],
            "unreadable": first["unreadable"],
            "unreadable_values": first["unreadable_values"],
            # R3-1 and R3-3: two more classes, reported apart from the rows
            # nobody could read.  "Nobody could read this" is a job for the
            # dictionary; "this says two things" is a job for whoever recorded
            # it, and "this denies a material" is neither.
            "conflicting": first["conflicting"],
            "conflicting_values": first["conflicting_values"],
            "naming_conflicts": naming_conflicts,
            "refused": first["refused"],
            "refused_values": first["refused_values"],
            "refused_by_marker": first["refused_by_marker"],
            "unrecorded": first["unrecorded"],
            "evidence": evidence,
            "matched": {value: counts[value]["matched"] for value in MATERIAL_VALUES},
        }
        # `unread_values` is the evidence the below-threshold notice is made of;
        # on a column that qualified nothing reads it, so it does not travel to
        # the buyer's page.
        evidence.pop("unread_values", None)
        notices.append({
            "kind": "value-filter-coverage",
            "column": column["key"],
            "label": column["label"],
            "total": len(rows),
            "parsed": column["material_summary"]["readable"],
            "readable": column["material_summary"]["readable"],
            "unreadable": column["material_summary"]["unreadable"],
            "unreadable_values": column["material_summary"]["unreadable_values"],
            "conflicting": column["material_summary"]["conflicting"],
            "conflicting_values": column["material_summary"]["conflicting_values"],
            "refused": column["material_summary"]["refused"],
            "refused_values": column["material_summary"]["refused_values"],
            "refused_by_marker": column["material_summary"]["refused_by_marker"],
            "unparsed": column["material_summary"]["unrecorded"],
            "unrecorded": column["material_summary"]["unrecorded"],
            "why": evidence["reasons"],
            "sentences": [counts[value]["sentence"] for value in MATERIAL_SPEC_VALUES],
            # Keyed by the value the buyer can filter on, so the page can print
            # the sentence that belongs to the filter actually set rather than
            # rebuilding it from numbers a second way.
            "by_value": {
                value: counts[value]["sentence"] for value in MATERIAL_SPEC_VALUES
            },
            "matched": {value: counts[value]["matched"] for value in MATERIAL_VALUES},
        })
        if conflicts:
            notices.append({
                "kind": "material-name-conflicts-spec",
                "column": column["key"],
                "label": column["label"],
                "parsed": len(conflicts),
                "unparsed": 0,
            })
    return notices


#: How many shortfalls the summary prints in full before it counts the rest.
#: The whole list is in the payload; the block above the table is a summary the
#: buyer can read, not the census again.
SHORTFALLS_SHOWN = 8


def collection_gap(inventory: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What this list does not contain, as the census records it about itself.

    Two populations, always both: the census as a whole -- 91 brands, 28 maker
    catalogues that publish a total, 8 attestations of a completed walk -- and
    the brands that actually reached the buyer's table, which is the list he is
    reading.  A number without its population is the fault this whole line of
    work exists for.

    **The one thing this deliberately does not claim.** `brands_not_opened` does
    not separate a maker nobody visited from a shop's own label with no maker
    catalogue to visit.  Tatonka is the first and Quechua is the second, and
    nothing in a census says which is which; `named_after_its_shop` catches only
    the case where the shop and the brand are spelled the same.  The wording the
    page prints is therefore about provenance -- these brands are here because a
    shop listed them -- and never an accusation about a maker.
    """
    report = census_collection_depth(inventory)
    if report is None:
        return None
    in_table = {
        brand_identity(row["attributes"].get("brand", ""))
        for row in rows
        if row["attributes"].get("brand", "")
    }
    in_table.discard("")
    shortfalls = sorted(
        (
            {
                "brand": item["brand"],
                "published": item["published"],
                "recorded": item["recorded"],
                "in_table": brand_identity(item["brand"]) in in_table,
            }
            for item in report["published_count_shortfalls"]
        ),
        key=lambda item: (-(item["published"] - item["recorded"]), item["brand"]),
    )
    not_opened = [
        {
            "brand": item["brand"],
            "in_table": brand_identity(item["brand"]) in in_table,
            "named_after_its_shop": item["named_after_its_shop"],
        }
        for item in sorted(
            report["brands_without_manufacturer_surface"],
            key=lambda item: item["brand"],
        )
    ]
    # Two surfaces of one brand are two refused records and one brand: the
    # count stays a count of records, the names are named once.
    refused = [
        {"brand": item["brand"], "scope": item["scope"]}
        for item in report["depth_attestations_refused"]
    ]
    refused_brands = sorted({item["brand"] for item in refused})
    return {
        "brands_in_table": len(in_table),
        "brands_scanned": report["brands_scanned_for_manufacturer_surface"],
        "brands_not_opened": not_opened,
        "brands_not_opened_in_table": sum(1 for item in not_opened if item["in_table"]),
        "brands_named_after_their_shop": sum(
            1 for item in not_opened if item["named_after_its_shop"]
        ),
        "catalogues_compared": report["published_count_surfaces_compared"],
        "shortfalls": shortfalls,
        "shortfalls_in_table": sum(1 for item in shortfalls if item["in_table"]),
        "shortfalls_shown": SHORTFALLS_SHOWN,
        "attestations_scanned": report["depth_attestations_scanned"],
        "attestations_refused": refused,
        "attestations_refused_brands": refused_brands,
        "states": {
            key: value for key, value in brand_states(report).items()
        },
    }


#: The canonical notes every derived page is a projection of. A change to any of
#: them makes every page built from them stale, which is E4's rule: a data change
#: rebuilds every derived page, not the one the agent happens to remember.
DERIVED_FROM = (
    "decision-contract", "inventory", "facts", "prices", "features",
    "preferences", "shortlist",
    # R15-F5: `finalists` was missing, and the four newest pages of the third
    # pilot's run folder are views over that note -- the pages from the phase
    # where the buyer was actually choosing, and the ones the complaint that
    # produced E4 was about. They could never have been reported stale.
    "finalists", "purchase-plan",
)


def note_filename(files: dict[str, str], document_id: str) -> str:
    """The filename of the managed note a page is a view of, for the link back."""
    for name, content in sorted(files.items()):
        if f"research-purchase:id={document_id}" in content:
            return PurePath(name).name
    return ""


def source_digest(files: dict[str, str]) -> str:
    """A stamp of the canonical data a page was built from.

    Not a modification time. The third pilot's own evidence is that mtimes are
    the only thing we had and they are exactly what a sync rewrites: the whole
    reason nobody could tell an unsynced file from an unbuilt page. A digest of
    the bytes answers the question a clock cannot.
    """
    parts: list[str] = []
    for document_id in DERIVED_FROM:
        for name, content in sorted(files.items()):
            if f"research-purchase:id={document_id}" in content:
                parts.append(f"{document_id}\n{content}")
                break
    joined = "\n\x1e".join(parts).encode("utf-8")
    return "sha256:" + hashlib.sha256(joined).hexdigest()[:16]


def build_payload(
    files: dict[str, str],
    *,
    project_name: str,
    targets_only: bool,
    scores: dict[str, Any],
) -> dict[str, Any]:
    decision_contract = one_document(files, "decision-contract")
    inventory = one_document(files, "inventory")
    facts_note = one_document(files, "facts")
    state = one_document(files, "state")

    fields = read_profile(decision_contract)
    if not fields:
        raise ValueError("The decision contract carries no agreed category fact profile")
    colliding = [item["id"] for item in fields if PART_SEPARATOR in item["id"]]
    if colliding:
        raise ValueError(
            f"A field ID may not contain {PART_SEPARATOR!r}: {', '.join(colliding)}"
        )
    declared_parts = read_parts(decision_contract)
    vocabulary = read_vocabulary(decision_contract)
    candidates = read_candidates(inventory)
    if not candidates:
        raise ValueError("The inventory carries no candidate rows")
    facts = read_facts(facts_note)
    part_values = read_part_values(
        facts_note,
        {
            (field_id, part["id"]): part["type"]
            for field_id, declared in declared_parts.items()
            for part in declared
        },
    )
    conversions = read_conversions(facts_note)
    for model_key, recorded in part_values.items():
        facts.setdefault(model_key, []).extend(recorded)
    currency = comparison_currency(decision_contract)
    prices = read_prices([one_document(files, "prices"), inventory], currency)
    language_match = LANGUAGE_MARKER.search(state)

    # What one fully-recorded model looks like: one cell per plain field and one
    # per declared part. Counting recorded cells over the field count reads over
    # 100 % the moment any field declares more than one part.
    expected_cells = sum(len(declared_parts.get(field["id"], [])) or 1 for field in fields)

    selected = [
        candidate
        for candidate in candidates
        if not targets_only or candidate.get("priority", "") == "target"
    ]
    rows: list[dict[str, Any]] = []
    for position, candidate in enumerate(selected, 1):
        model_key = candidate["model_key"]
        model_facts = facts.get(model_key, [])
        sources = [
            fact["source"]
            for fact in model_facts
            if fact["status"] not in UNRESOLVED_STATUSES and URL_PATTERN.match(fact["source"])
        ]
        url = max(sources, key=sources.count) if sources else ""
        resolved = sum(
            1
            for fact in model_facts
            if fact["status"] not in UNRESOLVED_STATUSES and fact["value"]
        )
        rows.append(
            {
                "n": position,
                "model_key": model_key,
                "attributes": {
                    key: candidate.get(key, "")
                    for _column, key in INVENTORY_COLUMNS
                    if key in candidate
                },
                "url": url,
                "price": prices.get(model_key),
                "scores": {
                    column["id"]: scores["rows"].get(model_key, {}).get(column["id"])
                    for column in scores["columns"]
                },
                "known_percent": (
                    round(resolved * 100 / expected_cells) if expected_cells else 0
                ),
                # Only the buyer's own recorded decision sets a candidate aside.
                # Research priority is the agent's judgement about where to spend
                # effort; it never removes an option from the buyer's attention.
                "discarded": bool(DECISION_PATTERN.search(candidate.get("reason", ""))),
                "discard_basis": DECISION_PATTERN.findall(candidate.get("reason", "")),
                "numbers": {},
                # A value the dictionary read out of the model name lives here,
                # marked, and never in `facts`: the recorded evidence is not
                # rewritten by an inference about a name.  `normalized` is the
                # value the filter and the counts group by; the cell still shows
                # what the source wrote.
                "derived": {},
                "normalized": {},
                "facts": model_facts,
            }
        )

    notices: list[dict[str, Any]] = []
    fact_columns: list[dict[str, Any]] = []
    for field in fields:
        field["parts"] = declared_parts.get(field["id"], [])
        if field["parts"]:
            # The profile declared the shape, so the declared type wins over any
            # guess from the values: a part that is money stays money even when
            # one model's amount is missing.
            for part in field["parts"]:
                fact_columns.append(
                    {
                        "key": field["id"] + PART_SEPARATOR + part["id"],
                        "field_id": field["id"],
                        "part_id": part["id"],
                        "label": f"{field['label']} — {part['label']}",
                        "unit": part["unit"],
                        "declared": part["type"],
                        "type": PART_COLUMN_TYPES[part["type"]],
                        "vocabulary": vocabulary.get((field["id"], part["id"]), {}),
                    }
                )
            continue
        fact_columns.append(
            {
                "key": field["id"],
                "field_id": field["id"],
                "part_id": "",
                "label": field["label"],
                "unit": field["unit"],
                "declared": "",
                "type": "",
                "vocabulary": vocabulary.get((field["id"], ""), {}),
            }
        )

    for column in fact_columns:
        cells = [
            fact
            for row in rows
            for fact in row["facts"]
            if fact["field_id"] == column["field_id"]
            and fact.get("part_id", "") == column["part_id"]
            and fact["status"] not in UNRESOLVED_STATUSES
        ]
        values = [fact["value"] for fact in cells]
        if not column["type"]:
            column["type"] = infer_type(values, column["unit"])
        parsed, unparsed = column_parse_stats(values, column["unit"])
        column["parsed"] = parsed
        column["unparsed"] = unparsed
        column["currencies"] = []
        column["bands"] = []
        composite_rows = [
            {
                "model_key": row["model_key"],
                "value": fact["value"],
                "unit": fact["unit"] or column["unit"],
            }
            for row in rows
            for fact in row["facts"]
            if fact["field_id"] == column["field_id"]
            and fact.get("part_id", "") == column["part_id"]
            and fact["status"] not in UNRESOLVED_STATUSES
            and physical_measurement_tuple(
                fact["value"], fact["unit"] or column["unit"]
            )
        ]
        if composite_rows:
            notices.append(
                {
                    "kind": "composite-dimension-needs-parts",
                    "column": column["key"],
                    "label": column["label"],
                    "rows": composite_rows,
                    "unparsed": len(composite_rows),
                }
            )
        if column["declared"] == "money":
            # An amount and its currency are two facts. Only an amount already
            # in the buyer's currency can be ranked; a foreign one is shown as
            # recorded, sorts last, and is never converted here.
            written = {fact["unit"] for fact in cells if fact["unit"]}
            # Only amounts known to be in one currency may be ranked against each
            # other. Without a recorded comparison currency, a column that holds
            # one currency is still comparable; a column that holds two is not,
            # and an amount with no currency recorded is not comparable with
            # anything, because the cell that would say so is empty.
            target = currency or (next(iter(written)) if len(written) == 1 else "")
            numbers: list[float] = []
            readable = 0
            derived = 0
            for row in rows:
                for fact in row["facts"]:
                    if (
                        fact["field_id"] != column["field_id"]
                        or fact.get("part_id", "") != column["part_id"]
                        or fact["status"] in UNRESOLVED_STATUSES
                    ):
                        continue
                    key = (row["model_key"], column["field_id"], column["part_id"])
                    conversion = conversions.get(key)
                    # A recorded conversion is what makes a foreign amount
                    # comparable. The recorded amount is used only when it is
                    # already in the currency everything else is ranked in.
                    if conversion and conversion["unit"] == target:
                        amount, _exact = parse_leading_number(conversion["value"])
                        if amount is not None:
                            derived += 1
                    elif fact["unit"] and target and fact["unit"] == target:
                        amount, _exact = parse_leading_number(fact["value"])
                    else:
                        amount = None
                    if amount is None:
                        continue
                    readable += 1
                    row.setdefault("numbers", {})[column["key"]] = amount
                    numbers.append(amount)
            column["derived"] = derived
            column["parsed"] = readable
            column["unparsed"] = len(cells) - readable
            column["currencies"] = sorted(written)
            column["bands"] = numeric_bands(numbers)
            if len(written) > 1 or (not target and cells):
                notices.append(
                    {
                        "kind": "mixed-currency",
                        "column": column["key"],
                        "label": column["label"],
                        "parsed": column["parsed"],
                        "unparsed": column["unparsed"],
                        "currencies": column["currencies"],
                    }
                )
            if column["unparsed"]:
                notices.append(
                    {
                        "kind": "unconverted-amounts",
                        "column": column["key"],
                        "label": column["label"],
                        "parsed": column["parsed"],
                        "unparsed": column["unparsed"],
                        "currencies": column["currencies"],
                    }
                )
            continue
        if column["type"] != "num":
            continue
        # Derived sort keys are produced here, once, so the page never parses a
        # number a second way. A value that does not open with an amount keeps
        # no key and is shown and counted as unresolved.
        numbers: list[float] = []
        written_currencies: set[str] = set()
        for row in rows:
            for fact in row["facts"]:
                if (
                    fact["field_id"] != column["field_id"]
                    or fact.get("part_id", "") != column["part_id"]
                    or fact["status"] in UNRESOLVED_STATUSES
                ):
                    continue
                if physical_measurement_tuple(
                    fact["value"], fact["unit"] or column["unit"]
                ):
                    continue
                amount, written = parse_amount(fact["value"])
                if amount is None:
                    continue
                row.setdefault("numbers", {})[column["key"]] = amount
                numbers.append(amount)
                if written:
                    written_currencies.add(written)
        column["bands"] = numeric_bands(numbers)
        column["currencies"] = sorted(written_currencies)
        # Amounts in different currencies sort against each other as if they
        # were one scale. Nothing is converted, so the mixture is named.
        if len(written_currencies) > 1:
            notices.append(
                {
                    "kind": "mixed-currency",
                    "column": column["key"],
                    "label": column["label"],
                    "parsed": parsed,
                    "unparsed": unparsed,
                    "currencies": sorted(written_currencies),
                }
            )
        if unparsed:
            notices.append(
                {
                    "kind": "unparsed-values",
                    "column": column["key"],
                    "label": column["label"],
                    "parsed": parsed,
                    "unparsed": unparsed,
                }
            )

    # A filter over a sparsely recorded field is an artefact of coverage wearing
    # the clothes of an answer.  Every material column now says how many rows it
    # cannot see, and a value the dictionary read out of a model name is carried
    # separately and marked.
    notices.extend(annotate_materials(rows, fact_columns))

    # -- A11 and A8, over every recorded value the buyer's table shows ------
    # A11: a value whose own text carries a span while the number this page
    # sorts, filters and bands it by is one endpoint of that span. The cell
    # still shows what the source wrote -- this package never rewrites a
    # recorded value -- but the buyer ranks by a number that hides half of it,
    # and until now nothing said so. `5410-6553 UAH` sorts as 5410.
    # A8: a value whose headline declares the product unavailable, full stop.
    # A bounded search never earns that verdict, and the doctrine has said so
    # since package 8 with nothing to enforce it.
    spans: list[dict[str, Any]] = []
    verdicts: list[dict[str, Any]] = []
    ranked = {column["key"]: column for column in fact_columns if column["type"] == "num"}
    for row in rows:
        for fact in row["facts"]:
            key = (
                f"{fact['field_id']}{PART_SEPARATOR}{fact['part_id']}"
                if fact.get("part_id") else fact["field_id"]
            )
            value = fact["value"]
            if absolute_unavailability_verdict(value):
                verdicts.append({
                    "model_key": row["model_key"], "column": key, "value": value,
                })
            span = source_span(value)
            if span is None:
                continue
            # The span and the number the buyer ranks by are often two *parts*
            # of one field: `F-06::note` says `5410-6553 UAH depending on
            # seller` and `F-06::amount` says `6553`. On this project one price
            # takes the bottom of its range and another the top, and the buyer
            # sorts them against each other with nothing saying so. So the
            # comparison is per field, not per cell.
            for candidate, column in ranked.items():
                if column["field_id"] != fact["field_id"]:
                    continue
                sorted_by = (row.get("numbers") or {}).get(candidate)
                if sorted_by is None or not span[0] <= sorted_by <= span[1]:
                    continue
                if candidate in (row.get("spans") or {}):
                    # One field, one finding: two parts of it may each carry
                    # the same span.
                    continue
                spans.append({
                    "model_key": row["model_key"], "column": candidate,
                    "label": column["label"], "value": value,
                    "written_in": key,
                    "low": span[0], "high": span[1], "sorted_by": sorted_by,
                    "endpoint": (
                        "low" if sorted_by == span[0]
                        else "high" if sorted_by == span[1] else "inside"
                    ),
                })
                row.setdefault("spans", {})[candidate] = {
                    "low": span[0], "high": span[1], "sorted_by": sorted_by,
                }
    if spans:
        notices.append({
            "kind": "span-collapsed-to-one-number",
            "column": "", "label": "", "parsed": 0, "unparsed": len(spans),
            "rows": spans,
            "columns": sorted({item["column"] for item in spans}),
        })
    if verdicts:
        notices.append({
            "kind": "absolute-unavailability-verdict",
            "column": "", "label": "", "parsed": 0, "unparsed": len(verdicts),
            "rows": verdicts,
            "columns": sorted({item["column"] for item in verdicts}),
        })

    priced = sum(1 for row in rows if (row.get("price") or {}).get("amount") is not None)
    if not priced:
        notices.append(
            {
                "kind": "no-priced-rows",
                "column": "price",
                "label": "",
                "parsed": 0,
                "unparsed": len(rows),
            }
        )
    if not currency:
        notices.append(
            {
                "kind": "no-comparison-currency",
                "column": "price",
                "label": "",
                "parsed": 0,
                "unparsed": 0,
            }
        )

    attribute_columns: list[dict[str, str]] = []
    for _column, key in INVENTORY_COLUMNS:
        present = [row["attributes"].get(key, "") for row in rows if key in row["attributes"]]
        if not any(present):
            continue
        attribute_columns.append(
            {"id": key, "label": key.replace("_", " "), "type": infer_type(present)}
        )

    # R9-2: the four availability states, on the line the buyer reads.
    # The derivation and its "how established" line governed the channel table,
    # which the buyer never opens; what he reads is a free-text column where a
    # page that would not open can be written up as "cannot be bought". Every
    # row carries the derived state now, including the rows nobody checked --
    # `no channel checked` is a different statement from `not available`, and
    # collapsing the two is the fault this whole item exists for.
    checks_by_model: dict[str, list[dict[str, str]]] = {}
    for check in parse_availability_checks(
        [inventory, one_document(files, "prices")]
    ):
        checks_by_model.setdefault(compact_identity(check["model"]), []).append(check)
    for row in rows:
        attributes = row["attributes"]
        key = compact_identity(
            f"{attributes.get('brand', '')} {attributes.get('model', '')}"
        )
        found = checks_by_model.get(key, [])
        state = derive_availability(found)
        row["availability"] = {
            "state": state,
            "label": AVAILABILITY_STATES[state],
            "basis": availability_basis(found),
            "channels": len(found),
        }

    # R7: what the list does not contain, computed from the census the project
    # holds rather than reproduced from an earlier run's output.  Every row
    # whose brand carries a state gets it, so the buyer meets it twice: once as
    # a summary before the list, once on the line he is looking at.
    gap = collection_gap(inventory, rows)
    if gap:
        for row in rows:
            state = gap["states"].get(
                brand_identity(row["attributes"].get("brand", ""))
            )
            row["brand_state"] = dict(state) if state else None

    return {
        "schema": TABLE_PAYLOAD_SCHEMA,
        "generated": date.today().isoformat(),
        # E4. `generated` was a date with no time, and a date cannot say whether
        # a page is older than the data under it. The evidence that made this a
        # rule: on the third pilot's run folder all ELEVEN derived pages predate
        # the last write to the canonical layer they project -- the page named
        # "current" by 47 minutes against the layer it shows, the oldest by 87
        # hours. R14 reported "eight of eight" because it compared only the E2-E5
        # layer and read the four finalist pages as fresh; that was this file's
        # own `DERIVED_FROM` gap showing up inside the measurement built to
        # expose it. `built_at` carries the time; `source_digest` carries what
        # it was built from, and that is the part a clock cannot lie about -- a
        # synced or copied file gets a new mtime and keeps its digest.
        "built_at": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "source_digest": source_digest(files),
        "back_link": note_filename(files, "user-market-overview"),
        "project": project_name,
        "currency": currency,
        "language": language_match.group(1) if language_match else "",
        "statuses": sorted(FACT_STATUSES),
        "attribute_columns": attribute_columns,
        "score_columns": scores["columns"],
        "fields": fields,
        "fact_columns": fact_columns,
        "conversions": [
            {"model_key": key[0], "field_id": key[1], "part_id": key[2], **record}
            for key, record in sorted(conversions.items())
        ],
        "notices": notices,
        # Keyed states travel per row; the summary keeps the lists.
        "collection_gap": {
            key: value for key, value in (gap or {}).items() if key != "states"
        } or None,
        "rows": rows,
    }


STYLE = """
:root{color-scheme:light;--surface:#fcfcfb;--plane:#f9f9f7;--text:#0b0b0b;--text2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;--accent:#2a78d6;--good:#0ca30c;--warn:#fab219;--crit:#d03b3b;--ring:rgba(11,11,11,0.10)}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--surface:#1a1a19;--plane:#0d0d0d;--text:#fff;--text2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;--accent:#3987e5;--ring:rgba(255,255,255,0.10)}}
*{box-sizing:border-box}
body{margin:0;background:var(--plane);color:var(--text);font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{padding:16px 14px 40px;max-width:1900px;margin:0 auto}
h1{font-size:20px;margin:0 0 3px}
.sub{color:var(--text2);margin:0 0 14px;font-size:13px;max-width:1100px}
.panel{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:11px 13px;margin-bottom:12px}
.tiles{display:flex;flex-wrap:wrap;gap:7px}
.tile{border:1px solid var(--ring);border-radius:9px;padding:6px 10px;min-width:96px;cursor:pointer;background:transparent;color:inherit;text-align:left}
.tile.stat{cursor:default}
.tile:not(.stat):hover{border-color:var(--accent)}
.tile b{font-size:17px;display:block;font-variant-numeric:tabular-nums}
.tile span{color:var(--muted);font-size:11px}
.layout{display:grid;grid-template-columns:288px minmax(0,1fr);gap:14px;align-items:start}
@media (max-width:1100px){.layout{grid-template-columns:1fr}}
.side{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:11px 13px;position:sticky;top:10px;max-height:88vh;overflow:auto}
.dist{margin-bottom:13px}
.dist h4{margin:0 0 6px;font-size:12px;color:var(--text2);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.drow{display:grid;grid-template-columns:1fr 44px 34px;gap:7px;align-items:center;padding:1px 0;cursor:pointer}
.drow:hover .dlab{color:var(--accent)}
.dlab{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dbar{height:7px;background:var(--grid);border-radius:99px;overflow:hidden}
.dbar i{display:block;height:100%;background:var(--accent)}
.dn{text-align:right;color:var(--text2);font-variant-numeric:tabular-nums}
.bar{display:flex;flex-wrap:wrap;gap:7px;align-items:center;margin-bottom:10px}
input,select,button{font:inherit;color:var(--text)}
input[type=search],input[type=text],input.mm,select{padding:4px 7px;border:1px solid var(--axis);border-radius:6px;background:var(--surface)}
input[type=search]{min-width:210px;padding:6px 9px}
button.b{padding:6px 10px;border:1px solid var(--axis);border-radius:7px;background:transparent;color:var(--text2);cursor:pointer}
button.b:hover{border-color:var(--accent);color:var(--accent)}
button.b.on{border-color:var(--accent);color:var(--accent)}
.tblbox{overflow:auto;max-height:82vh;border:1px solid var(--ring);border-radius:10px;background:var(--surface)}
table{border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums;white-space:nowrap;table-layout:fixed}
td{overflow:hidden;text-overflow:ellipsis}
th,td{border-bottom:1px solid var(--grid);border-right:1px solid var(--grid);padding:4px 7px;text-align:left;background:var(--surface)}
thead th{position:sticky;top:0;z-index:6;cursor:pointer;font-size:11px;color:var(--text2);font-weight:600;text-transform:uppercase;letter-spacing:.03em;user-select:none;overflow:hidden}
thead tr.flt th{top:27px;cursor:auto;padding:3px 4px;text-transform:none;letter-spacing:0}
tbody tr:nth-child(even) td{background:color-mix(in srgb,var(--text) 2%,var(--surface))}
td.f,th.f{position:sticky;z-index:5}
thead th.f{z-index:7}
tr.ex td{opacity:.38;text-decoration:line-through}
td.num,th.num{text-align:right}
td.m{cursor:pointer;font-weight:600}
td.m:hover{color:var(--accent)}
.srt{color:var(--accent);font-size:10px;margin-left:3px}
.pill{display:inline-block;padding:0 6px;border-radius:99px;font-size:11px;border:1px solid var(--ring)}
.ok{color:var(--good);border-color:color-mix(in srgb,var(--good) 45%,transparent)}
.no{color:var(--crit);border-color:color-mix(in srgb,var(--crit) 45%,transparent)}
.wr{color:var(--warn);border-color:color-mix(in srgb,var(--warn) 55%,transparent)}
.unk{color:var(--muted)}
.weak{color:var(--warn);border-bottom:1px dotted currentColor}
.lnk{color:var(--accent);text-decoration:none}
.lnk:hover{text-decoration:underline}
input.mm{width:52px;padding:3px 5px}
tr.det td{white-space:normal;background:var(--plane);overflow:visible}
.dinner{position:sticky;left:0;width:min(1040px,96vw)}
tr.det dl{display:grid;grid-template-columns:minmax(190px,260px) 1fr;gap:3px 14px;margin:6px 0}
tr.det dt{color:var(--text2)}
tr.det dd{margin:0}
tr.det a{color:var(--accent);word-break:break-all;font-size:11px}
.colpick{display:none;position:absolute;z-index:20;background:var(--surface);border:1px solid var(--ring);border-radius:9px;padding:10px;box-shadow:0 8px 24px rgba(0,0,0,.16);max-height:60vh;overflow:auto}
.colpick.open{display:block}
.colpick label{display:block;padding:2px 0;white-space:nowrap}
.cnt{color:var(--text2);margin:8px 2px}
.notices{color:var(--text2);font-size:11.5px;margin:0 2px 9px;line-height:1.5}
.notices b{color:var(--warn)}
.cov{color:var(--warn);font-size:10px;margin-left:4px;font-weight:600}
.gap{border:1px solid var(--ring);border-left:3px solid var(--warn);border-radius:9px;padding:11px 13px;margin:0 0 14px;background:var(--plane);font-size:12px;line-height:1.55;color:var(--text2)}
.gap h2{font-size:13px;margin:0 0 5px;color:var(--text)}
.gap .lead{margin:0 0 8px}
.gap .grp{margin:7px 0 0}
.gap .grp b{color:var(--text)}
.gap .caveat{color:var(--muted);font-style:italic}
/* R17-5.2: the ranking answers which is ahead, the comparison answers by how
   much and in what. Two to four columns, the field names down the side, and a
   switch that hides every row where the chosen options agree. */
.cmp{margin:10px 0;border:1px solid var(--ring);border-radius:10px;background:var(--surface);padding:10px 12px;overflow:auto;max-height:70vh}
.cmp table{width:auto;min-width:100%}
.cmp th,.cmp td{border-bottom:1px solid var(--grid);padding:5px 8px;text-align:left;white-space:normal;vertical-align:top}
.cmp thead th{position:sticky;top:0;background:var(--surface);z-index:2;font-weight:600;text-transform:none;letter-spacing:0;font-size:12px;color:var(--text)}
.cmp tr.same{opacity:.55}
.cmp .cmphead{display:flex;gap:8px;align-items:center;margin-bottom:8px;flex-wrap:wrap}
.cmp .cmpnote{color:var(--muted)}
.vf{position:relative}
.vfb{width:100%;text-align:left;font:inherit;padding:2px 4px;border:1px solid var(--ring);border-radius:4px;background:transparent;color:inherit;cursor:pointer}
/* R17-5.1: the buyer found this in Safari and Firefox -- the panel was absolutely positioned inside a `th` that is both `overflow:hidden` and inside `.tblbox{overflow:auto}`, so it was clipped to a sliver. It now lives at body level and is placed from the button's own rectangle, which is what `colpick` beside it already did. */
.vfp{display:none;position:fixed;z-index:60;min-width:200px;max-height:min(320px,60vh);overflow:auto;padding:4px;border:1px solid var(--ring);border-radius:6px;background:var(--surface);box-shadow:0 8px 24px rgba(0,0,0,.16)}
.vfp.open{display:block}
.vfp label{display:flex;gap:6px;align-items:center;padding:2px 4px;white-space:nowrap}
.vfp label span:first-of-type{flex:1}
.vfn{opacity:.65;font-variant-numeric:tabular-nums}
.vfa{display:flex;gap:6px;padding:2px 4px 4px}
.gap .chip{display:inline-block;margin:3px 6px 0 0;padding:1px 6px;border:1px solid var(--ring);border-radius:6px;white-space:nowrap}
.gap .chip.here{border-color:var(--warn);color:var(--text)}
.gap summary{cursor:pointer;color:var(--accent)}
.bstate{color:var(--warn)}
.unsorted{color:var(--text2);border-bottom:1px dotted var(--warn)}
.derived{color:var(--text2);border-bottom:1px dotted var(--axis);font-size:11.5px}
.hint{color:var(--muted);font-size:11.5px;margin-top:7px}
"""


SCRIPT = """
const BANDS=__BAND_COUNT__;
const DATA=JSON.parse(document.getElementById('research-purchase-data').textContent);
const L=JSON.parse(document.getElementById('research-purchase-labels').textContent);
const EMPTY=L.empty;
const SEP='::';
// Every number in this page was parsed once, by the generator, and travels in
// the payload. Nothing here parses a value a second way.
const ROWS=DATA.rows.map((r,i)=>{
  const cells={},status={},fact={},unit={};
  // A plain value and a declared part share one key space: the part named or not.
  (r.facts||[]).forEach(f=>{const k=f.part_id?(f.field_id+SEP+f.part_id):f.field_id;
    if(!(k in cells)){cells[k]=f.value;status[k]=f.status;fact[k]=f;unit[k]=f.unit||'';}});
  const o={_i:i,n:r.n,model_key:r.model_key,url:r.url||'',known:r.known_percent,
    price:(r.price&&r.price.amount!=null)?r.price.amount:null,
    orig:(r.price&&r.price.original)?r.price.original:'',
    seller:(r.price&&r.price.seller)?r.price.seller:'',
    _status:status,_fact:fact,_raw:{},_unit:{},_derived:(r.derived||{}),
    _norm:(r.normalized||{}),_recordedDiscard:!!r.discarded};
  Object.keys(r.attributes||{}).forEach(k=>{o[k]=r.attributes[k];});
  Object.keys(r.scores||{}).forEach(k=>{o[k]=r.scores[k];});
  // R7-2: what the census records about how this row's brand was collected.
  // A column rather than a marker, so it sorts, filters, groups in the side
  // panel and leaves in the CSV like every other fact about the row.
  o._bstate=r.brand_state||null;
  o.brand_state=o._bstate?(L['brand_state_'+o._bstate.state]||o._bstate.state):'';
  // R9-2: the derived availability state and the line that says how it was
  // established, on the row rather than in a table the buyer never opens.
  o._avail=r.availability||null;
  o.availability=o._avail?(L['availability_state_'+o._avail.state]||o._avail.label):'';
  DATA.fact_columns.forEach(c=>{
    const raw=cells[c.key], st=status[c.key];
    const unresolved=(st==='unknown'||st==='conflicting'||raw===undefined||raw==='');
    o._raw[c.key]=unresolved?null:String(raw);
    o._unit[c.key]=unresolved?'':(unit[c.key]||'');
    o[c.key]=unresolved?null:(c.type==='num'?((r.numbers||{})[c.key]??null):String(raw));
  });
  // The normalised token lives on `_norm` and nowhere else. R2.1 copied it over
  // the row's own value here, and a buyer who typed a brand's own word for a
  // material -- printed in twenty cells of the third pilot's screen -- got
  // nothing back, because the value the filter and the search read was no longer
  // the value the cell printed. Filters, bars, sort and counts read `normValue`;
  // the search matches the raw string *and* the normalised token.
  return o;});
const RANK={'unknown':0,'conflicting':1,'anecdotal':2,'corroborated':3,'verified-primary':4};
const statusText=s=>L['status_'+s]||s;
ROWS.forEach(r=>{
  let weakest=null;
  DATA.fact_columns.forEach(f=>{const s=r._status[f.key];
    if(s===undefined)return;
    if(weakest===null||(RANK[s]??9)<(RANK[weakest]??9))weakest=s;});
  r._weakest=weakest;
  r.evidence=weakest===null?null:statusText(weakest);});
const FIELD=Object.assign(Object.create(null),Object.fromEntries(DATA.fact_columns.map(c=>[c.key,c])));
const VOCAB=Object.assign(Object.create(null),Object.fromEntries(
  DATA.fact_columns.map(c=>[c.key,Object.assign(Object.create(null),c.vocabulary||{})])));
const CONV=Object.create(null);(DATA.conversions||[]).forEach(c=>{CONV[c.model_key+'|'+c.field_id+'|'+c.part_id]=c;});
function bandsFor(c){
  const f=FIELD[c.k];
  if(f)return (f.bands||[]).map(b=>({min:b.min,max:b.max,maxIncl:!!b.max_inclusive}));
  const vals=ROWS.map(r=>sortValue(r,c.k)).filter(v=>typeof v==='number').sort((a,b)=>a-b);
  if(vals.length<2)return [];
  const lo=vals[0],hi=vals[vals.length-1];if(lo===hi)return [];
  const out=[];
  for(let i=0;i<BANDS;i++)out.push({min:lo+(hi-lo)*i/BANDS,max:lo+(hi-lo)*(i+1)/BANDS,maxIncl:i===BANDS-1});
  return out;
}
const money=DATA.currency?(L.price+', '+DATA.currency):L.price;
const COLS=[{k:'n',l:L.index,t:'num',w:44,f:1},{k:'model_key',l:L.identifier,t:'text',w:96,f:1,h:1}];
DATA.attribute_columns.forEach(c=>{
  const isModel=(c.id==='model');
  COLS.push({k:c.id,l:L['attr_'+c.id]||c.label,t:c.type,w:isModel?230:(c.id==='reason'?260:120),f:isModel||c.id==='brand'?1:0,cls:isModel?'m':'',h:c.id==='reason'?1:0});});
if(ROWS.some(r=>r.brand_state))COLS.push({k:'brand_state',l:L.brand_coverage,t:'cat',w:230,cls:'bstate'});
if(ROWS.some(r=>r.availability))COLS.push({k:'availability',l:L.availability,t:'cat',w:250,cls:'bstate'});
COLS.push({k:'url',l:L.link,t:'text',w:154});
if(ROWS.some(r=>r.price!=null)) COLS.push({k:'price',l:money,t:'num',w:112});
if(ROWS.some(r=>r.orig)) COLS.push({k:'orig',l:L.original_price,t:'text',w:130,h:1});
if(ROWS.some(r=>r.seller)) COLS.push({k:'seller',l:L.seller,t:'cat',w:150,h:1});
DATA.score_columns.forEach(c=>COLS.push({k:c.id,l:c.label+(c.unit?', '+c.unit:''),t:'num',w:110}));
// `eqv` is "this column has a closed vocabulary, whatever its inferred shape".
// A material column has one by construction -- the dictionary's values -- and on
// the real project it is inferred `text`, so under R2.1 the buyer got a
// `contains` box, no equality filter, and therefore no coverage sentence at all.
DATA.fact_columns.forEach(c=>COLS.push({k:c.key,l:c.label+(c.unit?', '+c.unit:''),t:c.type,w:c.type==='num'?104:170,fld:1,eqv:!!c.material}));
const MAT=Object.create(null);
(DATA.notices||[]).forEach(n=>{if(n.kind==='value-filter-coverage')MAT[n.column]=n;});
COLS.push({k:'known',l:L.known,t:'num',w:84});
COLS.push({k:'evidence',l:L.evidence,t:'cat',w:170});
COLS.push({k:'verdict',l:L.verdict,t:'cat',w:112});
if(!COLS.some(c=>c.cls==='m')){const first=COLS.find(c=>c.k==='model_key');if(first){first.h=0;first.cls='m';first.w=180;}}
const el=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]));
const host=u=>{try{return new URL(u).hostname.replace('www.','')}catch(e){return u}};
const nf=v=>(Math.round(v*100)/100).toLocaleString(DATA.language||undefined);
let sorts=[{k:COLS[0].k,d:1}];
const filt={};const excl=new Set();let hidex=true;
// The recorded decision is where the view starts, not a second opinion beside it.
ROWS.forEach(r=>{if(r._recordedDiscard)excl.add(r._i);});
// Attribute columns whose values are a closed enumeration this package defines.
// Brand, model, version and generation are recorded identity, not a vocabulary:
// a SKU that happens to read `target` is a SKU, not a research priority.
const ENUM_ATTR=new Set(['condition','budget','eligibility','review_state','priority']);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const term=(k,v)=>{
  if(v===null||v===undefined||v==='')return v;
  // A lookup must never reach through Object.prototype: `toString` is a value a
  // source can record, and reading the inherited member would show the buyer
  // something no canonical row carries.
  if(ENUM_ATTR.has(k))return own(L,'value_'+v)?L['value_'+v]:v;
  const dict=VOCAB[k];
  return (dict&&own(dict,v))?dict[v]:v;
};
function value(r,k){return r[k]===undefined?null:r[k];}
// What the row means, as opposed to what it says: one filter value collects
// every spelling of aluminium and the values the dictionary read out of a model
// name. Where nothing was normalised this is the recorded value itself, so an
// unreadable spelling still groups, sorts and filters as itself.
function normValue(r,k){return (r._norm&&own(r._norm,k))?r._norm[k]:value(r,k);}
// The single rule for "is this number inside this range". The bar the buyer
// counts and the filter the buyer clicks call it, so they cannot disagree.
function inRange(v,f){
  if(typeof v!=='number')return false;
  if(f.min!=null&&v<f.min)return false;
  if(f.max!=null){ if(f.maxIncl===false){ if(!(v<f.max))return false; } else if(v>f.max)return false; }
  return true;
}
// The sentence behind the state: which shops carried the brand, or what the
// maker's catalogue published against what this census holds.
function stateDetail(s){
  if(!s)return '';
  if(s.state==='__NOT_OPENED__')
    return `${L.brand_state_detail_shops} ${(s.surfaces||[]).join(', ')}`;
  if(s.state==='__SHORT__')
    return `${L.brand_state_detail_published} ${s.published}; ${L.brand_state_detail_recorded} ${s.recorded}`;
  return String(s.scope||'');
}
function display(r,c){
  const v=value(r,c.k);
  if(c.k==='availability')
    return v?`<span title="${esc(L.availability_basis)}: ${esc(r._avail?r._avail.basis:'')}">${esc(v)}</span>`
      :`<span class="unk">\u2014</span>`;
  if(c.k==='brand_state')
    return v?`<span title="${esc(stateDetail(r._bstate))}">${esc(v)}</span>`:`<span class="unk">\u2014</span>`;
  if(c.k==='verdict') return excl.has(r._i)?`<span class="pill no">${esc(L.verdict_dropped)}</span>`:`<span class="pill ok">${esc(L.verdict_kept)}</span>`;
  if(c.k==='url') return v?`<a class="lnk" href="${esc(v)}" target="_blank" rel="noopener">${esc(host(v))}</a>`:`<span class="unk">—</span>`;
  if(c.fld){
    const raw=r._raw[c.k];
    const der=r._derived[c.k];
    if(der) return `<span class="derived" title="${esc(L.derived_from_name)}: ${esc(der.token)}`
      +`${raw?' \u00b7 '+esc(L.recorded_as)+' '+esc(raw):''}">${esc(term(c.k,der.value))}`
      +` <span class="unk">\u2731</span></span>`;
    if(raw===null||raw===undefined||raw==='') return `<span class="unk">—</span>`;
    const s=r._status[c.k],weak=(s==='anecdotal');
    // A numeric column shows what was recorded, annotation and all, and sorts
    // by the amount the value opens with. Nothing recorded is replaced.
    const named=term(c.k,raw);
    const col=FIELD[c.k]||{};
    const money=col.declared==='money';
    const cur=r._unit[c.k];
    if(money){
      // What the source said, always, and beside it the converted figure marked
      // as derived with the rate that produced it. Nobody comparing prices at a
      // glance should mistake arithmetic for a quoted price.
      const conv=CONV[r.model_key+'|'+col.field_id+'|'+col.part_id];
      const quoted=`${esc(named)}${cur?' '+esc(cur):''}`;
      if(!conv)return `<span title="${esc(hover(r,c))}">${quoted}</span>`;
      return `<span title="${esc(hover(r,c))}">${quoted} <span class="derived">`
        +`\u2248 ${esc(typeof v==='number'?nf(v):conv.value)} ${esc(conv.unit)}</span></span>`;
    }
    let shown=(c.t==='num'&&typeof v==='number'&&String(v)===raw)?nf(v):named;
    const hint=(c.t==='num'&&typeof v!=='number')?` ${esc(L.not_sortable)}`:'';
    return `<span class="${weak?'weak':''}${(c.t==='num'&&typeof v!=='number')?' unsorted':''}" title="${esc(statusText(s||''))}${hint}">${esc(shown)}</span>`;}
  if(v===null||v===undefined||v==='') return `<span class="unk">—</span>`;
  if(c.t==='num') return nf(v);
  return esc(term(c.k,v));
}
// A recorded fact hovers as it was recorded; an enumeration this package owns
// hovers in the buyer's language, like the cell itself.
function hover(r,c){
  if(c.fld){
    const raw=r._raw[c.k];
    if(raw==null)return '';
    const col=FIELD[c.k]||{};
    if(col.declared==='money'){
      const conv=CONV[r.model_key+'|'+col.field_id+'|'+col.part_id];
      const quoted=`${L.recorded_as} ${raw}${r._unit[c.k]?' '+r._unit[c.k]:''}`;
      return conv?`${quoted} \u00b7 ${L.converted_to} ${conv.value} ${conv.unit} `
        +`\u00b7 ${L.at_rate} ${conv.rate} \u00b7 ${conv.rate_source}`:quoted;
    }
    return raw;
  }
  const v=value(r,c.k);
  return v==null?'':term(c.k,v);
}
function sortValue(r,k){
  if(k==='verdict')return excl.has(r._i)?L.verdict_dropped:L.verdict_kept;
  return term(k,normValue(r,k));}
function distinct(k){const s=new Set();ROWS.forEach(r=>{const v=sortValue(r,k);s.add(v===null||v===undefined||v===''?EMPTY:v)});
  return [...s].sort((a,b)=>a===EMPTY?1:b===EMPTY?-1:String(a).localeCompare(String(b),DATA.language||undefined));}
function pass(r){
  const q=el('q').value.trim().toLowerCase();
  if(q){const parts=[];
    // Both vocabularies: what the source wrote, and what the dictionary read out
    // of it. `DAC` is printed in the cell and normalises to `aluminium`, and a
    // search that knew only one of the two would answer nothing to one of them.
    COLS.filter(c=>c.t==='text'||c.t==='cat').forEach(c=>{
      parts.push(value(r,c.k)||'');
      const raw=r._raw?r._raw[c.k]:undefined; if(raw!=null&&raw!=='')parts.push(raw);
      const n=normValue(r,c.k); if(n!=null&&n!=='')parts.push(n);
      const t=sortValue(r,c.k); if(t!=null&&t!=='')parts.push(t);});
    const hay=parts.join(' ').toLowerCase();
    if(!hay.includes(q)&&!String(r.model_key).toLowerCase().includes(q)) return false;}
  if(hidex&&excl.has(r._i)) return false;
  for(const k in filt){
    const f=filt[k];if(!f)continue;const v=sortValue(r,k);
    if(f.eq!==undefined){const vv=(v===null||v===undefined||v==='')?EMPTY:v;if(String(vv)!==String(f.eq))return false;}
    // E2: the buyer had "in UA" and "in UA, in stock" and could pick only one.
    // `sel` is a list, `eq` above is the one-value form every other entry point
    // still sets -- a tile, an analytics bar, a coverage button all mean exactly
    // this value, and they keep working unchanged.
    if(f.sel){const vv=(v===null||v===undefined||v==='')?EMPTY:v;
      if(!f.sel.some(x=>String(x)===String(vv)))return false;}
    if(f.txt){const needle=f.txt.toLowerCase();
      const raw=r._raw?r._raw[k]:undefined;
      const hay=[v,raw,normValue(r,k)].filter(x=>x!=null&&x!=='').join(' ').toLowerCase();
      if(!hay.includes(needle))return false;}
    if(f.unranked){const raw=r._raw[k];
      if(raw===null||raw===undefined||raw===''||typeof v==='number')return false;}
    if((f.min!=null||f.max!=null)&&!inRange(v,f))return false;
  }
  return true;
}
// One reading of a categorical filter whatever set it: `eq` is one value, `sel`
// is a list, and everything downstream asks this rather than branching.
function selectionOf(f){
  if(!f)return new Set();
  if(f.sel)return new Set(f.sel.map(String));
  if(f.eq!==undefined)return new Set([String(f.eq)]);
  return new Set();
}
function setSelection(k,values){
  const list=[...values];
  if(!list.length){if(filt[k]){delete filt[k].sel;delete filt[k].eq;
    if(!filt[k].txt&&filt[k].min==null&&filt[k].max==null&&!filt[k].unranked)delete filt[k];}}
  else {filt[k]=filt[k]||{};delete filt[k].eq;filt[k].sel=list;}
}
// E2's "within the current slice": what each value would give if you chose it,
// counted over the rows that pass every *other* filter and the search. Counting
// over the whole table would answer a question nobody asked.
function sliceWithout(k){
  const kept=filt[k];
  if(kept===undefined)return ROWS.filter(pass);
  delete filt[k];
  const list=ROWS.filter(pass);
  filt[k]=kept;
  return list;
}
function valueCounts(k){
  const counts=new Map();
  sliceWithout(k).forEach(r=>{const v=sortValue(r,k);
    const key=(v===null||v===undefined||v==='')?EMPTY:v;
    counts.set(String(key),(counts.get(String(key))||0)+1);});
  return counts;
}
function sortRows(list){
  return list.sort((a,b)=>{
    for(const s of sorts){
      let x=sortValue(a,s.k),y=sortValue(b,s.k);
      const ex=(x===null||x===undefined||x===''),ey=(y===null||y===undefined||y==='');
      if(ex&&ey)continue;if(ex)return 1;if(ey)return -1;
      let r=(typeof x==='number'&&typeof y==='number')?x-y:String(x).localeCompare(String(y),DATA.language||undefined);
      if(r)return r*s.d;
    }
    return a.n-b.n;
  });
}
function header(){
  const vis=COLS.filter(c=>!c.h);
  // 56, not 34: the sticky first cell carries two checkboxes since R17-5.2 --
  // discard, and put side by side. A header offset that still says 34 puts
  // every frozen column half under the one before it.
  el('t').style.width=(56+vis.reduce((a,c)=>a+c.w,0))+'px';
  let off=56,offs={};vis.forEach(c=>{if(c.f){offs[c.k]=off;off+=c.w;}});
  let h=`<tr><th class="f" style="left:0;width:56px" title="${esc(L.select_all_title)}"><input type="checkbox" id="selall"></th>`;
  vis.forEach(c=>{
    const i=sorts.findIndex(s=>s.k===c.k);
    const badge=i>=0?`<span class="srt">${i+1}${sorts[i].d>0?'\\u25b2':'\\u25bc'}</span>`:'';
    const f=FIELD[c.k];
    const gap=(f&&c.t==='num'&&f.unparsed)?`<span class="cov" title="${esc(L.sorted_as_numbers)}">${f.parsed}/${f.parsed+f.unparsed}</span>`:'';
    h+=`<th data-k="${esc(c.k)}" class="${c.f?'f ':''}${c.t==='num'?'num':''}" style="${c.f?`left:${offs[c.k]}px;`:''}width:${c.w}px" title="${esc(c.l)}">${esc(c.l)}${gap}${badge}</th>`;});
  h+=`</tr><tr class="flt"><th class="f" style="left:0"></th>`;
  vis.forEach(c=>{
    const f=filt[c.k]||{};let ctl='';
    if(c.t==='num') ctl=`<input class="mm" type="text" inputmode="decimal" placeholder="${esc(L.from)}" data-fk="${esc(c.k)}" data-fp="min" value="${f.min==null?'':f.min}"><input class="mm" type="text" inputmode="decimal" placeholder="${esc(L.to)}" data-fk="${esc(c.k)}" data-fp="max" value="${f.max==null?'':f.max}">`;
    else if(c.t==='cat'||c.eqv){
      const chosen=selectionOf(f);
      const counts=valueCounts(c.k);
      const values=distinct(c.k);
      const label=chosen.size?fmt(L.filter_selected,{n:chosen.size,total:values.length}):L.all;
      ctl=`<div class="vf"><button class="vfb" data-vf="${esc(c.k)}" title="${esc(L.filter_values)}">${esc(label)}</button></div>`;}
    else ctl=`<input type="text" placeholder="${esc(L.contains)}" data-fk="${esc(c.k)}" data-fp="txt" style="width:100%" value="${esc(f.txt||'')}">`;
    h+=`<th class="${c.f?'f ':''}" style="${c.f?`left:${offs[c.k]}px;`:''}">${ctl}</th>`;});
  el('th').innerHTML=h+'</tr>';
}
function tiles(list){
  const T=[[L.shown,list.length,L.of+' '+ROWS.length,null]];
  DATA.statuses.forEach(s=>{
    const n=list.filter(r=>r._weakest===s).length;
    if(n)T.push([statusText(s),n,L.evidence,{k:'evidence',v:statusText(s)}]);});
  const prices=list.map(r=>r.price).filter(v=>v!=null).sort((a,b)=>a-b);
  if(prices.length)T.push([L.median,nf(prices[Math.floor(prices.length/2)]),money,null]);
  T.push([L.discarded,excl.size,L.verdict,null]);
  el('tiles').innerHTML=T.map(t=>t[3]
    ?`<button class="tile" data-k="${esc(t[3].k)}" data-v="${esc(t[3].v)}"><b>${esc(t[1])}</b><span>${esc(t[0])} — ${esc(t[2])}</span></button>`
    :`<div class="tile stat"><b>${esc(t[1])}</b><span>${esc(t[0])} — ${esc(t[2])}</span></div>`).join('');
}
function analytics(list){
  const blocks=[];
  const catCols=COLS.filter(c=>c.t==='cat'&&c.k!=='verdict');
  catCols.forEach(c=>{
    const m=new Map();
    list.forEach(r=>{const v=sortValue(r,c.k);const key=(v===null||v===undefined||v==='')?EMPTY:v;m.set(key,(m.get(key)||0)+1);});
    if(!m.size)return;
    const arr=[...m].sort((a,b)=>b[1]-a[1]);const mx=Math.max(1,...arr.map(x=>x[1]));
    blocks.push(`<div class="dist"><h4>${esc(c.l)}</h4>`+arr.map(([v,n])=>
      `<div class="drow" data-k="${esc(c.k)}" data-v="${esc(v)}"><span class="dlab${v===EMPTY?' unk':''}">${esc(v)}</span><span class="dbar"><i style="width:${Math.round(n/mx*100)}%"></i></span><span class="dn">${n}</span></div>`).join('')+`</div>`);});
  COLS.filter(c=>c.t==='num'&&c.k!=='n'&&c.k!=='known').forEach(c=>{
    const bands=bandsFor(c);
    if(!bands.length)return;
    const count=f=>list.filter(r=>inRange(sortValue(r,c.k),f)).length;
    const mx=Math.max(1,...bands.map(count));
    // A recorded amount that cannot be ranked is not missing data. Counting it
    // as "no data found" would tell the buyer nothing was found for a row that
    // carries a price, and contradict the coverage the column reports.
    const noValue=list.filter(r=>{const raw=r._raw[c.k];return raw===null||raw===undefined||raw===''}).length;
    const notRanked=list.filter(r=>{const raw=r._raw[c.k];
      return raw!==null&&raw!==undefined&&raw!==''&&typeof sortValue(r,c.k)!=='number'}).length;
    blocks.push(`<div class="dist"><h4>${esc(c.l)}</h4>`+bands.map(b=>{const n=count(b);
      return `<div class="drow" data-k="${esc(c.k)}" data-min="${b.min}" data-max="${b.max}" data-mi="${b.maxIncl?1:0}"><span class="dlab">${esc(nf(b.min))} – ${esc(nf(b.max))}</span><span class="dbar"><i style="width:${Math.round(n/mx*100)}%"></i></span><span class="dn">${n}</span></div>`;}).join('')
      +(notRanked?`<div class="drow" data-k="${esc(c.k)}" data-u="1"><span class="dlab weak">${esc(L.recorded_not_ranked)}</span><span class="dbar"></span><span class="dn">${notRanked}</span></div>`:'')
      +`<div class="drow" data-k="${esc(c.k)}" data-v="${esc(EMPTY)}"><span class="dlab unk">${esc(L.no_data)}</span><span class="dbar"></span><span class="dn">${noValue}</span></div></div>`);});
  el('dists').innerHTML=blocks.join('');
}
// "46 of 515 records aluminium" is an answer; "46 of 515 records aluminium, 330
// have no record at all" is the same answer with its coverage attached, and only
// the second one can be acted on. A filter over a sparsely recorded field is
// otherwise an artefact of coverage wearing the clothes of an answer.
function coverage(){
  const lines=[];
  Object.keys(filt).forEach(k=>{
    const f=filt[k];if(!f||f.eq===undefined||f.eq===EMPTY)return;
    const c=COLS.find(x=>x.k===k);if(!c)return;
    const matched=ROWS.filter(r=>{const v=sortValue(r,k);
      return String((v===null||v===undefined||v==='')?EMPTY:v)===String(f.eq)}).length;
    const blank=ROWS.filter(r=>{const v=value(r,k);
      return v===null||v===undefined||v===''}).length;
    // Three numbers, not two. A row recording a spelling the dictionary cannot
    // read matches no filter *and* is not among the rows with no record; two
    // numbers hid it from both sides. The generator already counted them and
    // named them, and until now the count reached stderr and never the page.
    const m=MAT[k];
    const unread=m?(m.unreadable||0):0;
    const spellings=(m&&m.unreadable_values)?m.unreadable_values:[];
    lines.push(`<div class="notice"><b>${esc(c.l)}</b>: ${matched} ${esc(L.of)} ${ROWS.length} `
      +`${esc(L.records)} ${esc(String(f.eq))}; `
      +(m?`${unread} ${esc(L.cannot_read)}`
          +(spellings.length?` (${esc(spellings.join(', '))})`:'')+`; `:'')
      +`${blank} ${esc(L.no_record_at_all)} — `
      +`<button class="b" data-cov="${esc(k)}">${esc(L.show_them_separately)}</button></div>`);});
  el('cov').innerHTML=lines.join('');
  el('cov').querySelectorAll('button[data-cov]').forEach(b=>{
    b.onclick=()=>{filt[b.dataset.cov]={eq:EMPTY};render();};});
}
// What the list does not contain, met before the list rather than after it.
// Every finding is in the DOM; the ones past `shown` sit inside a <details> the
// buyer opens, because a summary he can open is not the census printed twice.
const fmt=(s,o)=>String(s||'').replace(/\\{(\\w+)\\}/g,(m,k)=>o[k]!==undefined?String(o[k]):m);
function chips(items,shown){
  const one=x=>`<span class="chip${x.here?' here':''}">${esc(x.text)}</span>`;
  const head=items.slice(0,shown).map(one).join('');
  const rest=items.slice(shown);
  return head+(rest.length
    ?`<details><summary>${esc(fmt(L.gap_short_more,{n:rest.length}))}</summary>`
      +rest.map(one).join('')+`</details>`:'');
}
function gapBlock(){
  const g=DATA.collection_gap;
  const box=el('gap');
  if(!g){box.hidden=true;box.innerHTML='';return;}
  const shown=g.shortfalls_shown||8;
  const parts=[`<h2>${esc(L.gap_title)}</h2>`,`<p class="lead">${esc(L.gap_lead)}</p>`];
  if((g.brands_not_opened||[]).length){
    // In the buyer's table first, then the rest: the brands he is looking at
    // are the ones this sentence changes a decision about.
    const list=g.brands_not_opened.slice().sort((a,b)=>
      (b.in_table?1:0)-(a.in_table?1:0)||String(a.brand).localeCompare(String(b.brand)));
    parts.push(`<div class="grp"><b>${g.brands_not_opened_in_table} ${esc(L.of)} ${g.brands_in_table}</b> `
      +`${esc(L.gap_brands_shops_only)} `
      +`<span class="caveat">(${esc(fmt(L.gap_brands_shops_only_census,
          {total:list.length,scanned:g.brands_scanned}))})</span>`
      +`<div class="caveat">${esc(fmt(L.gap_brands_shops_caveat,
          {named:g.brands_named_after_their_shop}))}</div>`
      +`<div>${chips(list.map(b=>({text:b.brand,here:b.in_table})),shown)}</div></div>`);
  }
  if((g.shortfalls||[]).length){
    parts.push(`<div class="grp"><b>${esc(L.gap_short_title)}</b><br>`
      +`${esc(fmt(L.gap_short_summary,{short:g.shortfalls.length,compared:g.catalogues_compared,
          in_table:g.shortfalls_in_table}))}`
      +`<div>${chips(g.shortfalls.slice().sort((a,b)=>(b.in_table?1:0)-(a.in_table?1:0)
          ||(b.published-b.recorded)-(a.published-a.recorded))
        .map(s=>({text:`${s.brand} ${s.published} \u2192 ${s.recorded}`,here:s.in_table})),shown)}</div></div>`);
  }
  if((g.attestations_refused||[]).length){
    parts.push(`<div class="grp"><b>${esc(L.gap_attested_title)}</b><br>`
      +`${esc(fmt(L.gap_attested_summary,{refused:g.attestations_refused.length,
          scanned:g.attestations_scanned}))}`
      +`<div>${chips((g.attestations_refused_brands||[]).map(b=>({text:b,here:false})),shown)}</div></div>`);
  }
  if(parts.length===2)parts.push(`<div class="grp">${esc(L.gap_no_gap)}</div>`);
  box.hidden=false;
  box.innerHTML=parts.join('');
}
function render(){
  const list=sortRows(ROWS.filter(pass));
  header();tiles(list);analytics(list);coverage();
  // E4: the buyer never saw the last version of a table and nothing on the page
  // could have told him. The stamp is the build time, not the date.
  el('asof').textContent=fmt(L.data_as_of,{built_at:DATA.built_at||DATA.generated||''});
  el('cnt').textContent=`${L.shown} ${list.length} ${L.of} ${ROWS.length}`+(excl.size?` \\u00b7 ${L.discarded} ${excl.size}`:'');
  const vis=COLS.filter(c=>!c.h);
  let off=56,offs={};vis.forEach(c=>{if(c.f){offs[c.k]=off;off+=c.w;}});
  el('tb').innerHTML=list.map(r=>`<tr class="${excl.has(r._i)?'ex':''}" data-i="${r._i}">`+
    `<td class="f" style="left:0;width:56px"><input type="checkbox" data-x="${r._i}" ${excl.has(r._i)?'checked':''} title="${esc(L.discard_title)}">`+
    `<input type="checkbox" data-cmp="${r._i}" ${cmp.has(r._i)?'checked':''} title="${esc(L.compare_title)}"></td>`+
    vis.map(c=>`<td class="${c.f?'f ':''}${c.t==='num'?'num ':''}${c.cls||''}" style="${c.f?`left:${offs[c.k]}px;`:''}" title="${esc(hover(r,c))}">${display(r,c)}</td>`).join('')+`</tr>`).join('');
  el('cmpbtn').textContent=cmp.size?`${L.compare} (${cmp.size})`:L.compare;
  if(cmpopen)compare();
}
// R17-5.2. The buyer asked for it in his own words: "you tick one to four bikes
// and can look at the technical parameters and the scores." The ranking answers
// which is ahead; nothing on the page answered by how much, or in what.
//
// Four is the cap because four columns of facts still fit across a screen and
// five do not, and the point of this is reading two values next to each other.
const cmp=new Set();let cmpopen=false;let cmpfull=false;let cmpdiff=false;const CMP_MAX=4;
function compareRows(){return ROWS.filter(r=>cmp.has(r._i));}
function compareLines(){
  // Every field the detail view shows, plus the visible columns, in the order
  // the buyer already reads them. `_raw` rather than the rendered cell, so a
  // sameness test compares values and not formatting.
  const lines=[];
  COLS.filter(c=>!c.h).forEach(c=>lines.push(
    {label:c.l||c.k,get:r=>display(r,c),key:r=>String(value(r,c.k)??'')}));
  DATA.fields.forEach(f=>{
    const parts=(f.parts&&f.parts.length)?f.parts:[null];
    parts.forEach(pt=>{
      const key=pt?f.id+SEP+pt.id:f.id;
      const label=pt?f.label+' \u2014 '+pt.label:f.label;
      lines.push({label:label+(((pt&&pt.unit)||f.unit)?', '+((pt&&pt.unit)||f.unit):''),
        get:r=>{const fact=r._fact[key];
          return (!fact||!fact.value||fact.status==='unknown'||fact.status==='conflicting')
            ?`<span class="unk">${esc(L.not_found)}</span>`:esc(term(key,fact.value));},
        key:r=>{const fact=r._fact[key];return fact&&fact.value?String(fact.value):'';}});});});
  return lines;
}
function compare(){
  const box=el('cmp');
  const chosen=compareRows();
  if(!chosen.length){
    box.innerHTML=`<div class="cmphead"><b>${esc(L.compare_heading)}</b>`
      +`<button class="b" id="cmpclose">${esc(L.compare_close)}</button></div>`
      +`<p class="cmpnote">${esc(L.compare_none)}</p>`;
    box.hidden=false;return;}
  const lines=compareLines();
  const head=chosen.map(r=>`<th>${esc(nameOf(r))}</th>`).join('');
  const body=lines.map(line=>{
    const keys=chosen.map(r=>line.key(r));
    const same=keys.every(v=>v===keys[0]);
    if(same&&cmpdiff)return '';
    return `<tr class="${same?'same':''}"><th scope="row">${esc(line.label)}</th>`
      +chosen.map(r=>`<td>${line.get(r)}</td>`).join('')+`</tr>`;}).join('');
  box.innerHTML=`<div class="cmphead"><b>${esc(L.compare_heading)}</b>`
    +`<label><input type="checkbox" id="cmpdiff" ${cmpdiff?'checked':''}> ${esc(L.compare_only_differences)}</label>`
    +`<button class="b" id="cmpclose">${esc(L.compare_close)}</button></div>`
    +(cmpfull?`<p class="cmpnote">${esc(L.compare_full)}</p>`:'')
    +`<table><thead><tr><th>${esc(L.compare_field)}</th>${head}</tr></thead><tbody>${body}</tbody></table>`;
  box.hidden=false;
}
function nameOf(r){
  return COLS.filter(c=>c.cls==='m'||c.k==='brand').map(c=>value(r,c.k)).filter(Boolean).join(' ')||r.model_key;
}
el('tb').addEventListener('change',e=>{
  const c=e.target.dataset.cmp;if(c===undefined)return;
  const i=+c;
  if(e.target.checked){
    if(cmp.size>=CMP_MAX){
      // An audit found the first version replacing the whole panel with this
      // one sentence: the comparison the buyer had built vanished, and the
      // Compare button then hid what was left of it. The refusal is a line
      // above the table now, and the table stays where it was.
      e.target.checked=false;cmpfull=true;cmpopen=true;render();return;}
    cmp.add(i);}
  else cmp.delete(i);
  cmpfull=false;cmpopen=true;render();});
el('cmpbtn').onclick=()=>{cmpopen=!cmpopen;if(cmpopen)compare();else el('cmp').hidden=true;};
el('cmp').addEventListener('click',e=>{
  if(e.target.id==='cmpclose'){cmpopen=false;el('cmp').hidden=true;}});
el('cmp').addEventListener('change',e=>{
  if(e.target.id!=='cmpdiff')return;cmpdiff=!!e.target.checked;compare();});
function detail(r){
  const entries=[];
  DATA.fields.forEach(f=>{
    if(f.parts&&f.parts.length)f.parts.forEach(pt=>entries.push(
      {key:f.id+SEP+pt.id,label:f.label+' — '+pt.label,unit:pt.unit,field:f.id,part:pt.id}));
    else entries.push({key:f.id,label:f.label,unit:f.unit,field:f.id,part:''});
  });
  const rows=entries.map(f=>{
    const fact=r._fact[f.key];
    const unresolved=!fact||fact.status==='unknown'||fact.status==='conflicting'||!fact.value;
    const conv=CONV[r.model_key+'|'+f.field+'|'+f.part];
    const body=unresolved?`<span class="unk">${esc(L.not_found)}</span>`
      :`${esc(term(f.key,fact.value))}${fact.unit?` <span class="unk">${esc(fact.unit)}</span>`:''}`
        +(conv?`<br><span class="unk">${esc(L.converted_to)} ${esc(conv.value)} ${esc(conv.unit)} \u00b7 ${esc(L.at_rate)} ${esc(conv.rate)} \u00b7 ${esc(conv.rate_source)}${conv.checked?' \u00b7 '+esc(L.checked)+' '+esc(conv.checked):''}</span>`:'');
    const src=(fact&&fact.source)?`<br>${/^https?:\\/\\//.test(fact.source)?`<a href="${esc(fact.source)}" target="_blank" rel="noopener">${esc(fact.source)}</a>`:`<span class="unk">${esc(fact.source)}</span>`}<span class="unk"> \\u00b7 ${esc(statusText(fact.status))}${fact.checked?` \\u00b7 ${esc(L.checked)} ${esc(fact.checked)}`:''}</span>`:'';
    return `<dt>${esc(f.label)}${f.unit?`, ${esc(f.unit)}`:''}</dt><dd>${body}${src}</dd>`;}).join('');
  const name=COLS.filter(c=>c.cls==='m'||c.k==='brand').map(c=>value(r,c.k)).filter(Boolean).join(' ')||r.model_key;
  const st=r._bstate
    ?`<div class="bstate">${esc(L.brand_coverage)}: ${esc(r.brand_state)}`
      +` <span class="unk">\u00b7 ${esc(stateDetail(r._bstate))}</span></div>`:'';
  const av=r._avail
    ?`<div class="bstate">${esc(L.availability)}: ${esc(r.availability)}`
      +` <span class="unk">\u00b7 ${esc(L.availability_basis)}: ${esc(r._avail.basis)}</span></div>`:'';
  return `<td colspan="${COLS.filter(c=>!c.h).length+1}"><div class="dinner"><b>${esc(name)}</b>${st}${av}<dl>${rows}</dl></div></td>`;
}
el('tb').addEventListener('change',e=>{
  const x=e.target.dataset.x;if(x===undefined)return;
  const i=+x;if(e.target.checked)excl.add(i);else excl.delete(i);
  render();});
el('tb').addEventListener('click',e=>{
  const td=e.target.closest('td.m');if(!td)return;
  const tr=td.closest('tr');const nx=tr.nextElementSibling;
  if(nx&&nx.classList.contains('det')){nx.remove();return}
  const d=document.createElement('tr');d.className='det';d.innerHTML=detail(ROWS[+tr.dataset.i]);tr.after(d);});
el('th').addEventListener('change',e=>{
  if(e.target.id!=='selall')return;
  const list=ROWS.filter(pass);
  if(e.target.checked)list.forEach(r=>excl.add(r._i));else list.forEach(r=>excl.delete(r._i));
  render();});
el('th').addEventListener('click',e=>{
  if(e.target.id==='selall')return;
  const th=e.target.closest('th[data-k]');if(!th)return;
  const k=th.dataset.k;const i=sorts.findIndex(s=>s.k===k);
  if(e.shiftKey){if(i<0)sorts.push({k,d:1});else if(sorts[i].d===1)sorts[i].d=-1;else sorts.splice(i,1);}
  else{if(i===0&&sorts.length===1)sorts=[{k,d:sorts[0].d===1?-1:1}];else sorts=[{k,d:1}];}
  if(!sorts.length)sorts=[{k:COLS[0].k,d:1}];
  render();});
el('th').addEventListener('input',e=>{
  const t=e.target,k=t.dataset.fk,p=t.dataset.fp;if(!k)return;
  filt[k]=filt[k]||{};
  const v=t.value.trim().replace(',','.');
  if(p==='min'||p==='max'){filt[k][p]=v===''?null:parseFloat(v);delete filt[k].maxIncl;}
  else if(p==='txt')filt[k].txt=v;else filt[k].eq=v===''?undefined:v;
  if(filt[k].eq===undefined&&!filt[k].txt&&filt[k].min==null&&filt[k].max==null&&!filt[k].unranked)delete filt[k];
  const sel=t.selectionStart;render();
  const back=el('th').querySelector(`[data-fk="${k}"][data-fp="${p}"]`);
  if(back){back.focus();if(sel!=null&&back.setSelectionRange){try{back.setSelectionRange(sel,sel)}catch(_){}}}});
// E2's control: open the panel, tick values, select-all / clear-all. Delegated
// on the header row because the row is rebuilt on every render.
el('th').addEventListener('click',e=>{
  const open=e.target.closest('[data-vf]');
  if(open){const k=open.dataset.vf;
    if(vfopen===k)closePanel();else openPanel(k);
    return;}
});
// R17-5.1: the panel is drawn at body level and placed from the button's own
// rectangle. Inside the header cell it was clipped by two ancestors at once --
// `thead th{overflow:hidden}` and `.tblbox{overflow:auto}` -- which is what the
// buyer saw in Safari and Firefox: a button that opened nothing.
let vfopen=null;
function closePanel(){vfopen=null;const h=el('vfhost');h.classList.remove('open');h.hidden=true;}
function panelHtml(k){
  const chosen=selectionOf(filt[k]);
  const counts=valueCounts(k);
  return `<div class="vfa"><button class="b" data-vfall="${esc(k)}">${esc(L.filter_all)}</button>`
    +`<button class="b" data-vfnone="${esc(k)}">${esc(L.filter_none)}</button></div>`
    +distinct(k).map(v=>`<label><input type="checkbox" data-vfv="${esc(k)}" value="${esc(v)}" ${chosen.has(String(v))?'checked':''}>`
      +`<span>${esc(v)}</span><span class="vfn">${counts.get(String(v))||0}</span></label>`).join('');
}
function openPanel(k){
  const button=el('th').querySelector(`[data-vf="${k}"]`);
  if(!button){closePanel();return;}
  vfopen=k;
  const host=el('vfhost');
  host.innerHTML=panelHtml(k);
  host.hidden=false;host.classList.add('open');
  const r=button.getBoundingClientRect();
  // Placed against the viewport, then pulled back inside it -- a panel half
  // off-screen is the same bug one step on, and an audit found the first
  // version of this clamping only sideways: over a column near the bottom of
  // the table the list ran 150px below the fold, unreachable because it is
  // fixed. Below the button when it fits, above it when it does not, and the
  // height is capped by whichever gap it went into.
  host.style.left='0px';host.style.top='0px';host.style.maxHeight='';
  const w=host.offsetWidth||220;
  const h=host.offsetHeight||240;
  const below=window.innerHeight-r.bottom-8;
  const above=r.top-8;
  const room=Math.max(120,Math.min(320,Math.max(below,above)));
  host.style.maxHeight=room+'px';
  host.style.left=Math.max(4,Math.min(r.left,window.innerWidth-w-4))+'px';
  host.style.top=(below>=Math.min(h,room)||below>=above
    ? r.bottom+4
    : Math.max(4,r.top-Math.min(h,room)-4))+'px';
}
el('vfhost').addEventListener('click',e=>{
  const all=e.target.closest('[data-vfall]');
  if(all){const k=all.dataset.vfall;
    // Select-all means the values in the slice in front of the buyer, not every
    // value the column has ever held.
    setSelection(k,[...valueCounts(k).keys()]);render();openPanel(k);return;}
  const none=e.target.closest('[data-vfnone]');
  if(none){const k=none.dataset.vfnone;setSelection(k,[]);render();openPanel(k);return;}
});
el('vfhost').addEventListener('change',e=>{
  const box=e.target.closest('[data-vfv]');if(!box)return;
  const k=box.dataset.vfv;const chosen=selectionOf(filt[k]);
  if(box.checked)chosen.add(String(box.value));else chosen.delete(String(box.value));
  setSelection(k,chosen);render();openPanel(k);
});
document.addEventListener('click',e=>{
  if(!vfopen)return;
  if(e.target.closest('#vfhost')||e.target.closest('[data-vf]'))return;
  closePanel();
},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape')closePanel();});
window.addEventListener('resize',closePanel);
// Every scroll, not only the table's. A fixed panel does not travel with the
// column it belongs to, so a page scroll leaves it hanging over the sidebar
// still filtering something the buyer can no longer see. Capture, because the
// scroll of an inner box does not bubble.
window.addEventListener('scroll',closePanel,true);
document.querySelector('.tblbox').addEventListener('scroll',closePanel);
el('tiles').addEventListener('click',e=>{
  const b=e.target.closest('.tile[data-k]');if(!b)return;
  filt[b.dataset.k]={eq:b.dataset.v};render();});
el('dists').addEventListener('click',e=>{
  const d=e.target.closest('.drow');if(!d)return;const k=d.dataset.k;
  if(d.dataset.u==='1')filt[k]={unranked:true};
  else if(d.dataset.v!==undefined)filt[k]={eq:d.dataset.v};
  else filt[k]={min:+d.dataset.min,max:+d.dataset.max,maxIncl:d.dataset.mi==='1'};
  render();});
el('q').addEventListener('input',()=>{const s=el('q').selectionStart;render();el('q').focus();el('q').setSelectionRange(s,s)});
el('clear').onclick=()=>{for(const k in filt)delete filt[k];el('q').value='';render()};
el('hidex').onclick=()=>{hidex=!hidex;el('hidex').classList.toggle('on',hidex);el('hidex').textContent=hidex?L.hide_discarded:L.show_discarded;render()};
el('colbtn').onclick=()=>{const p=el('colpick');p.classList.toggle('open');
  const r=el('colbtn').getBoundingClientRect();p.style.left=r.left+'px';p.style.top=(r.bottom+window.scrollY+4)+'px';
  p.innerHTML=COLS.map((c,i)=>`<label><input type="checkbox" data-c="${i}" ${c.h?'':'checked'}> ${esc(c.l)}</label>`).join('');
  p.querySelectorAll('input').forEach(b=>b.onchange=()=>{COLS[+b.dataset.c].h=!b.checked;render()});};
document.addEventListener('click',e=>{if(!e.target.closest('#colpick')&&e.target.id!=='colbtn')el('colpick').classList.remove('open')});
el('csv').onclick=()=>{
  const vis=COLS.filter(c=>!c.h);const list=sortRows(ROWS.filter(pass));
  const head=[L.verdict,...vis.map(c=>c.l)];
  const lines=[head.join(';')].concat(list.map(r=>[excl.has(r._i)?L.verdict_dropped:L.verdict_kept,
    ...vis.map(c=>{let v=sortValue(r,c.k);if(v==null)v='';return `"${String(v).replace(/"/g,'""')}"`})].join(';')));
  const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='category-table.csv';a.click();};
el('exall').onclick=()=>{sortRows(ROWS.filter(pass)).forEach(r=>excl.add(r._i));render()};
el('unex').onclick=()=>{excl.clear();render()};
el('copyex').onclick=()=>{
  const name=r=>COLS.filter(c=>c.cls==='m'||c.k==='brand').map(c=>value(r,c.k)).filter(Boolean).join(' ');
  const t=[...excl].map(i=>ROWS[i]).sort((a,b)=>a.n-b.n).map(r=>`${r.model_key} ${name(r)}`.trim()).join('\\n');
  if(navigator.clipboard&&navigator.clipboard.writeText){
    navigator.clipboard.writeText(t||'—').then(()=>{el('copyex').textContent=`${L.copied} (${excl.size})`;
      setTimeout(()=>el('copyex').textContent=L.copy_discarded,1600)},()=>{});}};
function notices(){
  const items=(DATA.notices||[]).map(n=>{
    if(n.kind==='unparsed-values')
      return `${esc(n.label)}: ${n.parsed} ${esc(L.of)} ${n.parsed+n.unparsed} ${esc(L.parsed_as_numbers)}`;
    if(n.kind==='unconverted-amounts')
      return `${esc(n.label)}: ${n.parsed} ${esc(L.of)} ${n.parsed+n.unparsed} — ${esc(L.unconverted)} ${esc((n.currencies||[]).join(', '))}`;
    if(n.kind==='mixed-currency')
      return `${esc(n.label)}: ${esc(L.mixed_currency)} ${esc((n.currencies||[]).join(', '))}`;
    if(n.kind==='no-priced-rows')return esc(L.no_prices);
    if(n.kind==='no-comparison-currency')return esc(L.no_currency);
    // The material column's three numbers, printed whether or not a filter is
    // set: they are a fact about the column, and a buyer who never sets a filter
    // is exactly the buyer who needs to know how much of it could not be read.
    if(n.kind==='value-filter-coverage')
      return `${esc(n.label)}: ${n.readable} ${esc(L.of)} ${n.total} ${esc(L.material_readable)}; `
        +((n.conflicting||0)?`${n.conflicting} ${esc(L.names_two)}`
          +((n.conflicting_values||[]).length?` (${esc(n.conflicting_values.join(', '))})`:'')
          +'; ':'')
        +Object.keys(n.refused_by_marker||{}).map(function(m){
            const g=n.refused_by_marker[m];
            return `${g.rows} ${esc(L.refused_reasons[m]||m)}`
              +((g.values||[]).length?` (${esc(g.values.join(', '))})`:'')+'; ';}).join('')
        +`${n.unreadable} ${esc(L.cannot_read)}`
        +((n.unreadable_values||[]).length?` (${esc(n.unreadable_values.join(', '))})`:'')
        +`; ${n.unrecorded} ${esc(L.no_record_at_all)}`;
    // R3-8: a column that could never be a material column because it holds one
    // recorded value. Under R2.2 this produced no line at all.
    // A11: the number the buyer sorts by is one end of a span the cell shows.
    if(n.kind==='span-collapsed-to-one-number'){
      const shown=(n.rows||[]).slice(0,6).map(r=>
        `${esc(r.model_key)} ${esc(r.value)} \u2192 ${esc(String(r.sorted_by))}`);
      const more=(n.rows||[]).length-shown.length;
      return `${n.unparsed} ${esc(L.span_collapsed)} `
        +shown.join('; ')+(more>0?`, +${more}`:'');
    }
    // A8: a verdict no bounded search earns.
    if(n.kind==='absolute-unavailability-verdict'){
      const shown=(n.rows||[]).slice(0,6).map(r=>`${esc(r.model_key)}: ${esc(r.value)}`);
      const more=(n.rows||[]).length-shown.length;
      return `${n.unparsed} ${esc(L.absolute_unavailability)} \u2014 `
        +shown.join('; ')+(more>0?`, +${more}`:'');
    }
    if(n.kind==='material-column-single-value')
      return `${esc(n.label)}: ${esc(L.single_value_column)}`;
    // A column the dictionary mostly could not read is not a material column and
    // is still reported. Silence here is how 133 of 185 values went unmentioned.
    if(n.kind==='material-column-below-threshold'){
      const shown=(n.unread_values||[]);
      const more=(n.unread_values_total||shown.length)-shown.length;
      return `${esc(n.label)}: ${n.parsed} ${esc(L.of)} ${n.non_empty} ${esc(L.material_readable)} `
        +`(${esc(L.below_threshold)} ${n.threshold}) — ${esc(L.no_material_filter)}`
        +(shown.length?` (${esc(shown.join(', '))}${more>0?', +'+more:''})`:'');
    }
    return '';
  }).filter(Boolean);
  el('notices').innerHTML=items.length?`<b>${esc(L.reading_note)}</b> `+items.join(' \u00b7 '):'';
}
notices();
gapBlock();
render();
"""


PAGE = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<!-- {view_marker} -->
<!-- research-purchase:view-of=user-market-overview -->
<!-- research-purchase:view-back-link={back_link} -->
<style>{style}</style></head><body><div class="wrap">
<h1>{title}</h1>
<p class="sub">{subtitle}</p>
<p class="sub" id="asof"></p>
{back_block}
<div class="panel"><div class="tiles" id="tiles"></div></div>
<div class="layout">
<aside class="side">
  <div style="font-size:11px;color:var(--muted);margin-bottom:9px">{analytics_hint}</div>
  <div id="dists"></div>
</aside>
<main>
<div class="bar">
  <input type="search" id="q" placeholder="{search}">
  <button class="b" id="colbtn">{columns}</button>
  <button class="b on" id="hidex">{hide_discarded}</button>
  <button class="b" id="cmpbtn">{compare}</button>
  <button class="b" id="clear">{clear}</button>
  <button class="b" id="csv">{csv}</button>
  <button class="b" id="exall">{discard_all}</button>
  <button class="b" id="unex">{restore_all}</button>
  <button class="b" id="copyex">{copy_discarded}</button>
  <span class="cnt" id="cnt"></span>
</div>
<div class="colpick" id="colpick"></div>
<div class="cmp" id="cmp" hidden></div>
<div class="gap" id="gap" hidden></div>
<div class="notices" id="notices"></div>
<div class="notices" id="cov"></div>
<div class="tblbox"><table id="t"><thead id="th"></thead><tbody id="tb"></tbody></table></div>
</main></div>
<div class="hint">{footnote}</div>
</div>
<!-- R17-5.1: outside `.wrap` on purpose. It is `position:fixed`, so nothing on
     this page clips it, and a maintainer reading the DOM sees that rather than
     having to derive it from a stylesheet. -->
<div class="vfp" id="vfhost" hidden></div>
<script id="{payload_id}" type="application/json">{payload}</script>
<script id="research-purchase-labels" type="application/json">{labels}</script>
<script>{script}</script></body></html>
"""


def embed(value: Any) -> str:
    """Serialize one JSON payload so no closing tag can end its script element."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_page(payload: dict[str, Any], labels: dict[str, str]) -> str:
    title = labels["title"]
    return PAGE.format(
        lang=escape_attribute(payload.get("language") or "en"),
        title=escape_text(title),
        view_marker=TABLE_VIEW_MARKER,
        style=STYLE,
        subtitle=escape_text(labels["subtitle"]),
        # E3: the page links back to the note it belongs to, and the note links
        # here. This was done by hand and not always, which is how a buyer ends
        # up with a page he cannot get back from.
        back_link=escape_text(payload.get("back_link", "")),
        back_block=(
            f'<p class="sub">{escape_text(labels["back_to_note"])}: '
            f'<a href="{escape_attribute(quote(payload["back_link"]))}">'
            f'{escape_text(payload["back_link"])}</a></p>'
            if payload.get("back_link") else ""
        ),
        analytics_hint=escape_text(labels["analytics_hint"]),
        search=escape_attribute(labels["search"]),
        columns=escape_text(labels["columns"]),
        hide_discarded=escape_text(labels["hide_discarded"]),
        clear=escape_text(labels["clear"]),
        compare=escape_text(labels["compare"]),
        csv=escape_text(labels["csv"]),
        discard_all=escape_text(labels["discard_all"]),
        restore_all=escape_text(labels["restore_all"]),
        copy_discarded=escape_text(labels["copy_discarded"]),
        footnote=escape_text(labels["footnote"]),
        payload_id=TABLE_PAYLOAD_ID,
        payload=embed(payload),
        labels=embed(labels),
        # The state keys the page branches on are the ones the rule defines, so
        # renaming one in `_collection_depth` cannot leave the page reading an
        # old spelling.
        script=(
            SCRIPT.replace("__BAND_COUNT__", str(BAND_COUNT))
            .replace("__NOT_OPENED__", BRAND_STATE_NOT_OPENED)
            .replace("__SHORT__", BRAND_STATE_SHORT_OF_PUBLISHED)
        ),
    )


def escape_text(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def escape_attribute(value: str) -> str:
    return escape_text(value).replace('"', "&quot;")


def link_from_note(project: Path, note_name: str, output: str) -> str:
    """Add the `[[page]]` link to the note this page belongs to, once.

    R15-F8. E3 was enforced forward and automated backward: the package wrote
    the page's link home and left the note's link out to a person, which is
    exactly the half the plan records as "done by hand and not always". Writing
    it is one line, and it is idempotent -- a rebuild does not add a second one.
    """
    if not note_name:
        return ""
    note = project / note_name
    if not note.is_file():
        return ""
    text = note.read_text(encoding="utf-8")
    stem = output[:-5] if output.lower().endswith(".html") else output
    if f"[[{output}]]" in text or f"[[{stem}]]" in text:
        return ""
    body = text if text.endswith("\n") else text + "\n"
    note.write_text(f"{body}\n[[{output}]]\n", encoding="utf-8")
    return note_name


def rebuild_all(project: Path, labels: dict[str, str], args: Any) -> int:
    """R15-F4: rebuild every derived page, not the one somebody remembers.

    The rule "a data change rebuilds every derived page" had no entry point at
    all -- it was a sentence in a reference file and nothing an agent could run.
    This is the mechanism. It rebuilds each page this package generated, under
    the name it already carries, so no page is left behind holding older data
    than the one beside it.

    It rebuilds only pages this package made: a page with no payload was written
    by hand and cannot be regenerated from anything. Those are listed instead,
    because a page nobody can rebuild is the finding, not a silence.
    """
    _, files = load_project_markdown(str(project))
    if not files:
        raise ValueError("Project contains no managed notes")
    payload = build_payload(
        files,
        project_name=project.name,
        targets_only=bool(args.targets_only),
        scores=load_scores(args.scores),
    )
    page = render_page(payload, labels)
    rebuilt: list[str] = []
    by_hand: list[str] = []
    for path in sorted(project.rglob("*.html")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if TABLE_VIEW_MARKER not in text:
            continue
        if f'<script id="{TABLE_PAYLOAD_ID}"' not in text:
            by_hand.append(path.relative_to(project).as_posix())
            continue
        path.write_text(page, encoding="utf-8")
        link_from_note(project, payload.get("back_link", ""), path.name)
        rebuilt.append(path.relative_to(project).as_posix())
    print(json.dumps({"rebuilt": rebuilt, "cannot_rebuild": by_hand}, ensure_ascii=False, indent=2))
    for name in by_hand:
        print(
            f"warning: {name} carries the view marker and no generated payload, so "
            "it was written by hand and nothing here can rebuild it from current "
            "data",
            file=sys.stderr,
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate the buyer-facing interactive category table"
    )
    parser.add_argument("--project", required=True, help="Project directory")
    parser.add_argument(
        "--output", help="One HTML filename inside the project root"
    )
    parser.add_argument(
        "--scores", help="Optional JSON with score columns and per-model score values"
    )
    parser.add_argument(
        "--labels", help="Optional JSON overriding interface wording in the buyer's language"
    )
    parser.add_argument(
        "--allow-untranslated",
        action="store_true",
        help=(
            "Build in English even though the project declares another "
            "language and carries no wording file. Says so on stderr."
        ),
    )
    parser.add_argument(
        "--targets-only",
        action="store_true",
        help="Show only research-priority targets instead of every candidate",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite an existing table")
    parser.add_argument(
        "--rebuild-all",
        action="store_true",
        help=(
            "Rebuild every generated page in the project from current data, "
            "each under the name it already has. --output is not used."
        ),
    )
    args = parser.parse_args()
    try:
        project = Path(args.project).expanduser().resolve()
        if args.rebuild_all:
            _, all_files = load_project_markdown(str(project))
            if not all_files:
                raise ValueError("Project contains no managed notes")
            return rebuild_all(
                project,
                labels_for(
                    project, all_files, args.labels,
                    bool(args.allow_untranslated),
                ),
                args,
            )
        if not args.output:
            raise ValueError("--output is required unless --rebuild-all is given")
        output = PurePath(args.output)
        if output.name != args.output or not args.output.lower().endswith(".html"):
            raise ValueError("--output must be one HTML filename without folders")
        _, files = load_project_markdown(str(project))
        if not files:
            raise ValueError("Project contains no managed notes")
        labels = labels_for(
            project, files, args.labels, bool(args.allow_untranslated)
        )
        payload = build_payload(
            files,
            project_name=project.name,
            targets_only=bool(args.targets_only),
            scores=load_scores(args.scores),
        )
        destination = project / args.output
        if destination.exists() and not args.force:
            raise ValueError("Destination already exists; pass --force to replace it")
        destination.write_text(render_page(payload, labels), encoding="utf-8")
        # R15-F8: write the half the plan says was done by hand. The back-link
        # this package already wrote itself; the forward link -- the one a buyer
        # follows from his own note to the page -- was left to somebody
        # remembering, which is the half that was not always done.
        linked = link_from_note(project, payload.get("back_link", ""), args.output)
        if linked:
            print(f"linked from note: {linked}", file=sys.stderr)
        # A column that sorts by an amount some of its values do not carry is
        # reported here as well as on the page. A silent misordering of money is
        # worse than an absent column, so it is never left to be noticed.
        for notice in payload["notices"]:
            if notice["kind"] == "unparsed-values":
                print(
                    f"warning: column {notice['column']} ({notice['label']}) sorts as "
                    f"numbers; {notice['parsed']} of "
                    f"{notice['parsed'] + notice['unparsed']} values could be read as "
                    "one, the rest sort last",
                    file=sys.stderr,
                )
            elif notice["kind"] == "unconverted-amounts":
                print(
                    f"warning: column {notice['column']} ({notice['label']}) records "
                    f"amounts in {', '.join(notice['currencies']) or 'no stated currency'}; "
                    f"{notice['parsed']} are in the comparison currency and can be ranked, "
                    f"{notice['unparsed']} are shown as recorded and sort last",
                    file=sys.stderr,
                )
            elif notice["kind"] == "mixed-currency":
                print(
                    f"warning: column {notice['column']} ({notice['label']}) records "
                    f"amounts in {', '.join(notice['currencies'])}; it sorts by the "
                    "amount as written and compares different currencies",
                    file=sys.stderr,
                )
            elif notice["kind"] == "no-priced-rows":
                print(
                    "warning: no priced row was found under current-prices; the table "
                    "has no money column",
                    file=sys.stderr,
                )
            elif notice["kind"] == "value-filter-coverage":
                for sentence in notice.get("sentences", []):
                    print(
                        f"warning: column {notice['column']} ({notice['label']}) is a "
                        f"material column ({'; '.join(notice.get('why', []))}) with "
                        f"{notice['unparsed']} rows carrying no record and "
                        f"{notice.get('unreadable', 0)} whose recorded value the "
                        "dictionary cannot read"
                        + (
                            " ("
                            + ", ".join(notice.get("unreadable_values", []))
                            + ")"
                            if notice.get("unreadable_values")
                            else ""
                        )
                        + f"; a filter over it reports \u2014 {sentence}",
                        file=sys.stderr,
                    )
            elif notice["kind"] == "material-column-below-threshold":
                shown = notice.get("unread_values", [])
                more = notice.get("unread_values_total", len(shown)) - len(shown)
                print(
                    f"warning: column {notice['column']} ({notice['label']}) is not "
                    f"treated as a material column: {notice['parsed']} of "
                    f"{notice['non_empty']} recorded values name a material "
                    f"(share {notice['share']}, below {notice['threshold']}), and "
                    f"{notice['unparsed']} were not read as one"
                    + (
                        " ("
                        + ", ".join(shown)
                        + (f", and {more} more" if more > 0 else "")
                        + ")"
                        if shown
                        else ""
                    )
                    + "; no material filter is offered over it. Either this "
                    "column is not about materials, or it is and this dictionary "
                    "cannot read the way it is written \u2014 the values above are "
                    "what would have to be readable for a filter to be honest",
                    file=sys.stderr,
                )
            elif notice["kind"] == "material-column-single-value":
                print(
                    f"warning: column {notice['column']} ({notice['label']}) holds "
                    f"{notice['non_empty']} recorded value and is not treated as a "
                    f"material column: it takes {notice['minimum']} for a column's "
                    "meaning to be established by its content, and one value "
                    "cannot be a majority of anything. The column is shown as "
                    "recorded, with no material filter over it",
                    file=sys.stderr,
                )
            elif notice["kind"] == "material-name-conflicts-spec":
                print(
                    f"warning: column {notice['column']} ({notice['label']}) has "
                    f"{notice['parsed']} rows whose model name names a different "
                    "material than the recorded spec; the spec is kept and the "
                    "disagreement is reported",
                    file=sys.stderr,
                )
            elif notice["kind"] == "no-comparison-currency":
                print(
                    "warning: the decision contract records no comparison currency",
                    file=sys.stderr,
                )
        for notice in payload["notices"]:
            if notice["kind"] == "span-collapsed-to-one-number":
                print(
                    f"warning: {notice['unparsed']} recorded values name a span and are "
                    "ranked by one end of it; the span is what the source wrote and the "
                    "single number is this page's reading of it: "
                    + "; ".join(
                        f"{item['model_key']} {item['column']} {item['value']} "
                        f"-> {item['sorted_by']}"
                        for item in notice["rows"][:6]
                    ),
                    file=sys.stderr,
                )
            elif notice["kind"] == "absolute-unavailability-verdict":
                print(
                    f"warning: {notice['unparsed']} recorded values declare a product "
                    "unavailable outright; availability is four states and a bounded "
                    "search establishes none of them absolutely: "
                    + "; ".join(
                        f"{item['model_key']} {item['column']}={item['value'][:60]}"
                        for item in notice["rows"][:6]
                    ),
                    file=sys.stderr,
                )
        gap = payload["collection_gap"]
        if gap:
            print(
                "warning: this list is incomplete and the table says so above the "
                f"rows: {gap['brands_not_opened_in_table']} of "
                f"{gap['brands_in_table']} brands in the table are there only "
                "because a shop listed them "
                f"({len(gap['brands_not_opened'])} of {gap['brands_scanned']} in the "
                f"census); {len(gap['shortfalls'])} of {gap['catalogues_compared']} "
                "maker catalogues that state their own total gave fewer models than "
                f"they publish; {len(gap['attestations_refused'])} of "
                f"{gap['attestations_scanned']} records of a walk reaching the last "
                "page are contradicted by that surface's own note",
                file=sys.stderr,
            )
        print(
            json.dumps(
                {
                    "created": str(destination),
                    "schema": payload["schema"],
                    "rows": len(payload["rows"]),
                    "fields": len(payload["fields"]),
                    "field_types": {
                        item["key"]: item["type"] for item in payload["fact_columns"]
                    },
                    "field_parts": {
                        item["id"]: [part["id"] for part in item["parts"]]
                        for item in payload["fields"]
                        if item["parts"]
                    },
                    "score_columns": [item["id"] for item in payload["score_columns"]],
                    "currency": payload["currency"],
                    "cells": sum(len(row["facts"]) for row in payload["rows"]),
                    # R7: what the block above the list says, in the run's own
                    # output as well as on the page. R6's version of these three
                    # findings reached a script's JSON and stopped there; this
                    # one is on the page first and printed here second.
                    "collection_gap": payload["collection_gap"],
                    # A11 and A8, in the run's own output as well as on the page.
                    "spans_collapsed_to_one_number": [
                        item
                        for notice in payload["notices"]
                        if notice["kind"] == "span-collapsed-to-one-number"
                        for item in notice["rows"]
                    ],
                    "absolute_unavailability_verdicts": [
                        item
                        for notice in payload["notices"]
                        if notice["kind"] == "absolute-unavailability-verdict"
                        for item in notice["rows"]
                    ],
                    "composite_dimension_columns": {
                        notice["column"]: {
                            "label": notice["label"],
                            "rows": notice["rows"],
                        }
                        for notice in payload["notices"]
                        if notice["kind"] == "composite-dimension-needs-parts"
                    },
                    "rows_with_brand_state": sum(
                        1 for row in payload["rows"] if row.get("brand_state")
                    ),
                    # Printed, not only rendered: which columns hold a material,
                    # how many rows a value filter over them cannot see, and
                    # every value that came from a model name rather than a spec.
                    "material_columns": {
                        item["key"]: item["material_summary"]
                        for item in payload["fact_columns"]
                        if item.get("material_summary")
                    },
                    # Reported, not only warned about: a column the dictionary
                    # mostly cannot read is not a material column, and saying
                    # nothing about it is how 133 of 185 values went unmentioned
                    # when the same pilot data was respelled in another language.
                    "material_columns_below_threshold": {
                        notice["column"]: {
                            "label": notice["label"],
                            "non_empty": notice["non_empty"],
                            "naming": notice["naming"],
                            "readable": notice["parsed"],
                            "unread": notice["unparsed"],
                            "conflicting": notice["conflicting"],
                            "refused": notice["refused"],
                            "scored": notice["scored"],
                            "share": notice["share"],
                            "naming_share": notice["naming_share"],
                            "unread_values": notice["unread_values"],
                            "unread_values_total": notice["unread_values_total"],
                        }
                        for notice in payload["notices"]
                        if notice["kind"] == "material-column-below-threshold"
                    },
                    # R3-8: a column that can never be a material column because
                    # it holds one recorded value. Printed so the loss is a
                    # number somebody can see rather than an absent filter.
                    "material_columns_single_value": {
                        notice["column"]: {
                            "label": notice["label"],
                            "non_empty": notice["non_empty"],
                            "readable": notice["parsed"],
                            "minimum": notice["minimum"],
                        }
                        for notice in payload["notices"]
                        if notice["kind"] == "material-column-single-value"
                    },
                    # Which columns the buyer can filter by equality on, whatever
                    # their inferred shape: a material column has a closed
                    # vocabulary by construction and gets one.
                    "equality_filter_columns": sorted(
                        item["key"] for item in payload["fact_columns"]
                        if item["type"] == "cat" or item.get("material")
                    ),
                    "notices": payload["notices"],
                },
                ensure_ascii=False,
            )
        )
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
