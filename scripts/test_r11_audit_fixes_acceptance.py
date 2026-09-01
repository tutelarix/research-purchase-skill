#!/usr/bin/env python3
"""Acceptance invariants for fix round R1.1 -- the audit findings F1-F7 and the
owner's decisions D1-D3 of 2026-08-20.

Each test here is one thing the auditor broke in the R1 package, written so it
fails on that package and passes on this one.  The order follows the audit note:

- F1 the mention dedup was generation-blind, so a lead was promoted beside its
  own enumerated twin;
- F2 the `MEN-` provenance the whole lead/finding distinction rests on was
  forgeable from both ends;
- F3 R1-3 had no enforcement path for any project written before it;
- F4 the recall number counted leads as enumeration;
- F5 adding three retail types quietly weakened the different-type rule;
- F6 the ladder was documented and not enforced;
- F7 the `International market set` row was decorative.

The decisions: D1 makes the market code optional for projects sealed before R1,
D2 withdraws the freeze-gate exemption for leads, and D3 keeps a suspected line
title in the candidate list with a flag instead of removing it.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _census_contract import validate_schema_four_census_contract
from _census_corrections import line_name_match
from _coverage_rules import (
    _validate_brand_inventory_freeze, _validate_schema_two_model_coverage,
)
from _phase_contract import validate_phase_gate
from _route_report import validate_route_payload
from test_census_corrections_acceptance import route_report
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, json_output, managed_note, run_script,
)
from test_r1_enumeration_completeness_acceptance import mention


SURFACE_HEADER = (
    "| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |\n"
    "|---|---|---|---|---|---|---|---|\n"
)
BRAND_HEADER = (
    "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | "
    "Models ours | Models catalogue | Catalogue source | Catalogue checked | "
    "Relevant models / note |\n|---|---|---|---|---|---:|---:|---|---|---|\n"
)
LEGACY_BRAND_HEADER = (
    "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | "
    "Relevant models / note |\n|---|---|---|---|---|---|\n"
)
MODEL_HEADER = (
    "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | "
    "Hard results | Boundary evidence | Source | Checked | Note |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|\n"
)
CATALOGUE_HEADER = (
    "| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | "
    "Access reason | Alternative scope |\n|---|---|---|---|---|---|---|---|---|---|\n"
)
DEPTH_HEADER = (
    "| Catalogue ID | Pagination trace | Last page reached | Second surface ID | "
    "Gap basis ID | Reason |\n|---|---|---|---|---|---|\n"
)
DEFAULT_SURFACES = (
    ("S-01", "marketplace", "UA", "local", "accessible"),
    ("S-02", "independent-test-index", "DE", "non-local", "accessible"),
    ("S-03", "manufacturer-directory", "PL", "non-local", "accessible"),
)
LADDER = (
    ("S-01", "marketplace", "UA", "accessible"),
    ("S-02", "distributor", "UA", "accessible"),
    ("S-03", "retailer", "UA", "accessible"),
    ("S-04", "retailer-brand-facet", "UA", "accessible"),
)


def surface_table(rows: tuple[tuple[str, str, str, str, str], ...]) -> str:
    return SURFACE_HEADER + "".join(
        f"| {surface_id} | {surface_type} | https://surface.test | {market} | {locality} | "
        f"2026-08-13 | {access} | 1 |\n"
        for surface_id, surface_type, market, locality, access in rows
    )


def brand_freeze_inventory(
    brand_row: str, *, surfaces: tuple[tuple[str, str, str, str, str], ...] = DEFAULT_SURFACES,
    legacy: bool = False, extra: str = "", checked: int = 1,
) -> str:
    """The smallest inventory the brand half of the E2 freeze gate reads."""
    return (
        "<!-- research-purchase:section=enumeration-surfaces -->\n\n"
        + surface_table(surfaces)
        + "\n<!-- research-purchase:section=brand-coverage -->\n\n"
        f"- Enumerated total: 1\n- Checked total: {checked}\n- Unchecked: 0\n"
        "- Channel unavailable: 0\n- Catalogue not enumerated: 0\n"
        f"- Coverage fraction: {checked}/1\n- Freeze gaps basis ID: D-001\n\n"
        + (LEGACY_BRAND_HEADER if legacy else BRAND_HEADER)
        + brand_row + "\n"
        + extra
    )


def e1_files(
    *, market: str | None = "UA", international: str | None = "US, UK, DE, IT, PL",
    surfaces: tuple[tuple[str, str, str, str], ...] = LADDER,
) -> dict[str, str]:
    """The two documents the E1 gate reads.  `market=None` writes no row at all."""
    contract = (
        "<!-- research-purchase:id=decision-contract -->\n"
        "<!-- research-purchase:section=coverage-contract -->\n\n"
        "| Field | Value |\n|---|---|\n| Market | prose the buyer wrote |\n"
        + ("" if market is None else f"| Buyer market code | {market} |\n")
        + ("" if international is None else f"| International market set | {international} |\n")
    )
    inventory = (
        "<!-- research-purchase:id=inventory -->\n"
        "<!-- research-purchase:section=enumeration-surfaces -->\n\n"
        + surface_table(tuple(
            (surface_id, surface_type, surface_market, "local", access)
            for surface_id, surface_type, surface_market, access in surfaces
        ))
        + "\n<!-- research-purchase:section=brand-coverage -->\n\n"
        + LEGACY_BRAND_HEADER
        + "| Trimm | S-01 | unchecked |  |  |  |\n"
    )
    return {"01 — Decision contract.md": contract, "12 — Canonical inventory.md": inventory}


def marketplace_report(
    route: str, models: list[tuple[str, str, str]], brands: list[str]
) -> dict[str, Any]:
    """A route report whose one surface is a marketplace, not a maker catalogue."""
    payload = route_report(route, models, brands)
    payload["surfaces"][0]["surface_type"] = "marketplace"
    return payload


def merge_reports(test: unittest.TestCase, root: Path, payloads: list[dict[str, Any]]):
    project = root / "project"
    created = run_script(
        "init_project.py", "--path", str(project), "--name", "R11",
        "--category", "tents", "--user-language", "en", "--profile", "quick",
        "--agent-mode", "single-pass", "--schema-version", "4",
    )
    test.assertEqual(created.returncode, 0, created.stderr)
    bind_legacy_merge_fixture(project)
    arguments: list[str] = []
    for index, payload in enumerate(payloads, 1):
        path = root / f"route-{index}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        arguments.extend(["--report", str(path)])
    merged = run_script("merge_route_reports.py", "--project", str(project), *arguments)
    test.assertEqual(merged.returncode, 0, merged.stderr)
    return project, json_output(merged)


def model_rows_of(project: Path) -> list[list[str]]:
    from _coverage_rules import parse_markdown_table_with_header_after_marker

    content = managed_note(project, "inventory").read_text(encoding="utf-8")
    _header, rows = parse_markdown_table_with_header_after_marker(content, "model-coverage")
    return rows


EMPTY_MARKERS = (
    "category-boundary", "census-facet-plan", "capacity-bands", "census-search-log",
    "execution-metrics", "catalogue-shortfall-waivers",
    "target-band-coverage", "canonical-producer", "route-brand-findings",
    "route-report-gaps", "route-report-conflicts", "route-reconciliation",
    "unnamed-segments", "candidate-inventory", "candidate-provenance",
    "reference-regression-choice", "reference-regression-source",
    "reference-regression-results", "reference-regression-misses",
)
RUN_HEADER = (
    "| Route | Brief | Lanes | Surfaces | Brands | Models | Pages/partitions | Duplicates | "
    "Elapsed minutes | Token usage | Stop reason | Unnamed volume | Input digest | "
    "Mentions recorded | Mentions promoted |\n"
    "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|---:|---:|\n"
)
DEFAULT_CATALOGUE = (
    "| CAT-A | Pinguin | UA | manufacturer | https://pinguin.test/tents | 2026-08-13 | "
    "accessible | not-published | none | local |"
)


def census_document(
    *, catalogues: list[str] | None = None, models: list[str] | None = None,
    runs: list[str] | None = None, depth: list[str] | None = None,
) -> str:
    """A schema-4 census skeleton carrying only the tables a test needs."""
    catalogues = [DEFAULT_CATALOGUE] if catalogues is None else catalogues
    models = models or []
    runs = runs or []
    depth = depth or []
    body = "".join(f"<!-- research-purchase:section={marker} -->\n" for marker in EMPTY_MARKERS)
    body += (
        "\n<!-- research-purchase:section=catalogue-depth-evidence -->\n\n"
        + DEPTH_HEADER + "".join(row + "\n" for row in depth)
    )
    body += (
        "\n<!-- research-purchase:section=model-catalogue-surfaces -->\n\n"
        + CATALOGUE_HEADER + "".join(row + "\n" for row in catalogues)
    )
    body += (
        "\n<!-- research-purchase:section=model-coverage -->\n\n"
        + MODEL_HEADER + "".join(row + "\n" for row in models)
    )
    if runs:
        body = body.replace(
            "<!-- research-purchase:section=route-brand-findings -->\n",
            "\n<!-- research-purchase:section=route-report-runs -->\n\n"
            + RUN_HEADER + "".join(row + "\n" for row in runs)
            + "\n<!-- research-purchase:section=route-brand-findings -->\n",
            1,
        )
    else:
        body = body.replace(
            "<!-- research-purchase:section=route-brand-findings -->\n",
            "<!-- research-purchase:section=route-report-runs -->\n"
            "<!-- research-purchase:section=route-brand-findings -->\n",
            1,
        )
    return body


class R11AuditFixes(unittest.TestCase):
    maxDiff = None

    # ------------------------- F1: dedup and generation -------------------------

    def test_f1_a_mention_matching_an_enumerated_row_with_a_generation_is_dropped(self) -> None:
        """`Tramp Grot 3` was promoted beside the `Grot 3 | Alu` row it names."""
        payload = route_report("A", [("Tramp", "Grot 3", "Alu")], ["Tramp"])
        payload["mentioned_models"] = [mention(brand="Tramp", model_text="Tramp Grot 3")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(report["mentioned_models_promoted"], 0)
        self.assertEqual(report["mentioned_models_dropped_as_already_enumerated"], 1)
        self.assertEqual([row[1] for row in rows], ["Grot 3"])

    def test_f1_a_mention_that_writes_the_generation_into_the_name_is_dropped(self) -> None:
        """A source prints one string: `Pinguin Campus 4 Duralu`."""
        payload = route_report("A", [("Pinguin", "Campus 4", "Duralu")], ["Pinguin"])
        payload["mentioned_models"] = [mention(model_text="Pinguin Campus 4 Duralu")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(report["mentioned_models_promoted"], 0)
        self.assertEqual(report["mentioned_models_dropped_as_already_enumerated"], 1)
        self.assertEqual(len(rows), 1, rows)

    def test_f1_a_mention_of_a_model_no_route_enumerated_is_still_promoted(self) -> None:
        """The dedup must not swallow the lead the mechanism exists for."""
        payload = route_report("A", [("Pinguin", "Storm 4", "Duralu")], ["Pinguin"])
        payload["mentioned_models"] = [mention(model_text="Pinguin Campus 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(report["mentioned_models_promoted"], 1)
        self.assertEqual(sorted(row[1] for row in rows), ["Campus 4", "Storm 4"])

    # ------------------------- F2: the lead namespace ---------------------------

    def test_f2_a_route_may_not_declare_a_surface_in_the_lead_namespace(self) -> None:
        """`catalogue_id: MEN-A` would reclassify every model on it as a lead."""
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["surfaces"][0]["catalogue_id"] = "MEN-A"
        payload["models"][0]["catalogue_id"] = "MEN-A"
        report = validate_route_payload(payload)
        self.assertIn("route-report-surface-catalogue-id-reserved", report["issues"])
        self.assertFalse(report["valid"])

    def test_f2_a_census_catalogue_surface_may_not_use_the_lead_namespace(self) -> None:
        content = census_document(
            catalogues=["| MEN-A | Pinguin | UA | manufacturer | https://pinguin.test | 2026-08-13 | accessible | not-published | none | local |"],
            models=["| Pinguin | Storm 4 |  | MEN-A | inside | in-class-candidate | target |  |  | https://pinguin.test | 2026-08-13 |  |"],
        )
        issues = validate_schema_four_census_contract(content, "")["issues"]
        self.assertIn("model-catalogue-id-reserved", issues)

    def test_f2_a_lead_naming_a_route_that_never_ran_is_refused(self) -> None:
        """`MEN-FOO-999` bought exemption from `model-catalogue-reference-invalid`."""
        content = census_document(
            models=["| Pinguin | Campus 4 |  | MEN-FOO-999 | boundary-unclear | unchecked | unknown |  |  | https://guide.test | 2026-08-14 | Mentioned, not enumerated |"],
            runs=["| A | BRIEF-1 | catalog | 1 | 1 | 1 | 1 | 0 | 1 | not-available | terminal | none-found | " + "0" * 64 + " | 0 | 0 |"],
        )
        self.assertIn(
            "mentioned-model-route-unknown",
            validate_schema_four_census_contract(content, "")["issues"],
        )
        self.assertIn(
            "mentioned-model-route-unknown",
            _validate_schema_two_model_coverage(content, schema_version=4)["issues"],
        )

    def test_f2_a_lead_naming_a_route_in_the_merge_set_is_accepted(self) -> None:
        content = census_document(
            models=["| Pinguin | Campus 4 |  | MEN-A | boundary-unclear | unchecked | unknown |  |  | https://guide.test | 2026-08-14 | Mentioned, not enumerated |"],
            runs=["| A | BRIEF-1 | catalog | 1 | 1 | 1 | 1 | 0 | 1 | not-available | terminal | none-found | " + "0" * 64 + " | 0 | 0 |"],
        )
        for issues in (
            validate_schema_four_census_contract(content, "")["issues"],
            _validate_schema_two_model_coverage(content, schema_version=4)["issues"],
        ):
            self.assertNotIn("mentioned-model-route-unknown", issues)

    # ------------------------- F3: R1-3 has teeth -------------------------------

    def test_f3_a_pre_r1_brand_table_cannot_claim_relevant_models_found(self) -> None:
        """Eighty-four brands passed as `valid: True` on a six-column table."""
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Trimm | S-01 | relevant-models-found | maker page | 2026-08-13 |  |",
            legacy=True,
        ))
        self.assertIn("relevant-models-found-without-catalogue-enumeration", report["issues"])
        self.assertFalse(report["valid"])
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(completeness["claim_without_catalogue_enumeration"], ["Trimm"])

    def test_f3_no_models_in_class_is_held_to_the_same_catalogue_evidence(self) -> None:
        """The strongest absence claim a brand row can make was not covered at all."""
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Trimm | S-01 | no-models-in-class | maker page | 2026-08-13 |  |  |  |  | none in class |",
        ))
        self.assertIn("no-models-in-class-without-catalogue-enumeration", report["issues"])

    def test_f3_no_models_in_class_with_the_catalogue_walked_is_accepted(self) -> None:
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Trimm | S-01 | no-models-in-class | maker page | 2026-08-13 | 0 | 9 | "
            "https://trimm.test/tents | 2026-08-13 | none in the requested class |",
        ))
        self.assertNotIn("no-models-in-class-without-catalogue-enumeration", report["issues"])

    def test_f3_not_published_without_depth_evidence_is_refused(self) -> None:
        """`not-published` passed with no denominator and no proof of the walk."""
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Robens | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 | not-published | "
            "https://robens.test/tents | 2026-08-13 |  |",
        ))
        self.assertIn("catalogue-count-not-published-without-depth-evidence", report["issues"])
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(
            completeness["count_not_published_without_depth_evidence"], ["Robens"]
        )

    def test_f3_not_published_with_recorded_depth_evidence_is_accepted(self) -> None:
        evidence = (
            "\n<!-- research-purchase:section=model-catalogue-surfaces -->\n\n"
            + CATALOGUE_HEADER
            + "| CAT-R | Robens | UA | manufacturer | https://robens.test/tents | 2026-08-13 | "
              "accessible | not-published | none | local |\n"
            "\n<!-- research-purchase:section=catalogue-depth-evidence -->\n\n"
            + DEPTH_HEADER
            + "| CAT-R | pages 1-4 of 4 | 4 | S-02 | none | catalogue walked to its end |\n"
        )
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Robens | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 | not-published | "
            "https://robens.test/tents | 2026-08-13 |  |",
            extra=evidence,
        ))
        self.assertNotIn(
            "catalogue-count-not-published-without-depth-evidence", report["issues"]
        )

    # ------------------------- F4: recall is not inflatable ---------------------

    def test_f4_a_promoted_lead_does_not_move_the_recall_number(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory = root / "inventory.md"
            inventory.write_text(
                "<!-- research-purchase:section=model-coverage -->\n" + MODEL_HEADER
                + "| Pinguin | Storm 4 |  | CAT-A | inside | in-class-candidate | target |  |  | s | 2026-08-13 |  |\n"
                + "| Pinguin | Campus 4 |  | MEN-A | boundary-unclear | unchecked | unknown |  |  | s | 2026-08-14 |  |\n",
                encoding="utf-8",
            )
            registry = root / "registry.json"
            registry.write_text(json.dumps(["Pinguin Storm 4", "Pinguin Campus 4"]))
            result = run_script(
                "backtest_registry.py", "--inventory", str(inventory), "--registry", str(registry)
            )
            payload = json_output(result)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(payload["recovered_enumerated"], 1)
        self.assertEqual(payload["recovered_as_lead"], 1)
        self.assertEqual(payload["recovered_as_lead_models"], ["Pinguin Campus 4"])
        self.assertEqual(payload["missing"], 0)
        # No combined number is printed at all: recall is the enumerated column.
        self.assertNotIn("recovered", payload)
        self.assertEqual(payload["recall_metric"], "recovered_enumerated")
        self.assertEqual(payload["census_rows_promoted_leads"], 1)

    # ------------------------- F5: surface-type diversity -----------------------

    def test_f5_three_retail_channels_are_not_three_surface_types(self) -> None:
        """Before R1 exactly one retail type existed, so the rule forced two others."""
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Trimm | S-01 | unchecked |  |  |  |  |  |  |  |",
            surfaces=(
                ("S-01", "marketplace", "UA", "local", "accessible"),
                ("S-02", "retailer", "DE", "non-local", "accessible"),
                ("S-03", "distributor", "PL", "non-local", "accessible"),
            ),
            checked=0,
        ))
        self.assertIn("enumeration-surface-types-not-distinct", report["issues"])
        self.assertEqual(report["details"]["enumeration_surface_type_count"], 3)
        self.assertEqual(report["details"]["enumeration_surface_diversity_count"], 1)

    def test_f5_a_retail_channel_plus_two_non_retail_types_still_passes(self) -> None:
        report = _validate_brand_inventory_freeze(brand_freeze_inventory(
            "| Trimm | S-01 | unchecked |  |  |  |  |  |  |  |", checked=0,
        ))
        self.assertNotIn("enumeration-surface-types-not-distinct", report["issues"])
        self.assertEqual(report["details"]["enumeration_surface_diversity_count"], 3)

    # ------------------------- F6: the ladder is enforced -----------------------

    def gate(self, files: dict[str, str]) -> dict[str, Any]:
        return validate_phase_gate(files, "standard", "true-independent", "brand-enumeration")

    def test_f6_one_national_channel_is_not_the_ladder(self) -> None:
        """The run that missed five brands had one national surface and passed."""
        gate = self.gate(e1_files(surfaces=(("S-01", "retailer", "UA", "accessible"),)))
        self.assertFalse(gate["valid"])
        incomplete = [
            item for item in gate["issues"]
            if item.startswith("national-enumeration-ladder-incomplete")
        ]
        self.assertEqual(len(incomplete), 1, gate["issues"])
        self.assertIn(":UA:", incomplete[0])
        self.assertIn("national-aggregator(0/1)", incomplete[0])
        self.assertIn("national-distributor(0/1)", incomplete[0])
        self.assertIn("national-retailer(1/2)", incomplete[0])

    def test_f6_the_gate_prints_every_class_with_the_count_it_wanted(self) -> None:
        ladder = self.gate(e1_files())["details"]["national_ladder"]
        self.assertEqual(
            {name: item["required"] for name, item in ladder.items()},
            {"national-aggregator": 1, "national-distributor": 1, "national-retailer": 2},
        )
        self.assertEqual(ladder["national-retailer"]["surfaces"], ["S-03", "S-04"])

    def test_f6_a_class_opened_only_outside_the_buyers_market_does_not_count(self) -> None:
        gate = self.gate(e1_files(surfaces=(
            ("S-01", "marketplace", "UA", "accessible"),
            ("S-02", "distributor", "PL", "accessible"),
            ("S-03", "retailer", "UA", "accessible"),
            ("S-04", "retailer-brand-facet", "UA", "accessible"),
        )))
        self.assertFalse(gate["valid"])
        self.assertTrue(
            any("national-distributor(0/1)" in item for item in gate["issues"]), gate["issues"]
        )

    # ------------------------- F7: the market-set row is read -------------------

    def test_f7_the_gate_reads_the_international_market_set_row(self) -> None:
        """The template invites the buyer to edit the row; the gate printed a constant."""
        gate = self.gate(e1_files(international="US, PL, CZ"))
        self.assertEqual(gate["details"]["international_market_set"], ["US", "PL", "CZ"])
        self.assertEqual(
            gate["details"]["international_market_set_source"],
            "decision-contract:International market set",
        )

    def test_f7_an_absent_row_falls_back_to_the_constant_and_says_so(self) -> None:
        gate = self.gate(e1_files(international=None))
        self.assertEqual(
            gate["details"]["international_market_set"], ["US", "UK", "DE", "IT", "PL"]
        )
        self.assertIn(
            "INTERNATIONAL_MARKET_SET", gate["details"]["international_market_set_source"]
        )
        self.assertIn(
            "_coverage_rules.py", gate["details"]["international_market_set_source"]
        )

    # ------------------------- D1: the migration path ---------------------------

    def test_d1_a_contract_sealed_before_r1_warns_and_does_not_fail(self) -> None:
        """No `Buyer market code` row at all: the project predates the rule."""
        gate = self.gate(e1_files(market=None))
        self.assertTrue(gate["valid"], gate["issues"])
        self.assertEqual(gate["issues"], [])
        warning = [
            item for item in gate["warnings"]
            if item.startswith("buyer-market-code-not-declared-pre-r1")
        ]
        self.assertEqual(len(warning), 1, gate["warnings"])
        # It names what it could not check.
        for name in ("national-aggregator", "national-distributor", "national-retailer"):
            self.assertIn(name, warning[0])
        self.assertEqual(gate["details"]["buyer_market_code_source"], "absent-pre-r1-contract")

    def test_d1_a_new_project_that_leaves_the_row_blank_still_fails(self) -> None:
        gate = self.gate(e1_files(market=""))
        self.assertFalse(gate["valid"])
        self.assertIn("buyer-market-code-not-declared", gate["issues"])

    # ------------------------- D2: a lead is not a special category -------------

    def test_d2_a_promoted_lead_is_an_open_model_gap_like_any_other(self) -> None:
        """The question was withdrawn: no exemption at the freeze gate."""
        content = census_document(
            models=[
                "| Pinguin | Storm 4 |  | CAT-A | inside | in-class-candidate | target |  |  | s | 2026-08-13 |  |",
                "| Pinguin | Campus 4 |  | MEN-A | boundary-unclear | unchecked | unknown |  |  | s | 2026-08-14 | Mentioned, not enumerated |",
            ],
            runs=["| A | BRIEF-1 | catalog | 1 | 1 | 1 | 1 | 0 | 1 | not-available | terminal | none-found | " + "0" * 64 + " | 1 | 1 |"],
        )
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertTrue(report["details"]["has_open_model_gaps"])
        self.assertEqual(report["details"]["models_without_class_evidence_total"], 1)
        self.assertNotIn("mentioned-model-treated-as-candidate", report["issues"])

    # ------------------------- D3: the line-title flag --------------------------

    def test_d3_a_two_item_list_is_detected(self) -> None:
        """`Kari 20/30` and `Khan Light 400/500` are line titles in the fixture."""
        for name in ("Nordisk Kari 20/30 Mesh", "KingCamp Khan Light 400/500 Canvas Bell Tent"):
            with self.subTest(name=name):
                self.assertEqual(line_name_match(name), "capacity-list-bare")

    def test_d3_a_flagged_row_keeps_its_status_band_and_candidacy(self) -> None:
        payload = marketplace_report("A", [("Nordisk", "Kari 20/30 Mesh", "")], ["Nordisk"])
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        row = rows[0]
        self.assertEqual(row[5], "in-class-candidate")
        self.assertEqual(row[6], "target")
        self.assertIn("looks like a product line", row[11])
        self.assertEqual([item["pattern"] for item in report["line_name_rows"]], ["capacity-list-bare"])

    def test_d3_a_manufacturer_catalogue_row_is_scanned_too(self) -> None:
        """The R1.1 narrowing is reversed: makers print line titles as well.

        `Coleman Instant Camping Tent (4/6/8/10 Person)` is a name Coleman's own
        site prints, so a marketplace-only scan left R1-4's motivating case out
        of scope.  The row is flagged and keeps everything it had.
        """
        payload = route_report("A", [("Coleman", "Sundome 2-3 Person Tent", "")], ["Coleman"])
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(
            [item["pattern"] for item in report["line_name_rows"]], ["capacity-range-person"]
        )
        self.assertEqual(rows[0][5], "in-class-candidate")
        self.assertEqual(rows[0][6], "target")
        self.assertIn("looks like a product line", rows[0][11])

    def test_d3_the_scan_is_no_longer_confined_to_one_surface_type(self) -> None:
        """The narrowing was a silent kill switch; the widening is declared."""
        from _census_corrections import LINE_NAME_SOURCE_SURFACE_TYPES
        from _semantic_contract import CATALOGUE_SURFACE_TYPES

        self.assertTrue(CATALOGUE_SURFACE_TYPES.issubset(set(LINE_NAME_SOURCE_SURFACE_TYPES)))

    def test_d3_the_merge_reports_which_surfaces_it_actually_scanned(self) -> None:
        """A reader can see the blast radius without re-running the detector."""
        payload = route_report("A", [("Coleman", "Sundome 4", "")], ["Coleman"])
        with tempfile.TemporaryDirectory() as raw:
            _project, report = merge_reports(self, Path(raw), [payload])
        self.assertEqual(report["line_name_rows_scanned_by_surface_type"], {"manufacturer": 1})

    def test_d3_a_clean_name_on_any_surface_is_still_not_flagged(self) -> None:
        """Widening the scan must not start flagging real products."""
        payload = route_report("A", [("Pinguin", "Campus 4 Duralu", "")], ["Pinguin"])
        with tempfile.TemporaryDirectory() as raw:
            project, report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(report["line_name_rows"], [])
        self.assertNotIn("looks like a product line", rows[0][11])

    def test_d3_a_marketplace_single_sku_written_as_a_range_survives(self) -> None:
        """`Sundome 2-3 Person Tent` is often one SKU; it is flagged, never removed."""
        payload = marketplace_report("A", [("Coleman", "Sundome 2-3 Person Tent", "")], ["Coleman"])
        with tempfile.TemporaryDirectory() as raw:
            project, _report = merge_reports(self, Path(raw), [payload])
            rows = model_rows_of(project)
        self.assertEqual(rows[0][5], "in-class-candidate")
        self.assertIn("looks like a product line", rows[0][11])


if __name__ == "__main__":
    unittest.main()
