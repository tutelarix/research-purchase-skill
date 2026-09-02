#!/usr/bin/env python3
"""Acceptance rules for fix round R10 -- section B of the plan, the questionnaire.

Section B is about what the buyer is asked, in what order and in what words, so
most of it lives in `SKILL.md`, `references/workflow.md`, `references/scoring.md`
and the intake templates rather than in Python.  **The back-test cannot move and
does not**: nothing here changes what pilot 3 collected.

What is enforced, and where:

B1 the buyer never sees a machine identifier -- widened
   `MACHINE_STATUS_PATTERN` refuses hyphenated identifiers in every
   buyer-facing note, and the elicitation record reports a `Choices offered`
   cell that carried one;
B2 the depth cost table -- already built, verified here on real data;
B3 the orienting briefing -- shape checked at the intake gate;
B4 two budget numbers, asked after the briefing -- order checked positionally,
   the pair reported by name when a contract records neither;
B5 one scale with the blocker point marked -- `criterion-level-scale`, one
   record per criterion, with a second blocker above the point refused;
B6 the four names, shipped in `CRITERION_LEVELS`, `bonus` retired;
B7 a criterion is a product parameter -- instruction only, see the class below;
B8 multi-select -- already built, verified here on real data;
B9 order -- `close_phase.py` refuses an out-of-order close and the E1 gate
   refuses to enumerate while E0 is open.

Where an item rests on instruction alone, the test says so in its own name
rather than asserting something weaker and calling it coverage.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _coverage_rules import parse_markdown_table_after_marker
from _phase_contract import phase_closure_status, validate_phase_gate
from _pipeline_acceptance import (
    REAL_PROJECT_ENV, SCRIPTS, brand_gate_over, intake_gate_over, notes_with,
    pipeline_measurement, project_notes, real_project_path, write_notes,
)
from _process_contract import (
    CRITERION_LEVELS, CRITERION_LEVEL_NAMES, CRITERION_LEVEL_OF_STRENGTH,
    MACHINE_CHOICE_TOKENS, RETIRED_CRITERION_STRENGTHS, validate_intake_review,
)
from validate_project import MACHINE_STATUS_PATTERN


SKILL = SCRIPTS.parent

#: The one decision the level-scale fixtures cite.
LOG = "### D-001\nthe buyer chose the line below which we do not go\n"


def documents(notes: dict[str, str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for text in notes.values():
        marker = re.search(r"research-purchase:id=([a-z0-9-]+)", text)
        if marker:
            found[marker.group(1)] = text
    return found


class TheBuyerNeverSeesAMachineIdentifier(unittest.TestCase):
    """B1, on the record of what was actually offered."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.documents = documents(project_notes(real_project_path()))

    def test_the_elicitation_record_names_every_question_that_showed_one(self) -> None:
        report = validate_intake_review(
            self.documents["decision-contract"], self.documents.get("state", ""),
            self.documents.get("decision-log", ""), "single-pass", "standard",
        )
        named = [
            warning for warning in report["warnings"]
            if warning.startswith("criterion-choices-offered-machine-tokens:")
        ]
        self.assertEqual(len(named), 1)
        criteria = named[0].split(":", 1)[1].split(",")
        # Every live criterion on the third pilot was offered `hard; soft;
        # bonus; not-considered` -- the question localised, its answers not.
        self.assertEqual(len(criteria), 11)
        self.assertEqual(
            report["details"]["criterion_choices_offered_machine_tokens"], criteria
        )

    def test_the_measurement_watches_what_this_check_refuses(self) -> None:
        """R11-F5, and the R9 lesson applied to the check that prompted it.

        R10 pointed this measurement at the list of criteria the gate *names* --
        a report, which is the exact shape the lesson written after R9 warns
        about.  The letter of that rule did not bind, because until F5 this
        check had no refusal at all; shipping a check with no refusal is itself
        what the lesson was about.  F5 gave it one, so the measurement now names
        it.
        """
        notes = project_notes(real_project_path())
        pipeline_measurement(
            "the options a question offered are the four this package ships",
            entry_point="validate_project.py --gate intake-review",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(
                notes_with(
                    notes,
                    {
                        "| hard; soft; bonus; not-considered | soft | ranks-only | D-003 |":
                            "| yes; no; maybe; whatever | soft | ranks-only | D-003 |",
                    },
                )
            ),
            mutation=(
                "one question's options replaced by four arbitrary words. It is "
                "the state B1's relaxation opened and F5 closed: not a machine "
                "identifier, so the older warning stays silent, and not the four "
                "names this package ships for the project's language either"
            ),
            rows_seen=("gate_details", "criterion_strength_rows"),
            rows_fired_on=(
                "gate_details", "criterion_choices_offered_off_vocabulary",
            ),
        )

    def test_the_pattern_refuses_the_identifiers_and_spares_ordinary_words(self) -> None:
        for token in ("true-independent", "single-pass", "not-considered", "residual-bonus"):
            with self.subTest(token=token):
                self.assertTrue(MACHINE_STATUS_PATTERN.search(f"we chose {token} here"))
        # `quick`, `hard` and `soft` are ordinary words in a buyer's sentence and
        # refusing them would refuse prose.
        for word in ("quick", "hard", "soft", "full", "standard"):
            with self.subTest(word=word):
                self.assertIsNone(MACHINE_STATUS_PATTERN.search(f"a {word} answer"))


