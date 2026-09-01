#!/usr/bin/env python3
"""R17 section 3: where the list came from, and what the buyer was told.

Two faults the motorcycle run left behind that no gate could see, both about a
claim that outran the record rather than about a record that was wrong.

* Every one of twenty-five candidates was first seen on one editorial roundup,
  while a 194-row census and eleven catalogue surfaces produced none. The run
  wrote the concentration into a report and froze the list anyway. A frozen list
  inherits its one surface's blind spots, and no count of models shows that --
  only the spread of first-seen sources does.
* The sentence that changed what the buyer did -- "but it is not in the
  Ukrainian listings right now" -- was prose in his own note, in no table, under
  no marker. Every check this package owns reads cells. He bought the bike the
  next day.

Both are measured through `validate_project.py` over the real project, against a
copy repaired at the point the check is about.
"""

from __future__ import annotations

import unittest

from _pipeline_acceptance import (
    REAL_SECOND_PROJECT_ENV, freeze_gate_over, pipeline_measurement,
    real_second_project_path,
)
from test_r17_collection_gaps_acceptance import repaired_copy

FREEZE = "validate_project.py --gate inventory-freeze"
AVAILABILITY = "validate_project.py --gate availability-review"

#: Each brand's own catalogue surface, as the inventory already records it. The
#: redistribution below is spelled per brand rather than per candidate because
#: the identity key column already carries the brand as its prefix.
BRAND_SURFACES = (
    ("aprilia", "CAT-A-MCN-APR"),
    ("bmw", "CAT-A-MCN-BMW"),
    ("ducati", "CAT-A-MCN-DUC"),
    ("honda", "CAT-A-HONDA"),
    ("husqvarna", "CAT-A-MCN-HUS"),
    ("kawasaki", "CAT-A-MCN-KAW"),
    ("ktm", "CAT-A-MCN-KTM"),
    ("suzuki", "CAT-A-MCN-SUZ"),
    ("triumph", "CAT-A-MCN-TRI"),
    ("yamaha", "CAT-A-MCN-YAM"),
)

INVENTORY = "12 \u2014 Canonical inventory.md"
PRICES = "21 \u2014 Prices and availability.md"

#: The models the buyer's own notes make a claim about, spelled as a shop page
#: spells them -- which is how every real availability table keys its rows, and
#: is the join the check has to survive. An earlier version of this mutation
#: keyed them `M-011`, exercising an identity path no real project takes.
CLAIMED_MODELS = (
    "Yamaha MT-07", "Honda CB750 Hornet", "Honda CB650R",
    "Kawasaki Z650", "Honda CB500F",
)

def spread_across_surfaces() -> "object":
    """A copy whose candidates were first seen on their own brand's catalogue.

    One substitution per brand, anchored on the identity key, so the number of
    rows, the candidates, the step and every other column stay exactly as the
    run left them. The only thing that moves is which list each candidate came
    off -- which is the whole of what this refuses.
    """
    return repaired_copy({
        INVENTORY: [
            (
                f"| CAT-A-BENNETTS | CAT-A-BENNETTS | {prefix}",
                f"| {surface} | {surface} | {prefix}",
            )
            for prefix, surface in BRAND_SURFACES
        ],
    })


