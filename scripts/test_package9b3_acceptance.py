#!/usr/bin/env python3
"""Acceptance invariants for append-only iterative narrowing in 9B.3."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

try:
    from _narrowing import classify_reopen_scope, round_digest
except ModuleNotFoundError:
    def classify_reopen_scope(change_kind: str) -> tuple[str, ...] | None:
        return None
from test_package9a_acceptance import json_output, materialize_user_templates, run_script


def init_project(root: Path, profile: str = "standard") -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py", "--path", str(project), "--user-language", "en",
        "--profile", profile, "--agent-mode", "single-pass",
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    materialize_user_templates(project, profile, "single-pass")
    return project


def create_round(project: Path) -> object:
    return run_script(
        "new_narrowing_round.py", "--path", str(project), "--user-language", "en"
    )


def round_notes(project: Path) -> list[Path]:
    return sorted(
        path for path in project.glob("*.md")
        if "research-purchase:id=user-narrowing-r" in path.read_text(encoding="utf-8")
    )


def gate(project: Path, profile: str = "standard") -> dict[str, object]:
    result = run_script(
        "validate_project.py", str(project), "--profile", profile,
        "--agent-mode", "single-pass", "--gate", "narrowing-review",
    )
    return json_output(result)


def fill_user_round(path: Path, *, observation: str = "none-noticed", treatment: str = "narrative-only") -> None:
    content = path.read_text(encoding="utf-8")
    content += (
        "\n<!-- research-purchase:viewing-action=compared-profile-table -->\n"
        f"<!-- research-purchase:user-observation={observation} -->\n"
        f"<!-- research-purchase:observation-treatment={treatment} -->\n"
    )
    path.write_text(content, encoding="utf-8")


def add_record(
    project: Path, *, round_number: int = 1, impact: str = "presentation",
    reopened: str = "none", criteria_before: int = 1, criteria_after: int = 1,
    weight_before: int = 1, weight_after: int = 1, approval: str = "D-001",
    lost_profiles: str = "none", loss_decision: str = "none",
) -> None:
    log = next(
        path for path in project.rglob("*.md")
        if "research-purchase:id=decision-log" in path.read_text(encoding="utf-8")
    )
    content = log.read_text(encoding="utf-8")
    round_content = next(
        path.read_text(encoding="utf-8") for path in round_notes(project)
        if f"round=r{round_number:02d}" in path.read_text(encoding="utf-8")
    )
    digest = round_digest(round_content, round_number)
    marker = "<!-- research-purchase:section=narrowing-rounds -->"
    row = (
        f"| {round_number} | {impact} | {reopened} | {criteria_before} | {criteria_after} | {weight_before} | {weight_after} | {approval} | recorded | all relevant | {lost_profiles} | {loss_decision} | none | {digest} |"
    )
    table = (
        f"{marker}\n## Narrowing rounds\n\n"
        "| Round | Impact kind | Reopened phases | Criteria version before | Criteria version after | Weight version before | Weight version after | Approval ID | Retained/restored/reserve | Profiles represented | Lost profiles | Loss decision ID | Broader reopen reason | Round digest |\n"
        "|---:|---|---|---:|---:|---:|---:|---|---|---|---|---|---|---|\n"
        f"{row}\n"
    )
    if marker in content:
        content = content.rstrip() + "\n" + row + "\n"
    else:
        content = content.rstrip() + "\n\n" + table
    log.write_text(content, encoding="utf-8")


class ResearchPurchasePackage9B3Acceptance(unittest.TestCase):
    def test_new_round_uses_next_free_prefix_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            first = round_notes(project)[0]
            before = hashlib.sha256(first.read_bytes()).hexdigest()
            result = create_round(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            notes = round_notes(project)
            self.assertEqual([path.name[:2] for path in notes], ["30", "31"])
            self.assertIn("user-narrowing-r02", notes[1].read_text(encoding="utf-8"))
            self.assertEqual(hashlib.sha256(first.read_bytes()).hexdigest(), before)

    def test_quick_round_appends_a_new_immutable_section_in_one_note(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw), "quick")
            note = round_notes(project)[0]
            before = note.read_bytes()
            result = create_round(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(round_notes(project)), 1)
            after = note.read_bytes()
            self.assertTrue(after.startswith(before))
            self.assertEqual(after.count(b"research-purchase:round=r01"), 1)
            self.assertEqual(after.count(b"research-purchase:round=r02"), 1)

    def test_round_ids_and_numbers_are_contiguous(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            create_round(project)
            second = round_notes(project)[1]
            second.write_text(
                second.read_text(encoding="utf-8").replace("r02", "r03"), encoding="utf-8"
            )
            self.assertIn("narrowing-round-sequence-gap", gate(project)["gate_issues"])

    def test_round_requires_viewing_action_and_user_observation(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            add_record(project)
            report = gate(project)
            self.assertIn("narrowing-round-viewing-action-missing", report["gate_issues"])
            fill_user_round(round_notes(project)[0])
            self.assertNotIn("narrowing-round-user-observation-missing", gate(project)["gate_issues"])

    def test_round_requires_observation_classification(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            add_record(project)
            fill_user_round(round_notes(project)[0], treatment="")
            self.assertIn("narrowing-round-treatment-invalid", gate(project)["gate_issues"])

    def test_reopen_scope_mapping_is_deterministic(self) -> None:
        self.assertEqual(classify_reopen_scope("presentation"), ())
        self.assertEqual(classify_reopen_scope("list-cut"), ("E5",))
        self.assertEqual(classify_reopen_scope("scoring"), ("E4", "E5"))
        self.assertEqual(classify_reopen_scope("evidence"), ("E3", "E5"))
        self.assertEqual(classify_reopen_scope("coverage"), ("E2", "E3", "E4", "E5"))

    def test_new_scoring_criterion_requires_new_criteria_and_weight_versions(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            fill_user_round(round_notes(project)[0], treatment="scoring-criterion")
            add_record(project, impact="scoring", reopened="E4,E5")
            self.assertIn("narrowing-scoring-version-not-advanced", gate(project)["gate_issues"])

    def test_list_cut_preserves_every_relevant_profile_or_records_user_choice(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw))
            fill_user_round(round_notes(project)[0])
            add_record(
                project, impact="list-cut", reopened="E5", lost_profiles="lightweight",
                loss_decision="none",
            )
            self.assertIn("narrowing-profile-loss-without-decision", gate(project)["gate_issues"])


if __name__ == "__main__":
    unittest.main()
