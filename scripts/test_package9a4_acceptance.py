#!/usr/bin/env python3
"""Executable acceptance invariants for package 9A.4 (C-022 delta)."""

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
from test_package9a3_acceptance import add_requirement


def add_boundary(project: Path) -> None:
    contract = managed_note(project, "decision-contract")
    content = contract.read_text(encoding="utf-8")
    old = (
        "| H-901 | B-901 | official taxonomy first | naked; roadster | cruiser | "
        "unclear | | D-001 |"
    )
    new = (
        "| H-901 | B-901 | official taxonomy first | naked; roadster; standard | "
        "cruiser; bagger; supermoto; sport | streetfighter | | H-903 |"
    )
    if old not in content:
        raise AssertionError("Fixture boundary row missing")
    contract.write_text(content.replace(old, new, 1), encoding="utf-8")


def model_row(*, result: str, evidence: str, status: str = "in-class-candidate") -> str:
    return (
        f"| Example | Model A | | CAT-001 | {status} | {result} | {evidence} | "
        "https://example.com/official-category | 2026-08-12 | Official category page |"
    )


class ResearchPurchasePackage9A4Acceptance(unittest.TestCase):
    def test_c22_01_class_result_requires_boundary_and_reproducible_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project, boundary=False)
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[model_row(result="H-901=pass", evidence="")],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn("hard-constraint-boundary-missing", report.get("gate_issues", []))
            self.assertIn("model-hard-constraint-evidence-missing", report.get("gate_issues", []))

    def test_c22_01_evidence_label_must_match_the_boundary_side(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            add_boundary(project)
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[
                        model_row(
                            result="H-901=pass",
                            evidence="H-901@B-901=bagger",
                        )
                    ],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn("model-hard-constraint-evidence-mismatch", report.get("gate_issues", []))

    def test_c22_01_matching_boundary_evidence_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            add_boundary(project)
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[
                        model_row(
                            result="H-901=pass",
                            evidence="H-901@B-901=naked",
                        )
                    ],
                    candidates=[
                        "| example-model-a | Example | Model A | Base | | new | catalogue | "
                        "unknown | pending-verification | watchlist | discovered | | |"
                    ],
                    provenance=[
                        "| example-model-a | E2.1 | CAT-001 | CAT-001 | example::modela |"
                    ],
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertNotIn("model-hard-constraint-evidence-missing", report.get("gate_issues", []))
            self.assertNotIn("model-hard-constraint-evidence-mismatch", report.get("gate_issues", []))
            self.assertNotIn("model-coverage-row-invalid", report.get("gate_issues", []))
            self.assertTrue(report.get("gate_provisional"), report)

    def test_c22_01_target_requires_reproducible_class_evidence_before_e3(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            add_boundary(project)
            candidate = (
                "| old-target | Example | Model A | Base | Current | used | catalog | "
                "in budget | eligible | target | facts-partial | | |"
            )
            provenance = "| old-target | E2 | S-01 | | example::modela |"
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(
                        ["Example"], access="channel-not-enumerable", models_in_class="0",
                        reason="Official catalogue could not be enumerated",
                    ),
                    models=[
                        "| Example | Model A | Current | CAT-001 | in-class-candidate | "
                        "H-901=pass | https://example.com/old-classification | 2026-08-12 | "
                        "Legacy row without boundary evidence |"
                    ],
                    candidates=[candidate],
                    provenance=[provenance],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn("target-hard-class-evidence-missing", report.get("gate_issues", []))
            self.assertEqual(
                report.get("gate_details", {}).get(
                    "legacy_model_rows_without_boundary_evidence"
                ),
                1,
            )

    def test_c22_02_not_published_needs_reason_and_visibility(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            catalogue = catalogue_rows(["Example"], models_in_class="not-published")
            row = catalogue[0].rsplit(" |", 1)[0].rsplit(" |", 1)[0] + " | |"
            write_inventory(project, inventory_document(["Example"], catalogue=[row]))
            report = json_output(inventory_gate(project))
            self.assertIn("model-catalogue-not-published-without-reason", report.get("gate_issues", []))
            self.assertEqual(
                report.get("gate_details", {}).get("catalogues_with_published_claim"),
                "0/1",
            )


if __name__ == "__main__":
    unittest.main()