class TheDepthQuestionCarriesItsCost(unittest.TestCase):
    """B2 -- already built. Verified rather than rebuilt."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.documents = documents(project_notes(real_project_path()))

    def test_the_three_rows_carry_their_numbers_on_real_data(self) -> None:
        rows = parse_markdown_table_after_marker(
            self.documents["decision-contract"], "research-depth-plan"
        )
        self.assertEqual([row[0] for row in rows], ["quick", "standard", "full"])
        # Interview groups / enumeration surfaces / brands to triage, per level.
        self.assertEqual(
            [(row[2], row[3], row[4]) for row in rows],
            [("3", "3", "10"), ("5", "5", "30"), ("8", "8", "60")],
        )
        selected = [row for row in rows if row[1] == "yes"]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0][0], "standard")
        self.assertEqual(selected[0][6], "D-001")

    def test_a_row_without_its_cost_is_refused(self) -> None:
        contract = self.documents["decision-contract"].replace(
            "| standard | yes | 5 | 5 | 30 |", "| standard | yes |  |  |  |", 1
        )
        report = validate_intake_review(
            contract, self.documents.get("state", ""),
            self.documents.get("decision-log", ""), "single-pass", "standard",
        )
        self.assertIn("intake-depth-cost-invalid", report["issues"])


class TheBriefingComesBeforeTheMoney(unittest.TestCase):
    """B3 and B4."""

    HEADER = "<!-- research-purchase:section=orienting-briefing -->\n"
    BUDGET = "<!-- research-purchase:section=budget-question -->\n"

    def briefing(self, axes: int, words: int) -> str:
        body = "".join(
            f"### Axis {index}\n\n{'word ' * words}\n\n" for index in range(1, axes + 1)
        )
        return self.HEADER + body + self.BUDGET + "- Comfortable limit:\n"

    def report(self, intake: str) -> dict[str, Any]:
        return validate_intake_review("", "", "", "single-pass", None, intake)

    def test_a_paragraph_per_axis_is_the_shape_that_passes(self) -> None:
        report = self.report(self.briefing(6, 50))
        for issue in (
            "orienting-briefing-too-few-axes",
            "orienting-briefing-axis-not-a-paragraph",
            "budget-asked-before-briefing",
        ):
            self.assertNotIn(issue, report["issues"])
        self.assertEqual(report["details"]["briefing_axes"], 6)

    def test_a_list_of_axis_names_is_not_a_briefing(self) -> None:
        # The short version the owner asked to replace, wearing the new marker.
        report = self.report(self.briefing(6, 5))
        self.assertIn("orienting-briefing-axis-not-a-paragraph", report["issues"])

    def test_four_axes_are_not_the_five_to_seven_the_plan_asks_for(self) -> None:
        self.assertIn(
            "orienting-briefing-too-few-axes", self.report(self.briefing(4, 50))["issues"]
        )

    def test_money_asked_before_the_briefing_is_refused(self) -> None:
        intake = self.BUDGET + "- Comfortable limit:\n" + self.HEADER + "".join(
            f"### Axis {index}\n\n{'word ' * 50}\n\n" for index in range(1, 7)
        )
        self.assertIn("budget-asked-before-briefing", self.report(intake)["issues"])

    def test_a_contract_recording_neither_bound_is_named(self) -> None:
        report = validate_intake_review("", "", "", "single-pass")
        named = [
            warning for warning in report["warnings"]
            if warning.startswith("budget-bounds-not-recorded:")
        ]
        self.assertEqual(named, ["budget-bounds-not-recorded:Comfortable ceiling,Absolute maximum"])
        both = validate_intake_review(
            "- Comfortable ceiling — above this it hurts: 45000\n"
            "- Absolute maximum — above this we do not look: 60000\n",
            "", "", "single-pass",
        )
        self.assertEqual(
            [w for w in both["warnings"] if w.startswith("budget-bounds")], []
        )


class OneScaleWithTheBlockerPointMarked(unittest.TestCase):
    """B5 and B6.  One record, not two."""

    def test_the_four_names_are_the_owners_words_and_bonus_is_gone(self) -> None:
        self.assertEqual(
            list(CRITERION_LEVELS),
            ["blocker", "hard-limit", "soft-limit", "not-important"],
        )
        # Verbatim, unglossed: no parentheses, no explanation beside the name.
        for _level, (name, _strength, _consequence) in CRITERION_LEVELS.items():
            with self.subTest(name=name):
                self.assertNotIn("(", name)
        self.assertEqual(CRITERION_LEVELS["blocker"][2], "removes-before-ranking")
        # Everything above the blocker ranks and never removes -- but the two
        # levels above it do not do the same thing, and R10 recorded that they
        # did. C4-1: a hard limit scores zero below the buyer's line and keeps
        # the model; a soft limit only ranks. Both still carry the legacy
        # strength `soft`, because neither removes anything.
        for level in ("hard-limit", "soft-limit"):
            with self.subTest(level=level):
                self.assertEqual(CRITERION_LEVELS[level][1], "soft")
                self.assertNotIn("removes", CRITERION_LEVELS[level][2])
        self.assertEqual(CRITERION_LEVELS["soft-limit"][2], "ranks-only")
        self.assertEqual(
            CRITERION_LEVELS["hard-limit"][2], "scores-zero-below-your-line"
        )
        self.assertNotIn("bonus", CRITERION_LEVELS)
        self.assertEqual(CRITERION_LEVEL_OF_STRENGTH["bonus"], "soft-limit")
        self.assertIn("bonus", RETIRED_CRITERION_STRENGTHS)

    def test_the_retired_strength_is_named_on_the_real_project(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        found = documents(project_notes(real_project_path()))
        report = validate_intake_review(
            found["decision-contract"], found.get("state", ""),
            found.get("decision-log", ""), "single-pass", "standard",
        )
        self.assertIn("criterion-strength-retired-bonus:H-007", report["warnings"])
        self.assertIn("criterion-level-scale-absent", report["warnings"])

    def scale(self, blocker: str, strength: str = "hard") -> str:
        return (
            "<!-- research-purchase:section=criterion-strength-elicitation -->\n"
            "| Round | Criterion ID | Raised by | Neutral question | Choices offered "
            "| Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n"
            "|---|---|---|---|---|---|---|---|---|\n"
            f"| 1 | H-001 | user | below which level do we not go | blocker; hard limit; "
            f"soft limit; not important | {strength} | "
            f"{'removes-before-ranking' if strength == 'hard' else 'ranks-only'} "
            f"| D-001 | not-required |\n"
            "\n<!-- research-purchase:section=criterion-level-scale -->\n"
            "| Criterion ID | Levels weakest to strongest | Blocker level | Decision ID |\n"
            "|---|---|---|---|\n"
            f"| H-001 | dew and drizzle · ordinary summer rain · heavy thunderstorm "
            f"· multi-day storm | {blocker} | D-001 |\n"
        )

    def test_the_marked_point_is_the_blocker_and_the_rest_rank(self) -> None:
        report = validate_intake_review(self.scale("ordinary summer rain"), "", LOG, "single-pass")
        for issue in (
            "criterion-blocker-level-not-on-scale",
            "criterion-blocker-level-strength-mismatch",
            "criterion-level-scale-row-invalid",
        ):
            self.assertNotIn(issue, report["issues"])
        self.assertEqual(report["details"]["criterion_level_rows"], 1)

    def test_a_point_that_is_not_on_the_scale_is_refused(self) -> None:
        report = validate_intake_review(self.scale("hurricane"), "", LOG, "single-pass")
        self.assertIn("criterion-blocker-level-not-on-scale", report["issues"])

    def test_two_records_disagreeing_is_the_shape_this_item_removes(self) -> None:
        report = validate_intake_review(
            self.scale("ordinary summer rain", strength="soft"), "", LOG, "single-pass"
        )
        self.assertIn("criterion-blocker-level-strength-mismatch", report["issues"])


class TheSectionsOwnRepairs(unittest.TestCase):
    """R11: the six ways section B was not finished, each with its own reader."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.documents = documents(project_notes(real_project_path()))

    def contract_with(self, elicitation: str, scale: str = "") -> str:
        return (
            "<!-- research-purchase:section=criterion-strength-elicitation -->\n"
            "| Round | Criterion ID | Raised by | Neutral question | Choices offered "
            "| Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n"
            "|---|---|---|---|---|---|---|---|---|\n" + elicitation +
            "\n<!-- research-purchase:section=criterion-level-scale -->\n"
            "| Criterion ID | Levels weakest to strongest | Blocker level | Decision ID |\n"
            "|---|---|---|---|\n" + scale
        )

    BLOCKER_ROW = (
        "| 1 | H-001 | user | below which level do we not go | blocker; hard limit; "
        "soft limit; not important | hard | removes-before-ranking | D-001 | not-required |\n"
    )

    def test_f1_a_blocker_with_no_scale_is_refused_even_with_the_table_present(
        self,
    ) -> None:
        """The template ships the marker with an empty table.

        R10's warning fired only on a missing marker, so on every project made
        from that template the scale said nothing at all -- while a blocker is
        the only thing that removes models before the buyer sees them.
        """
        empty = validate_intake_review(self.contract_with(self.BLOCKER_ROW), "", LOG, "single-pass")
        self.assertIn("criterion-blocker-without-level-scale", empty["issues"])
        self.assertEqual(
            empty["details"]["criterion_blockers_without_scale"], ["H-001"]
        )
        covered = validate_intake_review(
            self.contract_with(
                self.BLOCKER_ROW,
                "| H-001 | dew · ordinary summer rain · heavy thunderstorm "
                "| ordinary summer rain | D-001 |\n",
            ),
            "", LOG, "single-pass",
        )
        self.assertNotIn("criterion-blocker-without-level-scale", covered["issues"])

    def test_f1_a_blocker_is_refused_when_the_marker_is_missing_too(self) -> None:
        no_marker = (
            "<!-- research-purchase:section=criterion-strength-elicitation -->\n"
            "| Round | Criterion ID | Raised by | Neutral question | Choices offered "
            "| Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n"
            "|---|---|---|---|---|---|---|---|---|\n" + self.BLOCKER_ROW
        )
        report = validate_intake_review(no_marker, "", LOG, "single-pass")
        # The old contract is still only warned about for the missing section...
        self.assertIn("criterion-level-scale-absent", report["warnings"])
        # ...and still refused for the blocker standing on nothing.
        self.assertIn("criterion-blocker-without-level-scale", report["issues"])

    def test_f2_one_bound_of_two_is_the_state_that_loses_models(self) -> None:
        one_only = validate_intake_review(
            "- Comfortable ceiling — above this it hurts: 45000\n", "", "", "single-pass"
        )
        self.assertIn(
            "budget-bound-recorded-alone:Absolute maximum", one_only["issues"]
        )
        neither = validate_intake_review("", "", "", "single-pass")
        # Neither recorded stays a warning: that is a contract older than the
        # rule, and refusing it would break every project already sealed.
        self.assertNotIn(
            "budget-bound-recorded-alone", " ".join(neither["issues"])
        )
        self.assertIn(
            "budget-bounds-not-recorded:Comfortable ceiling,Absolute maximum",
            neither["warnings"],
        )
        both = validate_intake_review(
            "- Comfortable ceiling — above this it hurts: 45000\n"
            "- Absolute maximum — above this we do not look: 60000\n",
            "", "", "single-pass",
        )
        self.assertEqual(
            [item for item in both["issues"] if item.startswith("budget-")], []
        )

    def test_f3_the_new_section_does_not_break_a_seal_written_before_it(self) -> None:
        from _phase_contract import OPTIONAL_PHASE_SECTIONS, PHASES, phase_artifact_digest

        self.assertIn("criterion-level-scale", OPTIONAL_PHASE_SECTIONS)
        stage, _gate, ids = PHASES[0]
        # A contract with no such section contributes nothing to the digest, so
        # adding the section to E0's ownership cannot re-stamp a closed phase.
        without = phase_artifact_digest(self.documents, ids, stage=stage)
        with_marker = dict(self.documents)
        with_marker["decision-contract"] += (
            "\n<!-- research-purchase:section=criterion-level-scale -->\n"
        )
        self.assertNotEqual(
            without, phase_artifact_digest(with_marker, ids, stage=stage)
        )

    def test_f4_a_residual_bonus_requirement_accepts_the_surviving_strength(self) -> None:
        from _process_contract import REQUIREMENT_TYPES

        allowed, _issue = REQUIREMENT_TYPES["residual-bonus"]
        # `bonus` is retired by B6, so a type that accepted only `bonus` left an
        # agent following the new template with a refusal it could not resolve.
        self.assertIn("soft", allowed)
        self.assertIn("bonus", allowed)

    def test_f5_four_arbitrary_words_are_not_four_options(self) -> None:
        contract = self.documents["decision-contract"].replace(
            "| hard; soft; bonus; not-considered | soft | ranks-only | D-003 |",
            "| yes; no; maybe; whatever | soft | ranks-only | D-003 |", 1,
        )
        report = validate_intake_review(
            contract, self.documents["state"], self.documents["decision-log"],
            "single-pass", "standard",
        )
        named = [
            item for item in report["issues"]
            if item.startswith("criterion-choices-offered-off-vocabulary:")
        ]
        self.assertEqual(named, ["criterion-choices-offered-off-vocabulary:H-001"])
        # The project's language decides which four names are required, and the
        # shipped Ukrainian wording is the owner's own.
        self.assertEqual(
            report["details"]["criterion_level_names"],
            list(CRITERION_LEVEL_NAMES["uk"]),
        )

    def test_f5_the_shipped_names_pass_and_machine_tokens_stay_a_warning(self) -> None:
        names = "; ".join(CRITERION_LEVEL_NAMES["uk"])
        contract = self.documents["decision-contract"].replace(
            "| hard; soft; bonus; not-considered | soft | ranks-only | D-003 |",
            f"| {names} | soft | ranks-only | D-003 |", 1,
        )
        report = validate_intake_review(
            contract, self.documents["state"], self.documents["decision-log"],
            "single-pass", "standard",
        )
        self.assertEqual(
            [i for i in report["issues"] if i.startswith("criterion-choices")], []
        )
        # The remaining rows still carry machine tokens and are still named.
        self.assertTrue(
            any(
                w.startswith("criterion-choices-offered-machine-tokens:")
                for w in report["warnings"]
            )
        )

    def test_f6_the_three_shipped_files_describe_one_budget_shape(self) -> None:
        for name in ("SKILL.md", "references/workflow.md"):
            with self.subTest(name=name):
                text = (SKILL / name).read_text(encoding="utf-8")
                self.assertNotIn("optional absolute maximum", text)
        workflow = (SKILL / "references/workflow.md").read_text(encoding="utf-8")
        self.assertIn("neither optional", workflow)
        template = (
            SKILL / "assets" / "project-templates" / "01 — Decision contract.md"
        ).read_text(encoding="utf-8")
        self.assertIn("Absolute maximum", template)
        self.assertNotIn("Budget target:", template)


