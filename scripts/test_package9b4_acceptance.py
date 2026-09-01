#!/usr/bin/env python3
"""Acceptance invariants for human finalist cards and deep research in 9B.4."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_package9a_acceptance import json_output, managed_note, materialize_user_templates, run_script


SLOTS = (
    "best-fit", "advantages", "tradeoffs", "cost", "experience-character",
    "risks", "inspect", "switch-condition",
)


def init_project(root: Path, mode: str = "true-independent") -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py", "--path", str(project), "--user-language", "en",
        "--profile", "standard", "--agent-mode", mode,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    materialize_user_templates(project, "standard", mode)
    return project


def build_fixture(
    project: Path, *, mode: str = "true-independent", omit_slot: str | None = None,
    treatment: str = "narrative-only", criteria_after: int = 1,
    weight_after: int = 1, approval: str = "none", omit_written: bool = False,
    disclosure: str = "sequential routes were rederived, not isolated",
    independent: str = "true", extra_deltas: int = 0,
) -> None:
    technical = managed_note(project, "finalists")
    technical.write_text(
        "<!-- research-purchase:id=finalists -->\n"
        "<!-- research-purchase:audience=agent -->\n# Finalist research\n\n"
        "<!-- research-purchase:section=finalist-records -->\n"
        "| Model key | Exact identity | Role | Best fit | Advantages | Tradeoffs | Cost/TCO | Experience and character | Risks | Inspect | Primary condition | Switch condition |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|\n"
        "| model-a | Brand Model A current | finalist | daily use | strong | heavy | 1000 | calm and precise | service gap | fit | comfort matters | choose reserve if fit fails |\n\n"
        "<!-- research-purchase:section=experience-testimony -->\n"
        "| Model key | Topic | Text | Quote/paraphrase | Source type | URL/source | Checked date | Testimony label | Treatment | Criteria before | Criteria after | Weight before | Weight after | Approval ID |\n"
        "|---|---|---|---|---|---|---|---|---|---|---:|---:|---:|---:|---|\n"
        f"| model-a | character | stable at speed | paraphrase | long-term review | https://example.test/review | 2026-08-13 | reviewer-opinion | {treatment} | 1 | {criteria_after} | 1 | {weight_after} | {approval} |\n\n"
        "<!-- research-purchase:section=finalist-route-coverage -->\n"
        "| Model key | Route | Evidence type | Status | Reason | Checked date | Independent |\n"
        "|---|---|---|---|---|---|---|\n"
        f"| model-a | video | video | checked | exact generation reviewed | 2026-08-13 | {independent} |\n"
        + ("" if omit_written else f"| model-a | written | written | checked | owner reports reviewed | 2026-08-13 | {independent} |\n")
        + "\n<!-- research-purchase:section=route-mode-disclosure -->\n"
        + f"- Sequential limitation: {disclosure}\n"
        + "\n<!-- research-purchase:section=coordinator-deltas -->\n"
        + "| Model key | Topic | Source | Checked date | Scope |\n|---|---|---|---|---|\n"
        + "".join(
            f"| model-a | service | https://example.test/delta-{i} | 2026-08-13 | targeted |\n"
            for i in range(extra_deltas)
        ),
        encoding="utf-8",
    )
    user = managed_note(project, "user-finalists")
    lines = [
        "<!-- research-purchase:id=user-finalists -->",
        "# Finalists", "", "## Model A",
    ]
    for slot in SLOTS:
        if slot != omit_slot:
            lines.extend([f"<!-- research-purchase:finalist-card=model-a|{slot} -->", f"- {slot}: plain explanation"])
    lines.extend(["", "## How the conclusion was formed", "The options are close; evidence gaps remain visible."])
    user.write_text("\n".join(lines) + "\n", encoding="utf-8")


def gate(project: Path, mode: str) -> dict[str, object]:
    return json_output(run_script(
        "validate_project.py", str(project), "--profile", "standard",
        "--agent-mode", mode, "--gate", "finalist-research",
    ))


class ResearchPurchasePackage9B4Acceptance(unittest.TestCase):
    def test_user_finalist_note_contains_no_internal_ids_anywhere(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project)
            user = managed_note(project, "user-finalists")
            user.write_text(user.read_text() + "Explanation uses H-901.\n")
            self.assertFalse(gate(project, "true-independent")["structure_valid"])

    def test_every_finalist_has_plain_language_best_fit_tradeoff_cost_risk_and_switch_condition(self) -> None:
        for slot in SLOTS:
            with self.subTest(slot=slot), tempfile.TemporaryDirectory() as raw:
                project = init_project(Path(raw)); build_fixture(project, omit_slot=slot)
                self.assertIn("finalist-user-card-slot-missing", gate(project, "true-independent")["gate_issues"])

    def test_every_finalist_has_experience_and_character_even_when_no_score_criterion_exists(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project, omit_slot="experience-character")
            self.assertIn("finalist-user-card-slot-missing", gate(project, "true-independent")["gate_issues"])

    def test_emotional_testimony_defaults_to_narrative_only(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project, treatment="")
            self.assertIn("finalist-testimony-treatment-invalid", gate(project, "true-independent")["gate_issues"])

    def test_emotional_testimony_cannot_change_score_without_user_approved_version(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project, treatment="scoring-criterion")
            self.assertIn("finalist-testimony-scoring-not-approved", gate(project, "true-independent")["gate_issues"])

    def test_quote_or_paraphrase_has_source_type_url_date_and_testimony_label(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project)
            tech = managed_note(project, "finalists")
            tech.write_text(tech.read_text().replace("https://example.test/review", "", 1))
            self.assertIn("finalist-testimony-row-invalid", gate(project, "true-independent")["gate_issues"])

    def test_true_independent_finalist_has_video_and_written_route_records(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project, omit_written=True)
            self.assertIn("finalist-route-missing", gate(project, "true-independent")["gate_issues"])

    def test_sequential_mode_discloses_rederivation_limit(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw), "sequential-rederivation")
            build_fixture(project, mode="sequential-rederivation", disclosure="")
            self.assertIn("finalist-sequential-limit-undisclosed", gate(project, "sequential-rederivation")["gate_issues"])

    def test_single_pass_never_claims_independent_routes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw), "single-pass"); build_fixture(project, independent="true")
            self.assertIn("finalist-single-pass-independence-claim", gate(project, "single-pass")["gate_issues"])

    def test_coordinator_delta_is_bounded_and_not_a_third_broad_search(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_project(Path(raw)); build_fixture(project, extra_deltas=2)
            self.assertIn("finalist-coordinator-delta-unbounded", gate(project, "true-independent")["gate_issues"])


if __name__ == "__main__":
    unittest.main()
