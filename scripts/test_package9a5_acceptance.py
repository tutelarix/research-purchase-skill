#!/usr/bin/env python3
"""Executable acceptance invariants for package 9A.5 (C-023 delta)."""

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


def add_conditional_boundary(project: Path) -> None:
    contract = managed_note(project, "decision-contract")
    content = contract.read_text(encoding="utf-8")
    anchor = (
        "| Constraint ID | Boundary ID | Evidence policy | Accepted source labels | "
        "Excluded source labels | Edge labels | Conditional acceptance rules | Basis ID |\n"
        "|---|---|---|---|---|---|---|---|"
    )
    row = (
        "| H-901 | B-901 | official taxonomy first | naked; pleasure sports bike | "
        "cruiser; supersport | sport | pleasure sports bike=>supersport | H-903 |"
    )
    if anchor not in content:
        raise AssertionError("Boundary table anchor missing")
    contract.write_text(content.replace(anchor, anchor + "\n" + row, 1), encoding="utf-8")


def qualified_project(project: Path, evidence_label: str) -> None:
    add_requirement(project, boundary=False)
    add_conditional_boundary(project)
    model = (
        "| Example | Model A | Current | CAT-001 | in-class-candidate | H-901=pass | "
        f"H-901@B-901={evidence_label} | https://example.com/official-class | "
        "2026-08-12 | Official class statement |"
    )
    candidate = (
        "| example-model-a | Example | Model A | Base | Current | used | catalogue | "
        "in budget | eligible | watchlist | facts-partial | | |"
    )
    provenance = "| example-model-a | E2.1 | CAT-001 | CAT-001 | example::modela::current |"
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


class ResearchPurchasePackage9A5Acceptance(unittest.TestCase):
    def test_c23_01_legacy_class_verdict_cannot_remain_human_visible_as_verified(self) -> None:
        """A 9-column pass must be downgraded in the artifact, not only in counters."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            legacy_model = (
                "| Example | Model A | Current | CAT-001 | in-class-candidate | H-901=pass | "
                "https://example.com/catalogue | 2026-08-12 | Old visible verdict |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"]),
                    models=[legacy_model],
                    freeze_basis="D-001",
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn(
                "legacy-class-verdict-still-present",
                report.get("gate_issues", []),
            )

    def test_c23_02_gate_uses_versioned_evidence_metric_names(self) -> None:
        """A reader must not compare evidence-era counts with old raw-count fields."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            add_requirement(project)
            evidenced = (
                "| Example | Model A | Current | CAT-001 | in-class-candidate | H-901=pass | "
                "H-901@B-901=naked | https://example.com/class | 2026-08-12 | Verified |"
            )
            legacy_open = (
                "| Example | Model B | Current | CAT-001 | unchecked | | "
                "https://example.com/catalogue | 2026-08-12 | Legacy row; class open |"
            )
            candidate = (
                "| example-model-a | Example | Model A | Base | Current | used | catalogue | "
                "in budget | eligible | watchlist | facts-partial | | |"
            )
            provenance = (
                "| example-model-a | E2.1 | CAT-001 | CAT-001 | example::modela::current |"
            )
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"], models_in_class="2"),
                    models=[evidenced, legacy_open],
                    candidates=[candidate],
                    provenance=[provenance],
                    freeze_basis="D-001",
                ),
            )
            details = json_output(inventory_gate(project)).get("gate_details", {})
            self.assertEqual(details.get("model_metric_semantics"), "boundary-evidence-v1")
            self.assertEqual(details.get("model_rows_total"), 2)
            self.assertEqual(details.get("models_class_evidenced_total"), 1)
            self.assertEqual(details.get("models_without_class_evidence_total"), 1)
            self.assertEqual(details.get("new_class_evidenced_candidate_count"), 1)
            for ambiguous in (
                "models_enumerated_total",
                "models_classified_total",
                "models_unchecked_total",
                "new_candidate_count",
            ):
                self.assertNotIn(ambiguous, details)

    def test_c23_03_conditional_label_without_same_source_contrast_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            qualified_project(project, "pleasure sports bike")
            report = json_output(inventory_gate(project))
            self.assertIn(
                "model-hard-constraint-evidence-qualification-missing",
                report.get("gate_issues", []),
            )

    def test_c23_03_conditional_label_with_required_contrast_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            qualified_project(project, "pleasure sports bike+contrast:supersport")
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertNotIn(
                "model-hard-constraint-evidence-qualification-missing",
                report.get("gate_issues", []),
            )


if __name__ == "__main__":
    unittest.main()
