#!/usr/bin/env python3
"""Acceptance tests for research-purchase package 6."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"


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


def score(payload: dict[str, object], *extra_args: str) -> subprocess.CompletedProcess[str]:
    constraints = payload.get("hard_constraints", [])
    if constraints and "fact_contract" not in payload:
        payload["fact_contract"] = [
            {
                "field": item["field"],
                "constraint_kind": item.get("constraint_kind", "product"),
                "price_condition": item.get("price_condition", ""),
            }
            for item in constraints
        ]
    return run_script("score_options.py", ["-", *extra_args], payload)


def criterion(
    criterion_id: str = "q",
    weight: float = 1.0,
    uncertainty_class: str | None = None,
) -> dict[str, object]:
    item: dict[str, object] = {
        "id": criterion_id,
        "weight": weight,
        "value_points": [[0, 0], [100, 100]],
    }
    if uncertainty_class is not None:
        item["uncertainty_class"] = uncertainty_class
    return item


def analogy_payload() -> dict[str, object]:
    return {
        "criteria": [
            criterion("q1", 0.5, "required"),
            criterion("q2", 0.5, "important"),
        ],
        "uncertainty_handling": {
            "mode": "analogy-penalty",
            "classification_decision_id": "D-017",
        },
        "options": [
            {
                "id": "one-unknown",
                "values": {
                    "q1": {
                        "status": "unknown",
                        "utility": 60,
                        "analogy_basis": "same platform",
                    },
                    "q2": 50,
                },
            },
            {
                "id": "two-unknowns",
                "values": {
                    "q1": {
                        "status": "unknown",
                        "utility": 60,
                        "analogy_basis": "same platform",
                    },
                    "q2": {
                        "status": "unknown",
                        "utility": 50,
                        "analogy_basis": "same series",
                    },
                },
            },
        ],
    }


class ResearchPurchasePackage6Acceptance(unittest.TestCase):
    def test_rule_01_leader_group_members_are_pairwise_equal_to_leader(self) -> None:
        payload = {
            "criteria": [criterion()],
            "uncertainty_handling": {"mode": "interval"},
            "options": [
                {"id": "leader", "values": {"q": 88}},
                {"id": "known-72", "values": {"q": 72}},
                {"id": "known-55", "values": {"q": 55}},
                {"id": "wide", "values": {"q": None}},
                {"id": "known-40", "values": {"q": 40}},
            ],
        }
        result = score(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(
            set(output["sensitivity"]["base_top_practically_equal"]),
            {"leader", "wide"},
        )
        rows = {row["id"]: row for row in output["results"]}
        self.assertTrue(rows["wide"]["practically_equal_to_eligible_leader"])
        self.assertIn(
            "overlap-from-unverified", rows["wide"]["practical_equivalence_reasons"]
        )
        self.assertFalse(rows["known-72"]["practically_equal_to_eligible_leader"])

    def test_rule_02_neighbor_chain_is_not_one_transitive_group(self) -> None:
        payload = {
            "criteria": [criterion()],
            "options": [
                {"id": f"O{i}", "values": {"q": value}}
                for i, value in enumerate((100, 97, 94, 91, 88, 85, 82))
            ],
        }
        result = score(payload, "--materiality", "3")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(
            any(
                {"O0", "O6"} <= set(group["ids"])
                for group in output["sensitivity"]["practically_equal_groups"]
            )
        )

    def test_rule_03_unknown_hard_fact_is_pending_for_every_operator(self) -> None:
        operators = (
            "==",
            "!=",
            "<",
            "<=",
            ">",
            ">=",
            "in",
            "not-in",
            "any-in",
            "none-in",
        )
        for operator in operators:
            with self.subTest(operator=operator):
                list_operator = operator in {"any-in", "none-in"}
                actual: object = ["aluminium", "unknown"] if list_operator else "unknown"
                boundary: object = (
                    ["fiberglass"]
                    if operator in {"in", "not-in", "any-in", "none-in"}
                    else "x"
                )
                payload = {
                    "criteria": [criterion()],
                    "hard_constraints": [
                        {"id": "H", "field": "f", "op": operator, "value": boundary}
                    ],
                    "options": [
                        {"id": "x", "facts": {"f": actual}, "values": {"q": 50}}
                    ],
                }
                result = score(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    json.loads(result.stdout)["result_groups"]["pending_verification"],
                    ["x"],
                )

    def test_rule_04_incompatible_hard_types_are_always_errors(self) -> None:
        payload = {
            "criteria": [criterion()],
            "hard_constraints": [
                {"id": "H", "field": "season", "op": "in", "value": ["3-season"]}
            ],
            "options": [
                {"id": "x", "facts": {"season": 3}, "values": {"q": 50}}
            ],
        }
        result = score(payload)
        self.assertEqual(result.returncode, 2)
        self.assertIn("incomparable", result.stderr)

    def test_rule_05_all_profiles_merge_and_allowed_extra_note_validate(self) -> None:
        with tempfile.TemporaryDirectory() as target, tempfile.TemporaryDirectory() as full:
            quick = run_script(
                "init_project.py",
                ["--path", target, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            self.assertEqual(quick.returncode, 0, quick.stderr)
            state_path = next(
                path
                for path in Path(target).rglob("*.md")
                if "research-purchase:id=state" in path.read_text(encoding="utf-8")
            )
            state_path.write_text(
                state_path.read_text(encoding="utf-8")
                + "\nVisible user note that merge must preserve.\n",
                encoding="utf-8",
            )
            merged = run_script(
                "init_project.py",
                [
                    "--path",
                    target,
                    "--profile",
                    "standard",
                    "--agent-mode",
                    "single-pass",
                    "--merge",
                ],
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            merged_state = state_path.read_text(encoding="utf-8")
            self.assertIn("Visible user note that merge must preserve.", merged_state)
            self.assertIn("research-purchase:profile=standard", merged_state)
            self.assertIn("research-purchase:agent-mode=single-pass", merged_state)
            full_init = run_script(
                "init_project.py",
                ["--path", full, "--profile", "full", "--agent-mode", "single-pass"],
            )
            self.assertEqual(full_init.returncode, 0, full_init.stderr)
            issue = next(Path(full).rglob("13 — *.md"))
            Path(target, "90 — Agent workspace", issue.name).write_text(
                issue.read_text(encoding="utf-8"), encoding="utf-8"
            )
            checked = run_script(
                "validate_project.py",
                [target, "--profile", "standard", "--agent-mode", "single-pass"],
            )
            self.assertEqual(checked.returncode, 0, checked.stdout or checked.stderr)
            output = json.loads(checked.stdout)
            self.assertEqual(output["out_of_profile_document_ids"], ["issue-ledger"])

    def test_rule_06_more_unknowns_never_raise_analogy_penalty_score(self) -> None:
        result = score(analogy_payload())
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = {row["id"]: row for row in json.loads(result.stdout)["results"]}
        self.assertIn("uncertainty_penalty", rows["one-unknown"])
        self.assertIn("uncertainty_penalty", rows["two-unknowns"])
        self.assertEqual(rows["one-unknown"]["uncertainty_penalty"], 5.0)
        self.assertEqual(rows["two-unknowns"]["uncertainty_penalty"], 7.5)
        self.assertEqual(rows["one-unknown"]["score_before_uncertainty_penalty"]["mid"], 55.0)
        self.assertEqual(len(rows["two-unknowns"]["needs_confirmation"]), 2)
        self.assertGreater(rows["one-unknown"]["score_mid"], rows["two-unknowns"]["score_mid"])
        self.assertLess(
            rows["one-unknown"]["uncertainty_penalty"],
            rows["two-unknowns"]["uncertainty_penalty"],
        )

    def test_rule_07_premium_contract_excludes_price_and_caps_rows(self) -> None:
        text = (SKILL / "assets/project-templates/40 — Finalist research.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Maximum 3 data rows", text)
        self.assertIn("Exclude the price criterion", text)
        self.assertIn("| Premium | What it buys |", text)

    def test_rule_08_accepted_high_cr_is_persisted(self) -> None:
        payload: dict[str, object] = {
            "criteria": ["a", "b", "c"],
            "matrix": [[1, 5, 5], [1 / 5, 1, 5], [1 / 5, 1 / 5, 1]],
        }
        baseline_result = run_script("ahp_weights.py", ["-"], payload)
        self.assertEqual(baseline_result.returncode, 0, baseline_result.stderr)
        baseline = json.loads(baseline_result.stdout)
        self.assertGreater(baseline["consistency_ratio"], 0.10)
        payload["accepted_cr"] = {
            "decision_id": "D-042",
            "threshold": baseline["consistency_ratio"] + 0.01,
            "reason": "User accepts exploratory weights",
        }
        result = run_script("ahp_weights.py", ["-"], payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["consistency_status"], "accepted-by-user")
        self.assertEqual(output["accepted_cr"]["decision_id"], "D-042")
        invalid_cases = (
            {"decision_id": "agent-choice", "threshold": baseline["consistency_ratio"] + 0.01,
             "reason": "Not a user decision"},
            {"decision_id": "D-042", "threshold": baseline["consistency_ratio"] - 0.01,
             "reason": "Too low"},
            {"decision_id": "D-042", "threshold": baseline["consistency_ratio"] + 0.01,
             "reason": ""},
        )
        for accepted_cr in invalid_cases:
            with self.subTest(accepted_cr=accepted_cr):
                invalid_payload = dict(payload)
                invalid_payload["accepted_cr"] = accepted_cr
                invalid = run_script("ahp_weights.py", ["-"], invalid_payload)
                self.assertEqual(invalid.returncode, 2)

    def test_rule_09_unknown_requires_user_approved_required_or_important_class(self) -> None:
        for criteria, handling in (
            ([criterion()], {"mode": "analogy-penalty"}),
            ([criterion(uncertainty_class="required")], {"mode": "analogy-penalty"}),
        ):
            with self.subTest(criteria=criteria, handling=handling):
                payload = {
                    "criteria": criteria,
                    "uncertainty_handling": handling,
                    "options": [
                        {
                            "id": "x",
                            "values": {
                                "q": {
                                    "status": "unknown",
                                    "utility": 60,
                                    "analogy_basis": "same platform",
                                }
                            },
                        }
                    ],
                }
                result = score(payload)
                self.assertEqual(result.returncode, 2)
                self.assertIn("user-approved uncertainty_class", result.stderr)

    def test_rule_10_each_substantive_message_contract_has_plain_next_step(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("End every substantive workflow message", text)
        self.assertIn("1–3 plain-language sentences", text)


if __name__ == "__main__":
    unittest.main()
