#!/usr/bin/env python3
"""Executable acceptance rules for second-pilot package A."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _census_contract import validate_schema_four_census_contract
from _phase_contract import phase_artifact_digest
from _phase_contract import phase_owned_document_ids
from _phase_contract import _census_logs
from _project_manifest import load_manifest
from test_package9a_acceptance import json_output, managed_note, run_script


def section(name: str, header: str, rows: list[str]) -> str:
    separator = "|" + "|".join("---" for _ in header.strip("|").split("|")) + "|"
    return f"<!-- research-purchase:section={name} -->\n{header}\n{separator}\n" + "\n".join(rows) + "\n"


def census_contract(
    *,
    catalogues: list[str],
    models: list[str],
    depth: list[str] | None = None,
    waivers: list[str] | None = None,
    target: list[str] | None = None,
    registry_source: list[str] | None = None,
    registry_result: list[str] | None = None,
    registry_misses: list[str] | None = None,
) -> str:
    return "\n".join(
        (
            section(
                "model-catalogue-surfaces",
                "| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |",
                catalogues,
            ),
            section(
                "model-coverage",
                "| Brand | Model | Generation | Catalogue ID | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |",
                models,
            ),
            section(
                "catalogue-depth-evidence",
                "| Catalogue ID | Pagination trace | Last page reached | Second surface ID | Gap basis ID | Reason |",
                depth or [],
            ),
            section(
                "catalogue-shortfall-waivers",
                "| Catalogue ID | Recorded | Published | Reason | Basis ID |",
                waivers or [],
            ),
            section(
                "target-band-coverage",
                "| Catalogue ID | Target band | Expected | Recorded | Terminal | Basis ID | Reason |",
                target or [],
            ),
            section(
                "reference-regression-source",
                "| Registry ID | Source | Declared by | Date |",
                registry_source or [],
            ),
            section(
                "reference-regression-results",
                "| Registry ID | Expected | Recovered | Missing | Basis ID |",
                registry_result or [],
            ),
            section(
                "reference-regression-misses",
                "| Registry ID | Model | Reason | Basis ID |",
                registry_misses or [],
            ),
        )
    )


class SecondPilotPackageAAcceptance(unittest.TestCase):
    def test_fresh_project_uses_schema_four(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            result = run_script(
                "init_project.py", "--path", str(project), "--name", "A",
                "--category", "tents", "--user-language", "en",
                "--profile", "quick", "--agent-mode", "single-pass",
                "--schema-version", "4",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "research-purchase:schema=4",
                managed_note(project, "state").read_text(encoding="utf-8"),
            )

    def test_schema_three_can_still_be_created_for_regression_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            result = run_script(
                "init_project.py", "--path", str(project), "--name", "A",
                "--category", "tents", "--user-language", "en",
                "--profile", "quick", "--agent-mode", "single-pass",
                "--schema-version", "3",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "research-purchase:schema=3",
                managed_note(project, "state").read_text(encoding="utf-8"),
            )

    def test_q003_claims_are_typed_and_only_manufacturer_models_bind(self) -> None:
        content = census_contract(
            catalogues=[
                "| CAT-1 | A | UA | manufacturer | official | 2026-08-13 | accessible | models: 2 | none | local |",
                "| CAT-2 | B | UA | marketplace | market | 2026-08-13 | accessible | listings: 390 | none | local |",
                "| CAT-3 | C | UA | retailer | shop | 2026-08-13 | accessible | products: 84 | none | local |",
            ],
            models=[
                "| A | One | | CAT-1 | in-class-candidate | target | | | official | 2026-08-13 | |",
                "| A | Two | | CAT-1 | in-class-candidate | target | | | official | 2026-08-13 | |",
                "| B | One | | CAT-2 | in-class-candidate | target | | | market | 2026-08-13 | |",
                "| C | One | | CAT-3 | in-class-candidate | target | | | shop | 2026-08-13 | |",
            ],
            target=["| CAT-1 | target | 2 | 2 | yes | none | complete |"],
        )
        report = validate_schema_four_census_contract(content, "")
        self.assertNotIn("catalogue-claim-invalid", report["issues"])
        self.assertEqual(report["details"]["binding_model_claims"], {"CAT-1": 2})
        bad = validate_schema_four_census_contract(content.replace("models: 2", "2"), "")
        self.assertIn("catalogue-claim-invalid", bad["issues"])

    def test_q011_thin_not_published_catalogue_needs_objective_exit(self) -> None:
        content = census_contract(
            catalogues=["| CAT-1 | A | UA | manufacturer | official | 2026-08-13 | accessible | not-published | none | local |"],
            models=["| A | One | | CAT-1 | in-class-candidate | target | | | official | 2026-08-13 | |"],
            depth=["| CAT-1 | page 1 | no | none | none | only one page rendered |"],
            target=["| CAT-1 | target | not-published | 1 | no | none | incomplete |"],
        )
        report = validate_schema_four_census_contract(content, "")
        self.assertIn("thin-catalogue-without-objective-depth-exit", report["issues"])
        terminal = content.replace("| page 1 | no | none | none |", "| page 1; end marker | yes | none | none |")
        self.assertNotIn(
            "thin-catalogue-without-objective-depth-exit",
            validate_schema_four_census_contract(terminal, "")["issues"],
        )

    def test_q001_published_shortfall_requires_visible_basis(self) -> None:
        content = census_contract(
            catalogues=["| CAT-1 | A | UA | manufacturer | official | 2026-08-13 | accessible | models: 3 | lazy load | local |"],
            models=[
                "| A | One | | CAT-1 | in-class-candidate | target | | | official | 2026-08-13 | |",
                "| A | Two | | CAT-1 | in-class-candidate | target | | | official | 2026-08-13 | |",
            ],
            waivers=["| CAT-1 | 2 | 3 | lazy-load wall after repeated attempts | H-101 |"],
            target=["| CAT-1 | target | 3 | 2 | no | H-101 | lazy-load wall |"],
        )
        report = validate_schema_four_census_contract(content, "### H-101 \u2014 catalogue gap")
        self.assertNotIn("catalogue-model-shortfall-without-basis", report["issues"])
        self.assertTrue(report["provisional"])
        self.assertEqual(report["details"]["catalogue_shortfalls"][0]["recorded"], 2)
        no_basis = validate_schema_four_census_contract(content.replace("H-101", "none"), "")
        self.assertIn("catalogue-model-shortfall-without-basis", no_basis["issues"])

    def test_q002_one_blocked_surface_is_route_stopped_early(self) -> None:
        content = census_contract(
            catalogues=["| CAT-1 | Helsport | UA | manufacturer | official | 2026-08-13 | 403 | not-published | blocked | local |"],
            models=[],
        )
        report = validate_schema_four_census_contract(content, "")
        self.assertEqual(report["details"]["brand_reachability"]["Helsport"], "route-stopped-early")
        self.assertIn("brand-route-stopped-early", report["issues"])

    def test_q002_all_alternative_surfaces_blocked_needs_visible_basis(self) -> None:
        content = census_contract(
            catalogues=[
                "| CAT-1 | Helsport | UA | manufacturer | official | 2026-08-13 | 403 | not-published | blocked | local |",
                "| CAT-2 | Helsport | EU | retailer | dealer | 2026-08-13 | blocked-other | not-published | blocked | non-local |",
            ],
            models=[],
            depth=[
                "| CAT-1 | blocked | no | CAT-2 | H-102 | all distinct routes blocked |",
                "| CAT-2 | blocked | no | CAT-1 | H-102 | all distinct routes blocked |",
            ],
        )
        report = validate_schema_four_census_contract(content, "### H-102 \u2014 blocked routes")
        self.assertNotIn("brand-unavailable-without-basis", report["issues"])
        self.assertTrue(report["provisional"])
        no_basis = validate_schema_four_census_contract(content.replace("H-102", "none"), "")
        self.assertIn("brand-unavailable-without-basis", no_basis["issues"])

    def test_q012_total_count_cannot_hide_incomplete_target_band(self) -> None:
        models = [
            f"| Robens | Model {number} | | CAT-R | in-class-candidate | {'target' if number <= 2 else 'adjacent-upper'} | | | official | 2026-08-13 | |"
            for number in range(1, 32)
        ]
        content = census_contract(
            catalogues=["| CAT-R | Robens | EU | manufacturer | official | 2026-08-13 | accessible | models: 25 | none | global |"],
            models=models,
            target=["| CAT-R | target | 8 | 2 | no | none | four target-band models missing |"],
        )
        report = validate_schema_four_census_contract(content, "")
        self.assertNotIn("catalogue-model-shortfall-without-basis", report["issues"])
        self.assertIn("target-band-incomplete-without-basis", report["issues"])

    def test_q013_reference_backtest_is_optional_but_complete_when_declared(self) -> None:
        base = census_contract(catalogues=[], models=[])
        self.assertNotIn(
            "reference-regression-result-missing",
            validate_schema_four_census_contract(base, "")["issues"],
        )
        declared = census_contract(
            catalogues=[],
            models=[],
            registry_source=["| REG-1 | buyer supplied list | user | 2026-08-13 |"],
            registry_result=["| REG-1 | 97 | 69 | 28 | H-201 |"],
            registry_misses=[
                f"| REG-1 | Missing model {index} | catalogue depth gap | H-201 |"
                for index in range(1, 29)
            ],
        )
        report = validate_schema_four_census_contract(declared, "### H-201 \u2014 back-test gap")
        self.assertNotIn("reference-regression-miss-count-mismatch", report["issues"])
        self.assertTrue(report["provisional"])
        incomplete = declared.replace("| REG-1 | Missing model 28 | catalogue depth gap | H-201 |", "")
        self.assertIn(
            "reference-regression-miss-count-mismatch",
            validate_schema_four_census_contract(incomplete, "### H-201 \u2014 gap")["issues"],
        )

    def test_q009_e1_digest_ignores_e2_owned_sections(self) -> None:
        files = {
            "inventory.md": """<!-- research-purchase:id=inventory -->
