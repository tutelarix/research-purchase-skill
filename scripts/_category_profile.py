"""Validate the agreed category fact profile and its buyer-facing presentation.

The buyer-facing presentation is the generated interactive table written by
`build_category_table.py`. It carries a machine-readable payload so this module
can compare what the buyer was shown with canonical evidence without rendering
anything. Projects written before the table existed keep their Markdown
projection markers; both media are accepted and the table wins when a project
carries the two.
"""

from __future__ import annotations

import json
import re
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_after_marker, parse_markdown_table_with_header_after_marker
    from _semantic_contract import (
        MATERIAL_OTHER, MATERIAL_VALUES, absolute_unavailability_verdict,
        normalize_material, normalized_tokens, physical_measurement_tuple,
    )
except ModuleNotFoundError:  # Support package imports.
    from ._coverage_rules import parse_markdown_table_after_marker, parse_markdown_table_with_header_after_marker
    from ._semantic_contract import (
        MATERIAL_OTHER, MATERIAL_VALUES, absolute_unavailability_verdict,
        normalize_material, normalized_tokens, physical_measurement_tuple,
    )


PROJECTION_PATTERN = re.compile(
    r"^\s*<!--\s*research-purchase:projection=([^|\s]+)\|([^|\s]+)\|([^|\s]+)\s*-->\s*$",
    re.MULTILINE,
)
TABLE_VIEW_MARKER = "research-purchase:view=category-fact-table"
TABLE_PAYLOAD_ID = "research-purchase-data"
TABLE_PAYLOAD_SCHEMA = "research-purchase-category-table-v1"
TABLE_PAYLOAD_PATTERN = re.compile(
    r"<script[^>]*\bid=\"" + re.escape(TABLE_PAYLOAD_ID) + r"\"[^>]*>(.*?)</script>",
    re.DOTALL,
)
FACT_STATUSES = {
    "verified-primary",
    "corroborated",
    "anecdotal",
    "conflicting",
    "unknown",
}
# Weakest first. A summary of several facts is only as strong as the weakest.
UNRESOLVED_STATUSES = {"unknown", "conflicting"}
# Whether a recorded value opens with a figure. An explicit unknown never does.
AMOUNT_PATTERN = re.compile(r"^[~≈<>≥≤+]?\s*-?\d")
STATUS_STRENGTH = {
    "unknown": 0,
    "conflicting": 1,
    "anecdotal": 2,
    "corroborated": 3,
    "verified-primary": 4,
}
CELL_KEYS = ("field_id", "part_id", "value", "unit", "status", "source", "checked")
PART_TYPES = {"number", "money", "flag", "enum", "text"}
# A field and a part are joined into one column key. An id carrying the joiner
# would let a plain field collide with a parted one: two columns, one key, and
# a cell showing a value no canonical row carries.
PART_SEPARATOR = "::"


def category_table_contents(files: dict[str, str]) -> list[str]:
    """Return every generated buyer table found among the loaded project files."""
    return [content for content in files.values() if TABLE_VIEW_MARKER in content]


def parse_category_table_payload(table_content: str) -> dict[str, Any] | None:
    """Return the embedded row payload of one generated table, or None if unreadable."""
    if not table_content:
        return None
    match = TABLE_PAYLOAD_PATTERN.search(table_content)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if str(payload.get("schema", "")) != TABLE_PAYLOAD_SCHEMA:
        return None
    if not isinstance(payload.get("rows"), list):
        return None
    return payload


def _table_cells(payload: dict[str, Any]) -> list[dict[str, str]] | None:
    """Return one flat, order-preserving list of buyer-visible (model, field) cells."""
    cells: list[dict[str, str]] = []
    for row in payload.get("rows", []):
        if not isinstance(row, dict):
            return None
        model_key = str(row.get("model_key", "")).strip()
        facts = row.get("facts")
        if not model_key or not isinstance(facts, list):
            return None
        for fact in facts:
            if not isinstance(fact, dict):
                return None
            cell = {"model_key": model_key}
            for key in CELL_KEYS:
                value = fact.get(key)
                if value is None:
                    value = ""
                if isinstance(value, (dict, list)):
                    return None
                cell[key] = str(value).strip()
            cells.append(cell)
    return cells


