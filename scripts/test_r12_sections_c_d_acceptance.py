"""R12 -- sections C and D: what a score means, and what happens to the list.

The worst single failure of the third pilot sits across these two sections. A
list that looked like a ranking was not one, and the tent the buyer eventually
bought -- `Pinguin Campus 4 Duralu`, real place 14 -- had been replaced in it by
a lower-scoring model. Nothing in the package could say so, because nothing in
the package knew how the list had been assembled.

Two faults this round found before it built anything, both recorded here as
tests so they cannot come back:

* the E4 `process-review` gate ran the process review alone, while the phase
  walk's own `process-review` also ran scoring readiness. Every section-C rule
  would have been reachable only through the walk, which crashes on the third
  pilot's project. That is the R8-1 shape exactly.
* C1's break point and B5's blocker level are one number, and the two records
  key differently -- B5 by constraint id, the pilot's value-function table by
  the criterion's name in the buyer's language. Compared directly they match
  nothing, so the rule that they agree would have been dead code.

What is measured here and what is not is stated per test. Section D's gate is
`validate_project.py --gate narrowing-review`, which needs the project's own
narrowing-round note to be present; without it the gate crashes at the fault
this round was told to leave alone, and the D measurements skip and say so.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from _pipeline_acceptance import (
    REAL_PROJECT_ENV, SCRIPTS, notes_with, pipeline_measurement, project_notes,
    real_agent_workspace_path, real_project_path, write_notes,
)
from _choice_semantics import (
    CHANNEL_READINESS_STATES, CRITERION_MECHANISMS, LIST_ASSEMBLY_RULES,
    NARROWING_REQUEST_TYPES, SHAPES_NEEDING_BREAK_POINT, VALUE_FUNCTION_SHAPES,
    blocker_level_for, threshold_is_confirmed, validate_finalist_availability,
    validate_list_selection, validate_narrowing_requests, validate_rejection_log,
    validate_value_function_shapes,
)

SKILL = SCRIPTS.parent
TEMPLATES = SKILL / "assets" / "project-templates"


def _written(notes: dict[str, str]) -> Path:
    return write_notes(notes, Path(tempfile.mkdtemp()))


def documents(notes: dict[str, str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for text in notes.values():
        marker = re.search(r"research-purchase:id=([a-z0-9-]+)", text)
        if marker:
            found[marker.group(1)] = text
    return found


def _note_holding(notes: dict[str, str], token: str) -> str:
    return next(name for name, text in notes.items() if token in text)


def _table_bounds(lines: list[str], marker: str) -> tuple[int, int]:
    """First and one-past-last line index of the table under a section marker."""
    start = next(
        index for index, line in enumerate(lines)
        if f"research-purchase:section={marker}" in line
    )
    first = next(
        index for index in range(start + 1, len(lines))
        if lines[index].lstrip().startswith("|")
    )
    end = first
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    return first, end


def with_recorded_shape(text: str, shape: str, break_point: str) -> str:
    """The project's value functions, now carrying a shape and a break point.

    Written as a rewrite rather than a literal substitution because the pilot's
    criterion names are in the buyer's language and this file is English.
    """
    lines = text.splitlines()
    first, end = _table_bounds(lines, "value-functions")
    lines[first] = lines[first].rstrip() + " Shape | Break point |"
    lines[first + 1] = lines[first + 1].rstrip() + "---|---|"
    for index in range(first + 2, end):
        lines[index] = lines[index].rstrip() + f" {shape} | {break_point} |"
    return "\n".join(lines) + "\n"


def with_requirement_type(text: str, constraint_id: str, kind: str) -> str:
    """One requirement row retyped, leaving every other cell where it was."""
    lines = text.splitlines()
    first, end = _table_bounds(lines, "requirements")
    header = [cell.strip().lower() for cell in lines[first].strip().strip("|").split("|")]
    at = next(index for index, name in enumerate(header) if name.startswith("type"))
    for index in range(first + 2, end):
        cells = lines[index].strip().strip("|").split("|")
        if cells and cells[0].strip() == constraint_id:
            cells[at] = f" {kind} "
            lines[index] = "|" + "|".join(cells) + "|"
    return "\n".join(lines) + "\n"


def with_confirmed_threshold(text: str, constraint_id: str, decision: str) -> str:
    """The buyer came back after the census and named the number.

    Two edits, and both are what confirming a threshold actually means: the
    boundary stops saying the number is still to be chosen, and the Basis ID
    stops being the agent's hypothesis.
    """
    deferral = (
        "\u043f\u043e\u0440\u043e\u0433 \u0443 \u043c\u043c \u0431\u0443\u0434\u0435 "
        "\u043e\u0431\u0440\u0430\u043d\u043e \u043f\u0456\u0441\u043b\u044f "
        "\u043f\u0435\u0440\u0435\u043f\u0438\u0441\u0443"
    )
    text = text.replace(deferral, "3000 mm and above")
    lines = text.splitlines()
    first, end = _table_bounds(lines, "hard-constraint-boundaries")
    header = [cell.strip().lower() for cell in lines[first].strip().strip("|").split("|")]
    at = header.index("basis id")
    for index in range(first + 2, end):
        cells = lines[index].strip().strip("|").split("|")
        if cells and cells[0].strip() == constraint_id:
            cells[at] = f" {decision} "
            lines[index] = "|" + "|".join(cells) + "|"
    return "\n".join(lines) + "\n"


def with_final_list_marker(text: str) -> str:
    """The list the third pilot actually spent its deep research on, made readable.

    The five rows are the project's own. What R12 adds is the marker that lets a
    rule see them; before it, a list assembled by profile and a list assembled by
    score were the same bytes to every reader in this package.
    """
    return text.replace(
        "## Final list for deep research",
        "<!-- research-purchase:section=final-list -->\n## Final list for deep research",
        1,
    )


class TheProcessGateReachesWhatItValidates(unittest.TestCase):
    """The first fault this round found: section C had no runnable route.

    `validate_phase_gate`'s `process-review` ran the process review *and*
    scoring readiness; `validate_project.py --gate process-review` ran only the
    first. So every rule about what a score means answered a question nobody
    could ask, because the only path to the second was the phase walk, and the
    walk crashes on the third pilot's project before it arrives.
    """

    def test_both_routes_to_process_review_answer_the_same_question(self) -> None:
        source = (SCRIPTS / "validate_project.py").read_text(encoding="utf-8")
        self.assertIn("scoring_report = validate_scoring_readiness(", source)
        self.assertIn('"scoring_readiness": scoring_report["details"]', source)

    def test_the_gate_reports_section_c_over_the_real_project(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import process_gate_over

        report = process_gate_over(real_project_path())
        readiness = report["gate_details"]["scoring_readiness"]
        # Not an accident of the fixture: nine approved value functions, one
        # recorded threshold, and no rejection log at all.
        self.assertEqual(readiness["value_functions"], 9)
        self.assertEqual(readiness["thresholds_recorded"], 1)


class AValueFunctionHasAShapeAndItBelongsToTheBuyer(unittest.TestCase):
    """C1. Enforced by a reader for the shape and the break point.

    What the agent asks -- two curves in words, and only where the answer
    changes the order -- rests on instruction and is written in
    `references/scoring.md`. No validator can tell whether a question was asked
    well; it can tell that the answer was recorded and that it is one of four.
    """

    def test_the_four_shapes_are_shipped_and_only_linear_has_no_break_point(self) -> None:
        self.assertEqual(
            set(VALUE_FUNCTION_SHAPES),
            {"threshold-with-saturation", "linear", "stepped", "window"},
        )
        self.assertEqual(
            SHAPES_NEEDING_BREAK_POINT, set(VALUE_FUNCTION_SHAPES) - {"linear"}
        )

    def test_the_break_point_is_b5s_answer_and_not_a_second_question(self) -> None:
        preferences = (
            "<!-- research-purchase:section=value-functions -->\n"
            "| Criterion | Direction | Shape | Break point |\n"
            "|---|---|---|---|\n"
            "| H-002 - rain | more is better | threshold-with-saturation | 2000 mm |\n"
        )
        issues, _warnings, details = validate_value_function_shapes(
            preferences, {"H-002": "2000 mm"}
        )
        self.assertEqual(issues, [])
        self.assertEqual(details["value_function_shapes"], {"H-002 - rain": "threshold-with-saturation"})
        # The same table with a number the buyer never named for that criterion.
        issues, _warnings, _details = validate_value_function_shapes(
            preferences, {"H-002": "3000 mm"}
        )
        self.assertEqual(issues, ["value-function-break-point-not-the-blocker-level"])

    def test_the_two_records_are_joined_however_the_row_names_the_criterion(self) -> None:
        """The second fault this round found before it built anything.

        B5's scale is keyed by constraint id; the pilot's value functions are
        keyed by the criterion's name in the buyer's language. Compared column to
        column the rule matches nothing on the only real data we have.
        """
        levels = {"H-002": "2000 mm"}
        self.assertEqual(blocker_level_for("H-002", levels), "2000 mm")
        self.assertEqual(blocker_level_for("H-002 - rain resistance", levels), "2000 mm")
        # A name-only cell finds nothing, and that is the honest answer: we do
        # not know which criterion it is, so we do not assert that it disagrees.
        self.assertEqual(blocker_level_for("rain resistance", levels), "")

    def test_a_shape_that_is_not_one_of_the_four_is_refused_on_real_data(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        name = _note_holding(notes, "research-purchase:section=value-functions")
        mutated = dict(notes)
        mutated[name] = with_recorded_shape(notes[name], "steeper-at-the-bottom", "3000")
        pipeline_measurement(
            "a value function's shape is one of the four the buyer can be asked for",
            entry_point="validate_project.py --gate process-review",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(mutated),
            mutation=(
                "the nine approved value functions given a shape recorded in "
                "the agent's own words rather than chosen from the four the "
                "buyer can be shown. It is the state C1 creates and has to "
                "close in the same round: before this round the column did not "
                "exist, so the first thing that can go wrong with it is a shape "
                "nobody could have been asked for"
            ),
            rows_seen=("gate_details", "scoring_readiness", "value_functions"),
            rows_fired_on=("gate_issues",),
        )


class ThreeMechanismsAndNotOneWeightScale(unittest.TestCase):
    """C2. The vocabulary and the scoring mode are enforced; the wording of the
    question that produces them is B5's and was settled there."""

    def test_each_level_names_what_it_does_and_the_mode_that_does_it(self) -> None:
        self.assertEqual(
            {level: mode for level, (_effect, mode) in CRITERION_MECHANISMS.items()},
            {"blocker": "enforce", "hard-limit": "score-zero", "soft-limit": "rank-only"},
        )

    def test_c4_1_the_word_the_buyer_picks_describes_what_it_does(self) -> None:
        """C4-1: two shipped vocabularies contradicted each other on one word.

        The questionnaire recorded `hard limit` with the consequence
        `ranks-only` -- the soft limit's behaviour -- while `CRITERION_MECHANISMS`
        says a hard limit scores zero below the threshold and keeps the model. A
        buyer who picked the middle mechanism was told he had picked the weakest
        one. The two tables are tied together here so they cannot drift apart
        again.
        """
        from _process_contract import CONSEQUENCES_ALLOWED, CRITERION_LEVELS

        for level, (_name, strength, consequence) in CRITERION_LEVELS.items():
            with self.subTest(level=level):
                self.assertIn(consequence, CONSEQUENCES_ALLOWED[strength])
                mechanism = CRITERION_MECHANISMS.get(level)
                if mechanism is None:
                    # `not-important` scores nothing and has no mechanism.
                    self.assertEqual(strength, "not-considered")
                    continue
                effect, mode = mechanism
                # The three are distinguishable, and the word matches the mode.
                if mode == "enforce":
                    self.assertEqual(consequence, "removes-before-ranking")
                elif mode == "score-zero":
                    self.assertIn("zero", consequence)
                    self.assertIn("scores zero", effect)
                else:
                    self.assertEqual(consequence, "ranks-only")
        # And the two soft levels no longer say the same thing.
        self.assertNotEqual(
            CRITERION_LEVELS["hard-limit"][2], CRITERION_LEVELS["soft-limit"][2]
        )

    def test_the_scoring_engine_has_the_middle_mechanism(self) -> None:
        """`score-zero` is the one of the three that did not exist.

        `enforce` removed the model and `record-only` did nothing to it, so a
        criterion the buyer called a hard limit could only weigh a lot.
        """
        from score_options import CONSTRAINT_MODES, hard_status

        self.assertEqual(CONSTRAINT_MODES, {"enforce", "score-zero", "record-only"})
        constraint = {
            "id": "H-002", "field": "hh_mm", "op": ">=", "value": 3000,
            "mode": "score-zero", "criterion": "rain",
        }
        status, _notes, _unknown, failed, recorded = hard_status(
            {"id": "opt", "facts": {"hh_mm": 1500}}, [constraint]
        )
        # The model stays. That is the whole difference from a blocker.
        self.assertEqual(status, "eligible")
        self.assertEqual(failed, [])
        self.assertEqual(recorded[0]["status"], "not-matched")
        self.assertEqual(recorded[0]["mode"], "score-zero")
        self.assertEqual(recorded[0]["criterion"], "rain")

    def test_the_model_stays_in_the_table_and_loses_the_criterion(self) -> None:
        """The whole mechanism, through the script the agent runs.

        `Kelty Grand Mesa 4` has a 1200 mm floor. As a blocker it leaves the
        table and the buyer never compares it. As a hard limit it stays, scores
        nothing for rain, and he can see for himself what it costs.
        """
        import json
        import subprocess

        payload = {
            "fact_contract": [{"field": "hh_mm", "constraint_kind": "product"}],
            "hard_constraints": [
                {"id": "H-002", "field": "hh_mm", "op": ">=", "value": 3000,
                 "mode": "score-zero", "criterion": "rain"}
            ],
            "criteria": [
                {"id": "rain", "weight": 0.5, "value_points": [[0, 0], [5000, 100]]},
                {"id": "weight", "weight": 0.5, "value_points": [[12, 0], [3, 100]]},
            ],
            "options": [
                {"id": "kelty", "facts": {"hh_mm": 1200},
                 "values": {"rain": 1200, "weight": 3.4}},
                {"id": "tramp", "facts": {"hh_mm": 4000},
                 "values": {"rain": 4000, "weight": 6.0}},
            ],
        }
        result = subprocess.run(
            ["python3", str(SCRIPTS / "score_options.py"), "-"],
            input=json.dumps(payload), capture_output=True, text=True,
        )
        report = json.loads(result.stdout)
        by_id = {item["id"]: item for item in report["results"]}
        self.assertEqual(by_id["kelty"]["eligibility"], "eligible")
        self.assertEqual(
            by_id["kelty"]["criteria_scored_zero"],
            [{"criterion": "rain", "by_constraint": "H-002"}],
        )
        self.assertEqual(by_id["tramp"]["criteria_scored_zero"], [])
        # Rain contributes nothing and weight contributes everything it earned.
        self.assertAlmostEqual(by_id["kelty"]["score_mid"], 47.78, places=1)

    def test_a_hard_limit_without_a_criterion_to_zero_is_refused(self) -> None:
        from score_options import validate_constraints

        payload = {
            "fact_contract": [{"field": "hh_mm", "constraint_kind": "product"}],
            "hard_constraints": [
                {"id": "H-002", "field": "hh_mm", "op": ">=", "value": 3000,
                 "mode": "score-zero"}
            ],
        }
        with self.assertRaises(ValueError) as raised:
            validate_constraints(payload)
        self.assertIn("requires a criterion id to score zero", str(raised.exception))

    def test_an_unconfirmed_threshold_may_not_remove_models(self) -> None:
        """C3 rule 1, in the engine that does the removing.

        Not a softening of anything the buyer named -- rule 3 forbids that and
        this refuses to run rather than quietly demoting the rule. A number the
        agent proposed goes back to the buyer instead of acting.
        """
        from score_options import validate_constraints

        payload = {
            "fact_contract": [{"field": "hh_mm", "constraint_kind": "product"}],
            "hard_constraints": [
                {"id": "H-002", "field": "hh_mm", "op": ">=", "value": 3000,
                 "threshold_basis": "H-901",
                 "threshold_boundary": "to be chosen after the census"}
            ],
        }
        with self.assertRaises(ValueError) as raised:
            validate_constraints(payload)
        self.assertIn("may not remove models", str(raised.exception))
        # The buyer's own number runs exactly as before.
        payload["hard_constraints"][0]["threshold_basis"] = "D-019"
        payload["hard_constraints"][0]["threshold_boundary"] = "3000 mm and above"
        self.assertEqual(len(validate_constraints(payload)), 1)

    def test_a_removed_model_stays_readable_with_the_rule_that_removed_it(self) -> None:
        log = (
            "<!-- research-purchase:section=rejection-log -->\n"
            "| Model/SKU | Failed hard constraint | Evidence | Return condition |\n"
            "|---|---|---|---|\n"
            "| Kelty Grand Mesa 4 | H-002 | floor 1200 mm published | buyer lowers the floor |\n"
            "| Big Agnes Bunk House 4 | | did not fit | |\n"
        )
        issues, warnings, details = validate_rejection_log(log)
        self.assertEqual(warnings, [])
        self.assertEqual(
            issues, ["rejection-without-a-named-constraint:Big Agnes Bunk House 4"]
        )
        self.assertEqual(details["rejections_logged"], 2)

    def test_the_rejection_log_is_measured_through_the_gate(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        name = _note_holding(notes, "research-purchase:id=shortlist")
        header = (
            "<!-- research-purchase:section=rejection-log -->\n"
            "## Excluded\n\n"
            "| Model/SKU | Failed hard constraint | Evidence | Return condition |\n"
            "|---|---|---|---|\n"
        )
        silent = header + (
            "| Kelty Grand Mesa 4 | H-002 | floor 1200 mm published | buyer lowers the floor |\n"
            "| Big Agnes Bunk House 4 | | below the floor | |\n"
        )
        named = header + (
            "| Kelty Grand Mesa 4 | H-002 | floor 1200 mm published | buyer lowers the floor |\n"
            "| Big Agnes Bunk House 4 | H-002 | floor 1200 mm published | buyer lowers the floor |\n"
        )
        old = "## Excluded\n\n| Model/SKU | Failed hard constraint | Evidence | Return condition |\n|---|---|---|---|\n"
        self.assertIn(old, notes[name])
        pipeline_measurement(
            "a removed model names the rule that removed it",
            entry_point="validate_project.py --gate process-review",
            project=(
                "the third pilot's own notes with two rejections written into "
                "its empty Excluded table, because the pilot removed models and "
                "logged none of them"
            ),
            real_project=False,
            given=_written({**notes, name: notes[name].replace(old, silent, 1)}),
            mutated=_written({**notes, name: notes[name].replace(old, named, 1)}),
            mutation=(
                "the tent removed without a reason given the constraint that "
                "removed it. `Big Agnes Bunk House 4` is the 183 cm tent the "
                "buyer hunted all run; a log that cannot say which rule took it "
                "is a log he cannot argue with"
            ),
            rows_seen=("gate_details", "scoring_readiness", "rejections_logged"),
            rows_fired_on=(
                "gate_details", "scoring_readiness", "rejections_without_reason",
            ),
        )


class ANumberBecomesABlockerOnlyWhenTheBuyerConfirmsIt(unittest.TestCase):
    """C3 -- the sharpest item in either section, and it cost real tents.

    `Kelty Grand Mesa 4` (142 cm), `Kelty Late Start 4` (143 cm) and
    `Big Agnes Bunk House 4` (183 cm) were removed by a 3000 mm floor. The
    mechanism is not at fault: had the buyer named 3000, all three should have
    gone, `Bunk House` included. The defect is where the number came from --
    `H-901`, the agent's own hypothesis, recorded as deferred until the census
    and then simply acting.

    Rule 1 is enforced twice: in the engine, which refuses to remove models on
    an unconfirmed threshold, and in the gate, which names one that removes.
    Rule 2 -- show the class conventions before asking for the number -- is
    enforced as an order, the same shape as B4's rule about money. Rule 3 is a
    rule about what this package must never add: no auto-softening, no
    "compensated", and the test for it is that no such path exists. Rule 4 is
    enforced by the gate.
    """

    def test_a_deferred_boundary_is_not_a_threshold_whatever_its_basis_says(self) -> None:
        self.assertFalse(threshold_is_confirmed("H-901", "3000 mm"))
        self.assertFalse(
            threshold_is_confirmed("D-012", "to be chosen after the census")
        )
        self.assertTrue(threshold_is_confirmed("D-012", "3000 mm and above"))

    def test_the_pilots_own_threshold_is_named_as_unconfirmed(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import process_gate_over

        report = process_gate_over(real_project_path())
        self.assertIn(
            "hard-constraint-threshold-not-confirmed:H-002", report["gate_warnings"]
        )
        readiness = report["gate_details"]["scoring_readiness"]
        # The pilot's own words: the boundary defers its number to the census.
        self.assertEqual(readiness["thresholds_deferred"], ["H-002"])
        # R13-F1. R12 asserted this list was empty and called that honest,
        # because the check keyed on the declared type and the contract records
        # `H-002` as `soft-threshold`. The declared type is what the contract
        # says; the number is what acts, and the requirement boundary states
        # 3000. The gate now refuses the project on the fault that lost the
        # three tents.
        self.assertEqual(readiness["thresholds_enforced_unconfirmed"], ["H-002"])
        self.assertIn(
            "hard-constraint-unconfirmed-threshold-enforced:H-002",
            report["gate_issues"],
        )
        # And the impact table's own `480 | 480 | none` is contradicted by the
        # shortlist's own account of what cut the list.
        self.assertIn(
            "hard-constraint-impact-contradicts-the-narrowed-list:H-002:3000",
            report["gate_issues"],
        )
        self.assertIn("rejection-log-does-not-account-for:H-002", report["gate_issues"])

    def test_nothing_in_this_package_softens_a_blocker_after_the_fact(self) -> None:
        """Rule 3, as a rule about what may never be added.

        The agent's own earlier draft proposed turning a "compensated" blocker
        into a soft limit automatically. The owner caught it. This test is the
        record of that decision in the package itself.
        """
        # The shipped package, not this file: the phrase has to appear here in
        # order to be forbidden there.
        sources = [
            path for path in SCRIPTS.glob("*.py") if not path.name.startswith("test_")
        ]
        sources += list((SKILL / "references").glob("*.md"))
        sources += list(TEMPLATES.rglob("*.md"))
        sources.append(SKILL / "SKILL.md")
        for path in sources:
            text = path.read_text(encoding="utf-8").lower()
            with self.subTest(path=path.name):
                self.assertNotIn("compensated blocker", text)
                self.assertNotIn("auto-soften", text)

    def test_the_threshold_question_comes_after_the_briefing(self) -> None:
        """Rule 2, enforced as an order, and the template ships it in that order."""
        from _process_contract import BRIEFING_MARKER, THRESHOLD_MARKER

        template = (
            TEMPLATES / "user" / "10 — Initial needs and criteria.md"
        ).read_text(encoding="utf-8")
        self.assertLess(template.index(BRIEFING_MARKER), template.index(THRESHOLD_MARKER))
        swapped = (
            f"<!-- {THRESHOLD_MARKER} -->\n"
            f"<!-- {BRIEFING_MARKER} -->\n"
            + "\n".join(f"### Axis {n}\n" + "word " * 60 for n in range(1, 7))
        )
        from _process_contract import _validate_orienting_briefing

        issues, _warnings, _details = _validate_orienting_briefing(swapped)
        self.assertIn("threshold-asked-before-briefing", issues)

    def test_an_unconfirmed_threshold_that_removes_models_is_refused(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        pipeline_measurement(
            "a threshold the buyer never confirmed may not remove models",
            entry_point="validate_project.py --gate process-review",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(
                {**notes, _note_holding(notes, "research-purchase:section=hard-constraint-boundaries"):
                 with_confirmed_threshold(
                     notes[_note_holding(notes, "research-purchase:section=hard-constraint-boundaries")],
                     "H-002", "D-019",
                 )}
            ),
            mutation=(
                "the defect repaired rather than deepened: the buyer came back "
                "after the census, named 3000 mm, and the boundary now stands on "
                "his decision `D-019` instead of the agent's hypothesis `H-901`. "
                "The rule still removes the same three tents and that is correct "
                "-- the mechanism was never the fault. The number moves to zero "
                "because provenance is the only thing this check was ever about"
            ),
            rows_seen=("gate_details", "scoring_readiness", "thresholds_recorded"),
            rows_fired_on=(
                "gate_details", "scoring_readiness", "thresholds_enforced_unconfirmed",
            ),
        )

    def test_a_filter_that_removed_models_names_what_it_removed(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        pipeline_measurement(
            "a filter that removed a share of the census names what it removed",
            entry_point="validate_project.py --gate process-review",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(
                notes_with(
                    notes,
                    {"| H-002 | 480 | 480 | none | D-012 | confirmed |":
                     "| H-002 | 480 | 433 | none | D-012 | confirmed |"},
                )
            ),
            mutation=(
                "the pilot's own impact row rewritten to the removal it actually "
                "made -- 47 models gone and `none` still in the column that says "
                "what was lost. That is the sentence rule 4 exists to produce: "
                "this rule removed 47 models, three over 140 cm and one at 183"
            ),
            rows_seen=("gate_details", "scoring_readiness", "filters_with_recorded_cost"),
            rows_fired_on=("gate_details", "scoring_readiness", "filters_silent"),
        )


def _gate_report(project: Path) -> dict:
    from _pipeline_acceptance import narrowing_gate_over

    return narrowing_gate_over(project)


def _has_narrowing_round(notes: dict[str, str]) -> bool:
    return any("research-purchase:id=user-narrowing-r" in text for text in notes.values())


class SectionDNeedsTheProjectsOwnNarrowingRound(unittest.TestCase):
    """Why the D measurements can skip, said once and by name.

    `validate_narrowing_review` raises when the decision log records a round no
    note carries. The third pilot's agent workspace is exactly that shape -- its
    round note lives beside the workspace rather than in it -- and the fault is
    the one R12 was told to leave alone. Point the suite at a copy of the
    project that includes the round note and every D check below is measured on
    real data.
    """

    def test_the_skip_condition_is_the_absent_round_note_and_nothing_else(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        if not _has_narrowing_round(notes):
            self.skipTest(
                "this project carries no narrowing-round note, so the gate "
                "crashes at the open fault at _narrowing.py:212"
            )
        from _pipeline_acceptance import narrowing_gate_over

        report = narrowing_gate_over(real_project_path())
        self.assertEqual(report["gate_details"]["round_count"], 1)


class DBase(unittest.TestCase):
    """R13-F7. This used to skip whenever the project carried no narrowing-round
    note, which is every agent workspace, which is the configuration every audit
    of this package has used. Three of the four D checks read the shortlist and
    nothing else; they needed the gate to survive the open crash, not a round.
    Only D4 reads rounds, and it declares that need through `requires`."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.notes = project_notes(real_project_path())
        self.shortlist = _note_holding(self.notes, "research-purchase:id=shortlist")

    def listed(self, rule: str = "", size: str = "5") -> str:
        """The pilot's own final list, made readable, optionally with a rule."""
        text = with_final_list_marker(self.notes[self.shortlist])
        if not rule:
            return text
        return text.replace(
            "## Approved narrowed list",
            "<!-- research-purchase:section=list-assembly-rule -->\n"
            "| Rule | Size | Named before spending | Decision ID |\n"
            "|---|---:|---|---|\n"
            f"| {rule} | {size} | yes | D-041 |\n\n"
            "## Approved narrowed list",
            1,
        )


class HowManyFinalistsIsAskedWithItsPrice(DBase):
    """D1. Enforced by a reader once a list exists; the wording of the offer
    rests on instruction and is in the shortlist template."""

    def test_the_question_is_owed_the_moment_the_list_exists(self) -> None:
        listed = self.listed()
        one_option = listed.replace(
            "## Approved narrowed list",
            "<!-- research-purchase:section=finalist-count-choice -->\n"
            "| Size | Sources per finalist | Hours | Selected | Decision ID |\n"
            "|---:|---:|---:|---|---|\n"
            "| 5 | | | | |\n\n"
            "## Approved narrowed list",
            1,
        )
        pipeline_measurement(
            "how many finalists was a question with a price, not the agent's pick",
            entry_point="validate_project.py --gate narrowing-review",
            project=str(real_project_path()), real_project=True,
            given=_written({**self.notes, self.shortlist: listed}),
            mutated=_written({**self.notes, self.shortlist: one_option}),
            mutation=(
                "the agent's own five offered as a menu of one, with neither "
                "cost filled in and nothing recorded as chosen. That is what "
                "the third pilot did: it took 5 and did not ask, and the buyer "
                "said 10, then 15, once he learned he could"
            ),
            rows_seen=("gate_details", "final_list_size"),
            rows_fired_on=("gate_details", "finalist_count_refusals"),
        )


class ProfilesAreADraftTheBuyerEdits(DBase):
    """D2. Enforced by a reader once a list exists."""

    def test_profiles_that_selected_before_the_buyer_saw_them_are_refused(self) -> None:
        listed = self.listed()

        def _with(action: str, decision: str) -> str:
            return listed.replace(
                "## Approved narrowed list",
                "<!-- research-purchase:section=profile-draft-review -->\n"
                "| Profile | Where it came from | Buyer action | Decision ID |\n"
                "|---|---|---|---|\n"
                "| reliability for the money | agent, from the score spread | "
                f"{action} | {decision} |\n\n"
                "## Approved narrowed list",
                1,
            )

        pipeline_measurement(
            "a profile that selected models carries what the buyer did to it",
            entry_point="validate_project.py --gate narrowing-review",
            project=str(real_project_path()), real_project=True,
            given=_written({**self.notes, self.shortlist: _with("renamed", "D-041")}),
            mutated=_written({**self.notes, self.shortlist: _with("", "")}),
            mutation=(
                "a profile the agent composed, with its provenance honestly "
                "recorded and no buyer action at all. The third pilot's buyer "
                "liked the profiles; he never chose them, and they did the "
                "selecting anyway"
            ),
            rows_seen=("gate_details", "final_list_size"),
            rows_fired_on=("gate_details", "profiles_refused"),
        )


class AListThatLooksLikeARankingAndIsNot(DBase):
    """D3 -- where the tent the buyer bought was lost.

    `Pinguin Campus 4 Duralu` stood at real place 14 and was replaced by a
    lower-scoring model in a list presented as the finalists. Both rules are
    enforced: the rule is named before the resource is spent, and a list not
    assembled by score is not numbered consecutively.
    """

    def test_a_non_score_list_may_not_be_numbered_like_a_ranking(self) -> None:
        base = (
            "<!-- research-purchase:section=list-assembly-rule -->\n"
            "| Rule | Size | Named before spending | Decision ID |\n"
            "|---|---:|---|---|\n"
            "| profile | 2 | yes | D-041 |\n\n"
            "<!-- research-purchase:section=final-list -->\n"
            "| Rank | Model/SKU |\n|---:|---|\n"
            "| 1 | Tramp Rock 4 |\n| 2 | Tramp Mountain 4 |\n"
        )
        issues, warnings, details = validate_list_selection(base)
        self.assertEqual(warnings, [])
        self.assertEqual(issues, ["non-score-list-numbered-as-a-ranking"])
        self.assertTrue(details["final_list_consecutively_numbered"])
        # The same list assembled by score keeps its numbers.
        by_score = base.replace("| profile | 2 |", "| score | 2 |", 1)
        self.assertEqual(validate_list_selection(by_score)[0], [])

    def test_the_rule_is_named_before_the_resource_is_spent(self) -> None:
        after_the_fact = (
            "<!-- research-purchase:section=list-assembly-rule -->\n"
            "| Rule | Size | Named before spending | Decision ID |\n"
            "|---|---:|---|---|\n"
            "| profile | 1 | no | D-041 |\n\n"
            "<!-- research-purchase:section=final-list -->\n"
            "| Model/SKU |\n|---|\n| Tramp Rock 4 |\n"
        )
        issues, _warnings, details = validate_list_selection(after_the_fact)
        self.assertEqual(issues, ["final-list-rule-not-named-before-spending"])
        self.assertEqual(details["final_list_refusals"], ["named-after-spending"])

    def test_a_list_that_claims_the_score_order_is_compared_with_it(self) -> None:
        """R13-F3, measured on the list that actually lost the tent.

        R12 measured the declaration: that a rule was named, named in time, and
        carried a decision. An agent that assembled by profile and wrote `score`
        in that table passed clean -- and consecutive numbering became legal on
        the strength of a word. So the list is now compared with the ranking the
        project itself recorded.
        """
        pipeline_measurement(
            "a list the research was spent on says what rule assembled it",
            entry_point="validate_project.py --gate narrowing-review",
            project=str(real_project_path()), real_project=True,
            given=_written({**self.notes, self.shortlist: self.listed("profile")}),
            mutated=_written({**self.notes, self.shortlist: self.listed("score")}),
            mutation=(
                "the third pilot's own five-model final list, unchanged, with "
                "its rule declared `score` instead of `profile`. It was "
                "assembled by profile, so the claim is false, and the ranking in "
                "the same document says so: `Skif Outdoor Askania` stands at "
                "real place 5 and is not in the list. That is the shape that put "
                "a lower-scoring model where `Pinguin Campus 4 Duralu` stood at "
                "real place 14"
            ),
            rows_seen=("gate_details", "final_list_size"),
            rows_fired_on=("gate_details", "final_list_refusals"),
        )

    def test_the_displaced_model_is_named_not_merely_counted(self) -> None:
        report = _gate_report(
            _written({**self.notes, self.shortlist: self.listed("score")})
        )
        self.assertIn(
            "final-list-rule-contradicts-the-score-order:Skif Outdoor Askania",
            report["gate_issues"],
        )
        # And a naming variant is not a displacement: the ranking spells one
        # model `Naturehike Ranch Fire 4-Person Pyramid Hot Tent` and the list
        # spells it `Naturehike Ranch Fire 4P`. Calling that a loss would be R6's
        # instrument fault repeated inside the rule meant to catch a real one.
        self.assertEqual(
            report["gate_details"]["final_list_displaced_models"],
            ["Skif Outdoor Askania"],
        )


class TheBuyerLeadsTheNarrowingByTradeOffs(DBase):
    """D4. Alone among the four, this reads narrowing rounds, so it needs a
    project whose round notes sit inside the project folder. The third pilot
    keeps its round note one level above its agent workspace, so on that root
    the measurement is skipped and says so by name."""

    """D4. The three request types and the buyer's own words are enforced; the
    loop itself -- show, ask, recompute, show -- rests on instruction and on the
    round machinery that already existed."""

    def test_the_three_requests_are_equal_and_shipped(self) -> None:
        self.assertEqual(
            NARROWING_REQUEST_TYPES,
            {"discard-by-feature", "add-more-by-feature", "research-deeper"},
        )

    def test_a_feeling_is_a_legitimate_reason_and_is_kept_in_his_words(self) -> None:
        round_note = (
            "<!-- research-purchase:section=narrowing-requests -->\n"
            "| Request type | What the buyer asked | In the buyer's words | Decision ID |\n"
            "|---|---|---|---|\n"
            "| discard-by-feature | drop the pyramid tent | I just do not like the "
            "look of it, it feels like a circus | D-042 |\n"
        )
        issues, warnings, details = validate_narrowing_requests([round_note])
        self.assertEqual((issues, warnings), ([], []))
        self.assertEqual(details["narrowing_requests"], 1)
        self.assertEqual(details["narrowing_request_types"], ["discard-by-feature"])

    def test_a_request_recorded_only_as_the_agent_understood_it_is_refused(self) -> None:
        if not _has_narrowing_round(self.notes):
            self.skipTest(
                "needs a project whose narrowing-round notes are inside the "
                "project folder; see MEASUREMENT_TOOLS['narrowing-round']"
            )
        self.round = _note_holding(self.notes, "research-purchase:id=user-narrowing-r")
        marker = "<!-- research-purchase:section=narrowing-requests -->\n"
        table = (
            "| Request type | What the buyer asked | In the buyer's words | Decision ID |\n"
            "|---|---|---|---|\n"
        )
        kept = marker + table + (
            "| discard-by-feature | drop the pyramid tent | it feels like a circus | D-042 |\n"
        )
        translated = marker + table + (
            "| discard-by-feature | low preference for pyramid form factor |  | D-042 |\n"
        )
        pipeline_measurement(
            "a discard for a feeling keeps the buyer's own words",
            entry_point="validate_project.py --gate narrowing-review",
            project=str(real_project_path()), real_project=True,
            given=_written(
                {**self.notes, self.round: self.notes[self.round] + "\n" + kept}
            ),
            mutated=_written(
                {**self.notes, self.round: self.notes[self.round] + "\n" + translated}
            ),
            mutation=(
                "the same discard rewritten as a criterion -- `low preference "
                "for pyramid form factor` -- with the buyer's own sentence gone. "
                "A feeling is a legitimate reason to discard and it is recorded "
                "as he said it; translating it into a criterion is the thing "
                "this rule exists to prevent"
            ),
            rows_seen=("gate_details", "narrowing_requests"),
            rows_fired_on=(
                "gate_details", "narrowing_requests_without_buyer_words",
            ),
        )


class HonestUncertaintyInTheFinalistCard(unittest.TestCase):
    """D5 -- A8 from the finalist side. Enforced by a reader.

    The four states existed and `score_options.py` derived them; what was
    missing is that the card the buyer reads never carried one, so "could not be
    confirmed" reached him as silence or as a verdict.
    """

    def test_the_card_speaks_the_same_four_words_the_scoring_derives(self) -> None:
        engine = (SCRIPTS / "score_options.py").read_text(encoding="utf-8")
        for state in CHANNEL_READINESS_STATES:
            with self.subTest(state=state):
                self.assertIn(f'"{state}"', engine)

    def test_unconfirmed_availability_owes_the_buyer_a_way_to_check(self) -> None:
        marker = "<!-- research-purchase:section=finalist-availability -->\n"
        header = (
            "| Model key | Channel readiness | What was checked | What the buyer can check |\n"
            "|---|---|---|---|\n"
        )
        verdict = marker + header + (
            "| Pinguin Campus 4 Duralu | pending-verification | two shops, no stock line |  |\n"
        )
        honest = marker + header + (
            "| Pinguin Campus 4 Duralu | pending-verification | two shops, no stock line | "
            "call the Kyiv shop; the maker's own page lists dealers |\n"
        )
        issues, _warnings, details = validate_finalist_availability(
            verdict, ["Pinguin Campus 4 Duralu"]
        )
        self.assertEqual(
            issues,
            ["finalist-availability-uncertainty-not-owned:Pinguin Campus 4 Duralu"],
        )
        self.assertEqual(details["availability_rows"], 1)
        self.assertEqual(validate_finalist_availability(honest, ["Pinguin Campus 4 Duralu"])[0], [])

    def test_the_card_is_measured_through_the_gate_it_belongs_to(self) -> None:
        """Registered with its reason rather than left silently unmeasured.

        The third pilot never produced a buyer-facing finalist note, so
        `--gate finalist-research` answers `finalist-documents-ambiguous` over it
        and stops before reaching this reader. The fixture is the pilot's own
        finalist record with the missing buyer note supplied and an availability
        table written into it.
        """
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_agent_workspace_path())
        technical = _note_holding(notes, "research-purchase:id=finalists")
        table = (
            "\n<!-- research-purchase:section=finalist-availability -->\n"
            "| Model key | Channel readiness | What was checked | What the buyer can check |\n"
            "|---|---|---|---|\n"
            "| Tramp Rock 4 | ready | two shops list stock | |\n"
            "| Pinguin Campus 4 Duralu | pending-verification | two shops, no stock line | %s |\n"
        )
        buyer_note = {
            "40 \u2014 Finalist cards.md": "<!-- research-purchase:id=user-finalists -->\n# cards\n"
        }
        pipeline_measurement(
            "a finalist card owns the availability nobody could confirm",
            entry_point="validate_project.py --gate finalist-research",
            project=(
                "the third pilot's own finalist record with an availability "
                "table written into it and the buyer-facing finalist note it "
                "never produced supplied, because the gate stops on that "
                "absence before it reaches this reader"
            ),
            real_project=False,
            given=_written(
                {**notes, **buyer_note,
                 technical: notes[technical] + table % "call the Kyiv shop; the maker lists dealers"}
            ),
            mutated=_written(
                {**notes, **buyer_note, technical: notes[technical] + table % ""}
            ),
            mutation=(
                "the unconfirmed row stripped of where the buyer could check it. "
                "`pending-verification` with an empty last column is the verdict "
                "this item exists to replace: the agent could not confirm, and "
                "the buyer is told nothing rather than told where to look"
            ),
            rows_seen=("gate_details", "availability_rows"),
            rows_fired_on=("gate_details", "availability_unowned"),
        )

    def test_a_finalist_with_no_availability_row_at_all_is_named(self) -> None:
        empty = (
            "<!-- research-purchase:section=finalist-availability -->\n"
            "| Model key | Channel readiness | What was checked | What the buyer can check |\n"
            "|---|---|---|---|\n"
        )
        issues, _warnings, _details = validate_finalist_availability(empty, ["Tramp Rock 4"])
        self.assertEqual(issues, ["finalist-availability-missing:Tramp Rock 4"])


class SectionMarkersDoNotShadowOneAnother(unittest.TestCase):
    """A fault this round made and caught in the same round.

    Section tables were found by `research-purchase:section=<name>` as a bare
    substring, so a marker that is a prefix of another read the wrong table.

    R13, correcting R12's own account of this: the fault was real and the
    example was not. The pair R12 named -- `final-list` against
    `final-list-selection` -- was a draft name inside that round, never a
    shipped marker; the audit swept all 91 markers under both readings and found
    exactly one affected pair in the package, `coverage-contract` against
    `coverage-contract-snapshot`, which never bit because the two live in
    different documents. The rename to `list-assembly-rule` stands, the reader
    requiring the marker to end where it says it ends stands, and the claim that
    a real table was ever misread does not.
    """

    def test_the_reader_stops_at_the_end_of_the_marker_it_was_asked_for(self) -> None:
        from _coverage_rules import parse_markdown_table_after_marker

        document = (
            "<!-- research-purchase:section=final-list-selection -->\n"
            "| Rule |\n|---|\n| profile |\n\n"
            "<!-- research-purchase:section=final-list -->\n"
            "| Model/SKU |\n|---|\n| Tramp Rock 4 |\n"
        )
        self.assertEqual(
            parse_markdown_table_after_marker(document, "final-list"),
            [["Tramp Rock 4"]],
        )
        self.assertEqual(
            parse_markdown_table_after_marker(document, "coverage-contract"), []
        )

    def test_no_shipped_marker_is_a_prefix_of_another_in_one_document(self) -> None:
        for path in TEMPLATES.rglob("*.md"):
            markers = set(
                re.findall(
                    r"research-purchase:section=([a-z0-9-]+)",
                    path.read_text(encoding="utf-8"),
                )
            )
            collisions = sorted(
                (short, long) for short in markers for long in markers
                if short != long and long.startswith(short)
            )
            with self.subTest(path=path.name):
                self.assertEqual(collisions, [])


class TheTemplatesOwnDefaultIsTheInputTheseChecksMeet(unittest.TestCase):
    """The lesson from section B, applied where it was said to apply hardest.

    When a template and a check ship in the same round, the template's default
    is the first input the check will ever see. R11-F1 was the other half of
    this: a rule that only fires on a missing marker is asleep on every project
    made from a template that carries the marker with an empty table. So none of
    these rules keys on the marker. They key on whether the resource has been
    spent -- once a final list exists, the question was owed before it.
    """

    def setUp(self) -> None:
        import subprocess
        import json

        self.root = Path(tempfile.mkdtemp()) / "fresh"
        subprocess.run(
            [
                "python3", str(SCRIPTS / "init_project.py"), "--path", str(self.root),
                "--name", "Template default", "--user-language", "uk",
                "--profile", "standard", "--agent-mode", "single-pass",
            ],
            check=True, capture_output=True,
        )
        self.workspace = next(self.root.glob("*Agent workspace*"))
        self.json = json

    def _gate(self, gate: str) -> dict:
        import subprocess

        result = subprocess.run(
            [
                "python3", str(SCRIPTS / "validate_project.py"), str(self.workspace),
                "--profile", "standard", "--agent-mode", "single-pass", "--gate", gate,
            ],
            capture_output=True, text=True,
        )
        return self.json.loads(result.stdout)

    def test_a_project_that_has_chosen_nothing_yet_is_refused_for_nothing_new(self) -> None:
        process = self._gate("process-review")
        narrowing = self._gate("narrowing-review")
        new_rules = {
            "value-function-shape-invalid", "value-function-break-point-missing",
            "value-function-break-point-not-the-blocker-level",
            "rejection-without-a-named-constraint",
            "hard-constraint-unconfirmed-threshold-enforced",
            "hard-constraint-removed-without-naming-what",
            "final-list-built-without-a-named-rule",
            "finalist-count-not-asked-before-the-list-was-built",
            "profiles-applied-without-a-draft-the-buyer-edited",
            "narrowing-requests-header-invalid",
            # R13's additions, held to the same standard.
            "value-function-shape-contradicts-its-anchors",
            "hard-constraint-impact-contradicts-the-narrowed-list",
            "rejection-log-does-not-account-for",
            "final-list-rule-contradicts-the-score-order",
            "final-list-size-does-not-match-the-list",
            "narrowing-round-recorded-no-request",
        }
        for report in (process, narrowing):
            fired = {issue.split(":", 1)[0] for issue in report["gate_issues"]}
            with self.subTest(gate=report["gate"]):
                self.assertEqual(fired & new_rules, set())

    def test_the_empty_records_say_so_rather_than_saying_nothing(self) -> None:
        narrowing = self._gate("narrowing-review")
        for warning in (
            "finalist-count-choice-absent", "profile-draft-review-absent",
            "list-assembly-rule-absent",
        ):
            with self.subTest(warning=warning):
                self.assertIn(warning, narrowing["gate_warnings"])

    def test_every_section_this_round_ships_is_in_the_template(self) -> None:
        shortlist = next(self.workspace.glob("*Robustness and shortlist*")).read_text(
            encoding="utf-8"
        )
        for marker in (
            "rejection-log", "profile-draft-review", "finalist-count-choice",
            "list-assembly-rule", "final-list",
        ):
            with self.subTest(marker=marker):
                self.assertIn(f"research-purchase:section={marker} -->", shortlist)
        finalists = next(self.workspace.glob("*Finalist research*")).read_text(
            encoding="utf-8"
        )
        self.assertIn("research-purchase:section=finalist-availability -->", finalists)
        preferences = next(
            self.workspace.glob("*Preferences and value functions*")
        ).read_text(encoding="utf-8")
        self.assertIn("| Shape | Break point |", preferences)


class TheAuditFixes(unittest.TestCase):
    """R13. Eight findings from the section C+D audit, six of them losing models."""

    def test_f2_an_unpublished_number_is_not_a_confident_zero(self) -> None:
        """`score-zero` counted `unknown` as below the threshold and deleted the
        model from the uncertainty report. A Hilleberg that publishes nothing
        scored exactly what a tent measured at 1200 mm scored, and nowhere said
        it was unverified -- against the buyer's own D-019, and against this
        package's older rule that unknown stays pending."""
        import json
        import subprocess

        payload = {
            "fact_contract": [{"field": "hh_mm", "constraint_kind": "product"}],
            "hard_constraints": [
                {"id": "H-002", "field": "hh_mm", "op": ">=", "value": 3000,
                 "mode": "score-zero", "criterion": "rain"}
            ],
            "criteria": [
                {"id": "rain", "weight": 0.5, "value_points": [[0, 0], [5000, 100]]},
                {"id": "weight", "weight": 0.5, "value_points": [[12, 0], [3, 100]]},
            ],
            "options": [
                {"id": "measured", "facts": {"hh_mm": 1200},
                 "values": {"rain": 1200, "weight": 3.4}},
                {"id": "unpublished", "facts": {"hh_mm": "unknown"},
                 "values": {"rain": {"status": "unknown"}, "weight": 3.4}},
            ],
        }
        report = json.loads(
            subprocess.run(
                ["python3", str(SCRIPTS / "score_options.py"), "-"],
                input=json.dumps(payload), capture_output=True, text=True,
            ).stdout
        )
        by_id = {item["id"]: item for item in report["results"]}
        self.assertEqual(
            by_id["measured"]["criteria_scored_zero"],
            [{"criterion": "rain", "by_constraint": "H-002"}],
        )
        self.assertEqual(by_id["unpublished"]["criteria_scored_zero"], [])
        self.assertNotEqual(
            by_id["unpublished"]["score_mid"], by_id["measured"]["score_mid"]
        )
        self.assertEqual(
            [item["criterion"] for item in by_id["unpublished"]["unknowns"]["criteria"]],
            ["rain"],
        )

    def test_f5_the_scorer_reads_the_shape(self) -> None:
        from score_options import prepare_criteria

        engine = (SCRIPTS / "score_options.py").read_text(encoding="utf-8")
        self.assertIn("shape", engine)
        for shape, points, refused in (
            ("threshold-with-saturation", [[0, 0], [2500, 50], [5000, 100]], True),
            ("threshold-with-saturation", [[0, 0], [3000, 90], [5000, 100]], False),
            ("linear", [[0, 0], [2500, 90], [5000, 100]], True),
            ("linear", [[0, 0], [5000, 100]], False),
            ("window", [[0, 0], [5000, 100]], True),
            ("window", [[0, 0], [2500, 100], [5000, 20]], False),
        ):
            payload = {
                "criteria": [
                    {"id": "c", "weight": 1.0, "shape": shape, "value_points": points}
                ]
            }
            with self.subTest(shape=shape, points=points):
                if refused:
                    with self.assertRaises(ValueError):
                        prepare_criteria(payload)
                else:
                    prepare_criteria(payload)

    def test_f5_a_saturating_row_is_held_to_saturating_anchors(self) -> None:
        table = (
            "<!-- research-purchase:section=value-functions -->\n"
            "| Criterion | Direction | Worst | Acceptable | Good | Best | Shape | Break point |\n"
            "|---|---|---:|---:|---:|---:|---|---|\n"
            "| H-002 | more is better | 120 | 150 | 180 | 200 | %s | 150 |\n"
        )
        issues, _warnings, _details = validate_value_function_shapes(
            table % "threshold-with-saturation", {}
        )
        self.assertIn(
            "value-function-shape-contradicts-its-anchors:"
            "saturation-whose-anchors-do-not-flatten",
            issues,
        )
        # The same anchors described as what they are pass.
        self.assertEqual(validate_value_function_shapes(table % "stepped", {})[0], [])

    def test_f8_a_round_that_recorded_no_request_is_a_signal(self) -> None:
        template = (
            TEMPLATES / "user" / "30 \u2014 Narrowing round.md"
        ).read_text(encoding="utf-8")
        self.assertIn("research-purchase:section=narrowing-requests", template)
        # The template's own default -- the marker, an empty table -- is the
        # input this check meets first, and it is refused.
        issues, warnings, details = validate_narrowing_requests([template])
        self.assertEqual(warnings, [])
        self.assertEqual(issues, ["narrowing-round-recorded-no-request:1"])
        self.assertEqual(details["narrowing_rounds_seen"], 1)
        # The buyer saying he asked for nothing is his statement, and it passes.
        said_nothing = template.replace(
            "<!-- Example syntax only: research-purchase:user-observation=plain-language observation -->",
            "<!-- research-purchase:user-observation=none-noticed -->",
        )
        self.assertEqual(validate_narrowing_requests([said_nothing])[0], [])
        # No rounds at all is not a round that said nothing.
        self.assertEqual(
            validate_narrowing_requests([])[1], ["narrowing-requests-absent"]
        )

    def test_f6_section_d_runs_before_the_loop_that_crashes(self) -> None:
        source = (SCRIPTS / "_narrowing.py").read_text(encoding="utf-8")
        self.assertLess(
            source.index("validate_narrowing_requests("),
            source.index('parse_markdown_table_after_marker(decision_log, "narrowing-rounds")'),
        )

    def test_f7_the_gate_answers_and_the_walk_no_longer_crashes(self) -> None:
        """R13 contained the crash; R16 diagnosed and fixed its cause.

        R13 asserted the containment fired here, which was true then and is the
        wrong assertion now. Three causes were on the table -- the log is wrong,
        the note is missing, the parser cannot see it -- and measurement said
        none of them: a record whose note is absent was already reported as
        `narrowing-round-record-missing`, and then the loop indexed the note
        anyway. The containment stays, because a crash named beats a crash that
        takes the command down; what changed is that nothing reaches it.
        """
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        report = _gate_report(real_project_path())
        crashed = [
            issue for issue in report["gate_issues"]
            if issue.startswith("narrowing-round-walk-crashed:")
        ]
        self.assertEqual(crashed, [])
        self.assertEqual(report["gate_details"]["narrowing_round_walk_error"], "")
        notes = project_notes(real_project_path())
        if not _has_narrowing_round(notes):
            # A root holding only the technical half of a project: the record
            # stands, the buyer-facing note is elsewhere, and that is now said
            # rather than raised.
            self.assertIn("narrowing-round-record-missing", report["gate_issues"])
        # And the four section-D readers answer either way.
        for key in (
            "finalist_count_refusals", "profiles_refused", "final_list_refusals",
            "narrowing_requests_without_buyer_words",
        ):
            with self.subTest(key=key):
                self.assertIn(key, report["gate_details"])

    def test_the_containment_is_still_there(self) -> None:
        """The fix removed the cause, not the net. R8 put it there deliberately."""
        source = (SCRIPTS / "_narrowing.py").read_text(encoding="utf-8")
        self.assertIn("narrowing-round-walk-crashed:", source)
        self.assertIn("except Exception as error:", source)

    def test_f4_the_contract_owns_where_a_number_came_from(self) -> None:
        from score_options import validate_constraints

        def run(constraint_id: str, bases: dict) -> str:
            payload = {
                "fact_contract": [{"field": "hh_mm", "constraint_kind": "product"}],
                "hard_constraints": [
                    {"id": constraint_id, "field": "hh_mm", "op": ">=", "value": 3000,
                     # A payload cannot buy itself a friendlier basis.
                     "threshold_basis": "D-999", "threshold_boundary": "3000 mm"}
                ],
            }
            try:
                validate_constraints(payload, threshold_bases=bases)
            except ValueError as error:
                return str(error)
            return ""

        declared = {"H-002": ("H-901", "threshold in mm will be chosen after the census")}
        self.assertIn("is not a buyer decision", run("H-002", declared))
        self.assertIn("none of them is this rule", run("H-999", declared))
        self.assertEqual(run("H-002", {"H-002": ("D-019", "3000 mm and above")}), "")
        # A contract that declares no boundaries at all is older than this rule
        # and is named rather than refused -- the package's migration discipline.
        self.assertEqual(run("H-002", {}), "")

    def test_f1_a_rule_that_never_became_a_contract_row_is_now_visible(self) -> None:
        """The heart of the section, on the project it cost tents.

        Every C3 reader keyed on the contract having declared the constraint,
        and the 3000 mm rule never went through the contract at all. Three
        readers now refuse the third pilot's project, and all three name H-002.
        """
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import process_gate_over

        report = process_gate_over(real_project_path())
        self.assertFalse(report["gate_valid"])
        self.assertEqual(
            sorted(report["gate_issues"]),
            [
                "hard-constraint-impact-contradicts-the-narrowed-list:H-002:3000",
                "hard-constraint-unconfirmed-threshold-enforced:H-002",
                "rejection-log-does-not-account-for:H-002",
            ],
        )
        readiness = report["gate_details"]["scoring_readiness"]
        # 3000 is in the contract's own boundary for H-002 and in the
        # shortlist's own account of what cut the list to 53.
        self.assertIn("3000", readiness["narrowed_list_numbers"])
        self.assertEqual(readiness["rejections_unaccounted"], ["H-002"])


if __name__ == "__main__":
    unittest.main()
