#!/usr/bin/env python3
"""Focused invariants for C-028 fixes and process wave 9C."""

from __future__ import annotations

import tempfile
import unittest
import inspect
from pathlib import Path

import _project_manifest
import _process_contract
from _process_contract import validate_intake_review
from test_package9a_acceptance import create_project, inventory_gate, json_output, managed_note, run_script, valid_inventory, write_inventory
from test_package9b4_acceptance import build_fixture, init_project
from test_package9b3_acceptance import add_record, create_round, fill_user_round, gate as narrowing_gate, init_project as init_narrowing, round_notes
from test_package9b2_acceptance import category_gate, prepare_category_project
from validate_project import validate_files


SKILL = Path(__file__).resolve().parent.parent


def scoring_payload(fact: object, *, mode: str, op: str = "exists", boundary: object = True) -> dict[str, object]:
    return {
        "criteria": [{"id": "value", "weight": 1, "value_points": [[0, 0], [1, 100]]}],
        "fact_contract": [{"field": "service_record", "constraint_kind": "product", "price_condition": ""}],
        "hard_constraints": [{"id": "H-001", "field": "service_record", "op": op, "value": boundary, "mode": mode, "constraint_kind": "product"}],
        "options": [{"id": "model-a", "facts": {"service_record": fact}, "values": {"value": 1}}],
    }


