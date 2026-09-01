#!/usr/bin/env python3
"""Acceptance tests for research-purchase package 8A.

These tests intentionally precede implementation. The first recorded run must
be RED for missing package-8A behavior while package-6/7 and regression tests
remain GREEN.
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


def run_script(name: str, *args: str, stdin: dict[str, Any] | None = None) -> subprocess.CompletedProcess[str]:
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


def parse_json_output(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    raw = result.stdout.strip() or result.stderr.strip()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:  # pragma: no cover - diagnostic guard
        raise AssertionError(f"Expected JSON output, got: {raw}") from exc
    if not isinstance(payload, dict):
        raise AssertionError(f"Expected a JSON object, got: {payload!r}")
    return payload


def create_quick_project(root: Path) -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py",
        "--path",
        str(project),
        "--name",
        "Package 8A fixture",
        "--category",
        "test products",
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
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


def append_inventory_fixture(
    project: Path,
    *,
    duplicate_surface_type: bool = False,
    brand_status: str = "relevant-models-found",
    triage_source: str = "https://wild-country.com/tents",
    surface_brand_counts: tuple[int | str, int | str, int | str] = (1, 1, 1),
    freeze_gaps_basis_id: str = "none",
    include_availability: bool = False,
) -> None:
    second_type = "retailer-brand-facet" if duplicate_surface_type else "independent-test-index"
    first_count, second_count, third_count = surface_brand_counts
    sections = f"""

<!-- research-purchase:section=enumeration-surfaces -->
## Manufacturer enumeration surfaces

| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---|---:|
| S1 | retailer-brand-facet | https://example.ua/brands | UA | local | 2026-08-11 | accessible | {first_count} |
| S2 | {second_type} | https://example.de/tests | DE | non-local | 2026-08-11 | accessible | {second_count} |
| S3 | editorial-category-roundup | https://example.co.uk/roundup | UK | non-local | 2026-08-11 | accessible | {third_count} |

<!-- research-purchase:section=brand-coverage -->
## Brand coverage

- Enumerated total: 1
- Checked total: {0 if brand_status in {'unchecked', 'channel-unavailable'} else 1}
- Unchecked: {1 if brand_status == 'unchecked' else 0}
- Channel unavailable: {1 if brand_status == 'channel-unavailable' else 0}
- Coverage fraction: {0 if brand_status in {'unchecked', 'channel-unavailable'} else 1}/1
- Freeze gaps basis ID: {freeze_gaps_basis_id}

| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |
|---|---|---|---|---|---:|---:|---|---|---|
| Wild Country | S2, S3 | {brand_status} | {triage_source} | 2026-08-11 | {1 if brand_status == 'relevant-models-found' else 0} | {1 if brand_status == 'relevant-models-found' else 0} | https://wild-country.com/tents | 2026-08-11 | Hoolie 6 V2 |
"""
    if brand_status == "relevant-models-found":
        sections += """

<!-- research-purchase:section=model-catalogue-surfaces -->
## Model catalogue surfaces

| Catalogue ID | Brand | Market | Official catalogue source | Date | Access | Models in class | Access reason |
|---|---|---|---|---|---|---:|---|
| CAT-WC | Wild Country | UK | https://wild-country.com/tents | 2026-08-11 | accessible | 1 | |

<!-- research-purchase:section=model-coverage -->
## Model coverage

| Brand | Model | Catalogue ID | Status | Source | Checked date | Note |
|---|---|---|---|---|---|---|
| Wild Country | Archive test model | CAT-WC | out-of-class | https://wild-country.com/tents | 2026-08-11 | Brand-gate fixture only |
"""
    path = inventory_path(project)
    content = path.read_text(encoding="utf-8")
    enumeration_start = content.index("<!-- research-purchase:section=enumeration-surfaces -->")
    candidate_start = content.index("## Candidate inventory", enumeration_start)
    content = content[:enumeration_start] + sections + "\n" + content[candidate_start:]
    if include_availability:
        availability = """

<!-- research-purchase:section=availability-checks -->
## Availability checks

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help |
|---|---|---|---|---|---|---|---|---|
| model-a | CH-001 | local retailer | https://blocked.example/model-a | yes | 403 | unknown | 2026-08-11 | Open URL and check stock |
| model-a | CH-002 | manufacturer shop | https://maker.example/model-a | yes | accessible | out-of-stock | 2026-08-11 | — |
| model-b | CH-003 | manufacturer shop | https://maker.example/model-b | yes | accessible | in-stock | 2026-08-11 | — |
"""
        availability_start = content.index("<!-- research-purchase:section=availability-checks -->")
        reconciliation_start = content.index("## Reconciliation and freeze", availability_start)
        content = content[:availability_start] + availability + "\n" + content[reconciliation_start:]
    path.write_text(content, encoding="utf-8")
    if freeze_gaps_basis_id != "none":
        log = next(project.rglob("02 — *.md"))
        log_content = log.read_text(encoding="utf-8")
        if freeze_gaps_basis_id.startswith("D-"):
            record = f"""
