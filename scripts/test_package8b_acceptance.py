#!/usr/bin/env python3
"""Acceptance invariants for research-purchase package 8B.

The first recorded run intentionally precedes all 8B production changes. Each
test describes a behavior class rather than one audited product example.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
REFERENCES = SKILL / "references"
TEMPLATES = SKILL / "assets" / "project-templates"


def run_script(
    name: str, *args: str, stdin: dict[str, Any] | None = None
) -> subprocess.CompletedProcess[str]:
    command_args = list(args)
    if name == "init_project.py" and "--user-language" not in command_args:
        command_args.extend(["--user-language", "en"])
    if name == "init_project.py" and "--schema-version" not in command_args:
        command_args.extend(["--schema-version", "3"])
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *command_args],
        input=None if stdin is None else json.dumps(stdin),
        text=True,
        capture_output=True,
        check=False,
    )


def json_output(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    raw = result.stdout.strip() or result.stderr.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"Expected JSON output, got: {raw}") from exc
    if not isinstance(parsed, dict):
        raise AssertionError(f"Expected JSON object, got: {parsed!r}")
    return parsed


def base_payload() -> dict[str, Any]:
    return {
        "criteria": [
            {
                "id": "quality",
                "weight": 1.0,
                "value_points": [[0, 0], [100, 100]],
                "evidence_policy": "fact",
            }
        ],
        "options": [
            {
                "id": "model-a",
                "values": {
                    "quality": {
                        "utility": 80,
                        "evidence_status": "verified-primary",
                        "evidence_source": "fixture product specification",
                    }
                },
                "facts": {},
            }
        ],
    }


def create_quick_project(root: Path) -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py",
        "--path",
        str(project),
        "--name",
        "Package 8B fixture",
        "--category",
        "test products",
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    inventory = inventory_path(project)
    content = inventory.read_text(encoding="utf-8")
    inventory.write_text(
        content.replace("- Freeze basis ID:\n", "- Freeze basis ID: D-001\n", 1).replace(
            "- Freeze date:\n", "- Freeze date: 2026-08-12\n", 1
        ),
        encoding="utf-8",
    )
    return project


def inventory_path(project: Path) -> Path:
    matches = list(project.rglob("12 — *.md"))
    if len(matches) != 1:
        raise AssertionError(f"Expected one inventory note, found {matches}")
    return matches[0]


def replace_availability_table(project: Path, rows: str, *, with_evidence_column: bool) -> None:
    path = inventory_path(project)
    content = path.read_text(encoding="utf-8")
    start = content.index("<!-- research-purchase:section=availability-checks -->")
    end = content.index("## Reconciliation and freeze", start)
    evidence_header = " | Relevance evidence" if with_evidence_column else ""
    separator_tail = "|---" if with_evidence_column else ""
    replacement = f"""<!-- research-purchase:section=availability-checks -->
## Availability checks

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help{evidence_header} |
|---|---|---|---|---|---|---|---|---{separator_tail}|
{rows}