class ACandidateListMayNotComeFromOneSurface(unittest.TestCase):
    """A list is as narrow as the narrowest place it was drawn from."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_a_candidate_list_may_not_come_from_one_surface(self) -> None:
        given = real_second_project_path()
        record = pipeline_measurement(
            "a candidate list may not come from one surface",
            entry_point=FREEZE,
            project=str(given),
            real_project=True,
            given=given,
            mutated=spread_across_surfaces(),
            mutation=(
                "each candidate is first seen on its own brand's catalogue "
                "surface, all of which this project had already opened and "
                "recorded, instead of all twenty-five on one editorial "
                "roundup. Twenty-five candidates stay twenty-five and no other "
                "column moves: what changes is only the spread, which is the "
                "single thing a frozen list cannot get back later."
            ),
            rows_seen=("gate_details", "candidate_provenance_rows_read"),
            rows_fired_on=("gate_details", "candidates_from_a_single_surface"),
        )
        self.assertEqual(record["rows_fired_on"], 25)
        self.assertEqual(record["rows_fired_on_mutated"], 0)

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_the_surface_is_read_as_a_spread_not_as_a_name(self) -> None:
        """The control: rename the surface and the finding must not move.

        A check that had learned this one project's roundup by name would go
        quiet here. Nothing about the list changes -- the same one source
        supplies the same twenty-five candidates -- so the number must not.
        """
        renamed = repaired_copy({
            INVENTORY: ("CAT-A-BENNETTS", "CAT-A-ROUNDUP"),
        })
        after = freeze_gate_over(renamed)
        self.assertEqual(
            after["gate_details"]["candidates_from_a_single_surface"], 25
        )
        self.assertEqual(
            after["gate_details"]["dominant_enumeration_surface"], "CAT-A-ROUNDUP"
        )


class ASentenceTheBuyerReadsNamesASearch(unittest.TestCase):
    """Prose is where the buyer meets the record, and no gate read it."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_a_sentence_the_buyer_reads_names_a_search_somebody_ran(self) -> None:
        given = real_second_project_path()
        # The repair here is the opposite of the one the fact-row check took.
        # There the claim was withdrawn, because a row may say `unknown`. A
        # buyer note cannot be repaired by deleting the paragraph the buyer
        # needs: what it is owed is the search it describes, so the mutation is
        # the channel table the run never filled.
        rows = "".join(
            f"| {model} | CH-{index:02d} | manufacturer-shop | "
            f"https://example.invalid/{index} | yes | accessible | out-of-stock | "
            f"2026-08-22 | none | none |\n"
            for index, model in enumerate(CLAIMED_MODELS, start=1)
        )
        header = (
            "| Model/SKU | Channel ID | Channel type | URL/source | Relevant | "
            "Access status | Offer status | Checked | User help | Relevance evidence |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
        )
        searched = repaired_copy({PRICES: (header, header + rows)})
        record = pipeline_measurement(
            "a sentence the buyer reads names a search somebody ran",
            entry_point=AVAILABILITY,
            project=str(given),
            real_project=True,
            given=given,
            mutated=searched,
            mutation=(
                "the searches the buyer's own notes describe are recorded, so "
                "every sentence about what is and is not on sale has a channel "
                "behind it. Not one word of the notes changes, which is the "
                "point: the prose was never the fault, the empty table was."
            ),
            rows_seen=("gate_details", "buyer_sentences_read"),
            rows_fired_on=("gate_details", "availability_stated_in_buyer_prose"),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class TheBoundariesOfBothRules(unittest.TestCase):
    """Where each rule stops, asserted rather than left to be inferred.

    Neither of the two shipped issue names appeared by name in any test until
    an audit said so, and neither threshold had a case standing either side of
    it. A threshold nobody has stood on both sides of is a number somebody
    picked.
    """

    def test_the_concentration_floor_and_share_are_where_they_say(self) -> None:
        from _coverage_rules import CONCENTRATION_FLOOR

        self.assertEqual(CONCENTRATION_FLOOR, 5)
        # Four candidates off one surface is a small category, not a narrow
        # search; five is where the count starts meaning something. And at
        # exactly four fifths a second surface has contributed a fifth of the
        # list, which is the least this is willing to call a spread.
        for total, dominant, fires in (
            (4, 4, False), (5, 5, True), (5, 4, False),
            (25, 25, True), (25, 21, True), (25, 20, False),
        ):
            with self.subTest(total=total, dominant=dominant):
                self.assertEqual(
                    total >= CONCENTRATION_FLOOR and dominant * 5 > total * 4, fires
                )

    def test_a_sentence_about_being_on_sale_is_not_a_claim_that_it_is_not(self) -> None:
        from _semantic_contract import unavailability_prose_claim

        # The first version of this predicate matched any sale-or-stock
        # vocabulary and fired on twenty-three of the tent pilot's buyer
        # sentences -- on a heading about where prices live, and on shops that
        # do sell the thing. What needs evidence is the negative claim.
        for sentence in (
            "\u0426\u0456\u043d\u0438 \u0439 \u043d\u0430\u044f\u0432\u043d\u0456\u0441\u0442\u044c \u0432\u0438\u043d\u0435\u0441\u0435\u043d\u0456 \u0432 \u043e\u043a\u0440\u0435\u043c\u0443 \u0442\u0430\u0431\u043b\u0438\u0446\u044e",
            "\u043c\u0430\u0433\u0430\u0437\u0438\u043d\u0438 \u043f\u0440\u043e\u0434\u0430\u044e\u0442\u044c \u0441\u0435\u043a\u0446\u0456\u0457 Durapol",
            "availability of spare parts is good",
            "a comfortable seat and a strong engine",
        ):
            with self.subTest(sentence=sentence):
                self.assertFalse(unavailability_prose_claim(sentence))
        for sentence in (
            "\u0410\u043b\u0435 \u0432 \u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0438\u0445 \u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445 \u0457\u0457 \u0437\u0430\u0440\u0430\u0437 \u043d\u0435\u043c\u0430\u0454",
            "\u0432 \u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445 \u043d\u0435 \u0437\u043d\u0430\u0439\u0434\u0435\u043d\u043e",
            "\u0457\u0457 \u0437\u0430\u0440\u0430\u0437 \u043d\u0456\u0434\u0435 \u043d\u0435 \u043a\u0443\u043f\u0438\u0442\u0438",
            "it is not on sale in this market",
            "out of stock everywhere",
        ):
            with self.subTest(sentence=sentence):
                self.assertTrue(unavailability_prose_claim(sentence))

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_the_two_issue_names_are_the_ones_that_ship(self) -> None:
        """The names, asserted. A check renamed in silence is a check removed."""
        from _pipeline_acceptance import availability_gate_over

        given = real_second_project_path()
        self.assertIn(
            "candidates-concentrated-in-one-enumeration-surface",
            freeze_gate_over(given)["gate_issues"],
        )
        self.assertIn(
            "availability-stated-in-buyer-prose-without-check",
            availability_gate_over(given)["gate_issues"],
        )

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_a_blank_first_source_is_a_finding_not_an_escape(self) -> None:
        """Emptying the column must not be cheaper than spreading the list.

        The population was the non-blank cells until an audit blanked them:
        twenty-five became zero, and with it the share. It is now every
        candidate with a provenance row, and a missing source is named.
        """
        blanked = repaired_copy({
            INVENTORY: ("| E2.1 | CAT-A-BENNETTS | CAT-A-BENNETTS |", "| E2.1 |  |  |"),
        })
        after = freeze_gate_over(blanked)
        self.assertEqual(after["gate_details"]["candidate_provenance_rows_read"], 25)
        self.assertEqual(
            after["gate_details"]["candidates_without_a_recorded_first_source"], 25
        )
        self.assertIn("candidate-first-source-missing", after["gate_issues"])


if __name__ == "__main__":
    unittest.main()
