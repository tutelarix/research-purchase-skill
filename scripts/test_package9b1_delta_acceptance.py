#!/usr/bin/env python3
"""Delta invariants for the shared project reader repair after C-025."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from test_package9a_acceptance import create_project, json_output, managed_note, run_script


WORKSPACE_NAME = "90 — Agent workspace"


def base_payload() -> dict[str, object]:
    return {
        "criteria": [
            {
                "id": "quality",
                "weight": 1.0,
                "value_points": [[0, 0], [100, 100]],
                "evidence_policy": "fact",
            }
        ],
        "options": [
            {
                "id": "model-a",
                "values": {
                    "quality": {
                        "utility": 80,
                        "evidence_status": "verified-primary",
                        "evidence_source": "fixture product specification",
                    }
                },
                "facts": {"buyable": False},
            }
        ],
        "purchase_scope": {"new_in_scope": True, "used_in_scope": False},
        "hard_constraints": [
            {
                "id": "H_buyable",
                "field": "buyable",
                "op": "==",
                "value": True,
                "cardinality": "single",
                "constraint_kind": "availability",
                "decision_id": "D-109",
            }
        ],
    }


def set_fact_contract(project: Path, row: str = "| buyable | availability | |") -> None:
    contract = managed_note(project, "decision-contract")
    content = contract.read_text(encoding="utf-8")
    marker = content.index("<!-- research-purchase:section=fact-contract -->")
    separator = content.index("|---|---|---|", marker) + len("|---|---|---|")
    contract.write_text(
        content[:separator] + "\n" + row + content[separator:], encoding="utf-8"
    )


def set_blocked_availability(project: Path) -> None:
    inventory = managed_note(project, "inventory")
    content = inventory.read_text(encoding="utf-8")
    start = content.index("<!-- research-purchase:section=availability-checks -->")
    end = content.index("## Reconciliation and freeze", start)
    replacement = """<!-- research-purchase:section=availability-checks -->
## Availability checks

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help | Relevance evidence |
|---|---|---|---|---|---|---|---|---|---|
| model-a | CH-1 | retailer | https://retailer.example/a | yes | 403 | unknown | 2026-08-13 | Ask user | Category page contains the model |
| model-a | CH-2 | manufacturer-shop | https://maker.example/a | yes | 403 | unknown | 2026-08-13 | Ask user | Official shop is blocked |

