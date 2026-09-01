#!/usr/bin/env python3
"""Acceptance tests for research-purchase package 7."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
TEMPLATES = SKILL / "assets" / "project-templates"
PROFILES = ("quick", "standard", "full")
AGENT_MODES = ("true-independent", "sequential-rederivation", "single-pass")
EXPECTED_COUNTS = {
    ("quick", "true-independent"): 7,
    ("quick", "sequential-rederivation"): 7,
    ("quick", "single-pass"): 7,
    ("standard", "true-independent"): 14,
    ("standard", "sequential-rederivation"): 14,
    ("standard", "single-pass"): 13,
    ("full", "true-independent"): 19,
    ("full", "sequential-rederivation"): 19,
    ("full", "single-pass"): 16,
}


def run_script(
    name: str, args: list[str], payload: object | None = None
) -> subprocess.CompletedProcess[str]:
    args = list(args)
    if name == "init_project.py" and "--user-language" not in args:
        args.extend(["--user-language", "en"])
    if name == "init_project.py" and "--schema-version" not in args:
        args.extend(["--schema-version", "3"])
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        input=None if payload is None else json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )


def read_template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def read_reference(name: str) -> str:
    return (SKILL / "references" / name).read_text(encoding="utf-8")


def init_project(path: Path, profile: str, agent_mode: str) -> None:
    result = run_script(
        "init_project.py",
        [
            "--path",
            str(path),
            "--profile",
            profile,
            "--agent-mode",
            agent_mode,
        ],
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)


class ResearchPurchasePackage7Acceptance(unittest.TestCase):
    def test_rule_01_above_budget_never_means_coverage_exclusion(self) -> None:
        missing: list[str] = []
        for profile in PROFILES:
            for agent_mode in AGENT_MODES:
                with tempfile.TemporaryDirectory() as target:
                    project = Path(target)
                    init_project(project, profile, agent_mode)
                    contract = next(project.rglob("01 — *.md")).read_text(encoding="utf-8")
                    inventory = next(project.rglob("12 — *.md")).read_text(encoding="utf-8")
                    combined = contract + "\n" + inventory
                    for phrase in (
                        "Exploration band",
                        "Above-budget candidates remain visible during coverage",
                        "A hard budget cut requires a user decision ID",
                    ):
                        if phrase not in combined:
                            missing.append(f"{profile}/{agent_mode}: {phrase}")
        self.assertEqual(missing, [], "\n".join(missing))

    def test_rule_02_same_scale_handoff_requires_shared_contract(self) -> None:
        brief = read_template("03 — Agent brief.md")
        route_a = read_template("31 — Route A assessments.md")
        route_b = read_template("32 — Route B assessments.md")
        method = read_reference("multi-agent.md")
        combined = "\n".join((brief, route_a, route_b, method))
        for field in (
            "brief_id",
            "weight_matrix_id",
            "criteria_value_function_version",
            "lane_id",
            "new_skus",
            "evidence_status",
            "eligibility_unknowns",
            "conflict_ids",
            "coverage_gaps",
        ):
            self.assertIn(field, combined)
        self.assertIn("facts-only handoff", combined)
        self.assertIn("Coordinator is a role", combined)
        self.assertIn("may be one of the research agents", combined)

    def test_rule_03_base_and_scenario_scores_never_share_identity(self) -> None:
        invalid_cr_payload = {
            "criteria": ["a", "b"],
            "matrix": [[1, 1], [1, 1]],
            "accepted_cr": {
                "decision_id": "D-700",
                "threshold": 1.01,
                "reason": "Invalid upper bound",
            },
        }
        invalid = run_script("ahp_weights.py", ["-"], invalid_cr_payload)
        self.assertEqual(invalid.returncode, 2, invalid.stdout)
        self.assertIn("at most 1.0", invalid.stderr)

        preferences = read_template("30 — Preferences and value functions.md")
        shortlist = read_template("33 — Robustness and shortlist.md")
        method = read_reference("scoring.md")
        combined = "\n".join((preferences, shortlist, method))
        self.assertIn("weight_matrix_id", combined)
        self.assertIn("scenario_id", combined)
        self.assertIn("separate score column or section", combined)
        self.assertIn("never merge different matrix IDs into one base ranking", combined)

    def test_rule_04_conflicting_nonfunctional_fact_adds_finalist_buffer(self) -> None:
        evidence = read_reference("evidence-and-coverage.md")
        workflow = read_reference("workflow.md")
        shortlist = read_template("33 — Robustness and shortlist.md")
        finalists = read_template("40 — Finalist research.md")
        combined = "\n".join((evidence, workflow, shortlist, finalists))
        self.assertIn("non-functional-constraint", combined)
        self.assertIn("CF-###", combined)
        self.assertIn("does not automatically exclude", combined)
        self.assertIn("before the finalist list is frozen", combined)
        self.assertIn("retain 1–2 additional finalists", combined)

    def test_rule_05_point_data_reports_interval_reason_unavailable(self) -> None:
        point_payload = {
            "criteria": [
                {"id": "q", "weight": 1.0, "value_points": [[0, 0], [100, 100]]}
            ],
            "options": [
                {"id": "a", "values": {"q": 80}},
                {"id": "b", "values": {"q": 70}},
            ],
        }
        point = run_script("score_options.py", ["-"], point_payload)
        self.assertEqual(point.returncode, 0, point.stderr)
        point_sensitivity = json.loads(point.stdout)["sensitivity"]
        self.assertEqual(
            point_sensitivity.get("interval_equivalence_evidence"),
            "unavailable-no-nonzero-intervals",
        )

        interval_payload = {
            "criteria": point_payload["criteria"],
            "options": [
                {"id": "a", "values": {"q": {"low": 70, "high": 90}}},
                {"id": "b", "values": {"q": 75}},
            ],
        }
        interval = run_script("score_options.py", ["-"], interval_payload)
        self.assertEqual(interval.returncode, 0, interval.stderr)
        interval_sensitivity = json.loads(interval.stdout)["sensitivity"]
        self.assertEqual(interval_sensitivity.get("interval_equivalence_evidence"), "available")

    def test_rule_06_enabled_nonfunctional_field_cannot_be_silently_eligible(self) -> None:
        contract = read_template("01 — Decision contract.md")
        facts = read_template("20 — Canonical facts and sources.md")
        scoring = read_reference("scoring.md")
        combined = "\n".join((contract, facts, scoring))
        self.assertIn("non-functional-constraint", combined)
        self.assertIn("Enable / disable / undecided", combined)
        self.assertIn("Activation decision ID", combined)
        self.assertIn("missing or conflicting → pending-verification", combined)
        self.assertIn("Unselected incidental facts remain context", combined)

    def test_rule_07_default_shortlist_preserves_every_profile(self) -> None:
        shortlist = read_template("33 — Robustness and shortlist.md")
        scoring = read_reference("scoring.md")
        combined = shortlist + "\n" + scoring
        self.assertIn("Default shortlist size: 8–10", combined)
        self.assertIn("at least one representative of every relevant profile", combined)
        self.assertIn("expand beyond 10", combined)
        self.assertIn("Product class", shortlist)
        self.assertIn("check the pair that crosses the proposed boundary", combined)

    def test_rule_08_purchase_learning_block_keeps_profile_counts(self) -> None:
        purchase = read_template("50 — Decision and purchase plan.md")
        acceptance = read_template("51 — Acceptance and experience.md")
        for phrase in (
            "## R-14 — Purchase outcome and learning",
            "Exact model/SKU and package",
            "Seller and purchase date",
            "Paid price and currency",
            "Reason in the user's own words",
            "Matched the recommendation: yes / no",
            "Decisive criterion, fact, or circumstance",
            "Rejected alternative and any regret",
            "Transferable rule, criterion, or threshold",
            "Record `unknown` rather than infer",
        ):
            self.assertIn(phrase, purchase)
        self.assertIn("canonical R-14 block", acceptance)

        for profile in PROFILES:
            for agent_mode in AGENT_MODES:
                with self.subTest(profile=profile, agent_mode=agent_mode):
                    with tempfile.TemporaryDirectory() as target:
                        project = Path(target)
                        init_project(project, profile, agent_mode)
                        self.assertEqual(
                            len(list(project.rglob("*.md"))),
                            EXPECTED_COUNTS[(profile, agent_mode)],
                        )
                        validated = run_script(
                            "validate_project.py",
                            [str(project), "--profile", profile, "--agent-mode", agent_mode],
                        )
                        self.assertEqual(
                            validated.returncode,
                            0,
                            validated.stdout or validated.stderr,
                        )


if __name__ == "__main__":
    unittest.main()
