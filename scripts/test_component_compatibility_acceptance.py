#!/usr/bin/env python3
"""A multi-component kit is rankable only after pairwise compatibility checks."""

from __future__ import annotations

import unittest

from _scoring_readiness import validate_kit_compatibility
from _pipeline_acceptance import (
    REAL_THIRD_PROJECT_ENV,
    pipeline_measurement,
    real_third_project_path,
)
from test_package8b_acceptance import json_output, run_script


SCORER = "score_options.py"


def kit_payload(
    *, battery_current: float = 100, inverter_current: float = 135,
    protocol: bool = True,
) -> dict[str, object]:
    return {
        "finalist_count": 1,
        "criteria": [
            {
                "id": "fit",
                "weight": 1.0,
                "shape": "linear",
                "value_points": [[0, 0], [100, 100]],
            }
        ],
        "options": [
            {"id": "deye-inverter", "values": {"fit": 80}},
            {"id": "deye-battery", "values": {"fit": 80}},
            {
                "id": "deye-kit",
                "component_ids": ["deye-inverter", "deye-battery"],
                "component_identities": {
                    "deye-inverter": {
                        "model": "Deye 6 kW",
                        "sku": "SUN-6K-SG03LP1-EU",
                    },
                    "deye-battery": {
                        "model": "SE-F5 Pro-C",
                        "sku": "SE-F5-PRO-C",
                    },
                },
                "values": {"fit": 90},
                "compatibility_contract": {
                    "required_checks": ["current", "voltage", "protocol"],
                    "checks": [
                        {
                            "id": "current",
                            "relation": "gte",
                            "left": {
                                "component_id": "deye-battery",
                                "field": "max_continuous_current",
                                "value": battery_current,
                                "unit": "A",
                                "evidence_status": "verified-primary",
                                "evidence_source": "battery datasheet",
                            },
                            "right": {
                                "component_id": "deye-inverter",
                                "field": "required_dc_current",
                                "value": inverter_current,
                                "unit": "A",
                                "evidence_status": "verified-primary",
                                "evidence_source": "inverter datasheet",
                            },
                        },
                        {
                            "id": "voltage",
                            "relation": "range-contains",
                            "left": {
                                "component_id": "deye-inverter",
                                "field": "battery_voltage_range",
                                "value": [40, 60],
                                "unit": "V",
                                "evidence_status": "verified-primary",
                                "evidence_source": "inverter manual",
                            },
                            "right": {
                                "component_id": "deye-battery",
                                "field": "operating_voltage_range",
                                "value": [44.8, 57.6],
                                "unit": "V",
                                "evidence_status": "verified-primary",
                                "evidence_source": "battery datasheet",
                            },
                        },
                        {
                            "id": "protocol",
                            "relation": "set-overlap",
                            "left": {
                                "component_id": "deye-inverter",
                                "field": "battery_protocols",
                                "value": ["CAN2.0"],
                                "unit": "protocol",
                                "evidence_status": "verified-primary",
                                "evidence_source": "inverter manual",
                            },
                            "right": {
                                "component_id": "deye-battery",
                                "field": "inverter_protocols",
                                "value": ["CAN2.0"] if protocol else None,
                                "unit": "protocol",
                                "evidence_status": (
                                    "verified-primary" if protocol else "unknown"
                                ),
                                "evidence_source": "battery manual search",
                            },
                        },
                    ],
                },
            },
        ],
    }


def score(payload: dict[str, object]) -> dict[str, object]:
    result = run_script(SCORER, "-", stdin=payload)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json_output(result)


def row(report: dict[str, object], option_id: str) -> dict[str, object]:
    return next(
        item for item in report["results"]
        if item["id"] == option_id
    )


