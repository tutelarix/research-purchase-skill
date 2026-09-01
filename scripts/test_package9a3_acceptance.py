#!/usr/bin/env python3
"""Executable acceptance invariants for package 9A.3 (C-021 delta)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_package9a_acceptance import (
    catalogue_rows,
    create_project,
    inventory_document,
    inventory_gate,
    json_output,
    managed_note,
    write_inventory,
)


def add_requirement(project: Path, *, boundary: bool = True) -> None:
    contract = managed_note(project, "decision-contract")
    content = contract.read_text(encoding="utf-8")
    anchor = (
        "| Constraint ID | Requirement | Type: hard / soft-threshold / preference / "
        "context / residual-bonus / non-functional-constraint | Constraint kind: "
        "product / non-functional / availability / price | Field cardinality: single / "
        "multi / n/a | Boundary | Why | Activation / decision ID |\n"
        "|---|---|---|---|---|---|---|---|"
    )
    replacement = (
        anchor
        + "\n| H-901 | Not a cruiser | hard | product | single | class | fixture | D-001 |"
    )
    if anchor not in content:
        raise AssertionError("Requirements table anchor missing")
    content = content.replace(anchor, replacement, 1)
    impact_anchor = (
        "| Constraint ID | Before count | After count | Strongest lost option / none | "
        "Decision ID | Status |\n"
        "|---|---:|---:|---|---|---|"
    )
    if impact_anchor not in content:
        raise AssertionError("Hard-impact table anchor missing")
    content = content.replace(
        impact_anchor,
        impact_anchor + "\n| H-901 | 10 | 8 | none | D-001 | confirmed |",
        1,
    )
    if boundary:
        boundary_separator = (
            "| Constraint ID | Boundary ID | Evidence policy | Accepted source labels | "
            "Excluded source labels | Edge labels | Conditional acceptance rules | Basis ID |\n"
            "|---|---|---|---|---|---|---|---|"
        )
        boundary_row = (
            "| H-901 | B-901 | official taxonomy first | naked; roadster | cruiser | "
            "unclear | | D-001 |"
        )
        if boundary_separator not in content:
            raise AssertionError("Boundary table anchor missing")
        content = content.replace(
            boundary_separator,
            boundary_separator + "\n" + boundary_row,
            1,
        )
    contract.write_text(content, encoding="utf-8")


class ResearchPurchasePackage9A3Acceptance(unittest.TestCase):
    def test_c21_01_excluded_candidate_is_checked_without_model_catalogue_row(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            candidate = (
                "| benelli-leoncino | Benelli | Leoncino 500 | Base | Current | used | "
                "retail | in budget | excluded | target | ready-to-score | | free-text origin claim |"
            )
            provenance = "| benelli-leoncino | E2 | S-01 | | benelli::leoncino500 |"
            write_inventory(
                project,
                inventory_document(
                    ["Benelli"],
                    catalogue=catalogue_rows(
                        ["Benelli"],
                        access="blocked-other",
                        models_in_class="0",
                        reason="Official catalogue blocked",
                    ),
                    candidates=[candidate],
                    provenance=[provenance],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn(
                "candidate-excluded-without-verified-constraint",
                report.get("gate_issues", []),
            )

    def test_c21_02_in_class_requires_structured_hard_product_check(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            model = (
                "| Example | Grand Tourer | CAT-001 | in-class-candidate | Official | "
                "2026-08-12 | Agent selected it after filtering |"
            )
            candidate = (
                "| example-grand-tourer | Example | Grand Tourer | Base | Current | new | "
                "catalog | above budget | pending-verification | discovered | | |"
            )
            provenance = (
                "| example-grand-tourer | E2.1 | CAT-001 | CAT-001 | "
                "example::grandtourer |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[model],
                    candidates=[candidate],
                    provenance=[provenance],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn(
                "in-class-model-hard-constraints-unchecked",
                report.get("gate_issues", []),
            )

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            model = (
                "| Example | Practical Roadster | | CAT-001 | in-class-candidate | "
                "H-901=pass | H-901@B-901=roadster | Official | 2026-08-12 | Hard class checked |"
            )
            candidate = (
                "| example-roadster | Example | Practical Roadster | Base | | new | "
                "catalog | price unknown | pending-verification | target | discovered | | "
                "E2.1 discovery |"
            )
            provenance = (
                "| example-roadster | E2.1 | CAT-001 | CAT-001 | "
                "example::practicalroadster |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[model],
                    candidates=[candidate],
                    provenance=[provenance],
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            details = report.get("gate_details", {})
            self.assertEqual(details.get("new_class_evidenced_candidate_count"), 1)
            self.assertEqual(
                details.get("new_target_class_evidenced_candidate_count"), 1
            )
            self.assertEqual(
                details.get("new_watchlist_class_evidenced_candidate_count"), 0
            )
            self.assertEqual(
                details.get("new_not_prioritized_class_evidenced_candidate_count"), 0
            )

    def test_c21_03_not_published_claim_does_not_create_a_fake_lower_bound(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            catalogue = catalogue_rows(
                ["No Counter Motors"], models_in_class="not-published",
                reason="pages: all catalogue pages; cross-check: retailer category; no independent total",
            )
            model = (
                "| No Counter Motors | Model A | CAT-001 | out-of-class | Official | "
                "2026-08-12 | H-901: cruiser |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["No Counter Motors"],
                    catalogue=catalogue,
                    models=[model],
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            coverage = report.get("gate_details", {}).get("per_brand_model_coverage", [])
            self.assertEqual(
                coverage,
                [
                    {
                        "brand": "No Counter Motors",
                        "model_coverage_fraction": "1/not-published",
                    }
                ],
            )

    def test_c21_04_eligibility_is_normalized_then_validated(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            model = (
                "| Format Maker | Model A | CAT-001 | in-class-candidate | Official | "
                "2026-08-12 | Checked |"
            )
            candidate = (
                "| M-001 | Format Maker | Model A | Base | Current | new | catalog | "
                "unknown | **eligible** | discovered | | |"
            )
            provenance = "| M-001 | E2.1 | CAT-001 | CAT-001 | format::modela |"
            write_inventory(
                project,
                inventory_document(
                    ["Format Maker"],
                    catalogue=catalogue_rows(["Format Maker"]),
                    models=[model],
                    candidates=[candidate],
                    provenance=[provenance],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertNotIn(
                "candidate-excluded-without-verified-constraint",
                report.get("gate_issues", []),
            )
            self.assertNotIn("candidate-eligibility-invalid", report.get("gate_issues", []))

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            candidate = (
                "| M-001 | Format Maker | Model A | Base | Current | new | catalog | "
                "unknown | maybe | target | discovered | | |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["Format Maker"],
                    catalogue=catalogue_rows(
                        ["Format Maker"],
                        access="blocked-other",
                        models_in_class="0",
                        reason="Blocked",
                    ),
                    candidates=[candidate],
                    provenance=[
                        "| M-001 | E2 | S-01 | | format::modela |"
                    ],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn("candidate-eligibility-invalid", report.get("gate_issues", []))


if __name__ == "__main__":
    unittest.main()
