#!/usr/bin/env python3
"""Acceptance invariants for P3-15, P3-16 and P3-17 (delta audit C-037).

One sentence from three sides: a digest is a byte-level device, and everything
that gives those bytes meaning sits outside it -- the ledger that records the
seal, the frame around the sealed records, and the workflow act that would let
a record legally change.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from _decision_provenance import validate_decision_supersession
from _phase_contract import document_digest, section_prefix_digest
from test_package9a_acceptance import json_output, managed_note, run_script
from test_pilot_recovery_acceptance import plain_validate
from test_p3_phase_section_acceptance import append_to_section, close_e1, one_merge_project

SEAL_KEY = "| E0 | decision-log | decision-log |"
REOPEN_QUOTE = "reopen it, I got the tent size wrong and want another look"
REOPEN_REASON = "buyer asked for another look"


def sealed_project(root: Path) -> Path:
    """E0 and E1 closed, so E0's seal rows are chained into E1's digest."""
    project = one_merge_project(root, localize_later_phases=True)
    result = close_e1(project)
    if result.returncode:
        raise AssertionError(result.stdout)
    return project


def seal_row(project: Path) -> str:
    state = managed_note(project, "state").read_text(encoding="utf-8")
    rows = [line for line in state.splitlines() if line.startswith(SEAL_KEY)]
    if len(rows) != 1:
        raise AssertionError(f"expected one E0 decision-log seal row, found {rows}")
    return rows[0]


def authorise_reopen(
    project: Path, decision_id: str, phase: str, *, words: bool = True, name: bool = True
) -> None:
    """Append the buyer decision that authorises reopening one phase."""
    said = (
        "<!-- research-purchase:field=user-words -->\n"
        f"- User's words, only if actually stated: {REOPEN_QUOTE}\n"
        if words else ""
    )
    declared = f"- Reopens phase: {phase}\n" if name else ""
    log = managed_note(project, "decision-log")
    log.write_text(
        append_to_section(
            log.read_text(encoding="utf-8"), "decision-log",
            f"### {decision_id} — reopen after a new eligible candidate\n\n"
            f"{declared}{said}- Status: active\n- Links / supersedes:\n",
        ),
        encoding="utf-8",
    )


def disclose_reopen(project: Path, decision_id: str) -> None:
    """Put the reopen in front of the buyer, which is what lets them deny it."""
    note = managed_note(project, "user-state")
    note.write_text(
        note.read_text(encoding="utf-8")
        + f"\n## Reopened work\n\n- {date.today().isoformat()} — {REOPEN_REASON}; "
        f"in your words: \"{REOPEN_QUOTE}\"\n",
        encoding="utf-8",
    )


def rewrite_a_sealed_decision(project: Path) -> str:
    log = managed_note(project, "decision-log")
    text = log.read_text(encoding="utf-8")
    tampered = text.replace("### D-001", "### D-001 rewritten after the seal", 1)
    if tampered == text:
        raise AssertionError("fixture: no D-001 block to tamper with")
    log.write_text(tampered, encoding="utf-8")
    return tampered


def replace_seal_row(project: Path, new_row: str) -> None:
    state = managed_note(project, "state")
    state.write_text(
        state.read_text(encoding="utf-8").replace(seal_row(project), new_row), encoding="utf-8"
    )


class SealChainAcceptance(unittest.TestCase):
    # ---- P3-15: the ledger that records the seal ---------------------
    def test_p3_15_restamping_the_seal_breaks_the_next_phase(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            self.assertEqual(plain_validate(project)["issues"], [])
            tampered = rewrite_a_sealed_decision(project)
            entries = int(seal_row(project).split("|")[4].strip())
            replace_seal_row(project, (
                f"{SEAL_KEY} {entries} | "
                f"{section_prefix_digest(tampered, 'decision-log', entries)} |"
            ))
            self.assertIn(
                "phase-e1-artifact-digest-mismatch", plain_validate(project)["issues"]
            )

    def test_p3_15_zeroing_the_entry_count_breaks_the_next_phase(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            rewrite_a_sealed_decision(project)
            replace_seal_row(project, f"{SEAL_KEY} 0 | {document_digest('')} |")
            self.assertIn(
                "phase-e1-artifact-digest-mismatch", plain_validate(project)["issues"]
            )

    def test_p3_15_deleting_a_seal_row_is_an_issue_not_a_warning(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            rewrite_a_sealed_decision(project)
            state = managed_note(project, "state")
            state.write_text(
                state.read_text(encoding="utf-8").replace(seal_row(project) + "\n", ""),
                encoding="utf-8",
            )
            report = plain_validate(project)
            self.assertIn("phase-e0-section-seal-missing", report["issues"])
            self.assertFalse(report["valid"])

    def test_p3_15_a_shrunken_row_cannot_supersede_the_real_seal(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            rewrite_a_sealed_decision(project)
            row = seal_row(project)
            replace_seal_row(project, f"{row}\n{SEAL_KEY} 0 | {document_digest('')} |")
            self.assertIn(
                "phase-section-seal-count-decreased", plain_validate(project)["issues"]
            )

    def test_p3_15_guard_a_legitimate_append_stays_clean(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            log = managed_note(project, "decision-log")
            log.write_text(
                append_to_section(
                    log.read_text(encoding="utf-8"), "decision-log",
                    "### D-050 -- buyer widened the market\n\n- Status: active\n",
                ),
                encoding="utf-8",
            )
            self.assertEqual(plain_validate(project)["issues"], [])

    # ---- P3-16: the frame around the records -------------------------
    def test_p3_16_rewriting_the_section_prose_breaks_the_seal(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            log = managed_note(project, "decision-log")
            log.write_text(
                log.read_text(encoding="utf-8").replace(
                    "## Decision log",
                    "## Decision log (records below are illustrative only)", 1,
                ),
                encoding="utf-8",
            )
            self.assertIn(
                "phase-e0-section-seal-mismatch", plain_validate(project)["issues"]
            )

    def test_p3_16_rewriting_a_sealed_table_header_changes_the_seal(self) -> None:
        table = (
            "<!-- research-purchase:section=ranking-history -->\n## Ranking history\n\n"
            "| Round | Model | Score |\n|---|---|---|\n| 1 | A | 10 |\n"
        )
        before = section_prefix_digest(table, "ranking-history", 1)
        after = section_prefix_digest(
            table.replace("| Round | Model | Score |", "| Round | Model | Rank (1 = worst) |"),
            "ranking-history", 1,
        )
        self.assertNotEqual(before, after)

    def test_p3_16_superseding_is_an_act_with_evidence(self) -> None:
        base = (
            "### D-005 — budget\n"
            "<!-- research-purchase:field=user-words -->\n"
            "- User's words, only if actually stated: up to 8000\n"
            "- Status: {status}\n"
            "- Links / supersedes:\n"
        )
        successor = (
            "### D-018 — budget revised\n"
            "{words}"
            "- Status: active\n"
            "- Links / supersedes: D-005\n"
        )
        unknown = base.format(status="active") + successor.format(words="").replace(
            "D-005", "D-404"
        )
        self.assertIn(
            "decision-supersedes-unknown",
            validate_decision_supersession(unknown)["issues"],
        )
        still_active = base.format(status="active") + successor.format(words="")
        self.assertIn(
            "superseded-decision-still-active",
            validate_decision_supersession(still_active)["issues"],
        )
        no_words = base.format(status="superseded") + successor.format(words="")
        self.assertIn(
            "supersede-without-fresh-user-words",
            validate_decision_supersession(no_words)["issues"],
        )
        orphan = base.format(status="superseded")
        self.assertIn(
            "superseded-decision-without-successor",
            validate_decision_supersession(orphan)["issues"],
        )
        good = base.format(status="superseded") + successor.format(
            words="<!-- research-purchase:field=user-words -->\n"
                  "- User's words, only if actually stated: make it 12000\n"
        )
        self.assertTrue(validate_decision_supersession(good)["valid"],
                        validate_decision_supersession(good)["issues"])

    # ---- P3-17: the act the workflow demanded and no tool performed ---
    def test_p3_17_reopen_refuses_without_a_recorded_user_decision(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E1",
                "--reason", REOPEN_REASON, "--decision-id", "D-404",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("reopen-decision-unknown", json_output(result)["error"])

    def test_p3_19_reopen_refuses_a_decision_that_does_not_name_the_phase(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-060", "E1", name=False)
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E1",
                "--reason", REOPEN_REASON, "--decision-id", "D-060",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(
                "reopen-decision-does-not-name-the-phase", json_output(result)["error"]
            )

    def test_p3_19_reopen_refuses_a_decision_the_buyer_never_spoke(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-500", "E1", words=False)
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E1",
                "--reason", REOPEN_REASON, "--decision-id", "D-500",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("reopen-decision-without-user-words", json_output(result)["error"])

    def test_p3_19_the_full_bypass_chain_fails(self) -> None:
        """Append a decision, reopen, rewrite sealed history, close -- clean before."""
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-500", "E0", words=False)
            self.assertNotEqual(
                run_script(
                    "reopen_phase.py", "--path", str(project), "--phase", "E0",
                    "--reason", REOPEN_REASON, "--decision-id", "D-500",
                ).returncode,
                0,
            )
            rewrite_a_sealed_decision(project)
            run_script(
                "close_phase.py", "--path", str(project), "--phase", "E0",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            self.assertNotEqual(plain_validate(project)["issues"], [])

    def test_p3_19_a_reopen_retires_seals_into_the_log_instead_of_deleting_them(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            before = seal_row(project)
            authorise_reopen(project, "D-061", "E0")
            disclose_reopen(project, "D-061")
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E0",
                "--reason", REOPEN_REASON, "--decision-id", "D-061",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertGreater(report["retired_seal_rows"], 0)
            state = managed_note(project, "state").read_text(encoding="utf-8")
            self.assertNotIn(SEAL_KEY, state)
            retired = [
                line for line in state.splitlines()
                if line.startswith("| E0 |") and "decision-log" in line and "D-061" in line
            ]
            self.assertTrue(retired, "the retired seal must survive in the reopen log")
            self.assertIn(before.split("|")[5].strip(), "\n".join(retired))

    def test_p3_17_reopen_refuses_a_phase_that_is_not_closed(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-062", "E2")
            disclose_reopen(project, "D-062")
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E2",
                "--reason", REOPEN_REASON, "--decision-id", "D-062",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("nothing to reopen", json_output(result)["error"])

    def test_p3_17_reopen_then_close_leaves_the_project_valid(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-063", "E1")
            disclose_reopen(project, "D-063")
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E1",
                "--reason", REOPEN_REASON,
                "--decision-id", "D-063",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertTrue(report["reopened"])
            state = managed_note(project, "state").read_text(encoding="utf-8")
            self.assertIn("| E1 brand enumeration | open | pending |", state)
            self.assertIn("| E1 | 2026", state.replace("| E1 | 20", "| E1 | 20"))
            self.assertNotIn("| E1 | inventory |", state)
            self.assertEqual(close_e1(project).returncode, 0)
            self.assertEqual(plain_validate(project)["issues"], [])

    def test_p3_17_reopening_an_earlier_phase_returns_the_later_ones(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = sealed_project(Path(raw))
            authorise_reopen(project, "D-064", "E0")
            disclose_reopen(project, "D-064")
            result = run_script(
                "reopen_phase.py", "--path", str(project), "--phase", "E0",
                "--reason", REOPEN_REASON,
                "--decision-id", "D-064",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertIn("E1 brand enumeration", report["phases_returned_to_not_reached"])
            state = managed_note(project, "state").read_text(encoding="utf-8")
            self.assertIn("| E0 intake | open | pending |", state)
            self.assertIn("| E1 brand enumeration | not-reached | pending |", state)
            self.assertNotIn(SEAL_KEY, state)


if __name__ == "__main__":
    unittest.main()
