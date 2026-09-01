#!/usr/bin/env python3
"""Acceptance rules for fix round R2.2 -- what the R2.1 audit broke.

G6  A row the census classified `out-of-class` -- looked at, and *failed* the
    class boundary -- still closed a family's `range` gap and released the brand
    claim the gap was withholding.  The rule read as an allowlist in the
    documentation and was implemented as a denylist of three literal strings; on
    the real 515-row census it admitted 468 rows, 264 of them `out-of-class`.

G7  The buyer could no longer find a pole by the word printed in its own cell.
    Normalisation overwrote the row's value, so `DAC` -- printed in twenty cells
    of the real project -- matched nothing in either the column filter or the
    global search.

G8  The material column's three numbers never reached the buyer's screen: the
    coverage sentence rendered only under an equality filter, and only `cat`
    columns had an equality control, while a real material column is `text`.

G9  Where the dictionary is mostly blind the column failed the share test and
    nothing was reported at all -- not even "N values I could not read".

Every check here is measured through the shipped entry point and registered in
`MEASURED_CHECKS`; the buyer-facing ones are measured by executing the page's own
JavaScript, because reading it is what missed G7 and G8 twice.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from _buyer_page_probe import node_available, run_page
from _census_corrections import (
    RANGE_GAP_CLOSER_LEAD, RANGE_GAP_CLOSER_NO_PROVENANCE,
    RANGE_GAP_CLOSER_NOT_IN_CLASS, RANGE_GAP_CLOSER_OUTSIDE,
    RANGE_GAP_CLOSER_UNCHECKED, RANGE_GAP_ONLY_INELIGIBLE,
    close_range_gaps, range_gap_closer_refusal,
)
from _pipeline_acceptance import (
    MergeInputs, PAGE_ENTRY_POINT, REAL_PROJECT_ENV, copy_project, merge_over,
    notes_with, pipeline_measurement, project_notes, real_project_path,
    rewrite_report_models,
)
from _semantic_contract import MATERIAL_MARKER_SENTENCE
from test_buyer_table_acceptance import TABLE_NAME, build_table, prepare_project
from test_r21_audit_fixes_acceptance import (
    FIXTURE_PROJECT, MATERIAL_FIELDS_TEXT, MATERIAL_MODELS,
    MATERIAL_VALUES_WITH_UNREADABLE, REAL_MATERIAL_COLUMN, REAL_ROWS,
)
from test_r2_range_gaps_materials_capacity_acceptance import (
    MATERIAL_UNRECORDED, PILOT3_CENSUS_ROWS, UA_INFLATABLE,
)
import test_buyer_table_acceptance as buyer_table_fixture
import test_census_corrections_acceptance as corrections_fixture
from unittest import mock


# The words a buyer of this category actually types into a pole-material filter,
# with the number of cells that print each one on the third pilot's own screen.
# Before this round every one of them answered zero.
PILOT3_TYPED_WORDS = {
    "DAC": 20, "7001": 17, "Fiberglass": 41, "Duratec": 6, "Duralu": 1,
}
# The same five words with one interior character changed, so that none of them
# is printed in any cell and none is a substring of what replaced it. Used as
# the mutation of the filter-and-search measurement below.
TYPED_WORDS_RESPELLED = {
    "DAC": "DXC", "7001": "7002", "Fiberglass": "Fibroglass",
    "Duratec": "Duretec", "Duralu": "Durolu",
}


COLUMN_NAMES = {
    "catalogue_id": "Catalogue ID", "status": "Status", "fit": "Category fit",
}


def census_row(brand: str, model: str, generation: str = "", **overrides: str) -> dict[str, str]:
    """One census row, carrying the columns a real census row carries."""
    row = {
        "Brand": brand, "Model": model, "Generation": generation,
        "Catalogue ID": "CAT-A", "Status": "in-class-candidate",
        "Category fit": "inside",
    }
    for key, value in overrides.items():
        row[COLUMN_NAMES.get(key, key)] = value
    return row


class OnlyAnEnumeratedInClassModelClosesARangeGap(unittest.TestCase):
    """G6: an allowlist, and a row missing the columns is refused, not admitted."""

    maxDiff = None

    GAP = {
        "gap_id": "GAP-COR-007", "kind": "range", "brand": "Kampa",
        "model": "Dawlish", "generation": "", "decision_id": "D-022",
        "display": "Kampa Dawlish",
    }

    def closure(self, *rows: dict[str, str]) -> dict[str, Any]:
        return close_range_gaps([dict(self.GAP)], list(rows))

    def test_an_out_of_class_row_no_longer_closes_a_family_gap(self) -> None:
        # The concrete case from the audit. `Kampa Dawlish` is sold as 3, 4 and 6
        # person and its members were never enumerated. Under the denylist, the
        # moment a route enumerated `Kampa Dawlish 3` and *correctly* marked it
        # `out-of-class`, the gap closed and Kampa read `relevant-models-found` --
        # releasing exactly the claim the gap was withholding, on a row that is
        # not in the class.
        result = self.closure(
            census_row("Kampa", "Dawlish 3", status="out-of-class")
        )
        self.assertEqual(result["closed"], [])
        self.assertEqual(result["open"][0]["reason"], RANGE_GAP_ONLY_INELIGIBLE)
        self.assertIn(
            RANGE_GAP_CLOSER_NOT_IN_CLASS, result["open"][0]["rejected"][0]["reason"]
        )
        self.assertIn("out-of-class", result["open"][0]["rejected"][0]["reason"])
        self.assertEqual(result["candidate_rows_rejected"], 1)

    def test_a_row_with_no_status_or_no_fit_is_refused(self) -> None:
        # R2.1 admitted it, and its acceptance test asserted the admission.
        for missing in ("Status", "Category fit"):
            with self.subTest(missing=missing):
                row = census_row("Kampa", "Dawlish 3")
                row.pop(missing)
                result = self.closure(row)
                self.assertEqual(result["closed"], [])
                self.assertEqual(
                    result["open"][0]["rejected"][0]["reason"],
                    RANGE_GAP_CLOSER_NO_PROVENANCE,
                )

    def test_the_allowlist_is_compared_case_folded_and_stripped(self) -> None:
        # A census written by hand carries both spellings of the same
        # classification, and a rule compared literally refuses the wrong one.
        result = self.closure(
            census_row("Kampa", "Dawlish 3", **{
                "Status": " In-Class-Candidate ", "Category fit": "  Inside  ",
            })
        )
        self.assertEqual([item["gap_id"] for item in result["closed"]], ["GAP-COR-007"])
        self.assertEqual(result["candidate_rows_rejected"], 0)

    def test_an_enumerated_in_class_model_still_closes_the_gap(self) -> None:
        # The guard must not become a second way to lose a family.
        result = self.closure(census_row("Kampa", "Dawlish 3"))
        self.assertEqual([item["gap_id"] for item in result["closed"]], ["GAP-COR-007"])

    def test_every_status_outside_the_allowlist_is_refused_by_name(self) -> None:
        for status, expected in (
            ("unchecked", RANGE_GAP_CLOSER_UNCHECKED),
            ("out-of-class", RANGE_GAP_CLOSER_NOT_IN_CLASS),
            ("discontinued", RANGE_GAP_CLOSER_NOT_IN_CLASS),
            ("", RANGE_GAP_CLOSER_NO_PROVENANCE),
        ):
            with self.subTest(status=status):
                self.assertIn(
                    expected,
                    range_gap_closer_refusal(
                        census_row("Kampa", "Dawlish 3", Status=status)
                    ),
                )
        for fit, expected in (
            ("outside", RANGE_GAP_CLOSER_OUTSIDE),
            ("boundary-unclear", "not inside the category boundary"),
        ):
            with self.subTest(fit=fit):
                self.assertIn(
                    expected,
                    range_gap_closer_refusal(
                        census_row("Kampa", "Dawlish 3", **{"Category fit": fit})
                    ),
                )
        self.assertEqual(
            range_gap_closer_refusal(
                census_row("Kampa", "Dawlish 3", **{"Catalogue ID": "MEN-A"})
            ),
            RANGE_GAP_CLOSER_LEAD,
        )

    def test_the_real_census_rows_split_where_the_documentation_says(self) -> None:
        """The rule read over the third pilot's own census rows.

        `PILOT3_CENSUS_ROWS` is transcribed from that census, provenance columns
        and all.  Fourteen of its twenty-two rows are `out-of-class` or
        `unchecked` -- rows the denylist admitted as closers and the allowlist
        does not.
        """
        rows = [
            census_row(brand, model, generation, **{
                "Catalogue ID": catalogue_id, "Status": status, "Category fit": fit,
            })
            for brand, model, generation, catalogue_id, status, fit in PILOT3_CENSUS_ROWS
        ]
        admitted = [row for row in rows if not range_gap_closer_refusal(row)]
        self.assertEqual(len(rows), 22)
        self.assertEqual(len(admitted), 10)
        self.assertEqual(
            sorted({row["Status"] for row in admitted}), ["in-class-candidate"]
        )

    def test_the_merge_still_closes_what_the_census_really_answers(self) -> None:
        # Three families closed, ten open: unchanged by the inversion, because
        # every row that closes one on the real census is `in-class-candidate`
        # and `inside`.  The inversion had to remove a hole without removing an
        # answer, and this is the assertion that says it did.
        import test_r2_range_gaps_materials_capacity_acceptance as r2

        rows = [
            census_row(brand, model, generation, **{
                "Catalogue ID": catalogue_id, "Status": status, "Category fit": fit,
            })
            for brand, model, generation, catalogue_id, status, fit in PILOT3_CENSUS_ROWS
        ]
        gaps = [
            {
                "gap_id": f"GAP-COR-{index:03d}", "kind": "range", "brand": brand,
                "model": model, "generation": generation, "decision_id": "D-022",
                "display": f"{brand} {model}".strip(), "matched": "yes",
            }
            for index, (_res, brand, model, generation) in enumerate(
                r2.PILOT3_RANGE_CORRECTIONS, 1
            )
        ]
        closure = close_range_gaps(gaps, rows)
        self.assertEqual({item["family"] for item in closure["closed"]}, r2.PILOT3_CLOSED)
        self.assertEqual(len(closure["open"]), 10)


class TheClosureRuleThroughTheShippedMerge(unittest.TestCase):
    """G6 measured through `merge_route_reports.py`, the shipped writer."""

    maxDiff = None

    build = corrections_fixture.CensusCorrectionsAcceptance.build
    correct = corrections_fixture.CensusCorrectionsAcceptance.correct
    section = corrections_fixture.CensusCorrectionsAcceptance.section

    OUT_OF_CLASS_MUTATION = (
        "`Dawlish 3` recorded `in-class-candidate` instead of `out-of-class`"
    )

    def merge_inputs(self, root: Path, status: str) -> MergeInputs:
        """A census where the family's member has this status, ready to merge."""
        import json

        from test_census_corrections_acceptance import (
            corrections_file, resolution, route_report,
        )

        # `Kampa Dawlish` is the family; `Kampa Dawlish 3` is a member the
        # classification looked at and put out of class.
        models = [("Kampa", "Dawlish", ""), ("Kampa", "Dawlish 3", "")]
        project, report_path = self.build(root, models=models)
        payload = route_report("A", models, ["Kampa"])
        for item in payload["models"]:
            if item["model"] == "Dawlish 3":
                item["status"] = status
        report_path.write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        corrections = corrections_file(
            root / "corrections.json", [resolution("range", "Kampa", "Dawlish")]
        )
        return MergeInputs(str(project), (str(report_path),), str(corrections))

    def test_an_out_of_class_row_is_refused_by_the_merge_and_named(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            out_of_class = self.merge_inputs(root / "outside", "out-of-class")
            in_class = self.merge_inputs(root / "inside", "in-class-candidate")
            merged = merge_over(out_of_class)
            self.assertEqual(merged["range_gaps_closed"], [])
            self.assertEqual(len(merged["range_gaps_open"]), 1)
            open_gap = merged["range_gaps_open"][0]
            self.assertEqual(open_gap["reason"], RANGE_GAP_ONLY_INELIGIBLE)
            self.assertIn(
                RANGE_GAP_CLOSER_NOT_IN_CLASS,
                open_gap["rejected_candidates"][0]["reason"],
            )
            pipeline_measurement(
                "only an enumerated in-class model closes a range gap",
                entry_point="merge_route_reports.py",
                project=(
                    "the corrections acceptance project with one out-of-class "
                    "member of the removed family"
                ),
                real_project=False,
                given=out_of_class, mutated=in_class,
                mutation=self.OUT_OF_CLASS_MUTATION,
                rows_seen=("range_gap_candidate_rows_examined",),
                # The verdict, not the count: this check is about which rows
                # *close* a gap. `range_gap_candidate_rows_rejected` moves 1 to 0
                # here and 1 to 0 for `a lead may not close a range gap` -- the
                # same pair of numbers, twice, as two proofs.
                rows_fired_on=("range_gaps_closed",),
            )


class AMaterialColumnCarriesAnEqualityControl(unittest.TestCase):
    """G8 and G9 on the payload the page is built from."""

    maxDiff = None

    def notes(self, values: list[str]) -> dict[str, str]:
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES, {"pole-material": values}, clear=False
        ):
            with tempfile.TemporaryDirectory() as raw:
                return project_notes(
                    prepare_project(
                        Path(raw), fields=MATERIAL_FIELDS_TEXT,
                        models=MATERIAL_MODELS, unknown=MATERIAL_UNRECORDED,
                    )
                )

    def table(self, root: Path) -> dict[str, Any]:
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES,
            {"pole-material": MATERIAL_VALUES_WITH_UNREADABLE}, clear=False,
        ):
            project = prepare_project(
                root, fields=MATERIAL_FIELDS_TEXT, models=MATERIAL_MODELS,
                unknown=MATERIAL_UNRECORDED,
            )
            return build_table(project)

    def test_a_text_shaped_material_column_gets_an_equality_control(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            output = self.table(Path(raw))
            # The precondition R2.1's coverage line could never meet on real data.
            self.assertEqual(output["field_types"]["pole-material"], "text")
            self.assertIn("pole-material", output["equality_filter_columns"])
        pipeline_measurement(
            "a material column carries an equality control",
            entry_point="build_category_table.py",
            project=FIXTURE_PROJECT, real_project=False,
            given=self.notes(MATERIAL_VALUES_WITH_UNREADABLE),
            mutated=self.notes([
                f"{UA_INFLATABLE} {index}" if value else value
                for index, value in enumerate(MATERIAL_VALUES_WITH_UNREADABLE)
            ]),
            mutation=(
                "every value replaced by a distinct non-material spelling: still "
                "text, still varied, not material. Kept distinct deliberately -- one "
                "repeated word makes the column `cat`, which earns a control for a "
                "different reason"
            ),
            rows_seen=("rows",),
            rows_fired_on=("equality_filter_columns",),
        )

    def test_a_column_below_the_threshold_is_reported_rather_than_dropped(self) -> None:
        # A column whose values the dictionary mostly cannot read is not a
        # material column, and under R2.1 that meant it produced no line at all:
        # the same pilot data respelled in German scored 0.281 and emitted zero
        # lines, leaving 133 of 185 values unmentioned.  Two values it can read,
        # so this is a column it *nearly* reads, not one it cannot see.
        values = [
            "Aluminium (DAC)",                          # read
            "Fiber Glass",                              # not read
            "Glass fibre (per the shop listing)",       # not read
            "AirBeam (inflatable beams, no poles)",     # not read
            "TPU inflatable air tubes (no rigid poles)",  # not read
            "laminate segments per the shop listing",   # not read
            "pre-shaped air tubes with a canopy bar",   # not read
            "Pressfit Al 7001",                         # read
            "not recorded (MC-009)", "not recorded (MC-010)", "not recorded (MC-011)",
            "beyond the target rows",
        ]
        with tempfile.TemporaryDirectory() as raw:
            with mock.patch.dict(
                buyer_table_fixture.TEXT_VALUES, {"pole-material": values}, clear=False
            ):
                project = prepare_project(
                    Path(raw), fields=MATERIAL_FIELDS_TEXT, models=MATERIAL_MODELS,
                    unknown=MATERIAL_UNRECORDED,
                )
                output = build_table(project)
            self.assertNotIn("pole-material", output["material_columns"])
            below = output["material_columns_below_threshold"]["pole-material"]
            self.assertEqual(below["naming"], 2)
            # R3-3 moved the two values that say "no poles" out of `unread` and
            # into `refused`: they are not spellings the dictionary is missing,
            # they are denials, and telling a reader to add them to the
            # dictionary would be telling them to record the opposite of what
            # they say.
            self.assertEqual(below["unread"], 3)
            self.assertEqual(below["refused"], 3)
            self.assertLess(below["share"], 0.5)
            self.assertIn("Fiber Glass", below["unread_values"])
            pipeline_measurement(
                "a column the dictionary mostly cannot read is still reported",
                entry_point="build_category_table.py",
                project=FIXTURE_PROJECT, real_project=False,
                given=self.notes(values),
                mutated=self.notes([
                    "Fiberglass" if value in {
                        "Fiber Glass", "Glass fibre (per the shop listing)",
                        "laminate segments per the shop listing",
                        "pre-shaped air tubes with a canopy bar",
                    } else value
                    for value in values
                ]),
                mutation=(
                    "the four unread values respelled readable: the column passes the "
                    "threshold and leaves this report"
                ),
                rows_seen=("rows",),
                rows_fired_on=(
                    "material_columns_below_threshold", "pole-material", "unread"
                ),
            )


PROBE = r"""
(function(){
  const K=%(column)s;
  hidex=false;
  const out={rows:ROWS.length,filter:{},search:{},printed:{},equality:{}};
  const C=COLS.find(c=>c.k===K);
  out.colType=C?C.t:null;
  out.hasEqualityControl=C?!!(C.t==='cat'||C.eqv):false;
  out.distinct=distinct(K);
  %(words)s.forEach(t=>{
    out.printed[t]=ROWS.filter(r=>{const raw=r._raw&&r._raw[K];
      return raw!=null&&String(raw).toLowerCase().includes(t.toLowerCase())}).length;
    for(const k in filt)delete filt[k];
    filt[K]={txt:t}; el('q').value='';
    out.filter[t]=ROWS.filter(pass).length;
    for(const k in filt)delete filt[k];
    el('q').value=t;
    out.search[t]=ROWS.filter(pass).length;});
  // Every row any of the typed words reaches through the column's own filter.
  const hit=new Set();
  %(words)s.forEach(t=>{for(const k in filt)delete filt[k];
    filt[K]={txt:t}; el('q').value='';
    ROWS.filter(pass).forEach(r=>hit.add(r._i));});
  out.matchedRows=[...hit];
  // Rows that record something the dictionary could not read: matched by no
  // filter value and not among the rows with no record. The class the
  // two-number sentence hid, and the reason the third number exists.
  out.rowsOnlyTheThirdNumberNames=ROWS.filter(r=>{const raw=r._raw[K];
    return raw!=null&&raw!==''&&!(r._norm&&Object.prototype.hasOwnProperty.call(r._norm,K))}).length;
  for(const k in filt)delete filt[k]; el('q').value='';
  render();
  out.notices=el('notices').innerHTML;
  filt[K]={eq:'aluminium'};
  render();
  out.equality.aluminium=ROWS.filter(pass).length;
  out.coverage=el('cov').innerHTML;
  // The header the buyer is actually offered for this column.
  for(const k in filt)delete filt[k];
  render();
  // R14-E2 replaced the single-choice `<select>` with a checkbox panel, because
  // the buyer had two availability values and could pick only one. The question
  // this asks is unchanged -- is an equality control over this column actually
  // offered -- and the control it looks for is the one now shipped.
  // R17-5.1 moved the values themselves to a body-level panel; the button that
  // opens it stays in the header, which is where the buyer clicks.
  openPanel(K);
  out.headerHasSelect=el('th').innerHTML.indexOf('data-vf="'+K+'"')>=0
    &&el('vfhost').innerHTML.indexOf('data-vfv="'+K+'"')>=0;
  out.headerSelectAll=el('vfhost').innerHTML.indexOf('data-vfall="'+K+'"')>=0;
  return JSON.stringify(out);
})()
"""


class WhatTheBuyerSeesWhenTheyType(unittest.TestCase):
    """G7 and G8 executed: the page's own JavaScript, run over a generated page.

    Both previous rounds shipped JavaScript defects because nothing in this
    package executed this code.  These tests do.
    """

    maxDiff = None

    def probe(self, project: Path, column: str, words: list[str]) -> dict[str, Any]:
        import json as _json

        return run_page(
            project / TABLE_NAME,
            PROBE % {"column": _json.dumps(column), "words": _json.dumps(words)},
        )

    @unittest.skipUnless(node_available(), "node is needed to execute the page")
    def test_a_fixture_material_column_answers_the_word_in_its_own_cell(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            with mock.patch.dict(
                buyer_table_fixture.TEXT_VALUES,
                {"pole-material": MATERIAL_VALUES_WITH_UNREADABLE}, clear=False,
            ):
                project = prepare_project(
                    Path(raw), fields=MATERIAL_FIELDS_TEXT, models=MATERIAL_MODELS,
                    unknown=MATERIAL_UNRECORDED,
                )
                build_table(project)
            # Two words a source wrote and the dictionary reads as aluminium.
            # Neither is itself a normalised token, so what the filter answers is
            # exactly what the column prints.
            seen = self.probe(project, "pole-material", ["Pressfit", "7001"])
        self.assertEqual(seen["colType"], "text")
        self.assertTrue(seen["hasEqualityControl"])
        self.assertTrue(seen["headerHasSelect"])
        self.assertTrue(seen["headerSelectAll"])
        for word, printed in seen["printed"].items():
            with self.subTest(word=word):
                # The whole of G7 in one line: what the column filter answers is
                # what the column prints, and so is what the search answers.
                self.assertEqual(seen["filter"][word], printed)
                self.assertGreaterEqual(seen["search"][word], printed)
                self.assertGreater(printed, 0)
        # The normalised token still groups every spelling under one click.
        self.assertGreater(seen["equality"]["aluminium"], 0)
        self.assertIn("aluminium", seen["distinct"])


class TheRealProjectAsTheBuyerSeesIt(unittest.TestCase):
    """Every buyer-facing check of this round, over the buyer's own data."""

    maxDiff = None

    def build_real(self, root: Path) -> tuple[Path, dict[str, Any]]:
        source = real_project_path()
        project = copy_project(source, root)
        return project, build_table(project)

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_the_material_column_is_filterable_and_the_blind_columns_are_reported(
        self,
    ) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            _project, output = self.build_real(Path(raw))
        self.assertEqual(output["rows"], REAL_ROWS)
        # `text` by inference, and an equality control regardless: it has a
        # closed vocabulary by construction.
        self.assertEqual(output["field_types"][REAL_MATERIAL_COLUMN], "text")
        self.assertIn(REAL_MATERIAL_COLUMN, output["equality_filter_columns"])
        notes = project_notes(source)
        pipeline_measurement(
            "a material column carries an equality control",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=notes,
            mutated=notes_with(notes, {"glass": "gwass"}),
            mutation=(
                "`glass` respelled: the column loses the closed vocabulary the "
                "control rests on"
            ),
            rows_seen=("rows",), rows_fired_on=("equality_filter_columns",),
        )
        # Two of the project's twenty-one columns hold a couple of material words
        # and are not material columns. R2.1 said nothing at all about either.
        below = output["material_columns_below_threshold"]
        # Four columns, not two. R3-2 reports a column the dictionary read
        # something out of, where R2.2 reported only a column two of whose
        # values were short enough to be material values. The two new lines are
        # the stated cost: `F-03::type` (25 of 173 read) and `F-12` (7 of 154).
        # Neither is a material column and neither ever was; the difference is
        # that a reader can now see the dictionary touched them.
        self.assertEqual(
            sorted(below), ["F-02::diameter", "F-02::note", "F-03::type", "F-12"]
        )
        self.assertEqual(below["F-02::note"]["non_empty"], 34)
        self.assertEqual(below["F-02::note"]["naming"], 2)
        self.assertEqual(below["F-02::note"]["readable"], 3)
        self.assertEqual(below["F-02::note"]["conflicting"], 4)
        self.assertEqual(below["F-02::note"]["unread"], 27)
        pipeline_measurement(
            "a column the dictionary mostly cannot read is still reported",
            entry_point="build_category_table.py",
            project=str(source), real_project=True,
            given=notes,
            mutated=notes_with(notes, {"glass": "gwass"}),
            mutation=(
                "`glass` respelled: two more of this column's 34 values stop being "
                "read, unread 27 to 29"
            ),
            rows_seen=("rows",),
            rows_fired_on=("material_columns_below_threshold", "F-02::note", "unread"),
        )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    @unittest.skipUnless(node_available(), "node is needed to execute the page")
    def test_the_buyer_finds_the_word_printed_in_the_cell(self) -> None:
        """The five words the audit typed, executed against the real page.

        Before this round every one of them answered zero while twenty cells on
        screen printed `DAC`.
        """
        import json as _json

        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            project, output = self.build_real(Path(raw))
            seen = self.probe_page(project, list(PILOT3_TYPED_WORDS))
        self.assertEqual(seen["rows"], REAL_ROWS)
        for word, printed in PILOT3_TYPED_WORDS.items():
            with self.subTest(word=word):
                self.assertEqual(seen["printed"][word], printed)
                self.assertEqual(seen["filter"][word], printed)
                self.assertGreaterEqual(seen["search"][word], printed)
        # 55, not 60. R3-1 took the five rows whose recorded value names two
        # frame kinds out of the aluminium bucket -- four `TPU inflatable air
        # beams (+ aluminium living-room bar)` tents that have no poles at all,
        # and one `DuraAir PVC-free air tubes + aluminium poles`. They are not
        # aluminium and they are not unread; they are unresolved, and the page
        # now says so.
        self.assertEqual(seen["equality"]["aluminium"], 55)
        probe = self.page_probe(list(PILOT3_TYPED_WORDS))
        pipeline_measurement(
            "a filter and a search find the word printed in the cell",
            entry_point=PAGE_ENTRY_POINT,
            project=str(source), real_project=True,
            probe=probe,
            given=project_notes(source),
            mutated=notes_with(project_notes(source), TYPED_WORDS_RESPELLED),
            mutation=(
                "the five words the audit typed respelled out of the cells. Under "
                "R2.1's defect -- the filter answering the normalised token, not the "
                "printed text -- this count is 0 in both runs"
            ),
            rows_seen=("rows",), rows_fired_on=("matchedRows",),
        )
        _ = _json, output

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    @unittest.skipUnless(node_available(), "node is needed to execute the page")
    def test_the_page_prints_the_three_numbers_and_names_the_spellings(self) -> None:
        source = real_project_path()
        with tempfile.TemporaryDirectory() as raw:
            project, output = self.build_real(Path(raw))
            seen = self.probe_page(project, ["DAC"])
        summary = output["material_columns"][REAL_MATERIAL_COLUMN]
        notices = seen["notices"]
        # Three numbers on the page, with no filter set at all.
        self.assertIn(f"{summary['readable']} of {output['rows']}", notices)
        self.assertIn(str(summary["unreadable"]), notices)
        self.assertIn("have no record at all", notices)
        for spelling in summary["unreadable_values"]:
            with self.subTest(spelling=spelling):
                self.assertIn(spelling.split(" (")[0], notices)
        # And three numbers again in the coverage line under an equality filter,
        # which R2.1's page could not render for a `text` column at all.
        self.assertIn("record something the dictionary cannot read", seen["coverage"])
        self.assertIn("have no record at all", seen["coverage"])
        # The rows no filter value can reach and that are not blank: after R3
        # that is three classes, not one -- unread, naming two materials, and
        # denying one -- and they still account for exactly those rows.
        self.assertEqual(
            seen["rowsOnlyTheThirdNumberNames"],
            summary["unreadable"] + summary["conflicting"] + summary["refused"],
        )
        # And the page prints all three, by name.
        self.assertIn("name more than one material", notices)
        # R4-10: one clause per marker, in the marker's own words. R3 printed
        # "deny or compare a material" over every refused value, which became a
        # false statement about a row the moment `air-frame` got its own marker.
        for marker, group in summary["refused_by_marker"].items():
            with self.subTest(marker=marker):
                self.assertIn(MATERIAL_MARKER_SENTENCE[marker], notices)
                self.assertIn(f"{group['rows']} {MATERIAL_MARKER_SENTENCE[marker]}", notices)
        for spelling in summary["conflicting_values"] + summary["refused_values"]:
            with self.subTest(spelling=spelling):
                self.assertIn(spelling.split(" (")[0], notices)
        probe = self.page_probe(["DAC"])
        pipeline_measurement(
            "the page prints the material column's three numbers",
            entry_point=PAGE_ENTRY_POINT,
            project=str(source), real_project=True,
            probe=probe,
            given=project_notes(source),
            mutated=notes_with(
                project_notes(source),
                {"Fiber Glass": "Fiberglass", "Glass fibre": "Fiberglass"},
            ),
            mutation=(
                "the three unreadable values respelled readable: rows leave the class "
                "the third number names"
            ),
            rows_seen=("rows",),
            rows_fired_on=("rowsOnlyTheThirdNumberNames",),
        )

    @staticmethod
    def page_probe(words: list[str]) -> str:
        import json as _json

        return PROBE % {
            "column": _json.dumps(REAL_MATERIAL_COLUMN),
            "words": _json.dumps(words),
        }

    def probe_page(self, project: Path, words: list[str]) -> dict[str, Any]:
        return run_page(
            project / TABLE_NAME,
            self.page_probe(words),
        )


class TheAllowlistOverTheRealCensus(unittest.TestCase):
    """G6 over the buyer's own census, through the route R2.2 called blocked."""

    maxDiff = None

    def setUp(self) -> None:
        from _pipeline_acceptance import real_route_reports_path

        if real_project_path() is None or real_route_reports_path() is None:
            self.skipTest("set the real project and its archived route reports")

    def test_only_an_enumerated_in_class_row_closes_a_real_gap(self) -> None:
        source = real_project_path()
        merged = merge_over()
        rejected = merged["range_gap_rejected_candidates"]
        self.assertEqual(len(rejected), 1)
        # The allowlist firing on real data: a row that carries the family's
        # tokens and whose status nobody has confirmed does not answer the gap.
        self.assertIn("unchecked", rejected[0]["reason"])
        self.assertEqual(rejected[0]["family"], "Keron")
        # R5: this measurement used to share `a lead may not close a range gap`'s
        # mutation word for word -- the same `Keron 4` status change, the same
        # two paths, the same two numbers, twice, as two proofs. `unchecked` is
        # not what this check is about. The row it is about is the one that
        # *closes* a gap on this census.
        pipeline_measurement(
            "only an enumerated in-class model closes a range gap",
            entry_point="merge_route_reports.py",
            project=str(source), real_project=True,
            given=None,
            mutated=rewrite_report_models(
                {"brand": "Hilleberg", "model": "Kaitum 4",
                 "status": "in-class-candidate"},
                {"status": "out-of-class"},
            ),
            mutation=(
                "`Kaitum 4 GT`, the one row that closes GAP-COR-004 on this "
                "census, recorded `out-of-class`: the gap reopens and the row is "
                "named as refused for not being in class"
            ),
            rows_seen=("range_gap_candidate_rows_examined",),
            rows_fired_on=("range_gaps_closed",),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
