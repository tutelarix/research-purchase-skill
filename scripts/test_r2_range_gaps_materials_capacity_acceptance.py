#!/usr/bin/env python3
"""Acceptance rules for fix round R2.

Four holes, one measure: do not miss interesting models.

R2-1  A buyer-authorised `range` correction deletes a name that turned out to be
      a family and writes a gap saying the members "stay to be recovered".
      Nothing read that sentence back.  The third pilot removed thirteen
      families this way; ten are still missing, and Coleman, Hilleberg, Kampa
      and KingCamp went on reporting `relevant-models-found`.

R2-2  Three shipped documents still described the marketplace-only line-title
      scan the owner reversed on 2026-08-20.  A green suite shipped beside them,
      because no test compared a document with the behaviour.

R2-3  The pole-material field was recorded for about one row in ten, every
      Pinguin with an aluminium alloy in its own name was recorded `other` or
      blank, and an "aluminium only" filter answered for the whole census while
      seeing a tenth of it.

R2-4  `Pinguin Tornado 4 Duralu` left the census as five-person.  The maker
      writes 4-5; whoever classified it took the upper bound.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from _census_contract import validate_schema_four_census_contract
from _census_corrections import (
    RANGE_GAP_NO_CANDIDATE, apply_corrections, close_range_gaps,
    family_distinctive_tokens, read_correction_gaps,
)
from _category_profile import parse_category_table_payload
from _semantic_contract import (
    MATERIAL_ALUMINIUM, MATERIAL_DERIVED_MARKER, MATERIAL_FIBREGLASS,
    MATERIAL_OTHER, MATERIAL_SOURCE_NAME, MATERIAL_STEEL, band_for_capacity_range,
    capacity_range_note_bounds, normalize_material, parse_band_values,
    parse_capacity_range, value_filter_report,
)
import test_buyer_table_acceptance as buyer_table_fixture
import test_census_corrections_acceptance as corrections_fixture
from test_buyer_table_acceptance import TABLE_NAME, build_table, prepare_project
from test_census_corrections_acceptance import corrections_file, resolution, route_report
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, json_output, managed_note, run_script,
)


SKILL = Path(__file__).resolve().parent.parent
# The census words a Ukrainian source prints, written as escapes because the
# package is ASCII: OTHER = "inshe", ALUMINIUM = "aliuminii",
# FIBREGLASS = "sklovolokno", STEEL = "stal", INFLATABLE = "naduvni balky",
# TEXTOLITE = "tekstolit", and BAND_GLOSS is a census note's own band caption.
UA_OTHER = "\u0456\u043d\u0448\u0435"
UA_ALUMINIUM = "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439"
UA_ALUMINIUM_DAC = "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 (DAC)"
UA_FIBREGLASS = "\u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e"
UA_STEEL = "\u0441\u0442\u0430\u043b\u044c"
UA_INFLATABLE = "\u043d\u0430\u0434\u0443\u0432\u043d\u0456 \u0431\u0430\u043b\u043a\u0438"
UA_TEXTOLITE = "\u0442\u0435\u043a\u0441\u0442\u043e\u043b\u0456\u0442"
UA_BAND_GLOSS = "\u0441\u043c\u0443\u0433\u0430 adjacent-upper (\u043d\u0430 5–6) — \u043f\u043e\u0437\u0430 \u0446\u0456\u043b\u044c\u043e\u0432\u043e\u044e"

BANDS = {"target": {4}, "adjacent-lower": {3}, "adjacent-upper": {5, 6}}

# The third pilot's thirteen `range` resolutions, and the brand's surviving
# census rows, transcribed from `12 — Canonical inventory.md` of the pilot-3
# workspace.  This is the fixture the stated acceptance is measured on:
# exactly three closed, exactly ten open.
PILOT3_RANGE_CORRECTIONS = [
    ("RES-001", "Coleman", "Instant Camping Tent (4/6/8/10 Person)", ""),
    ("RES-002", "Deryan", "Namiot Pop-Up 4-osobowy", ""),
    ("RES-003", "Hilleberg", "Keron", ""),
    ("RES-004", "Hilleberg", "Kaitum GT", ""),
    ("RES-005", "Hilleberg", "Nallo GT", ""),
    ("RES-006", "Hilleberg", "Saivo", ""),
    ("RES-007", "Kampa", "Dawlish", ""),
    ("RES-008", "Kampa", "Dawlish Air", ""),
    ("RES-009", "Kampa", "Pineveil", ""),
    ("RES-010", "Kampa", "Rockcliffe Air TC", ""),
    ("RES-011", "Kampa", "Saunton Air", ""),
    ("RES-012", "Kampa", "Seacliffe Air TC", ""),
    ("RES-013", "KingCamp", "KingCamp Khan Light 400/500 Canvas Bell Tent", ""),
]
# Brand, model, generation, catalogue ID, status and category fit, transcribed
# from the third pilot's census exactly as it records them.  R2 carried only the
# first three, and the closure rule then had nothing to read: fourteen of these
# twenty-two rows are `out-of-class` or `unchecked`, which is what makes the
# difference between an allowlist and R2.1's denylist visible here at all.
PILOT3_CENSUS_ROWS = [
    ('Coleman', '1504', '', 'CAT-ALLO', 'unchecked', 'inside'),
    ('Coleman', 'Spruce Falls 4', '', 'CAT-DECATHLON-PL', 'in-class-candidate', 'inside'),
    ('Coleman', 'Sundome Camping Tent with Rainfly, 4 Person', '', 'CAT-COLEMAN', 'in-class-candidate', 'inside'),
    ('Coleman', 'Sundome Camping Tent with Rainfly, 6 Person', '', 'CAT-COLEMAN', 'out-of-class', 'inside'),
    ('Hilleberg', 'Altai', '', 'CAT-HILLEBERG', 'out-of-class', 'inside'),
    ('Hilleberg', 'Anjan', '', 'CAT-HILLEBERG', 'out-of-class', 'inside'),
    ('Hilleberg', 'Atlas', '', 'CAT-HILLEBERG', 'out-of-class', 'inside'),
    ('Hilleberg', 'Enan', '', 'CAT-HILLEBERG', 'out-of-class', 'inside'),
    ('Hilleberg', 'Kaitum 4', 'base', 'CAT-BERGFREUNDE', 'in-class-candidate', 'inside'),
    ('Hilleberg', 'Kaitum 4', 'GT', 'CAT-BERGFREUNDE', 'in-class-candidate', 'inside'),
    ('Hilleberg', 'Keron 4', 'base', 'CAT-BERGFREUNDE', 'in-class-candidate', 'inside'),
    ('Hilleberg', 'Keron 4', 'GT', 'CAT-BERGFREUNDE', 'in-class-candidate', 'inside'),
    ('Hilleberg', 'Nallo 4', 'GT', 'CAT-BERGFREUNDE', 'in-class-candidate', 'inside'),
    ('Hilleberg', 'Saitaris', '', 'CAT-HILLEBERG', 'in-class-candidate', 'inside'),
    ('Kampa', 'Sandwood', '', 'CAT-KAMPA', 'out-of-class', 'inside'),
    ('Kampa', 'Stargazer', '', 'CAT-KAMPA', 'out-of-class', 'inside'),
    ('Kampa', 'Wildrest', '', 'CAT-KAMPA', 'out-of-class', 'inside'),
    ('KingCamp', 'KingCamp Anizo S 320 Double Layered Teepee Tent', '', 'CAT-KINGCAMP', 'in-class-candidate', 'inside'),
    ('KingCamp', 'KingCamp Boundless X3 Car Camping Tent', '', 'CAT-KINGCAMP', 'out-of-class', 'inside'),
    ('KingCamp', 'KingCamp Khan Villa 4-Season Bell Tent', '', 'CAT-KINGCAMP', 'in-class-candidate', 'inside'),
    ('KingCamp', 'KingCamp Lightweight 2-Person Backpacking Tent', '', 'CAT-KINGCAMP', 'out-of-class', 'inside'),
    ('KingCamp', 'KingCamp Mountain IN C5 Cabin Tent', '', 'CAT-KINGCAMP', 'out-of-class', 'inside'),
]
PILOT3_CLOSED = {"Keron", "Kaitum GT", "Nallo GT"}
PILOT3_OPEN = {
    "Instant Camping Tent (4/6/8/10 Person)", "Namiot Pop-Up 4-osobowy", "Saivo",
    "Dawlish", "Dawlish Air", "Pineveil", "Rockcliffe Air TC", "Saunton Air",
    "Seacliffe Air TC", "KingCamp Khan Light 400/500 Canvas Bell Tent",
}

# Wordings that state the reversed rule.  A document carrying any of them says
# the detector reads marketplace rows only, and the code reads every row.
MARKETPLACE_ONLY_PHRASES = (
    "marketplace-sourced rows only",
    "scans marketplace-sourced rows",
    "only surfaces typed `marketplace` are scanned",
    "surfaces typed `marketplace` only",
    "marketplace-sourced name that collapses",
)
EVERY_SURFACE_REQUIRED = ("every row", "whatever surface")
LINE_NAME_DOCUMENTS = (
    "references/route-report-schema.md",
    "references/evidence-and-coverage.md",
    "assets/project-templates/12 — Canonical inventory.md",
)


class RangeGapClosureAcceptance(unittest.TestCase):
    """R2-1: the gap a `range` correction writes is read back and has teeth."""

    maxDiff = None

    def test_the_reader_round_trips_what_apply_corrections_writes(self) -> None:
        models = {
            "hilleberg::keron::": {"brand": "Hilleberg", "model": "Keron", "generation": ""},
            "hilleberg::keron4::gt": {"brand": "Hilleberg", "model": "Keron 4", "generation": "GT"},
        }
        applied = apply_corrections(
            {
                "schema_version": 1, "corrections_id": "COR-1",
                "resolutions": [resolution("range", "Hilleberg", "Keron")],
            },
            models=models,
            model_routes={key: {"A"} for key in models},
            brand_findings={},
            catalogue_ids=set(),
            decision_log="\n### D-022 — clean the census\n",
        )
        self.assertTrue(applied["valid"], applied["issues"])
        gaps = read_correction_gaps(applied["gap_rows"], applied["correction_rows"])
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["kind"], "range")
        self.assertEqual(gaps[0]["brand"], "Hilleberg")
        self.assertEqual(gaps[0]["model"], "Keron")
        self.assertEqual(gaps[0]["decision_id"], "D-022")
        self.assertEqual(gaps[0]["gap_id"], "GAP-COR-001")
        self.assertEqual(gaps[0]["matched"], "yes")

    def test_a_gap_whose_correction_row_is_gone_is_reported_not_ignored(self) -> None:
        gaps = read_correction_gaps(
            [{
                "gap_id": "GAP-COR-001", "route": "A",
                "scope": "Hilleberg Keron — range resolved out of the census",
                "reason": "family", "basis_id": "D-022",
            }],
            [],
        )
        self.assertEqual(gaps[0]["matched"], "no")
        self.assertEqual(gaps[0]["kind"], "range")
        self.assertEqual(gaps[0]["display"], "Hilleberg Keron")

    def test_the_generation_column_is_part_of_the_name(self) -> None:
        # `Kaitum 4 / GT` writes half the family name in the generation column.
        # A closure rule that read the model cell alone would call the family
        # open while the census holds it, which is the false alarm the audit
        # itself produced.
        gaps = [{
            "gap_id": "GAP-COR-004", "kind": "range", "brand": "Hilleberg",
            "model": "Kaitum GT", "generation": "", "decision_id": "D-022",
            "display": "Hilleberg Kaitum GT",
        }]
        closure = close_range_gaps(
            gaps,
            [{
                "Brand": "Hilleberg", "Model": "Kaitum 4", "Generation": "GT",
                "Catalogue ID": "CAT-BERGFREUNDE", "Status": "in-class-candidate",
                "Category fit": "inside",
            }],
        )
        self.assertEqual([item["gap_id"] for item in closure["closed"]], ["GAP-COR-004"])
        self.assertEqual(closure["open"], [])

    def test_capacity_numbers_and_class_words_are_not_distinctive(self) -> None:
        self.assertEqual(
            family_distinctive_tokens("Coleman", "Instant Camping Tent (4/6/8/10 Person)"),
            ["instant", "camping"],
        )
        self.assertEqual(family_distinctive_tokens("Deryan", "Namiot Pop-Up 4-osobowy"), ["pop", "up"])
        # A same-brand row that only shares the class words closes nothing.
        closure = close_range_gaps(
            [{
                "gap_id": "GAP-COR-001", "kind": "range", "brand": "Coleman",
                "model": "Instant Camping Tent (4/6/8/10 Person)", "generation": "",
                "decision_id": "D-022", "display": "Coleman Instant ...",
            }],
            [{"Brand": "Coleman", "Model": "Sundome Camping Tent with Rainfly, 4 Person",
              "Generation": "", "Catalogue ID": "CAT-COLEMAN",
              "Status": "in-class-candidate", "Category fit": "inside"}],
        )
        self.assertEqual(closure["closed"], [])
        self.assertEqual(len(closure["open"]), 1)

    def test_the_removed_row_cannot_close_its_own_gap(self) -> None:
        closure = close_range_gaps(
            [{
                "gap_id": "GAP-COR-006", "kind": "range", "brand": "Hilleberg",
                "model": "Saivo", "generation": "", "decision_id": "D-022",
                "display": "Hilleberg Saivo",
            }],
            [{"Brand": "Hilleberg", "Model": "Saivo", "Generation": "",
              "Catalogue ID": "CAT-HILLEBERG", "Status": "in-class-candidate",
              "Category fit": "inside"}],
        )
        self.assertEqual(closure["closed"], [])
        self.assertEqual([item["family"] for item in closure["open"]], ["Saivo"])

    def test_pilot_three_splits_three_closed_and_ten_open(self) -> None:
        gaps = [
            {
                "gap_id": f"GAP-COR-{index:03d}", "kind": "range", "brand": brand,
                "model": model, "generation": generation, "decision_id": "D-022",
                "display": f"{brand} {model}".strip(), "matched": "yes",
            }
            for index, (_res, brand, model, generation) in enumerate(
                PILOT3_RANGE_CORRECTIONS, 1
            )
        ]
        rows = [
            {
                "Brand": brand, "Model": model, "Generation": generation,
                "Catalogue ID": catalogue_id, "Status": status, "Category fit": fit,
            }
            for brand, model, generation, catalogue_id, status, fit in PILOT3_CENSUS_ROWS
        ]
        closure = close_range_gaps(gaps, rows)
        self.assertEqual({item["family"] for item in closure["closed"]}, PILOT3_CLOSED)
        self.assertEqual({item["family"] for item in closure["open"]}, PILOT3_OPEN)
        self.assertEqual(len(closure["closed"]), 3)
        self.assertEqual(len(closure["open"]), 10)
        self.assertEqual(closure["indeterminate"], [])
        self.assertEqual(
            closure["brands_with_open_range_gap"],
            ["coleman", "deryan", "hilleberg", "kampa", "kingcamp"],
        )


class CorrectionProjectMixin(unittest.TestCase):
    """The corrections fixture, reused without re-running its own tests."""

    maxDiff = None
    build = corrections_fixture.CensusCorrectionsAcceptance.build
    correct = corrections_fixture.CensusCorrectionsAcceptance.correct
    section = corrections_fixture.CensusCorrectionsAcceptance.section


class RangeGapTeethAcceptance(CorrectionProjectMixin):
    """R2-1, end to end: the merge reports it and the freeze gate refuses it."""

    def test_an_open_range_gap_refuses_relevant_models_found(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            models = [
                ("Hilleberg", "Saivo", ""),
                ("Hilleberg", "Saitaris", ""),
            ]
            project, report_path = self.build(root, models=models)
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Hilleberg", "Saivo")],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["range_gaps_closed"], [])
            self.assertEqual(
                payload["range_gaps_open"],
                [{
                    "gap_id": "GAP-COR-001", "brand": "Hilleberg",
                    "family": "Saivo", "decision_id": "D-022",
                    # R2.1 F2: an open gap now says why it is open.  Nothing in
                    # this census carries the family's tokens at all, which is a
                    # different job for the reader than a census that carries one
                    # and cannot use it.
                    "reason": RANGE_GAP_NO_CANDIDATE,
                    "rejected_candidates": [],
                    # R3-7: this gap is decidable and open, not indeterminate.
                    "indeterminate": False,
                    # R3-9: one row of this brand was looked at, and none of it
                    # carried the family's tokens. Under R2.2 only the second
                    # number existed, and a census with nothing of the brand in
                    # it reported the same 0 as this one.
                    "candidate_rows_scanned": 1,
                    "candidate_rows_examined": 0,
                    # R4-6: rows that answer the gap under a brand spelling
                    # nobody has accepted. There are none here.
                    "alias_brands_scanned": [],
                    "alias_candidate_rows": 0,
                }],
            )
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            log = managed_note(project, "decision-log").read_text(encoding="utf-8")
            report = validate_schema_four_census_contract(inventory, log)
            self.assertIn("relevant-models-found-with-open-range-gap", report["issues"])
            self.assertEqual(
                report["details"]["range_gap_brands_claiming_models"], ["Hilleberg"]
            )
            self.assertEqual(len(report["details"]["range_gaps_open"]), 1)

    def test_a_range_gap_closes_when_the_members_are_in_the_census(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            models = [
                ("Hilleberg", "Kaitum GT", ""),
                ("Hilleberg", "Kaitum 4", "base"),
                ("Hilleberg", "Kaitum 4", "GT"),
            ]
            project, report_path = self.build(root, models=models)
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Hilleberg", "Kaitum GT")],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["range_gaps_open"], [])
            self.assertEqual(
                payload["range_gaps_closed"],
                [{
                    "gap_id": "GAP-COR-001", "brand": "Hilleberg",
                    "family": "Kaitum GT", "closed_by": ["Kaitum 4 GT"],
                }],
            )
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            log = managed_note(project, "decision-log").read_text(encoding="utf-8")
            report = validate_schema_four_census_contract(inventory, log)
            self.assertNotIn("relevant-models-found-with-open-range-gap", report["issues"])
            self.assertEqual(len(report["details"]["range_gaps_closed"]), 1)


class LineNameDocumentationAcceptance(unittest.TestCase):
    """R2-2: a reference may not describe a rule the code does not run."""

    maxDiff = None

    def scanned_surface_types(self) -> dict[str, int]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            created = run_script(
                "init_project.py", "--path", str(project), "--name", "Docs",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            bind_legacy_merge_fixture(project)
            payload = route_report(
                "A", [("Coleman", "Instant Camping Tent (4/6/8/10 Person)", "")], ["Coleman"]
            )
            # The one surface is the maker's own catalogue: this is the case the
            # owner's decision of 2026-08-20 was made for.
            self.assertEqual(payload["surfaces"][0]["surface_type"], "manufacturer")
            report_path = root / "route-a.json"
            report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            merged = run_script(
                "merge_route_reports.py", "--project", str(project),
                "--report", str(report_path),
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            output = json_output(merged)
            self.assertEqual(
                [item["model"] for item in output["line_name_rows"]],
                ["Coleman Instant Camping Tent (4/6/8/10 Person)"],
            )
            return output["line_name_rows_scanned_by_surface_type"]

    def test_the_detector_runs_on_a_manufacturer_surface(self) -> None:
        scanned = self.scanned_surface_types()
        self.assertEqual(scanned, {"manufacturer": 1})

    def test_no_shipped_document_states_the_reversed_marketplace_only_rule(self) -> None:
        scanned = self.scanned_surface_types()
        # The claim under test is derived from behaviour, not asserted: the
        # detector demonstrably ran on a non-marketplace surface, so a document
        # that restricts it to marketplace rows contradicts the package.
        self.assertNotIn("marketplace", scanned)
        offenders: list[str] = []
        silent: list[str] = []
        for name in LINE_NAME_DOCUMENTS:
            text = (SKILL / name).read_text(encoding="utf-8").lower()
            if any(phrase.lower() in text for phrase in MARKETPLACE_ONLY_PHRASES):
                offenders.append(name)
            if not all(phrase in text for phrase in EVERY_SURFACE_REQUIRED):
                silent.append(name)
        self.assertEqual(offenders, [], "documents still state the marketplace-only scan")
        self.assertEqual(silent, [], "documents do not state the scope the code runs")


class MaterialNormalizationAcceptance(unittest.TestCase):
    """R2-3: alloy names normalise, an empty field is not a value."""

    maxDiff = None

    def test_an_alloy_in_the_model_name_normalises_and_is_marked(self) -> None:
        for field, name in (
            ("", "Pinguin Tornado 4 Duralu"),
            (UA_OTHER, "Pinguin Campus 4 Duralu"),
            (UA_OTHER, "Pinguin Storm 4 Duralu"),
            (UA_OTHER, "Pinguin Tornado 3 Duralu"),
        ):
            with self.subTest(name=name):
                item = normalize_material(field, name)
                self.assertEqual(item["value"], MATERIAL_ALUMINIUM)
                self.assertEqual(item["source"], MATERIAL_SOURCE_NAME)
                self.assertTrue(item["derived_from_name"])
                self.assertEqual(item["token"], "duralu")

    def test_the_dictionary_covers_the_named_alloys_and_the_named_plastics(self) -> None:
        for token, expected in (
            ("Dural", MATERIAL_ALUMINIUM), ("Alu", MATERIAL_ALUMINIUM),
            ("Aluminium", MATERIAL_ALUMINIUM), ("7001", MATERIAL_ALUMINIUM),
            ("7075", MATERIAL_ALUMINIUM), ("6061", MATERIAL_ALUMINIUM),
            ("DAC", MATERIAL_ALUMINIUM), ("Fiberglass", MATERIAL_FIBREGLASS),
            ("Durapol", MATERIAL_FIBREGLASS), ("Powerflex", MATERIAL_FIBREGLASS),
            ("Durawrap", MATERIAL_FIBREGLASS), ("Steel", MATERIAL_STEEL),
        ):
            with self.subTest(token=token):
                self.assertEqual(normalize_material("", f"Maker Model {token}")["value"], expected)
        # `textolit`, as a Ukrainian source prints it.
        self.assertEqual(
            normalize_material(UA_TEXTOLITE)["value"],
            MATERIAL_FIBREGLASS,
        )

    def test_an_empty_field_is_not_the_value_other(self) -> None:
        empty = normalize_material("", "Maker Model 4")
        self.assertEqual(empty["value"], "")
        self.assertFalse(empty["recorded"])
        self.assertNotEqual(empty["value"], MATERIAL_OTHER)
        established = normalize_material(UA_OTHER, "Maker Model 4")
        self.assertEqual(established["value"], MATERIAL_OTHER)
        self.assertTrue(established["recorded"])

    def test_a_recorded_spec_is_never_overruled_by_a_name(self) -> None:
        item = normalize_material(
            UA_FIBREGLASS,
            "Pinguin Interval 4 Steel",
        )
        self.assertEqual(item["value"], MATERIAL_FIBREGLASS)
        self.assertTrue(item["conflict"])
        self.assertEqual(item["name_value"], MATERIAL_STEEL)

    def test_a_value_filter_reports_what_it_cannot_see(self) -> None:
        # The third pilot's own shape: 515 rows, 50 with a recorded aluminium
        # value, 330 with no record at all.
        records = (
            [normalize_material(UA_ALUMINIUM)] * 46
            + [normalize_material(UA_ALUMINIUM_DAC)] * 4
            + [normalize_material(UA_FIBREGLASS)] * 109
            + [normalize_material(UA_STEEL)] * 10
            + [normalize_material(UA_OTHER)] * 9
            + [normalize_material(UA_OTHER, "Pinguin Campus 4 Duralu")] * 3
            + [normalize_material(UA_INFLATABLE)] * 4
            + [normalize_material("", "Pinguin Tornado 4 Duralu")] * 4
            + [normalize_material("")] * 326
        )
        self.assertEqual(len(records), 515)
        report = value_filter_report(records, MATERIAL_ALUMINIUM)
        self.assertEqual(report["total"], 515)
        self.assertEqual(report["matched"], 57)
        self.assertEqual(report["unrecorded"], 326)
        self.assertEqual(report["derived_from_name"], 7)
        self.assertIn("326 have no record at all", report["sentence"])
        self.assertIn("show them separately?", report["sentence"])


# One agreed profile in which a field really holds pole materials, and three
# models whose own names carry an alloy the field never recorded.
#
# The part is declared `text`, which is what a real pole-material field is: pilot
# 3 declares it `text` in its own contract and would be inferred `text` anyway,
# 81 distinct spellings over 185 recorded values against a 15-value category
# ceiling.  R2 declared it `cat` here, which is the one shape the real field can
# never have, and the material pass then ran over zero columns of the only real
# project available while this test stayed green.  See the pipeline rule in
# `references/project-structure.md`.
MATERIAL_FIELDS = [
    (field_id, label, unit, shape) if field_id != "brakes"
    else ("pole-material", "Pole material", "material", "text")
    for field_id, label, unit, shape in buyer_table_fixture.MOTORCYCLE_FIELDS
]
MATERIAL_MODELS = [
    (key, brand, f"{model} Duralu" if key in {"MC-004", "MC-006"} else model, priority)
    for key, brand, model, priority in buyer_table_fixture.MOTORCYCLES
]
# The pilot's own vocabulary: a spec value, `other`, and rows nobody recorded.
MATERIAL_VALUES_BY_MODEL = [
    UA_ALUMINIUM, UA_FIBREGLASS, UA_STEEL, UA_OTHER, UA_FIBREGLASS, UA_OTHER,
    UA_ALUMINIUM, UA_FIBREGLASS, UA_STEEL, UA_ALUMINIUM, UA_FIBREGLASS, UA_OTHER,
]
MATERIAL_UNRECORDED = {("MC-009", "pole-material"), ("MC-010", "pole-material"),
                       ("MC-011", "pole-material")}


class MaterialsInTheBuyerTableAcceptance(unittest.TestCase):
    """R2-3, where the buyer reads: marked derived values and a coverage answer."""

    maxDiff = None

    def table(self, root: Path) -> tuple[Path, dict[str, Any], dict[str, Any]]:
        # A `text` part reads its fixture values from the text table, which is
        # where a free-wording material field's values actually live.  The values
        # themselves are unchanged; only the table they are supplied through
        # follows the declared type instead of contradicting it.
        with mock.patch.dict(
            buyer_table_fixture.TEXT_VALUES,
            {"pole-material": MATERIAL_VALUES_BY_MODEL},
            clear=False,
        ):
            project = prepare_project(
                root, fields=MATERIAL_FIELDS, models=MATERIAL_MODELS,
                unknown=MATERIAL_UNRECORDED,
            )
            output = build_table(project)
        payload = parse_category_table_payload(
            (project / TABLE_NAME).read_text(encoding="utf-8")
        )
        self.assertIsNotNone(payload)
        return project, output, payload

    def test_the_table_marks_a_value_read_from_the_model_name(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project, output, payload = self.table(Path(raw))
            derived = {
                row["model_key"]: row["derived"]["pole-material"]
                for row in payload["rows"] if row.get("derived")
            }
            # MC-004's field says `other` and MC-006's says `other` too; both
            # carry `Duralu` in the model name, and both are aluminium.
            self.assertEqual(sorted(derived), ["MC-004", "MC-006"])
            for entry in derived.values():
                self.assertEqual(entry["value"], MATERIAL_ALUMINIUM)
                self.assertEqual(entry["token"], "duralu")
                self.assertEqual(entry["source"], MATERIAL_SOURCE_NAME)
                self.assertIn(MATERIAL_DERIVED_MARKER, entry["marker"])
            page = (project / TABLE_NAME).read_text(encoding="utf-8")
            self.assertIn(MATERIAL_DERIVED_MARKER, page)
            # The recorded fact is untouched: the inference lives beside it.
            recorded = {
                (row["model_key"], fact["field_id"]): fact["value"]
                for row in payload["rows"] for fact in row["facts"]
                if fact["field_id"] == "pole-material"
            }
            self.assertEqual(recorded[("MC-004", "pole-material")], UA_OTHER)

    def test_the_table_reports_how_many_rows_a_material_filter_cannot_see(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            _project, output, _payload = self.table(Path(raw))
            summary = output["material_columns"]["pole-material"]
            # Thirteen rows: eight carry a recorded material, three were looked
            # for and not found, two were never researched at all.  All five
            # unrecorded ones are counted as unseen, because an "aluminium only"
            # answer is about all thirteen or it is about nothing.
            self.assertEqual(summary["recorded"], 8)
            self.assertEqual(summary["unrecorded"], 5)
            self.assertEqual(summary["matched"][MATERIAL_ALUMINIUM], 4)
            self.assertEqual(summary["matched"][MATERIAL_OTHER], 0)
            self.assertEqual(len(summary["derived_from_name"]), 2)
            coverage = [
                notice for notice in output["notices"]
                if notice["kind"] == "value-filter-coverage"
            ]
            self.assertEqual([item["column"] for item in coverage], ["pole-material"])
            self.assertTrue(
                any("have no record at all" in sentence for sentence in coverage[0]["sentences"])
            )

    def profile_report(self, project: Path, page: str) -> dict[str, Any]:
        from _project_files import load_project_markdown
        from _category_profile import validate_category_profile

        _, files = load_project_markdown(str(project))

        def one(marker: str) -> str:
            return next(
                (item for item in files.values() if f"research-purchase:id={marker}" in item), ""
            )

        return validate_category_profile(
            one("decision-contract"), one("inventory"), one("facts"),
            one("user-market-overview"), [page],
        )

    def test_the_validator_reads_the_derived_values_back(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project, _output, _payload = self.table(Path(raw))
            page = (project / TABLE_NAME).read_text(encoding="utf-8")
            report = self.profile_report(project, page)
            self.assertNotIn("material-derived-value-without-name-evidence", report["issues"])
            self.assertEqual(
                [item["model_key"] for item in report["details"]["material_values_derived_from_name"]],
                ["MC-004", "MC-006"],
            )

    def test_a_derived_value_the_model_name_does_not_justify_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project, _output, _payload = self.table(Path(raw))
            page = (project / TABLE_NAME).read_text(encoding="utf-8")
            forged = page.replace(
                '"token": "duralu", "source": "model-name"',
                '"token": "unobtainium", "source": "model-name"',
                1,
            )
            self.assertNotEqual(forged, page)
            report = self.profile_report(project, forged)
            self.assertIn("material-derived-value-without-name-evidence", report["issues"])

    def test_a_derived_value_may_not_overwrite_a_recorded_spec(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project, _output, _payload = self.table(Path(raw))
            page = (project / TABLE_NAME).read_text(encoding="utf-8")
            forged = page.replace(
                f'"source": "model-name", "recorded": "{UA_OTHER}"',
                f'"source": "model-name", "recorded": "{UA_FIBREGLASS}"',
                1,
            )
            self.assertNotEqual(forged, page)
            report = self.profile_report(project, forged)
            self.assertIn("material-derived-value-over-recorded-spec", report["issues"])

    def test_a_column_with_no_material_in_it_is_left_alone(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            _project, output, payload = self.table(Path(raw))
            self.assertEqual(list(output["material_columns"]), ["pole-material"])
            self.assertNotIn(
                "transmission",
                {key for row in payload["rows"] for key in (row.get("derived") or {})},
            )


class CapacityRangeAcceptance(unittest.TestCase):
    """R2-4: a range bands by the range, and the row says so."""

    maxDiff = None

    def test_a_range_never_bands_by_its_upper_bound(self) -> None:
        self.assertEqual(band_for_capacity_range(4, 5, BANDS)["band"], "target")
        self.assertEqual(band_for_capacity_range(4, 5, BANDS)["lower_bound_band"], "target")

    def test_the_target_band_sees_a_three_to_four(self) -> None:
        decision = band_for_capacity_range(3, 4, BANDS)
        self.assertEqual(decision["band"], "target")
        # The strict lower-bound reading is reported beside it, because the two
        # disagree here and the disagreement is a decision, not a detail.
        self.assertEqual(decision["lower_bound_band"], "adjacent-lower")

    def test_a_band_gloss_is_not_read_as_a_capacity(self) -> None:
        self.assertIsNone(parse_capacity_range(UA_BAND_GLOSS))
        self.assertIsNone(parse_capacity_range("stated 5 osob"))
        self.assertEqual(parse_capacity_range("stated capacity range 4-5 osoby"), (4, 5))
        self.assertEqual(parse_capacity_range("tile states 1-2 person capacity"), (1, 2))

    def test_band_values_parse_from_the_capacity_bands_table(self) -> None:
        self.assertEqual(parse_band_values("5-6"), {5, 6})
        self.assertEqual(parse_band_values("4"), {4})
        self.assertEqual(parse_band_values("3, 5"), {3, 5})


class CapacityRangeMergeAcceptance(CorrectionProjectMixin):
    """R2-4 end to end: the merge rebands and marks, the gate refuses a stale band."""

    def merge_with_note(
        self, root: Path, *, model: str, note: str, band: str
    ) -> tuple[Path, dict[str, Any]]:
        project = root / "project"
        created = run_script(
            "init_project.py", "--path", str(project), "--name", "Capacity",
            "--category", "tents", "--user-language", "en", "--profile", "quick",
            "--agent-mode", "single-pass", "--schema-version", "4",
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        bind_legacy_merge_fixture(project)
        inventory = managed_note(project, "inventory")
        content = inventory.read_text(encoding="utf-8")
        header = "| Band | Values | Walk rule | Terminal | Basis ID |"
        self.assertIn(header, content)
        inventory.write_text(
            content.replace(
                header + "\n|---|---|---|---|---|",
                header + "\n|---|---|---|---|---|\n"
                "| target | 4 | exhaustive | yes | D-005 |\n"
                "| adjacent-lower | 3 | shallow | no | D-005 |\n"
                "| adjacent-upper | 5-6 | shallow | no | D-005 |",
                1,
            ),
            encoding="utf-8",
        )
        payload = route_report("A", [("Pinguin", model, "Duralu")], ["Pinguin"])
        payload["models"][0]["note"] = note
        payload["models"][0]["census_band"] = band
        payload["models"][0]["status"] = "out-of-class" if band != "target" else "in-class-candidate"
        report_path = root / "route-a.json"
        report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        merged = run_script(
            "merge_route_reports.py", "--project", str(project), "--report", str(report_path)
        )
        self.assertEqual(merged.returncode, 0, merged.stderr)
        return project, json_output(merged)

    def test_tornado_four_duralu_returns_to_the_target_band(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, output = self.merge_with_note(
                root,
                model="Tornado 4",
                note="maker states capacity range 4-5 osob",
                band="adjacent-upper",
            )
            self.assertEqual(
                output["capacity_range_rows_rebanded"],
                [{
                    "model": "Pinguin Tornado 4 Duralu", "from": "adjacent-upper",
                    "to": "target", "capacity": "4–5",
                }],
            )
            self.assertEqual(len(output["capacity_range_rows"]), 1)
            self.assertEqual(output["capacity_range_rows"][0]["band"], "target")
            self.assertEqual(output["target_band_models"], 1)
            census = self.section(project, "model-coverage")
            self.assertIn("| target |", census)
            self.assertIn("Capacity range (4–5)", census)
            self.assertEqual(capacity_range_note_bounds(census), (4, 5))

    def test_a_row_whose_band_already_agrees_is_marked_and_not_rebanded(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, output = self.merge_with_note(
                root,
                model="Khan Villa",
                note="stated capacity range 4-6 person",
                band="target",
            )
            self.assertEqual(output["capacity_range_rows_rebanded"], [])
            self.assertEqual(len(output["capacity_range_rows"]), 1)
            self.assertIn("Capacity range (4–6)", self.section(project, "model-coverage"))

    def test_the_freeze_gate_refuses_a_band_that_ignores_the_range(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, _output = self.merge_with_note(
                root,
                model="Tornado 4",
                note="maker states capacity range 4-5 osob",
                band="adjacent-upper",
            )
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            stale = content.replace(
                "| CAT-A | inside | out-of-class | target |",
                "| CAT-A | inside | out-of-class | adjacent-upper |",
                1,
            )
            self.assertNotEqual(stale, content)
            log = managed_note(project, "decision-log").read_text(encoding="utf-8")
            report = validate_schema_four_census_contract(stale, log)
            self.assertIn("census-band-ignores-capacity-range", report["issues"])
            self.assertEqual(len(report["details"]["capacity_range_band_conflicts"]), 1)
            self.assertIn(
                "capacity 4–5 bands target",
                report["details"]["capacity_range_band_conflicts"][0],
            )
            clean = validate_schema_four_census_contract(content, log)
            self.assertNotIn("census-band-ignores-capacity-range", clean["issues"])
            self.assertNotIn("capacity-range-marker-missing", clean["issues"])


if __name__ == "__main__":
    unittest.main()
