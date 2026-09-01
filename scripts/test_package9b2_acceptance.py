#!/usr/bin/env python3
"""Acceptance invariants for 9B.2 audience-separated purchase notes."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import _project_manifest
from test_package9a_acceptance import create_project, json_output, managed_note, run_script
from validate_project import validate_files


SKILL = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / "assets" / "project-templates"
WORKSPACE_NAME = "90 — Agent workspace"
EXPECTED_USER_IDS = {
    "user-state",
    "user-intake",
    "user-market-overview",
    "user-narrowing-r01",
    "user-shortlist",
    "user-finalists",
    "user-purchase-plan",
    "user-learning",
}


def project_files(project: Path) -> dict[str, str]:
    return {
        path.relative_to(project).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(project.rglob("*.md"))
    }


def manifest_with_user_finalists() -> dict[str, object]:
    manifest = copy.deepcopy(_project_manifest.load_manifest())
    manifest["documents"].append(
        {
            "id": "user-finalists",
            "template": "user/40 — Finalist cards.md",
            "output_path": "",
            "audience": "user",
            "profiles": ["standard", "full"],
        }
    )
    return manifest


def user_finalists_content(*, document_id: str = "user-finalists", body: str = "") -> str:
    return (
        f"<!-- research-purchase:id={document_id} -->\n"
        "# Finalists\n\n"
        f"{body}\n"
    )


def replace_or_append_section(
    path: Path, marker: str, heading: str, table: str
) -> None:
    content = path.read_text(encoding="utf-8")
    marker_text = f"<!-- research-purchase:section={marker} -->"
    replacement = f"{marker_text}\n## {heading}\n\n{table.strip()}\n"
    if marker_text not in content:
        path.write_text(content.rstrip() + "\n\n" + replacement, encoding="utf-8")
        return
    start = content.index(marker_text)
    next_marker = content.find("<!-- research-purchase:section=", start + len(marker_text))
    end = len(content) if next_marker < 0 else next_marker
    path.write_text(content[:start] + replacement + "\n" + content[end:], encoding="utf-8")


def category_field_rows(count: int) -> str:
    rows = [
        "| Field ID | User label | Unit | Relevance | Approval basis |",
        "|---|---|---|---|---|",
    ]
    rows.extend(
        f"| field-{index:02d} | Field {index} | unit | comparison | D-101 |"
        for index in range(1, count + 1)
    )
    return "\n".join(rows)


def category_fact_rows(
    models: list[str], field_count: int, *, missing: tuple[str, str] | None = None,
    status_overrides: dict[tuple[str, str], str] | None = None,
) -> str:
    rows = [
        "| Model key | Field ID | Value | Unit | Evidence status | Source | Checked |",
        "|---|---|---|---|---|---|---|",
    ]
    overrides = status_overrides or {}
    for model in models:
        for index in range(1, field_count + 1):
            field = f"field-{index:02d}"
            if missing == (model, field):
                continue
            status = overrides.get((model, field), "verified-primary")
            value = "not established" if status in {"unknown", "conflicting"} else str(index)
            source = "named source" if status != "unknown" else "not found in checked sources"
            rows.append(
                f"| {model} | {field} | {value} | unit | {status} | {source} | 2026-08-13 |"
            )
    return "\n".join(rows)


def target_candidate_rows(models: list[str], non_targets: int = 0) -> str:
    rows = [
        "| ID | Brand | Model | Version/SKU | Generation | New/used | Discovery lane | Budget status | Eligibility | Review state | Research priority | Failed constraint IDs | Exclusion/reserve reason |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    rows.extend(
        f"| {model} | Brand | {model} | base | current | new | catalogue | in-band | eligible | facts-partial | target | | |"
        for model in models
    )
    rows.extend(
        f"| other-{index:03d} | Brand | Other {index} | base | current | new | catalogue | in-band | eligible | discovered | not-prioritized | | |"
        for index in range(1, non_targets + 1)
    )
    return "\n".join(rows)


def user_projection_rows(
    models: list[str], field_count: int,
    *, omit: tuple[str, str] | None = None,
    status_overrides: dict[tuple[str, str], str] | None = None,
) -> str:
    lines = ["| Model | Comparison field | Value |", "|---|---|---|"]
    overrides = status_overrides or {}
    for model in models:
        for index in range(1, field_count + 1):
            field = f"field-{index:02d}"
            if omit == (model, field):
                continue
            status = overrides.get((model, field), "verified-primary")
            visible = "Not yet established" if status in {"unknown", "conflicting"} else str(index)
            lines.append(f"<!-- research-purchase:projection={model}|{field}|{status} -->")
            lines.append(f"| {model} | Field {index} | {visible} |")
    return "\n".join(lines)


def prepare_category_project(
    root: Path,
    *,
    field_count: int,
    models: list[str] | None = None,
    non_targets: int = 0,
    missing_fact: tuple[str, str] | None = None,
    fact_statuses: dict[tuple[str, str], str] | None = None,
    missing_projection: tuple[str, str] | None = None,
    projection_statuses: dict[tuple[str, str], str] | None = None,
) -> Path:
    targets = models or ["model-a", "model-b"]
    project = create_project(root)
    replace_or_append_section(
        managed_note(project, "decision-contract"),
        "category-fact-profile",
        "Category fact profile",
        category_field_rows(field_count),
    )
    replace_or_append_section(
        managed_note(project, "inventory"),
        "candidate-inventory",
        "Candidate inventory",
        target_candidate_rows(targets, non_targets),
    )
    replace_or_append_section(
        managed_note(project, "facts"),
        "category-facts",
        "Category facts",
        category_fact_rows(
            targets,
            field_count,
            missing=missing_fact,
            status_overrides=fact_statuses,
        ),
    )
    replace_or_append_section(
        managed_note(project, "user-market-overview"),
        "category-profile-view",
        "Category comparison",
        user_projection_rows(
            targets,
            field_count,
            omit=missing_projection,
            status_overrides=projection_statuses,
        ),
    )
    return project


def category_gate(project: Path) -> object:
    return run_script(
        "validate_project.py",
        str(project),
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
        "--gate",
        "category-profile-review",
    )


class ResearchPurchasePackage9B2Acceptance(unittest.TestCase):
    def test_manifest_declares_user_or_agent_audience_for_every_document(self) -> None:
        manifest = copy.deepcopy(_project_manifest.load_manifest())
        broken_id = str(manifest["documents"][0]["id"])
        del manifest["documents"][0]["audience"]
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(_project_manifest, "MANIFEST_PATH", path):
                with self.assertRaisesRegex(ValueError, broken_id):
                    _project_manifest.load_manifest()

    def test_agent_documents_must_live_in_agent_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            inventory = managed_note(project, "inventory")
            moved = project / inventory.name
            inventory.rename(moved)
            report = validate_files(
                str(project),
                project_files(project),
                "quick",
                "single-pass",
                _project_manifest.load_manifest(),
            )
            self.assertIn(moved.name, report["audience_path_violations"])

    def test_user_documents_must_live_at_project_root(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            nested = project / WORKSPACE_NAME / "40 — Finalist cards.md"
            nested.write_text(user_finalists_content(), encoding="utf-8")
            report = validate_files(
                str(project),
                project_files(project),
                "standard",
                "single-pass",
                manifest_with_user_finalists(),
            )
            self.assertIn(
                nested.relative_to(project).as_posix(), report["audience_path_violations"]
            )

    def test_duplicate_id_is_rejected_across_audiences(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            duplicate = project / "40 — Buyer finalists.md"
            duplicate.write_text(
                user_finalists_content(document_id="inventory"), encoding="utf-8"
            )
            report = validate_files(
                str(project),
                project_files(project),
                "standard",
                "single-pass",
                manifest_with_user_finalists(),
            )
            self.assertFalse(report["valid"])
            self.assertEqual(
                set(report["duplicate_document_ids"]["inventory"]),
                {
                    duplicate.name,
                    f"{WORKSPACE_NAME}/12 — Canonical inventory.md",
                },
            )
            self.assertIn(duplicate.name, report["audience_marker_violations"])

    def test_user_note_rejects_internal_ids_and_modifier_tokens(self) -> None:
        body = "\n".join(
            [
                "WM-003 changed the result.",
                "H-204 remains open.",
                "CF-008 records the conflict.",
                "scenario: S-YAM-BQ",
                "modifier: quality",
            ]
        )
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            note = project / "40 — Finalist cards.md"
            note.write_text(user_finalists_content(body=body), encoding="utf-8")
            report = validate_files(
                str(project),
                project_files(project),
                "standard",
                "single-pass",
                manifest_with_user_finalists(),
            )
            found = {
                (item["file"], item["line"], item["token"])
                for item in report["user_internal_token_violations"]
            }
            self.assertEqual(
                found,
                {
                    (note.name, 4, "WM-003"),
                    (note.name, 5, "H-204"),
                    (note.name, 6, "CF-008"),
                    (note.name, 7, "scenario: S-YAM-BQ"),
                    (note.name, 8, "modifier: quality"),
                },
            )

    def test_agent_note_does_not_fail_for_the_same_internal_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            inventory = managed_note(project, "inventory")
            inventory.write_text(
                inventory.read_text(encoding="utf-8")
                + "\nWM-003 H-204 CF-008 scenario: S-YAM-BQ modifier: quality\n",
                encoding="utf-8",
            )
            report = validate_files(
                str(project),
                project_files(project),
                "quick",
                "single-pass",
                _project_manifest.load_manifest(),
            )
            self.assertEqual(report["user_internal_token_violations"], [])

    def test_user_note_rejects_machine_evidence_statuses(self) -> None:
        body = "verified-primary pending-verification not-found-in-accessible-channels in-class-candidate"
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            note = project / "40 — Finalist cards.md"
            note.write_text(user_finalists_content(body=body), encoding="utf-8")
            report = validate_files(
                str(project), project_files(project), "standard", "single-pass",
                manifest_with_user_finalists(),
            )
            self.assertEqual(
                {item["token"] for item in report["user_internal_token_violations"]},
                {
                    "verified-primary", "pending-verification",
                    "not-found-in-accessible-channels", "in-class-candidate",
                },
            )

    def test_project_declares_one_user_language_in_agent_state(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            state = managed_note(project, "state")
            original = state.read_text(encoding="utf-8")
            original = original.replace(
                "<!-- research-purchase:user-language=en -->\n", "", 1
            )
            state.write_text(original, encoding="utf-8")

            missing = validate_files(
                str(project),
                project_files(project),
                "quick",
                "single-pass",
                _project_manifest.load_manifest(),
            )
            self.assertFalse(missing["valid"])
            self.assertIsNone(missing["user_language"])

            marker = "<!-- research-purchase:user-language=uk -->"
            state.write_text(original + "\n" + marker + "\n" + marker + "\n", encoding="utf-8")
            duplicate = validate_files(
                str(project),
                project_files(project),
                "quick",
                "single-pass",
                _project_manifest.load_manifest(),
            )
            self.assertFalse(duplicate["valid"])
            self.assertIsNone(duplicate["user_language"])

            state.write_text(original + "\n" + marker + "\n", encoding="utf-8")
            valid = validate_files(
                str(project),
                project_files(project),
                "quick",
                "single-pass",
                _project_manifest.load_manifest(),
            )
            self.assertTrue(valid["valid"], valid)
            self.assertEqual(valid["user_language"], "uk")

    def test_user_templates_keep_only_stable_id_and_manifest_sources(self) -> None:
        manifest = _project_manifest.load_manifest()
        user_documents = [
            document
            for document in manifest["documents"]
            if document.get("audience") == "user" and not document.get("optional")
        ]
        self.assertEqual({str(item["id"]) for item in user_documents}, EXPECTED_USER_IDS)
        for document in user_documents:
            with self.subTest(document_id=document["id"]):
                content = (TEMPLATES / str(document["template"])).read_text(encoding="utf-8")
                self.assertEqual(content.count("research-purchase:audience=user"), 0)
                self.assertEqual(content.count("research-purchase:view-source="), 0)
                self.assertTrue(document.get("view_sources"))

    def test_category_profile_requires_between_ten_and_fifteen_agreed_fields(self) -> None:
        for count, valid in ((9, False), (10, True), (15, True), (16, False)):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as raw:
                project = prepare_category_project(Path(raw), field_count=count)
                result = category_gate(project)
                report = json_output(result)
                self.assertEqual(report["gate_valid"], valid, report)
                self.assertEqual(
                    "category-profile-field-count" in report["gate_issues"], not valid
                )

    def test_every_target_candidate_has_value_or_explicit_unknown_for_each_field(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw), field_count=10, missing_fact=("model-b", "field-07")
            )
            missing = json_output(category_gate(project))
            self.assertFalse(missing["gate_valid"])
            self.assertIn("category-profile-fact-missing", missing["gate_issues"])
            self.assertIn(
                {"model_key": "model-b", "field_id": "field-07"},
                missing["gate_details"]["missing_facts"],
            )

        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw),
                field_count=10,
                fact_statuses={("model-b", "field-07"): "unknown"},
                projection_statuses={("model-b", "field-07"): "unknown"},
            )
            resolved = json_output(category_gate(project))
            self.assertTrue(resolved["gate_valid"], resolved)

    def test_category_profile_is_collected_from_existing_catalogue_visit_not_all_brands(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw), field_count=10, models=["model-a", "model-b"], non_targets=20
            )
            report = json_output(category_gate(project))
            self.assertTrue(report["gate_valid"], report)
            self.assertEqual(report["gate_details"]["target_candidates"], 2)
            self.assertEqual(report["gate_details"]["required_fact_rows"], 20)
            self.assertNotIn("brand_coverage", report["gate_details"])
            self.assertNotIn("catalogue_coverage", report["gate_details"])

    def test_user_market_view_lists_the_same_fields_without_machine_status_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw),
                field_count=10,
                missing_projection=("model-b", "field-04"),
            )
            missing = json_output(category_gate(project))
            self.assertFalse(missing["gate_valid"])
            self.assertIn("category-profile-user-view-missing", missing["gate_issues"])
            self.assertIn(
                {"model_key": "model-b", "field_id": "field-04"},
                missing["gate_details"]["missing_user_projections"],
            )

        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(Path(raw), field_count=10)
            report = json_output(category_gate(project))
            self.assertTrue(report["gate_valid"], report)
            visible = "\n".join(
                line
                for line in managed_note(project, "user-market-overview")
                .read_text(encoding="utf-8")
                .splitlines()
                if not line.lstrip().startswith("<!--")
            )
            self.assertNotIn("field-", visible)
            self.assertNotIn("unknown", visible.lower())

    def test_unknown_canonical_fact_cannot_be_projected_as_resolved_user_value(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw),
                field_count=10,
                fact_statuses={("model-a", "field-03"): "unknown"},
                projection_statuses={("model-a", "field-03"): "verified-primary"},
            )
            report = json_output(category_gate(project))
            self.assertFalse(report["gate_valid"])
            self.assertIn("user-projection-overstates-evidence", report["gate_issues"])
            self.assertIn(
                {
                    "model_key": "model-a",
                    "field_id": "field-03",
                    "canonical_status": "unknown",
                    "projected_status": "verified-primary",
                    # The conflict now names the surface it was read on, because
                    # a project may carry a generated table and legacy Markdown
                    # projections at once and the buyer must know which to fix.
                    "shown_in": "markdown",
                },
                report["gate_details"]["projection_conflicts"],
            )

    def test_conflicting_canonical_fact_remains_visibly_unresolved_in_user_view(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw),
                field_count=10,
                fact_statuses={("model-a", "field-05"): "conflicting"},
                projection_statuses={("model-a", "field-05"): "conflicting"},
            )
            valid = json_output(category_gate(project))
            self.assertTrue(valid["gate_valid"], valid)

        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(
                Path(raw),
                field_count=10,
                fact_statuses={("model-a", "field-05"): "conflicting"},
                projection_statuses={("model-a", "field-05"): "corroborated"},
            )
            invalid = json_output(category_gate(project))
            self.assertFalse(invalid["gate_valid"])
            self.assertIn("user-projection-overstates-evidence", invalid["gate_issues"])


if __name__ == "__main__":
    unittest.main()
