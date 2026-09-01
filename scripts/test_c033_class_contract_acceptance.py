#!/usr/bin/env python3
"""Cross-package acceptance rules for the C-033 class-level repair."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _census_contract import validate_schema_four_census_contract
from _decision_provenance import validate_hard_constraint_provenance
from _phase_contract import (
    OPTIONAL_E2_INVENTORY_SECTIONS, PHASE_SECTION_OWNERS, phase_owned_document_ids,
)
from _process_contract import validate_intake_review
from _project_manifest import load_manifest
from _route_report import validate_route_payload
from test_package9a_acceptance import json_output, managed_note, run_script
from test_second_pilot_k033_acceptance import report as route_report
from test_second_pilot_package_b_acceptance import (
    DECISIONS,
    intake_contract,
    provenance_contract,
)


class C033ClassContractAcceptance(unittest.TestCase):
    def test_r01_every_hard_authority_needs_a_fresh_user_confirmation(self) -> None:
        for authority in ("user-stated", "user-approved-document", "agent-proposed"):
            with self.subTest(authority=authority):
                contract, log = provenance_contract(
                    authority=authority, confirmation="not-required"
                )
                report = validate_hard_constraint_provenance(contract, log)
                self.assertIn(
                    "hard-constraint-fresh-confirmation-missing", report["issues"]
                )

    def test_r02_facet_plan_is_present_nonempty_and_has_the_exact_header(self) -> None:
        empty = """<!-- research-purchase:section=census-facet-plan -->
| Facet | Visible on | Purpose |
|---|---|---|
"""
        self.assertIn(
            "census-facet-plan-missing",
            validate_schema_four_census_contract(empty, "")["issues"],
        )
        wrong = empty.replace("| Facet | Visible on | Purpose |", "| Wrong | Header | Here |")
        self.assertIn(
            "e2-section-columns-invalid:census-facet-plan",
            validate_schema_four_census_contract(wrong, "")["issues"],
        )

    def test_r03_every_accessible_catalogue_with_target_models_needs_band_row(self) -> None:
        content = """<!-- research-purchase:section=model-catalogue-surfaces -->
| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |
|---|---|---|---|---|---|---|---|---|---|
| CAT-1 | Brand | UA | manufacturer | official | 2026-08-13 | accessible | models: 1 | none | local |
<!-- research-purchase:section=model-coverage -->
| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Brand | One | | CAT-1 | inside | in-class-candidate | target | | | official | 2026-08-13 | |
<!-- research-purchase:section=target-band-coverage -->
| Catalogue ID | Target band | Expected | Recorded | Terminal | Basis ID | Reason |
|---|---|---|---|---|---|---|
"""
        self.assertIn(
            "target-band-coverage-missing",
            validate_schema_four_census_contract(content, "")["issues"],
        )

    def test_r04_bad_model_header_cannot_disable_the_producer_seal(self) -> None:
        content = """<!-- research-purchase:section=model-coverage -->
| Wrong | Model header |
|---|---|
| Brand | One |
<!-- research-purchase:section=canonical-producer -->
| Tool | Run ID | Input digests | Managed digest | Date |
|---|---|---|---|---|
"""
        issues = validate_schema_four_census_contract(content, "")["issues"]
        self.assertIn("e2-section-columns-invalid:model-coverage", issues)
        self.assertIn("canonical-producer-seal-missing", issues)

    def test_r05_neutrality_is_structural_not_a_language_keyword_list(self) -> None:
        report = validate_intake_review(
            intake_contract(question="Do you need a vestibule?"),
            "",
            DECISIONS,
            "single-pass",
            "standard",
        )
        self.assertNotIn("criterion-question-leading", report["issues"])
        incomplete = validate_intake_review(
            intake_contract(
                question="Do you need a vestibule?", options="hard; soft"
            ),
            "",
            DECISIONS,
            "single-pass",
            "standard",
        )
        self.assertIn("criterion-strength-options-incomplete", incomplete["issues"])

    def test_r06_registry_choice_is_required_even_when_none_exists(self) -> None:
        absent = validate_schema_four_census_contract("", "")
        self.assertIn("reference-regression-choice-missing", absent["issues"])
        explicit_none = """<!-- research-purchase:section=reference-regression-choice -->
