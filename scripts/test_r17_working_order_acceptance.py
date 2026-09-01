#!/usr/bin/env python3
"""R17 section 4: the ledger the motorcycle run stopped keeping.

Group 3 of the plan is five complaints about the order the work happened in.
Four of them have one cause, and it is visible in six words of the state note:
every phase from E2 down reads `not-reached`.

The run closed E0 and never touched the checkpoint table again. Underneath it,
a 194-row census, a fact table, a weighting table, finalist cards, a decision
and a purchase. Nothing said a word, because every rule in the phase contract
runs only over rows marked `closed`: a project that closes nothing is validated
against nothing. Every gate that would have caught the rest of group 3 --
minimum evidence per finalist, owner testimony, the route table -- sits behind a
phase closure that was never asked for.

So the two checks here are the ones that make the others reachable:

* A phase whose own sections already carry rows may not be recorded as
  `not-reached`. It is restricted to `not-reached`, so an agent honestly in the
  middle of a phase it calls `open` is never accused. Editing the word does
  clear this one number -- the second test below is what stops that being a
  way out, because `open` and `closed` are claims the rest of the contract
  charges for and `not-reached` is the one that costs nothing.
* The scoring model may not be built before the list stops moving. The buyer's
  sentence was "the data were not finished being collected and we had already
  started on the weights"; E2 is where a list stops moving.
"""

from __future__ import annotations

import unittest

from _pipeline_acceptance import (
    REAL_SECOND_PROJECT_ENV, pipeline_measurement, project_report_over,
    real_second_project_path,
)
from test_r17_collection_gaps_acceptance import repaired_copy

VALIDATE = "validate_project.py"
STATE = "00 \u2014 State and next action.md"


class APhaseTheNotesHaveDoneMayNotReadNotReached(unittest.TestCase):
    """`not-reached` is a claim about the notes, and the notes can refuse it."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_a_phase_the_notes_have_done_may_not_read_not_reached(self) -> None:
        given = real_second_project_path()
        # The minimum truthful correction, and nothing more. A phase carrying
        # 349 rows of census was reached; whether it was finished is a separate
        # question this does not answer, and `open` is the word for that. It
        # leaves the project invalid for a different reason -- three open rows
        # where the ordering rule allows one -- which is deliberate: that is
        # another check's business and repairing it here would hide which check
        # this measurement moved.
        reached = repaired_copy({
            STATE: [
                (f"| {stage} | not-reached |", f"| {stage} | open |")
                for stage in (
                    "E2 model census and inventory",
                    "E3 criteria and category facts",
                    "E4 scoring and base ranking",
                )
            ],
        })
        record = pipeline_measurement(
            "a phase the notes have done may not read not-reached",
            entry_point=VALIDATE,
            project=str(given),
            real_project=True,
            given=given,
            mutated=reached,
            mutation=(
                "the three phases whose sections already carry rows say they "
                "were reached. Not one row of research is added or removed -- "
                "the census, the facts and the weighting table are the same "
                "627 rows in both runs -- so what moves is only whether the "
                "ledger agrees with the notes underneath it."
            ),
            rows_seen=("phase_details", "phase_checkpoint_rows_read"),
            rows_fired_on=("phase_details", "phase_worked_while_recorded_not_reached"),
        )
        self.assertEqual(record["rows_seen"], 9)
        self.assertEqual(record["rows_fired_on"], 3)
        self.assertEqual(record["rows_fired_on_mutated"], 0)

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_the_cheap_way_out_is_not_a_way_out(self) -> None:
        """The control the measurement cannot be: type `closed` instead.

        The mutation above types `open`, and `open` is honest -- it says the
        phase was reached and is unfinished, and the contract asks nothing more
        of it. The cheap escape would be typing `closed`, which costs nothing
        to type and everything to mean. Here it is typed, and the report has to
        refuse it on grounds this check knows nothing about: a closure record
        without a date, without current storage, without the digest the helper
        writes, and without a gate that passes.
        """
        claimed = repaired_copy({
            STATE: [
                (f"| {stage} | not-reached | pending |", f"| {stage} | closed | pending |")
                for stage in (
                    "E2 model census and inventory",
                    "E3 criteria and category facts",
                    "E4 scoring and base ranking",
                )
            ],
        })
        after = project_report_over(claimed)
        self.assertEqual(
            after["phase_details"]["phase_worked_while_recorded_not_reached"], []
        )
        for issue in (
            "phase-e2-closure-record-invalid",
            "phase-e3-closure-record-invalid",
            "phase-e4-closure-record-invalid",
        ):
            self.assertIn(issue, after["phase_issues"])


class TheScoringModelWaitsForTheList(unittest.TestCase):
    """A weight derived from a partial list is a weight for a partial picture."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_the_scoring_model_waits_for_the_list_to_stop_moving(self) -> None:
        given = real_second_project_path()
        # The repair is the freeze, not the weights. Closing E2 is what the run
        # owed before it asked the buyer a single question about importance,
        # and the closure record here is deliberately not a real one: the
        # digest and the seal are other checks' subjects and they say so
        # loudly over this copy. The one thing this measurement claims is that
        # a closed freeze is what stops the weighting table being premature.
        frozen = repaired_copy({
            STATE: (
                "| E2 model census and inventory | not-reached | pending | "
                "inventory-freeze | | none |",
                "| E2 model census and inventory | closed | current | "
                "inventory-freeze | 2026-08-22 | sha256:000000000000 |",
            ),
        })
        record = pipeline_measurement(
            "the scoring model waits for the list to stop moving",
            entry_point=VALIDATE,
            project=str(given),
            real_project=True,
            given=given,
            mutated=frozen,
            mutation=(
                "the inventory freeze is closed, which is the event E4 was "
                "supposed to wait for. E4's own tables are untouched in both "
                "runs: eight rows written either way, and the only difference "
                "is whether the list they are drawn against had stopped "
                "moving first."
            ),
            rows_seen=("phase_details", "phase_section_rows_written"),
            rows_fired_on=(
                "phase_details", "scoring_model_rows_written_before_inventory_freeze"
            ),
        )
        self.assertEqual(record["rows_fired_on"], 8)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


if __name__ == "__main__":
    unittest.main()
