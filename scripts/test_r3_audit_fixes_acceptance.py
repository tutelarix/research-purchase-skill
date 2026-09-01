#!/usr/bin/env python3
"""Acceptance rules for fix round R3 -- what the R2.2 audit found still live.

Section A, live on the third pilot's own data:

R3-1 A value naming two materials was a coin toss.  `Fibreglass (plus four 16 mm
    steel upright poles)` filed under fibreglass because fibreglass is written
    first, and four tents recorded as `TPU inflatable air beams (+ aluminium
    living-room bar)` -- tents with no poles at all -- were four of the sixty
    rows an "aluminium only" filter returned.  Eighteen real rows, now refused
    and reported apart from the rows nobody could read.

R3-2 One number was doing two jobs.  The <=3-token guard is justified in its own
    comment as keeping prose out of a material field, and it gated the *column*
    decision while 31 real prose values were normalised anyway.  The share is now
    computed from what the dictionary can read and the token limit is the
    tiebreaker it always said it was.

R3-3 `\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` ("not aluminium") and `no aluminium poles` both
    normalised to aluminium, and a twenty-row column of `\u0434\u043e\u0440\u043e\u0436\u0447\u0435 \u0437\u0430 \u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e`
    ("more expensive than fibreglass") qualified as a material
    column at 1.00.  Both are dropped before the column is scored.  The
    colourway half of R3-3 is **not** fixed and is not claimed to be: see
    `AColourwayColumnIsStillTakenAsAMaterialColumn`, which asserts the fault
    rather than hiding it.

Section B: R3-4 dash-written line titles read as capacity ranges; R3-5 a freeze
gate no reader could clear; R3-6 gap closure ignoring the package's own brand
aliases; R3-7 `indeterminate` computed and dropped; R3-8 a one-row column that
can never be a material column, silently; R3-9 one number that cannot see its
own filter being too narrow.

Every check here is registered in `MEASURED_CHECKS` and measured over the third
pilot through a shipped entry point.  Five of them run through
`merge_route_reports.py`, which the last two rounds declared a blocked route --
see the note in `_pipeline_acceptance.BLOCKED_ENTRY_POINTS`.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _buyer_page_probe import node_available, run_page
from _census_corrections import RANGE_GAP_ALIAS_CANDIDATE_ONLY, close_range_gaps
from _pipeline_acceptance import (
    PAGE_ENTRY_POINT, REAL_PROJECT_ENV, REAL_ROUTE_REPORTS_ENV, copy_project,
    freeze_gate_over, merge_over, notes_with, pipeline_measurement,
    project_notes, real_project_path, real_route_reports_path, replace_literal,
    rewrite_report_models, table_over,
)
from _semantic_contract import (
    CAPACITY_RANGE_REFUSED_DASH_CHAIN, CAPACITY_RANGE_REFUSED_DESCENDING,
    CAPACITY_RANGE_REFUSED_TWO_RANGES, MATERIAL_COLUMN_SHARE,
    MATERIAL_CONFLICT_KIND, MATERIAL_MARKER_SENTENCE, material_column_evidence,
    material_value_conflict, material_value_marker, normalize_material,
    parse_capacity_range, parse_capacity_range_detail,
)
from test_buyer_table_acceptance import TABLE_NAME, build_table, prepare_project
from test_r21_audit_fixes_acceptance import (
    FIXTURE_PROJECT, MATERIAL_FIELDS_TEXT, MATERIAL_MODELS,
    MATERIAL_VALUES_TEXT_SHAPED, REAL_MATERIAL_COLUMN, REAL_ROWS,
)
from test_r2_range_gaps_materials_capacity_acceptance import MATERIAL_UNRECORDED
import test_buyer_table_acceptance as buyer_table_fixture
from unittest import mock


# What the third pilot's pole-material column becomes under this round, through
# `build_category_table.py`.  Every number is an assertion, so a change that
# moves any of them fails here.
PILOT3_MATERIAL = {
    "readable": 162,      # 178 under R2.2, 160 under R3, 163 under R4
    "conflicting": 16,    # 0 under R2.2, 18 under R3: R4-7 gave three of them
                          # back and R5 took one of the three away again
    "refused": 4,         # 2 under R3, and all four are now `air-frame`, not denials
    "unreadable": 3,      # 7 under R2.2, 5 under R3
    "unrecorded": 19,     # unchanged
}
PILOT3_MATCHED = {"aluminium": 55, "fibreglass": 98, "steel": 9, "other": 0}
PILOT3_MATCHED_BEFORE = {"aluminium": 60, "fibreglass": 109, "steel": 9}
PILOT3_SHARE = 0.895          # 0.795 under R2.2, 0.874 under R3, 0.901 under R4
PILOT3_NAMING_SHARE = 0.883   # the tiebreaker; 0.877 under R4
# R4-7: the rows R3 refused as conflicts that are a fibreglass frame with
# hardware of another material, and are read as fibreglass again.  R5 took the
# canopy row back out: a canopy support is frame, not hardware, and R4's list
# made `Aluminium frame with steel canopy poles` lose its steel.
PILOT3_HARDWARE_ROWS = (
    "Fibreglass (steel pegs)",
    "shock-corded fibreglass with aluminium ferrules",
)
# The five rows an "aluminium only" filter loses, and why each one is not a
# record of an aluminium frame.
PILOT3_ALUMINIUM_CONFLICTS = {
    "TPU inflatable air beams (+ aluminium living-room bar)": 4,
    "DuraAir PVC-free air tubes + aluminium poles": 1,
}


class AValueNamingTwoMaterialsIsAConflict(unittest.TestCase):
    """R3-1, on the function the entry point calls."""

    maxDiff = None

    def test_two_material_words_in_one_value_are_not_a_reading(self) -> None:
        for value, kinds in (
            ("Fibreglass (plus four 16 mm steel upright poles)", ["fibreglass", "steel"]),
            ("Fiberglass 8.5 mm + steel", ["fibreglass", "steel"]),
            ("Fiberglass 11 mm plus steel 16 mm (maker)", ["fibreglass", "steel"]),
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_conflict(value), kinds)
                item = normalize_material(value)
                # Left as recorded: no normalised value, no filter membership,
                # and the raw string still on the row for the buyer to read.
                self.assertFalse(item["normalized"])
                self.assertEqual(item["value"], "")
                self.assertEqual(item["refused"], MATERIAL_CONFLICT_KIND)
                self.assertEqual(item["names"], kinds)
                self.assertEqual(item["raw"], value)

    def test_a_material_that_belongs_to_a_part_is_not_a_second_frame_material(self) -> None:
        """R4-7. Three of R3's eighteen conflicts are hardware, not a frame.

        R3 measured the eighteen refusals as a gain and did not measure the
        cost: thirteen fibreglass rows left the buyer's filter, at least three of
        them wrongly. `poles`, `beams` and `bar` are deliberately not part words
        -- a second material in a pole is a second frame material, and those
        rows stay refused.
        """
        for value in PILOT3_HARDWARE_ROWS:
            with self.subTest(value=value):
                self.assertEqual(material_value_conflict(value), [])
                self.assertEqual(normalize_material(value)["value"], "fibreglass")
        for value in (
            "Fibreglass (plus four 16 mm steel upright poles)",
            "TPU inflatable air beams (+ aluminium living-room bar)",
            "DuraAir PVC-free air tubes + aluminium poles",
            # R5: a canopy, an awning and a support are frame. R4's list read
            # `Aluminium frame with steel canopy poles` as aluminium alone and
            # `aluminium main poles, fibreglass supports` as aluminium alone --
            # the part word won on first sight and never looked further.
            "laminated fibreglass + steel (canopy supports)",
            "Aluminium frame with steel canopy poles",
            "fibreglass canopy frame and aluminium main arch",
            "aluminium main poles, fibreglass supports",
        ):
            with self.subTest(value=value):
                self.assertNotEqual(material_value_conflict(value), [])
        # A value whose only material stands in a part is still a record of it:
        # nothing else is on offer.
        self.assertEqual(normalize_material("Steel pegs")["value"], "steel")

    def test_an_inflatable_frame_and_a_material_are_two_things(self) -> None:
        # The case the item opens with, and the one a "two material tokens" rule
        # on its own does not catch: `TPU` is not in the dictionary, so this
        # value names one material and was read as aluminium.  It is a tent with
        # no poles and a metal bar over the living area.
        value = "TPU inflatable air beams (+ aluminium living-room bar)"
        self.assertEqual(material_value_conflict(value), ["aluminium", "air-frame"])
        self.assertFalse(normalize_material(value)["normalized"])

    def test_a_value_naming_one_material_still_reads(self) -> None:
        # The guard must not become a second way to lose a column.
        for value, expected in (
            ("Fibreglass", "fibreglass"),
            ("Aluminium (DAC)", "aluminium"),
            ("7001 T6 Aluminium", "aluminium"),
            ("Duratec fibreglass", "fibreglass"),
        ):
            with self.subTest(value=value):
                self.assertEqual(normalize_material(value)["value"], expected)

    def test_a_conflicted_value_is_not_rescued_from_the_model_name(self) -> None:
        # A row whose field says two things is not a row with no record, so the
        # model-name path may not fill it in -- which would put the row back in
        # exactly one of the two buckets, chosen by the name this time.
        item = normalize_material(
            "Fiberglass 8.5 mm + steel", "Pinguin Tornado 4 Duralu"
        )
        self.assertFalse(item["derived_from_name"])
        self.assertEqual(item["value"], "")


class AColumnIsDecidedByWhatCanBeRead(unittest.TestCase):
    """R3-2: the share, and the token limit as a tiebreaker."""

    maxDiff = None

    def test_the_share_counts_what_the_dictionary_read(self) -> None:
        values = [
            "Aluminium anodised #7001 T6 (telescopic centre pole)",   # read, 7 tokens
            "DAC Featherlite NSL TH72M, green anodizing",             # read, 6 tokens
            "Fibreglass", "fibreglass", "Steel", "Aluminium (DAC)",   # read, short
            "Fiber Glass",                                            # not read
        ]
        evidence = material_column_evidence(values)
        self.assertEqual(evidence["readable"], 6)
        self.assertEqual(evidence["naming"], 4)
        # The verdict is made on 6/7, not on 4/7.  Under R2.2 the same column
        # scored 0.571 and this one would have passed; the column that did not
        # was the third pilot's, at 0.795 against a readable 0.962.
        self.assertGreater(evidence["share"], evidence["naming"] / evidence["non_empty"])
        self.assertTrue(evidence["material"])

    def test_prose_that_reads_high_is_still_refused_by_the_tiebreaker(self) -> None:
        # Twelve frame descriptions, eleven of which the dictionary reads a
        # material out of.  On the readable share alone this is a material
        # column at 0.917.  What refuses it is the token limit, applied to what
        # was read: one value in eleven is short enough to be a material value.
        evidence = material_column_evidence(buyer_table_fixture.TEXT_VALUES["frame"])
        self.assertGreaterEqual(evidence["share"], MATERIAL_COLUMN_SHARE)
        self.assertLess(evidence["naming_share"], MATERIAL_COLUMN_SHARE)
        self.assertFalse(evidence["material"])

    def test_a_column_mostly_refused_cannot_become_a_material_column(self) -> None:
        # Dropping is not deleting.  A column of forty denials and two readings
        # would score 1.00 on what survived the drop; `scored_share` keeps the
        # decision on a majority of what the column actually holds.
        values = ["no aluminium poles at all"] * 40 + ["Fibreglass", "Steel"]
        evidence = material_column_evidence(values)
        self.assertEqual(evidence["readable"], 2)
        self.assertEqual(evidence["share"], 1.0)
        self.assertLess(evidence["scored_share"], MATERIAL_COLUMN_SHARE)
        self.assertFalse(evidence["material"])


class ANegationOrAComparisonIsNotARecord(unittest.TestCase):
    """R3-3, the half of it that can be separated honestly."""

    maxDiff = None

    # "not aluminium", and three more denials in the languages in scope.
    NEGATIONS = ("\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439", "no aluminium poles", "not steel", "ohne Stahl")
    # "more expensive than fibreglass", and two more comparisons.
    COMPARISONS = (
        "\u0434\u043e\u0440\u043e\u0436\u0447\u0435 \u0437\u0430 \u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e", "lighter than aluminium",
        "stronger than fibreglass",
    )

    def test_a_negation_does_not_normalise_to_the_material_it_denies(self) -> None:
        for value in self.NEGATIONS:
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "negation")
                item = normalize_material(value)
                self.assertFalse(item["normalized"])
                self.assertEqual(item["refused"], "negation")

    def test_a_comparison_does_not_normalise_to_the_material_it_compares_with(self) -> None:
        for value in self.COMPARISONS:
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "comparison")
                self.assertFalse(normalize_material(value)["normalized"])

    def test_a_column_of_comparisons_is_not_a_material_column(self) -> None:
        # The auditor's live case: twenty rows of "more expensive than
        # fibreglass" qualified as a material column at 1.00 and offered the
        # buyer a fibreglass filter over a column about price.
        evidence = material_column_evidence(["\u0434\u043e\u0440\u043e\u0436\u0447\u0435 \u0437\u0430 \u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e"] * 20)
        self.assertEqual(evidence["refused"], 20)
        self.assertEqual(evidence["scored"], 0)
        self.assertEqual(evidence["share"], 0.0)
        self.assertFalse(evidence["material"])

    def test_this_projects_provenance_idiom_is_not_a_denial(self) -> None:
        """R4-2. `not published` is how this project writes provenance.

        R3's marker matched a standalone `no` / `not` / `\u043d\u0435` / `\u0431\u0435\u0437` anywhere in
        the value, so `Aluminium (grade not published)` was refused and every
        row of a column written that way was described to the buyer as denying
        or comparing a material -- false about all of them. Measured over this
        project's own data, the marker fired on 203 of the 204-row table's
        values across eight of its twenty-one columns, and on 50 of the 515-row
        census's cells; after R4-2 it fires on none of either.
        """
        for value, material in (
            ("Aluminium (grade not published)", "aluminium"),
            ("Fibreglass (diameter not published)", "fibreglass"),
            ("Steel (grade not stated)", "steel"),
            ("Fiberglass; the maker does not publish a diameter", "fibreglass"),
            ("Aluminium, no denier published", "aluminium"),
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "")
                self.assertEqual(normalize_material(value)["value"], material)
        # R5: and the same idiom with the material *after* it. This is the
        # single most repeated free-text value in this project -- 1032
        # occurrences -- and R4 refused every one of them, on the argument that
        # the forward relation made an idiom list unnecessary.
        for value, material in (
            ("Grade not published: aluminium", "aluminium"),
            ("\u043d\u0435 \u043e\u043f\u0443\u0431\u043b\u0456\u043a\u043e\u0432\u0430\u043d\u043e: \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439", "aluminium"),
            ("\u043c\u0430\u0440\u043a\u0430 \u043d\u0435 \u0432\u043a\u0430\u0437\u0430\u043d\u0430 \u2014 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439", "aluminium"),
            # A negation that stands after a material is still not a denial when
            # what it denies is the record: `the aluminium is unpainted`.
            ("\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 \u043d\u0435 \u0444\u0430\u0440\u0431\u043e\u0432\u0430\u043d\u0438\u0439", "aluminium"),
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "")
                self.assertEqual(normalize_material(value)["value"], material)
        # This project's own row. What is free of PVC is the tube, so `free`
        # reaches backward and never forward; the row is a conflict between an
        # air frame and an aluminium pole, which is what it says, and not a
        # denial of aluminium.
        pvc = "DuraAir PVC-free air tubes + aluminium poles"
        self.assertEqual(material_value_marker(pvc), "")
        self.assertEqual(material_value_conflict(pvc), ["aluminium", "air-frame"])
        # And a denial is still a denial: the material has to stand after it --
        # or, for a predicative negation, immediately before it. R5 added the
        # backward reach and three languages: R4 read all eight of the second
        # group as records of the material they deny.
        for value in (
            "no aluminium poles", "\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439", "not steel",
            "ohne Stahl",
            "aluminium free", "aluminium-free frame",
            "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u044e \u043d\u0435\u043c\u0430\u0454", "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 \u2014 \u043d\u0456",
            "not made of aluminium", "nicht Aluminium", "sans aluminium",
            "geen aluminium",
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "negation")
                self.assertFalse(normalize_material(value)["normalized"])
        # A twenty-row column of the provenance idiom is read again. Under R3
        # it scored 0, readable 0, refused 20, share 0.0, and every row was
        # described to the buyer as denying or comparing a material.
        evidence = material_column_evidence(
            ["Aluminium (grade not published)"] * 20
        )
        self.assertEqual(evidence["refused"], 0)
        self.assertEqual(evidence["scored"], 20)
        self.assertEqual(evidence["readable"], 20)
        self.assertEqual(evidence["share"], 1.0)
        # Whether it is then a *material column* is a different rule, and this
        # spelling still fails it: four tokens is longer than a material value,
        # so the column reads as prose that mentions a material. That is the
        # <=3-token tiebreaker doing what its own comment says, not the marker,
        # and R4-2 is not claimed to have moved it. The same idiom in three
        # tokens is a material column.
        self.assertEqual(evidence["naming"], 0)
        self.assertFalse(evidence["material"])
        shorter = material_column_evidence(["Aluminium (not published)"] * 20)
        self.assertEqual(shorter["readable"], 20)
        self.assertEqual(shorter["naming"], 20)
        self.assertTrue(shorter["material"])

    def test_a_value_naming_only_an_inflatable_frame_has_its_own_marker(self) -> None:
        """R4-10. `air-frame` is a kind this package knows, not a missing spelling."""
        for value in (
            "Air beams (Easy Air inflatable frame)",
            "AirBeam (inflatable beams, no poles)",
            "TPU inflatable air tubes (no rigid poles)",
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "air-frame")
                item = normalize_material(value)
                self.assertFalse(item["normalized"])
                self.assertEqual(item["refused"], "air-frame")

    def test_an_ordinary_spec_is_not_read_as_a_negation(self) -> None:
        # The marker vocabulary is words that carry the marker on their own. A
        # preposition would refuse half a real column.
        for value in (
            "Fibreglass 8.5 mm", "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 7001", "Aluminium (DAC)", "Duratec",
        ):
            with self.subTest(value=value):
                self.assertEqual(material_value_marker(value), "")


class AColourwayColumnIsStillTakenAsAMaterialColumn(unittest.TestCase):
    """R3-3, the half this round did **not** fix, asserted rather than hidden.

    A colourway column -- `Steel Blue`, `Aluminium Silver`, `Durawrap Grey` --
    is a majority of short values each of which names a material, which is the
    definition of a material column that this package decided on and measured.
    Nothing structural tells it apart from `Fibreglass 8.5 mm`: the material word
    is short, it is what the value leads with, and the residue is a single word
    in both cases.

    R3 proposed two remedies and R4-9 corrects the arithmetic under the first of
    them. R3's rationale said this project records **three** colourway
    `duplicate-of` corrections. It records **one**: RES-014, `Blacktail 4 - Warm
    Olive` collapsed into `Blacktail 4 - Vetiver`. RES-015 and RES-016 are
    spelling collapses -- `Topeka`/`4` against `Topeka 4`, `Robson 3`/`PRO`
    against `Robson 3 Pro` -- and neither names a colour. Same species of number
    as the `288` the citation rule was written to catch, and it inflated the
    proposal threefold.

    What a one-correction vocabulary can buy, stated so nobody has to rediscover
    it: two colour words, `Vetiver` and `Warm Olive`. Neither collides with a
    material word, so a vocabulary derived from this project's own corrections
    would not have separated the column above -- `Steel Blue`, `Aluminium
    Silver` and `Durawrap Grey` all survive it untouched. The remedy that would
    have worked here is the second one R3 proposed: ask the buyer once about a
    column the content rule took whose own label does not say material. Delete
    this test when one of them ships.
    """

    maxDiff = None

    COLOURWAYS = ["Steel Blue", "Aluminium Silver", "Durawrap Grey", "Warm Olive"]
    #: Every colour word this project's `duplicate-of` corrections yield.
    COLOUR_VOCABULARY = ("Vetiver", "Warm Olive")

    def test_the_fault_is_still_here(self) -> None:
        evidence = material_column_evidence(self.COLOURWAYS)
        self.assertTrue(evidence["material"])
        self.assertEqual(evidence["share"], 0.75)
        self.assertGreaterEqual(evidence["naming_share"], MATERIAL_COLUMN_SHARE)

    def test_the_round_did_not_move_it(self) -> None:
        # It is not made worse either: the conflict rule does not fire on these,
        # so no colourway is quietly reclassified.
        for value in self.COLOURWAYS:
            with self.subTest(value=value):
                self.assertEqual(material_value_conflict(value), [])

    def test_the_proposed_colour_vocabulary_would_not_have_separated_it(self) -> None:
        # R4-9. The corrected arithmetic, as an assertion rather than a sentence.
        for colour in self.COLOUR_VOCABULARY:
            with self.subTest(colour=colour):
                self.assertEqual(material_value_conflict(colour), [])
        survivors = [
            value for value in self.COLOURWAYS
            if not any(colour in value for colour in self.COLOUR_VOCABULARY)
        ]
        self.assertEqual(
            survivors, ["Steel Blue", "Aluminium Silver", "Durawrap Grey"]
        )
        self.assertTrue(material_column_evidence(survivors)["material"])


class ADashChainIsNotACapacityRange(unittest.TestCase):
    """R3-4."""

    maxDiff = None

    def test_a_dash_chain_is_refused_and_named(self) -> None:
        reading = parse_capacity_range_detail("Coleman Instant Tent 4-6-8 person")
        self.assertIsNone(reading["range"])
        self.assertEqual(reading["refusals"], [CAPACITY_RANGE_REFUSED_DASH_CHAIN])
        # R2.2 read the last pair and rebanded the row to `adjacent-upper`.
        self.assertIsNone(parse_capacity_range("Coleman Instant Tent 4-6-8 person"))

    def test_a_descending_pair_is_refused(self) -> None:
        # R2.2 swapped the bounds and gave (2, 4), which is the target band.
        reading = parse_capacity_range_detail("Pop-Up 4-2 person")
        self.assertIsNone(reading["range"])
        self.assertEqual(reading["refusals"], [CAPACITY_RANGE_REFUSED_DESCENDING])

    def test_two_ranges_in_one_note_are_refused_rather_than_halved(self) -> None:
        for note, candidates in (
            # The R3 fixture: no capacity keyword, so only the second pattern
            # ever ran, and it found both pairs.
            ("sold as 4-6 person and as 6-8 person", [(4, 6), (6, 8)]),
            # R4-1: one spelling for each pattern. R3 broke out of the loop
            # after the first pattern that matched anything, so it read (4, 6)
            # and recorded no refusal -- and a tent whose maker states 4-6 left
            # the buyer's target band because a second range appeared elsewhere
            # in the same note.
            (
                "stated capacity range 4-6 person; also sold as 6-8 person",
                [(4, 6), (6, 8)],
            ),
            ("4-6 person and capacity range 6-8", [(6, 8), (4, 6)]),
        ):
            with self.subTest(note=note):
                reading = parse_capacity_range_detail(note)
                self.assertIsNone(reading["range"])
                self.assertIsNone(parse_capacity_range(note))
                self.assertIn(
                    CAPACITY_RANGE_REFUSED_TWO_RANGES, reading["refusals"]
                )
                # Both candidates are reported, so a reader can see what the
                # note said.
                self.assertEqual(reading["candidates"], candidates)

    def test_a_plain_range_still_reads(self) -> None:
        for note, expected in (
            ("stated capacity range 2-3 person", (2, 3)),
            ("tile states 1-2 person capacity", (1, 2)),
            ("stated capacity range 3-4 osoby", (3, 4)),
            # A band gloss beside the statement is not a second range: it carries
            # no capacity word, which is the rule that has been there since R2.
            (
                "stated capacity range 6-8 person; \u0441\u043c\u0443\u0433\u0430 adjacent-upper "
                "(\u043d\u0430 5\u20136)",
                (6, 8),
            ),
        ):
            with self.subTest(note=note):
                self.assertEqual(parse_capacity_range(note), expected)


class GapClosureFollowsTheCensusBrandAliases(unittest.TestCase):
    """R3-6, R3-7 and R3-9 on the closure rule."""

    maxDiff = None

    GAP = {
        "gap_id": "GAP-COR-003", "kind": "range", "brand": "Hilleberg",
        "model": "Keron", "generation": "", "decision_id": "D-022",
        "display": "Hilleberg Keron",
    }

    @staticmethod
    def row(brand: str, model: str, **over: str) -> dict[str, str]:
        row = {
            "Brand": brand, "Model": model, "Generation": "",
            "Catalogue ID": "CAT-A", "Status": "in-class-candidate",
            "Category fit": "inside",
        }
        row.update(over)
        return row

    def test_a_candidate_brand_spelling_leaves_the_gap_open_with_a_note(self) -> None:
        # The audit's case: rewrite the census's Hilleberg rows to the catalogue
        # spelling `Hilleberg AB` and closure stops seeing them under the gap's
        # own brand. R3 hopped the spelling and closed the gap; but this package
        # records such a pair as `candidate` / `needs-review` in its own alias
        # table, and a gap under `Terra` would close against both `Terra Nova`
        # and `Terra Incognita`, two real and distinct brands in this census.
        # R4-6: the rows are found and named, and the gap stays open.
        result = close_range_gaps(
            [dict(self.GAP)], [self.row("Hilleberg AB", "Keron 4")]
        )
        self.assertEqual(result["closed"], [])
        # R5: the spelling scanned and the number of rows under it that carry
        # the family's tokens. R4 named every such row and then rejected it,
        # which on this census is a roster that is always empty and a branch
        # that always continues.
        self.assertEqual(result["alias_brands_used"], ["Hilleberg AB"])
        self.assertEqual(result["open"][0]["alias_brands_scanned"], ["Hilleberg AB"])
        self.assertEqual(result["open"][0]["alias_candidate_rows"], 1)
        self.assertEqual(result["open"][0]["reason"], RANGE_GAP_ALIAS_CANDIDATE_ONLY)

    def test_two_distinct_brands_under_one_prefix_do_not_close_each_other(self) -> None:
        # The pair the audit named. Both are found, neither closes the gap.
        gap = dict(self.GAP, brand="Terra", model="Nomad", display="Terra Nomad")
        result = close_range_gaps(
            [gap],
            [self.row("Terra Nova", "Nomad 3"), self.row("Terra Incognita", "Nomad 5")],
        )
        self.assertEqual(result["closed"], [])
        self.assertEqual(
            result["alias_brands_used"], ["Terra Incognita", "Terra Nova"]
        )
        self.assertEqual(result["open"][0]["alias_candidate_rows"], 2)

    def test_the_gaps_own_brand_still_closes_it(self) -> None:
        result = close_range_gaps(
            [dict(self.GAP)], [self.row("Hilleberg", "Keron 4")]
        )
        self.assertEqual([item["gap_id"] for item in result["closed"]], ["GAP-COR-003"])
        self.assertEqual(result["alias_brands_used"], [])

    def test_an_unrelated_brand_is_not_merged(self) -> None:
        # The alias candidates are the package's own conservative token-prefix
        # pairs, not a substring match.
        result = close_range_gaps(
            [dict(self.GAP)], [self.row("Hilltop", "Keron 4")]
        )
        self.assertEqual(result["closed"], [])
        self.assertEqual(result["alias_brands_used"], [])

    def test_an_undecidable_gap_says_so(self) -> None:
        # R3-7. A family whose name carries no distinctive token cannot be
        # decided by this rule at all; to a reader it looked like an ordinary
        # open gap, which asks them to go and find a family the rule could not
        # have recognised if they had.
        gap = dict(self.GAP, model="Tent", display="Hilleberg Tent")
        result = close_range_gaps([gap], [self.row("Hilleberg", "Keron 4")])
        self.assertEqual(len(result["indeterminate_gaps"]), 1)
        self.assertTrue(result["open"][0]["indeterminate"])
        self.assertIn(
            "no distinctive token", result["indeterminate_gaps"][0]["reason"]
        )

    def test_rows_scanned_and_rows_examined_are_two_numbers(self) -> None:
        # R3-9. Under R2.2 both censuses below reported `examined: 0`, and the
        # gap's reason -- "no census row of this brand carries the family's
        # distinctive tokens" -- was the same sentence for both. One of them has
        # nothing of the brand in it; the other has eight rows the token filter
        # walked past.
        empty = close_range_gaps([dict(self.GAP)], [self.row("Nordisk", "Oppland 3")])
        self.assertEqual(empty["candidate_rows_scanned"], 0)
        self.assertEqual(empty["candidate_rows_examined"], 0)
        many = close_range_gaps(
            [dict(self.GAP)],
            [self.row("Hilleberg", f"Anjan {index}") for index in range(8)],
        )
        self.assertEqual(many["candidate_rows_scanned"], 8)
        self.assertEqual(many["candidate_rows_examined"], 0)


class AOneRowColumnSaysWhyItIsNotMaterial(unittest.TestCase):
    """R3-8, and R4-8: the three shapes of it R3 stayed silent about."""

    maxDiff = None

    @staticmethod
    def notes(values: list[str]) -> dict[str, str]:
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES, {"pole-material": values}, clear=False
        ):
            with tempfile.TemporaryDirectory() as raw:
                return project_notes(prepare_project(
                    Path(raw), fields=MATERIAL_FIELDS_TEXT, models=MATERIAL_MODELS,
                    unknown=MATERIAL_UNRECORDED,
                ))

    @staticmethod
    def one_value(value: str) -> list[str]:
        values = [""] * len(MATERIAL_VALUES_TEXT_SHAPED)
        values[0] = value
        return values

    def test_a_single_recorded_value_is_reported_whatever_it_says(self) -> None:
        # A finalists-only or re-buy table can hold one recorded value. It stays
        # refused -- one value is not a majority of anything, and a column's
        # meaning decided on one word is the fault `MATERIAL_COLUMN_MIN_NAMING`
        # exists for -- and the refusal is a line the buyer can read.
        #
        # R4-8: all four shapes, not the one the R3 fixture used. R3 reported a
        # one-row column only when its single value was readable, which
        # contradicted the sentence in its own comment ("whatever that value
        # says") and left three shapes as silent as before.
        for value, readable in (
            ("Aluminium (DAC)", 1),                                  # read
            ("Fiber Glass", 0),                                      # unreadable
            ("no aluminium poles", 0),                               # refused
            ("Fibreglass (plus four 16 mm steel upright poles)", 0),  # conflicting
        ):
            with self.subTest(value=value):
                output = table_over(self.notes(self.one_value(value)))
                self.assertNotIn("pole-material", output["material_columns"])
                single = output["material_columns_single_value"]["pole-material"]
                self.assertEqual(single["non_empty"], 1)
                self.assertEqual(single["readable"], readable)
                self.assertEqual(single["minimum"], 2)
        pipeline_measurement(
            "a one-row column says why it cannot be a material column",
            entry_point="build_category_table.py",
            project=FIXTURE_PROJECT, real_project=False,
            given=self.notes(self.one_value("Fiber Glass")),
            mutated=self.notes(self.one_value("Fiber Glass") [:1] + ["Steel"] + [""] * (len(MATERIAL_VALUES_TEXT_SHAPED) - 2)),
            mutation=(
                "a second recorded value: one cannot be a majority of anything and "
                "two can"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns_single_value",),
        )


class TheFreezeGateStopsBlockingOnAMissingMarker(unittest.TestCase):
    """R3-5.

    `capacity-range-marker-missing` blocked the freeze gate on the untouched
    third pilot for all nine of its range rows -- three of which already agree
    with the band the rule would give them -- and the only thing that writes the
    marker is `merge_route_reports.py`.  A reader who hit the block had one way
    out: re-run the whole merge.

    The other option the work order offered was to accept a note that already
    states the range in readable form.  That is refused here: `low` and `high`
    are read out of the note, so *every* note that reaches this line states the
    range in readable form, and accepting on that condition would not weaken the
    check, it would delete it.  It warns instead.
    """

    maxDiff = None

    # An en dash, written as an escape: this package is ASCII.
    MARKER = re.compile(";? ?Capacity range \\(\\d+\u2013\\d+\\)[^|]*")

    def gate_project(self, root: Path, strip_marker: bool) -> Path:
        """A merged capacity-band project on disk, with or without the marker.

        R4-3: the gate this check names is the gate this check runs, and
        `_pipeline_acceptance` runs it -- this only prepares what it runs over.
        """
        from test_r2_range_gaps_materials_capacity_acceptance import (
            CapacityRangeMergeAcceptance,
        )
        from test_census_corrections_acceptance import managed_note

        project, _output = CapacityRangeMergeAcceptance.merge_with_note(
            self, root, model="Khan Villa",
            note="stated capacity range 4-6 person", band="target",
        )
        if strip_marker:
            # The merge wrote the marker; strip it back out, which is the state
            # every census written before the marker existed is in -- including
            # the real project's.
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            stripped = self.MARKER.sub("", content)
            self.assertNotEqual(stripped, content)
            inventory.write_text(stripped, encoding="utf-8")
        return project

    def test_a_missing_marker_warns_and_does_not_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            stripped = self.gate_project(root / "stripped", strip_marker=True)
            marked = self.gate_project(root / "marked", strip_marker=False)
            report = freeze_gate_over(stripped)
            census = report["gate_details"]["schema_four_census_contract"]
            self.assertNotIn("capacity-range-marker-missing", report["gate_issues"])
            self.assertIn("capacity-range-marker-missing", report["gate_warnings"])
            # Still reported, by name, so nothing is lost but the block.
            self.assertEqual(
                census["capacity_range_markers_missing"], ["Pinguin Khan Villa Duralu"]
            )
            pipeline_measurement(
                "a missing capacity range marker warns instead of blocking the gate",
                entry_point="validate_project.py --gate inventory-freeze",
                project=(
                    "a capacity-band project merged from one route report, with the "
                    "marker the merge wrote stripped back out"
                ),
                real_project=False,
                given=stripped, mutated=marked,
                mutation=(
                    "the marker the merge wrote left in place, which is every census "
                    "written after it existed"
                ),
                rows_seen=("gate_details", "schema_four_census_contract", "capacity_range_rows"),
                rows_fired_on=(
                    "gate_details", "schema_four_census_contract",
                    "capacity_range_markers_missing",
                ),
            )

    def test_a_band_that_ignores_the_range_still_blocks(self) -> None:
        # The check that has teeth keeps them: warning about a missing marker is
        # not warning about a band that contradicts the range. The merge rebands
        # the row, so the recorded band is put back the way the census had it.
        from _census_contract import validate_schema_four_census_contract
        from test_census_corrections_acceptance import managed_note
        from test_r2_range_gaps_materials_capacity_acceptance import (
            CapacityRangeMergeAcceptance,
        )

        with tempfile.TemporaryDirectory() as raw:
            project, _output = CapacityRangeMergeAcceptance.merge_with_note(
                self, Path(raw), model="Tornado 4",
                note="maker states capacity range 4-5 osob", band="adjacent-upper",
            )
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
            log = managed_note(project, "decision-log").read_text(encoding="utf-8")
        stale = content.replace(
            "| CAT-A | inside | out-of-class | target |",
            "| CAT-A | inside | out-of-class | adjacent-upper |",
            1,
        )
        stale = re.sub(r";? ?Capacity range \(\d+\u2013\d+\)[^|]*", "", stale)
        self.assertNotEqual(stale, content)
        report = validate_schema_four_census_contract(stale, log)
        self.assertIn("census-band-ignores-capacity-range", report["issues"])
        self.assertIn("capacity-range-marker-missing", report["warnings"])
        self.assertNotIn("capacity-range-marker-missing", report["issues"])


# ---------------------------------------------------------------------------
# The measurements: the third pilot, through the shipped entry points.
# ---------------------------------------------------------------------------
PROBE = r"""
(function(){
  const K=%(column)s;
  hidex=false;
  const out={rows:ROWS.length};
  const C=COLS.find(c=>c.k===K);
  out.distinct=distinct(K);
  for(const k in filt)delete filt[k];
  el('q').value='';
  render();
  out.notices=el('notices').innerHTML;
  // Every row whose recorded value the page could not turn into a filter value:
  // unread, naming two materials, or denying one.
  out.rowsNoFilterValueReaches=ROWS.filter(r=>{const raw=r._raw[K];
    return raw!=null&&raw!==''&&!(r._norm&&Object.prototype.hasOwnProperty.call(r._norm,K))}).length;
  filt[K]={eq:'aluminium'};
  render();
  out.equalityAluminium=ROWS.filter(pass).length;
  out.aluminiumCells=ROWS.filter(pass).map(r=>String(r._raw[K]||''));
  // The conflicted spellings are still findable by the word printed in the cell,
  // which is what a buyer types; they are simply not in the aluminium bucket.
  out.conflictReachable={};
  %(conflicts)s.forEach(t=>{
    for(const k in filt)delete filt[k];
    filt[K]={txt:t}; el('q').value='';
    out.conflictReachable[t]=ROWS.filter(pass).length;});
  for(const k in filt)delete filt[k]; el('q').value='';
  render();
  return JSON.stringify(out);
})()
"""


class TheThirdPilotThroughTheBuyerTable(unittest.TestCase):
    """R3-1, R3-2, R3-3 and R3-8 over the buyer's own 204 rows."""

    maxDiff = None

    @staticmethod
    def real_notes() -> dict[str, str]:
        return project_notes(real_project_path())

    def build_real(self, root: Path) -> tuple[Path, dict[str, Any]]:
        source = real_project_path()
        project = copy_project(source, root)
        return project, build_table(project)

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_the_conflicts_leave_the_material_buckets(self) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.build_real(Path(raw))
        self.assertEqual(output["rows"], REAL_ROWS)
        summary = output["material_columns"][REAL_MATERIAL_COLUMN]
        for key, expected in PILOT3_MATERIAL.items():
            with self.subTest(count=key):
                self.assertEqual(summary[key], expected)
        self.assertEqual(sum(PILOT3_MATERIAL.values()), REAL_ROWS)
        self.assertEqual(summary["matched"], PILOT3_MATCHED)
        # What the buyer's "aluminium only" filter used to return, and what it
        # returns now: five of those sixty rows record a value naming two frame
        # kinds, four of them tents with no poles at all.
        self.assertEqual(
            PILOT3_MATCHED_BEFORE["aluminium"] - PILOT3_MATCHED["aluminium"],
            sum(PILOT3_ALUMINIUM_CONFLICTS.values()),
        )
        for spelling in PILOT3_ALUMINIUM_CONFLICTS:
            with self.subTest(spelling=spelling):
                self.assertIn(spelling, summary["conflicting_values"])
        # R4-7: three of R3's eighteen conflicts are a frame of one material
        # with hardware of another, and are a reading again.
        for spelling in PILOT3_HARDWARE_ROWS:
            with self.subTest(spelling=spelling):
                self.assertNotIn(spelling, summary["conflicting_values"])
        pipeline_measurement(
            "a value naming two materials is a conflict, not a reading",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=self.real_notes(),
            mutated=notes_with(self.real_notes(), {" + steel": ""}),
            mutation=(
                "` + steel` struck out of the five rows recorded that way: each names "
                "one material where it named two"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns", REAL_MATERIAL_COLUMN, "conflicting"),
        )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_the_share_and_the_tiebreaker_on_the_real_column(self) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.build_real(Path(raw))
        evidence = output["material_columns"][REAL_MATERIAL_COLUMN]["evidence"]
        self.assertEqual(evidence["share"], PILOT3_SHARE)
        self.assertEqual(evidence["naming_share"], PILOT3_NAMING_SHARE)
        # 181 of 185 values are scored; the four dropped name an inflatable
        # frame, which is a frame kind and not a pole material.
        self.assertEqual(evidence["scored"], 181)
        self.assertEqual(evidence["readable"], 162)
        self.assertEqual(evidence["naming"], 143)
        self.assertTrue(evidence["material"])
        pipeline_measurement(
            "a material column is decided by what the dictionary can read",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=self.real_notes(),
            mutated=notes_with(self.real_notes(), {"glass": "gwass"}),
            mutation=(
                "`glass` respelled: the column drops under the share a material "
                "column needs, and stops reporting a readable count at all"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns", REAL_MATERIAL_COLUMN, "readable"),
        )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_the_refused_values_are_dropped_and_named_by_marker(self) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.build_real(Path(raw))
        summary = output["material_columns"][REAL_MATERIAL_COLUMN]
        self.assertEqual(summary["refused"], PILOT3_MATERIAL["refused"])
        # R4-2: not one value of this project's own 204-row table, and not one
        # of its 515 census rows, carries a negation or a comparison any more.
        # R3's marker matched a standalone `no` / `not` / `\u043d\u0435` anywhere in the
        # value and fired on 203 values of this table and 50 of the census --
        # `Aluminium (grade not published)` among them.  All four values refused
        # here name an inflatable frame, which is a frame kind this package
        # knows and not a denial of anything.
        self.assertEqual(sorted(summary["refused_by_marker"]), ["air-frame"])
        self.assertEqual(
            summary["refused_values"],
            [
                "Air beams (Easy Air inflatable frame)",
                "AirBeam (inflatable beams, no poles)",
                "TPU inflatable air tubes (no rigid poles)",
            ],
        )
        # They are no longer counted among the spellings the dictionary is
        # missing: telling a reader to add them would be telling them to record
        # the opposite of what the source wrote.
        for spelling in summary["refused_values"]:
            with self.subTest(spelling=spelling):
                self.assertNotIn(spelling, summary["unreadable_values"])
        pipeline_measurement(
            "a negated or compared value is dropped before the column is scored",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=self.real_notes(),
            mutated=notes_with(
                self.real_notes(),
                {"| M-036 | F-02 | material | Fiberglass |":
                 "| M-036 | F-02 | material | \u043d\u0435 Fiberglass |"},
            ),
            mutation=(
                "one row's `Fiberglass` recorded as `\u043d\u0435 Fiberglass`: the "
                "material word stays and the value now denies it"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns", REAL_MATERIAL_COLUMN, "refused"),
        )

    #: The mutation of the one-row-column check: one model's folded-size fact,
    #: recorded nowhere in this project for any of its 204 rows, given a value
    #: for exactly one model. The value is a set of dimensions, which the
    #: dictionary reads no material out of.
    ONE_ROW_COLUMN = {
        "| M-001 | F-14 | unknown | \u0441\u043c | unknown |":
            "| M-001 | F-14 | 60 x 25 x 25 | \u0441\u043c | verified-primary |",
    }

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_no_column_of_the_real_table_holds_exactly_one_value(self) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.build_real(Path(raw))
        self.assertEqual(output["material_columns_single_value"], {})
        pipeline_measurement(
            "a one-row column says why it cannot be a material column",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=self.real_notes(),
            mutated=notes_with(self.real_notes(), self.ONE_ROW_COLUMN),
            mutation=(
                "one recorded value in `F-14`, unrecorded for all 204 rows, and "
                "unreadable -- three of the four shapes R3 stayed silent about"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns_single_value",),
        )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    @unittest.skipUnless(node_available(), "node is needed to execute the page")
    def test_the_page_shows_the_buyer_the_conflicts(self) -> None:
        """Executed, not read: what the buyer sees and what a click returns."""
        import json as _json

        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            project, output = self.build_real(Path(raw))
            summary = output["material_columns"][REAL_MATERIAL_COLUMN]
            seen = run_page(
                project / TABLE_NAME,
                PROBE % {
                    "column": _json.dumps(REAL_MATERIAL_COLUMN),
                    "conflicts": _json.dumps(list(PILOT3_ALUMINIUM_CONFLICTS)),
                },
            )
        self.assertEqual(seen["rows"], REAL_ROWS)
        # The click that mattered: 60 rows before this round, 55 now, and not one
        # of the five is a tent with an aluminium frame.
        self.assertEqual(seen["equalityAluminium"], PILOT3_MATCHED["aluminium"])
        for cell in seen["aluminiumCells"]:
            with self.subTest(cell=cell):
                self.assertNotIn(cell, PILOT3_ALUMINIUM_CONFLICTS)
        # The rows are not lost: the word printed in the cell still finds them.
        for spelling, count in PILOT3_ALUMINIUM_CONFLICTS.items():
            with self.subTest(spelling=spelling):
                self.assertEqual(seen["conflictReachable"][spelling], count)
        # And the page says, in words, what happened to them -- one clause per
        # marker after R4-10, because "deny or compare a material" was a false
        # statement about a row that names an inflatable frame.
        self.assertIn("name more than one material", seen["notices"])
        for marker, group in summary["refused_by_marker"].items():
            with self.subTest(marker=marker):
                self.assertIn(
                    f"{group['rows']} {MATERIAL_MARKER_SENTENCE[marker]}",
                    seen["notices"],
                )
        self.assertEqual(
            seen["rowsNoFilterValueReaches"],
            summary["unreadable"] + summary["conflicting"] + summary["refused"],
        )
        probe = PROBE % {
            "column": _json.dumps(REAL_MATERIAL_COLUMN),
            "conflicts": _json.dumps(list(PILOT3_ALUMINIUM_CONFLICTS)),
        }
        pipeline_measurement(
            "the page shows a buyer the rows no material filter can reach",
            entry_point=PAGE_ENTRY_POINT,
            project=str(source), real_project=True,
            probe=probe,
            given=self.real_notes(),
            mutated=notes_with(self.real_notes(), {" + steel": ""}),
            mutation=(
                "` + steel` struck out of five rows: rows no filter value could reach "
                "become rows one can"
            ),
            rows_seen=("rows",), rows_fired_on=("rowsNoFilterValueReaches",),
        )


class TheThirdPilotThroughTheMerge(unittest.TestCase):
    """R3-4, R3-6, R3-7 and R3-9 over the buyer's own census.

    The route the last two rounds called blocked.  It runs: the shipped repair
    tool over the archived reports, then the shipped merge over a copy of the
    project, with the project's own correction rows as the corrections file.
    """

    maxDiff = None

    #: The audit's own reproduction of R4-1, on the row it named. `KingCamp Khan
    #: Villa` states `4-6 person`, one spelling per capacity pattern away from a
    #: note that states two ranges. R3 read the first pattern's pair and stopped,
    #: so the row was rebanded target -> adjacent-upper with no refusal recorded.
    TWO_RANGES = staticmethod(rewrite_report_models(
        {"brand": "KingCamp", "model": "KingCamp Khan Villa 4-Season Bell Tent"},
        {"note": "stated capacity range 4-6 person; also sold as 6-8 person"},
    ))
    #: The audit's H8: this census's Hilleberg rows under the catalogue spelling
    #: `Hilleberg AB`, which the package records as a *candidate* alias.
    ALIAS_SPELLING = staticmethod(rewrite_report_models(
        {"brand": "Hilleberg", "model": "Keron 4"}, {"brand": "Hilleberg AB"},
    ))
    #: A removed family whose name carries no token the brand does not, so the
    #: closure rule cannot decide it at all.
    NO_DISTINCTIVE_TOKEN = staticmethod(lambda project, reports: (
        rewrite_report_models(
            {"brand": "Hilleberg", "model": "Keron"}, {"model": "Hilleberg"},
        )(project, reports),
        replace_literal({
            "| RES-003 | range | Hilleberg | Keron |":
                "| RES-003 | range | Hilleberg | Hilleberg |",
        })(project, reports),
    ))
    #: The same rows of the same brand, no longer carrying the family's token.
    TOKENS_REMOVED = staticmethod(rewrite_report_models(
        {"brand": "Hilleberg", "model": "Keron 4"}, {"model": "Kerron 4"},
    ))

    def setUp(self) -> None:
        if real_project_path() is None or real_route_reports_path() is None:
            self.skipTest(
                f"set {REAL_PROJECT_ENV} and {REAL_ROUTE_REPORTS_ENV}"
            )
        self.payload = merge_over()

    def test_the_census_states_no_range_this_rule_refuses(self) -> None:
        source = real_project_path()
        self.assertEqual(self.payload["capacity_range_refused"], [])
        # Nine rows state a range and every one of them still reads.
        self.assertEqual(len(self.payload["capacity_range_rows"]), 9)
        pipeline_measurement(
            "a dash chain or a second range refuses a capacity range",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None, mutated=self.TWO_RANGES,
            mutation=(
                "`Khan Villa`'s `4-6 person` note given a second range in the other "
                "pattern's spelling. That is the shape R3 could not see: it broke out "
                "of the loop after the first pattern that matched, so two ranges were "
                "refused only when the same pattern found both, and the R3 fixture "
                "used a note only the second pattern sees"
            ),
            rows_seen=("unique_models",),
            rows_fired_on=("capacity_range_refused",),
        )

    def test_gap_closure_needed_no_alias_hop_here(self) -> None:
        source = real_project_path()
        self.assertEqual(self.payload["range_gap_alias_brands_used"], [])
        # 3 closed, 10 open: the split the audit reported.
        self.assertEqual(len(self.payload["range_gaps_closed"]), 3)
        self.assertEqual(len(self.payload["range_gaps_open"]), 10)
        pipeline_measurement(
            "an unaccepted brand alias leaves a range gap open",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None, mutated=self.ALIAS_SPELLING,
            mutation=(
                "the two `Keron 4` rows under `Hilleberg AB`, a spelling this census "
                "records as a review candidate"
            ),
            rows_seen=("range_gap_candidate_rows_scanned",),
            rows_fired_on=("range_gap_alias_brands_used",),
        )

    def test_an_unaccepted_alias_no_longer_closes_a_gap(self) -> None:
        """R4-6, on the buyer's own census: what the hop now buys and does not.

        Under R3 this mutation left the census at 3 closed / 10 open, because
        the candidate hop closed GAP-COR-003 as though the two spellings had
        been confirmed the same brand.
        """
        mutated = merge_over(self.ALIAS_SPELLING)
        self.assertEqual(mutated["range_gap_alias_brands_used"], ["Hilleberg AB"])
        self.assertEqual(len(mutated["range_gaps_closed"]), 2)
        self.assertEqual(len(mutated["range_gaps_open"]), 11)
        gap = next(
            item for item in mutated["range_gaps_open"]
            if item["gap_id"] == "GAP-COR-003"
        )
        self.assertEqual(gap["alias_brands_scanned"], ["Hilleberg AB"])
        # Three rows of this census carry the family's tokens under the
        # unaccepted spelling. R4 named two of them and filed the third under
        # `rejected`, which sorted rows by an eligibility nobody can act on
        # until the spelling itself is confirmed.
        self.assertEqual(gap["alias_candidate_rows"], 3)
        self.assertIn("review candidate", gap["reason"])

    def test_no_gap_of_this_census_is_undecidable(self) -> None:
        source = real_project_path()
        self.assertEqual(self.payload["range_gaps_indeterminate"], [])
        self.assertTrue(
            all(not gap["indeterminate"] for gap in self.payload["range_gaps_open"])
        )
        pipeline_measurement(
            "an undecidable range gap is reported as undecidable",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None, mutated=self.NO_DISTINCTIVE_TOKEN,
            mutation=(
                "the removed family `Hilleberg Keron` renamed `Hilleberg Hilleberg`: "
                "no token its brand lacks"
            ),
            rows_seen=("range_gaps_open",),
            rows_fired_on=("range_gaps_indeterminate",),
        )

    def test_rows_scanned_is_much_larger_than_rows_examined(self) -> None:
        source = real_project_path()
        scanned = self.payload["range_gap_candidate_rows_scanned"]
        examined = self.payload["range_gap_candidate_rows_examined"]
        # The number the metric could not produce before. Every open gap of this
        # census says "no census row of this brand carries the family's
        # distinctive tokens"; 75 rows of those brands were looked at and 5 got
        # past the token filter, which is what makes that sentence a claim about
        # the filter rather than about the census.
        self.assertEqual(scanned, 75)
        self.assertEqual(examined, 5)
        self.assertGreater(scanned, examined)
        for gap in self.payload["range_gaps_open"]:
            with self.subTest(gap=gap["gap_id"]):
                self.assertIn("candidate_rows_scanned", gap)
        pipeline_measurement(
            "gap closure reports rows scanned and rows examined",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None, mutated=self.TOKENS_REMOVED,
            mutation=(
                "`Keron 4` recorded `Kerron 4`: still scanned, no longer carrying the "
                "family's token"
            ),
            rows_seen=("range_gap_candidate_rows_scanned",),
            rows_fired_on=("range_gap_candidate_rows_examined",),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
