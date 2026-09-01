#!/usr/bin/env python3
"""Executable acceptance rules for second-pilot package B."""

from __future__ import annotations

import unittest
import tempfile
from pathlib import Path

from _coverage_rules import validate_inventory_freeze
from _decision_provenance import validate_hard_constraint_provenance
from _process_contract import validate_intake_review
from test_package9a_acceptance import catalogue_rows, inventory_document
from test_package9a_acceptance import json_output, run_script


DECISIONS = """### D-001 — intake
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: Use standard research.
### D-010 — source statement
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: taped seams; seams are a preference
### D-011 — hard confirmation
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: Yes, use taped seams as a hard filter.
### D-012 — impact confirmation
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: Yes, keep the hard rule after seeing its impact.
### D-013 — conflict resolution
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: Resolve the criterion as hard.
"""


def intake_contract(
    *,
    question: str = "Vestibule — how should it affect the choice?",
    options: str = "hard; soft; bonus; not-considered",
    selected: str = "soft",
    raised_by: str = "user",
    confirmation: str = "not-required",
    requirement_type: str = "soft-threshold",
) -> str:
    consequence = {
        "hard": "removes-before-ranking",
        "soft": "ranks-only",
        "bonus": "bonus-only",
        "not-considered": "revisit-after-broad-list",
    }[selected]
    return f"""<!-- research-purchase:section=research-depth-plan -->
| Depth | Selected | Groups | Surfaces | Brands | E2.1 | Decision ID |
|---|---|---|---|---|---|---|
| quick | no | 3 | 3 | 10 | triaged-relevant-brands | none |
| standard | yes | 5 | 5 | 30 | triaged-relevant-brands | D-001 |
| full | no | 8 | 8 | 60 | triaged-relevant-brands | none |

<!-- research-purchase:section=forgotten-criteria-menu -->
| Family | Treatment | Wording | Decision |
|---|---|---|---|
""" + "".join(
        f"| item-{index} | later-viewing | discuss | D-001 |\n" for index in range(6)
    ) + f"""
<!-- research-purchase:section=agent-mode-choice -->
| Mode | Owner | Independent | Decision |
|---|---|---|---|
| single-pass | none | false | D-001 |

<!-- research-purchase:section=criterion-strength-elicitation -->
| Round | Criterion ID | Raised by | Neutral question | Choices offered | Selected strength | Consequence shown | Decision ID | Hard confirmation ID |
|---:|---|---|---|---|---|---|---|---|
| 1 | H-010 | {raised_by} | {question} | {options} | {selected} | {consequence} | D-010 | {confirmation} |

<!-- research-purchase:section=requirements -->
| Constraint ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-010 | useful vestibule | {requirement_type} | product | single | present | scenario | D-010 |
"""


def provenance_contract(
    *, authority: str, confirmation: str, conflicting: bool = False
) -> tuple[str, str]:
    contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-010 | taped seams | hard | product | single | present | weather | D-011 |
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-010 | US-010 | AUTHORITY | D-011 | CONFIRMATION |
""".replace("AUTHORITY", authority).replace("CONFIRMATION", confirmation)
    strengths = "| H-010 | US-010 | hard | mandatory-list | active |\n"
    if conflicting:
        strengths += "| H-010 | US-011 | soft | project-goal | active |\n"
    decision_log = DECISIONS + f"""
<!-- research-purchase:section=user-source-items -->
| Source item | Wording | Authority | Source decision | Status |
|---|---|---|---|---|
| US-010 | taped seams | {authority} | D-010 | confirmed |
| US-011 | seams are a preference | user-stated | D-010 | confirmed |