"""
    inventory.write_text(content[:start] + replacement + content[end:], encoding="utf-8")


def score(project: Path, payload: dict[str, object]) -> object:
    return run_script(
        "score_options.py",
        "-",
        "--project",
        str(project),
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
        stdin=payload,
    )


def make_schema_two_root_copy(source: Path, destination: Path) -> Path:
    shutil.copytree(source, destination)
    state = managed_note(destination, "state")
    state.write_text(
        state.read_text(encoding="utf-8").replace(
            "<!-- research-purchase:schema=3 -->",
            "<!-- research-purchase:schema=2 -->",
            1,
        ),
        encoding="utf-8",
    )
    workspace = destination / WORKSPACE_NAME
    for note in sorted(workspace.glob("*.md")):
        target = destination / note.name
        if target.exists():
            target = destination / f"89 — Agent {note.name.split(' — ', 1)[-1]}"
        note.rename(target)
    workspace.rmdir()
    return destination


def validate(project: Path) -> dict[str, object]:
    result = run_script(
        "validate_project.py",
        str(project),
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
    )
    return json_output(result)


class ResearchPurchasePackage9B1DeltaAcceptance(unittest.TestCase):
    def test_project_scoring_is_identical_for_root_and_nested_managed_notes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            nested = create_project(base / "nested")
            set_fact_contract(nested)
            set_blocked_availability(nested)
            root = make_schema_two_root_copy(nested, base / "root")

            nested_result = score(nested, base_payload())
            root_result = score(root, base_payload())
            self.assertEqual(nested_result.returncode, 0, nested_result.stderr)
            self.assertEqual(root_result.returncode, 0, root_result.stderr)
            nested_report = json_output(nested_result)
            root_report = json_output(root_result)
            self.assertEqual(nested_report["result_groups"], root_report["result_groups"])
            self.assertEqual(nested_report["results"], root_report["results"])
            self.assertEqual(
                nested_report["results"][0]["channel_readiness"],
                "pending-verification",
            )

    def test_scoring_distinguishes_no_managed_notes_from_no_channel_rows(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            unrelated = base / "unrelated"
            unrelated.mkdir()
            (unrelated / "README.md").write_text("# Not a managed project\n", encoding="utf-8")
            missing = score(unrelated, base_payload())
            self.assertEqual(missing.returncode, 2)
            self.assertIn(
                "Project contains no managed research-purchase notes",
                json_output(missing)["error"],
            )

            managed = create_project(base / "managed")
            set_fact_contract(managed)
            valid_empty = score(managed, base_payload())
            self.assertEqual(valid_empty.returncode, 0, valid_empty.stderr)
            report = json_output(valid_empty)
            self.assertEqual(
                report["results"][0]["channel_readiness"], "pending-verification"
            )

    def test_schema_three_rejects_managed_note_outside_manifest_folder(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            inventory = managed_note(project, "inventory")
            wrong_folder = project / "zz random"
            wrong_folder.mkdir()
            actual = wrong_folder / inventory.name
            inventory.rename(actual)
            report = validate(project)
            self.assertFalse(report["valid"])
            self.assertIn("managed-note-outside-declared-folder", report["issues"])
            self.assertEqual(
                report["managed_note_path_violations"],
                [
                    {
                        "document_id": "inventory",
                        "actual": actual.relative_to(project).as_posix(),
                        "expected": f"{WORKSPACE_NAME}/{inventory.name}",
                    }
                ],
            )

    def test_schema_two_root_and_nested_layouts_remain_readable(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            nested = create_project(base / "nested")
            state = managed_note(nested, "state")
            state.write_text(
                state.read_text(encoding="utf-8").replace(
                    "<!-- research-purchase:schema=3 -->",
                    "<!-- research-purchase:schema=2 -->",
                    1,
                ),
                encoding="utf-8",
            )
            root = make_schema_two_root_copy(nested, base / "root")
            self.assertTrue(validate(nested)["valid"])
            self.assertTrue(validate(root)["valid"])

    def test_schema_two_does_not_require_later_buyer_views(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            state = managed_note(project, "state")
            state.write_text(
                state.read_text(encoding="utf-8").replace(
                    "<!-- research-purchase:schema=3 -->",
                    "<!-- research-purchase:schema=2 -->",
                    1,
                ),
                encoding="utf-8",
            )
            user_ids = {
                "user-finalists",
                "user-intake",
                "user-market-overview",
                "user-narrowing-r01",
                "user-purchase-plan",
                "user-shortlist",
                "user-state",
            }
            for note in list(project.rglob("*.md")):
                content = note.read_text(encoding="utf-8")
                if any(
                    f"<!-- research-purchase:id={document_id} -->" in content
                    for document_id in user_ids
                ):
                    note.unlink()
            report = validate(project)
            self.assertTrue(report["valid"], report)
            self.assertEqual(report["missing_document_ids"], [])

    def test_connector_rejects_windows_and_escaping_paths(self) -> None:
        for name in (r"C:\x.md", r"folder\note.md", "/absolute.md", "../escape.md"):
            with self.subTest(name=name):
                result = run_script(
                    "validate_project.py",
                    "--stdin-json",
                    "--profile",
                    "quick",
                    "--agent-mode",
                    "single-pass",
                    stdin={"files": {name: "# invalid path\n"}},
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("inside the project", json_output(result)["error"])

    def test_validator_and_scorer_reject_markdown_symlink_leaving_project(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            project = create_project(base / "project")
            set_fact_contract(project)
            outside = base / "outside.md"
            outside.write_text(
                "<!-- research-purchase:id=outside -->\n# Outside\n", encoding="utf-8"
            )
            (project / "outside-link.md").symlink_to(outside)

            validation = run_script(
                "validate_project.py",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
            )
            scoring = score(project, base_payload())
            self.assertEqual(validation.returncode, 2)
            self.assertIn("Markdown symlink leaves the project", json_output(validation)["error"])
            self.assertEqual(scoring.returncode, 2)
            self.assertIn("Markdown symlink leaves the project", json_output(scoring)["error"])


if __name__ == "__main__":
    unittest.main()
