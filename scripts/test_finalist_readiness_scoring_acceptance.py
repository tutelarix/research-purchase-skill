#!/usr/bin/env python3
"""Finalist claims depend on decision-impact intervals, not weight thresholds."""

from __future__ import annotations

import copy
import unittest

from _pipeline_acceptance import (
    REAL_THIRD_PROJECT_ENV,
    pipeline_measurement,
    real_third_project_path,
)
from _scoring_readiness import validate_finalist_count_alignment
from test_package8b_acceptance import json_output, run_script


SCORER = "score_options.py"


def scoring_payload() -> dict[str, object]:
    return {
        "finalist_count": 1,
        "criteria": [
            {
                "id": "reviews",
                "weight": 0.314,
                "shape": "linear",
                "uncertainty_class": "important",
                "evidence_policy": "experience",
                "value_points": [[0, 0], [100, 100]],
                "unknown_utility": [40, 40],
            },
            {
                "id": "risk",
                "weight": 0.203,
                "shape": "linear",
                "uncertainty_class": "important",
                "evidence_policy": "experience",
                "value_points": [[0, 0], [100, 100]],
                "unknown_utility": [40, 40],
            },
            {
                "id": "other",
                "weight": 0.483,
                "shape": "linear",
                "uncertainty_class": "important",
                "evidence_policy": "fact",
                "value_points": [[0, 0], [100, 100]],
            },
        ],
        "options": [
            {
                "id": "half-imputed",
                "values": {
                    "reviews": None,
                    "risk": None,
                    "other": {
                        "utility": 100,
                        "evidence_status": "verified-primary",
                        "evidence_source": "manufacturer specification",
                    },
                },
            },
            {
                "id": "fully-researched",
                "values": {
                    "reviews": {
                        "utility": 60,
                        "evidence_status": "anecdotal",
                        "evidence_source": "bounded owner review search",
                    },
                    "risk": {
                        "utility": 60,
                        "evidence_status": "anecdotal",
                        "evidence_source": "bounded owner issue search",
                    },
                    "other": {
                        "utility": 60,
                        "evidence_status": "verified-primary",
                        "evidence_source": "manufacturer specification",
                    },
                },
            },
        ],
        "uncertainty_handling": {"mode": "interval"},
    }


def payload_with_unknown_weights(
    weights: list[float], *, finalist_count: int,
) -> dict[str, object]:
    resolved_weight = 1.0 - sum(weights)
    criteria = [
        {
            "id": f"unknown-{index}",
            "weight": weight,
            "shape": "linear",
            "value_points": [[0, 0], [100, 100]],
            "unknown_utility": [100, 100],
        }
        for index, weight in enumerate(weights, start=1)
    ]
    criteria.append(
        {
            "id": "resolved",
            "weight": resolved_weight,
            "shape": "linear",
            "value_points": [[0, 0], [100, 100]],
        }
    )
    return {
        "finalist_count": finalist_count,
        "criteria": criteria,
        "options": [
            {
                "id": "uncertain-leader",
                "values": {
                    **{
                        f"unknown-{index}": None
                        for index in range(1, len(weights) + 1)
                    },
                    "resolved": 100,
                },
            },
            {
                "id": "resolved-competitor",
                "values": {
                    **{
                        f"unknown-{index}": 70
                        for index in range(1, len(weights) + 1)
                    },
                    "resolved": 70,
                },
            },
        ],
        "uncertainty_handling": {"mode": "interval"},
    }


def dominant_leader_payload(
    *, unknown_weight: float, finalist_count: int,
) -> dict[str, object]:
    return {
        "finalist_count": finalist_count,
        "criteria": [
            {
                "id": "unknown",
                "weight": unknown_weight,
                "shape": "linear",
                "value_points": [[0, 0], [100, 100]],
                "unknown_utility": [100, 100],
            },
            {
                "id": "resolved",
                "weight": 1.0 - unknown_weight,
                "shape": "linear",
                "value_points": [[0, 0], [100, 100]],
            },
        ],
        "options": [
            {
                "id": "dominant-leader",
                "values": {"unknown": None, "resolved": 100},
            },
            {
                "id": "resolved-competitor",
                "values": {"unknown": 50, "resolved": 50},
            },
        ],
        "uncertainty_handling": {"mode": "interval"},
    }


