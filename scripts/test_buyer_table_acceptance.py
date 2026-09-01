#!/usr/bin/env python3
"""Executable acceptance rules for the generated buyer-facing category table."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from _pipeline_acceptance import assert_fixture_shapes
from _category_profile import (
    TABLE_PAYLOAD_ID,
    TABLE_PAYLOAD_SCHEMA,
    TABLE_VIEW_MARKER,
    parse_category_table_payload,
)
from build_category_table import (
    band_contains,
    infer_type,
    numeric_bands,
    parse_amount,
    parse_leading_number,
)
from test_package9a_acceptance import create_project, json_output, managed_note, run_script
from _phase_contract import _section_for_digest
from test_package9b2_acceptance import replace_or_append_section


SKILL = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / "assets" / "project-templates"
TABLE_NAME = "30 — Working table.html"
PAYLOAD_PATTERN = re.compile(
    r'<script[^>]*id="' + re.escape(TABLE_PAYLOAD_ID) + r'"[^>]*>(.*?)</script>',
    re.DOTALL,
)
# One category the skill was never piloted on. Field IDs, labels, units and value
# shapes are all different from the tent pilot, and three value shapes appear:
# numbers, small repeated vocabularies, and free text.
MOTORCYCLE_FIELDS = [
    ("displacement", "Engine displacement", "cc", "num"),
    ("seat-height", "Seat height", "mm", "num"),
    ("kerb-weight", "Kerb weight", "kg", "num"),
    ("tank", "Fuel tank", "l", "num"),
    ("service-interval", "Service interval", "km", "num"),
    ("power", "Rated power", "kW", "num"),
    ("list-price", "Price as advertised", "money", "num"),
    ("transmission", "Transmission", "type", "cat"),
    ("brakes", "Anti-lock brakes", "fitment", "cat"),
    ("frame", "Frame description", "text", "text"),
]
MOTORCYCLES = [
    ("MC-001", "Alfa", "Roadster 300", "target"),
    ("MC-002", "Alfa", "Tourer 900", "target"),
    ("MC-003", "Beta", "Trail 650", "target"),
    ("MC-004", "Gamma", "Commuter 125", "target"),
    ("MC-005", "Delta", "Sport 1200", "target"),
    ("MC-006", "Delta", "Naked 700", "target"),
    ("MC-007", "Epsilon", "Cruiser 1000", "target"),
    ("MC-008", "Epsilon", "Scrambler 400", "target"),
    ("MC-009", "Zeta", "Adventure 750", "target"),
    ("MC-010", "Zeta", "Touring 1250", "target"),
    ("MC-011", "Eta", "Enduro 500", "target"),
    ("MC-012", "Theta", "Track 600", "not-prioritized"),
    ("MC-013", "Iota", "Rally 450", "not-prioritized"),
]
# Every band edge of `service-interval` is a value some model actually has, so
# a band that counted and filtered by two different rules would be visible.
NUMERIC_VALUES = {
    "displacement": ["298", "889", "647", "124", "1198", "689", "998", "398",
                     "745", "1254", "471", "599"],
    "seat-height": ["795", "850", "835", "770", "830", "805", "710", "800",
                    "870", "820", "915", "810"],
    "kerb-weight": ["169", "223", "211", "142", "199", "190", "247", "175",
                    "230", "265", "138", "185"],
    "tank": ["14", "20", "17.5", "11", "16 (usable 15)", "15", "18", "13.5",
             "23", "21", "9", "16"],
    "service-interval": ["2000", "4000", "6000", "8000", "10000", "12000",
                         "6000", "4000", "8000", "10000", "12000", "6000"],
    "power": ["27.4", "69", "50.2", "11", "112", "54", "56 (claimed)", "35",
              "70", "104", "29", "63"],
    "list-price": [
        "185000 UAH (dealer list; delivery excluded)",
        "410000 UAH (dealer list; delivery excluded)",
        "~329000 UAH (EUR 6900 @47.7; delivery excluded)",
        "96000 UAH (dealer list; delivery excluded)",
        "price on application",
        "268000 UAH (dealer list; delivery excluded)",
        "~512000 UAH (USD 11250 @45.5; delivery excluded)",
        "148000 UAH (dealer list; delivery excluded)",
        "355000 UAH (dealer list; delivery excluded)",
        "~601000 UAH (EUR 12600 @47.7; delivery excluded)",
        "132000 UAH (dealer list; delivery excluded)",
        "205000 UAH (dealer list; delivery excluded)",
    ],
}
CATEGORICAL_VALUES = {
    "transmission": ["manual", "manual", "manual", "manual", "automatic",
                     "manual", "automatic", "manual", "manual", "automatic",
                     "manual", "manual"],
    "brakes": ["standard", "standard", "optional", "none", "standard",
               "standard", "standard", "optional", "standard", "standard",
               "none", "optional"],
}
TEXT_VALUES = {
    "frame": [
        "steel trellis with bolted subframe",
        "aluminium twin-spar, cast swingarm",
        "steel diamond frame with removable rear",
        "pressed-steel underbone",
        "aluminium beam with engine as stressed member",
        "steel tubular perimeter, welded subframe",
        "steel double cradle with detachable lower rails",
        "aluminium monocoque over cast headstock",
        "steel semi-double cradle, bolt-on tail",
        "aluminium twin-spar with adjustable headstock",
        "chromoly trellis with composite subframe",
        "aluminium delta box, cast rear section",
    ],
}


def profile_rows(fields: list[tuple[str, str, str, str]]) -> str:
    rows = [
        "| Field ID | User label | Unit | Relevance | Approval basis |",
        "|---|---|---|---|---|",
    ]
    rows.extend(
        f"| {field_id} | {label} | {unit} | comparison | D-101 |"
        for field_id, label, unit, _shape in fields
    )
    return "\n".join(rows)


def candidate_rows(models: list[tuple[str, str, str, str]]) -> str:
    rows = [
        "| ID | Brand | Model | Version/SKU | Generation | New/used | Discovery lane "
        "| Budget status | Eligibility | Review state | Research priority "
        "| Failed constraint IDs | Exclusion/reserve reason |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, brand, model, priority in models:
        # MC-012 is the one the buyer decided against; MC-013 is one an agent
        # merely deprioritised, with no decision behind it.
        reason = "set aside by the buyer's decision D-024; eligibility unchanged" \
            if key == "MC-012" else ("catalogue depth not yet reached" if key == "MC-013" else "")
        rows.append(
            f"| {key} | {brand} | {model} | base | 2026 | new | catalogue | in-band "
            f"| eligible | facts-partial | {priority} | | {reason} |"
        )
    return "\n".join(rows)


def fact_rows(
    fields: list[tuple[str, str, str, str]],
    models: list[tuple[str, str, str, str]],
    *,
    unknown: set[tuple[str, str]] | None = None,
    omit: set[tuple[str, str]] | None = None,
) -> str:
    unknown = unknown or set()
    omit = omit or set()
    rows = [
        "| Model key | Field ID | Value | Unit | Evidence status | Source | Checked |",
        "|---|---|---|---|---|---|---|",
    ]
    for position, (key, brand, model, priority) in enumerate(models):
        if priority != "target":
            continue
        source = f"https://example.test/{brand.lower()}/{key.lower()}"
        for field_id, _label, unit, shape in fields:
            if shape == "parts" or (key, field_id) in omit:
                continue
            if (key, field_id) in unknown:
                rows.append(
                    f"| {key} | {field_id} | not established | {unit} | unknown "
                    f"| checked {source} and the printed brochure | 2026-08-15 |"
                )
                continue
            table = NUMERIC_VALUES if shape == "num" else (
                CATEGORICAL_VALUES if shape == "cat" else TEXT_VALUES
            )
            value = table[field_id][position]
            rows.append(
                f"| {key} | {field_id} | {value} | {unit} | verified-primary "
                f"| {source} | 2026-08-15 |"
            )
    return "\n".join(rows)


def price_rows(models: list[tuple[str, str, str, str]]) -> str:
    rows = [
        "| Model/SKU | Offer ID | Seller | Delivered cost | Currency | Checked "
        "| Differentiating feature | Evidence | Decision impact |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    amounts = [
        ("185000", "UAH"), ("410000", "UAH"), ("329000", "UAH"),
        ("96000", "UAH"), ("", ""), ("268000", "UAH"),
        ("~512000 (USD 11250 @45.5)", "UAH"), ("148000", "UAH"),
        ("355000", "UAH"), ("601000", "UAH"), ("132000", "UAH"),
    ]
    for (key, _brand, _model, _priority), (amount, currency) in zip(models, amounts):
        if not amount:
            continue
        rows.append(
            f"| {key} | O-{key} | dealer.test | {amount} | {currency} | 2026-08-15 | | | |"
        )
    # A foreign amount stays as it was listed; nothing is converted.
    rows.append("| MC-012 | O-MC-012 | import.test | 9800 | EUR | 2026-08-15 | | | |")
    return "\n".join(rows)


# One field recorded as parts, the shape the pilot needed: two measurements and
# a flag that lived in one sentence, plus money as an amount with a currency.
PARTS = [
    ("waterproofing", "tent", "Flysheet", "mm", "number"),
    ("waterproofing", "floor", "Groundsheet", "mm", "number"),
    ("waterproofing", "seams", "Taped seams", "fitment", "flag"),
    ("street-price", "amount", "Amount", "money", "money"),
]
PART_VOCABULARY = [
    ("waterproofing", "seams", "yes", "taped"),
    ("waterproofing", "seams", "no", "not taped"),
    ("transmission", "", "manual", "manual gearbox"),
    ("transmission", "", "automatic", "automatic gearbox"),
]
PART_VALUES = {
    ("waterproofing", "tent"): ["3000", "3500", "2000", "1500", "5000", "3000",
                                "4000", "2500", "3000", "6000", "1800", "2200"],
    ("waterproofing", "floor"): ["9000", "9000", "5000", "3000", "10000", "8000",
                                 "10000", "6000", "9000", "12000", "4000", "5000"],
    ("waterproofing", "seams"): ["yes", "yes", "no", "no", "yes", "yes",
                                 "yes", "no", "yes", "yes", "no", "no"],
    # Recorded exactly as quoted: the two EUR prices are EUR figures, not the
    # hryvnia equivalents someone worked out afterwards.
    ("street-price", "amount"): ["185000", "410000", "6900", "96000", "268000",
                                 "512000", "148000", "355000", "12600", "132000",
                                 "205000", "175000"],
}
# MC-003 and MC-009 were quoted in EUR. MC-003 has a recorded conversion and is
# therefore comparable; MC-009 has none and stays foreign and unranked.
PART_CURRENCIES = {
    ("street-price", "amount"): ["UAH", "UAH", "EUR", "UAH", "UAH",
                                 "UAH", "UAH", "UAH", "EUR", "UAH", "UAH", "UAH"],
}


def parted_fields() -> list[tuple[str, str, str, str]]:
    """The agreed profile with two fields converted to parts."""
    fields = list(MOTORCYCLE_FIELDS)
    fields[0] = ("waterproofing", "Water resistance", "spec", "parts")
    fields[6] = ("street-price", "Street price", "money", "parts")
    return fields


def part_profile_rows(fields: list[tuple[str, str, str, str]]) -> str:
    rows = ["| Field ID | Part ID | User label | Unit | Type |", "|---|---|---|---|---|"]
    declared = {item[0] for item in fields if item[3] == "parts"}
    rows.extend(
        f"| {field} | {part} | {label} | {unit} | {kind} |"
        for field, part, label, unit, kind in PARTS
        if field in declared
    )
    return "\n".join(rows)


def vocabulary_rows() -> str:
    rows = ["| Field ID | Part ID | Value | User label |", "|---|---|---|---|"]
    rows.extend(
        f"| {field} | {part} | {value} | {label} |"
        for field, part, value, label in PART_VOCABULARY
    )
    return "\n".join(rows)


# One model with nothing recorded for a part of each declared type. A price
# nobody published, a measurement nobody stated, a fitting nobody confirmed.
UNKNOWN_PARTS = {
    ("MC-011", "street-price", "amount"),
    ("MC-011", "waterproofing", "floor"),
    ("MC-011", "waterproofing", "seams"),
}


def part_value_rows(
    fields: list[tuple[str, str, str, str]],
    models: list[tuple[str, str, str, str]],
) -> str:
    rows = [
        "| Model key | Field ID | Part ID | Value | Unit | Evidence status | Source | Checked |",
        "|---|---|---|---|---|---|---|---|",
    ]
    declared = {item[0] for item in fields if item[3] == "parts"}
    for position, (key, brand, _model, priority) in enumerate(models):
        if priority != "target":
            continue
        source = f"https://example.test/{brand.lower()}/{key.lower()}"
        for field, part, _label, unit, kind in PARTS:
            if field not in declared:
                continue
            if (key, field, part) in UNKNOWN_PARTS:
                # Explicitly unknown: no figure, no currency invented for a
                # price that does not exist, and the bounded search named.
                rows.append(
                    f"| {key} | {field} | {part} | not established |  | unknown "
                    f"| checked {source} and the printed brochure | 2026-08-15 |"
                )
                continue
            value = PART_VALUES[(field, part)][position]
            written = (
                PART_CURRENCIES[(field, part)][position]
                if kind == "money"
                else unit
            )
            rows.append(
                f"| {key} | {field} | {part} | {value} | {written} "
                f"| verified-primary | {source} | 2026-08-15 |"
            )
    return "\n".join(rows)


def conversion_rows(fields: list[tuple[str, str, str, str]]) -> str:
    # MC-009's amount was recorded in EUR and never converted, so it carries no
    # row here; MC-003's was converted and keeps its rate and the rate's source.
    rows = [
        "| Model key | Field ID | Part ID | Original value | Original unit | Rate "
        "| Rate source | Checked |",
        "|---|---|---|---|---|---|---|---|",
    ]
    if any(item[0] == "street-price" and item[3] == "parts" for item in fields):
        rows.append(
            "| MC-003 | street-price | amount | 329000 | UAH | 47.7 "
            "| national bank table 2026-08-01 | 2026-08-15 |"
        )
    return "\n".join(rows)


def prepare_project(
    root: Path,
    *,
    fields: list[tuple[str, str, str, str]] | None = None,
    models: list[tuple[str, str, str, str]] | None = None,
    unknown: set[tuple[str, str]] | None = None,
    omit_facts: set[tuple[str, str]] | None = None,
    markdown_projections: bool = False,
    projection_statuses: dict[tuple[str, str], str] | None = None,
    omit_projection: tuple[str, str] | None = None,
    with_parts: bool = False,
    omit_part: tuple[str, str, str] | None = None,
) -> Path:
    fields = fields or (parted_fields() if with_parts else MOTORCYCLE_FIELDS)
    models = models or MOTORCYCLES
    # Every shape that reaches the shared fixture is compared with the shape the
    # fixture declares, here, at the moment of the call.  R2 rewrote a part from
    # `text` to `cat` to make a check fire and the suite stayed green for a whole
    # round; R2.1's answer read the source of `test_*.py` for one literal string
    # and was defeated by deleting the spaces out of it.  This reads the data.
    assert_fixture_shapes(fields)
    project = create_project(root)
    contract = managed_note(project, "decision-contract")
    content = contract.read_text(encoding="utf-8").replace(
        "- Comparison currency; conversion-rate source and date:",
        "- Comparison currency; conversion-rate source and date: UAH, national bank 2026-08-01",
    )
    contract.write_text(content, encoding="utf-8")
    replace_or_append_section(
        contract, "category-fact-profile", "Agreed category fact profile", profile_rows(fields)
    )
    replace_or_append_section(
        managed_note(project, "inventory"),
        "candidate-inventory",
        "Candidate inventory",
        candidate_rows(models),
    )
    replace_or_append_section(
        managed_note(project, "inventory"),
        "current-prices",
        "Prices",
        price_rows(models),
    )
    replace_or_append_section(
        managed_note(project, "facts"),
        "category-facts",
        "Category facts",
        fact_rows(fields, models, unknown=unknown, omit=omit_facts),
    )
    if with_parts:
        replace_or_append_section(
            contract, "category-fact-parts", "Field parts", part_profile_rows(fields)
        )
        replace_or_append_section(
            contract, "category-fact-vocabulary", "Value vocabulary", vocabulary_rows()
        )
        table = part_value_rows(fields, models)
        if omit_part:
            model_key, field_id, part_id = omit_part
            table = "\n".join(
                line for line in table.splitlines()
                if not line.startswith(f"| {model_key} | {field_id} | {part_id} |")
            )
        replace_or_append_section(
            managed_note(project, "facts"), "category-fact-part-values",
            "Category facts recorded as parts", table,
        )
        replace_or_append_section(
            managed_note(project, "facts"), "category-fact-conversions",
            "Recorded conversions", conversion_rows(fields),
        )
    if markdown_projections:
        replace_or_append_section(
            managed_note(project, "user-market-overview"),
            "category-profile-view",
            "Comparison",
            projection_rows(
                fields,
                models,
                unknown=unknown,
                statuses=projection_statuses,
                omit=omit_projection,
            ),
        )
    return project


def projection_rows(
    fields: list[tuple[str, str, str, str]],
    models: list[tuple[str, str, str, str]],
    *,
    unknown: set[tuple[str, str]] | None = None,
    statuses: dict[tuple[str, str], str] | None = None,
    omit: tuple[str, str] | None = None,
) -> str:
    unknown = unknown or set()
    statuses = statuses or {}
    lines = ["| Model | Comparison field | Value |", "|---|---|---|"]
    for key, _brand, model, priority in models:
        if priority != "target":
            continue
        for field_id, label, _unit, _shape in fields:
            if omit == (key, field_id):
                continue
            weakest_part_unknown = any(
                (key, field_id, part) in UNKNOWN_PARTS for _f, part, *_r in PARTS
                if _f == field_id
            )
            status = statuses.get(
                (key, field_id),
                "unknown"
                if (key, field_id) in unknown or weakest_part_unknown
                else "verified-primary",
            )
            lines.append(f"<!-- research-purchase:projection={key}|{field_id}|{status} -->")
            lines.append(f"| {model} | {label} | recorded |")
    return "\n".join(lines)


def build_table(project: Path, *extra: str) -> dict[str, object]:
    result = run_script(
        "build_category_table.py",
        "--project",
        str(project),
        "--output",
        TABLE_NAME,
        "--force",
        # See the same flag in `_pipeline_acceptance._built`: these fixtures
        # declare Ukrainian and carry no wording file, and what they measure is
        # the data, not the words.
        *(() if "--labels" in extra else ("--allow-untranslated",)),
        *extra,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json_output(result)


def category_gate(project: Path) -> dict[str, object]:
    return json_output(
        run_script(
            "validate_project.py",
            str(project),
            "--profile",
            "quick",
            "--agent-mode",
            "single-pass",
            "--gate",
            "category-profile-review",
        )
    )


def table_path(project: Path) -> Path:
    return project / TABLE_NAME


def read_payload(project: Path) -> dict[str, object]:
    payload = parse_category_table_payload(
        table_path(project).read_text(encoding="utf-8")
    )
    assert payload is not None
    return payload


def rewrite_payload(project: Path, payload: object) -> None:
    path = table_path(project)
    html = path.read_text(encoding="utf-8")
    replacement = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    start = PAYLOAD_PATTERN.search(html)
    assert start is not None
    path.write_text(
        html[: start.start(1)] + replacement + html[start.end(1) :], encoding="utf-8"
    )


def edit_payload(project: Path, mutate) -> None:
    payload = read_payload(project)
    mutate(payload)
    rewrite_payload(project, payload)


def behaviour_script(project: Path) -> str:
    """Return the page's own code, without the two embedded JSON payloads."""
    html = table_path(project).read_text(encoding="utf-8")
    blocks = re.findall(r"<script(?![^>]*\bid=)[^>]*>(.*?)</script>", html, re.DOTALL)
    assert len(blocks) == 1
    return blocks[0]