<!-- research-purchase:section=criterion-source-strengths -->
| Criterion | Source item | Strength | Location | Status |
|---|---|---|---|---|
{strengths}
<!-- research-purchase:section=conflict-log -->
| ID | Type | Active decision / fact | New request or evidence | Decision impact | Resolution ID | Status |
|---|---|---|---|---|---|---|
"""
    return contract, decision_log


class SecondPilotPackageBAcceptance(unittest.TestCase):
    def test_intake_gate_is_callable_through_public_validator(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            initialized = run_script(
                "init_project.py",
                "--path",
                str(project),
                "--profile",
                "standard",
                "--agent-mode",
                "single-pass",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            result = run_script(
                "validate_project.py",
                str(project),
                "--profile",
                "standard",
                "--agent-mode",
                "single-pass",
                "--gate",
                "intake-review",
            )
            report = json_output(result)
            self.assertEqual(report["gate"], "intake-review")
            self.assertIn("gate_issues", report)

    def test_q017_binary_criterion_question_fails_intake(self) -> None:
        report = validate_intake_review(
            intake_contract(options="yes; no"), "", DECISIONS, "single-pass", "standard"
        )
        self.assertIn("criterion-strength-options-incomplete", report["issues"])

    def test_q017_natural_question_is_governed_by_four_structural_choices(self) -> None:
        report = validate_intake_review(
            intake_contract(
                question="Do you need a vestibule?"
            ),
            "",
            DECISIONS,
            "single-pass",
            "standard",
        )
        self.assertNotIn("criterion-strength-options-incomplete", report["issues"])

    def test_q017_not_considered_cannot_become_hard(self) -> None:
        report = validate_intake_review(
            intake_contract(selected="not-considered", requirement_type="hard"),
            "",
            DECISIONS,
            "single-pass",
            "standard",
        )
        self.assertIn("criterion-not-considered-used-as-hard", report["issues"])

    def test_q017_agent_raised_hard_needs_separate_confirmation(self) -> None:
        report = validate_intake_review(
            intake_contract(
                selected="hard",
                raised_by="agent",
                confirmation="not-required",
                requirement_type="hard",
            ),
            "",
            DECISIONS,
            "single-pass",
            "standard",
        )
        self.assertIn("criterion-agent-raised-hard-without-confirmation", report["issues"])

    def test_q014_approved_document_quote_does_not_authorize_hard_filter(self) -> None:
        contract, log = provenance_contract(
            authority="user-approved-document", confirmation="none"
        )
        report = validate_hard_constraint_provenance(contract, log)
        self.assertIn("hard-constraint-fresh-confirmation-missing", report["issues"])

    def test_q014_separate_confirmation_authorizes_document_sourced_rule(self) -> None:
        contract, log = provenance_contract(
            authority="user-approved-document", confirmation="D-011"
        )
        report = validate_hard_constraint_provenance(contract, log)
        self.assertTrue(report["valid"], report)

    def test_q014_user_stated_requires_recorded_user_words(self) -> None:
        contract, log = provenance_contract(
            authority="user-stated", confirmation="not-required"
        )
        log = log.replace(
            "User's words, only if actually stated: taped seams; seams are a preference",
            "User's words, only if actually stated: a different criterion",
            1,
        )
        report = validate_hard_constraint_provenance(contract, log)
        self.assertIn("user-stated-source-words-missing", report["issues"])

    def test_q015_conflicting_source_strengths_require_cf_resolution(self) -> None:
        contract, log = provenance_contract(
            authority="user-stated", confirmation="D-011", conflicting=True
        )
        report = validate_hard_constraint_provenance(contract, log)
        self.assertIn("criterion-strength-conflict-unresolved", report["issues"])

        resolved = log.replace(
            "|---|---|---|---|---|---|---|\n",
            "|---|---|---|---|---|---|---|\n"
            "| CF-010 | criterion-strength | H-010=hard | H-010=soft | hard-vs-soft | D-013 | resolved |\n",
            1,
        )
        report = validate_hard_constraint_provenance(contract, resolved)
        self.assertTrue(report["valid"], report)

    def test_q016_not_published_fact_reaches_pending_candidate(self) -> None:
        brand = "Quiet Maker"
        model = (
            "| Quiet Maker | Model Four | Current | CAT-001 | in-class-candidate | "
            "H-010=not-published | | https://quiet.example/model-four | 2026-08-13 | "
            "Open question: verify the unpublished hard fact during narrowing |"
        )
        candidate = (
            "| M-001 | Quiet Maker | Model Four | Base | Current | new | official catalogue | "
            "unknown | pending-verification | target | needs-spec-check | | unpublished hard fact |"
        )
        provenance = "| M-001 | E2.1 | CAT-001 | CAT-001 | quietmaker::modelfour::current |"
        inventory = inventory_document(
            [brand],
            catalogue=catalogue_rows([brand]),
            models=[model],
            candidates=[candidate],
            provenance=[provenance],
        )
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-010 | sealed seams | hard | product | single | sealed | weather | D-011 |
<!-- research-purchase:section=hard-constraint-boundaries -->
| Constraint ID | Boundary ID | Evidence policy | Accepted source labels | Excluded source labels | Edge labels | Conditional acceptance rules | Basis ID |
|---|---|---|---|---|---|---|---|
| H-010 | B-010 | official product statement | sealed | untaped | unknown | | D-011 |
<!-- research-purchase:section=hard-constraint-impact-confirmations -->
| Constraint ID | Before count | After count | Strongest lost option / none | Decision ID | Status |
|---|---:|---:|---|---|---|
| H-010 | 1 | 1 | none | D-012 | confirmed |
"""
        report = validate_inventory_freeze(
            inventory,
            schema_version=3,
            decision_contract_content=contract,
            decision_log_content=DECISIONS,
        )
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["models_with_unpublished_hard_facts_total"], 1)

    def test_q017_measured_hard_filter_effect_requires_fresh_confirmation(self) -> None:
        brand = "Measured Maker"
        model = (
            "| Measured Maker | Model Four | Current | CAT-001 | in-class-candidate | "
            "H-010=pass | H-010@B-010=sealed | https://maker.example/model | "
            "2026-08-13 | Official boundary |"
        )
        candidate = (
            "| M-001 | Measured Maker | Model Four | Base | Current | new | official catalogue | "
            "unknown | eligible | target | ready-to-score | | |"
        )
        inventory = inventory_document(
            [brand],
            catalogue=catalogue_rows([brand]),
            models=[model],
            candidates=[candidate],
            provenance=[
                "| M-001 | E2.1 | CAT-001 | CAT-001 | measuredmaker::modelfour::current |"
            ],
        )
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-010 | sealed seams | hard | product | single | sealed | weather | D-011 |
<!-- research-purchase:section=hard-constraint-boundaries -->
| Constraint ID | Boundary ID | Evidence policy | Accepted source labels | Excluded source labels | Edge labels | Conditional acceptance rules | Basis ID |
|---|---|---|---|---|---|---|---|
| H-010 | B-010 | official product statement | sealed | untaped | unknown | | D-011 |
"""
        report = validate_inventory_freeze(
            inventory,
            schema_version=3,
            decision_contract_content=contract,
            decision_log_content=DECISIONS,
        )
        self.assertIn("hard-constraint-impact-confirmation-missing", report["issues"])

        confirmed = contract + """
<!-- research-purchase:section=hard-constraint-impact-confirmations -->
| Constraint ID | Before count | After count | Strongest lost option / none | Decision ID | Status |
|---|---:|---:|---|---|---|
| H-010 | 42 | 12 | Model X | D-012 | confirmed |
"""
        report = validate_inventory_freeze(
            inventory,
            schema_version=3,
            decision_contract_content=confirmed,
            decision_log_content=DECISIONS,
        )
        self.assertTrue(report["valid"], report)


if __name__ == "__main__":
    unittest.main()
