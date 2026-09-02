#!/usr/bin/env python3
"""Acceptance invariants from the first failed real purchase pilot."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _agent_brief_contract import render_dispatch_contract
from test_package9a_acceptance import json_output, managed_note, run_script
from test_package9a_acceptance import (
    catalogue_rows, create_project, inventory_document, inventory_gate, write_inventory,
)


def init_standard(root: Path, *, language: str = "en") -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py", "--path", str(project), "--name", "Pilot",
        "--category", "tents", "--user-language", language,
        "--profile", "standard", "--agent-mode", "true-independent",
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return project


def plain_validate(project: Path, *, language: str = "en") -> dict[str, object]:
    return json_output(run_script(
        "validate_project.py", str(project), "--profile", "standard",
        "--agent-mode", "true-independent",
    ))


def complete_e0(project: Path) -> None:
    contract = managed_note(project, "decision-contract")
    content = contract.read_text()
    state_content = managed_note(project, "state").read_text()
    language_marker = next(
        line for line in state_content.splitlines()
        if "research-purchase:user-language=" in line
    )
    search_language = language_marker.split("research-purchase:user-language=", 1)[1].split("-->", 1)[0]
    content = content.replace(
        "- Product and exact unit of comparison:",
        "- Product and exact unit of comparison: family tent model and exact purchasable SKU",
        1,
    )
    content = content.replace(
        "| quick | no | | | | | |\n| standard | no | | | | | |\n| full | no | | | | | |",
        "| quick | no | 3 | 4 | 15 | triaged-relevant-brands | none |\n"
        "| standard | yes | 5 | 7 | 40 | triaged-relevant-brands | D-001 |\n"
        "| full | no | 8 | 10 | 70 | triaged-relevant-brands | none |",
    )
    content = content.replace(
        "| Reliability and recurring failures | | | |\n"
        "| Product age / model year | | | |\n"
        "| Service, warranty, and parts | | | |\n"
        "| Resale and ownership horizon | | | |\n"
        "| Appearance and emotional fit | | | |\n"
        "| Physical fit, ergonomics, or installation space | | | |",
        "| Reliability and recurring failures | include | important | D-001 |\n"
        "| Product age / model year | include | current | D-001 |\n"
        "| Service, warranty, and parts | include | available | D-001 |\n"
        "| Resale and ownership horizon | later-viewing | discuss later | D-001 |\n"
        "| Appearance and emotional fit | include | user evaluates | D-001 |\n"
        "| Physical fit, ergonomics, or installation space | include | must fit | D-001 |",
    )
    content = content.replace(
        "| Mode | Route B owner: isolated-agent / same-model-rederivation / cross-system-ai / human / none | Independent: true / false | Decision ID |\n"
        "|---|---|---|---|\n",
        "| Mode | Route B owner: isolated-agent / same-model-rederivation / cross-system-ai / human / none | Independent: true / false | Decision ID |\n"
        "|---|---|---|---|\n"
        "| true-independent | cross-system-ai | true | D-001 |\n",
        1,
    )
    for marker, new_row in (
        (
            # R14-F1: the budget is owed as soon as a depth is chosen, and this
            # helper is what "E0 is complete" means everywhere in the suite.
            "research-budget",
            "| finalists | 7 | 12-17 | 84-119 | yes | D-001 |",
        ),
        (
            "requirements",
            "| H-001 | packed weight under 6 kg | soft-threshold | product | single "
            "| 6 kg | carried on foot | D-001 |",
        ),
        (
            "criterion-strength-elicitation",
            "| 1 | H-001 | user | How should packed weight affect the choice? "
            "| hard; soft; bonus; not-considered | soft | ranks-only | D-001 | |",
        ),
    ):
        token = f"<!-- research-purchase:section={marker} -->"
        separator = content.index("\n|---", content.index(token))
        line_end = content.index("\n", separator + 1)
        content = content[: line_end + 1] + new_row + "\n" + content[line_end + 1 :]
    for field, value in (
        ("Market", "EU and local shops"),
        ("New / used scope", "new only"),
        ("Product class", "family tent, target band 4 people"),
        ("Model-year range", "current and recent lines"),
        ("Channel set", "manufacturer sites, local retail, EU shops with delivery"),
        ("Price band", "target 800, comfortable ceiling 1200"),
        ("Hard product constraints", "none yet"),
        # R1-2: the E1 gate reads the machine-readable buying market and refuses
        # to guess one out of the prose line, so E0 has to declare it.
        ("Buyer market code", "UA"),
        ("Search language", search_language),
        ("Comparison currency", "EUR"),
    ):
        # Fill the shipped row rather than appending a second one: appending is
        # what left the pilot with every field twice, once empty.
        content = content.replace(f"| {field} | |", f"| {field} | {value} |", 1)
    contract.write_text(content)
    brief = managed_note(project, "agent-brief")
    brief_content = brief.read_text()
    handoff_marker = "<!-- research-purchase:section=route-handoff -->"
    brief.write_text(
        brief_content.replace(
            handoff_marker,
            render_dispatch_contract(
                content, state_content, "true-independent", "standard"
            ).rstrip()
            + "\n\n"
            + handoff_marker,
            1,
        )
    )
    log = managed_note(project, "decision-log")
    log.write_text(
        log.read_text()
        .replace("- User's words, only if actually stated:", "- User's words, only if actually stated: standard depth and independent routes")
        .replace("- Normalized decision:", "- Normalized decision: standard / true-independent")
    )
    for document_id, filename, body in (
        (
            "user-state", "00 — Stan i nastupnyi krok.md",
            "# Localized state\n\nInitial needs are confirmed for the localized buyer view.\n",
        ),
        (
            "user-intake", "10 — Pochatkovi potreby.md",
            "# Localized intake\n\nThe buyer selected systematic independent research.\n",
        ),
    ):
        (project / filename).write_text(
            f"<!-- research-purchase:id={document_id} -->\n{body}"
        )


class PilotRecoveryAcceptance(unittest.TestCase):
    def test_fresh_non_english_project_defers_all_buyer_notes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "project"
            result = run_script(
                "init_project.py", "--path", str(project), "--name", "Pilot",
                "--category", "tents", "--user-language", "uk",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(list(project.glob("*.md")), [])
            self.assertIn("user-state", report["deferred_user_document_ids"])
            self.assertIn("user-intake", report["deferred_user_document_ids"])
            validation = plain_validate(project)
            self.assertNotIn("user-state", validation["missing_document_ids"])

    def test_close_phase_e0_uses_real_command_and_opens_e1(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            result = run_script(
                "close_phase.py", "--path", str(project), "--phase", "E0",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertTrue(report["closed"])
            state = managed_note(project, "state").read_text()
            self.assertIn("| E0 intake | closed | current | intake-review |", state)
            self.assertIn("| E1 brand enumeration | open | pending | brand-enumeration |", state)
            premature = run_script(
                "close_phase.py", "--path", str(project), "--phase", "E1",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            self.assertNotEqual(premature.returncode, 0)
    def test_checkpoint_stage_names_and_order_are_closed_vocabulary(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw))
            state = managed_note(project, "state")
            state.write_text(state.read_text().replace("E1 brand enumeration", "E1 discovery"))
            report = plain_validate(project)
            self.assertIn("phase-checkpoint-schema-invalid", report["issues"])

    def test_plain_validation_rejects_closed_e2_without_inventory_gate_data(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw))
            state = managed_note(project, "state")
            state.write_text(
                state.read_text()
                .replace("| E0 intake | open | pending | intake-review | | none |", "| E0 intake | closed | current | intake-review | 2026-08-13 | sha256:000000000000 |")
                .replace("| E1 brand enumeration | not-reached | pending | brand-enumeration | | none |", "| E1 brand enumeration | closed | current | brand-enumeration | 2026-08-13 | sha256:000000000000 |")
                .replace("| E2 model census and inventory | not-reached | pending | inventory-freeze | | none |", "| E2 model census and inventory | closed | current | inventory-freeze | 2026-08-13 | sha256:000000000000 |")
            )
            report = plain_validate(project)
            self.assertIn("phase-e2-inventory-freeze-not-passed", report["issues"])

    def test_later_phase_cannot_open_before_scoring_phase_closes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw))
            state = managed_note(project, "state")
            state.write_text(
                state.read_text().replace(
                    "| E5 iterative narrowing | not-reached | pending | narrowing-review | | none |",
                    "| E5 iterative narrowing | open | pending | narrowing-review | | none |",
                )
            )
            report = plain_validate(project)
            self.assertIn("phase-order-invalid", report["issues"])

    def test_candidate_inventory_cannot_exist_without_model_census_row(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            write_inventory(
                project,
                inventory_document(
                    ["Example"],
                    catalogue=catalogue_rows(["Example"], models_in_class="not-published", reason="pages: all; cross-check: retailer index"),
                    candidates=[
                        "| M-001 | Example | Missing Model | Base | current | new | catalog | unknown | eligible | target | discovered | | |"
                    ],
                    provenance=["| M-001 | E2.1 | CAT-001 | CAT-001 | example::missingmodel::current |"],
                ),
            )
            report = json_output(inventory_gate(project))
            self.assertIn("candidate-without-census-row", report["gate_issues"])

    def test_channel_unavailable_brand_cannot_close_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            inventory = inventory_document(["Blocked"], catalogue=[], candidates=[], provenance=[])
            inventory = inventory.replace(
                "| Blocked | S-01,S-02,S-03 | relevant-models-found | Triage | 2026-08-12 | found |",
                "| Blocked | S-01, S-02, S-03 | channel-unavailable | blocked official catalogue | 2026-08-12 | target-class relevance unresolved |",
            )
            inventory = inventory.replace(
                "| Blocked | S-01, S-02, S-03 | relevant-models-found | Official category page | "
                "2026-08-12 | 0 | 0 | Official catalogue Blocked | 2026-08-12 | |",
                "| Blocked | S-01, S-02, S-03 | channel-unavailable | blocked official catalogue | "
                "2026-08-12 | 0 | 0 | Official catalogue Blocked | 2026-08-12 | "
                "target-class relevance unresolved |",
            )
            inventory = inventory.replace("- Checked total: 1", "- Checked total: 0").replace("- Channel unavailable: 0", "- Channel unavailable: 1").replace("- Coverage fraction: 1/1", "- Coverage fraction: 0/1")
            write_inventory(project, inventory)
            report = json_output(inventory_gate(project))
            self.assertIn("channel-unavailable-blocks-inventory-freeze", report["gate_issues"])

    def test_census_search_log_cannot_apply_hard_constraints(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw))
            coverage = managed_note(project, "coverage-a")
            census_table = (
                "| Pass: census / classification | Lane | Query family | Surface | Query/partition | Constraint IDs applied | Rows found |\n"
                "|---|---|---|---|---|---|---:|"
            )
            coverage.write_text(coverage.read_text().replace(
                census_table,
                census_table + "\n"
                "| census | catalog | feature-terms | maker | aluminium family tents | H-006 | 6 |",
                1,
            ))
            from _phase_contract import validate_phase_gate
            files = {path.relative_to(project).as_posix(): path.read_text() for path in project.rglob("*.md")}
            report = validate_phase_gate(files, "standard", "true-independent", "inventory-freeze")
            self.assertIn("census-used-constraint-filter", report["issues"])

    def test_census_route_requires_execution_metrics(self) -> None:
        from _phase_contract import _census_logs
        coverage = """<!-- research-purchase:id=coverage-a -->