def fully_resolved_payload(*, finalist_count: int | None = 1) -> dict[str, object]:
    payload: dict[str, object] = {
        "criteria": [
            {
                "id": "fit",
                "weight": 1.0,
                "shape": "linear",
                "value_points": [[0, 0], [100, 100]],
            }
        ],
        "options": [
            {"id": "leader", "values": {"fit": 90}},
            {"id": "runner-up", "values": {"fit": 70}},
        ],
    }
    if finalist_count is not None:
        payload["finalist_count"] = finalist_count
    return payload


def score(payload: dict[str, object]) -> dict[str, object]:
    result = run_script(SCORER, "-", stdin=payload)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json_output(result)


def option(report: dict[str, object], option_id: str) -> dict[str, object]:
    return next(item for item in report["results"] if item["id"] == option_id)


class FinalistReadinessScoringAcceptance(unittest.TestCase):
    def test_high_weight_unknown_stays_visible_but_has_no_finalist_rank(self) -> None:
        report = score(scoring_payload())
        rows = {item["id"]: item for item in report["results"]}

        self.assertEqual(set(rows), {"half-imputed", "fully-researched"})
        self.assertEqual(rows["half-imputed"]["rank"], 1)
        self.assertIsNone(rows["half-imputed"]["finalist_rank"])
        self.assertEqual(rows["half-imputed"]["finalist_membership"], "possible")
        self.assertEqual(rows["half-imputed"]["finalist_rank_range"], [1, 2])
        self.assertEqual(
            rows["half-imputed"]["finalist_readiness"],
            "needs-targeted-research",
        )
        self.assertAlmostEqual(rows["half-imputed"]["unresolved_weight_total"], 0.517)
        self.assertEqual(
            rows["half-imputed"]["decisive_unresolved_criteria"],
            ["reviews", "risk"],
        )
        self.assertEqual(
            report["result_groups"]["needs_targeted_research"],
            ["half-imputed"],
        )
        self.assertEqual(report["options_with_unstable_finalist_membership"], 2)
        self.assertEqual(report["options_with_decisive_unresolved_membership"], 1)

    def test_resolving_the_decisive_unknowns_restores_finalist_rank(self) -> None:
        payload = scoring_payload()
        values = payload["options"][0]["values"]
        values["reviews"] = {
            "utility": 40,
            "evidence_status": "anecdotal",
            "evidence_source": "bounded owner review search",
        }
        values["risk"] = {
            "utility": 40,
            "evidence_status": "anecdotal",
            "evidence_source": "bounded owner issue search",
        }

        report = score(payload)
        row = option(report, "half-imputed")

        self.assertEqual(report["result_groups"]["finalist_ready"], ["half-imputed"])
        self.assertEqual(report["result_groups"]["needs_targeted_research"], [])
        self.assertEqual(row["finalist_membership"], "certain")
        self.assertEqual(row["finalist_rank_range"], [1, 1])
        self.assertEqual(row["finalist_rank"], 1)
        self.assertEqual(row["finalist_readiness"], "ready")

    def test_three_eighteen_percent_unknowns_jointly_destabilize_membership(self) -> None:
        report = score(
            payload_with_unknown_weights([0.18, 0.18, 0.18], finalist_count=1)
        )
        row = option(report, "uncertain-leader")

        self.assertAlmostEqual(row["unresolved_weight_total"], 0.54)
        self.assertEqual(row["finalist_membership"], "possible")
        self.assertIsNone(row["finalist_rank"])

    def test_one_twenty_five_percent_unknown_can_be_decision_stable(self) -> None:
        report = score(
            dominant_leader_payload(unknown_weight=0.25, finalist_count=1)
        )
        row = option(report, "dominant-leader")

        self.assertEqual(row["finalist_membership"], "certain")
        self.assertEqual(row["finalist_rank_range"], [1, 1])
        self.assertEqual(row["finalist_rank"], 1)

    def test_no_finalist_count_means_no_definitive_finalist_claim(self) -> None:
        report = score(fully_resolved_payload(finalist_count=None))

        self.assertEqual(
            report["result_groups"]["finalist_choice_required"],
            ["leader", "runner-up"],
        )
        self.assertTrue(
            all(item["finalist_rank"] is None for item in report["results"])
        )

    def test_certain_membership_can_still_have_unstable_order(self) -> None:
        payload = dominant_leader_payload(unknown_weight=0.25, finalist_count=2)
        payload["options"][1]["values"] = {"unknown": 80, "resolved": 80}

        report = score(payload)
        row = option(report, "dominant-leader")

        self.assertEqual(row["finalist_membership"], "certain")
        self.assertEqual(row["finalist_rank_range"], [1, 2])
        self.assertFalse(row["finalist_order_stable"])
        self.assertIsNone(row["finalist_rank"])

    @unittest.skipUnless(
        real_third_project_path(),
        f"set {REAL_THIRD_PROJECT_ENV} to the completed third project",
    )
    def test_a_finalist_rank_rests_only_on_sufficiently_resolved_real_criteria(self) -> None:
        project = real_third_project_path()
        assert project is not None
        audit = project / "60 \u2014 \u0410\u0443\u0434\u0438\u0442.md"
        content = audit.read_text(encoding="utf-8")
        self.assertIn(
            "**\u043f\u043e\u0440\u043e\u0436\u043d\u0456 B-POS (31,4%) \u0456 B-RISK (20,3%)**",
            content,
        )
        self.assertIn("**51,7% \u0432\u0430\u0433\u0438**", content)

        given = scoring_payload()
        resolved = copy.deepcopy(given)
        values = resolved["options"][0]["values"]
        values["reviews"] = {
            "utility": 40,
            "evidence_status": "anecdotal",
            "evidence_source": "bounded owner review search",
        }
        values["risk"] = {
            "utility": 40,
            "evidence_status": "anecdotal",
            "evidence_source": "bounded owner issue search",
        }
        record = pipeline_measurement(
            "a finalist rank rests only on sufficiently resolved criteria",
            entry_point=SCORER,
            project=str(project),
            real_project=True,
            given=given,
            mutated=resolved,
            mutation=(
                "the two real high-weight evidence gaps are resolved while every "
                "criterion, weight, utility and competing option stays fixed"
            ),
            rows_seen=("results",),
            rows_fired_on=("options_with_unstable_finalist_membership",),
        )
        self.assertEqual(record["rows_fired_on"], 2)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class FinalistCountAlignmentAcceptance(unittest.TestCase):
    def shortlist(self, *, selected_size: int, rule_size: int) -> str:
        return f"""<!-- research-purchase:section=finalist-count-choice -->
| Size | Sources per finalist | Hours | Selected | Decision ID |
|---:|---:|---:|---|---|
| 1 | 5 | 1 | no | D-040 |
| {selected_size} | 5 | 2 | yes | D-041 |
<!-- research-purchase:section=list-assembly-rule -->
| Rule | Size | Named before spending | Decision ID |
|---|---:|---|---|
| score | {rule_size} | yes | D-041 |
<!-- research-purchase:section=final-list -->
| Model/SKU | Composition | Profile | Role | Why retained | Deep check needed | User approved |
|---|---|---|---|---|---|---|
| model-a | single | balanced | primary | fit | none | yes |
"""

    def test_selected_finalist_count_must_match_the_list_rule(self) -> None:
        report = validate_finalist_count_alignment(
            self.shortlist(selected_size=2, rule_size=1)
        )

        self.assertIn("finalist-count-does-not-match-list-rule:2:1", report["issues"])

    def test_matching_selected_count_and_rule_is_valid(self) -> None:
        report = validate_finalist_count_alignment(
            self.shortlist(selected_size=1, rule_size=1)
        )

        self.assertTrue(report["valid"], report["issues"])


if __name__ == "__main__":
    unittest.main()