CURRENCY_LINE = re.compile(
    r"^-\s*Comparison currency[^:]*:\s*(.*)$", re.MULTILINE | re.IGNORECASE
)
CURRENCY_CODE = re.compile(r"\b([A-Z]{3})\b")


def validate_category_profile(
    decision_contract_content: str,
    inventory_content: str,
    facts_content: str,
    user_market_content: str,
    table_contents: list[str] | None = None,
) -> dict[str, Any]:
    issues: list[str] = []
    currency_match = CURRENCY_LINE.search(decision_contract_content)
    currency_code = CURRENCY_CODE.search(currency_match.group(1)) if currency_match else None
    comparison_currency = currency_code.group(1) if currency_code else ""
    field_rows = parse_markdown_table_after_marker(
        decision_contract_content, "category-fact-profile"
    )
    fields: list[str] = []
    invalid_field_rows: list[list[str]] = []
    for row in field_rows:
        if len(row) != 5 or not all(cell.strip() for cell in row):
            invalid_field_rows.append(row)
            continue
        field_id = row[0].strip()
        if field_id in fields or PART_SEPARATOR in field_id:
            invalid_field_rows.append(row)
            continue
        fields.append(field_id)
    if not 10 <= len(fields) <= 15:
        issues.append("category-profile-field-count")
    if invalid_field_rows:
        issues.append("category-profile-field-row-invalid")

    # A field either keeps one plain value, as every project did before parts
    # existed, or declares parts and records those instead.
    parts: dict[str, list[str]] = {}
    part_types: dict[tuple[str, str], str] = {}
    invalid_part_rows: list[list[str]] = []
    for row in parse_markdown_table_after_marker(
        decision_contract_content, "category-fact-parts"
    ):
        if len(row) != 5 or not all(cell.strip() for cell in row):
            invalid_part_rows.append(row)
            continue
        field_id, part_id, _label, _unit, part_type = (cell.strip() for cell in row)
        if (
            field_id not in fields
            or part_type not in PART_TYPES
            or PART_SEPARATOR in part_id
            or part_id in parts.get(field_id, [])
        ):
            invalid_part_rows.append(row)
            continue
        parts.setdefault(field_id, []).append(part_id)
        part_types[(field_id, part_id)] = part_type
    if invalid_part_rows:
        issues.append("category-profile-part-row-invalid")
    # Money needs a currency to be money in. Without a recorded comparison
    # currency nothing can be said about which amounts are comparable, the
    # buyer's price column ranks nothing, and the conversion check below has
    # no target to check a conversion against.
    if any(kind == "money" for kind in part_types.values()) and not comparison_currency:
        issues.append("category-profile-comparison-currency-missing")

    vocabulary: set[tuple[str, str, str]] = set()
    invalid_vocabulary_rows: list[list[str]] = []
    for row in parse_markdown_table_after_marker(
        decision_contract_content, "category-fact-vocabulary"
    ):
        if len(row) != 4:
            invalid_vocabulary_rows.append(row)
            continue
        field_id, part_id, value, label = (cell.strip() for cell in row)
        key = (field_id, part_id, value)
        if (
            field_id not in fields
            or not value
            or not label
            or (part_id and part_id not in parts.get(field_id, []))
            or key in vocabulary
        ):
            invalid_vocabulary_rows.append(row)
            continue
        vocabulary.add(key)
    if invalid_vocabulary_rows:
        issues.append("category-profile-vocabulary-row-invalid")

    candidate_header, candidate_rows = parse_markdown_table_with_header_after_marker(
        inventory_content, "candidate-inventory"
    )
    targets: list[str] = []
    invalid_candidate_rows: list[list[str]] = []
    priority_index = candidate_header.index("research priority") if "research priority" in candidate_header else None
    for row in candidate_rows:
        if candidate_header and len(row) != len(candidate_header):
            invalid_candidate_rows.append(row)
            continue
        if priority_index is not None and priority_index < len(row) and row[priority_index].strip().lower() == "target":
            model_key = row[0].strip()
            if model_key and model_key not in targets:
                targets.append(model_key)
    if candidate_rows and priority_index is None:
        issues.append("category-profile-research-priority-column-missing")
    if invalid_candidate_rows:
        issues.append("candidate-row-width-unexpected")
    if candidate_rows and not targets:
        issues.append("category-profile-no-target-candidates")
    # The name a derived material value claims to have been read from.
    name_columns = [
        candidate_header.index(name)
        for name in ("brand", "model", "version/sku", "generation")
        if name in candidate_header
    ]
    candidate_names: dict[str, str] = {}
    for row in candidate_rows:
        if not row or (candidate_header and len(row) != len(candidate_header)):
            continue
        candidate_names[row[0].strip()] = " ".join(
            row[index].strip() for index in name_columns if index < len(row)
        )

    fact_rows = parse_markdown_table_after_marker(facts_content, "category-facts")
    facts: dict[tuple[str, str], str] = {}
    fact_records: dict[tuple[str, str], dict[str, str]] = {}
    invalid_fact_rows: list[list[str]] = []
    for row in fact_rows:
        if len(row) != 7:
            invalid_fact_rows.append(row)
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
            or key in facts
        ):
            invalid_fact_rows.append(row)
            continue
        facts[key] = status
        fact_records[(model_key, field_id, "")] = {
            "value": value,
            "unit": unit,
            "status": status,
            "source": source,
            "checked": checked,
        }
    if invalid_fact_rows:
        issues.append("category-profile-fact-row-invalid")

    # R9-2: a recorded value may not declare a product simply unavailable.
    # Availability is four states and none of them is "cannot be bought": a
    # bounded search establishes what was checked and what would not open, and
    # twice in the third pilot a page that would not open was written up as an
    # absence the buyer then disproved in seconds. R8 named these on the
    # generated page, which is downstream of the note and after the fact; the
    # gate is where the record itself is refused.
    unbounded_verdicts = sorted(
        f"{model_key}/{field_id}: {record['value']}"
        for (model_key, field_id, _part), record in fact_records.items()
        if absolute_unavailability_verdict(record["value"])
    )
    if unbounded_verdicts:
        issues.append("availability-verdict-not-bounded")

    # A part row is a fact in its own right: it carries its own status, source
    # and checked date, so the divergence check keeps its grip at part level.
    part_values: dict[tuple[str, str, str], str] = {}
    invalid_part_value_rows: list[list[str]] = []
    composite_dimension_number_parts: list[dict[str, str]] = []
    for row in parse_markdown_table_after_marker(facts_content, "category-fact-part-values"):
        if len(row) != 8:
            invalid_part_value_rows.append(row)
            continue
        model_key, field_id, part_id, value, unit, status, source, checked = (
            cell.strip() for cell in row
        )
        key = (model_key, field_id, part_id)
        composite_number = (
            part_types.get((field_id, part_id)) == "number"
            and physical_measurement_tuple(value, unit)
        )
        if composite_number:
            composite_dimension_number_parts.append(
                {
                    "model_key": model_key,
                    "field_id": field_id,
                    "part_id": part_id,
                    "value": value,
                    "unit": unit,
                }
            )
        if (
            not model_key
            or not value
            or status not in FACT_STATUSES
            or not source
            or not checked
            or part_id not in parts.get(field_id, [])
            or key in part_values
            or composite_number
            # An amount needs its currency. An explicit unknown is not an amount:
            # a model with no price recorded must be able to say so, and naming
            # a currency for a price that does not exist would invent evidence.
            # The exemption is only for saying nothing, so an unresolved money
            # row may not carry a figure either.
            or (
                part_types.get((field_id, part_id)) == "money"
                and (
                    not unit
                    if status not in UNRESOLVED_STATUSES
                    else bool(AMOUNT_PATTERN.match(value))
                )
            )
        ):
            invalid_part_value_rows.append(row)
            continue
        part_values[key] = status
        fact_records[(model_key, field_id, part_id)] = {
            "value": value,
            "unit": unit,
            "status": status,
            "source": source,
            "checked": checked,
        }
    if invalid_part_value_rows:
        issues.append("category-profile-fact-part-row-invalid")
    if composite_dimension_number_parts:
        issues.append("category-profile-composite-dimension-in-number-part")

    # The part row holds what the source said. A converted figure is arithmetic
    # performed on that fact, so it is recorded here beside the rate that
    # produced it and the source of that rate, and never replaces the record.
    conversions: dict[tuple[str, str, str], dict[str, str]] = {}
    invalid_conversion_rows: list[list[str]] = []
    for row in parse_markdown_table_after_marker(facts_content, "category-fact-conversions"):
        if len(row) != 8:
            invalid_conversion_rows.append(row)
            continue
        model_key, field_id, part_id, converted, converted_unit, rate, rate_source, checked = (
            cell.strip() for cell in row
        )
        part_key = (model_key, field_id, part_id)
        recorded = fact_records.get(part_key, {})
        if (
            part_key not in part_values
            or part_types.get((field_id, part_id)) != "money"
            or not converted
            or not rate
            or not rate_source
            or not checked
            # A conversion produces the buyer's currency and nothing else, and
            # converting a currency into itself is arithmetic with no content.
            or converted_unit != comparison_currency
            or converted_unit == recorded.get("unit", "")
            or part_key in conversions
        ):
            invalid_conversion_rows.append(row)
            continue
        conversions[part_key] = {
            "value": converted,
            "unit": converted_unit,
            "rate": rate,
            "rate_source": rate_source,
            "checked": checked,
        }
    if invalid_conversion_rows:
        issues.append("category-profile-conversion-row-invalid")

    # A vocabulary is an agreement that the buyer reads agreed wording. A value
    # a source records that the vocabulary does not cover reaches the buyer as
    # raw source wording while the note says the agreed label is in force, so
    # the gap is named. The reverse — a declared value nobody has recorded yet —
    # is not an error: a closed set is agreed in advance of finding every member.
    vocabulary_columns = {(field, part) for field, part, _value in vocabulary}
    unlabelled_values: list[dict[str, str]] = []
    for (model_key, field_id, part_id), record in sorted(fact_records.items()):
        if (field_id, part_id) not in vocabulary_columns:
            continue
        # An explicit unknown is not a member of the vocabulary and is not
        # meant to be: the buyer reads it as unresolved, not as raw wording.
        if record["status"] in UNRESOLVED_STATUSES:
            continue
        if (field_id, part_id, record["value"]) in vocabulary:
            continue
        entry = {"model_key": model_key, "field_id": field_id, "value": record["value"]}
        if part_id:
            entry["part_id"] = part_id
        unlabelled_values.append(entry)
    if unlabelled_values:
        issues.append("category-profile-vocabulary-value-unlabelled")

    parted_fields = {field for field in fields if parts.get(field)}
    plain_rows_for_parted = [
        {"model_key": model, "field_id": field}
        for model, field in sorted(facts)
        if field in parted_fields
    ]
    if plain_rows_for_parted:
        issues.append("category-profile-parted-field-plain-row")

    required_keys = {
        (model, field)
        for model in targets
        for field in fields
        if field not in parted_fields
    }
    required_part_keys = {
        (model, field, part)
        for model in targets
        for field in parted_fields
        for part in parts[field]
    }
    missing_facts = [
        {"model_key": model, "field_id": field}
        for model, field in sorted(required_keys - set(facts))
    ] + [
        {"model_key": model, "field_id": field, "part_id": part}
        for model, field, part in sorted(required_part_keys - set(part_values))
    ]
    if missing_facts:
        issues.append("category-profile-fact-missing")

    # From here on one vocabulary of keys covers both shapes: a plain value is a
    # cell with no part, a part value is a cell that names one.
    shown_keys = {(model, field, "") for model, field in required_keys} | required_part_keys
    canonical_status = {(model, field, ""): status for (model, field), status in facts.items()}
    canonical_status.update(part_values)

    # A Markdown view speaks about whole fields and cannot name a part, so a
    # parted field is compared against its weakest recorded part: a readable
    # line may not claim more than the least-settled thing it summarises.
    markdown_keys = {(model, field, "") for model, field in required_keys} | {
        (model, field, "") for model in targets for field in parted_fields
    }
    markdown_canonical = dict(
        (key, status) for key, status in canonical_status.items() if not key[2]
    )
    for model in targets:
        for field in parted_fields:
            recorded = [
                part_values[(model, field, part)]
                for part in parts[field]
                if (model, field, part) in part_values
            ]
            if recorded:
                markdown_canonical[(model, field, "")] = min(
                    recorded, key=STATUS_STRENGTH.__getitem__
                )

    # --- What the buyer was actually shown ------------------------------------
    tables = [content for content in (table_contents or []) if content]
    derived_material_values: list[dict[str, str]] = []
    derived_material_invalid: list[dict[str, str]] = []
    derived_material_over_spec: list[dict[str, str]] = []
    duplicate_projections: list[dict[str, str]] = []
    table_value_conflicts: list[dict[str, str]] = []
    table_projections: dict[tuple[str, str], str] = {}
    table_readable = False
    if len(tables) > 1:
        issues.append("category-profile-user-table-ambiguous")
    elif len(tables) == 1:
        payload = parse_category_table_payload(tables[0])
        cells = _table_cells(payload) if payload is not None else None
        if cells is None:
            issues.append("category-profile-user-table-invalid")
        else:
            table_readable = True
            # A value the table shows because the dictionary read it out of the
            # model name is not a recorded fact and is checked as what it is: it
            # must name a material, the token must really stand in the model's
            # own name, and it may only stand where the spec is empty or says
            # `other`.  Without this a generated table could show a material
            # nobody recorded and nothing would compare it with the name it
            # claims to come from.
            for row in payload.get("rows", []):
                if not isinstance(row, dict):
                    continue
                model_key = str(row.get("model_key", "")).strip()
                derived = row.get("derived")
                if not isinstance(derived, dict):
                    continue
                name_tokens = set(normalized_tokens(candidate_names.get(model_key, "")))
                for column_key, entry in sorted(derived.items()):
                    if not isinstance(entry, dict):
                        derived_material_invalid.append(
                            {"model_key": model_key, "column": str(column_key)}
                        )
                        continue
                    value = str(entry.get("value", ""))
                    token = str(entry.get("token", ""))
                    record = {
                        "model_key": model_key, "column": str(column_key),
                        "value": value, "token": token,
                        "recorded": str(entry.get("recorded", "")),
                    }
                    if value not in MATERIAL_VALUES or token not in name_tokens:
                        derived_material_invalid.append(record)
                        continue
                    recorded_raw = str(entry.get("recorded", "")).strip()
                    if recorded_raw:
                        recorded_value = normalize_material(recorded_raw)["value"]
                        if recorded_value and recorded_value != MATERIAL_OTHER:
                            derived_material_over_spec.append(record)
                            continue
                    derived_material_values.append(record)
            for cell in cells:
                key = (cell["model_key"], cell["field_id"], cell["part_id"])
                if not key[0] or not key[1]:
                    continue
                named = {"model_key": key[0], "field_id": key[1]}
                if key[2]:
                    named["part_id"] = key[2]
                if key in table_projections:
                    duplicate_projections.append({**named, "source": "table"})
                    continue
                table_projections[key] = cell["status"]
                canonical = fact_records.get(key)
                if canonical is None:
                    # A cell the canonical tables do not carry at all. The
                    # generator cannot produce one, so it arrived by hand.
                    table_value_conflicts.append(
                        {
                            **named,
                            "attribute": "canonical-row",
                            "canonical": "",
                            "shown": cell["value"],
                        }
                    )
                    continue
                for attribute in ("value", "unit", "source", "checked"):
                    if cell[attribute] != canonical[attribute]:
                        table_value_conflicts.append(
                            {
                                **named,
                                "attribute": attribute,
                                "canonical": canonical[attribute],
                                "shown": cell[attribute],
                            }
                        )

    # A Markdown projection names a field, never a part; it stays the shape it
    # always had and keeps validating projects written before parts existed.
    markdown_projections: dict[tuple[str, str, str], str] = {}
    for match in PROJECTION_PATTERN.finditer(user_market_content):
        key = (match.group(1), match.group(2), "")
        if key in markdown_projections:
            duplicate_projections.append(
                {"model_key": key[0], "field_id": key[1], "source": "markdown"}
            )
            continue
        markdown_projections[key] = match.group(3)

    if duplicate_projections:
        issues.append("category-profile-user-projection-duplicate")
    if table_value_conflicts:
        issues.append("category-profile-user-table-value-divergent")

    # Coverage is measured against the preferred medium; the table wins when a
    # project carries both. Status divergence is checked on every surface the
    # buyer can still read, so a stale Markdown projection cannot overstate
    # evidence just because a table exists beside it.
    if table_readable:
        user_view_source = "table"
        projections = table_projections
    elif markdown_projections:
        user_view_source = "markdown"
        projections = markdown_projections
    else:
        user_view_source = "none"
        projections = {}

    expected_shown = markdown_keys if user_view_source == "markdown" else shown_keys
    missing_user_projections = [
        {"model_key": model, "field_id": field}
        if not part
        else {"model_key": model, "field_id": field, "part_id": part}
        for model, field, part in sorted(expected_shown - set(projections))
    ]
    if missing_user_projections:
        issues.append("category-profile-user-view-missing")

    projection_conflicts: list[dict[str, str]] = []
    seen_conflicts: set[tuple[str, str, str, str, str]] = set()
    for shown, medium, expected, against in (
        (table_projections, "table", shown_keys, canonical_status),
        (markdown_projections, "markdown", markdown_keys, markdown_canonical),
    ):
        for key in sorted(expected & set(against) & set(shown)):
            recorded = against[key]
            projected_status = shown[key]
            if recorded == projected_status:
                continue
            signature = (key[0], key[1], key[2], recorded, projected_status)
            if signature in seen_conflicts:
                continue
            seen_conflicts.add(signature)
            entry = {
                "model_key": key[0],
                "field_id": key[1],
                "canonical_status": recorded,
                "projected_status": projected_status,
                "shown_in": medium,
            }
            if key[2]:
                entry["part_id"] = key[2]
            projection_conflicts.append(entry)
    if projection_conflicts:
        issues.append("user-projection-overstates-evidence")
    if derived_material_invalid:
        issues.append("material-derived-value-without-name-evidence")
    if derived_material_over_spec:
        # `other` is the only recorded value a name may overrule.  A recorded
        # `fibreglass` is a spec somebody read off the product, and no inference
        # from a name may quietly replace it.
        issues.append("material-derived-value-over-recorded-spec")

    return {
        "valid": not issues,
        "issues": issues,
        "details": {
            "field_count": len(fields),
            "field_ids": fields,
            "target_candidates": len(targets),
            "target_candidate_ids": targets,
            "required_fact_rows": len(required_keys) + len(required_part_keys),
            "recorded_fact_rows": (
                len(required_keys & set(facts)) + len(required_part_keys & set(part_values))
            ),
            "field_parts": {field: parts[field] for field in sorted(parts)},
            "vocabulary_entries": len(vocabulary),
            "invalid_part_rows": invalid_part_rows,
            "invalid_vocabulary_rows": invalid_vocabulary_rows,
            "invalid_part_value_rows": invalid_part_value_rows,
            "composite_dimension_number_parts": composite_dimension_number_parts,
            "invalid_conversion_rows": invalid_conversion_rows,
            "plain_rows_for_parted_fields": plain_rows_for_parted,
            "unlabelled_vocabulary_values": unlabelled_values,
            "recorded_conversions": len(conversions),
            # Every material value the buyer sees that came from a model name
            # rather than a spec, and every one that could not be justified.
            "material_values_derived_from_name": derived_material_values,
            "material_values_derived_without_name_evidence": derived_material_invalid,
            "material_values_derived_over_recorded_spec": derived_material_over_spec,
            "missing_facts": missing_facts,
            "user_view_source": user_view_source,
            "user_view_media_present": sorted(
                medium
                for medium, present in (
                    ("table", bool(tables)),
                    ("markdown", bool(markdown_projections)),
                )
                if present
            ),
            "missing_user_projections": missing_user_projections,
            "projection_conflicts": projection_conflicts,
            "table_value_conflicts": table_value_conflicts,
            "invalid_field_rows": invalid_field_rows,
            "invalid_fact_rows": invalid_fact_rows,
            # Named, so the refusal points at the rows to rewrite.
            "unbounded_availability_verdicts": unbounded_verdicts,
            "duplicate_projections": duplicate_projections,
            "invalid_candidate_rows": invalid_candidate_rows,
        },
    }