<!-- research-purchase:section=census-search-log -->
| Pass | Lane | Surface | Query | Constraint IDs applied | Rows found |
|---|---|---|---|---|---:|
| census | catalog | maker | all models | none | 12 |
"""
        report = _census_logs({"coverage-a": coverage}, "single-pass")
        self.assertIn("census-execution-metrics-missing", report["issues"])

    def test_census_reports_declaration_separately_from_objective_checks(self) -> None:
        from _phase_contract import _census_logs
        coverage = """<!-- research-purchase:id=coverage-a -->
<!-- research-purchase:section=census-search-log -->
| Pass | Lane | Surface | Query | Constraint IDs applied | Rows found |
|---|---|---|---|---|---:|
| census | catalog | maker | all models | none | 12 |
<!-- research-purchase:section=execution-metrics -->
| Route | Surfaces | Pages/partitions | Unique models | Duplicates | Elapsed minutes | Token usage | Stop reason |
|---|---:|---:|---:|---:|---:|---|---|
| A | 2 | 8 | 12 | 1 | 14 | not-available | pagination complete |
"""
        report = _census_logs({"coverage-a": coverage}, "single-pass")
        self.assertTrue(report["valid"], report["issues"])
        self.assertEqual(report["details"]["procedure_declaration"], "procedure-declared")
        self.assertNotIn("objective_coverage_checks", report["details"])

    def test_blanket_decision_cannot_activate_more_hard_constraints_than_user_source_items(self) -> None:
        from _decision_provenance import validate_hard_constraint_provenance
        requirements = "\n".join(
            f"| H-{index:03d} | requirement {index} | hard | product | single | boundary | why | D-003 |"
            for index in range(1, 11)
        )
        provenance = "\n".join(
            f"| H-{index:03d} | US-{((index - 1) % 7) + 1:03d} | user-stated | D-003 | not-required |"
            for index in range(1, 11)
        )
        contract = f"""<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
{requirements}
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
{provenance}
"""
        source_items = "\n".join(
            f"| US-{index:03d} | user item {index} | user-stated | D-003 | confirmed |"
            for index in range(1, 8)
        )
        strength_items = "\n".join(
            f"| H-{index:03d} | US-{((index - 1) % 7) + 1:03d} | hard | intake | active |"
            for index in range(1, 11)
        )
        decision_log = f"""### D-003 — requirements
