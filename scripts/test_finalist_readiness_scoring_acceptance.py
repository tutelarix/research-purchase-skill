#!/usr/bin/env python3
"""A score resting on a high-weight unknown is not a finalist ranking."""

from __future__ import annotations

import copy
import unittest

from _pipeline_acceptance import (
    REAL_THIRD_PROJECT_ENV,
    pipeline_measurement,
    real_third_project_path,
)
from test_package8b_acceptance import json_output, run_script


SCORER = "score_options.py"


def scoring_payload() -> dict[str, object]:
    return {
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


def score(payload: dict[str, object]) -> dict[str, object]:
    result = run_script(SCORER, "-", stdin=payload)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json_output(result)


class FinalistReadinessScoringAcceptance(unittest.TestCase):
    def test_high_weight_unknown_stays_visible_but_has_no_finalist_rank(self) -> None:
        report = score(scoring_payload())
        rows = {item["id"]: item for item in report["results"]}

        self.assertEqual(set(rows), {"half-imputed", "fully-researched"})
        self.assertEqual(rows["half-imputed"]["rank"], 1)
        self.assertEqual(rows["half-imputed"].get("finalist_rank"), None)
        self.assertEqual(
            rows["half-imputed"].get("finalist_readiness"),
            "needs-targeted-research",
        )
        self.assertAlmostEqual(
            rows["half-imputed"].get("unresolved_weight_total", 0), 0.517
        )
        self.assertEqual(
            [item["criterion"] for item in rows["half-imputed"].get(
                "blocking_unknown_criteria", []
            )],
            ["reviews", "risk"],
        )
        self.assertEqual(
            report["result_groups"].get("finalist_ready"),
            ["fully-researched"],
        )
        self.assertEqual(
            report["result_groups"].get("needs_targeted_research"),
            ["half-imputed"],
        )

    def test_resolving_the_blocking_unknowns_restores_finalist_rank(self) -> None:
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
        rows = {item["id"]: item for item in report["results"]}

        self.assertEqual(
            report["result_groups"].get("finalist_ready"),
            ["half-imputed", "fully-researched"],
        )
        self.assertEqual(
            report["result_groups"].get("needs_targeted_research"), []
        )
        self.assertEqual(rows["half-imputed"].get("finalist_rank"), 1)
        self.assertEqual(rows["half-imputed"].get("finalist_readiness"), "ready")

    def test_an_unknown_weighted_at_exactly_twenty_percent_does_not_block(self) -> None:
        payload = scoring_payload()
        payload["criteria"][0]["weight"] = 0.2
        payload["criteria"][1]["weight"] = 0.0
        payload["criteria"][2]["weight"] = 0.8
        payload["options"][0]["values"]["risk"] = {
            "utility": 40,
            "evidence_status": "anecdotal",
            "evidence_source": "bounded owner issue search",
        }

        report = score(payload)
        row = next(item for item in report["results"] if item["id"] == "half-imputed")

        self.assertAlmostEqual(row.get("unresolved_weight_total", 0), 0.2)
        self.assertEqual(row.get("blocking_unknown_criteria"), [])
        self.assertEqual(row.get("finalist_readiness"), "ready")
        self.assertIsNotNone(row.get("finalist_rank"))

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
            rows_fired_on=("options_needing_targeted_research",),
        )
        self.assertEqual(record["rows_fired_on"], 1)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


if __name__ == "__main__":
    unittest.main()
