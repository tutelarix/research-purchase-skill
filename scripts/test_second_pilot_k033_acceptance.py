#!/usr/bin/env python3
"""Executable acceptance rules for the sanctioned route-report pipeline."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _census_contract import validate_schema_four_census_contract
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, json_output, managed_note, run_script,
)


def report(route: str, model: str, *, source: str = "official", filters: list[str] | None = None) -> dict[str, object]:
    filter_rows = [
        {"facet": item, "visible_on": "catalogue-facet", "source_id": f"CAT-{route}"}
        for item in (filters or [])
    ]
    return {
        # R1-1: schema 3 adds the `mentioned_models` array, which may be empty.
        "schema_version": 3,
        "route_id": route,
        "brief_id": "BRIEF-1",
        "lane_ids": ["catalog"],
        "census_filters": filter_rows,
        "filter_declaration": "recorded-with-evidence" if filter_rows else "none-applied",
        "surfaces": [
            {
                "catalogue_id": f"CAT-{route}", "brand": "Brand", "market": "UA",
                "surface_type": "manufacturer", "source": source, "date": "2026-08-13",
                "access": "accessible", "claim": "models: 1", "access_reason": "none",
                "alternative_scope": "local",
            }
        ],
        "brands": [{"brand": "Brand", "status": "relevant-models-found", "source_ids": [f"CAT-{route}"]}],
        "models": [
            {
                "brand": "Brand", "model": model, "generation": "", "catalogue_id": f"CAT-{route}",
                "category_fit": "inside", "category_fit_reason": "", "status": "in-class-candidate", "census_band": "target",
                "hard_results": "", "boundary_evidence": "", "source": source,
                "checked": "2026-08-13", "note": "",
            }
        ],
        "metrics": {
            "surfaces": 1, "pages_partitions": 1, "unique_models": 1, "duplicates": 0,
            "elapsed_minutes": 1, "token_usage": "not-available", "stop_reason": "terminal",
        },
        "mentioned_models": [],
        "gaps": [],
        "conflicts": [],
        "unnamed_volume_declaration": "none-found",
        "unnamed_segments": [],
    }


class SecondPilotK033Acceptance(unittest.TestCase):
    def test_route_report_rejects_requirement_filter(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "route.json"
            path.write_text(json.dumps(report("A", "One", filters=["pole-material"])))
            result = run_script("validate_route_report.py", str(path))
            payload = json_output(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("route-report-census-filter-invalid", payload["issues"])

    def test_merge_is_deterministic_and_exposes_route_difference_and_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "K",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            bind_legacy_merge_fixture(project)
            a = root / "a.json"
            b = root / "b.json"
            a.write_text(json.dumps(report("A", "Shared", source="official-a")))
            report_b = report("B", "Shared", source="official-b")
            report_b["models"].append({**report_b["models"][0], "model": "Route B only"})
            report_b["metrics"]["unique_models"] = 2
            b.write_text(json.dumps(report_b))
            first = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(a), "--report", str(b)
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            inventory = managed_note(project, "inventory")
            once = inventory.read_bytes()
            payload = json_output(first)
            self.assertEqual(payload["unique_models"], 2)
            self.assertEqual(payload["route_only"]["B"], ["Brand Route B only"])
            self.assertGreaterEqual(payload["conflicts"], 1)
            sealed = validate_schema_four_census_contract(
                inventory.read_text(encoding="utf-8"), ""
            )
            self.assertNotIn("canonical-producer-seal-invalid", sealed["issues"])
            self.assertNotIn("canonical-producer-managed-digest-mismatch", sealed["issues"])
            second = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(a), "--report", str(b)
            )
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(once, inventory.read_bytes())
            inventory.write_text(
                inventory.read_text(encoding="utf-8").replace("Route B only", "Tampered", 1),
                encoding="utf-8",
            )
            tampered = validate_schema_four_census_contract(
                inventory.read_text(encoding="utf-8"), ""
            )
            self.assertIn("canonical-producer-managed-digest-mismatch", tampered["issues"])

    def test_schema_four_canonical_rows_require_shipped_producer_seal(self) -> None:
        content = """<!-- research-purchase:section=model-coverage -->
| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | One | | CAT-1 | inside | in-class-candidate | target | | | official | 2026-08-13 | |
"""
        self.assertIn(
            "canonical-producer-seal-missing",
            validate_schema_four_census_contract(content, "")["issues"],
        )

    def test_backtest_command_reports_69_of_97_and_names_28_misses(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory = root / "inventory.md"
            model_rows = "\n".join(
                f"| Brand | Model {index} | | CAT-1 | inside | in-class-candidate | target | | | source | 2026-08-13 | |"
                for index in range(1, 70)
            )
            inventory.write_text(
                "<!-- research-purchase:section=model-coverage -->\n"
                "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|\n" + model_rows + "\n"
            )
            registry = root / "registry.json"
            registry.write_text(json.dumps([f"Brand Model {index}" for index in range(1, 98)]))
            result = run_script("backtest_registry.py", "--inventory", str(inventory), "--registry", str(registry))
            payload = json_output(result)
            self.assertEqual(result.returncode, 0, result.stderr)
            # Recall is the enumerated number, and it is reported under its own
            # name; the lead column is separate and, with no leads in this
            # census, empty.
            self.assertEqual(
                (payload["recovered_enumerated"], payload["expected"], payload["missing"]),
                (69, 97, 28),
            )
            self.assertEqual(payload["recovered_as_lead"], 0)
            self.assertNotIn("recovered", payload)
            self.assertEqual(payload["recall_metric"], "recovered_enumerated")
            self.assertEqual(len(payload["missing_models"]), 28)

    def test_backtest_normalizes_version_suffix_and_registry_sku(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory = root / "inventory.md"
            inventory.write_text(
                "<!-- research-purchase:section=model-coverage -->\n"
                "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|\n"
                "| Brand | Model 4 | | CAT-1 | inside | in-class-candidate | target | | | source | 2026-08-13 | |\n"
            )
            registry = root / "registry.json"
            registry.write_text(json.dumps(["Brand Model 4 PU / 12345"]))
            result = run_script("backtest_registry.py", "--inventory", str(inventory), "--registry", str(registry))
            payload = json_output(result)
            self.assertEqual(payload["recovered_enumerated"], 1)

    def test_backtest_rejects_a_registry_with_no_model_rows(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory = root / "inventory.md"
            inventory.write_text(
                "<!-- research-purchase:section=model-coverage -->\n"
                "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|\n"
                "| Brand | Model 4 | | CAT-1 | inside | in-class-candidate | target | | | source | 2026-08-13 | |\n"
            )
            registry = root / "not-a-registry.md"
            registry.write_text("# Back-test result\n\n69 of 97 recovered.\n")
            result = run_script(
                "backtest_registry.py",
                "--inventory",
                str(inventory),
                "--registry",
                str(registry),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("registry contains no model rows", result.stderr)


if __name__ == "__main__":
    unittest.main()