"""
    path.write_text(content[:start] + replacement + content[end:], encoding="utf-8")


def run_availability_gate(project: Path) -> subprocess.CompletedProcess[str]:
    return run_script(
        "validate_project.py",
        str(project),
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
        "--gate",
        "availability-review",
    )


def replace_inventory_coverage(project: Path, section: str) -> None:
    path = inventory_path(project)
    content = path.read_text(encoding="utf-8")
    start = content.index("<!-- research-purchase:section=enumeration-surfaces -->")
    end = content.index("## Candidate inventory", start)
    path.write_text(content[:start] + section + "\n" + content[end:], encoding="utf-8")


def set_project_fact_contract(project: Path, row: str) -> None:
    contract = next(project.rglob("01 — *.md"))
    content = contract.read_text(encoding="utf-8")
    marker = content.index("<!-- research-purchase:section=fact-contract -->")
    separator = content.index("|---|---|---|", marker) + len("|---|---|---|")
    contract.write_text(
        content[:separator] + "\n" + row + content[separator:], encoding="utf-8"
    )


class ResearchPurchasePackage8BAcceptance(unittest.TestCase):
    def test_rule_01_enabled_nonfunctional_conflict_is_pending_only(self) -> None:
        payload = base_payload()
        payload["fact_contract"] = [
            {
                "field": "manufacturing_origin",
                "constraint_kind": "non-functional",
                "price_condition": "",
            }
        ]
        payload["hard_constraints"] = [
            {
                "id": "H_origin",
                "field": "manufacturing_origin",
                "op": "not-in",
                "value": ["RU"],
                "cardinality": "single",
                "constraint_kind": "non-functional",
                "activation_decision_id": "D-101",
            }
        ]
        payload["options"][0]["facts"] = {
            "manufacturing_origin": {"status": "conflicting", "values": ["UA", "RU"]}
        }
        pending = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(pending.returncode, 0, pending.stderr)
        report = json_output(pending)
        self.assertEqual(report["result_groups"]["pending_verification"], ["model-a"])
        self.assertEqual(report["result_groups"]["excluded"], [])

        del payload["hard_constraints"][0]["activation_decision_id"]
        missing_activation = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(missing_activation.returncode, 2)
        self.assertIn("activation_decision_id", json_output(missing_activation)["error"])

    def test_rule_02_conflict_encodings_never_silently_exclude(self) -> None:
        payload = base_payload()
        payload["fact_contract"] = [
            {
                "field": "origin",
                "constraint_kind": "non-functional",
                "price_condition": "",
            }
        ]
        payload["hard_constraints"] = [
            {
                "id": "H_origin",
                "field": "origin",
                "op": "not-in",
                "value": ["RU"],
                "constraint_kind": "non-functional",
                "activation_decision_id": "D-102",
            }
        ]
        encodings: list[Any] = [
            {"status": "conflicting", "values": ["RU", "UA"]},
            "conflicting",
        ]
        for encoding in encodings:
            with self.subTest(encoding=encoding):
                payload["hard_constraints"][0]["cardinality"] = "single"
                payload["options"][0]["facts"] = {"origin": encoding}
                result = run_script("score_options.py", "-", stdin=payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json_output(result)
                self.assertEqual(report["result_groups"]["excluded"], [])
                self.assertEqual(report["result_groups"]["pending_verification"], ["model-a"])

        del payload["hard_constraints"][0]["cardinality"]
        payload["options"][0]["facts"] = {"origin": ["RU", "UA"]}
        bare_list = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(bare_list.returncode, 2)
        self.assertIn("cardinality", json_output(bare_list)["error"])

    def test_rule_03_cr_above_one_has_a_recovery_path(self) -> None:
        payload = {
            "criteria": ["a", "b", "c"],
            "matrix": [[1, 9, 1 / 9], [1 / 9, 1, 9], [9, 1 / 9, 1]],
            "accepted_cr": {
                "decision_id": "D-103",
                "threshold": 6.2,
                "reason": "User accepts exploratory weights after reviewing the strongest triad",
            },
        }
        result = run_script("ahp_weights.py", "-", stdin=payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json_output(result)
        self.assertGreater(report["consistency_ratio"], 1.0)
        self.assertEqual(report["consistency_status"], "accepted-by-user")
        self.assertTrue(report["strongest_triad_warnings"])

    def test_rule_04_interval_evidence_is_scoped_to_the_leader_group(self) -> None:
        payload = {
            "criteria": [
                {"id": "q", "weight": 1.0, "value_points": [[0, 0], [100, 100]]}
            ],
            "options": [
                {"id": "leader", "values": {"q": 90}},
                {"id": "near", "values": {"q": 89}},
                {"id": "distant-interval", "values": {"q": {"low": 10, "high": 20}}},
            ],
        }
        result = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        sensitivity = json_output(result)["sensitivity"]
        self.assertEqual(set(sensitivity["base_top_practically_equal"]), {"leader", "near"})
        self.assertEqual(
            sensitivity["interval_equivalence_evidence"],
            "unavailable-no-nonzero-intervals",
        )

    def test_rule_05_one_uncertainty_source_receives_one_largest_penalty(self) -> None:
        payload = {
            "criteria": [
                {
                    "id": "price",
                    "weight": 0.5,
                    "value_points": [[0, 0], [100, 100]],
                    "uncertainty_class": "important",
                },
                {
                    "id": "availability",
                    "weight": 0.5,
                    "value_points": [[0, 0], [100, 100]],
                    "uncertainty_class": "important",
                },
            ],
            "uncertainty_handling": {
                "mode": "analogy-penalty",
                "classification_decision_id": "D-105",
            },
            "options": [
                {
                    "id": "shared-source",
                    "values": {
                        "price": {
                            "status": "unknown",
                            "utility": 60,
                            "analogy_basis": "Offer version is unresolved",
                            "uncertainty_source_id": "U-001",
                        },
                        "availability": {
                            "status": "unknown",
                            "utility": 60,
                            "analogy_basis": "Offer version is unresolved",
                            "uncertainty_source_id": "U-001",
                        },
                    },
                }
            ],
        }
        result = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        item = json_output(result)["results"][0]
        self.assertEqual(item["uncertainty_penalty"], 2.5)
        self.assertEqual(len(item["needs_confirmation"]), 1)
        self.assertEqual(item["needs_confirmation"][0]["uncertainty_source_id"], "U-001")
        self.assertEqual(
            set(item["needs_confirmation"][0]["linked_criteria"]),
            {"price", "availability"},
        )

    def test_rule_06_hypothesis_basis_is_provisional_until_replaced_by_d(self) -> None:
        payload = {
            "criteria": [
                {
                    "id": "q",
                    "weight": 1.0,
                    "value_points": [[0, 0], [100, 100]],
                    "uncertainty_class": "important",
                }
            ],
            "uncertainty_handling": {
                "mode": "analogy-penalty",
                "classification_basis_id": "H-106",
            },
            "options": [
                {
                    "id": "model-a",
                    "values": {
                        "q": {
                            "status": "unknown",
                            "utility": 70,
                            "analogy_basis": "Agent proposal pending user review",
                        }
                    },
                }
            ],
        }
        hypothesis = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(hypothesis.returncode, 0, hypothesis.stderr)
        hypothesis_report = json_output(hypothesis)
        self.assertTrue(hypothesis_report["provisional"])
        self.assertEqual(hypothesis_report["hypothesis_ids"], ["H-106"])

        payload["uncertainty_handling"]["classification_basis_id"] = "D-106"
        decision = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(decision.returncode, 0, decision.stderr)
        decision_report = json_output(decision)
        self.assertFalse(decision_report["provisional"])
        self.assertEqual(decision_report["hypothesis_ids"], [])

    def test_rule_07_duty_warning_lives_at_delivered_cost_decision_point(self) -> None:
        scoring = (REFERENCES / "scoring.md").read_text(encoding="utf-8").lower()
        price_start = scoring.index("price is both")
        decision_window = scoring[price_start : price_start + 900]
        self.assertIn("duty", decision_window)
        self.assertIn("authoritative source", decision_window)
        self.assertIn("do not invent", decision_window)

    def test_rule_08_interval_evidence_has_a_human_facing_home(self) -> None:
        scoring = (REFERENCES / "scoring.md").read_text(encoding="utf-8")
        shortlist = (TEMPLATES / "33 — Robustness and shortlist.md").read_text(encoding="utf-8")
        self.assertIn("interval_equivalence_evidence", scoring)
        self.assertIn("interval_equivalence_evidence", shortlist)
        self.assertIn("leader group", scoring.lower())

    def test_rule_09_project_channel_rows_control_readiness_without_field_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            replace_availability_table(
                project,
                "\n".join(
                    [
                        "| model-a | CH-1 | retailer | https://retailer.example/a | yes | 403 | unknown | 2026-08-11 | Ask user | Category page contains the model |",
                        "| model-a | CH-2 | manufacturer-shop | https://maker.example/a | yes | 403 | unknown | 2026-08-11 | Ask user | Official shop is blocked |",
                    ]
                ),
                with_evidence_column=True,
            )
            payload = base_payload()
            localized_availability_field = "\u043a\u0443\u043f\u0438\u0442\u0438_\u043c\u043e\u0436\u043d\u0430"
            payload["purchase_scope"] = {
                "new_in_scope": True,
                "used_in_scope": False,
            }
            set_project_fact_contract(
                project,
                f"| {localized_availability_field} | availability | |",
            )
            payload["hard_constraints"] = [
                {
                    "id": "H_buyable",
                    "field": localized_availability_field,
                    "op": "==",
                    "value": True,
                    "cardinality": "single",
                    "constraint_kind": "availability",
                    "decision_id": "D-109",
                }
            ]
            payload["options"][0]["facts"] = {localized_availability_field: False}
            result = run_script(
                "score_options.py",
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
            report = json_output(result)
            item = report["results"][0]
            self.assertEqual(item["eligibility"], "eligible")
            self.assertEqual(item["channel_readiness"], "pending-verification")
            self.assertEqual(item["derived_availability"], "not-found-in-accessible-channels")
            self.assertNotIn("availability_evidence", payload)

    def test_rule_10_negative_availability_requires_manufacturer_shop_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            replace_availability_table(
                project,
                "| model-a | CH-1 | retailer | https://retailer.example/a | yes | accessible | not-found | 2026-08-11 | — |",
                with_evidence_column=False,
            )
            result = run_availability_gate(project)
            self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
            self.assertIn(
                "availability-manufacturer-shop-not-checked",
                json_output(result)["gate_issues"],
            )

    def test_rule_11_relevant_no_requires_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            replace_availability_table(
                project,
                "| model-a | CH-1 | manufacturer shop | https://maker.example/a | no | accessible | not-found | 2026-08-11 | — |",
                with_evidence_column=False,
            )
            result = run_availability_gate(project)
            self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
            self.assertIn(
                "availability-relevant-no-without-evidence",
                json_output(result)["gate_issues"],
            )

    def test_rule_12_category_scope_keeps_both_fractions_and_status_boundary(self) -> None:
        evidence = (REFERENCES / "evidence-and-coverage.md").read_text(encoding="utf-8").lower()
        self.assertIn("makes tarps but no tents", evidence)
        self.assertIn("makes tents but no model in the requested class", evidence)

        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            section = """
