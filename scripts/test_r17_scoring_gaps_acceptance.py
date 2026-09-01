#!/usr/bin/env python3
"""R17 section 1: three holes the motorcycle run fell through, measured on it.

All three were invisible in the same way -- the scorer accepted a payload that
said less than it looked like it said, and printed a number that read as an
answer.

* A value nobody found cost nothing. Only the *analogy* encoding was charged,
  and no live run writes that encoding: the motorcycle agent wrote bare `null`,
  got a wide interval, and the ranking reads the midpoint. A model with seven
  percent of its fields known outscored one where everything was known and bad.
* `shape` was optional, so the criterion carrying twenty-two percent of the
  weight declared no curve at all -- and `shape_contradicted_by_curve`, the one
  check that could have refused its cliff, has nothing to compare against when
  no shape is declared.
* A shape that breaks somewhere kept the break unexplained. The buyer declined
  a mass threshold in his own words; a threshold scored anyway.

Each check is measured twice through `score_options.py`: over the real payload
as the agent wrote it, and over a mutated copy that repairs exactly the fault
the check exists to name. Repair is the mutation here, which is the honest
direction for a check whose subject is an omission: the fault is already in the
real input, so the input that must move the number is the one without it.
"""

from __future__ import annotations

import copy
import json
import unittest

from _pipeline_acceptance import (
    REAL_SCORING_INPUT_ENV, pipeline_measurement, real_scoring_input_path,
)

SCORER = "score_options.py"


def real_payload() -> dict:
    source = real_scoring_input_path()
    if source is None:
        return {}
    return json.loads(source.read_text(encoding="utf-8"))


class UnknownCostsWhatItsClassSays(unittest.TestCase):
    """A gap the agent never closed may not be cheaper than a fact it found."""

    @unittest.skipIf(real_scoring_input_path() is None, f"set {REAL_SCORING_INPUT_ENV}")
    def test_a_value_nobody_found_costs_what_its_class_says(self) -> None:
        given = real_payload()
        # Every unknown replaced by the midpoint of its own declared interval:
        # the same number the ranking already used, now written down as a fact.
        # That is precisely the claim the old code let a `null` make for free,
        # so it is the input this check exists to refuse.
        repaired = copy.deepcopy(given)
        by_id = {item["id"]: item for item in repaired["criteria"]}
        for option in repaired["options"]:
            for criterion_id, value in list(option["values"].items()):
                if value is None:
                    low, high = by_id[criterion_id].get("unknown_utility", [0, 100])
                    option["values"][criterion_id] = {"utility": (low + high) / 2.0}
        record = pipeline_measurement(
            "a value nobody found costs what its class says",
            entry_point=SCORER,
            project=str(real_scoring_input_path()),
            real_project=True,
            given=given,
            mutated=repaired,
            mutation=(
                "every bare null replaced by the midpoint of its own declared "
                "interval -- the number the ranking already used. Nothing about "
                "any motorcycle changes; only the claim that the gap is a gap. "
                "If the penalty were still zero the two runs would be identical, "
                "which is what the old code did."
            ),
            rows_seen=("results",),
            rows_fired_on=("options_charged_for_unknowns",),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class ACriterionSaysWhatCurveItIs(unittest.TestCase):
    """A curve with no name cannot be contradicted by its own points."""

    @unittest.skipIf(real_scoring_input_path() is None, f"set {REAL_SCORING_INPUT_ENV}")
    def test_a_criterion_that_never_declared_its_curve_is_named(self) -> None:
        given = real_payload()
        repaired = copy.deepcopy(given)
        # Only the shape, so this measurement moves its own number and not the
        # next check's. The first version also filled `threshold_basis`, which
        # made it a superset of the third measurement and proved neither.
        for criterion in repaired["criteria"]:
            criterion.setdefault("shape", "threshold-with-saturation")
        record = pipeline_measurement(
            "a criterion that never declared its curve is named",
            entry_point=SCORER,
            project=str(real_scoring_input_path()),
            real_project=True,
            given=given,
            mutated=repaired,
            mutation=(
                "every criterion given a shape. The real payload leaves three "
                "undeclared, one of them the mass criterion at twenty-two "
                "percent of the weight, whose cliff the shape check would have "
                "had to judge had there been a shape to judge it against."
            ),
            rows_seen=("normalized_weights",),
            rows_fired_on=("criteria_without_declared_shape",),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class ABreakPointNamesItsSource(unittest.TestCase):
    """Where a curve bends is a decision, and a decision has an author."""

    @unittest.skipIf(real_scoring_input_path() is None, f"set {REAL_SCORING_INPUT_ENV}")
    def test_a_break_point_with_no_recorded_basis_is_named(self) -> None:
        given = real_payload()
        repaired = copy.deepcopy(given)
        for criterion in repaired["criteria"]:
            criterion.setdefault("threshold_basis", "D-031")
        record = pipeline_measurement(
            "a break point with no recorded basis is named",
            entry_point=SCORER,
            project=str(real_scoring_input_path()),
            real_project=True,
            given=given,
            mutated=repaired,
            mutation=(
                "every criterion given a basis matching the same [DH]-### shape "
                "the constraint level requires. In the real "
                "payload the power window bends at ninety horsepower and nothing "
                "anywhere says who chose ninety; that single point is what moved "
                "the Street Triple out of second place."
            ),
            rows_seen=("normalized_weights",),
            rows_fired_on=("criteria_without_recorded_break_point",),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


if __name__ == "__main__":
    unittest.main()