<!-- research-purchase:section=user-source-items -->
| Source item | User wording | Authority | Decision | Status |
|---|---|---|---|---|
{source_items}
<!-- research-purchase:section=criterion-source-strengths -->
| Criterion | Source item | Strength | Location | Status |
|---|---|---|---|---|
{strength_items}
"""
        report = validate_hard_constraint_provenance(contract, decision_log)
        self.assertIn("hard-constraint-source-item-reused", report["issues"])

    def test_agent_hypothesis_cannot_authorize_hard_constraint(self) -> None:
        from _decision_provenance import validate_hard_constraint_provenance
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-010 | pre-attached inner | hard | product | single | integrated | agent reasoning | D-003 |
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-010 | US-010 | agent-proposed | D-003 | none |
"""
        decision_log = """### D-003
<!-- research-purchase:section=user-source-items -->
| Source item | User wording | Authority | Decision | Status |
|---|---|---|---|---|
| US-010 | pre-attached inner | agent-proposed | D-003 | confirmed |
<!-- research-purchase:section=criterion-source-strengths -->
| Criterion | Source item | Strength | Location | Status |
|---|---|---|---|---|
| H-010 | US-010 | hard | agent proposal | active |
"""
        report = validate_hard_constraint_provenance(contract, decision_log)
        self.assertIn("hard-constraint-fresh-confirmation-missing", report["issues"])

    def test_standard_profile_cannot_close_scoring_with_empty_templates(self) -> None:
        from _scoring_readiness import validate_scoring_readiness
        report = validate_scoring_readiness("", "", "", "standard")
        self.assertIn("scoring-phase-skipped", report["issues"])

    def test_standard_profile_accepts_value_functions_weights_and_base_ranking(self) -> None:
        from _scoring_readiness import validate_scoring_readiness
        preferences = """<!-- research-purchase:section=value-functions -->
| Criterion | Direction | Worst | Acceptable | Good | Best | Decision |
|---|---|---:|---:|---:|---:|---|
| packed weight | lower | 20 | 15 | 10 | 7 | D-020 |
<!-- research-purchase:section=weighting-result -->
| Criteria version | Weight matrix ID | Method | Decision | Status |
|---|---|---|---|---|
| C-2 | W-2 | AHP | D-021 | approved |
"""
        shortlist = """<!-- research-purchase:section=ranking-history -->
| Run ID | Role | Criteria version | Weight matrix ID | Trigger decision ID | Changed | Location | Change |
|---|---|---|---|---|---|---|---|
| RUN-1 | base | C-2 | W-2 | D-021 | initial | score.json | base |
"""
        decisions = "### D-020 — value functions\n### D-021 — weights"
        report = validate_scoring_readiness(preferences, shortlist, decisions, "standard")
        self.assertTrue(report["valid"], report["issues"])

    def test_quick_scoring_skip_requires_explicit_user_decision(self) -> None:
        from _scoring_readiness import validate_scoring_readiness
        preferences = """<!-- research-purchase:section=scoring-skip -->
| Decision | Reason | Profile comparison location | Status |
|---|---|---|---|
| H-044 | scoring adds no value | profiles | proposed |
"""
        report = validate_scoring_readiness(preferences, "", "", "quick")
        self.assertIn("scoring-skip-not-user-approved", report["issues"])

    def test_closed_phase_rejects_english_template_filename_for_ukrainian_project(self) -> None:
        from _phase_contract import validate_phase_artifacts
        from _project_manifest import load_manifest
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            for document_id, filename in (
                ("user-state", "00 — State and next step.md"),
                ("user-intake", "10 — Initial needs and criteria.md"),
            ):
                (project / filename).write_text(
                    f"<!-- research-purchase:id={document_id} -->\n# Localized text\n"
                )
            files = {path.relative_to(project).as_posix(): path.read_text() for path in project.rglob("*.md")}
            report = validate_phase_artifacts(files, load_manifest(), "E0 intake")
            self.assertIn("phase-user-filename-not-localized", report["issues"])

    def test_closed_phase_rejects_untouched_buyer_note_even_after_rename(self) -> None:
        from _phase_contract import validate_phase_artifacts
        from _project_manifest import load_manifest
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            (project / "00 — Stan.md").write_text(
                "<!-- research-purchase:id=user-state -->\n# Localized state\n\nNeeds collected.\n"
            )
            template = Path(__file__).resolve().parent.parent / "assets" / "project-templates" / "user" / "10 — Initial needs and criteria.md"
            (project / "10 — Pochatkovi potreby.md").write_text(
                template.read_text().replace("{{PROJECT_NAME}}", "Pilot")
            )
            files = {path.relative_to(project).as_posix(): path.read_text() for path in project.rglob("*.md")}
            report = validate_phase_artifacts(files, load_manifest(), "E0 intake")
            self.assertIn("phase-user-note-untouched-template", report["issues"])

    def test_next_phase_requires_timely_user_state_update(self) -> None:
        from _phase_contract import validate_phase_artifacts
        from _project_manifest import load_manifest
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            close = run_script(
                "close_phase.py", "--path", str(project), "--phase", "E0",
                "--profile", "standard", "--agent-mode", "true-independent",
            )
            self.assertEqual(close.returncode, 0, close.stdout)
            (project / "20 — Ohliad rynku.md").write_text(
                "<!-- research-purchase:id=user-market-overview -->\n# Localized market view\n\nBrands enumerated.\n"
            )
            for document_id in ("coverage-a", "coverage-b", "inventory"):
                note = managed_note(project, document_id)
                note.write_text(note.read_text() + "\nE1 material result.\n")
            files = {path.relative_to(project).as_posix(): path.read_text() for path in project.rglob("*.md")}
            report = validate_phase_artifacts(files, load_manifest(), "E1 brand enumeration")
            self.assertIn("phase-owned-document-not-updated", report["issues"])
            self.assertIn("user-state", report["details"]["unchanged_document_ids"])

    def test_reused_inventory_is_covered_by_the_phase_gate_not_by_freshness(self) -> None:
        """Replaces test_reused_inventory_must_change_between_e1_and_e2.

        E1 and E2 own different sections of the inventory, so an inventory that
        is byte-identical between them is not by itself evidence of missing
        work -- one sanctioned merge legitimately fills both layers.  What
        still refuses an unfilled inventory is the phase gate, and this test
        asserts both halves so the freshness change cannot quietly remove the
        protection the old test was really guarding.
        """
        from _phase_contract import (
            document_digest, validate_phase_artifacts, validate_phase_gate,
        )
        from _project_manifest import load_manifest
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            inventory = managed_note(project, "inventory")
            digest = document_digest(inventory.read_text())
            state = managed_note(project, "state")
            marker = "| Phase | Document ID | Digest |\n|---|---|---|"
            state.write_text(
                state.read_text().replace(
                    marker, marker + f"\n| E1 | inventory | {digest} |", 1
                )
            )
            files = {path.relative_to(project).as_posix(): path.read_text() for path in project.rglob("*.md")}
            report = validate_phase_artifacts(files, load_manifest(), "E2 model census and inventory")
            self.assertNotIn("inventory", report["details"]["unchanged_document_ids"])
            gate = validate_phase_gate(files, "standard", "true-independent", "brand-enumeration")
            self.assertIn("brand-coverage-missing", gate["issues"])

if __name__ == "__main__":
    unittest.main()