<!-- research-purchase:section=enumeration-surfaces -->
## Manufacturer enumeration surfaces

| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---|---:|
| S1 | retailer-brand-facet | https://example.ua/brands | UA | local | 2026-08-11 | accessible | 3 |
| S2 | independent-test-index | https://example.de/tests | DE | non-local | 2026-08-11 | accessible | 3 |
| S3 | industry-directory | https://example.eu/members | EU | non-local | 2026-08-11 | accessible | 3 |

<!-- research-purchase:section=brand-coverage -->
## Brand coverage

- Enumerated total: 3
- Checked total: 2
- Unchecked: 0
- Channel unavailable: 0
- Out of category scope: 1
- In-scope total: 2
- Enumerated coverage fraction: 2/3
- In-scope coverage fraction: 2/2
- Freeze gaps basis ID: none

| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |
|---|---|---|---|---|---:|---:|---|---|---|
| TarpCo | S1 | out-of-category-scope | https://tarp.example/catalog | 2026-08-11 | | | | | Makes tarps but no tents |
| SmallTentCo | S2 | no-models-in-class | https://small.example/tents | 2026-08-11 | 0 | 0 | https://small.example/tents | 2026-08-11 | Makes tents but no model in the requested four-person class |
| FamilyTentCo | S3 | relevant-models-found | https://family.example/tents | 2026-08-11 | 1 | 1 | https://family.example/tents | 2026-08-11 | Family 4 |

