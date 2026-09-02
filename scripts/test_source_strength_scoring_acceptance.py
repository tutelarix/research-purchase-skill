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


def strict_evidence_payload() -> dict[str, object]:
    payload = evidence_payload(retailer_status="verified-primary")
    payload["evidence_contract_version"] = 2
    criterion = payload["criteria"][0]
    criterion["evidence_requirements"] = {
        "identity_scope": "exact-sku",
        "source_types": ["manufacturer-datasheet", "independent-test"],
        "required_conditions": ["temperature", "end_of_life"],
        "require_revision": True,
        "require_location": True,
    }
    payload["options"] = [
        {
            "id": "strict-option",
            "identity": {
                "model": "SE-F5 Pro-C",
                "generation": "2026",
                "sku": "SE-F5-PRO-C",
            },
            "values": {
                "cycle-life": {
                    "utility": 60,
                    "evidence_status": "verified-primary",
                    "evidence_source": "manufacturer datasheet",
                    "evidence_source_type": "manufacturer-datasheet",
                    "evidence_checked": "2026-08-30",
                    "evidence_identity": {"sku": "SE-F5-PRO-C"},
                    "evidence_revision": "2026-04",
                    "evidence_location": "p. 12, cycle-life table",
                    "evidence_conditions": {
                        "temperature": "25±2 C",
                        "end_of_life": "70%",
                    },
                    "evidence_conflicts": [],
                }
            },
        }
    ]
    return payload


def score(payload: dict[str, object]) -> dict[str, object]:
    result = run_script(SCORER, "-", stdin=payload)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json_output(result)