class ComponentCompatibilityAcceptance(unittest.TestCase):
    def test_100a_battery_cannot_be_a_ready_135a_kit(self) -> None:
        report = score(kit_payload())
        kit = row(report, "deye-kit")

        self.assertEqual(kit["compatibility"]["status"], "incompatible")
        self.assertIsNone(kit["finalist_rank"])
        self.assertEqual(
            {item["id"] for item in report["results"]},
            {"deye-inverter", "deye-battery", "deye-kit"},
        )
        self.assertEqual(
            report["result_groups"]["incompatible_kits"], ["deye-kit"]
        )

    def test_unknown_protocol_keeps_the_kit_visible_and_unranked(self) -> None:
        report = score(kit_payload(battery_current=150, protocol=False))
        kit = row(report, "deye-kit")

        self.assertEqual(kit["compatibility"]["status"], "unknown")
        self.assertIsNone(kit["finalist_rank"])
        self.assertEqual(
            report["result_groups"]["needs_compatibility_research"],
            ["deye-kit"],
        )

    def test_named_unknown_can_be_accepted_but_never_becomes_compatible(self) -> None:
        payload = kit_payload(battery_current=150, protocol=False)
        payload["options"][-1][
            "accepted_compatibility_uncertainty_decision"
        ] = "D-042"

        report = score(payload)
        kit = row(report, "deye-kit")

        self.assertEqual(kit["compatibility"]["status"], "unknown")
        self.assertEqual(
            kit["compatibility"]["accepted_uncertainty_decision"], "D-042"
        )
        self.assertEqual(kit["finalist_readiness"], "ready")
        self.assertIsNotNone(kit["finalist_rank"])

    def test_every_required_check_restores_a_compatible_kit(self) -> None:
        report = score(kit_payload(battery_current=150, protocol=True))
        kit = row(report, "deye-kit")

        self.assertEqual(kit["compatibility"]["status"], "compatible")
        self.assertEqual(
            report["result_groups"]["compatible_kits"], ["deye-kit"]
        )
        self.assertEqual(row(report, "deye-inverter")["score_mid"], 80.0)
        self.assertEqual(row(report, "deye-battery")["score_mid"], 80.0)

    def test_incomparable_units_are_an_input_error(self) -> None:
        payload = kit_payload(battery_current=150)
        payload["options"][-1]["compatibility_contract"]["checks"][0][
            "right"
        ]["unit"] = "W"

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("incomparable units", result.stderr)

    def test_component_identity_must_name_a_model_or_sku(self) -> None:
        payload = kit_payload(battery_current=150)
        payload["options"][-1]["component_identities"]["deye-battery"] = {
            "sku": ""
        }

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("exact identity record", result.stderr)

    def test_acceptance_decision_requires_a_compatibility_contract(self) -> None:
        payload = kit_payload(battery_current=150)
        component = payload["options"][0]
        component["accepted_compatibility_uncertainty_decision"] = "D-042"

        result = run_script(SCORER, "-", stdin=payload)

        self.assertEqual(result.returncode, 2)
        self.assertIn("requires compatibility_contract", result.stderr)

    def test_missing_required_check_is_unknown(self) -> None:
        payload = kit_payload(battery_current=150)
        payload["options"][-1]["compatibility_contract"]["checks"] = [
            item
            for item in payload["options"][-1]["compatibility_contract"]["checks"]
            if item["id"] != "protocol"
        ]

        report = score(payload)
        compatibility = row(report, "deye-kit")["compatibility"]

        self.assertEqual(compatibility["status"], "unknown")
        self.assertEqual(compatibility["unknown_check_ids"], ["protocol"])

    def test_same_brand_statement_does_not_replace_required_checks(self) -> None:
        payload = kit_payload(battery_current=150)
        contract = payload["options"][-1]["compatibility_contract"]
        contract["checks"] = [
            {
                "id": "same-brand",
                "relation": "eq",
                "left": {
                    "component_id": "deye-inverter",
                    "field": "brand",
                    "value": "Deye",
                    "unit": "brand",
                    "evidence_status": "verified-primary",
                    "evidence_source": "inverter datasheet",
                },
                "right": {
                    "component_id": "deye-battery",
                    "field": "brand",
                    "value": "Deye",
                    "unit": "brand",
                    "evidence_status": "verified-primary",
                    "evidence_source": "battery datasheet",
                },
            }
        ]

        report = score(payload)
        compatibility = row(report, "deye-kit")["compatibility"]

        self.assertEqual(compatibility["status"], "unknown")
        self.assertEqual(
            compatibility["unknown_check_ids"],
            ["current", "voltage", "protocol"],
        )

    def test_compatibility_does_not_change_component_or_kit_scores(self) -> None:
        incompatible = score(kit_payload())
        compatible = score(kit_payload(battery_current=150))

        for option_id in ("deye-inverter", "deye-battery", "deye-kit"):
            with self.subTest(option_id=option_id):
                self.assertEqual(
                    row(incompatible, option_id)["score_mid"],
                    row(compatible, option_id)["score_mid"],
                )

    @unittest.skipUnless(
        real_third_project_path(),
        f"set {REAL_THIRD_PROJECT_ENV} to the completed third project",
    )
    def test_a_kit_recommendation_requires_the_real_pairwise_checks(self) -> None:
        project = real_third_project_path()
        assert project is not None
        lessons = (
            project / "\u0423\u0440\u043e\u043a\u0438 \u0434\u043b\u044f \u0441\u043a\u0456\u043b\u0430.md"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "\u041e\u0434\u043d\u0430 \u0431\u0430\u0442\u0430\u0440\u0435\u044f SE-F5 Pro-C "
            "\u0432\u0456\u0434\u0434\u0430\u0454 100 \u0410",
            lessons,
        )
        self.assertIn(
            "\u0406\u043d\u0432\u0435\u0440\u0442\u043e\u0440\u0443 Deye 6K "
            "\u0442\u0440\u0435\u0431\u0430 135 \u0410",
            lessons,
        )
        self.assertIn(
            "\u0441\u0442\u0440\u0443\u043c \u043f\u0440\u043e\u0442\u0438 "
            "\u0441\u0442\u0440\u0443\u043c\u0443",
            lessons,
        )
        self.assertIn(
            "\u043d\u0430\u043f\u0440\u0443\u0433\u0430 \u043f\u0440\u043e\u0442\u0438 "
            "\u0434\u0456\u0430\u043f\u0430\u0437\u043e\u043d\u0443",
            lessons,
        )
        self.assertIn(
            "\u043f\u0440\u043e\u0442\u043e\u043a\u043e\u043b \u043f\u0440\u043e\u0442\u0438 "
            "\u043f\u0440\u043e\u0442\u043e\u043a\u043e\u043b\u0443",
            lessons,
        )

        given = kit_payload(battery_current=100, inverter_current=135)
        resolved = kit_payload(battery_current=150, inverter_current=135)
        record = pipeline_measurement(
            "a kit recommendation requires resolved pairwise compatibility",
            entry_point=SCORER,
            project=str(project),
            real_project=True,
            given=given,
            mutated=resolved,
            mutation=(
                "the real battery-current defect is resolved from 100 A to "
                "150 A while all products, scores and other checks stay fixed"
            ),
            rows_seen=("results",),
            rows_fired_on=("incompatible_kits",),
        )
        self.assertEqual(record["rows_fired_on"], 1)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class KitCompatibilityGateAcceptance(unittest.TestCase):
    def shortlist(
        self,
        *,
        recommendation_status: str | None,
        decision_id: str = "",
        composition: str = "kit",
    ) -> str:
        compatibility = ""
        if recommendation_status is not None:
            compatible = "current, voltage, protocol" if recommendation_status == "compatible" else ""
            incompatible = "current" if recommendation_status == "incompatible" else ""
            unknown = "protocol" if recommendation_status == "accepted-uncertainty" else ""
            compatibility = f"""<!-- research-purchase:section=kit-compatibility -->
## Kit compatibility

| Kit | Components | Required checks | Compatible | Incompatible | Unknown | Recommendation status | Accepted uncertainty decision |
|---|---|---|---|---|---|---|---|
| Deye kit | inverter, battery | current, voltage, protocol | {compatible} | {incompatible} | {unknown} | {recommendation_status} | {decision_id} |
"""
        return f"""{compatibility}
<!-- research-purchase:section=final-list -->
## Final list for deep research

| Model/SKU | Composition | Profile | Role | Why retained | Deep check needed | User approved |
|---|---|---|---|---|---|---|
| Deye kit | {composition} | balanced | primary | fit | compatibility | yes |
"""

    def test_final_kit_requires_a_compatibility_row(self) -> None:
        report = validate_kit_compatibility(
            self.shortlist(recommendation_status=None), ""
        )

        self.assertIn("final-kit-compatibility-missing:Deye kit", report["issues"])

    def test_incompatible_kit_cannot_be_overridden_into_the_final_list(self) -> None:
        report = validate_kit_compatibility(
            self.shortlist(
                recommendation_status="incompatible", decision_id="D-042"
            ),
            "### D-042 — accept a named uncertainty",
        )

        self.assertIn("final-kit-incompatible:Deye kit", report["issues"])

    def test_unknown_kit_needs_a_real_acceptance_decision(self) -> None:
        report = validate_kit_compatibility(
            self.shortlist(recommendation_status="accepted-uncertainty"), ""
        )

        self.assertIn(
            "final-kit-uncertainty-not-accepted:Deye kit", report["issues"]
        )

    def test_named_unknown_or_compatible_kit_can_reach_the_final_list(self) -> None:
        accepted = validate_kit_compatibility(
            self.shortlist(
                recommendation_status="accepted-uncertainty", decision_id="D-042"
            ),
            "### D-042 — accept missing protocol evidence",
        )
        compatible = validate_kit_compatibility(
            self.shortlist(recommendation_status="compatible"), ""
        )

        self.assertTrue(accepted["valid"], accepted["issues"])
        self.assertTrue(compatible["valid"], compatible["issues"])

    def test_single_product_does_not_need_a_kit_row(self) -> None:
        report = validate_kit_compatibility(
            self.shortlist(recommendation_status=None, composition="single"), ""
        )

        self.assertTrue(report["valid"], report["issues"])


if __name__ == "__main__":
    unittest.main()
