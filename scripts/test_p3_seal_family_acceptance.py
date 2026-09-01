#!/usr/bin/env python3
"""Acceptance invariants for the rest of the C-038 work order: A-3, A-4, A-5.

A-1 and A-2 are covered in `test_p3_seal_chain_acceptance.py`, next to the
attacks they answer.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _decision_provenance import validate_decision_supersession
from _phase_contract import (
    PHASE_SECTION_OWNERS, _looks_like_english_template, document_digest,
    phase_document_projection,
)
from _process_contract import validate_intake_review
from _project_manifest import TEMPLATE_DIRECTORY
from test_package9a_acceptance import json_output, managed_note, run_script
from test_pilot_recovery_acceptance import complete_e0, init_standard
from test_p3_seal_totality_acceptance import blank_section_table, close_e0

SHORTLIST_TEMPLATE = TEMPLATE_DIRECTORY / "user" / "39 — Profiles and shortlist.md"


def decision(identifier: str, title: str, *, words: str = "", status: str = "active",
             links: str = "") -> str:
    said = (
        "<!-- research-purchase:field=user-words -->\n"
        f"- User's words, only if actually stated: {words}\n" if words else ""
    )
    return (
        f"### {identifier} — {title}\n\n{said}"
        f"- Status: {status}\n- Links / supersedes: {links}\n"
    )


class SealFamilyAcceptance(unittest.TestCase):
    # ---- A-3 / P3-20 -------------------------------------------------
    def test_a3_an_undeclared_reversal_is_named(self) -> None:
        log = (
            decision("D-012", "rain protection is hard, H-002", words="it must not leak")
            + decision("D-093", "H-002 is no longer a requirement")
        )
        self.assertIn(
            "decision-contradiction-undeclared",
            validate_decision_supersession(log)["issues"],
        )

    def test_a3_a_decision_about_another_criterion_is_clean(self) -> None:
        log = (
            decision("D-012", "rain protection is hard, H-002", words="it must not leak")
            + decision("D-094", "packed weight H-005 should rank, not remove")
        )
        self.assertTrue(
            validate_decision_supersession(log)["valid"],
            validate_decision_supersession(log)["issues"],
        )

    def test_a3_an_explicit_non_supersession_is_clean(self) -> None:
        log = (
            decision("D-012", "rain protection is hard, H-002", words="it must not leak")
            + decision(
                "D-095", "H-002 measurement method noted",
                links="no-supersede: D-012",
            )
        )
        self.assertTrue(
            validate_decision_supersession(log)["valid"],
            validate_decision_supersession(log)["issues"],
        )

    def test_a3_a_declared_supersession_is_still_clean(self) -> None:
        log = (
            decision(
                "D-012", "rain protection is hard, H-002",
                words="it must not leak", status="superseded",
            )
            + decision(
                "D-096", "H-002 relaxed after seeing the market",
                words="fine, drop it to soft", links="D-012",
            )
        )
        self.assertTrue(
            validate_decision_supersession(log)["valid"],
            validate_decision_supersession(log)["issues"],
        )

    def test_a3_a_decision_block_stops_at_the_next_section(self) -> None:
        """Found while rehearsing the migration, not by the audit.

        A block used to run to the next `###` heading only, so the last
        decision in a log swallowed the source-item and criterion-strength
        tables and was read as having named every ID in them -- which made the
        contradiction rule fire on an honest log.
        """
        from _decision_provenance import _decision_blocks
        log = (
            decision("D-017", "hard rain rule H-002", words="it must not leak")
            + "<!-- research-purchase:section=criterion-source-strengths -->\n"
            "| Criterion ID | Source item ID | Strength | Location | Status |\n"
            "|---|---|---|---|---|\n| H-005 | US-001 | soft | intake | active |\n"
        )
        self.assertNotIn("H-005", _decision_blocks(log)["D-017"])
        self.assertTrue(
            validate_decision_supersession(log)["valid"],
            validate_decision_supersession(log)["issues"],
        )

    # ---- A-4 ---------------------------------------------------------
    def test_a4_the_buyer_shortlist_note_is_split_by_phase(self) -> None:
        self.assertEqual(
            PHASE_SECTION_OWNERS["E4"]["user-shortlist"], ("shortlist-view",)
        )
        self.assertEqual(
            PHASE_SECTION_OWNERS["E5"]["user-shortlist"], ("narrowing-view",)
        )

    def test_a4_e5_writing_its_own_section_leaves_the_e4_digest_alone(self) -> None:
        template = SHORTLIST_TEMPLATE.read_text(encoding="utf-8")
        before = document_digest(
            phase_document_projection(template, "E4", "user-shortlist")
        )
        after_e5 = template.replace(
            "| Round | What became attractive, irritating, or newly important | What it changed |\n|---|---|---|",
            "| Round | What became attractive, irritating, or newly important | What it changed |\n"
            "|---|---|---|\n| 1 | vestibule matters more than weight | dropped two models |",
            1,
        )
        self.assertNotEqual(after_e5, template, "fixture: narrowing table not found")
        self.assertEqual(
            before,
            document_digest(phase_document_projection(after_e5, "E4", "user-shortlist")),
        )

    def test_a4_english_left_in_the_closing_phase_own_section_still_blocks(self) -> None:
        template = SHORTLIST_TEMPLATE.read_text(encoding="utf-8")
        untouched = phase_document_projection(template, "E4", "user-shortlist")
        reference = phase_document_projection(template, "E4", "user-shortlist")
        self.assertTrue(_looks_like_english_template(untouched, reference))
        localized = template.replace(
            "## Main conclusion", "## Holovnyi vysnovok", 1
        ).replace(
            "- The shortlist contains different ways to solve the task, not just neighboring score ranks.",
            "- Korotkyi spysok mistyt rizni sposoby rozviazaty zadachu.", 1,
        ).replace("## Profiles", "## Profili", 1).replace(
            "## Prices and category results", "## Tsiny ta rezultaty za katehoriiamy", 1
        )
        self.assertFalse(
            _looks_like_english_template(
                phase_document_projection(localized, "E4", "user-shortlist"), reference
            )
        )

    # ---- A-5 ---------------------------------------------------------
    def test_a5_e0_cannot_close_with_a_template_coverage_contract(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                blank_section_table(
                    contract.read_text(encoding="utf-8"), "coverage-contract"
                ),
                encoding="utf-8",
            )
            result = close_e0(project)
            report = json_output(result)
            self.assertNotEqual(result.returncode, 0, report)
            self.assertIn(
                "intake-coverage-contract-incomplete", report["gate_result"]["issues"]
            )

    def test_a5_filling_by_appending_leaves_every_field_twice(self) -> None:
        contract = """<!-- research-purchase:section=coverage-contract -->
| Field | Value |
|---|---|
| Market | |
| Market | EU |
"""
        report = validate_intake_review(contract, "", "### D-001\nok", "single-pass")
        self.assertIn("intake-coverage-contract-duplicate-field", report["issues"])

    def test_a5_guard_a_deferred_hard_constraint_boundary_still_closes(self) -> None:
        """The boundary value may legitimately wait for E2; the freeze gate owns that."""
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            contract = managed_note(project, "decision-contract")
            self.assertIn(
                "<!-- research-purchase:section=hard-constraint-boundaries -->",
                contract.read_text(encoding="utf-8"),
            )
            result = close_e0(project)
            self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