def only_result(payload: dict[str, object]) -> dict[str, object]:
    return score(payload)["results"][0]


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

    def test_strict_seller_claim_without_required_conditions_becomes_unknown(self) -> None:
        payload = strict_evidence_payload()
        value = payload["options"][0]["values"]["cycle-life"]
        value["evidence_source"] = "seller product card"
        value["evidence_source_type"] = "seller-card"
        value["evidence_conditions"] = {}

        item = only_result(payload)

        self.assertEqual(item["score_before_uncertainty_penalty"]["mid"], 25.0)
        self.assertEqual(
            item["evidence_gaps"][0]["reason_codes"],
            ["source-type-not-accepted", "required-condition-missing"],
        )

    def test_strict_manufacturer_value_for_wrong_sku_becomes_unknown(self) -> None:
        payload = strict_evidence_payload()
        value = payload["options"][0]["values"]["cycle-life"]
        value["evidence_identity"] = {"sku": "SE-F5-PRO"}

        item = only_result(payload)

        self.assertEqual(item["score_before_uncertainty_penalty"]["mid"], 25.0)
        self.assertEqual(item["evidence_gaps"][0]["reason_codes"], ["identity-mismatch"])

    def test_strict_missing_location_or_revision_becomes_unknown(self) -> None:
        for missing, reason in (
            ("evidence_location", "location-missing"),
            ("evidence_revision", "revision-missing"),
        ):
            with self.subTest(missing=missing):
                payload = strict_evidence_payload()
                del payload["options"][0]["values"]["cycle-life"][missing]

                item = only_result(payload)

                self.assertEqual(item["evidence_gaps"][0]["reason_codes"], [reason])

    def test_strict_factual_value_requires_a_checked_date(self) -> None:
        payload = strict_evidence_payload()
        del payload["options"][0]["values"]["cycle-life"]["evidence_checked"]

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("evidence_checked", json_output(result)["error"])

    def test_two_unresolved_revisions_become_conflicting(self) -> None:
        payload = strict_evidence_payload()
        value = payload["options"][0]["values"]["cycle-life"]
        value["evidence_conflicts"] = [
            {"revision": "2024", "claim": "6000 cycles"},
            {"revision": "2026", "claim": "8000 cycles"},
        ]

        item = only_result(payload)

        self.assertEqual(
            item["evidence_gaps"][0]["reason_codes"],
            ["unresolved-source-conflict"],
        )
        self.assertEqual(item["evidence_gaps"][0]["treatment"], "conflicting")
        self.assertEqual(item["unresolved_weight_total"], 1.0)

    def test_complete_exact_sku_primary_value_resolves(self) -> None:
        report = score(strict_evidence_payload())
        item = report["results"][0]

        self.assertEqual(item["score_mid"], 60.0)
        self.assertEqual(item["evidence_gaps"], [])
        self.assertFalse(report["legacy_evidence_provenance_unmeasured"])

    def test_strict_experience_criterion_still_accepts_anecdotal_evidence(self) -> None:
        payload = strict_evidence_payload()
        criterion = payload["criteria"][0]
        criterion["evidence_policy"] = "experience"
        del criterion["evidence_requirements"]
        value = payload["options"][0]["values"]["cycle-life"]
        value.clear()
        value.update(
            {
                "utility": 80,
                "evidence_status": "anecdotal",
                "evidence_source": "owner report",
            }
        )

        item = only_result(payload)

        self.assertEqual(item["score_mid"], 80.0)
        self.assertEqual(item["evidence_gaps"], [])

    def test_legacy_payload_is_explicitly_provenance_unmeasured(self) -> None:
        report = score(evidence_payload())

        self.assertTrue(report["legacy_evidence_provenance_unmeasured"])
        self.assertNotEqual(report.get("evidence_contract_version"), 2)

    def test_legacy_conflict_keeps_its_existing_gap_shape(self) -> None:
        report = score(evidence_payload(retailer_status="conflicting"))
        retailer = next(
            item for item in report["results"] if item["id"] == "retailer-claim"
        )

        self.assertEqual(retailer["evidence_gaps"][0]["treatment"], "unknown")
        self.assertNotIn("reason_codes", retailer["evidence_gaps"][0])

    def test_strict_fact_criterion_requires_evidence_requirements(self) -> None:
        payload = strict_evidence_payload()
        del payload["criteria"][0]["evidence_requirements"]

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("evidence_requirements", json_output(result)["error"])

    def test_unsupported_evidence_contract_version_is_rejected(self) -> None:
        payload = strict_evidence_payload()
        payload["evidence_contract_version"] = 3

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("evidence_contract_version", json_output(result)["error"])

    @unittest.skipUnless(
        real_third_project_path(),
        f"set {REAL_THIRD_PROJECT_ENV} to the completed third project",
    )
    def test_powerhaus_seller_cycles_need_conditions_on_real_evidence(self) -> None:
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

        given = strict_evidence_payload()
        option = given["options"][0]
        option["id"] = "dyness-powerhaus"
        option["identity"] = {
            "model": "Dyness PowerHaus",
            "generation": "current",
            "sku": "DYNESS-POWERHAUS",
        }
        value = option["values"]["cycle-life"]
        value.update(
            {
                "utility": 100,
                "evidence_source": "retailer product card",
                "evidence_source_type": "seller-card",
                "evidence_identity": {"sku": "DYNESS-POWERHAUS"},
                "evidence_location": "seller specifications",
                "evidence_conditions": {},
            }
        )
        value.pop("evidence_revision", None)
        verified = copy.deepcopy(given)
        verified_value = verified["options"][0]["values"]["cycle-life"]
        verified_value.update(
            {
                "evidence_source": "manufacturer datasheet",
                "evidence_source_type": "manufacturer-datasheet",
                "evidence_revision": "current",
                "evidence_location": "cycle-life table",
                "evidence_conditions": {
                    "temperature": "25±2 C",
                    "end_of_life": "70%",
                },
            }
        )
        record = pipeline_measurement(
            "a factual score is bound to exact evidence provenance",
            entry_point=SCORER,
            project=str(project),
            real_project=True,
            given=given,
            mutated=verified,
            mutation=(
                "the real PowerHaus seller-only 8000-cycle row is replaced by a complete "
                "exact-SKU manufacturer record with temperature and end-of-life conditions; "
                "the claimed utility, option and criterion stay fixed"
            ),
            rows_seen=("results",),
            rows_fired_on=("options_with_unresolved_evidence",),
        )
        self.assertEqual(record["rows_fired_on"], 1)
        self.assertEqual(record["rows_fired_on_mutated"], 0)

    @unittest.skipUnless(
        real_third_project_path(),
        f"set {REAL_THIRD_PROJECT_ENV} to the completed third project",
    )
    def test_victron_score_cannot_borrow_another_sku_row_on_real_evidence(self) -> None:
        project = real_third_project_path()
        assert project is not None
        audit = project / "60 \u2014 \u0410\u0443\u0434\u0438\u0442.md"
        content = audit.read_text(encoding="utf-8")
        self.assertIn(
            "| \u0425\u043e\u043b\u043e\u0441\u0442\u0438\u0439 \u0445\u0456\u0434 Victron 48/8000 | "
            "29 \u0412\u0442 (\u0446\u0435 \u0440\u044f\u0434\u043e\u043a 48/3000) |",
            content,
        )

        given = strict_evidence_payload()
        option = given["options"][0]
        option["id"] = "victron-48-8000"
        option["identity"] = {
            "model": "Victron MultiPlus-II 48/8000",
            "generation": "current",
            "sku": "VIC-48-8000",
        }
        value = option["values"]["cycle-life"]
        value.update(
            {
                "utility": 55,
                "evidence_source": "Victron manufacturer datasheet",
                "evidence_source_type": "manufacturer-datasheet",
                "evidence_identity": {"sku": "VIC-48-3000"},
                "evidence_revision": "current",
                "evidence_location": "48/3000 row",
            }
        )
        corrected = copy.deepcopy(given)
        corrected_value = corrected["options"][0]["values"]["cycle-life"]
        corrected_value["evidence_identity"] = {"sku": "VIC-48-8000"}
        corrected_value["evidence_location"] = "48/8000 row"

        record = pipeline_measurement(
            "a factual score is bound to exact evidence provenance",
            entry_point=SCORER,
            project=str(project),
            real_project=True,
            given=given,
            mutated=corrected,
            mutation=(
                "the real Victron 48/8000 claim is moved from the 48/3000 datasheet row "
                "to the exact 48/8000 row; the claimed utility and all non-provenance "
                "fields stay fixed"
            ),
            rows_seen=("results",),
            rows_fired_on=("options_with_unresolved_evidence",),
        )
        self.assertEqual(record["rows_fired_on"], 1)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


if __name__ == "__main__":
    unittest.main()
