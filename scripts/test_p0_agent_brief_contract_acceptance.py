#!/usr/bin/env python3
"""Acceptance evidence for the verified agent-brief contract."""

from __future__ import annotations

import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _pipeline_acceptance as pipeline
import _agent_brief_contract as agent_contract
import _route_report as route_report
import run_real_acceptance
from _phase_contract import validate_phase_gate
from _project_files import load_project_markdown
from _agent_brief_contract import (
    render_dispatch_contract,
    validate_agent_brief_contract,
)
from _coverage_rules import parse_markdown_table_after_marker


THIRD_PROJECT_ENV = "RESEARCH_PURCHASE_REAL_THIRD_PROJECT"
RUNTIME_MODE_CHECK = "a real gate runs in the project's declared agent mode"
SCOPE_HANDOFF_CHECK = "the scope the buyer approved is the scope every route receives"
SYNC_SCRIPT = Path(__file__).with_name("sync_agent_brief.py")


class AgentBriefContractAcceptance(unittest.TestCase):
    def _third_project(self) -> Path:
        raw = os.environ.get(THIRD_PROJECT_ENV, "").strip()
        if not raw:
            self.skipTest(f"set {THIRD_PROJECT_ENV} to the completed third project")
        project = Path(raw).expanduser()
        self.assertTrue(project.is_dir(), project)
        return project

    @staticmethod
    def _state_note(project: Path) -> Path:
        matches = []
        for note in project.rglob("*.md"):
            if "research-purchase:id=state" in note.read_text(encoding="utf-8"):
                matches.append(note)
        if len(matches) != 1:
            raise AssertionError(
                f"expected one state note in {project}, found {len(matches)}"
            )
        return matches[0]

    @staticmethod
    def _managed_note(project: Path, document_id: str) -> Path:
        marker = f"research-purchase:id={document_id}"
        matches = [
            note for note in project.rglob("*.md")
            if marker in note.read_text(encoding="utf-8")
        ]
        if len(matches) != 1:
            raise AssertionError(
                f"expected one {document_id} note in {project}, found {len(matches)}"
            )
        return matches[0]

    @staticmethod
    def _insert_dispatch_contract(agent_brief: str, contract: str) -> str:
        marker = "<!-- research-purchase:section=route-handoff -->"
        if marker not in agent_brief:
            raise AssertionError("agent brief has no route-handoff marker")
        return agent_brief.replace(marker, contract.rstrip() + "\n\n" + marker, 1)

    @staticmethod
    def _contract_rows(contract: str) -> dict[str, str]:
        return {
            row[0].strip(): row[1].strip()
            for row in parse_markdown_table_after_marker(contract, "dispatch-contract")
            if len(row) == 2
        }

    @staticmethod
    def _with_mode(decision: str, state: str, mode: str) -> tuple[str, str]:
        choices = {
            "true-independent": "| true-independent | isolated-agent | true | D-001 |",
            "sequential-rederivation": (
                "| sequential-rederivation | same-model-rederivation | false | D-001 |"
            ),
            "single-pass": "| single-pass | none | false | D-001 |",
        }
        decision = decision.replace(
            "| true-independent | isolated-agent | true | D-001 |",
            choices[mode],
            1,
        )
        state = state.replace(
            "research-purchase:agent-mode=true-independent",
            f"research-purchase:agent-mode={mode}",
            1,
        )
        return decision, state

    def _run_sync(self, project: Path) -> dict[str, object]:
        completed = subprocess.run(
            [sys.executable, str(SYNC_SCRIPT), "--project", str(project)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        return json.loads(completed.stdout)

    def test_canonical_runner_requires_the_completed_third_project(self) -> None:
        self.assertIn((THIRD_PROJECT_ENV, "directory"), run_real_acceptance.REAL_INPUTS)

    def test_real_gate_runs_in_the_projects_declared_agent_mode(self) -> None:
        project = self._third_project()
        state = self._state_note(project).read_text(encoding="utf-8")
        self.assertIn("research-purchase:profile=standard", state)
        self.assertIn("research-purchase:agent-mode=true-independent", state)

        with tempfile.TemporaryDirectory() as raw:
            mutated = Path(raw) / "third-project-single-pass"
            shutil.copytree(project, mutated)
            mutated_state = self._state_note(mutated)
            mutated_state.write_text(
                mutated_state.read_text(encoding="utf-8").replace(
                    "research-purchase:agent-mode=true-independent",
                    "research-purchase:agent-mode=single-pass",
                    1,
                ),
                encoding="utf-8",
            )
            measurement = pipeline.pipeline_measurement(
                RUNTIME_MODE_CHECK,
                entry_point="validate_project.py --gate intake-review",
                project=str(project),
                real_project=True,
                given=project,
                mutated=mutated,
                mutation=(
                    "the same completed project declares single-pass, so the gate "
                    "must stop expecting route B instead of retaining the original mode"
                ),
                rows_seen=("found_document_ids",),
                rows_fired_on=("expected_document_ids",),
            )

        self.assertEqual(measurement["rows_fired_on"], 14)
        self.assertEqual(measurement["rows_fired_on_mutated"], 13)

    def test_completed_third_run_refuses_its_blank_agent_brief(self) -> None:
        project = self._third_project()
        report = validate_agent_brief_contract(
            self._managed_note(project, "decision-contract").read_text(encoding="utf-8"),
            self._managed_note(project, "state").read_text(encoding="utf-8"),
            self._managed_note(project, "agent-brief").read_text(encoding="utf-8"),
            "true-independent",
            "standard",
        )
        self.assertIn("dispatch-contract-missing", report["issues"])
        self.assertIn("Coverage: International market set", report["details"]["refused_fields"])
        self.assertEqual(
            report["details"]["expected_contract"]["Coverage: International market set"],
            "NL, PL, DE — price reference only; an import cannot satisfy H-006",
        )

    def test_complete_contract_passes_and_one_dropped_market_is_refused(self) -> None:
        project = self._third_project()
        decision = self._managed_note(project, "decision-contract").read_text(encoding="utf-8")
        state = self._managed_note(project, "state").read_text(encoding="utf-8")
        brief = self._managed_note(project, "agent-brief").read_text(encoding="utf-8")
        complete = self._insert_dispatch_contract(
            brief,
            render_dispatch_contract(decision, state, "true-independent", "standard"),
        )
        accepted = validate_agent_brief_contract(
            decision, state, complete, "true-independent", "standard"
        )
        self.assertTrue(accepted["valid"], accepted)

        dropped = complete.replace(
            "NL, PL, DE — price reference only; an import cannot satisfy H-006",
            "NL, PL — price reference only; an import cannot satisfy H-006",
            1,
        )
        refused = validate_agent_brief_contract(
            decision, state, dropped, "true-independent", "standard"
        )
        self.assertIn(
            "dispatch-contract-scope-mismatch:International market set",
            refused["issues"],
        )
        self.assertIn("Coverage: International market set", refused["details"]["refused_fields"])

    def test_real_merge_refuses_one_route_from_a_different_brief(self) -> None:
        reports = pipeline.real_route_reports_path()
        if reports is None:
            self.skipTest("set RESEARCH_PURCHASE_REAL_ROUTE_REPORTS")

        def stale_one_report(_project: Path, repaired: list[str]) -> None:
            target = Path(sorted(repaired)[0])
            payload = json.loads(target.read_text(encoding="utf-8"))
            self.assertNotEqual(payload["brief_id"], "BRIEF-STALE")
            payload["brief_id"] = "BRIEF-STALE"
            target.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        measurement = pipeline.pipeline_measurement(
            SCOPE_HANDOFF_CHECK,
            entry_point=pipeline.MERGE_BINDING_ENTRY_POINT,
            project=str(reports),
            real_project=True,
            given=None,
            mutated=stale_one_report,
            mutation=(
                "one otherwise unchanged archived route report carries a stale "
                "Brief ID while every candidate and every other route stays intact"
            ),
            rows_seen=("details", "route_reports_seen"),
            rows_fired_on=("details", "route_reports_refused"),
        )

        self.assertEqual(measurement["rows_fired_on"], 0)
        self.assertEqual(measurement["rows_fired_on_mutated"], 1)

    def test_binding_failure_writes_nothing_to_the_real_inventory_copy(self) -> None:
        workspace = pipeline.real_agent_workspace_path()
        reports = pipeline.real_route_reports_path()
        if workspace is None or reports is None:
            self.skipTest("set the real project and archived route reports")
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = pipeline.copy_project(workspace, root)
            repaired_dir = root / "repaired"
            repaired_dir.mkdir()
            repaired: list[Path] = []
            for source in sorted(reports.glob("*.json")):
                target = repaired_dir / source.name
                normalized = pipeline._run_script(
                    "normalize_route_report.py",
                    "--report", str(source),
                    "--output", str(target),
                )
                if normalized.returncode == 0:
                    repaired.append(target)
            self.assertGreater(len(repaired), 1)
            stale = json.loads(repaired[0].read_text(encoding="utf-8"))
            stale["brief_id"] = "BRIEF-STALE"
            repaired[0].write_text(
                json.dumps(stale, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            inventory = self._managed_note(project, "inventory")
            before = inventory.read_bytes()
            arguments = ["--project", str(project)]
            for report_path in repaired:
                arguments.extend(("--report", str(report_path)))

            merged = pipeline._run_script("merge_route_reports.py", *arguments)

            self.assertEqual(merged.returncode, 2, merged.stdout or merged.stderr)
            self.assertIn("route-report-brief-id-mismatch", merged.stderr)
            self.assertEqual(inventory.read_bytes(), before)

    def test_contract_carries_budget_and_mode_specific_minimum_routes(self) -> None:
        project = self._third_project()
        decision = self._managed_note(project, "decision-contract").read_text(encoding="utf-8")
        state = self._managed_note(project, "state").read_text(encoding="utf-8")
        expected = {
            "true-independent": {
                "Primary route count": "2",
                "Route A minimum lanes": "catalog, adjacent",
                "Route B minimum lanes": "retail, experience",
                "Route B prior-route visibility": "no-peer-results-before-merge",
            },
            "sequential-rederivation": {
                "Primary route count": "2",
                "Route A minimum lanes": "catalog, adjacent",
                "Route B minimum lanes": "retail, experience",
                "Route B prior-route visibility": "no-route-a-results",
            },
            "single-pass": {
                "Primary route count": "1",
                "Route A minimum lanes": "catalog, retail, experience, adjacent",
                "Route A prior-route visibility": "not-applicable",
            },
        }

        for mode, mode_expected in expected.items():
            with self.subTest(mode=mode):
                mode_decision, mode_state = self._with_mode(decision, state, mode)
                rows = self._contract_rows(
                    render_dispatch_contract(mode_decision, mode_state, mode, "standard")
                )
                self.assertEqual(rows["Route assignment policy"], "minimum-obligations-not-exclusive-v1")
                self.assertEqual(rows["Scope sharing policy"], "same-verified-contract-for-every-route-v1")
                self.assertIn("E1 brand enumeration", rows["Budget 2"])
                for field, value in mode_expected.items():
                    self.assertEqual(rows[field], value)
                if mode == "single-pass":
                    self.assertNotIn("Route B owner", rows)

    def test_sync_is_idempotent_and_scope_change_replaces_the_contract(self) -> None:
        project = self._third_project()
        with tempfile.TemporaryDirectory() as raw:
            working = Path(raw) / "third-project-sync"
            shutil.copytree(project, working)

            first = self._run_sync(working)
            brief_path = self._managed_note(working, "agent-brief")
            first_content = brief_path.read_text(encoding="utf-8")
            first_rows = self._contract_rows(first_content)
            second = self._run_sync(working)

            self.assertTrue(first["changed"])
            self.assertFalse(second["changed"])
            self.assertEqual(first["target_document_id"], "agent-brief")
            self.assertEqual(first_content, brief_path.read_text(encoding="utf-8"))
            self.assertEqual(first_content.count("research-purchase:section=dispatch-contract"), 1)

            decision_path = self._managed_note(working, "decision-contract")
            changed_decision = decision_path.read_text(encoding="utf-8").replace(
                "NL, PL, DE — price reference only; an import cannot satisfy H-006",
                "NL, PL — price reference only; an import cannot satisfy H-006",
                1,
            )
            decision_path.write_text(changed_decision, encoding="utf-8")
            third = self._run_sync(working)
            third_content = brief_path.read_text(encoding="utf-8")
            third_rows = self._contract_rows(third_content)

            self.assertTrue(third["changed"])
            self.assertNotEqual(first_rows["Brief ID"], third_rows["Brief ID"])
            self.assertEqual(third_content.count("research-purchase:section=dispatch-contract"), 1)
            self.assertNotIn("NL, PL, DE — price reference", third_content)

    def test_quick_sync_targets_state_and_the_intake_gate_validates_it(self) -> None:
        project = self._third_project()
        with tempfile.TemporaryDirectory() as raw:
            working = Path(raw) / "third-project-quick-sync"
            shutil.copytree(project, working)
            state_path = self._managed_note(working, "state")
            decision_path = self._managed_note(working, "decision-contract")
            brief_path = self._managed_note(working, "agent-brief")
            state = state_path.read_text(encoding="utf-8").replace(
                "research-purchase:profile=standard",
                "research-purchase:profile=quick",
                1,
            )
            decision, state = self._with_mode(
                decision_path.read_text(encoding="utf-8"), state, "single-pass"
            )
            state_path.write_text(state, encoding="utf-8")
            decision_path.write_text(decision, encoding="utf-8")
            original_brief = brief_path.read_text(encoding="utf-8")

            result = self._run_sync(working)
            synced_state = state_path.read_text(encoding="utf-8")
            report = validate_agent_brief_contract(
                decision, synced_state, synced_state, "single-pass", "quick"
            )
            _source, files = load_project_markdown(str(working))
            gate = validate_phase_gate(files, "quick", "single-pass", "intake-review")

            self.assertEqual(result["target_document_id"], "state")
            self.assertEqual(brief_path.read_text(encoding="utf-8"), original_brief)
            self.assertTrue(report["valid"], report)
            self.assertEqual(
                gate["details"]["dispatch_contract"]["received_contract"]["Brief ID"],
                result["brief_id"],
            )
            self.assertFalse(
                [issue for issue in gate["issues"] if issue.startswith("dispatch-")],
                gate,
            )

    def test_shipped_targets_require_sync_before_dispatch(self) -> None:
        project = self._third_project()
        decision = self._managed_note(project, "decision-contract").read_text(encoding="utf-8")
        state = self._managed_note(project, "state").read_text(encoding="utf-8")
        template_dir = Path(__file__).parent.parent / "assets" / "project-templates"
        cases = (
            ("standard", "true-independent", "03 — Agent brief.md"),
            ("quick", "true-independent", "00 — State and next action.md"),
        )
        for profile, mode, template_name in cases:
            with self.subTest(profile=profile):
                target = (template_dir / template_name).read_text(encoding="utf-8")
                self.assertIn("research-purchase:dispatch-contract-required=1", target)
                self.assertIn("research-purchase:dispatch-contract-anchor", target)
                report = validate_agent_brief_contract(
                    decision, state, target, mode, profile
                )
                self.assertIn("dispatch-contract-missing", report["issues"])

    def test_verified_brief_binds_required_routes_without_banning_supplements(self) -> None:
        project = self._third_project()
        decision = self._managed_note(project, "decision-contract").read_text(encoding="utf-8")
        state = self._managed_note(project, "state").read_text(encoding="utf-8")
        blank_brief = self._managed_note(project, "agent-brief").read_text(encoding="utf-8")
        cases = {
            "true-independent": [
                {"route_id": "A", "lane_ids": ["catalog", "adjacent"]},
                {"route_id": "B", "lane_ids": ["retail", "experience"]},
            ],
            "sequential-rederivation": [
                {"route_id": "A", "lane_ids": ["catalog", "adjacent"]},
                {"route_id": "B", "lane_ids": ["retail", "experience"]},
            ],
            "single-pass": [
                {
                    "route_id": "A",
                    "lane_ids": ["catalog", "retail", "experience", "adjacent"],
                },
            ],
        }

        for mode, routes in cases.items():
            with self.subTest(mode=mode):
                mode_decision, mode_state = self._with_mode(decision, state, mode)
                brief = self._insert_dispatch_contract(
                    blank_brief,
                    render_dispatch_contract(
                        mode_decision, mode_state, mode, "standard"
                    ),
                )
                binding = agent_contract.resolve_dispatch_binding(
                    mode_decision, mode_state, brief, mode, "standard"
                )
                payloads = [
                    {**route, "brief_id": binding["brief_id"]} for route in routes
                ]
                payloads.append(
                    {
                        "route_id": "SUPPLEMENT-C",
                        "brief_id": binding["brief_id"],
                        "lane_ids": ["retail"],
                    }
                )
                report = route_report.validate_route_set_binding(payloads, binding)

                self.assertTrue(report["valid"], report)
                self.assertEqual(report["details"]["route_reports_refused"], 0)
                self.assertEqual(
                    report["details"]["required_routes_satisfied"],
                    len(routes),
                )

    def test_binding_refuses_stale_mixed_duplicate_and_incomplete_routes(self) -> None:
        binding = {
            "brief_id": "BRIEF-CURRENT",
            "migration": "verified-contract",
            "required_route_lanes": [
                ["catalog", "adjacent"],
                ["retail", "experience"],
            ],
        }
        valid = [
            {
                "route_id": "A",
                "brief_id": "BRIEF-CURRENT",
                "lane_ids": ["catalog", "adjacent"],
            },
            {
                "route_id": "B",
                "brief_id": "BRIEF-CURRENT",
                "lane_ids": ["retail", "experience"],
            },
        ]
        mutations = {
            "stale-and-mixed": (
                [{**valid[0], "brief_id": "BRIEF-OLD"}, valid[1]],
                "route-report-brief-id-mismatch",
            ),
            "duplicate-route": (
                [valid[0], {**valid[1], "route_id": "A"}],
                "route-report-route-id-duplicate",
            ),
            "missing-experience": (
                [valid[0], {**valid[1], "lane_ids": ["retail"]}],
                "route-report-route-obligations-unmet",
            ),
        }
        for name, (payloads, expected_issue) in mutations.items():
            with self.subTest(case=name):
                report = route_report.validate_route_set_binding(payloads, binding)
                self.assertFalse(report["valid"], report)
                self.assertIn(expected_issue, report["issues"])

    def test_legacy_brief_id_binds_without_inventing_new_lane_obligations(self) -> None:
        workspace = pipeline.real_agent_workspace_path()
        if workspace is None:
            self.skipTest("set RESEARCH_PURCHASE_REAL_PROJECT to the tent project root")
        decision = self._managed_note(workspace, "decision-contract").read_text(encoding="utf-8")
        state = self._managed_note(workspace, "state").read_text(encoding="utf-8")
        brief = self._managed_note(workspace, "agent-brief").read_text(encoding="utf-8")
        binding = agent_contract.resolve_dispatch_binding(
            decision, state, brief, "true-independent", "standard"
        )

        self.assertEqual(binding["brief_id"], "BR-001")
        self.assertEqual(binding["migration"], "legacy-populated")
        self.assertEqual(binding["required_route_lanes"], [])


if __name__ == "__main__":
    unittest.main()