| Choice | Registry ID / none | Decision ID | Note |
|---|---|---|---|
| none-exists | none | D-901 | user confirmed no prior registry exists |
"""
        report = validate_schema_four_census_contract(
            explicit_none, "### D-901 — no reference registry exists"
        )
        self.assertNotIn("reference-regression-choice-missing", report["issues"])
        self.assertNotIn("reference-regression-choice-invalid", report["issues"])

    def test_every_e2_inventory_section_has_an_explicit_absence_issue(self) -> None:
        template = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "project-templates"
            / "12 — Canonical inventory.md"
        ).read_text(encoding="utf-8")
        for marker in PHASE_SECTION_OWNERS["E2"]["inventory"]:
            if marker in OPTIONAL_E2_INVENTORY_SECTIONS:
                # E2 seals these, but their absence is legitimate; the reason is
                # recorded next to the name rather than left to the reader.
                continue
            with self.subTest(marker=marker):
                removed = template.replace(
                    f"<!-- research-purchase:section={marker} -->",
                    f"<!-- removed:{marker} -->",
                    1,
                )
                issues = validate_schema_four_census_contract(removed, "")["issues"]
                self.assertIn(f"e2-section-missing:{marker}", issues)

    def test_route_report_filter_declaration_has_surface_evidence(self) -> None:
        payload = route_report("A", "One")
        payload["census_filters"] = [
            {
                "facet": "sleeper-count",
                "visible_on": "catalogue-facet",
                "source_id": "CAT-A",
            }
        ]
        payload["filter_declaration"] = "recorded-with-evidence"
        payload["unnamed_segments"] = []
        self.assertTrue(validate_route_payload(payload)["valid"])
        payload["census_filters"][0]["source_id"] = "CAT-NOT-RECORDED"
        self.assertIn(
            "route-report-census-filter-evidence-invalid",
            validate_route_payload(payload)["issues"],
        )

    def test_route_report_requires_explicit_no_filter_and_unnamed_volume_declarations(self) -> None:
        payload = route_report("A", "One")
        payload["census_filters"] = []
        payload["unnamed_segments"] = []
        payload.pop("filter_declaration")
        payload.pop("unnamed_volume_declaration")
        report = validate_route_payload(payload)
        self.assertIn("route-report-filter-declaration-invalid", report["issues"])
        self.assertIn("route-report-unnamed-volume-declaration-invalid", report["issues"])
        self.assertIn("route-report-fields-invalid", report["issues"])

    def test_d4_route_with_unnamed_volume_must_carry_a_segment(self) -> None:
        payload = route_report("A", "One")
        payload["unnamed_volume_declaration"] = "recorded"
        self.assertIn(
            "route-report-unnamed-volume-declaration-invalid",
            validate_route_payload(payload)["issues"],
        )
        payload["unnamed_segments"] = [
            {
                "segment_id": "SEG-A-1",
                "market": "UA marketplaces",
                "estimated_size": "150-250",
                "reason": "no durable brand/model identity",
                "basis_id": "D-902",
            }
        ]
        self.assertTrue(validate_route_payload(payload)["valid"])

    def test_d4_canonical_route_declaration_and_segment_count_must_agree(self) -> None:
        content = """<!-- research-purchase:section=route-report-runs -->
| Route | Brief | Lanes | Surfaces | Brands | Models | Pages/partitions | Duplicates | Elapsed minutes | Token usage | Stop reason | Unnamed volume | Input digest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | BRIEF-1 | catalog | 1 | 1 | 1 | 1 | 0 | 1 | not-available | terminal | recorded:1 | abc |
<!-- research-purchase:section=unnamed-segments -->
| Segment ID | Route IDs | Market | Estimated size | Why not enumerated | Basis ID |
|---|---|---|---|---|---|
"""
        self.assertIn(
            "route-unnamed-volume-mismatch",
            validate_schema_four_census_contract(content, "")["issues"],
        )

    def test_q007_e1_owns_only_enumeration_outputs_and_timely_buyer_views(self) -> None:
        """C-033 assigned the route coverage registers to E1 as well.

        C-038 B-2 revised that with evidence: their only sections are
        `census-search-log` and `execution-metrics`, whose vocabulary is census
        vocabulary, and their only reader is `_census_logs` in the E2 freeze
        gate -- E1's own gate reads `inventory` and nothing else.  Nothing real
        is lost, because the freshness check E1 applied to them only ever
        proved the files had moved.  The Q-007 rule itself is unchanged: E1
        owns its enumeration outputs and the buyer views that must stay timely.
        """
        owned = phase_owned_document_ids(
            load_manifest(), "E1 brand enumeration", "standard", "true-independent"
        )
        self.assertEqual(
            set(owned), {"inventory", "user-state", "user-market-overview"}
        )
        self.assertNotIn("agent-brief", owned)
        e2 = phase_owned_document_ids(
            load_manifest(), "E2 model census and inventory", "standard", "true-independent"
        )
        self.assertIn("coverage-a", e2)
        self.assertIn("coverage-b", e2)

    def test_q008_public_inventory_gate_surfaces_live_census_details(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            created = run_script(
                "init_project.py", "--path", str(project), "--name", "C033",
                "--category", "tents", "--user-language", "en",
                "--profile", "quick", "--agent-mode", "single-pass",
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            result = run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            payload = json_output(result)
            self.assertIsInstance(payload.get("census_logs"), dict)
            self.assertIsInstance(payload.get("objective_coverage_checks"), dict)


if __name__ == "__main__":
    unittest.main()