def column(payload: dict, key: str) -> dict:
    """One fact column: a plain field, or one declared part of a field."""
    return next(item for item in payload["fact_columns"] if item["key"] == key)


def cell(payload: dict, model_key: str, field_id: str, part_id: str = "") -> dict:
    row = next(item for item in payload["rows"] if item["model_key"] == model_key)
    return next(
        item
        for item in row["facts"]
        if item["field_id"] == field_id and item.get("part_id", "") == part_id
    )


class BuyerTableAcceptance(unittest.TestCase):
    def test_generated_table_is_the_buyer_view_and_closes_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            summary = build_table(project)
            self.assertEqual(summary["schema"], TABLE_PAYLOAD_SCHEMA)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            details = report["gate_details"]
            self.assertEqual(details["user_view_source"], "table")
            self.assertEqual(details["user_view_media_present"], ["table"])
            self.assertEqual(details["missing_user_projections"], [])
            self.assertEqual(details["required_fact_rows"], 110)

    def test_table_missing_one_pair_fails_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)

            def drop(payload: dict) -> None:
                row = next(r for r in payload["rows"] if r["model_key"] == "MC-003")
                row["facts"] = [f for f in row["facts"] if f["field_id"] != "brakes"]

            edit_payload(project, drop)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-view-missing", report["gate_issues"])
            self.assertIn(
                {"model_key": "MC-003", "field_id": "brakes"},
                report["gate_details"]["missing_user_projections"],
            )

    def test_table_repeating_one_pair_fails_as_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)

            def repeat(payload: dict) -> None:
                row = next(r for r in payload["rows"] if r["model_key"] == "MC-002")
                twin = dict(next(f for f in row["facts"] if f["field_id"] == "tank"))
                twin["value"] = "21"
                row["facts"].append(twin)

            edit_payload(project, repeat)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-projection-duplicate", report["gate_issues"])
            self.assertIn(
                {"model_key": "MC-002", "field_id": "tank", "source": "table"},
                report["gate_details"]["duplicate_projections"],
            )

    def test_table_cannot_present_an_unknown_fact_as_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), unknown={("MC-004", "power")})
            build_table(project)
            self.assertTrue(category_gate(project)["gate_valid"])

            def overstate(payload: dict) -> None:
                cell(payload, "MC-004", "power")["status"] = "verified-primary"

            edit_payload(project, overstate)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("user-projection-overstates-evidence", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-004",
                    "field_id": "power",
                    "canonical_status": "unknown",
                    "projected_status": "verified-primary",
                    "shown_in": "table",
                },
                report["gate_details"]["projection_conflicts"],
            )

    def test_table_cannot_show_a_value_canonical_evidence_does_not_carry(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)

            def retouch(payload: dict) -> None:
                cell(payload, "MC-001", "seat-height")["value"] = "760"

            edit_payload(project, retouch)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-value-divergent", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-001",
                    "field_id": "seat-height",
                    "attribute": "value",
                    "canonical": "795",
                    "shown": "760",
                },
                report["gate_details"]["table_value_conflicts"],
            )

    def test_table_cannot_show_a_source_canonical_evidence_does_not_carry(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)

            def retouch(payload: dict) -> None:
                cell(payload, "MC-002", "brakes")["source"] = "https://example.test/other"

            edit_payload(project, retouch)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-value-divergent", report["gate_issues"])

    def test_table_cannot_add_a_fact_canonical_evidence_never_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)

            def invent(payload: dict) -> None:
                row = next(r for r in payload["rows"] if r["model_key"] == "MC-004")
                row["facts"].append(
                    {
                        "field_id": "warranty",
                        "value": "3 years",
                        "unit": "years",
                        "status": "verified-primary",
                        "source": "https://example.test/gamma/mc-004",
                        "checked": "2026-08-15",
                    }
                )

            edit_payload(project, invent)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-value-divergent", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-004",
                    "field_id": "warranty",
                    "attribute": "canonical-row",
                    "canonical": "",
                    "shown": "3 years",
                },
                report["gate_details"]["table_value_conflicts"],
            )

    def test_unreadable_table_payload_is_named_not_silently_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            path = table_path(project)
            html = path.read_text(encoding="utf-8")
            match = PAYLOAD_PATTERN.search(html)
            assert match is not None
            path.write_text(
                html[: match.start(1)] + "{not json" + html[match.end(1) :], encoding="utf-8"
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-invalid", report["gate_issues"])

    def test_two_tables_in_one_project_are_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            (project / "31 — Second table.html").write_text(
                table_path(project).read_text(encoding="utf-8"), encoding="utf-8"
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-ambiguous", report["gate_issues"])

    def test_markdown_projections_alone_still_validate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), markdown_projections=True)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["user_view_source"], "markdown")
            self.assertEqual(report["gate_details"]["user_view_media_present"], ["markdown"])

        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(
                Path(raw), markdown_projections=True, omit_projection=("MC-001", "tank")
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-view-missing", report["gate_issues"])

    def test_table_wins_when_a_project_carries_both_media(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(
                Path(raw), markdown_projections=True, omit_projection=("MC-001", "tank")
            )
            build_table(project)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["user_view_source"], "table")
            self.assertEqual(
                report["gate_details"]["user_view_media_present"], ["markdown", "table"]
            )

    def test_a_stale_markdown_projection_still_cannot_overstate_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(
                Path(raw),
                unknown={("MC-001", "power")},
                markdown_projections=True,
                projection_statuses={("MC-001", "power"): "verified-primary"},
            )
            build_table(project)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("user-projection-overstates-evidence", report["gate_issues"])
            self.assertEqual(
                report["gate_details"]["projection_conflicts"],
                [
                    {
                        "model_key": "MC-001",
                        "field_id": "power",
                        "canonical_status": "unknown",
                        "projected_status": "verified-primary",
                        "shown_in": "markdown",
                    }
                ],
            )

    def test_a_category_the_skill_never_piloted_produces_a_usable_table(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), unknown={("MC-004", "service-interval")})
            summary = build_table(project)
            payload = read_payload(project)
            self.assertEqual(summary["currency"], "UAH")
            self.assertEqual([item["id"] for item in payload["fields"]],
                             [item[0] for item in MOTORCYCLE_FIELDS])
            self.assertEqual(
                {item["key"]: item["type"] for item in payload["fact_columns"]},
                {item[0]: item[3] for item in MOTORCYCLE_FIELDS},
            )
            self.assertEqual(
                [item["label"] for item in payload["fact_columns"]],
                [item[1] for item in MOTORCYCLE_FIELDS],
            )
            self.assertEqual(len(payload["rows"]), len(MOTORCYCLES))
            self.assertTrue(category_gate(project)["gate_valid"])

            html = table_path(project).read_text(encoding="utf-8")
            for label in ("Engine displacement", "Seat height", "Anti-lock brakes"):
                self.assertIn(label, html)
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-002")
            self.assertEqual(row["price"]["amount"], 410000.0)
            self.assertEqual(row["price"]["currency"], "UAH")
            self.assertEqual(row["url"], "https://example.test/alfa/mc-002")
            imported = next(item for item in payload["rows"] if item["model_key"] == "MC-012")
            self.assertIsNone(imported["price"]["amount"])
            self.assertEqual(imported["price"]["original"], "EUR 9800")
            # An amount written inside prose is read, not skipped.
            annotated = next(item for item in payload["rows"] if item["model_key"] == "MC-007")
            self.assertEqual(annotated["price"]["amount"], 512000.0)
            self.assertEqual(annotated["price"]["currency"], "UAH")

    def test_the_generator_carries_no_category_vocabulary(self) -> None:
        source = (SKILL / "scripts" / "build_category_table.py").read_text(encoding="utf-8")
        lowered = source.lower()
        for token in (
            "tent", "namet", "pole", "vestibule", "sleeping", "waterproof",
            "motorcycle", "laptop", "camping", "hydrostatic", "displacement",
            "kerb", "helmet", "screen size",
        ):
            found = re.search(r"\b" + token + r"s?\b", lowered)
            self.assertIsNone(found, f"category vocabulary leaked: {token}")
        self.assertNotIn("field-01", lowered)

    def test_score_columns_are_a_parameter_not_a_rewrite(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            scores = Path(raw) / "scores.json"
            scores.write_text(
                json.dumps(
                    {
                        "columns": [
                            {"id": "total-score", "label": "Total score", "unit": "pts"},
                            {"id": "value-score", "label": "Value for money"},
                        ],
                        "rows": {
                            "MC-001": {"total-score": 71.5, "value-score": 80},
                            "MC-002": {"total-score": 64.0, "value-score": 52},
                        },
                    }
                ),
                encoding="utf-8",
            )
            summary = build_table(project, "--scores", str(scores))
            self.assertEqual(summary["score_columns"], ["total-score", "value-score"])
            payload = read_payload(project)
            self.assertEqual(
                [item["id"] for item in payload["score_columns"]],
                ["total-score", "value-score"],
            )
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-001")
            self.assertEqual(row["scores"], {"total-score": 71.5, "value-score": 80})
            blank = next(item for item in payload["rows"] if item["model_key"] == "MC-004")
            self.assertEqual(blank["scores"], {"total-score": None, "value-score": None})
            html = table_path(project).read_text(encoding="utf-8")
            self.assertIn("Total score", html)
            # Scores are shown beside the facts and never stand in for one.
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(
                report["gate_details"]["field_count"], len(MOTORCYCLE_FIELDS)
            )

    def test_the_table_is_self_contained_and_stores_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            html = table_path(project).read_text(encoding="utf-8")
            self.assertIn(TABLE_VIEW_MARKER, html)
            self.assertNotIn("research-purchase:id=", html)
            for forbidden in (
                "localStorage", "sessionStorage", "indexedDB", "<link", "<img",
                "<iframe", "document.cookie", "fetch(", "XMLHttpRequest",
            ):
                self.assertNotIn(forbidden, html)
            for external in re.findall(r'(?:src|href)="([^"]*)"', html):
                self.assertFalse(
                    external.startswith("http") or external.startswith("//"),
                    f"static external reference: {external}",
                )
            self.assertIn('<script id="research-purchase-data" type="application/json">', html)
            payload = read_payload(project)
            for row in payload["rows"]:
                for fact in row["facts"]:
                    self.assertEqual(
                        sorted(fact),
                        ["checked", "field_id", "part_id", "source", "status",
                         "unit", "value"],
                    )

    def test_the_generated_view_is_not_a_managed_note(self) -> None:
        from validate_project import validate_files
        import _project_manifest
        from _project_files import load_project_files

        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            _source, files = load_project_files(str(project))
            report = validate_files(
                str(project), files, "quick", "single-pass", _project_manifest.load_manifest()
            )
            self.assertTrue(report["valid"], report)
            self.assertEqual(report["generated_views"], [TABLE_NAME])
            self.assertNotIn(TABLE_NAME, report["extra_markdown_files"])
            self.assertNotIn(TABLE_NAME, report["filename_pattern_violations"])

    def test_the_table_refuses_to_invent_a_profile_or_a_candidate_set(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            result = run_script(
                "build_category_table.py", "--project", str(project), "--output", TABLE_NAME
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("category fact profile", json_output(result)["error"])

    def test_the_output_name_stays_inside_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            for name in ("../escape.html", "sub/table.html", "table.md"):
                with self.subTest(name=name):
                    result = run_script(
                        "build_category_table.py", "--project", str(project),
                        "--output", name,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("HTML filename", json_output(result)["error"])

    def test_a_malformed_canonical_row_never_reaches_the_buyer_as_a_fact(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            # A row whose source cell is empty is not canonical evidence.
            broken = content.replace(
                "| MC-001 | brakes | standard | fitment | verified-primary "
                "| https://example.test/alfa/mc-001 | 2026-08-15 |",
                "| MC-001 | brakes | standard | fitment | verified-primary |  | 2026-08-15 |",
            )
            self.assertNotEqual(broken, content)
            facts.write_text(broken, encoding="utf-8")
            build_table(project)
            payload = read_payload(project)
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-001")
            self.assertNotIn("brakes", [fact["field_id"] for fact in row["facts"]])
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-row-invalid", report["gate_issues"])

    def test_a_field_nobody_could_answer_stays_a_visible_column(self) -> None:
        blank = {(key, "service-interval") for key, _b, _m, priority in MOTORCYCLES
                 if priority == "target"}
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), unknown=blank)
            build_table(project)
            payload = read_payload(project)
            field = column(payload, "service-interval")
            self.assertEqual(field["type"], "text")
            self.assertEqual(field["label"], "Service interval")
            for model_key, _field in sorted(blank):
                shown = cell(payload, model_key, "service-interval")
                self.assertEqual(shown["status"], "unknown")
                self.assertTrue(shown["source"])
                self.assertTrue(shown["checked"])
            self.assertTrue(category_gate(project)["gate_valid"])

    def test_bands_count_and_filter_one_interval_on_values_that_sit_on_an_edge(self) -> None:
        # Integer data whose values land exactly on the interior band edges. A
        # band counted half-open and filtered closed shows a value in two bands
        # and counts it in one, which is what these edges make visible.
        values = [2000.0, 4000.0, 6000.0, 8000.0, 10000.0, 12000.0,
                  6000.0, 4000.0, 8000.0, 10000.0, 12000.0]
        bands = numeric_bands(values)
        self.assertEqual(
            [(band["min"], band["max"], band["max_inclusive"]) for band in bands],
            [(2000.0, 4000.0, False), (4000.0, 6000.0, False), (6000.0, 8000.0, False),
             (8000.0, 10000.0, False), (10000.0, 12000.0, True)],
        )
        for value in values:
            holders = [index for index, band in enumerate(bands) if band_contains(value, band)]
            self.assertEqual(len(holders), 1, f"{value} landed in bands {holders}")
        self.assertEqual(sum(
            1 for band in bands for value in values if band_contains(value, band)
        ), len(values))

    def test_the_page_counts_and_filters_a_range_through_one_predicate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            script = behaviour_script(project)
            # One implementation of "is this number inside this range", called
            # by the row filter and by the analytics count alike.
            self.assertEqual(script.count("function inRange("), 1)
            self.assertIn("!inRange(v,f)", script)
            self.assertIn("list.filter(r=>inRange(", script)
            # The bands themselves are read from the payload, not recomputed.
            payload = read_payload(project)
            field = column(payload, "service-interval")
            self.assertTrue(field["bands"])
            for band in field["bands"][:-1]:
                self.assertFalse(band["max_inclusive"])
            self.assertTrue(field["bands"][-1]["max_inclusive"])
            # The page renders bands from the payload; it has no second source.
            self.assertIn("bandsFor(c)", script)
            self.assertIn("(f.bands||[])", script)

    def test_an_amount_written_inside_prose_is_read_not_skipped(self) -> None:
        for text, expected, exact in (
            ("~6140 UAH (PLN 499.00 @12.3; delivery excluded)", 6140.0, False),
            ("4500 UAH (native UAH; delivery excluded)", 4500.0, False),
            ("400 (typ)", 400.0, False),
            ("48 800", 48800.0, True),
            ("12,5", 12.5, True),
            ("9 minutes (8 to move in)", 9.0, False),
            # A comma before three digits groups thousands. Read as a decimal
            # point this is 3.119, which sorts below every other price.
            ("3,119 CZK (down from 3,990 CZK) = ~6,550 UAH", 3119.0, False),
            ("1,234,567 UAH", 1234567.0, False),
            ("1,5 kg", 1.5, False),
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_leading_number(text), (expected, exact))
        # A part code is not an amount, and a bare word is not an amount.
        for text in ("190T", "polyester 190T", "lifetime (limited)", "up to 30 minutes", ""):
            with self.subTest(text=text):
                self.assertEqual(parse_leading_number(text), (None, False))
        self.assertEqual(parse_amount("~512000 UAH (USD 11250 @45.5)"), (512000.0, "UAH"))
        # The currency belongs to the amount the value opens with, not to a
        # conversion note that happens to name another one first.
        self.assertEqual(
            parse_amount("3,119 CZK (4camping.cz) = ~6,550 UAH"), (3119.0, "CZK")
        )

    def test_a_column_sorted_as_numbers_says_how_many_it_could_read(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            # On stderr, so a run that misorders nothing still cannot be silent.
            self.assertIn("list-price", result.stderr)
            self.assertIn("10 of 11", result.stderr)
            payload = read_payload(project)
            money = column(payload, "list-price")
            self.assertEqual(money["type"], "num")
            self.assertEqual((money["parsed"], money["unparsed"]), (10, 1))
            self.assertIn(
                {
                    "kind": "unparsed-values",
                    "column": "list-price",
                    "label": "Price as advertised",
                    "parsed": 10,
                    "unparsed": 1,
                },
                payload["notices"],
            )
            # And on the face of the table, not only in the payload.
            script = behaviour_script(project)
            self.assertIn("class=\"cov\"", script)
            self.assertIn("notices", script)

    def test_a_money_column_never_sorts_as_text_in_silence(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            payload = read_payload(project)
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-002")
            cheap = next(item for item in payload["rows"] if item["model_key"] == "MC-004")
            # 410000 must outrank 96000; sorted as text, "410000..." precedes "96000...".
            self.assertGreater(row["numbers"]["list-price"], cheap["numbers"]["list-price"])
            self.assertEqual(row["numbers"]["list-price"], 410000.0)
            unreadable = next(item for item in payload["rows"] if item["model_key"] == "MC-005")
            self.assertNotIn("list-price", unreadable["numbers"])
            # The value itself is still shown to the buyer, exactly as recorded.
            self.assertEqual(
                cell(payload, "MC-005", "list-price")["value"], "price on application"
            )

    def test_a_column_holding_two_currencies_says_so_rather_than_ranking_them(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            swapped = content.replace(
                "| MC-004 | list-price | 96000 UAH (dealer list; delivery excluded) |",
                "| MC-004 | list-price | 3,119 CZK (importer list; delivery excluded) |",
            )
            self.assertNotEqual(swapped, content)
            facts.write_text(swapped, encoding="utf-8")
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("CZK, UAH", result.stderr)
            self.assertIn("compares different currencies", result.stderr)
            payload = read_payload(project)
            money = column(payload, "list-price")
            self.assertEqual(money["currencies"], ["CZK", "UAH"])
            notice = next(
                item for item in payload["notices"] if item["kind"] == "mixed-currency"
            )
            self.assertEqual(notice["currencies"], ["CZK", "UAH"])
            # Nothing was converted: the amount is the one that was written.
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-004")
            self.assertEqual(row["numbers"]["list-price"], 3119.0)

    def test_a_project_with_no_recorded_price_says_so_instead_of_inventing_one(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            kept = [
                line for line in content.splitlines()
                if not line.startswith("| MC-") or "dealer.test" not in line
                if not line.startswith("| MC-") or "import.test" not in line
            ]
            inventory.write_text("\n".join(kept) + "\n", encoding="utf-8")
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("no priced row", result.stderr)
            payload = read_payload(project)
            self.assertIn(
                "no-priced-rows", [item["kind"] for item in payload["notices"]]
            )
            self.assertTrue(all(item["price"] is None for item in payload["rows"]))

    def test_column_types_follow_the_shape_of_the_data_not_one_stray_cell(self) -> None:
        # One annotated cell is a gap in one row, not a reason to sort a column
        # of numbers as text.
        brightness = ["250", "300", "350", "400 (typ)", "450", "500", "550",
                      "600", "650", "700", "1000"]
        self.assertEqual(infer_type(brightness), "num")
        # Ten sentences do not become a dropdown because two of them match.
        ports = [f"USB-C x{n}, HDMI 2.1, SD reader" for n in range(10)]
        ports.append(ports[0])
        self.assertEqual(infer_type(ports), "text")
        # A short vocabulary repeated across the set is a category.
        fitment = ["standard"] * 6 + ["optional"] * 3 + ["none"] * 2
        self.assertEqual(infer_type(fitment), "cat")
        # A column nobody could answer stays text rather than pretending.
        self.assertEqual(infer_type([]), "text")
        # Two numbers alone are not a numeric column's worth of evidence.
        self.assertEqual(infer_type(["5", "prose one", "prose two", "prose three"]), "text")
        # A value that opens with an amount is read as that amount even when it
        # carries more than the amount. The cell still shows the whole text, so
        # this is a sort key made explicit, never a value replaced.
        compound = ["2 x USB-C, 1 x HDMI", "4 x USB-C, 2 x HDMI", "1 x USB-C, 1 x HDMI",
                    "3 x USB-C, 1 x HDMI", "2 x USB-C, 2 x HDMI", "4 x USB-C, 1 x HDMI"]
        self.assertEqual(infer_type(compound), "num")
        self.assertEqual(parse_leading_number(compound[0]), (2.0, False))

    def test_a_payload_of_another_schema_is_not_accepted_as_this_table(self) -> None:
        for mutate, label in (
            (lambda payload: payload.__setitem__("schema", "some-other-table-v9"), "wrong"),
            (lambda payload: payload.pop("schema"), "absent"),
            (lambda payload: payload.__setitem__("schema", TABLE_PAYLOAD_SCHEMA + "x"), "near"),
        ):
            with self.subTest(schema=label), tempfile.TemporaryDirectory() as raw:
                project = prepare_project(Path(raw))
                build_table(project)
                edit_payload(project, mutate)
                self.assertIsNone(
                    parse_category_table_payload(
                        table_path(project).read_text(encoding="utf-8")
                    )
                )
                report = category_gate(project)
                self.assertFalse(report["gate_valid"], report)
                self.assertIn("category-profile-user-table-invalid", report["gate_issues"])

    def test_an_absent_optional_section_does_not_move_a_sealed_digest(self) -> None:
        """A phase may gain ownership of a section without rewriting old seals.

        A project that closed E3 before parts existed carries no parts marker.
        If an absent optional section contributed to the projection, that
        project's sealed digest would change under the new package and its
        tamper evidence would be gone.
        """
        from _phase_contract import (
            OPTIONAL_PHASE_SECTIONS,
            document_digest,
            phase_document_projection,
            phase_owned_sections,
        )

        contract = (TEMPLATES / "01 — Decision contract.md").read_text(encoding="utf-8")
        legacy = contract
        # R12: the optional set now also covers shortlist sections, which this
        # decision-contract case has nothing to say about. Strip the ones that
        # live in this document; the rest are checked where they live.
        for marker in sorted(OPTIONAL_PHASE_SECTIONS):
            token = f"<!-- research-purchase:section={marker} -->"
            if token not in legacy:
                continue
            start = legacy.index(token)
            following = legacy.find("<!-- research-purchase:section=", start + len(token))
            legacy = legacy[:start] + legacy[following:]
            self.assertNotIn(marker, legacy)

        for phase in ("E0", "E2", "E3"):
            owned = phase_owned_sections(phase, "decision-contract") or ()
            required = tuple(m for m in owned if m not in OPTIONAL_PHASE_SECTIONS)
            expected = "\n".join(
                _section_for_digest(legacy, marker) for marker in required
            )
            with self.subTest(phase=phase):
                self.assertEqual(
                    phase_document_projection(legacy, phase, "decision-contract"),
                    expected,
                )
        # A section that is present is sealed like any other, so a later removal
        # still moves the digest.
        with_parts = phase_document_projection(contract, "E3", "decision-contract")
        without = phase_document_projection(legacy, "E3", "decision-contract")
        self.assertNotEqual(document_digest(with_parts), document_digest(without))

    def test_a_candidate_the_project_set_aside_opens_as_discarded(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            payload = read_payload(project)
            aside = [item["model_key"] for item in payload["rows"] if item["discarded"]]
            # MC-012 carries the buyer's decision. MC-013 is deprioritised by an
            # agent with no decision behind it and stays in view: research
            # priority controls effort, never what the buyer gets to see.
            self.assertEqual(aside, ["MC-012"])
            self.assertEqual(
                next(r for r in payload["rows"] if r["model_key"] == "MC-012")["discard_basis"],
                ["D-024"],
            )
            deprioritised = next(r for r in payload["rows"] if r["model_key"] == "MC-013")
            self.assertEqual(deprioritised["attributes"]["priority"], "not-prioritized")
            self.assertFalse(deprioritised["discarded"])
            script = behaviour_script(project)
            # The recorded decision seeds the session set; the show/hide control
            # still reveals it, and a session discard is made on top.
            self.assertIn("if(r._recordedDiscard)excl.add(r._i)", script)
            self.assertIn("hidex", script)
            self.assertTrue(category_gate(project)["gate_valid"])

    def test_the_values_of_this_package_own_enumerations_are_relabelled(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            labels = Path(raw) / "uk.json"
            labels.write_text(
                json.dumps(
                    {
                        # Transliterated, like the other localisation fixtures in
                        # this package: the mechanism is what is under test and
                        # the package itself stays English.
                        "value_not-prioritized": "vidkynuto ranishe",
                        "value_target": "doslidzheno",
                        "value_facts-partial": "fakty zibrano chastkovo",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            build_table(project, "--labels", str(labels))
            html = table_path(project).read_text(encoding="utf-8")
            for wording in ("vidkynuto ranishe", "doslidzheno", "fakty zibrano chastkovo"):
                self.assertIn(wording, html)
            script = behaviour_script(project)
            # Only an attribute or a declared vocabulary is relabelled.
            self.assertIn("if(ENUM_ATTR.has(k))", script)
            self.assertIn("const dict=VOCAB[k];", script)
            # A lookup that reaches through Object.prototype renders `toString`
            # as native code in the cell, the tooltip, the dropdown and the sort
            # key. The safe form is the only one allowed to appear.
            self.assertNotIn("dict[v]!==undefined", script)
            self.assertIn("own(dict,v)", script)
            self.assertNotIn("L['value_'+v]||v", script)
            self.assertIn("own(L,'value_'+v)", script)
            # Identity columns are recorded data, not an enumeration.
            self.assertNotIn("ATTR.has(k)&&", script)
            enum_attr = script.split("const ENUM_ATTR=new Set([")[1].split("])")[0]
            for identity in ("brand", "model", "version", "generation"):
                self.assertNotIn(f"'{identity}'", enum_attr)
            for enumerated in ("priority", "eligibility", "review_state"):
                self.assertIn(f"'{enumerated}'", enum_attr)
            # Identity columns are not a vocabulary and are never relabelled.

            # The canonical values stay in the payload for the gate to check.
            payload = read_payload(project)
            aside = next(item for item in payload["rows"] if item["model_key"] == "MC-012")
            self.assertEqual(aside["attributes"]["priority"], "not-prioritized")
            self.assertTrue(category_gate(project)["gate_valid"])

    def test_a_field_may_declare_parts_and_each_part_becomes_its_own_column(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            summary = build_table(project)
            self.assertEqual(
                summary["field_parts"],
                {"waterproofing": ["tent", "floor", "seams"], "street-price": ["amount"]},
            )
            payload = read_payload(project)
            # One sentence became three comparable columns with three types.
            self.assertEqual(column(payload, "waterproofing::tent")["type"], "num")
            self.assertEqual(column(payload, "waterproofing::floor")["type"], "num")
            self.assertEqual(column(payload, "waterproofing::seams")["type"], "cat")
            self.assertTrue(column(payload, "waterproofing::tent")["bands"])
            self.assertEqual(
                column(payload, "waterproofing::tent")["label"],
                "Water resistance — Flysheet",
            )
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-002")
            self.assertEqual(row["numbers"]["waterproofing::tent"], 3500.0)
            self.assertEqual(row["numbers"]["waterproofing::floor"], 9000.0)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["required_fact_rows"], 132)

    def test_every_part_carries_its_own_evidence_and_is_covered_on_its_own(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(
                Path(raw), with_parts=True, omit_part=("MC-004", "waterproofing", "floor")
            )
            build_table(project)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-missing", report["gate_issues"])
            self.assertIn(
                {"model_key": "MC-004", "field_id": "waterproofing", "part_id": "floor"},
                report["gate_details"]["missing_facts"],
            )
            # Its neighbours in the same sentence are unaffected.
            self.assertNotIn(
                {"model_key": "MC-004", "field_id": "waterproofing", "part_id": "tent"},
                report["gate_details"]["missing_facts"],
            )

    def test_a_part_shown_against_canonical_evidence_cannot_drift(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            build_table(project)

            def retouch(payload: dict) -> None:
                row = next(r for r in payload["rows"] if r["model_key"] == "MC-001")
                fact = next(
                    f for f in row["facts"]
                    if f["field_id"] == "waterproofing" and f["part_id"] == "floor"
                )
                fact["value"] = "12000"

            edit_payload(project, retouch)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-user-table-value-divergent", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-001",
                    "field_id": "waterproofing",
                    "part_id": "floor",
                    "attribute": "value",
                    "canonical": "9000",
                    "shown": "12000",
                },
                report["gate_details"]["table_value_conflicts"],
            )

    def test_a_part_cannot_overstate_the_evidence_of_its_own_row(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            weakened = content.replace(
                "| MC-002 | waterproofing | seams | yes | fitment | verified-primary",
                "| MC-002 | waterproofing | seams | yes | fitment | anecdotal",
            )
            self.assertNotEqual(weakened, content)
            facts.write_text(weakened, encoding="utf-8")
            build_table(project)
            self.assertTrue(category_gate(project)["gate_valid"])

            def overstate(payload: dict) -> None:
                row = next(r for r in payload["rows"] if r["model_key"] == "MC-002")
                fact = next(
                    f for f in row["facts"]
                    if f["field_id"] == "waterproofing" and f["part_id"] == "seams"
                )
                fact["status"] = "verified-primary"

            edit_payload(project, overstate)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("user-projection-overstates-evidence", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-002",
                    "field_id": "waterproofing",
                    "part_id": "seams",
                    "canonical_status": "anecdotal",
                    "projected_status": "verified-primary",
                    "shown_in": "table",
                },
                report["gate_details"]["projection_conflicts"],
            )

    def test_a_markdown_projection_of_a_parted_field_is_still_checked(self) -> None:
        """A field that adopts parts must not fall out of Markdown checking.

        A Markdown line names a field and cannot name a part. Compared against
        nothing, a stale line could claim any evidence it liked beside a correct
        table. It is compared against the weakest part it summarises.
        """
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(
                Path(raw),
                with_parts=True,
                markdown_projections=True,
                projection_statuses={("MC-002", "waterproofing"): "verified-primary"},
            )
            facts = managed_note(project, "facts")
            facts.write_text(
                facts.read_text(encoding="utf-8").replace(
                    "| MC-002 | waterproofing | seams | yes | fitment | verified-primary",
                    "| MC-002 | waterproofing | seams | yes | fitment | anecdotal",
                ),
                encoding="utf-8",
            )
            build_table(project)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("user-projection-overstates-evidence", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "MC-002",
                    "field_id": "waterproofing",
                    "canonical_status": "anecdotal",
                    "projected_status": "verified-primary",
                    "shown_in": "markdown",
                },
                report["gate_details"]["projection_conflicts"],
            )

        with tempfile.TemporaryDirectory() as raw:
            # Truthful about the weakest part, so nothing to report.
            project = prepare_project(
                Path(raw), with_parts=True, markdown_projections=True
            )
            build_table(project)
            self.assertTrue(category_gate(project)["gate_valid"])

    def test_a_parted_field_records_parts_instead_of_a_plain_value(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            facts.write_text(
                content.replace(
                    "| MC-001 | seat-height | 795 | mm | verified-primary",
                    "| MC-001 | waterproofing | 3000/9000 taped | spec | verified-primary "
                    "| https://example.test/alfa/mc-001 | 2026-08-15 |\n"
                    "| MC-001 | seat-height | 795 | mm | verified-primary",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-parted-field-plain-row", report["gate_issues"])
            self.assertIn(
                {"model_key": "MC-001", "field_id": "waterproofing"},
                report["gate_details"]["plain_rows_for_parted_fields"],
            )

    def test_money_keeps_its_currency_and_is_never_converted_by_the_generator(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = read_payload(project)
            money = column(payload, "street-price::amount")
            self.assertEqual(money["declared"], "money")
            self.assertEqual(money["currencies"], ["EUR", "UAH"])
            # Ten models recorded a price; nine are comparable, one is a
            # foreign quote with no conversion. MC-011 recorded none at all and
            # is not counted here at all — an unknown is not an unreadable value.
            self.assertEqual((money["parsed"], money["unparsed"]), (9, 1))
            # One of the nine ranked amounts is ranked on a derived figure.
            self.assertEqual(money["derived"], 1)
            # What the source said is what the canonical row holds: 6900 EUR
            # stays 6900 EUR, and the hryvnia figure is arithmetic beside it.
            quoted = cell(payload, "MC-003", "street-price", part_id="amount")
            self.assertEqual((quoted["value"], quoted["unit"]), ("6900", "EUR"))
            converted = next(r for r in payload["rows"] if r["model_key"] == "MC-003")
            self.assertEqual(converted["numbers"]["street-price::amount"], 329000.0)
            # A foreign amount with no recorded conversion is not ranked at all.
            foreign_quote = cell(payload, "MC-009", "street-price", part_id="amount")
            self.assertEqual((foreign_quote["value"], foreign_quote["unit"]), ("12600", "EUR"))
            foreign = next(r for r in payload["rows"] if r["model_key"] == "MC-009")
            self.assertNotIn("street-price::amount", foreign["numbers"])
            self.assertIn("are in the comparison currency", result.stderr)
            # A recorded conversion keeps its rate and where the rate came from.
            self.assertEqual(
                payload["conversions"],
                [
                    {
                        "model_key": "MC-003",
                        "field_id": "street-price",
                        "part_id": "amount",
                        "value": "329000",
                        "unit": "UAH",
                        "rate": "47.7",
                        "rate_source": "national bank table 2026-08-01",
                        "checked": "2026-08-15",
                    }
                ],
            )
            # The buyer sees both numbers and which one is derived.
            script = behaviour_script(project)
            self.assertIn('class="derived"', script)
            self.assertIn("L.recorded_as", script)
            self.assertIn("L.at_rate", script)

    def test_a_declared_vocabulary_is_the_only_value_given_other_words(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            build_table(project)
            payload = read_payload(project)
            self.assertEqual(
                column(payload, "waterproofing::seams")["vocabulary"],
                {"yes": "taped", "no": "not taped"},
            )
            self.assertEqual(
                column(payload, "transmission")["vocabulary"],
                {"manual": "manual gearbox", "automatic": "automatic gearbox"},
            )
            # A free-text column is never given a vocabulary, so nothing there
            # can be rewritten.
            self.assertEqual(column(payload, "frame")["vocabulary"], {})
            # The canonical value is what the payload carries; the label is beside it.
            self.assertEqual(
                cell(payload, "MC-001", "waterproofing", part_id="seams")["value"], "yes"
            )
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["vocabulary_entries"], 4)

    def test_a_project_with_only_plain_values_is_untouched_by_parts(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            build_table(project)
            payload = read_payload(project)
            self.assertEqual([item["parts"] for item in payload["fields"]], [[]] * 10)
            self.assertTrue(
                all(item["part_id"] == "" for item in payload["fact_columns"])
            )
            for row in payload["rows"]:
                for fact in row["facts"]:
                    self.assertEqual(fact["part_id"], "")
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["field_parts"], {})
            self.assertEqual(report["gate_details"]["required_fact_rows"], 110)

    def test_a_project_adopts_parts_one_field_at_a_time(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            # Only the first field converted; the other nine keep plain values.
            fields = list(MOTORCYCLE_FIELDS)
            fields[0] = ("waterproofing", "Water resistance", "spec", "parts")
            project = prepare_project(Path(raw), fields=fields, with_parts=True)
            build_table(project)
            payload = read_payload(project)
            keys = [item["key"] for item in payload["fact_columns"]]
            self.assertIn("waterproofing::tent", keys)
            self.assertIn("seat-height", keys)
            self.assertNotIn("street-price::amount", keys)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(
                report["gate_details"]["field_parts"],
                {"waterproofing": ["tent", "floor", "seams"]},
            )

    def _contract(self, project: Path) -> Path:
        return managed_note(project, "decision-contract")

    def test_every_declaration_guard_rejects_the_row_it_names(self) -> None:
        """Each guard on the four new sections, exercised on its own."""
        cases = [
            (
                "category-fact-parts",
                "| waterproofing | tent | Flysheet | mm | colour |",
                "category-profile-part-row-invalid",
            ),
            (
                "category-fact-parts",
                "| no-such-field | tent | Flysheet | mm | number |",
                "category-profile-part-row-invalid",
            ),
            (
                "category-fact-vocabulary",
                "| waterproofing | tent | 3000 |  |",
                "category-profile-vocabulary-row-invalid",
            ),
            (
                "category-fact-vocabulary",
                "| waterproofing | no-such-part | yes | taped |",
                "category-profile-vocabulary-row-invalid",
            ),
        ]
        for marker, row, issue in cases:
            with self.subTest(row=row), tempfile.TemporaryDirectory() as raw:
                project = prepare_project(Path(raw), with_parts=True)
                note = self._contract(project)
                content = note.read_text(encoding="utf-8")
                token = f"<!-- research-purchase:section={marker} -->"
                start = content.index(token)
                end = content.index("\n\n", content.index("|---", start))
                note.write_text(content[:end] + "\n" + row + content[end:], encoding="utf-8")
                report = category_gate(project)
                self.assertFalse(report["gate_valid"], report)
                self.assertIn(issue, report["gate_issues"])

    def test_a_part_value_row_is_rejected_when_its_part_was_never_declared(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            facts.write_text(
                content.replace(
                    "| MC-001 | waterproofing | tent |",
                    "| MC-001 | waterproofing | undeclared |", 1,
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-part-row-invalid", report["gate_issues"])
            # And the part it displaced is now an uncovered gap, not a silent one.
            self.assertIn("category-profile-fact-missing", report["gate_issues"])

    def test_a_money_part_must_record_the_currency_of_its_amount(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            blanked = content.replace(
                "| MC-002 | street-price | amount | 410000 | UAH |",
                "| MC-002 | street-price | amount | 410000 |  |",
            )
            self.assertNotEqual(blanked, content)
            facts.write_text(blanked, encoding="utf-8")
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-part-row-invalid", report["gate_issues"])

    def test_an_amount_with_no_currency_is_never_ranked_as_the_buyer_currency(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            facts.write_text(
                facts.read_text(encoding="utf-8").replace(
                    "| MC-002 | street-price | amount | 410000 | UAH |",
                    "| MC-002 | street-price | amount | 410000 |  |",
                ),
                encoding="utf-8",
            )
            build_table(project)
            payload = read_payload(project)
            row = next(item for item in payload["rows"] if item["model_key"] == "MC-002")
            self.assertNotIn("street-price::amount", row["numbers"])

    def test_a_conversion_must_produce_the_comparison_currency(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            # A conversion produces the currency everything is ranked in. One
            # that lands anywhere else cannot make its amount comparable, and
            # would put a figure in the buyer's price column on no scale.
            facts.write_text(
                content.replace(
                    "| MC-003 | street-price | amount | 329000 | UAH | 47.7 ",
                    "| MC-003 | street-price | amount | 8100 | USD | 47.7 ",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-conversion-row-invalid", report["gate_issues"])

    def test_a_money_column_holding_two_currencies_says_so_on_the_parts_path(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            contract = self._contract(project)
            # Strip the comparison currency: without it a money column that holds
            # two currencies must still refuse to rank them, and say why.
            contract.write_text(
                contract.read_text(encoding="utf-8").replace(
                    "- Comparison currency; conversion-rate source and date: UAH, "
                    "national bank 2026-08-01",
                    "- Comparison currency; conversion-rate source and date:",
                ),
                encoding="utf-8",
            )
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("EUR, UAH", result.stderr)
            payload = read_payload(project)
            money = column(payload, "street-price::amount")
            self.assertEqual(money["parsed"], 0)
            self.assertIn("mixed-currency", [item["kind"] for item in payload["notices"]])
            self.assertTrue(all("street-price::amount" not in r["numbers"] for r in payload["rows"]))

    def test_a_recorded_value_outside_its_agreed_vocabulary_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            facts.write_text(
                facts.read_text(encoding="utf-8").replace(
                    "| MC-004 | waterproofing | seams | no | fitment |",
                    "| MC-004 | waterproofing | seams | non | fitment |",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn(
                "category-profile-vocabulary-value-unlabelled", report["gate_issues"]
            )
            self.assertIn(
                {
                    "model_key": "MC-004",
                    "field_id": "waterproofing",
                    "part_id": "seams",
                    "value": "non",
                },
                report["gate_details"]["unlabelled_vocabulary_values"],
            )

    def test_a_field_id_may_not_collide_with_a_part_column_key(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            fields = list(parted_fields())
            # Same shape as the field it displaces, so only the id is at issue.
            fields[1] = ("waterproofing::tent", "Colliding field", "mm", "num")
            NUMERIC_VALUES["waterproofing::tent"] = NUMERIC_VALUES["seat-height"]
            project = prepare_project(Path(raw), fields=fields, with_parts=True)
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-field-row-invalid", report["gate_issues"])
            result = run_script(
                "build_category_table.py", "--project", str(project),
                "--output", TABLE_NAME, "--force",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("may not contain", json_output(result)["error"])
            NUMERIC_VALUES.pop("waterproofing::tent")

    def test_a_part_id_may_not_carry_the_column_key_joiner(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            contract = self._contract(project)
            contract.write_text(
                contract.read_text(encoding="utf-8").replace(
                    "| waterproofing | tent | Flysheet | mm | number |",
                    "| waterproofing | ten::t | Flysheet | mm | number |",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-part-row-invalid", report["gate_issues"])

    def test_a_conversion_from_the_currency_it_converts_to_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            # UAH to UAH is not a conversion; a rate recorded for it asserts a
            # derivation the row does not have. MC-001's amount is already in
            # the comparison currency, so a conversion on it converts nothing.
            facts.write_text(
                content.replace(
                    "| MC-003 | street-price | amount | 329000 | UAH | 47.7 ",
                    "| MC-001 | street-price | amount | 185000 | UAH | 47.7 ",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-conversion-row-invalid", report["gate_issues"])

    def test_a_part_of_any_declared_type_can_say_nothing_was_recorded(self) -> None:
        """Unknown and absent are different things, for every part type.

        This distinction is load-bearing across the package: a value nobody
        published must be recordable as unknown, with its bounded search, and
        must count as covered. Money is the type where it nearly went missing,
        because an amount must state its currency and there is no currency for
        a price that does not exist.
        """
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            build_table(project)
            report = category_gate(project)
            self.assertTrue(report["gate_valid"], report)
            # A money part (no currency), a number part and a flag part, all
            # explicitly unknown on the same model, all counted as covered.
            self.assertEqual(report["gate_details"]["missing_facts"], [])
            self.assertEqual(
                report["gate_details"]["required_fact_rows"],
                report["gate_details"]["recorded_fact_rows"],
            )
            payload = read_payload(project)
            for field_id, part_id, declared in (
                ("street-price", "amount", "money"),
                ("waterproofing", "floor", "number"),
                ("waterproofing", "seams", "flag"),
            ):
                with self.subTest(part=part_id):
                    recorded = cell(payload, "MC-011", field_id, part_id=part_id)
                    self.assertEqual(recorded["status"], "unknown")
                    self.assertEqual(recorded["unit"], "")
                    self.assertTrue(recorded["source"])
                    self.assertTrue(recorded["checked"])
                    self.assertEqual(
                        column(payload, f"{field_id}::{part_id}")["declared"], declared
                    )
            # An unknown is not ranked and not counted as an unreadable value.
            thin = next(r for r in payload["rows"] if r["model_key"] == "MC-011")
            self.assertNotIn("street-price::amount", thin["numbers"])
            self.assertNotIn("waterproofing::floor", thin["numbers"])

    def test_an_unknown_enum_part_is_not_read_as_wording_outside_its_vocabulary(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            build_table(project)
            report = category_gate(project)
            # `seams` has a vocabulary of yes/no. MC-011 records neither,
            # because nothing was established — which is not the same as a
            # value the vocabulary forgot to name.
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["unlabelled_vocabulary_values"], [])

    def test_an_amount_still_has_to_state_its_currency(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            blanked = content.replace(
                "| MC-002 | street-price | amount | 410000 | UAH |",
                "| MC-002 | street-price | amount | 410000 |  |",
            )
            self.assertNotEqual(blanked, content)
            facts.write_text(blanked, encoding="utf-8")
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-part-row-invalid", report["gate_issues"])

    def test_unknown_is_not_a_way_to_record_a_figure_without_a_currency(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            # Saying "unknown" while writing a number is not saying unknown; it
            # is a currencyless amount with the guard talked around.
            smuggled = content.replace(
                "| MC-011 | street-price | amount | not established |  | unknown ",
                "| MC-011 | street-price | amount | 410000 |  | unknown ",
            )
            self.assertNotEqual(smuggled, content)
            facts.write_text(smuggled, encoding="utf-8")
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-fact-part-row-invalid", report["gate_issues"])

    def test_one_amount_may_not_carry_two_conversions(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            row = ("| MC-003 | street-price | amount | 329000 | UAH | 47.7 "
                   "| national bank table 2026-08-01 | 2026-08-15 |")
            self.assertIn(row, content)
            # Two rates for one amount is two answers to one question, and the
            # table would rank whichever happened to be read first.
            second = ("| MC-003 | street-price | amount | 351000 | UAH | 50.9 "
                      "| a dealer's own rate | 2026-08-15 |")
            facts.write_text(content.replace(row, row + "\n" + second, 1), encoding="utf-8")
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn("category-profile-conversion-row-invalid", report["gate_issues"])

    def test_a_money_part_requires_the_project_to_name_a_comparison_currency(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            contract = self._contract(project)
            contract.write_text(
                contract.read_text(encoding="utf-8").replace(
                    "- Comparison currency; conversion-rate source and date: UAH, "
                    "national bank 2026-08-01",
                    "- Comparison currency; conversion-rate source and date:",
                ),
                encoding="utf-8",
            )
            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn(
                "category-profile-comparison-currency-missing", report["gate_issues"]
            )
        with tempfile.TemporaryDirectory() as raw:
            # A project with no money part is unaffected.
            project = prepare_project(Path(raw))
            contract = self._contract(project)
            contract.write_text(
                contract.read_text(encoding="utf-8").replace(
                    "- Comparison currency; conversion-rate source and date: UAH, "
                    "national bank 2026-08-01",
                    "- Comparison currency; conversion-rate source and date:",
                ),
                encoding="utf-8",
            )
            build_table(project)
            self.assertTrue(category_gate(project)["gate_valid"])

    def test_the_data_percentage_counts_the_cells_a_model_can_have(self) -> None:
        for parts, expected_columns in ((False, 10), (True, 12)):
            with self.subTest(parts=parts), tempfile.TemporaryDirectory() as raw:
                project = prepare_project(Path(raw), with_parts=parts)
                build_table(project)
                payload = read_payload(project)
                self.assertEqual(len(payload["fact_columns"]), expected_columns)
                for row in payload["rows"]:
                    self.assertLessEqual(row["known_percent"], 100)
                targets = [
                    row for row in payload["rows"]
                    if row["attributes"]["priority"] == "target"
                ]
                self.assertTrue(targets)
                complete = [row for row in targets if row["model_key"] != "MC-011"]
                self.assertTrue(all(row["known_percent"] == 100 for row in complete))
                if parts:
                    # MC-011 recorded nothing for three of its twelve cells.
                    # They are covered — the gate is satisfied — but they are
                    # not data, so the buyer's percentage does not claim them.
                    thin = next(row for row in targets if row["model_key"] == "MC-011")
                    self.assertEqual(thin["known_percent"], 75)

    def test_a_recorded_amount_that_cannot_be_ranked_is_not_called_missing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            build_table(project)
            script = behaviour_script(project)
            # The analytics panel separates "nothing was recorded" from
            # "recorded, but not comparable with the rest of the column".
            self.assertIn("recorded_not_ranked", script)
            self.assertIn("const notRanked=", script)
            self.assertIn("const noValue=", script)
            self.assertIn("data-u=", script)
            self.assertIn("if(f.unranked)", script)

    def test_an_existing_table_is_replaced_only_on_request(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw))
            first = run_script(
                "build_category_table.py", "--project", str(project), "--output", TABLE_NAME
            )
            self.assertEqual(first.returncode, 0)
            second = run_script(
                "build_category_table.py", "--project", str(project), "--output", TABLE_NAME
            )
            self.assertEqual(second.returncode, 2)
            self.assertIn("--force", json_output(second)["error"])


if __name__ == "__main__":
    unittest.main()
