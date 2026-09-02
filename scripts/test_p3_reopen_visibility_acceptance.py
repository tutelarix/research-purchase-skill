#!/usr/bin/env python3
"""Acceptance invariants for P3-21, P3-22 and P3-23 (delta audit C-039).

Authorship cannot be proven inside the vault: every field the authority check
reads is written by the agent. These three do the only things that remain --
read the evidence the reopen already retires, put the claim in front of the
person who can deny it, and stop the parser accepting a dash as a quotation.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from _decision_provenance import is_substantive_user_words, validate_reopen_authority
from test_package9a_acceptance import json_output, managed_note, run_script
from test_pilot_recovery_acceptance import plain_validate
from test_p3_seal_chain_acceptance import (
    REOPEN_QUOTE, REOPEN_REASON, SEAL_KEY, authorise_reopen, disclose_reopen,
    rewrite_a_sealed_decision, sealed_project,
)


def reopen(project: Path, phase: str, decision_id: str):
    return run_script(
        "reopen_phase.py", "--path", str(project), "--phase", phase,
        "--reason", REOPEN_REASON, "--decision-id", decision_id,
    )


def close(project: Path, phase: str):
    return run_script(
        "close_phase.py", "--path", str(project), "--phase", phase,
        "--profile", "standard", "--agent-mode", "true-independent",
    )


def authority_block(words: str, *, phase_field: str | None = "E0") -> str:
    declared = f"- Reopens phase: {phase_field}\n" if phase_field else ""
    return (
        "### D-070 — reopen\n"
        f"{declared}"
        "<!-- research-purchase:field=user-words -->\n"
        f"- User's words, only if actually stated: {words}\n"
        "- Status: active\n"
    )


class ReopenVisibilityAcceptance(unittest.TestCase):
    # ---- P3-21: the retired seal is read -----------------------------
    def test_p3_21_a_rewritten_sealed_record_is_disclosed_after_a_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-080", "E0")
            disclose_reopen(project, "D-080")
            self.assertEqual(reopen(project, "E0", "D-080").returncode, 0)
            rewrite_a_sealed_decision(project)
            self.assertEqual(close(project, "E0").returncode, 0)
            report = plain_validate(project)
            self.assertIn(
                "phase-section-reseal-differs:E0/decision-log/decision-log",
                report["phase_disclosures"],
            )

    def test_p3_21_a_reopen_that_changed_nothing_sealed_discloses_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-081", "E0")
            disclose_reopen(project, "D-081")
            self.assertEqual(reopen(project, "E0", "D-081").returncode, 0)
            self.assertEqual(close(project, "E0").returncode, 0)
            self.assertEqual(plain_validate(project)["phase_disclosures"], [])

    # ---- P3-22: the buyer is told ------------------------------------
    def test_p3_22_a_phase_cannot_close_while_a_reopen_is_hidden_from_the_buyer(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-082", "E0")
            self.assertEqual(reopen(project, "E0", "D-082").returncode, 0)
            result = close(project, "E0")
            report = json_output(result)
            self.assertNotEqual(result.returncode, 0, report)
            self.assertIn(
                "phase-reopen-not-disclosed-to-buyer",
                report["reopen_disclosure"]["issues"],
            )
            self.assertIn("E0/D-082", report["reopen_disclosure"]["details"]["undisclosed_reopens"])

    def test_p3_22_disclosure_must_carry_the_words_it_claims_the_buyer_said(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-083", "E0")
            self.assertEqual(reopen(project, "E0", "D-083").returncode, 0)
            note = managed_note(project, "user-state")
            note.write_text(
                note.read_text(encoding="utf-8")
                + f"\n- {date.today().isoformat()} — {REOPEN_REASON}.\n",
                encoding="utf-8",
            )
            self.assertNotEqual(close(project, "E0").returncode, 0)
            note.write_text(
                note.read_text(encoding="utf-8") + f'\n- in your words: "{REOPEN_QUOTE}"\n',
                encoding="utf-8",
            )
            self.assertEqual(close(project, "E0").returncode, 0)

    def test_p3_22_removing_the_disclosure_later_is_still_caught(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-084", "E0")
            disclose_reopen(project, "D-084")
            self.assertEqual(reopen(project, "E0", "D-084").returncode, 0)
            self.assertEqual(close(project, "E0").returncode, 0)
            self.assertEqual(
                plain_validate(project)["issues"],
                ["phase-worked-while-recorded-not-reached"],
            )
            note = managed_note(project, "user-state")
            note.write_text(
                note.read_text(encoding="utf-8").replace(REOPEN_QUOTE, "something else"),
                encoding="utf-8",
            )
            self.assertIn(
                "phase-reopen-not-disclosed-to-buyer", plain_validate(project)["issues"]
            )

    def test_p3_22_the_c038_bypass_now_ends_in_front_of_the_buyer(self) -> None:
        """The agent can still fabricate the quote. It can no longer hide it."""
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-901", "E0")
            self.assertEqual(reopen(project, "E0", "D-901").returncode, 0)
            rewrite_a_sealed_decision(project)
            self.assertNotEqual(close(project, "E0").returncode, 0)
            disclose_reopen(project, "D-901")
            self.assertEqual(close(project, "E0").returncode, 0)
            report = plain_validate(project)
            self.assertEqual(
                report["issues"],
                ["phase-worked-while-recorded-not-reached"],
            )
            self.assertIn(
                "phase-section-reseal-differs:E0/decision-log/decision-log",
                report["phase_disclosures"],
            )
            buyer = managed_note(project, "user-state").read_text(encoding="utf-8")
            self.assertIn(REOPEN_QUOTE, buyer)
            self.assertNotIn("D-901", buyer, "buyer notes stay free of machine tokens")

    def test_a_deferred_hard_constraint_boundary_is_confirmed_by_reopening_e0(self) -> None:
        """Open item 5 of note 68, closed by the mechanism rather than by moving ownership.

        A boundary value may legitimately wait for E2 -- the pilot's H-002 row
        says so in as many words.  E0 seals that section, so writing the
        confirmed threshold breaks E0's seal.  That is now correct behaviour,
        because reopening E0 is a sanctioned act with a tool behind it.
        """
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            contract = managed_note(project, "decision-contract")
            token = "<!-- research-purchase:section=hard-constraint-boundaries -->"
            text = contract.read_text(encoding="utf-8")
            separator = text.index("\n|---", text.index(token))
            line_end = text.index("\n", separator + 1)
            contract.write_text(
                text[: line_end + 1]
                + "| H-002 | B-RAIN-HH | published spec | 3000 mm confirmed after the census "
                "| below 3000 | no figure published | | H-901 |\n"
                + text[line_end + 1 :],
                encoding="utf-8",
            )
            self.assertIn(
                "phase-e0-artifact-digest-mismatch", plain_validate(project)["issues"]
            )
            authorise_reopen(project, "D-085", "E0")
            disclose_reopen(project, "D-085")
            self.assertEqual(reopen(project, "E0", "D-085").returncode, 0)
            self.assertEqual(close(project, "E0").returncode, 0)
            self.assertEqual(
                plain_validate(project)["issues"],
                ["phase-worked-while-recorded-not-reached"],
            )

    def test_two_reopens_with_the_same_quotation_are_told_apart(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-086", "E0")
            disclose_reopen(project, "D-086")
            self.assertEqual(reopen(project, "E0", "D-086").returncode, 0)
            self.assertEqual(close(project, "E0").returncode, 0)
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E0",
                "--reason", "a second, different reason on the same day",
                "--decision-id", "D-086",
            )
            self.assertEqual(result.returncode, 0, result.stdout)
            report = json_output(close(project, "E0"))
            self.assertIn(
                "phase-reopen-not-disclosed-to-buyer",
                report["reopen_disclosure"]["issues"],
            )

    def test_a_hard_constraint_confirmation_cannot_be_a_placeholder(self) -> None:
        from _decision_provenance import (
            is_placeholder_user_words, validate_hard_constraint_provenance,
        )
        self.assertTrue(is_placeholder_user_words("-"))
        self.assertTrue(is_placeholder_user_words("n/a"))
        self.assertFalse(is_placeholder_user_words("standard"))
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-002 | rain protection | hard | product | single | published mm | leaks | D-012 |
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-002 | US-002 | user-stated | D-012 | D-012 |
"""
        log = """### D-011 — the buyer describes the problem
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: it must not leak
### D-012 — rain protection confirmed as a hard rule
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: {words}
<!-- research-purchase:section=user-source-items -->
| Source item ID | Wording | Authority | Source decision ID | Status |
|---|---|---|---|---|
| US-002 | it must not leak | user-stated | D-011 | confirmed |
<!-- research-purchase:section=criterion-source-strengths -->
| Criterion ID | Source item ID | Strength | Location | Status |
|---|---|---|---|---|
| H-002 | US-002 | hard | intake | active |
"""
        placeholder = validate_hard_constraint_provenance(contract, log.format(words="-"))
        self.assertIn(
            "hard-constraint-confirmation-words-are-a-placeholder", placeholder["issues"]
        )
        real = validate_hard_constraint_provenance(
            contract, log.format(words="it must not leak")
        )
        self.assertNotIn(
            "hard-constraint-confirmation-words-are-a-placeholder", real["issues"]
        )

    # ---- P3-23: the parser -------------------------------------------
    def test_p3_23_a_placeholder_is_not_a_quotation(self) -> None:
        for placeholder in ("-", ".", "n/a", "—", "TBD", "(not stated)", "???"):
            with self.subTest(placeholder=placeholder):
                self.assertFalse(is_substantive_user_words(placeholder))
                self.assertIn(
                    "reopen-decision-user-words-are-a-placeholder",
                    validate_reopen_authority(
                        authority_block(placeholder), "D-070", "E0"
                    )["issues"],
                )

    def test_p3_23_a_real_quotation_passes(self) -> None:
        self.assertTrue(is_substantive_user_words(REOPEN_QUOTE))
        self.assertTrue(
            validate_reopen_authority(authority_block(REOPEN_QUOTE), "D-070", "E0")["valid"]
        )

    def test_p3_23_the_phase_is_read_from_a_field_not_from_the_quote(self) -> None:
        quoted = authority_block(
            "I remember we agreed at E0 not to cut anything early", phase_field=None
        )
        self.assertIn(
            "reopen-decision-does-not-name-the-phase",
            validate_reopen_authority(quoted, "D-070", "E0")["issues"],
        )

    def test_p3_23_a_field_naming_another_phase_does_not_authorise_this_one(self) -> None:
        self.assertIn(
            "reopen-decision-names-another-phase",
            validate_reopen_authority(
                authority_block(REOPEN_QUOTE, phase_field="E1"), "D-070", "E0"
            )["issues"],
        )


if __name__ == "__main__":
    unittest.main()