### {freeze_gaps_basis_id} — Accept visible brand gap
- Decision: Continue with the named gap visible.
<!-- research-purchase:field=user-words -->
- User's words: Continue with this visible gap.

"""
        else:
            record = f"""
### {freeze_gaps_basis_id} — Provisional visible brand gap
- Hypothesis: Continue provisionally with the named gap visible.

"""
        log.write_text(
            log_content.replace(
                "<!-- research-purchase:section=conflict-log -->",
                record + "<!-- research-purchase:section=conflict-log -->",
                1,
            ),
            encoding="utf-8",
        )


def run_validator(project: Path, gate: str | None = None) -> subprocess.CompletedProcess[str]:
    args = [str(project), "--profile", "quick", "--agent-mode", "single-pass"]
    if gate:
        args.extend(["--gate", gate])
    return run_script("validate_project.py", *args)


class ResearchPurchasePackage8AAcceptance(unittest.TestCase):
    def test_rule_01_enumeration_requires_three_distinct_surface_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid_project = create_quick_project(Path(tmp) / "valid")
            append_inventory_fixture(valid_project)
            valid = run_validator(valid_project, "inventory-freeze")
            self.assertEqual(valid.returncode, 0, valid.stderr or valid.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            invalid_project = create_quick_project(Path(tmp) / "invalid")
            append_inventory_fixture(invalid_project, duplicate_surface_type=True)
            invalid = run_validator(invalid_project, "inventory-freeze")
            self.assertEqual(invalid.returncode, 1, invalid.stderr or invalid.stdout)
            report = parse_json_output(invalid)
            self.assertIn("enumeration-surface-types-not-distinct", report["gate_issues"])

    def test_rule_02_brand_table_lives_in_inventory_for_every_profile(self) -> None:
        manifest = json.loads((TEMPLATES / "manifest.json").read_text(encoding="utf-8"))
        inventory = next(item for item in manifest["documents"] if item["id"] == "inventory")
        self.assertEqual(set(inventory["profiles"]), {"quick", "standard", "full"})
        template = (TEMPLATES / inventory["template"]).read_text(encoding="utf-8")
        self.assertIn("research-purchase:section=enumeration-surfaces", template)
        self.assertIn("research-purchase:section=brand-coverage", template)
        for status in (
            "relevant-models-found",
            "no-models-in-class",
            "unchecked",
            "channel-unavailable",
        ):
            self.assertIn(status, template)

    def test_rule_03_structure_validation_is_separate_from_inventory_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            structural = run_validator(project)
            self.assertEqual(structural.returncode, 0, structural.stderr or structural.stdout)
            freeze = run_validator(project, "inventory-freeze")
            self.assertEqual(freeze.returncode, 1, freeze.stderr or freeze.stdout)
            report = parse_json_output(freeze)
            self.assertTrue(report["structure_valid"])
            self.assertFalse(report["gate_valid"])
            self.assertEqual(report["gate"], "inventory-freeze")

    def test_rule_04_no_models_in_class_requires_named_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp) / "missing-source")
            append_inventory_fixture(
                project,
                brand_status="no-models-in-class",
                triage_source="",
            )
            result = run_validator(project, "inventory-freeze")
            self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
            report = parse_json_output(result)
            self.assertIn("no-models-in-class-without-source", report["gate_issues"])

        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp) / "named-source")
            append_inventory_fixture(project, brand_status="no-models-in-class")
            result = run_validator(project, "inventory-freeze")
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_rule_05_blocked_relevant_channel_limits_derived_availability(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            append_inventory_fixture(project, include_availability=True)
            result = run_validator(project, "availability-review")
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            report = parse_json_output(result)
            availability = report["gate_details"]["availability_by_model"]
            self.assertEqual(availability["model-a"], "not-found-in-accessible-channels")
            self.assertEqual(availability["model-b"], "available")
            self.assertNotIn("unavailable", availability.values())

    def test_rule_06_absence_claims_are_scoped_to_named_sources(self) -> None:
        evidence = (REFERENCES / "evidence-and-coverage.md").read_text(encoding="utf-8").lower()
        self.assertIn("absence claim", evidence)
        self.assertIn("not found in the named accessible sources", evidence)
        for scope in ("availability", "tests", "spare parts", "failure reports", "features", "models"):
            self.assertIn(scope, evidence)

    def test_rule_07_single_valued_hard_fact_rejects_bare_list(self) -> None:
        payload = {
            "criteria": [
                {"id": "q", "weight": 1, "value_points": [[0, 0], [100, 100]]}
            ],
            "fact_contract": [
                {
                    "field": "brand_origin",
                    "constraint_kind": "product",
                    "price_condition": "",
                }
            ],
            "hard_constraints": [
                {
                    "id": "H_origin",
                    "field": "brand_origin",
                    "op": "not-in",
                    "value": ["RU"],
                    "cardinality": "single",
                    "constraint_kind": "product",
                }
            ],
            "options": [
                {
                    "id": "bare-list",
                    "facts": {"brand_origin": ["RU", "UA"]},
                    "values": {"q": 50},
                }
            ],
        }
        rejected = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(rejected.returncode, 2)
        error = parse_json_output(rejected)["error"]
        self.assertIn("single-valued hard fact", error)
        self.assertIn('"status":"conflicting"', error.replace(" ", ""))

        payload["options"][0]["facts"]["brand_origin"] = {
            "status": "conflicting",
            "values": ["RU", "UA"],
        }
        pending = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(pending.returncode, 0, pending.stderr)
        output = parse_json_output(pending)
        self.assertEqual(output["result_groups"]["pending_verification"], ["bare-list"])
        self.assertEqual(output["result_groups"]["excluded"], [])

    def test_rule_08_brand_table_cannot_be_smaller_than_accessible_surface_claim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_quick_project(Path(tmp))
            append_inventory_fixture(project, surface_brand_counts=(48, 31, 22))
            result = run_validator(project, "inventory-freeze")
            self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
            report = parse_json_output(result)
            self.assertIn("brand-table-smaller-than-surface-claim", report["gate_issues"])
            self.assertEqual(
                report["gate_details"]["max_accessible_surface_brands_found"], 48
            )

    def test_rule_09_hypothesis_allows_only_provisional_gap_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hypothesis_project = create_quick_project(Path(tmp) / "hypothesis")
            append_inventory_fixture(
                hypothesis_project,
                brand_status="unchecked",
                freeze_gaps_basis_id="H-042",
            )
            hypothesis = run_validator(hypothesis_project, "inventory-freeze")
            self.assertEqual(hypothesis.returncode, 0, hypothesis.stderr or hypothesis.stdout)
            hypothesis_report = parse_json_output(hypothesis)
            self.assertTrue(hypothesis_report["gate_valid"])
            self.assertTrue(hypothesis_report["gate_provisional"])

        with tempfile.TemporaryDirectory() as tmp:
            decision_project = create_quick_project(Path(tmp) / "decision")
            append_inventory_fixture(
                decision_project,
                brand_status="unchecked",
                freeze_gaps_basis_id="D-042",
            )
            decision = run_validator(decision_project, "inventory-freeze")
            self.assertEqual(decision.returncode, 0, decision.stderr or decision.stdout)
            decision_report = parse_json_output(decision)
            self.assertTrue(decision_report["gate_valid"])
            self.assertFalse(decision_report["gate_provisional"])

    def test_rule_10_surface_brand_count_allows_an_explanatory_suffix(self) -> None:
        inventory_template = (TEMPLATES / "12 — Canonical inventory.md").read_text(
            encoding="utf-8"
        )
        evidence = (REFERENCES / "evidence-and-coverage.md").read_text(encoding="utf-8")
        self.assertIn("leading integer", inventory_template.lower())
        self.assertIn("leading integer", evidence.lower())

        with tempfile.TemporaryDirectory() as tmp:
            valid_project = create_quick_project(Path(tmp) / "valid")
            append_inventory_fixture(
                valid_project,
                surface_brand_counts=("1 (1 in category)", 1, 1),
            )
            valid = run_validator(valid_project, "inventory-freeze")
            self.assertEqual(valid.returncode, 0, valid.stderr or valid.stdout)
            valid_report = parse_json_output(valid)
            self.assertEqual(
                valid_report["gate_details"]["max_accessible_surface_brands_found"], 1
            )

        with tempfile.TemporaryDirectory() as tmp:
            truncated_project = create_quick_project(Path(tmp) / "truncated")
            append_inventory_fixture(
                truncated_project,
                surface_brand_counts=("48 (12 in category)", 31, 22),
            )
            truncated = run_validator(truncated_project, "inventory-freeze")
            self.assertEqual(truncated.returncode, 1, truncated.stderr or truncated.stdout)
            truncated_report = parse_json_output(truncated)
            self.assertIn(
                "brand-table-smaller-than-surface-claim", truncated_report["gate_issues"]
            )
            self.assertEqual(
                truncated_report["gate_details"]["max_accessible_surface_brands_found"],
                48,
            )


if __name__ == "__main__":
    unittest.main()
