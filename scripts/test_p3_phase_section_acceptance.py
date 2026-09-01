#!/usr/bin/env python3
"""Acceptance invariants for the P3-09/P3-10/P3-11 phase-section class repair.

Each test states the rule rather than the symptom that exposed it: a phase
check must look at the part of the document that phase owns, and must only
compare digests produced by the same projection.  Two guard tests assert the
protections that must survive the repair.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _phase_contract import PHASE_SECTION_OWNERS, validate_phase_artifacts
from _project_manifest import load_manifest
from test_package9a_acceptance import json_output, managed_note, run_script
from test_pilot_recovery_acceptance import complete_e0, init_standard, plain_validate

TEMPLATES = Path(__file__).resolve().parents[1] / "assets" / "project-templates"
LOCALIZED_SUMMARY = """## Yakyi vyhliad maie rynok

- Klasy ta tsinovi sehmenty: namety vid biudzhetnykh do premialnykh.
- Kompromisy: vaha proty prostoru.
- Naskilky shyrokym buv poshuk: dva marshruty, katalohy y rozdrib.
- Vydymi prohalyny: chastyna brendiv lyshe cherez marketpleisy.
"""


def append_to_section(content: str, marker: str, line: str) -> str:
    token = f"<!-- research-purchase:section={marker} -->"
    if token not in content:
        raise AssertionError(f"fixture is missing section {marker}")
    start = content.index(token) + len(token)
    following = content.find("<!-- research-purchase:section=", start)
    end = len(content) if following < 0 else following
    return content[:end].rstrip("\n") + "\n" + line + "\n\n" + content[end:]


def add_table_row(content: str, marker: str, row: str) -> str:
    """Insert a row into the first table of a named section, not after its prose."""
    token = f"<!-- research-purchase:section={marker} -->"
    if token not in content:
        raise AssertionError(f"fixture is missing section {marker}")
    start = content.index(token) + len(token)
    following = content.find("<!-- research-purchase:section=", start)
    end = len(content) if following < 0 else following
    section = content[start:end]
    lines = section.splitlines()
    separator = next(
        (index for index, line in enumerate(lines) if line.startswith("|---")), None
    )
    if separator is None:
        raise AssertionError(f"section {marker} has no table")
    lines.insert(separator + 1, row)
    # `splitlines` drops the newline that separated the section from the next
    # marker; without it the last row of the table and the marker end up on one
    # line, and the row silently parses with one cell too many.
    tail = "\n" if section.endswith("\n") else ""
    return content[:start] + "\n".join(lines) + tail + content[end:]


def replace_section_body(content: str, marker: str, body: str) -> str:
    token = f"<!-- research-purchase:section={marker} -->"
    start = content.index(token) + len(token)
    following = content.find("<!-- research-purchase:section=", start)
    end = len(content) if following < 0 else following
    return content[:start] + "\n" + body + "\n" + content[end:]


def project_files(project: Path) -> dict[str, str]:
    return {
        path.relative_to(project).as_posix(): path.read_text(encoding="utf-8")
        for path in project.rglob("*.md")
    }


def market_overview(*, localize_later_phases: bool) -> str:
    content = (TEMPLATES / "user" / "20 — Market overview and broad list.md").read_text(
        encoding="utf-8"
    ).replace("{{PROJECT_NAME}}", "Pilot")
    content = replace_section_body(content, "market-summary-view", LOCALIZED_SUMMARY)
    if localize_later_phases:
        content = replace_section_body(
            content, "broad-list-view", "## Shyrokyi spysok\n\n| Model |\n|---|\n"
        )
        content = replace_section_body(
            content, "category-profile-view", "## Porivniannia za katehoriieiu\n"
        )
    return content


def one_merge_project(
    root: Path, *, localize_later_phases: bool, fill_coverage: bool = True
) -> Path:
    """A project where a single act of work filled the E1 and the E2 layers."""
    project = init_standard(root, language="uk")
    complete_e0(project)
    closed = run_script(
        "close_phase.py", "--path", str(project), "--phase", "E0",
        "--profile", "standard", "--agent-mode", "true-independent",
    )
    if closed.returncode:
        raise AssertionError(closed.stdout)
    inventory = managed_note(project, "inventory")
    content = inventory.read_text(encoding="utf-8")
    # The E1 ladder: the national aggregator, the national distributor and the
    # two largest national retailers, each a recorded accessible surface in the
    # buyer's own market.
    for row in (
        "| S-01 | retailer-brand-facet | Mistseva poverkhnia | UA | local | 2026-08-12 | accessible | 1 |",
        "| S-02 | marketplace | Natsionalnyi ahrehator | UA | local | 2026-08-12 | accessible | 1 |",
        "| S-03 | distributor | Natsionalnyi dystrybutor | UA | local | 2026-08-12 | accessible | 1 |",
        "| S-04 | retailer | Druhyi mahazyn | UA | local | 2026-08-12 | accessible | 1 |",
    ):
        content = add_table_row(content, "enumeration-surfaces", row)
    content = add_table_row(
        content, "brand-coverage",
        "| Brand | S-01 | relevant-models-found | Official category page | 2026-08-12 | 1 | 1 | "
        "https://maker.example/catalogue | 2026-08-12 | |",
    )
    content = add_table_row(
        content, "model-coverage",
        "| Brand | One | | CAT-001 | inside | in-class-candidate | target | | | official | 2026-08-12 | |",
    )
    inventory.write_text(content, encoding="utf-8")
    for document_id in ("coverage-a", "coverage-b") if fill_coverage else ():
        note = managed_note(project, document_id)
        note.write_text(
            add_table_row(
                note.read_text(encoding="utf-8"), "census-search-log",
                "| census | catalog | maker | vsi modeli | none | 1 |",
            ),
            encoding="utf-8",
        )
    (project / "20 — Ohliad rynku.md").write_text(
        market_overview(localize_later_phases=localize_later_phases), encoding="utf-8"
    )
    managed_note(project, "user-state").write_text(
        "<!-- research-purchase:id=user-state -->\n# Stan\n\nBrendy perelicheno, perepys zrobleno.\n",
        encoding="utf-8",
    )
    return project


def close_e1(project: Path):
    return run_script(
        "close_phase.py", "--path", str(project), "--phase", "E1",
        "--profile", "standard", "--agent-mode", "true-independent",
    )


class PhaseSectionClassAcceptance(unittest.TestCase):
    def test_p3_09_e0_ownership_excludes_the_section_e2_must_write(self) -> None:
        owned = PHASE_SECTION_OWNERS["E0"]["decision-contract"]
        self.assertIn("requirements", owned)
        self.assertNotIn("hard-constraint-impact-confirmations", owned)

    def test_p3_09_e2_freeze_row_does_not_break_the_closed_e0_digest(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            closed = run_script(
                "close_phase.py", "--path", str(project), "--phase", "E0",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            self.assertEqual(closed.returncode, 0, closed.stdout)
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                append_to_section(
                    contract.read_text(encoding="utf-8"),
                    "hard-constraint-impact-confirmations",
                    "| H-002 | 480 | 480 | none | D-012 | deferred |",
                ),
                encoding="utf-8",
            )
            report = plain_validate(project)
            self.assertNotIn(
                "phase-e0-artifact-digest-mismatch", report["issues"], report["issues"]
            )

    def test_a_later_decision_does_not_break_the_closed_e0_digest(self) -> None:
        """Same class as P3-09, found by sweeping the phase list rather than
        by waiting for a pilot to step on it: the decision log is an
        append-only project-wide ledger, and E0 was hashing all of it."""
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            closed = run_script(
                "close_phase.py", "--path", str(project), "--phase", "E0",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            self.assertEqual(closed.returncode, 0, closed.stdout)
            log = managed_note(project, "decision-log")
            log.write_text(
                append_to_section(
                    log.read_text(encoding="utf-8"), "decision-log",
                    "### D-050 -- buyer widened the market during E2",
                ),
                encoding="utf-8",
            )
            report = plain_validate(project)
            self.assertNotIn(
                "phase-e0-artifact-digest-mismatch", report["issues"], report["issues"]
            )

    def test_p3_10_a_phase_closes_on_its_own_section_being_localized(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = one_merge_project(Path(raw), localize_later_phases=False)
            result = close_e1(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertTrue(report["closed"], report)

    def test_p3_10_english_in_the_closing_phase_own_section_still_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = one_merge_project(Path(raw), localize_later_phases=False)
            overview = managed_note(project, "user-market-overview")
            overview.write_text(
                (TEMPLATES / "user" / "20 — Market overview and broad list.md")
                .read_text(encoding="utf-8")
                .replace("{{PROJECT_NAME}}", "Pilot"),
                encoding="utf-8",
            )
            report = validate_phase_artifacts(
                project_files(project), load_manifest(), "E1 brand enumeration"
            )
            self.assertIn("phase-user-note-untouched-template", report["issues"])

    def test_p3_11_one_merge_lets_both_phases_close(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = one_merge_project(Path(raw), localize_later_phases=True)
            result = close_e1(project)
            self.assertEqual(result.returncode, 0, result.stdout)
            report = validate_phase_artifacts(
                project_files(project), load_manifest(), "E2 model census and inventory"
            )
            unchanged = report["details"]["unchanged_document_ids"]
            self.assertNotIn("inventory", unchanged, report["issues"])
            self.assertNotIn("user-market-overview", unchanged, report["issues"])

    def test_guard_agent_document_left_at_its_scaffold_still_blocks(self) -> None:
        """The repair must not stop a phase closing on an untouched scaffold.

        Checked at E2: after C-038 B-2 the route coverage registers belong to
        E2, the phase whose gate actually reads them.
        """
        with tempfile.TemporaryDirectory() as raw:
            project = one_merge_project(
                Path(raw), localize_later_phases=True, fill_coverage=False
            )
            report = validate_phase_artifacts(
                project_files(project), load_manifest(), "E2 model census and inventory"
            )
            self.assertIn("phase-owned-document-not-updated", report["issues"])
            self.assertIn("coverage-a", report["details"]["unchanged_document_ids"])

    def test_guard_buyer_state_note_must_be_refreshed_by_each_phase(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = one_merge_project(Path(raw), localize_later_phases=True)
            self.assertEqual(close_e1(project).returncode, 0)
            report = validate_phase_artifacts(
                project_files(project), load_manifest(), "E2 model census and inventory"
            )
            self.assertIn("user-state", report["details"]["unchanged_document_ids"])


if __name__ == "__main__":
    unittest.main()