<!-- research-purchase:section=model-catalogue-surfaces -->
## Model catalogue surfaces

| Catalogue ID | Brand | Market | Official catalogue source | Date | Access | Models in class | Access reason |
|---|---|---|---|---|---|---:|---|
| CAT-FAM | FamilyTentCo | UA | https://family.example/tents | 2026-08-11 | accessible | 1 | |

<!-- research-purchase:section=model-coverage -->
## Model coverage

| Brand | Model | Catalogue ID | Status | Source | Checked date | Note |
|---|---|---|---|---|---|---|
| FamilyTentCo | Family 4 | CAT-FAM | out-of-class | https://family.example/tents | 2026-08-11 | Brand-scope fixture only |
"""
            replace_inventory_coverage(project, section)
            result = run_script(
                "validate_project.py",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                "--gate",
                "inventory-freeze",
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            details = json_output(result)["gate_details"]
            self.assertEqual(details["brand_counts"]["enumerated"], 3)
            self.assertEqual(details["brand_counts"]["in_scope"], 2)
            self.assertEqual(details["enumerated_coverage_fraction"], [2, 3])
            self.assertEqual(details["in_scope_coverage_fraction"], [2, 2])
            self.assertEqual(details["max_accessible_surface_brands_found"], 3)

    def test_rule_13_chat_only_availability_cannot_exclude_a_product(self) -> None:
        scoring = (REFERENCES / "scoring.md").read_text(encoding="utf-8").lower()
        self.assertIn("chat-only work without `--project`", scoring)
        self.assertIn("never use availability", scoring)
        self.assertIn("as a hard constraint", scoring)
        self.assertIn("determine product eligibility only from product properties", scoring)


if __name__ == "__main__":
    unittest.main()
