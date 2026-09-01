#!/usr/bin/env python3
"""Executable acceptance invariants for package 9B.1.

These tests protect the validated research kernel while managed technical
notes move from the project root into an English agent workspace.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from test_package9a_acceptance import create_project, json_output, run_script


WORKSPACE_NAME = "90 — Agent workspace"
SKILL = Path(__file__).resolve().parent.parent


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relocate_to_workspace(project: Path) -> tuple[Path, dict[str, str]]:
    workspace = project / WORKSPACE_NAME
    workspace.mkdir()
    before: dict[str, str] = {}
    for note in sorted(project.glob("*.md")):
        before[note.name] = file_hash(note)
        note.rename(workspace / note.name)
    after = {note.name: file_hash(note) for note in sorted(workspace.glob("*.md"))}
    if before != after:
        raise AssertionError("Relocation changed note bytes")
    return workspace, before


def create_root_project(root: Path) -> Path:
    """Create the new scaffold, then byte-preservingly emulate the old root layout."""
    project = create_project(root)
    state = next(
        path
        for path in project.rglob("*.md")
        if "research-purchase:id=state" in path.read_text(encoding="utf-8")
    )
    state.write_text(
        state.read_text(encoding="utf-8").replace(
            "<!-- research-purchase:schema=3 -->",
            "<!-- research-purchase:schema=2 -->",
            1,
        ),
        encoding="utf-8",
    )
    workspace = project / WORKSPACE_NAME
    for note in sorted(workspace.glob("*.md")):
        destination = project / note.name
        if destination.exists():
            destination = project / f"89 — Agent {note.name.split(' — ', 1)[-1]}"
        note.rename(destination)
    workspace.rmdir()
    return project


def validate(
    project: Path, *, gate: bool = False, stdin_files: dict[str, str] | None = None
) -> dict[str, Any]:
    args = [
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
    ]
    if gate:
        args.extend(["--gate", "inventory-freeze"])
    if stdin_files is None:
        result = run_script("validate_project.py", str(project), *args)
    else:
        result = run_script(
            "validate_project.py", "--stdin-json", *args, stdin={"files": stdin_files}
        )
    return json_output(result)


def recursive_markdown_map(project: Path) -> dict[str, str]:
    return {
        path.relative_to(project).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(project.rglob("*.md"))
    }


class ResearchPurchasePackage9B1Acceptance(unittest.TestCase):
    def test_skill_routes_buyer_language_without_translating_agent_workspace(self) -> None:
        content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("buyer-facing project notes", content)
        self.assertIn("Keep `90 — Agent workspace` English", content)

    def test_project_structure_documents_nested_and_legacy_root_layouts(self) -> None:
        content = (SKILL / "references" / "project-structure.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("90 — Agent workspace", content)
        self.assertIn("legacy root layout", content.lower())

    def test_language_policy_keeps_agent_workspace_english(self) -> None:
        content = (SKILL / "references" / "modes-and-language.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Agent workspace", content)
        self.assertIn("always remains English", content)

    def test_new_project_separates_agent_and_user_notes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "new-project"
            result = run_script(
                "init_project.py",
                "--path",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list(project.glob("*.md"))), 0)
            nested = list((project / WORKSPACE_NAME).glob("*.md"))
            self.assertEqual(len(nested), 7)

    def test_new_project_uses_schema_three_and_declared_audiences(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "new-project"
            result = run_script(
                "init_project.py",
                "--path",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            contents = [path.read_text(encoding="utf-8") for path in project.rglob("*.md")]
            self.assertTrue(contents)
            self.assertEqual(
                sum("research-purchase:audience=agent" in content for content in contents),
                7,
            )
            self.assertEqual(
                sum("research-purchase:audience=user" in content for content in contents),
                0,
            )
            state = next(
                content for content in contents if "research-purchase:id=state" in content
            )
            self.assertIn("research-purchase:schema=3", state)

    def test_profile_and_mode_document_id_sets_include_user_views(self) -> None:
        expected_counts = {
            "sequential-rederivation": {"quick": 13, "standard": 21, "full": 27},
            "single-pass": {"quick": 13, "standard": 20, "full": 24},
        }
        materialized_counts = {
            "sequential-rederivation": {"quick": 7, "standard": 14, "full": 19},
            "single-pass": {"quick": 7, "standard": 13, "full": 16},
        }
        for mode, profiles in expected_counts.items():
            for profile, expected_count in profiles.items():
                with self.subTest(mode=mode, profile=profile), tempfile.TemporaryDirectory() as raw:
                    project = Path(raw) / "new-project"
                    result = run_script(
                        "init_project.py",
                        "--path",
                        str(project),
                        "--profile",
                        profile,
                        "--agent-mode",
                        mode,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(len(report["expected_document_ids"]), expected_count)
                    self.assertEqual(
                        len(list(project.rglob("*.md"))),
                        materialized_counts[mode][profile],
                    )

    def test_nested_managed_notes_are_discovered_by_relative_path(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            relocate_to_workspace(project)
            report = validate(project)
            self.assertTrue(report["valid"], report)
            self.assertEqual(report["missing_document_ids"], [])
            self.assertTrue(
                all(
                    name.startswith(f"{WORKSPACE_NAME}/")
                    for name in report["note_text_line_counts"]
                ),
                report,
            )

    def test_root_and_nested_layouts_return_identical_document_ids(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            root_report = validate(project)
            relocate_to_workspace(project)
            nested_report = validate(project)
            keys = (
                "found_document_ids",
                "expected_document_ids",
                "embedded_artifact_profile",
                "embedded_agent_mode",
                "schema_version",
                "expected_document_count",
            )
            self.assertEqual(
                {key: root_report[key] for key in keys},
                {key: nested_report[key] for key in keys},
            )

    def test_duplicate_id_across_root_and_workspace_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            workspace, _ = relocate_to_workspace(project)
            inventory = next(
                path
                for path in workspace.glob("*.md")
                if "research-purchase:id=inventory" in path.read_text(encoding="utf-8")
            )
            duplicate = project / inventory.name
            duplicate.write_bytes(inventory.read_bytes())
            report = validate(project)
            self.assertFalse(report["valid"])
            self.assertEqual(
                set(report["duplicate_document_ids"]["inventory"]),
                {inventory.relative_to(project).as_posix(), duplicate.name},
            )

    def test_nested_filename_validation_uses_basename_not_full_path(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            workspace, _ = relocate_to_workspace(project)
            inventory = next(
                path
                for path in workspace.glob("*.md")
                if "research-purchase:id=inventory" in path.read_text(encoding="utf-8")
            )
            bad = workspace / "12 - Bad inventory.md"
            inventory.rename(bad)
            report = validate(project)
            self.assertEqual(
                report["filename_pattern_violations"],
                [bad.relative_to(project).as_posix()],
            )

    def test_connector_json_accepts_relative_nested_paths(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            relocate_to_workspace(project)
            local = validate(project)
            connector = validate(
                project,
                stdin_files=recursive_markdown_map(project),
            )
            self.assertEqual(connector["valid"], local["valid"])
            self.assertEqual(connector["found_document_ids"], local["found_document_ids"])
            self.assertEqual(
                connector["filename_pattern_violations"],
                local["filename_pattern_violations"],
            )

    def test_inventory_gate_details_are_identical_after_relocation(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_root_project(Path(raw))
            before = validate(project, gate=True)
            relocate_to_workspace(project)
            after = validate(project, gate=True)
            for key in ("gate_valid", "gate_provisional", "gate_issues", "gate_details"):
                self.assertEqual(before[key], after[key], key)


if __name__ == "__main__":
    unittest.main()
