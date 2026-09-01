#!/usr/bin/env python3
"""A weak factual claim may stay visible, but may not score as verified."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from _pipeline_acceptance import (
    REAL_THIRD_PROJECT_ENV,
    pipeline_measurement,
    real_third_project_path,
)
from test_package8b_acceptance import create_quick_project, json_output, run_script


SCORER = "score_options.py"


def evidence_payload(*, retailer_status: str = "anecdotal") -> dict[str, object]:
    return {
        "criteria": [
            {
                "id": "cycle-life",
                "name": "Cycle life",
                "weight": 1.0,
                "shape": "linear",
                "value_points": [[0, 0], [100, 100]],
                "unknown_utility": [20, 30],
                "uncertainty_class": "important",
                "evidence_policy": "fact",
            }
        ],
        "options": [
            {
                "id": "retailer-claim",
                "values": {
                    "cycle-life": {
                        "utility": 100,
                        "evidence_status": retailer_status,
                        "evidence_source": "retailer product card without test conditions",
                    }
                },
            },
            {
                "id": "primary-datasheet",
                "values": {
                    "cycle-life": {
                        "utility": 40,
                        "evidence_status": "verified-primary",
                        "evidence_source": "manufacturer datasheet with test conditions",
                    }
                },
            },
        ],
        "purchase_scope": {"new_in_scope": True, "used_in_scope": False},
    }


class SourceStrengthScoringAcceptance(unittest.TestCase):
    def test_an_anecdotal_factual_claim_is_unknown_not_a_resolved_high_score(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_quick_project(Path(raw))
            result = run_script(
                SCORER,
                "-",
                "--project",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                stdin=evidence_payload(),
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        report = json_output(result)
        self.assertEqual(
            [item["id"] for item in report["results"]],
            ["primary-datasheet", "retailer-claim"],
        )
        retailer = next(
            item for item in report["results"] if item["id"] == "retailer-claim"
        )
        self.assertEqual(retailer["score_before_uncertainty_penalty"]["mid"], 25.0)
        self.assertEqual(retailer["uncertainty_penalty"], 2.5)
        self.assertEqual(
            retailer["evidence_gaps"],
            [
                {
                    "criterion": "cycle-life",
                    "evidence_policy": "fact",
                    "evidence_status": "anecdotal",
                    "evidence_source": "retailer product card without test conditions",
                    "claimed_utility": 100,
                    "treatment": "unknown",
                }
            ],
        )

    def test_project_scoring_refuses_values_without_an_evidence_contract(self) -> None:
        payload = evidence_payload()
        criterion = payload["criteria"][0]
        del criterion["evidence_policy"]

        with tempfile.TemporaryDirectory() as raw:
            project = create_quick_project(Path(raw))
            result = run_script(
                SCORER,
                "-",
                "--project",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                stdin=payload,
            )

        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("evidence_policy", json_output(result)["error"])

    def test_an_experience_criterion_may_use_anecdotal_evidence(self) -> None:
        payload = evidence_payload()
        payload["criteria"][0]["evidence_policy"] = "experience"
        payload["options"] = [copy.deepcopy(payload["options"][0])]

        with tempfile.TemporaryDirectory() as raw:
            project = create_quick_project(Path(raw))
            result = run_script(
                SCORER,
                "-",
                "--project",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                stdin=payload,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        item = json_output(result)["results"][0]
        self.assertEqual(item["score_mid"], 100.0)
        self.assertEqual(item.get("evidence_gaps"), [])

    @unittest.skipUnless(
        real_third_project_path(),
        f"set {REAL_THIRD_PROJECT_ENV} to the completed third project",
    )
    def test_a_weak_factual_source_cannot_earn_a_resolved_score_on_real_evidence(self) -> None:
        project = real_third_project_path()
        assert project is not None
        audit = project / "60 \u2014 \u0410\u0443\u0434\u0438\u0442.md"
        content = audit.read_text(encoding="utf-8")
        self.assertIn(
            "| Dyness PowerHaus | 8000 | **\u043a\u0430\u0440\u0442\u043a\u0430 \u043c\u0430\u0433\u0430\u0437\u0438\u043d\u0443**",
            content,
        )
        self.assertIn(
            "| Deye SE-F5 Pro-C | 6000 | \u0434\u0430\u0442\u0430\u0448\u0438\u0442 \u0432\u0438\u0440\u043e\u0431\u043d\u0438\u043a\u0430",
            content,
        )

        given = evidence_payload()
        verified = evidence_payload(retailer_status="verified-primary")
        record = pipeline_measurement(
            "a weak factual source cannot earn a resolved score",
            entry_point=SCORER,
            project=str(project),
            real_project=True,
            given=given,
            mutated=verified,
            mutation=(
                "the real retailer-only 8000-cycle claim is promoted to verified-primary; "
                "the claim, utility, competing datasheet value and every other field stay fixed"
            ),
            rows_seen=("results",),
            rows_fired_on=("options_with_unresolved_evidence",),
        )
        self.assertEqual(record["rows_fired_on"], 1)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


if __name__ == "__main__":
    unittest.main()