class ResearchPurchasePackage9CAcceptance(unittest.TestCase):
    def test_selected_depth_must_match_artifact_profile(self) -> None:
        self.assertIn("profile", inspect.signature(validate_intake_review).parameters)
        contract = """<!-- research-purchase:section=research-depth-plan -->
| Depth | Selected | Groups | Surfaces | Brands | E2.1 | Decision ID |
|---|---|---|---|---|---|---|
| quick | no | 3 | 3 | 10 | triaged-relevant-brands | none |
| standard | yes | 5 | 5 | 30 | triaged-relevant-brands | D-001 |
| full | no | 8 | 8 | 60 | triaged-relevant-brands | none |
"""
        report = validate_intake_review(
            contract, "", "### D-001\nConfirmed", "single-pass", "quick"
        )
        self.assertIn("intake-depth-profile-mismatch", report["issues"])

    def test_product_names_with_r_prefix_remain_valid_user_prose(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project)
            note = managed_note(project, "user-finalists")
            note.write_text(note.read_text() + "BMW R-1250 GS and Yamaha R-25 remain visible.\n")
            files = {p.relative_to(project).as_posix(): p.read_text() for p in project.rglob("*.md")}
            report = validate_files(str(project), files, "standard", "true-independent", _project_manifest.load_manifest())
            self.assertTrue(report["valid"], report)

    def test_ambiguous_english_status_words_warn_but_do_not_invalidate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project)
            note = managed_note(project, "user-finalists")
            note.write_text(note.read_text() + "This generation was discontinued; reports are conflicting and anecdotal.\n")
            files = {p.relative_to(project).as_posix(): p.read_text() for p in project.rglob("*.md")}
            report = validate_files(str(project), files, "standard", "true-independent", _project_manifest.load_manifest())
            self.assertTrue(report["valid"], report)
            self.assertEqual({x["token"].lower() for x in report["user_language_token_warnings"]}, {"discontinued", "conflicting", "anecdotal"})

    def test_intake_contract_requires_quantified_depth_mode_menu_and_current_storage(self) -> None:
        contract = """<!-- research-purchase:section=research-depth-plan -->
| Depth | Selected | Groups | Surfaces | Brands | E2.1 | Decision ID |\n|---|---|---|---|---|---|---|\n| quick | no | 3 | 3 | 10 | triaged-relevant-brands | none |\n| standard | yes | 5 | 5 | 30 | triaged-relevant-brands | D-001 |\n| full | no | 8 | 8 | 60 | triaged-relevant-brands | none |\n
<!-- research-purchase:section=research-budget -->
| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |\n|---|---|---|---|---|---|\n| finalists | 7 | 12-17 | 84-119 | yes | D-001 |\n
<!-- research-purchase:section=forgotten-criteria-menu -->
| Family | Treatment | Wording | Decision |\n|---|---|---|---|\n""" + "".join(f"| item-{i} | later-viewing | discuss | D-001 |\n" for i in range(6)) + """
<!-- research-purchase:section=agent-mode-choice -->
| Mode | Owner | Independent | Decision |\n|---|---|---|---|\n| true-independent | cross-system-ai | true | D-001 |\n
<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |\n|---|---|---|---|---|---|---|---|\n| H-001 | packed weight under 6 kg | soft-threshold | product | single | 6 kg | carried on foot | D-001 |\n
<!-- research-purchase:section=coverage-contract -->
| Field | Value |\n|---|---|\n| Market | EU |\n| New / used scope | new |\n| Product class | family tent |\n| Model-year range | current |\n| Channel set | retail |\n| Price band | up to 1200 |\n| Hard product constraints | none |\n
<!-- research-purchase:section=criterion-strength-elicitation -->
| Round | Criterion ID | Raised by | Neutral question | Choices offered | Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n|---:|---|---|---|---|---|---|---|---|\n| 1 | H-001 | user | How should packed weight affect the choice? | hard; soft; bonus; not-considered | soft | ranks-only | D-001 | |\n"""
        state = """<!-- research-purchase:section=write-checkpoints -->
| Stage | Gate | Storage | Updated |\n|---|---|---|---|\n| E0 intake | closed | current | 2026-08-13 |\n"""
        report = validate_intake_review(contract, state, "### D-001\nConfirmed", "true-independent")
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["selected_depth"], "standard")

    def test_intake_delegates_checkpoint_validation_to_phase_contract(self) -> None:
        report = validate_intake_review("", "obsolete four-column checkpoint", "### D-001", "single-pass")
        self.assertNotIn("write-checkpoint-row-invalid", report["issues"])
        self.assertEqual(report["details"]["checkpoint_owner"], "phase-contract")

    def test_digest_covers_round_markers_above_round_id(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); note = round_notes(project)[0]
            fill_user_round(note)
            content = note.read_text()
            marker_lines = [line for line in content.splitlines() if "research-purchase:viewing-action=" in line or "research-purchase:user-observation=" in line or "research-purchase:observation-treatment=" in line]
            content = "\n".join(line for line in content.splitlines() if line not in marker_lines)
            content = content.replace("<!-- research-purchase:round=r01 -->", "\n".join(marker_lines + ["<!-- research-purchase:round=r01 -->"])) + "\n"
            note.write_text(content); add_record(project)
            note.write_text(note.read_text().replace("none-noticed", "new-observation"))
            self.assertIn("narrowing-round-digest-mismatch", narrowing_gate(project)["gate_issues"])

    def test_all_relevant_carries_forward_but_cannot_hide_later_subset(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); fill_user_round(round_notes(project)[0]); add_record(project)
            create_round(project); fill_user_round(round_notes(project)[1]); add_record(project, round_number=2)
            log = managed_note(project, "decision-log")
            text = log.read_text().replace("| recorded | all relevant |", "| recorded | touring,sport |", 1)
            log.write_text(text)
            self.assertNotIn("narrowing-profile-loss-without-decision", narrowing_gate(project)["gate_issues"])
            text = log.read_text().replace("| recorded | all relevant |", "| recorded | touring |", 1)
            log.write_text(text)
            self.assertIn("narrowing-profile-loss-without-decision", narrowing_gate(project)["gate_issues"])

    def test_reordered_decision_rows_do_not_disable_profile_loss_check(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); fill_user_round(round_notes(project)[0]); add_record(project)
            create_round(project); fill_user_round(round_notes(project)[1]); add_record(project, round_number=2)
            log = managed_note(project, "decision-log")
            lines = log.read_text().splitlines()
            indices = [i for i, line in enumerate(lines) if line.startswith("| 1 |") or line.startswith("| 2 |")]
            lines[indices[0]], lines[indices[1]] = lines[indices[1]], lines[indices[0]]
            for i, line in enumerate(lines):
                if line.startswith("| 1 |"):
                    lines[i] = line.replace("| recorded | all relevant |", "| recorded | sport,commuter |")
                elif line.startswith("| 2 |"):
                    lines[i] = line.replace("| recorded | all relevant |", "| recorded | sport |")
            log.write_text("\n".join(lines) + "\n")
            issues = narrowing_gate(project)["gate_issues"]
            self.assertIn("narrowing-round-record-order-invalid", issues)
            self.assertIn("narrowing-profile-loss-without-decision", issues)

    def test_header_lookup_accepts_added_candidate_column(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(Path(raw), field_count=10, models=["model-a"])
            inventory = managed_note(project, "inventory")
            content = inventory.read_text().replace("| Failed constraint IDs |", "| Owner | Failed constraint IDs |")
            content = content.replace("| target | | |", "| target | buyer | | |")
            inventory.write_text(content)
            report = json_output(category_gate(project))
            self.assertEqual(report["gate_details"]["target_candidates"], 1)
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw)); content = valid_inventory(["Honda"])
            content = content.replace("| Failed constraint IDs |", "| Owner | Failed constraint IDs |")
            content = content.replace("| target | discovered | | |", "| target | discovered | buyer | | |")
            write_inventory(project, content)
            report = json_output(inventory_gate(project))
            self.assertNotIn("candidate-row-width-unexpected", report["gate_issues"])
            self.assertEqual(report["gate_details"]["new_target_class_evidenced_candidate_count"], 0)

    def test_recognized_header_width_mismatch_fails_closed_in_both_gates(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_category_project(Path(raw), field_count=10, models=["model-a"])
            inventory = managed_note(project, "inventory")
            content = inventory.read_text().replace("| Research priority |", "| Owner | Research priority |")
            inventory.write_text(content)
            category = json_output(category_gate(project))
            self.assertIn("candidate-row-width-unexpected", category["gate_issues"])
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw)); content = valid_inventory(["Honda"])
            content = content.replace("| Research priority |", "| Owner | Research priority |")
            write_inventory(project, content)
            inventory = json_output(inventory_gate(project))
            self.assertIn("candidate-row-width-unexpected", inventory["gate_issues"])

    def test_all_relevant_to_enumerated_profiles_is_not_recorded_as_loss(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_narrowing(Path(raw)); fill_user_round(round_notes(project)[0]); add_record(project)
            create_round(project); fill_user_round(round_notes(project)[1]); add_record(
                project, round_number=2, lost_profiles="enumerated", loss_decision="D-001"
            )
            log = managed_note(project, "decision-log")
            lines = log.read_text().splitlines()
            lines = [
                line.replace("| recorded | all relevant | enumerated |", "| recorded | touring,sport,commuter | enumerated |")
                if line.startswith("| 2 |") else line
                for line in lines
            ]
            log.write_text("\n".join(lines) + "\n")
            self.assertNotIn("narrowing-profile-loss-without-decision", narrowing_gate(project)["gate_issues"])

    def test_process_review_enforces_ranking_offer_cost_and_reliability(self) -> None:
        validator = getattr(_process_contract, "validate_process_review", None)
        self.assertTrue(callable(validator), "validate_process_review is missing")
        valid = validator(
            shortlist="""<!-- research-purchase:section=ranking-history -->\n| Run | Role | CV | Matrix | Decision | Changed | Location | Impact |\n|---|---|---|---|---|---|---|---|\n| RUN-1 | base | 1 | WM-001 | D-001 | none | base.json | baseline |\n| RUN-2 | revised | 2 | WM-002 | D-002 | comfort | revised.json | rank changed |""",
            prices="""<!-- research-purchase:section=current-prices -->\n| Model/SKU | Offer ID | Delivered cost | Currency | Checked |\n|---|---|---|---|---|\n| model-a | OFFER-1 | unknown | UAH | 2026-08-13 |\n<!-- research-purchase:section=delivered-cost-gaps -->\n| Model | Known | Missing | Subtotal | Currency | Estimate | Impact | Checked |\n|---|---|---|---|---|---|---|---|\n| model-a | item | shipping | 100 | UAH | no | unresolved | 2026-08-13 |\n<!-- research-purchase:section=offer-lifecycle -->\n| ID | Model | Source | State | First | Last | Replaced | Revalidate |\n|---|---|---|---|---|---|---|---|\n| OFFER-1 | model-a | shop | active | 2026-08-12 | 2026-08-13 | none | before purchase |""",
            facts="""<!-- research-purchase:section=reliability-evidence -->\n| Model | Topic | Tier | Scope | Finding | Counter | Treatment | Approval | Checked |\n|---|---|---|---|---|---|---|---|---|\n| model-a | failures | recurring-failure-thread | exact generation | repeated issue | owner counter-report | narrative-only | none | 2026-08-13 |""",
            handoff="""<!-- research-purchase:section=route-handoff -->\n| Brief | Route | Lanes | Sources | IDs | Facts | Gaps | Gate | Next |\n|---|---|---|---|---|---|---|---|---|\n| v1 | cross-system-ai | catalog | source 2026-08-13 | model-a | checked | none | E2 | reconcile |""",
            decision_log="### D-001\nBase\n### D-002\nRevision",
            agent_mode="true-independent",
        )
        self.assertTrue(valid["valid"], valid)
        sold = valid | {}
        sold = validator(
            shortlist="", prices="""<!-- research-purchase:section=current-prices -->\n| Model/SKU | Offer ID | Delivered cost | Currency | Checked |\n|---|---|---|---|---|\n| model-a | OFFER-1 | 100 | UAH | 2026-08-13 |\n<!-- research-purchase:section=offer-lifecycle -->\n| I | M | S | State | F | L | R | V |\n|---|---|---|---|---|---|---|---|\n| OFFER-1 | model-a | shop | sold | 2026-08-12 | 2026-08-13 | none | none |""",
            facts="", handoff="", decision_log="", agent_mode="single-pass"
        )
        self.assertIn("current-price-offer-not-active", sold["issues"])

    def test_quick_multi_route_requires_state_handoff(self) -> None:
        validator = getattr(_process_contract, "validate_process_review", None)
        self.assertTrue(callable(validator), "validate_process_review is missing")
        report = validator(
            shortlist="", prices="", facts="", handoff="", decision_log="",
            agent_mode="sequential-rederivation",
        )
        self.assertIn("route-handoff-missing", report["issues"])

    def test_quick_process_review_reads_prices_from_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "quick-project"
            created = run_script(
                "init_project.py", "--path", str(project), "--name", "Quick",
                "--category", "test", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass",
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            shortlist = managed_note(project, "shortlist")
            shortlist.write_text(
                shortlist.read_text().replace(
                    "|---|---|---:|---|---|---|---|---|",
                    "|---|---|---:|---|---|---|---|---|\n"
                    "| RUN-1 | base | 1 | WM-001 | D-001 | none | base.json | baseline |",
                    1,
                )
            )
            inventory = managed_note(project, "inventory")
            inventory_content = inventory.read_text()
            inventory_content = inventory_content.replace(
                "|---|---|---|---:|---|---|---|---|---|",
                "|---|---|---|---:|---|---|---|---|---|\n"
                "| model-a | OFFER-1 | shop | 100 | UAH | 2026-08-13 | none | source | material |",
                1,
            )
            lifecycle_header = (
                "| Offer ID | Model/SKU | Seller/source | State: active / sold / withdrawn / expired / unknown | "
                "First seen | Last checked | Supersedes / replaced by | Revalidate when |\n"
                "|---|---|---|---|---|---|---|---|"
            )
            lifecycle_row = "| OFFER-1 | model-a | shop | sold | 2026-08-12 | 2026-08-13 | none | none |"
            inventory_content = inventory_content.replace(
                lifecycle_header, lifecycle_header + "\n" + lifecycle_row, 1
            )
            inventory.write_text(inventory_content)
            report = json_output(run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "process-review",
            ))
            self.assertIn("current-price-offer-not-active", report["gate_issues"])

    def test_process_review_requires_current_prices_section(self) -> None:
        report = _process_contract.validate_process_review(
            shortlist="""<!-- research-purchase:section=ranking-history -->
| Run | Role | CV | Matrix | Decision | Changed | Location | Impact |
|---|---|---|---|---|---|---|---|
| RUN-1 | base | 1 | WM-001 | D-001 | none | base.json | baseline |""",
            prices="""<!-- research-purchase:section=offer-lifecycle -->
| ID | Model | Source | State | First | Last | Replaced | Revalidate |
|---|---|---|---|---|---|---|---|
| OFFER-1 | model-a | shop | active | 2026-08-12 | 2026-08-13 | none | none |""",
            facts="", handoff="", decision_log="### D-001\nBase", agent_mode="single-pass",
        )
        self.assertIn("current-prices-missing", report["issues"])

    def test_record_only_unknown_is_visible_without_pending_eligibility(self) -> None:
        result = run_script("score_options.py", "-", stdin=scoring_payload(None, mode="record-only", op="==", boundary="documented"))
        report = json_output(result)
        self.assertEqual(result.returncode, 0, report)
        self.assertEqual(report["results"][0]["eligibility"], "eligible")
        absent = run_script("score_options.py", "-", stdin=scoring_payload(None, mode="enforce", boundary=False))
        absent_report = json_output(absent)
        self.assertEqual(absent_report["results"][0]["eligibility"], "eligible")
        self.assertEqual(report["results"][0]["recorded_constraint_results"][0]["status"], "unknown")

    def test_exists_is_a_real_operator(self) -> None:
        result = run_script("score_options.py", "-", stdin=scoring_payload("documented", mode="enforce"))
        report = json_output(result)
        self.assertEqual(result.returncode, 0, report)
        self.assertEqual(report["results"][0]["eligibility"], "eligible")

    def test_9c_templates_have_handoff_ranking_cost_and_offer_lifecycle(self) -> None:
        expected = {
            "assets/project-templates/03 — Agent brief.md": "section=route-handoff",
            "assets/project-templates/21 — Prices and availability.md": "section=offer-lifecycle",
            "assets/project-templates/33 — Robustness and shortlist.md": "section=ranking-history",
            "references/evidence-and-coverage.md": "Reliability and sparse-measurement criteria",
        }
        for relative, text in expected.items():
            self.assertIn(text, (SKILL / relative).read_text())


if __name__ == "__main__":
    unittest.main()
