#!/usr/bin/env python3
"""Cross-wave acceptance invariants for package 9B.5 / C-027."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_package9a_acceptance import managed_note
from test_package9b2_acceptance import category_gate, prepare_category_project
from test_package9b3_acceptance import add_record, create_round, fill_user_round, gate as narrowing_gate, init_project as init_narrowing, round_notes
from test_package9b4_acceptance import build_fixture, gate as finalist_gate, init_project as init_finalists
from validate_project import validate_files
import _project_manifest


SKILL = Path(__file__).resolve().parent.parent


class ResearchPurchasePackage9B5Acceptance(unittest.TestCase):
    def test_real_inventory_column_order_drives_category_gate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(Path(raw), field_count=10, models=["model-a"])
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            content = content.replace(
                "| Eligibility | Review state | Research priority |",
                "| Eligibility | Research priority | Review state |",
            ).replace(
                "| eligible | facts-partial | target |",
                "| eligible | target | facts-partial |",
            )
            inventory.write_text(content, encoding="utf-8")
            report = category_gate(project)
            self.assertTrue(report.returncode == 0, report.stderr)
            parsed = __import__("json").loads(report.stdout)
            self.assertEqual(parsed["gate_details"]["target_candidates"], 1)
            self.assertTrue(parsed["gate_valid"], parsed)

    def test_new_machine_surfaces_are_present_in_templates_and_reference(self) -> None:
        narrowing = (SKILL / "assets/project-templates/user/30 — Narrowing round.md").read_text()
        market = (SKILL / "assets/project-templates/user/20 — Market overview and broad list.md").read_text()
        finalists = (SKILL / "assets/project-templates/user/40 — Finalist cards.md").read_text()
        reference = (SKILL / "references/project-structure.md").read_text()
        for token in ("viewing-action=", "user-observation=", "observation-treatment="):
            self.assertIn(token, narrowing)
        # The buyer's category comparison is the generated table now, so the
        # market note points at it instead of teaching a projection marker.
        # The marker itself stays documented in the reference, because projects
        # written before the table still validate from it.
        self.assertIn("working table", market.lower())
        self.assertIn("research-purchase:view=category-fact-table", reference)
        self.assertIn("projection=", reference)
        self.assertIn("finalist-card=", finalists)
        for value in ("narrative-only", "criterion-candidate", "scoring-criterion", "best-fit", "switch-condition"):
            self.assertIn(value, reference)

    def test_fenced_content_is_still_visible_to_user_leakage_check(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project)
            user = managed_note(project, "user-finalists")
            user.write_text(user.read_text() + "\n```text\nH-901 pending-verification\n```\n")
            self.assertFalse(finalist_gate(project, "true-independent")["structure_valid"])

    def test_extended_internal_ids_and_machine_statuses_do_not_leak(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project)
            user = managed_note(project, "user-finalists")
            user.write_text(user.read_text() + "\nM-001 CAT-003 R-14 out-of-class watchlist conflicting\n")
            self.assertFalse(finalist_gate(project, "true-independent")["structure_valid"])

    def test_round_digest_detects_post_hoc_rewrite(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); note = round_notes(project)[0]
            fill_user_round(note); add_record(project)
            self.assertTrue(narrowing_gate(project)["gate_valid"])
            note.write_text(note.read_text().replace("Newly attractive qualities:", "Rewritten qualities:"))
            self.assertIn("narrowing-round-digest-mismatch", narrowing_gate(project)["gate_issues"])

    def test_quick_round_digest_survives_append_of_next_round(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw), "quick"); note = round_notes(project)[0]
            fill_user_round(note); add_record(project)
            create_round(project)
            self.assertNotIn("narrowing-round-digest-mismatch", narrowing_gate(project, "quick")["gate_issues"])

    def test_version_changes_and_finalist_scoring_require_existing_decision(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); fill_user_round(round_notes(project)[0], treatment="criterion-candidate")
            add_record(project, criteria_after=2, approval="D-999")
            self.assertIn("narrowing-scoring-decision-missing", narrowing_gate(project)["gate_issues"])
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project, treatment="scoring-criterion", criteria_after=2, weight_after=2, approval="D-999")
            self.assertIn("finalist-testimony-decision-missing", finalist_gate(project, "true-independent")["gate_issues"])

    def test_profile_loss_is_derived_between_consecutive_rounds(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); fill_user_round(round_notes(project)[0]); add_record(project)
            create_round(project); fill_user_round(round_notes(project)[1]); add_record(project, round_number=2)
            log = managed_note(project, "decision-log")
            content = log.read_text()
            content = content.replace("| 1 | presentation", "| 1 | presentation").replace("| recorded | all relevant |", "| recorded | lightweight,comfort,simple |", 1)
            content = content.replace("| recorded | all relevant |", "| recorded | lightweight |", 1)
            log.write_text(content)
            self.assertIn("narrowing-profile-loss-without-decision", narrowing_gate(project)["gate_issues"])

    def test_route_independence_uses_closed_boolean_and_mode_rules(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw), "sequential-rederivation"); build_fixture(project, mode="sequential-rederivation", independent="true")
            self.assertIn("finalist-route-independence-claim", finalist_gate(project, "sequential-rederivation")["gate_issues"])
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw), "single-pass"); build_fixture(project, mode="single-pass", independent="yes")
            self.assertIn("finalist-route-row-invalid", finalist_gate(project, "single-pass")["gate_issues"])

    def test_coordinator_delta_has_per_model_limit(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project)
            tech = managed_note(project, "finalists")
            content = tech.read_text()
            section = "<!-- research-purchase:section=coordinator-deltas -->"
            before, after = content.split(section, 1)
            marker = "|---|---|---|---|---|\n"
            rows = "".join(f"| model-a | topic-{i} | https://example.test/{i} | 2026-08-13 | targeted |\n" for i in range(4))
            tech.write_text(before + section + after.replace(marker, marker + rows, 1))
            self.assertIn("finalist-coordinator-delta-unbounded", finalist_gate(project, "true-independent")["gate_issues"])

    def test_route_gaps_are_reported_as_counts_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project)
            tech = managed_note(project, "finalists")
            tech.write_text(tech.read_text().replace("| checked |", "| gap |"))
            report = finalist_gate(project, "true-independent")
            self.assertEqual(report["gate_details"]["route_status_counts"]["gap"], 2)
            self.assertIn("finalist-route-gaps-visible", report["gate_warnings"])

    def test_user_view_source_is_required_and_known(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_finalists(Path(raw)); build_fixture(project)
            user = managed_note(project, "user-finalists")
            files = {p.relative_to(project).as_posix(): p.read_text() for p in project.rglob("*.md")}
            manifest = _project_manifest.load_manifest()
            next(item for item in manifest["documents"] if item["id"] == "user-finalists")["view_sources"] = []
            report = validate_files(str(project), files, "standard", "true-independent", manifest)
            self.assertIn(user.relative_to(project).as_posix(), report["user_view_source_violations"])


if __name__ == "__main__":
    unittest.main()