class MultiSelectStaysAPattern(unittest.TestCase):
    """B8 -- already built. Verified rather than rebuilt."""

    def test_the_forgotten_needs_menu_carried_thirteen_answers_on_real_data(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        found = documents(project_notes(real_project_path()))
        rows = parse_markdown_table_after_marker(
            found["decision-contract"], "forgotten-criteria-menu"
        )
        self.assertEqual(len(rows), 13)
        treatments = {row[1] for row in rows}
        self.assertTrue(
            treatments <= {"include", "exclude", "later-viewing", "not-applicable"}
        )
        # More than one treatment actually used: a menu answered with one value
        # for every row is a single-select wearing a menu's clothes.
        self.assertGreater(len(treatments), 1)
        # Every row carries the buyer's own decision.
        for row in rows:
            with self.subTest(row=row[0]):
                self.assertRegex(row[3], r"D-\d{3,}")


class TheOrderIsEnforcedAtBothEnds(unittest.TestCase):
    """B9, the item the coordinator called a failure of his own as well."""

    def test_enumeration_is_refused_while_intake_is_open(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        found = documents(notes)
        # The third pilot closed E0 before E1, so the gate is quiet on it.
        self.assertEqual(phase_closure_status(found["state"])["E0 intake"], "closed")
        report = validate_phase_gate(found, "standard", "single-pass", "brand-enumeration")
        self.assertNotIn("intake-not-closed-before-enumeration", report["issues"])
        self.assertEqual(report["details"]["intake_phase_status"], "closed")
        # Reopen the intake and enumeration stops being allowed.
        reopened = dict(found)
        reopened["state"] = found["state"].replace(
            "| E0 intake | closed |", "| E0 intake | open |", 1
        )
        blocked = validate_phase_gate(reopened, "standard", "single-pass", "brand-enumeration")
        self.assertIn("intake-not-closed-before-enumeration", blocked["issues"])

    def test_the_refusal_is_what_this_check_is_measured_by(self) -> None:
        """R9's lesson applied: the count named is the count of refusals."""
        notes = project_notes(real_project_path())
        state_name = next(
            name for name, text in notes.items() if "research-purchase:id=state" in text
        )
        pipeline_measurement(
            "enumeration is refused while the intake is open",
            entry_point="validate_project.py --gate brand-enumeration",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(
                {
                    **notes,
                    state_name: notes[state_name].replace(
                        "| E0 intake | closed |", "| E0 intake | open |", 1
                    ),
                }
            ),
            mutation=(
                "the intake reopened, which is the state every project is in "
                "before the buyer has answered anything. Looking for models "
                "then is the order failure this rule exists for, and it is the "
                "one the coordinator made himself this week"
            ),
            rows_seen=("gate_details", "brands"),
            rows_fired_on=("gate_issues",),
        )

    def test_close_phase_refuses_a_phase_whose_predecessor_is_open(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = dict(project_notes(real_project_path()))
        state_name = next(
            name for name, text in notes.items() if "research-purchase:id=state" in text
        )
        notes[state_name] = notes[state_name].replace(
            "| E0 intake | closed |", "| E0 intake | open |", 1
        )
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "project"
            for name, text in notes.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, str(SCRIPTS / "close_phase.py"), "--path", str(root),
                    "--phase", "E2", "--profile", "standard", "--agent-mode", "single-pass",
                ],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["reason"], "earlier-phase-not-closed")
        self.assertIn("E0 intake", payload["earlier_phases_open"])


class WhatRestsOnInstructionAlone(unittest.TestCase):
    """B3's quality, B7 entirely, and the wording of every question.

    No validator reads a question the agent types into chat.  What the package
    can hold is the record the question leaves behind, and these three are the
    places where it holds nothing: whether the briefing's paragraphs teach, and
    whether a criterion was phrased in the maker's units or the buyer's body.
    They are asserted as text in the files the agent reads, and that is the
    whole of their enforcement -- said plainly rather than dressed as coverage.
    """

    def read(self, name: str) -> str:
        return (SKILL / name).read_text(encoding="utf-8")

    def test_the_skill_carries_the_order_rule_and_the_unknowns_block(self) -> None:
        skill = self.read("SKILL.md")
        self.assertIn("Ask, never assume", skill)
        for unknown in ("budget", "new or used", "running costs", "use scenario"):
            with self.subTest(unknown=unknown):
                self.assertIn(unknown, skill)
        self.assertIn("only then models", skill)
        self.assertIn("never sees a machine identifier", skill)

    def test_an_unnamed_product_is_asked_before_the_briefing(self) -> None:
        skill = self.read("SKILL.md")
        category_first = "If the product or category is not named, ask for it first."
        self.assertIn(category_first, skill)
        self.assertLess(
            skill.index(category_first),
            skill.index("give the orienting briefing"),
        )

    def test_the_product_parameter_rule_is_written_where_criteria_are_defined(self) -> None:
        scoring = self.read("references/scoring.md")
        self.assertIn("never in the buyer's body", scoring)
        self.assertIn("seat height", scoring)
        # And the skill repeats it where the criterion question is asked.
        self.assertIn("never the buyer's body", self.read("SKILL.md"))

    def test_the_briefing_shape_is_checked_and_its_quality_is_not(self) -> None:
        workflow = self.read("references/workflow.md")
        self.assertIn("orienting-briefing", workflow)
        self.assertIn("cannot judge whether the paragraphs teach", workflow)


def _written(notes: dict[str, str]) -> Path:
    """A mutated set of notes written out as a project directory."""
    return write_notes(notes, Path(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()
