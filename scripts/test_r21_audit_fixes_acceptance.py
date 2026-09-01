#!/usr/bin/env python3
"""Acceptance rules for fix round R2.1 -- what the R2 audit broke.

F1  The material pass never reached the real project.  It was gated on the
    column being inferred `cat`; the real field is declared `text` and would be
    inferred `text` anyway, so the pass ran over zero columns of the only real
    data available while its acceptance test rewrote the fixture field to `cat`.

F2  A `range` gap could be closed by something that is not a member of the
    family: an accessory, a row outside the category boundary, or a promoted
    mention -- a lead, which `references/route-report-schema.md` says can never
    make a brand `relevant-models-found`, and which under R2 could do exactly
    that by closing the gap that was withholding the status.

F3  The coverage line counted a recorded-but-unreadable value as a value seen,
    so a row the dictionary cannot read was invisible from both sides: it
    matched no filter and was not among the rows with no record.

F4  The rule those three keep needing.  Every check here is measured through the
    shipped entry point and records `pipeline_measurement`; see
    `references/project-structure.md`.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _census_contract import validate_schema_four_census_contract
from _census_corrections import (
    RANGE_GAP_CLOSER_LEAD, RANGE_GAP_CLOSER_OUTSIDE, RANGE_GAP_CLOSER_REJECTED_WARNING,
    RANGE_GAP_CLOSER_NO_PROVENANCE, RANGE_GAP_CLOSER_UNCHECKED,
    RANGE_GAP_NO_CANDIDATE, RANGE_GAP_ONLY_INELIGIBLE,
    close_range_gaps, range_gap_closer_refusal,
)
from _pipeline_acceptance import (
    MergeInputs, REAL_PROJECT_ENV, copy_project, freeze_gate_over, merge_over,
    notes_with, pipeline_measurement, project_notes, real_project_path,
    rewrite_report_models,
)
from _semantic_contract import (
    MATERIAL_ALUMINIUM, MATERIAL_COLUMN_SHARE, MATERIAL_FIBREGLASS,
    material_column_evidence, normalize_material, value_filter_report,
)
import test_buyer_table_acceptance as buyer_table_fixture
import test_census_corrections_acceptance as corrections_fixture
from test_buyer_table_acceptance import TABLE_NAME, build_table, prepare_project
from test_census_corrections_acceptance import corrections_file, resolution, route_report
from test_package9a_acceptance import managed_note, run_script
from test_r1_enumeration_completeness_acceptance import mention
from test_r2_range_gaps_materials_capacity_acceptance import (
    MATERIAL_UNRECORDED, UA_ALUMINIUM, UA_FIBREGLASS,
    UA_INFLATABLE, UA_OTHER, UA_STEEL,
)
from unittest import mock


# How the fixture that stands in for a real project is named in a measurement.
# It says out loud that it is a fixture, which is the fact `real_project=False`
# records and the fact R2.1's four fixture measurements never had to state.
FIXTURE_PROJECT = (
    "the motorcycle acceptance project, a fixture standing in for a real project"
)
# What the shipped entry point reports over the third pilot, as of this round.
# These are assertions, not prose: R2.1 reported them in a note and asserted only
# that the material pass "reached a column".
REAL_ROWS = 204
REAL_MATERIAL_COLUMN = "F-02::material"
REAL_UNREADABLE_ON_PILOT3 = [
    "Air beams (Easy Air inflatable frame)",
    "AirBeam (inflatable beams, no poles)",
    "Fiber Glass",
    "Fiber Glass Poles",
    "Glass fibre (Obelink sells a 'Napels 4 glasfiber boogstok' spare pole)",
    "TPU inflatable air tubes (no rigid poles)",
]

# A real material field's own vocabulary, transcribed from pilot 3's facts note:
# short values, several spellings of the same thing, and a handful nobody can
# read.  81 distinct spellings over 185 recorded values -- prose by any type
# inference, and a material column by everything it says.
REAL_MATERIAL_VALUES = [
    "Fiberglass", "fibreglass", "Fibreglass", "fiberglass", "Aluminium (DAC)",
    "Pressfit Al 7001", "Duratec fibreglass", "7001 T6 Aluminium", "Dural 7001 T6",
    "Steel", UA_ALUMINIUM, UA_FIBREGLASS, UA_STEEL, UA_OTHER,
]
# The spellings the dictionary cannot read, exactly as pilot 3 records them.
REAL_UNREADABLE_VALUES = [
    "Fiber Glass",
    "Fiber Glass Poles",
    "Glass fibre (Obelink sells a 'Napels 4 glasfiber boogstok' spare pole)",
    "AirBeam (inflatable beams, no poles)",
    "TPU inflatable air tubes (no rigid poles)",
    UA_INFLATABLE,
]
# A frame-description column: every value carries a material word, and not one of
# them is a material field's value.
FRAME_PROSE_VALUES = list(buyer_table_fixture.TEXT_VALUES["frame"])


class MaterialColumnIsDecidedFromContent(unittest.TestCase):
    """F1: what a column *says*, never what a type inference made of its shape."""

    maxDiff = None

    def test_a_text_shaped_column_of_real_spellings_is_a_material_column(self) -> None:
        evidence = material_column_evidence(REAL_MATERIAL_VALUES)
        self.assertTrue(evidence["by_content"])
        self.assertTrue(evidence["material"])
        self.assertGreaterEqual(evidence["share"], MATERIAL_COLUMN_SHARE)

    def test_a_frame_description_is_not_a_material_column(self) -> None:
        # Every one of these values contains a material word.  A share threshold
        # alone would take the column; what refuses it is that the material word
        # is not what the value is about.
        #
        # R3-2 moved which number says that.  `share` is now what the dictionary
        # can read, and the dictionary reads eleven of these twelve sentences --
        # 0.917, well over the threshold.  The tiebreaker is the \u22643-token limit,
        # applied to what was read: one value in eleven is short enough to be a
        # material value, 0.091, and the column is refused on that.  This is the
        # column that proves the two numbers had to be separated.
        evidence = material_column_evidence(FRAME_PROSE_VALUES)
        self.assertFalse(evidence["by_content"])
        self.assertFalse(evidence["material"])
        self.assertGreaterEqual(evidence["share"], MATERIAL_COLUMN_SHARE)
        self.assertLess(evidence["naming_share"], MATERIAL_COLUMN_SHARE)

    def test_a_declared_unit_alone_no_longer_makes_a_column_material(self) -> None:
        # R2.1's "cheap explicit hook" was accepted on three empty strings and
        # fired on 0 of the real project's 21 columns; the obvious repair -- let a
        # part inherit its parent field's unit -- turns that project's prose note
        # column into a material column. The branch is deleted, and a column is
        # decided by what it says.  See `_semantic_contract`.
        self.assertFalse(material_column_evidence(["", "", ""])["material"])
        from _semantic_contract import material_column_evidence as evidence_fn

        self.assertNotIn("declared_unit", evidence_fn(["steel", "aluminium"]))

    def test_a_single_material_word_does_not_make_a_material_column(self) -> None:
        evidence = material_column_evidence(["steel", "red", "blue", "green", "black"])
        self.assertFalse(evidence["material"])

    def test_an_empty_column_is_not_a_material_column(self) -> None:
        self.assertFalse(material_column_evidence(["", "", ""])["material"])


# The same profile R2 used, with the two differences that matter.
#
# The part keeps the type a real material field has -- reshaping it is the thing
# F4 forbids -- and its unit says nothing about materials, so the content rule is
# the only thing that can decide this column and the declaration hook cannot
# quietly carry the test.
MATERIAL_FIELDS_TEXT = [
    (field_id, label, unit, shape) if field_id != "brakes"
    else ("pole-material", "Pole material", "as recorded", "text")
    for field_id, label, unit, shape in buyer_table_fixture.MOTORCYCLE_FIELDS
]
MATERIAL_MODELS = [
    (key, brand, f"{model} Duralu" if key in {"MC-004", "MC-006"} else model, priority)
    for key, brand, model, priority in buyer_table_fixture.MOTORCYCLES
]
# The recorded vocabulary of a real material column: many spellings of few
# materials.  Eight distinct values over nine recorded rows is prose to any type
# inference -- `infer_type` needs at most half as many distinct values as
# recorded ones to call a column categorical -- which is exactly the shape the
# real project has and exactly the shape R2's gate could not reach.  MC-004 and
# MC-006 record `other` and carry an alloy in their own names.
MATERIAL_VALUES_TEXT_SHAPED = [
    "Fiberglass", "fibreglass", "Steel", UA_OTHER, "Duratec fibreglass", UA_OTHER,
    "Pressfit Al 7001", "Aluminium (DAC)", UA_FIBREGLASS, UA_STEEL, UA_ALUMINIUM,
    UA_ALUMINIUM,
]
# The same column with two rows rewritten to spellings the dictionary cannot
# read, exactly as pilot 3 records them.  Those two rows are F3's whole subject.
MATERIAL_VALUES_WITH_UNREADABLE = list(MATERIAL_VALUES_TEXT_SHAPED)
MATERIAL_VALUES_WITH_UNREADABLE[1] = REAL_UNREADABLE_VALUES[0]
MATERIAL_VALUES_WITH_UNREADABLE[4] = REAL_UNREADABLE_VALUES[3]


class MaterialPassThroughTheShippedEntryPoint(unittest.TestCase):
    """F1 and F3 measured where the buyer's agent actually runs them."""

    maxDiff = None

    def notes(self, values: list[str], fields: list[Any] | None = None) -> dict[str, str]:
        """The fixture project's notes, with this pole-material column in them."""
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES, {"pole-material": values}, clear=False
        ):
            with tempfile.TemporaryDirectory() as raw:
                project = prepare_project(
                    Path(raw), fields=fields or MATERIAL_FIELDS_TEXT,
                    models=MATERIAL_MODELS, unknown=MATERIAL_UNRECORDED,
                )
                return project_notes(project)

    def table(
        self, root: Path, values: list[str], fields: list[Any] | None = None
    ) -> tuple[Path, dict[str, Any]]:
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES, {"pole-material": values}, clear=False
        ):
            project = prepare_project(
                root, fields=fields or MATERIAL_FIELDS_TEXT, models=MATERIAL_MODELS,
                unknown=MATERIAL_UNRECORDED,
            )
            # The shipped command, as a process, exactly as the agent runs it.
            output = build_table(project)
        return project, output

    def test_the_material_pass_reaches_a_text_shaped_column(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.table(Path(raw), MATERIAL_VALUES_TEXT_SHAPED)
            # The precondition R2's gate demanded, and this column does not
            # meet: it is prose by inference, and a material column by content.
            self.assertEqual(output["field_types"]["pole-material"], "text")
            self.assertEqual(list(output["material_columns"]), ["pole-material"])
            summary = output["material_columns"]["pole-material"]
            self.assertTrue(summary["evidence"]["by_content"])
            self.assertEqual(
                summary["evidence"]["reasons"][0], "most recorded values name a material"
            )
            fired = summary["readable"]
            self.assertGreater(fired, 0)
            pipeline_measurement(
                "material pass reaches a text-shaped material column",
                entry_point="build_category_table.py",
                project=FIXTURE_PROJECT, real_project=False,
                given=self.notes(MATERIAL_VALUES_TEXT_SHAPED),
                mutated=self.notes(
                    [UA_INFLATABLE if value else value
                     for value in MATERIAL_VALUES_TEXT_SHAPED]
                ),
                mutation=(
                    "every value replaced by one naming no material: a text column the "
                    "pass must not take"
                ),
                rows_seen=("rows",),
                rows_fired_on=("material_columns", "pole-material", "readable"),
            )

    def test_the_frame_column_is_still_left_alone(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.table(Path(raw), MATERIAL_VALUES_TEXT_SHAPED)
            self.assertNotIn("frame", output["material_columns"])

    def test_a_recorded_value_the_dictionary_cannot_read_is_counted_separately(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.table(Path(raw), MATERIAL_VALUES_WITH_UNREADABLE)
            summary = output["material_columns"]["pole-material"]
            # Every class adds up to the row count, and no class hides a row
            # between two others.  R3 split the old third number in three: a
            # value nobody could read, a value naming two materials, and a value
            # that denies or compares one are three different jobs for a reader.
            self.assertEqual(
                summary["readable"] + summary["unreadable"] + summary["conflicting"]
                + summary["refused"] + summary["unrecorded"],
                output["rows"],
            )
            self.assertGreater(summary["unreadable"], 0)
            self.assertEqual(
                sorted(summary["unreadable_values"] + summary["refused_values"]),
                sorted({REAL_UNREADABLE_VALUES[0], REAL_UNREADABLE_VALUES[3]}),
            )
            notice = next(
                item for item in output["notices"]
                if item["kind"] == "value-filter-coverage"
            )
            self.assertEqual(notice["unreadable"], summary["unreadable"])
            self.assertTrue(
                all(
                    "record something the dictionary cannot read" in sentence
                    for sentence in notice["sentences"]
                )
            )
            readable_instead = list(MATERIAL_VALUES_WITH_UNREADABLE)
            readable_instead[1] = "Fiberglass"
            pipeline_measurement(
                "coverage counts recorded-but-unreadable values separately",
                entry_point="build_category_table.py",
                project=FIXTURE_PROJECT, real_project=False,
                given=self.notes(MATERIAL_VALUES_WITH_UNREADABLE),
                mutated=self.notes(readable_instead),
                mutation=(
                    "the one unreadable value respelled readable; the row stays recorded "
                    "either way"
                ),
                rows_seen=("rows",),
                rows_fired_on=("material_columns", "pole-material", "unreadable"),
            )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_the_material_pass_fires_on_the_real_project(self) -> None:
        """The measurement the rule asks for, over the buyer's own data.

        R2.1 shipped this as a truthiness assertion behind an undocumented
        environment variable, and it was the one skipped test in the round that
        wrote the rule.  The numbers are now asserted, so a change in behaviour
        that moves any of them fails here rather than being reported as "the pass
        still reaches a column".
        """
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            output = build_table(copy_project(source, Path(raw)))
        self.assertEqual(output["rows"], REAL_ROWS)
        self.assertEqual(list(output["material_columns"]), [REAL_MATERIAL_COLUMN])
        summary = output["material_columns"][REAL_MATERIAL_COLUMN]
        # 160 + 18 + 2 + 5 + 19 = 204: everything the column holds, in five
        # classes and no sixth place for a row to hide in.  R2.2 had three, and
        # the eighteen rows naming two materials were inside `readable` with the
        # first token silently chosen.
        self.assertEqual(summary["readable"], 162)
        self.assertEqual(summary["conflicting"], 16)
        self.assertEqual(summary["refused"], 4)
        self.assertEqual(summary["unreadable"], 3)
        self.assertEqual(summary["unrecorded"], 19)
        self.assertEqual(
            summary["readable"] + summary["conflicting"] + summary["refused"]
            + summary["unreadable"] + summary["unrecorded"],
            output["rows"],
        )
        # R3-2: the share is what the dictionary read over what it was asked to
        # read.  R2.2 reported 0.795 for the same column, computed over the
        # values short enough to be material values.
        self.assertEqual(summary["evidence"]["share"], 0.895)
        self.assertEqual(summary["evidence"]["naming_share"], 0.883)
        self.assertEqual(summary["matched"]["aluminium"], 55)
        self.assertEqual(summary["matched"]["fibreglass"], 98)
        self.assertEqual(summary["matched"]["steel"], 9)
        self.assertEqual(
            sorted(summary["unreadable_values"] + summary["refused_values"]),
            REAL_UNREADABLE_ON_PILOT3,
        )
        notes = project_notes(source)
        pipeline_measurement(
            "material pass reaches a text-shaped material column",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=notes,
            mutated=notes_with(notes, {"glass": "gwass"}),
            mutation=(
                "`glass` respelled: the column stops being a material column, which "
                "is the verdict this check is about -- the pass reaching a "
                "text-shaped column at all, not how much of it the dictionary reads"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns",),
        )
        pipeline_measurement(
            "coverage counts recorded-but-unreadable values separately",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=notes,
            mutated=notes_with(
                notes, {"Fiber Glass": "Fiberglass", "Glass fibre": "Fiberglass"}
            ),
            mutation=(
                "the three values nobody can read respelled readable; every row stays "
                "recorded"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns", REAL_MATERIAL_COLUMN, "unreadable"),
        )


class ValueFilterReportsThreeNumbers(unittest.TestCase):
    """F3, on the function the entry point calls."""

    maxDiff = None

    def records(self) -> list[dict[str, Any]]:
        return (
            [normalize_material(UA_ALUMINIUM)] * 46
            + [normalize_material(UA_FIBREGLASS)] * 109
            + [normalize_material(value) for value in REAL_UNREADABLE_VALUES]
            + [normalize_material("")] * 20
        )

    def test_the_three_numbers_account_for_every_row(self) -> None:
        report = value_filter_report(self.records(), MATERIAL_ALUMINIUM)
        self.assertEqual(report["total"], 181)
        self.assertEqual(report["readable"], 155)
        # Two of the six spellings pilot 3 records deny a material rather than
        # record one -- `AirBeam (inflatable beams, no poles)` and `TPU
        # inflatable air tubes (no rigid poles)` -- and R3-3 reports them apart
        # from the four the dictionary simply cannot read.
        self.assertEqual(report["unreadable"], 4)
        self.assertEqual(report["refused"], 2)
        self.assertEqual(report["conflicting"], 0)
        self.assertEqual(report["unrecorded"], 20)
        self.assertEqual(
            report["readable"] + report["unreadable"] + report["conflicting"]
            + report["refused"] + report["unrecorded"],
            report["total"],
        )

    def test_an_unreadable_value_is_not_counted_as_a_value_seen(self) -> None:
        report = value_filter_report(self.records(), MATERIAL_FIBREGLASS)
        # `Fiber Glass` and `Glass fibre` are fibreglass to a reader and nothing
        # to the dictionary.  They are neither matched nor absent, and R2's line
        # said so about neither.
        self.assertEqual(report["matched"], 109)
        self.assertNotIn("Fiber Glass", str(report["matched"]))
        self.assertIn("Fiber Glass", report["unreadable_values"])

    def test_the_unreadable_spellings_are_named(self) -> None:
        report = value_filter_report(self.records(), MATERIAL_ALUMINIUM)
        self.assertEqual(
            sorted(report["unreadable_values"] + report["refused_values"]),
            sorted(set(REAL_UNREADABLE_VALUES)),
        )
        for spelling in sorted(set(REAL_UNREADABLE_VALUES))[:5]:
            self.assertIn(spelling, report["sentence"])
        self.assertIn("have no record at all", report["sentence"])


class OnlyAnEnumeratedModelClosesARangeGap(unittest.TestCase):
    """F2, on the closure rule."""

    maxDiff = None

    GAP = {
        "gap_id": "GAP-COR-006", "kind": "range", "brand": "Hilleberg",
        "model": "Saivo", "generation": "", "decision_id": "D-022",
        "display": "Hilleberg Saivo",
    }

    def closure(self, row: dict[str, str]) -> dict[str, Any]:
        return close_range_gaps([dict(self.GAP)], [row])

    def test_a_lead_cannot_close_a_gap(self) -> None:
        # `references/route-report-schema.md`: a promoted mention "is a lead,
        # never a finding: it cannot make a brand `relevant-models-found`".
        # Under R2 it could, by closing the gap that withheld the status.
        result = self.closure({
            "Brand": "Hilleberg", "Model": "Saivo 4", "Generation": "",
            "Catalogue ID": "MEN-A", "Status": "unchecked",
            "Category fit": "boundary-unclear",
        })
        self.assertEqual(result["closed"], [])
        self.assertEqual(result["open"][0]["reason"], RANGE_GAP_ONLY_INELIGIBLE)
        self.assertEqual(result["open"][0]["rejected"][0]["reason"], RANGE_GAP_CLOSER_LEAD)
        self.assertEqual(result["candidate_rows_examined"], 1)
        self.assertEqual(result["candidate_rows_rejected"], 1)

    def test_a_row_outside_the_category_boundary_cannot_close_a_gap(self) -> None:
        # Pilot 3's own accessory row: `Tatonka | Mountain Dome Pole Set`,
        # category fit `outside`, which carries every token of the family whose
        # name it repeats.
        result = close_range_gaps(
            [{
                "gap_id": "GAP-COR-020", "kind": "range", "brand": "Tatonka",
                "model": "Mountain Dome", "generation": "", "decision_id": "D-022",
                "display": "Tatonka Mountain Dome",
            }],
            [{
                "Brand": "Tatonka", "Model": "Mountain Dome Pole Set", "Generation": "",
                "Catalogue ID": "CAT-EX", "Status": "out-of-class",
                "Category fit": "outside",
            }],
        )
        self.assertEqual(result["closed"], [])
        self.assertEqual(result["open"][0]["rejected"][0]["reason"], RANGE_GAP_CLOSER_OUTSIDE)

    def test_an_unchecked_row_cannot_close_a_gap(self) -> None:
        result = self.closure({
            "Brand": "Hilleberg", "Model": "Saivo 4", "Generation": "",
            "Catalogue ID": "CAT-A", "Status": "unchecked", "Category fit": "inside",
        })
        self.assertEqual(result["closed"], [])
        self.assertEqual(
            result["open"][0]["rejected"][0]["reason"], RANGE_GAP_CLOSER_UNCHECKED
        )

    def test_an_enumerated_in_class_model_still_closes_the_gap(self) -> None:
        # The guard must not become a second way to lose a family.
        result = self.closure({
            "Brand": "Hilleberg", "Model": "Saivo 4", "Generation": "",
            "Catalogue ID": "CAT-A", "Status": "in-class-candidate",
            "Category fit": "inside",
        })
        self.assertEqual([item["gap_id"] for item in result["closed"]], ["GAP-COR-006"])
        self.assertEqual(result["candidate_rows_rejected"], 0)

    def test_a_gap_with_no_candidate_at_all_says_that_instead(self) -> None:
        result = self.closure({
            "Brand": "Hilleberg", "Model": "Saitaris", "Generation": "",
            "Catalogue ID": "CAT-A", "Status": "in-class-candidate",
            "Category fit": "inside",
        })
        self.assertEqual(result["open"][0]["reason"], RANGE_GAP_NO_CANDIDATE)
        self.assertEqual(result["open"][0]["rejected"], [])

    def test_a_row_is_read_under_either_spelling_of_its_columns(self) -> None:
        # The merge holds the same row under lowercase keys before it writes it.
        self.assertEqual(
            range_gap_closer_refusal({"catalogue_id": "MEN-A", "status": "unchecked"}),
            RANGE_GAP_CLOSER_LEAD,
        )

    def test_a_row_with_no_provenance_columns_is_refused(self) -> None:
        # R2.1 admitted this row and this test asserted the admission as correct.
        # A row that says nothing about its own status or category fit has not
        # been classified, and an unclassified row is not the enumerated in-class
        # model that answers a family.
        self.assertEqual(
            range_gap_closer_refusal({"Brand": "Hilleberg"}),
            RANGE_GAP_CLOSER_NO_PROVENANCE,
        )
        self.assertEqual(
            range_gap_closer_refusal(
                {"Brand": "Hilleberg", "Catalogue ID": "CAT-A", "Status": "in-class-candidate"}
            ),
            RANGE_GAP_CLOSER_NO_PROVENANCE,
        )


class LeadCannotCloseAGapThroughTheMerge(unittest.TestCase):
    """F2 measured through `merge_route_reports.py`, the shipped writer."""

    maxDiff = None
    build = corrections_fixture.CensusCorrectionsAcceptance.build
    correct = corrections_fixture.CensusCorrectionsAcceptance.correct
    section = corrections_fixture.CensusCorrectionsAcceptance.section

    MODELS = [("Hilleberg", "Saivo", ""), ("Hilleberg", "Saitaris", "")]

    def merge_inputs(self, root: Path, as_lead: bool) -> MergeInputs:
        """A census where `Saivo 4` arrives as a lead, or as a model, ready to merge.

        The two inputs this check exists to tell apart, and nothing else differs
        between them: the same row, the same brand, the same family tokens.  The
        merge itself is run by `_pipeline_acceptance`, over these inputs.
        """
        models = list(self.MODELS)
        project, report_path = self.build(root, models=models)
        payload = route_report("A", models, ["Hilleberg"])
        if as_lead:
            # A route read `Hilleberg Saivo 4` in prose; the merge promotes it as
            # a lead in the `MEN-` namespace.
            payload["mentioned_models"] = [
                mention(brand="Hilleberg", model_text="Hilleberg Saivo 4")
            ]
        else:
            enumerated = models + [("Hilleberg", "Saivo 4", "")]
            payload = route_report("A", enumerated, ["Hilleberg"])
        report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        corrections = corrections_file(
            root / "corrections.json", [resolution("range", "Hilleberg", "Saivo")]
        )
        return MergeInputs(str(project), (str(report_path),), str(corrections))

    def merged_project(self, root: Path, as_lead: bool) -> tuple[Path, dict[str, Any]]:
        """The same census, merged, as a project on disk and as the merge's payload."""
        inputs = self.merge_inputs(root, as_lead)
        return Path(inputs.project), merge_over(inputs)

    MUTATION = "`Saivo 4` arrives as an enumerated model instead of a promoted mention"

    def test_the_merge_refuses_a_lead_as_a_closer_and_says_why(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            as_lead = self.merge_inputs(root / "lead", as_lead=True)
            enumerated = self.merge_inputs(root / "model", as_lead=False)
            merged = merge_over(as_lead)
            self.assertEqual(merged["mentioned_models_promoted"], 1)
            self.assertEqual(merged["range_gaps_closed"], [])
            self.assertEqual(len(merged["range_gaps_open"]), 1)
            open_gap = merged["range_gaps_open"][0]
            self.assertEqual(open_gap["reason"], RANGE_GAP_ONLY_INELIGIBLE)
            self.assertEqual(
                open_gap["rejected_candidates"][0]["reason"], RANGE_GAP_CLOSER_LEAD
            )
            self.assertEqual(merged["range_gap_candidate_rows_rejected"], 1)
            pipeline_measurement(
                "a lead may not close a range gap",
                entry_point="merge_route_reports.py",
                project=(
                    "the corrections acceptance project with one promoted mention"
                ),
                real_project=False,
                given=as_lead, mutated=enumerated, mutation=self.MUTATION,
                rows_seen=("range_gap_candidate_rows_examined",),
                rows_fired_on=("range_gap_candidate_rows_rejected",),
            )

    def test_the_freeze_gate_names_the_refused_closer(self) -> None:
        """R4-3: the gate this check names is now the gate this check runs.

        Both freeze-gate checks declared `validate_project.py --gate
        inventory-freeze` and took their numbers from a direct call to
        `validate_schema_four_census_contract`, while ten other tests in this
        package ran that script as a subprocess over a fixture. The script is
        run here, and its own `gate_details` is the payload.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, _merged = self.merged_project(root / "lead", as_lead=True)
            enumerated, _also = self.merged_project(root / "model", as_lead=False)
            gate = freeze_gate_over(project)
            self.assertIn(
                "relevant-models-found-with-open-range-gap", gate["gate_issues"]
            )
            self.assertIn(RANGE_GAP_CLOSER_REJECTED_WARNING, gate["gate_warnings"])
            self.assertEqual(
                gate["gate_details"]["schema_four_census_contract"]["range_gap_rejected_candidates"][0]["catalogue_id"],
                "MEN-A",
            )
            self.assertEqual(
                gate["gate_details"]["schema_four_census_contract"]["range_gap_candidate_rows_rejected"], 1
            )
            pipeline_measurement(
                "the freeze gate names a refused closer",
                entry_point="validate_project.py --gate inventory-freeze",
                project=(
                    "the corrections acceptance project with one promoted mention"
                ),
                real_project=False,
                given=project, mutated=enumerated,
                mutation=(
                    "the same census merged with `Saivo 4` enumerated, so the gate "
                    "reads a census with no refused closer in it to name"
                ),
                rows_seen=(
                    "gate_details", "schema_four_census_contract",
                    "range_gap_candidate_rows_examined",
                ),
                rows_fired_on=(
                    "gate_details", "schema_four_census_contract",
                    "range_gap_candidate_rows_rejected",
                ),
            )


class TheClosureRuleOverTheRealCensus(unittest.TestCase):
    """The measurement this check was excused from for two rounds.

    R2.1 and R2.2 both declared the merge a blocked route on the ground that the
    third pilot's archived route reports fail schema validation.  They do -- and
    this package ships `normalize_route_report.py`, whose docstring names this
    pilot as the case it was written for.  Repaired, the reports merge, and the
    closure rule runs over the buyer's own 524-model census.
    """

    maxDiff = None

    def setUp(self) -> None:
        from _pipeline_acceptance import real_route_reports_path

        if real_project_path() is None or real_route_reports_path() is None:
            self.skipTest("set the real project and its archived route reports")

    def test_the_closure_rule_refuses_a_real_row(self) -> None:
        source = real_project_path()
        merged = merge_over()
        # Three of the thirteen removed families are answered by the census; ten
        # are not; one row that carries a family's tokens is refused because
        # nobody has confirmed it is a model.
        self.assertEqual(len(merged["range_gaps_closed"]), 3)
        self.assertEqual(len(merged["range_gaps_open"]), 10)
        self.assertEqual(merged["range_gap_candidate_rows_rejected"], 1)
        self.assertEqual(
            merged["range_gap_rejected_candidates"][0]["row"], "Keron 4"
        )
        pipeline_measurement(
            "a lead may not close a range gap",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None,
            mutated=rewrite_report_models(
                {"brand": "Hilleberg", "model": "Keron 4", "status": "unchecked"},
                {"status": "in-class-candidate"},
            ),
            mutation=(
                "`Keron 4` recorded `in-class-candidate` instead of `unchecked`, the "
                "one reason it is refused"
            ),
            rows_seen=("range_gap_candidate_rows_examined",),
            rows_fired_on=("range_gap_candidate_rows_rejected",),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