<!-- research-purchase:section=enumeration-surfaces -->
| A | B |\n|---|---|\n| E1 | stable |
<!-- research-purchase:section=model-coverage -->
| A | B |\n|---|---|\n| E2 | before |
""",
            "view.md": """<!-- research-purchase:id=user-market-overview -->
<!-- research-purchase:section=market-summary-view -->E1 stable
<!-- research-purchase:section=broad-list-view -->E2 before
""",
        }
        before = phase_artifact_digest(
            files, ("inventory", "user-market-overview"), stage="E1 brand enumeration"
        )
        files["inventory.md"] = files["inventory.md"].replace("E2 | before", "E2 | after")
        files["view.md"] = files["view.md"].replace("E2 before", "E2 after")
        after = phase_artifact_digest(
            files, ("inventory", "user-market-overview"), stage="E1 brand enumeration"
        )
        self.assertEqual(before, after)

    def test_q005_wrong_route_table_header_fails_inventory_gate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            result = run_script(
                "init_project.py", "--path", str(project), "--name", "A",
                "--category", "tents", "--user-language", "en",
                "--profile", "standard", "--agent-mode", "single-pass",
                "--schema-version", "4",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            route = managed_note(project, "coverage-a")
            route.write_text(
                route.read_text(encoding="utf-8").replace(
                    "| Pass: census / classification | Lane | Query family | Surface | Query/partition | Constraint IDs applied | Rows found |",
                    "| Wrong | Lane | Query family | Surface | Query/partition | Constraint IDs applied | Rows found |",
                ),
                encoding="utf-8",
            )
            result = run_script(
                "validate_project.py", str(project), "--profile", "standard",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            report = json_output(result)
            self.assertIn("census-search-log-header-invalid", report["gate_issues"])

    def test_q006_user_note_generator_materializes_localized_filename(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "A",
                "--category", "tents", "--user-language", "uk",
                "--profile", "quick", "--agent-mode", "single-pass",
                "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            result = run_script(
                "new_user_note.py", "--project", str(project),
                "--document", "user-market-overview",
                "--filename", "20 \u2014 \u041e\u0433\u043b\u044f\u0434 \u0440\u0438\u043d\u043a\u0443.md",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            note = project / "20 \u2014 \u041e\u0433\u043b\u044f\u0434 \u0440\u0438\u043d\u043a\u0443.md"
            self.assertTrue(note.is_file())
            content = note.read_text(encoding="utf-8")
            self.assertIn("research-purchase:id=user-market-overview", content)
            self.assertNotIn("H-###", content)

    def test_q007_e1_does_not_require_rewriting_static_agent_brief(self) -> None:
        owned = phase_owned_document_ids(
            load_manifest(), "E1 brand enumeration", "standard", "true-independent"
        )
        self.assertNotIn("agent-brief", owned)

    def test_quick_profile_can_record_census_logs_in_inventory(self) -> None:
        inventory = """<!-- research-purchase:id=inventory -->
<!-- research-purchase:section=census-search-log -->
| Pass: census / classification | Lane | Surface | Query/partition | Constraint IDs applied | Rows found |
|---|---|---|---|---|---|
| census | catalog | maker | all | none | 4 |
<!-- research-purchase:section=execution-metrics -->
| Route | Surfaces | Pages/partitions | Unique models | Duplicates | Elapsed minutes | Token usage | Stop reason |
|---|---|---|---|---|---|---|---|
| A | 1 | 1 | 4 | 0 | 2 | not-available | terminal |
"""
        report = _census_logs({"inventory": inventory}, "single-pass")
        self.assertTrue(report["valid"], report["issues"])


if __name__ == "__main__":
    unittest.main()
