#!/usr/bin/env python3
"""Acceptance rules for fix round R6 -- the ruler, and the depth gate.

The first round in this project written from **lost models** rather than from
audit findings, and measured by the number the package itself calls the measure
of its goal: the back-test of the third pilot's census against the ninety-seven
models the buyer named.

Section A repairs the instrument.  It changes no skill behaviour and it moves
the number 44 -> 48, because four of the models six rounds of reports counted as
lost were in the census the whole time and the back-test could not see them:

R6-1 `tokens()` routed through `normalized_tokens`, which normalises NFKC and
    therefore keeps combining marks, while `brand_tokens` -- NFKD plus
    mark-strip -- sits three lines below it.  The registry writes
    `Fj\u00e4llr\u00e4ven` and the census writes `Fjallraven`.

R6-2 Manufacturers write one sleeper count three ways.  `Kelty Rumpus 4` against
    `Rumpus 4P Tent`, `Marmot Limestone 4P` against `Limestone 4-Person Tent` --
    the registry and the census disagreeing in opposite directions.  The fold
    stops at the capacity: the wider version, dropping the class words too,
    reports 50 and two of them are false.  Both are asserted absent here.

R6-3 The back-test is a measured surface from now on, registered like any other
    shipped check.

Section B is about collection rather than processing, because that is where the
remaining loss is.  Each of these compares two statements this census already
holds about how far its own walk went, and nothing ever compared them:

R6-4 a surface's published total against the rows collected from it;
R6-5 an attestation of a completed walk against the same surface's admission
    that the catalogue page was never opened;
R6-6 a brand whose only surfaces are shops.

Every check here is registered in `MEASURED_CHECKS` and measured over the third
pilot through a shipped entry point.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any

from _pipeline_acceptance import (
    REAL_PROJECT_ENV, REAL_REGISTRY_ENV, REAL_ROUTE_REPORTS_ENV, backtest_over,
    merge_over, pipeline_measurement, real_project_path, real_registry_path,
    real_route_reports_path, rewrite_report_surfaces,
)
from _semantic_contract import (
    CAPACITY_SLEEPER_WORDS, GENERIC_NAME_TOKENS, fold_capacity_tokens,
    scope_denies_catalogue_walk,
)

from _census_contract import validate_schema_four_census_contract
from test_second_pilot_package_a_acceptance import census_contract

import backtest_registry


#: The four the instrument was hiding, in the registry's own spelling.
RECOVERED_BY_THE_REPAIR = (
    "Fj\u00e4llr\u00e4ven Abisko Endurance 4",
    "Fj\u00e4llr\u00e4ven Keb Endurance 4",
    "Kelty Rumpus 4",
    "Marmot Limestone 4P",
)

#: What the wider fold would have recovered, and neither is true.  `Family Camp`
#: is not `Alaska Family DLX`, and `Camp II` is not `Eagle II` -- `II` is
#: already dropped as a version suffix, so dropping `camp` as a class word
#: leaves those two names agreeing on the brand alone.
FALSE_RECOVERIES = ("Tatonka Family Camp", "Trimm Camp II")
SAIVO_4 = "Hilleberg Saivo 4"


def registry_models() -> list[str]:
    """The buyer's registry, parsed by the shipped script that will read it.

    Read from the file this run was pointed at, never transcribed here: a test
    author retyping ninety-seven model names writes a second registry, and the
    number would then be measuring that one.
    """
    supplied = real_registry_path()
    return backtest_registry.registry_models(supplied) if supplied else []


class TheRulerFoldsDiacriticsAndCapacitySpellings(unittest.TestCase):
    """R6-1 and R6-2, on the two pairs of spellings that cost four models."""

    def test_a_mark_is_not_a_difference_between_two_model_names(self) -> None:
        self.assertEqual(
            backtest_registry.tokens("Fj\u00e4llr\u00e4ven Abisko Endurance 4"),
            backtest_registry.tokens("Fjallraven Abisko Endurance 4"),
        )

    def test_one_sleeper_count_written_three_ways_is_one_capacity(self) -> None:
        self.assertEqual(
            backtest_registry.tokens("Kelty Rumpus 4"),
            ["kelty", "rumpus", "4"],
        )
        self.assertEqual(
            backtest_registry.tokens("Marmot Limestone 4P"),
            ["marmot", "limestone", "4"],
        )
        # The census spellings of the same two, minus the class word neither
        # rule drops.
        self.assertEqual(
            backtest_registry.tokens("Kelty Rumpus 4P Tent"),
            ["kelty", "rumpus", "4", "tent"],
        )
        self.assertEqual(
            backtest_registry.tokens("Marmot Limestone 4-Person Tent"),
            ["marmot", "limestone", "4", "tent"],
        )

    def test_a_sleeper_word_is_only_dropped_after_a_bare_digit(self) -> None:
        # `Person` naming the product rather than counting sleepers stays: the
        # rule folds a capacity, and a capacity is a number.
        self.assertEqual(fold_capacity_tokens(["one", "person"]), ["one", "person"])
        self.assertEqual(fold_capacity_tokens(["4", "person"]), ["4"])
        self.assertEqual(fold_capacity_tokens(["4p"]), ["4"])
        # `4p` is a capacity; `p4` and `4px` are not.
        self.assertEqual(fold_capacity_tokens(["p4", "4px"]), ["p4", "4px"])

    def test_the_fold_stops_at_the_capacity(self) -> None:
        """The warning R6-2 was given, kept as an assertion.

        Adding the class words to the fold reports 50 of 97 and two of the
        fifty are names this census does not hold: measured on the third
        pilot's own census, `Tatonka Family Camp` then matches `Tatonka Alaska
        Family DLX` and `Trimm Camp II` matches `Trimm Eagle II`.  Both survive
        here only because `camp` is still a token of the name.
        """
        self.assertIn("camp", backtest_registry.tokens("Tatonka Family Camp"))
        # `II` is already dropped as a version suffix, so dropping `camp` too
        # would leave this name agreeing with any Trimm row on the brand alone.
        self.assertEqual(backtest_registry.tokens("Trimm Camp II"), ["trimm", "camp"])
        for token in ("tent", "tents", "camp", "camping"):
            with self.subTest(token=token):
                self.assertNotIn(token, CAPACITY_SLEEPER_WORDS)
        # The class words stay in the list that owns them, untouched by this
        # round: the closure rule drops them and the back-test does not.
        self.assertIn("tent", GENERIC_NAME_TOKENS)

    def test_a_family_placeholder_does_not_recover_a_specific_model(self) -> None:
        """Catches allowing a known range row into exact-model recall."""
        inventory = """\
<!-- research-purchase:section=census-corrections -->
| Resolution ID | Kind | Brand | Model | Generation | Decision ID | Source | Checked | Observed | Effect |
|---|---|---|---|---|---|---|---|---|---|
| RES-1 | range | Hilleberg | Saivo |  | D-1 | https://example.test | 2026-08-14 | Saivo 3 and Saivo 4 | row removed |

<!-- research-purchase:section=model-coverage -->
| brand | model | generation | catalogue id |
|---|---|---|---|
| Hilleberg | Saivo |  | CAT-1 |
"""
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory_path = root / "inventory.md"
            registry_path = root / "registry.json"
            inventory_path.write_text(inventory, encoding="utf-8")
            registry_path.write_text(json.dumps([SAIVO_4]), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("backtest_registry.py")),
                    "--inventory",
                    str(inventory_path),
                    "--registry",
                    str(registry_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["census_rows_enumerated"], 1)
        self.assertEqual(payload["recovered_enumerated"], 0)
        self.assertEqual(payload["missing_models"], [SAIVO_4])

    def test_a_specific_model_still_accepts_capacity_and_class_spelling(self) -> None:
        """Catches narrowing the matcher until known equivalent spellings break."""
        self.assertTrue(
            backtest_registry.matched(
                "Kelty Rumpus 4",
                ["Kelty Rumpus 4P Tent"],
            )
        )


class TheBackTestIsAMeasuredSurface(unittest.TestCase):
    """R6-3, over the third pilot's own data and the buyer's own registry."""

    def setUp(self) -> None:
        if real_project_path() is None or real_route_reports_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV} and {REAL_ROUTE_REPORTS_ENV}")
        if real_registry_path() is None:
            self.skipTest(f"set {REAL_REGISTRY_ENV}")
        self.registry = registry_models()

    def test_the_repaired_ruler_reports_the_honest_corrected_result(self) -> None:
        payload = backtest_over(self.registry)
        self.assertEqual(payload["expected"], 97)
        # 44 before this round, and 44 was never a true number: these four were
        # delivered by the pipeline and hidden by the instrument. The raw replay
        # therefore reached 48; the final corrected census is 47 because its
        # Saivo family placeholder is not an enumerated Saivo 4.
        self.assertEqual(payload["census_view"], "final-corrected")
        self.assertEqual(payload["census_rows_enumerated"], 515)
        self.assertEqual(payload["recovered_enumerated"], 47)
        self.assertEqual(payload["raw_replay"]["recovered_enumerated"], 48)
        self.assertEqual(payload["raw_replay"]["census_view"], "raw-replay")
        self.assertEqual(payload["raw_replay"]["census_rows_enumerated"], 537)
        self.assertTrue(payload["raw_replay"]["diagnostic_only"])
        self.assertEqual(payload["recovered_as_lead"], 0)
        missing = set(payload["missing_models"])
        self.assertIn(SAIVO_4, missing)
        self.assertNotIn(SAIVO_4, payload["raw_replay"]["missing_models"])
        for model in RECOVERED_BY_THE_REPAIR:
            with self.subTest(model=model):
                self.assertIn(model, self.registry)
                self.assertNotIn(model, missing)
        # And the two the wider fold would have invented are still missing,
        # which is the whole reason the fold stops where it does.
        for model in FALSE_RECOVERIES:
            with self.subTest(model=model):
                self.assertIn(model, missing)

    def test_a_name_the_census_does_not_hold_is_not_recovered(self) -> None:
        substituted = [
            item.replace("Abisko Endurance", "Abisko Vanadis")
            .replace("Keb Endurance", "Keb Vanadis")
            .replace("Rumpus", "Rumpole")
            .replace("Limestone", "Limekiln")
            for item in self.registry
        ]
        self.assertNotEqual(substituted, self.registry)
        pipeline_measurement(
            "only a registry name the census holds is recovered, whatever its spelling",
            entry_point="backtest_registry.py",
            project=str(real_project_path()), real_project=True,
            given=self.registry, mutated=substituted,
            mutation=(
                "the four names this round recovers, with their model word "
                "replaced by one the census does not carry. They differ from the "
                "census in substance rather than in a mark or a capacity "
                "spelling, so a matcher that recovered them would be recovering "
                "on the brand alone -- which is exactly what the wider fold R6-2 "
                "refused does to `Tatonka Family Camp`"
            ),
            rows_seen=("expected",),
            rows_fired_on=("recovered_enumerated",),
        )


class TheAdmissionBeatsTheAttestation(unittest.TestCase):
    """R6-5 at the freeze gate: the refusal costs the brand its exit.

    The merge names the contradiction; this is what it is worth.  A thin
    `not-published` catalogue clears the depth rule by reaching its last page,
    naming a second surface, or keeping a gap -- and `CAT-WECHSEL` and
    `CAT-ROBENS` cleared it on an attestation their own scope note contradicts.
    A fixture rather than the buyer's census because the only entry point that
    runs this contract, `validate_project.py`, crashes at `_narrowing.py:212`
    on the real project before it reaches any gate: an open fault older than
    this round, and the reason this check is not registered as a measurement.
    """

    def contract(self, scope: str, terminal: str) -> dict[str, Any]:
        content = census_contract(
            catalogues=[
                "| CAT-1 | A | UA | manufacturer | official | 2026-08-13 | "
                f"accessible | not-published | none | {scope} |"
            ],
            models=[
                "| A | One | | CAT-1 | in-class-candidate | target | | | "
                "official | 2026-08-13 | |"
            ],
            depth=[f"| CAT-1 | walked to the end | {terminal} | none | none | small range |"],
            target=["| CAT-1 | target | not-published | 1 | no | none | incomplete |"],
        )
        return validate_schema_four_census_contract(content, "")

    def test_an_attested_walk_the_scope_note_denies_buys_no_exit(self) -> None:
        walked = self.contract("brand-wide catalogue walked", "yes")
        self.assertNotIn("depth-attestation-contradicted-by-scope", walked["issues"])
        self.assertNotIn(
            "thin-catalogue-without-objective-depth-exit", walked["issues"]
        )
        denied = self.contract(
            "homepage sample only, dedicated catalogue page not walked", "yes"
        )
        self.assertIn("depth-attestation-contradicted-by-scope", denied["issues"])
        # The admission wins, so the brand stays incomplete.
        self.assertIn(
            "thin-catalogue-without-objective-depth-exit", denied["issues"]
        )

    def test_a_scope_note_alone_refuses_nothing(self) -> None:
        """No attestation, no contradiction: this rule refuses one of a pair."""
        report = self.contract(
            "homepage sample only, dedicated catalogue page not walked", "no"
        )
        self.assertNotIn("depth-attestation-contradicted-by-scope", report["issues"])


class TheCollectionSaysHowFarItWent(unittest.TestCase):
    """R6-4, R6-5 and R6-6, on the third pilot's own census.

    All three fire on this data.  A gate that fires on nothing is decoration,
    and each number here is reported beside the population it came out of.
    """

    #: A maker surface that publishes seven products and gave seven rows -- the
    #: one manufacturer surface in this census with no shortfall -- told to
    #: publish seventy.
    PUBLISHES_MORE_THAN_IT_GAVE = staticmethod(rewrite_report_surfaces(
        {"catalogue_id": "CAT-ALPS"}, {"claim": "products: 70"},
    ))
    #: A third surface attesting a completed walk while admitting no product
    #: grid was ever captured.  The admission is `CAT-REGATTA`'s own words,
    #: moved onto a catalogue that attests terminality.
    ATTESTS_A_WALK_IT_DENIES = staticmethod(rewrite_report_surfaces(
        {"catalogue_id": "CAT-DECATHLON-CZ"},
        {"alternative_scope": "product grid did not render in fetched text, only filters/facets"},
    ))
    #: The buyer's own brand, reached through a shop instead of its maker.
    THE_MAKER_BECOMES_A_SHOP = staticmethod(rewrite_report_surfaces(
        {"catalogue_id": "CAT-PINGUIN"}, {"surface_type": "retailer"},
    ))

    def setUp(self) -> None:
        if real_project_path() is None or real_route_reports_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV} and {REAL_ROUTE_REPORTS_ENV}")
        self.payload = merge_over()

    def named(self, rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
        return {str(item[key]): item for item in rows}

    def test_a_published_total_is_compared_with_what_was_collected(self) -> None:
        shortfalls = self.named(self.payload["published_count_shortfalls"], "brand")
        # 28 maker surfaces publish a total of their own; 27 of them gave fewer
        # rows than they published.
        self.assertEqual(self.payload["published_count_surfaces_compared"], 28)
        self.assertEqual(len(self.payload["published_count_shortfalls"]), 27)
        for brand, published, recorded in (
            ("Pinguin", 50, 17), ("Nordisk", 74, 16), ("Terra Nova", 31, 3),
        ):
            with self.subTest(brand=brand):
                self.assertIn(brand, shortfalls)
                self.assertEqual(shortfalls[brand]["published"], published)
                self.assertEqual(shortfalls[brand]["recorded"], recorded)
        pipeline_measurement(
            "a published catalogue count is compared with the rows collected",
            entry_point="merge_route_reports.py",
            project=str(real_project_path()), real_project=True,
            given=None, mutated=self.PUBLISHES_MORE_THAN_IT_GAVE,
            mutation=(
                "the one maker surface in this census whose published total and "
                "collected rows agree, told to publish ten times what it gave. A "
                "surface that states its own total and hands over less of it is "
                "the input this comparison exists for, and it is the only one of "
                "the twenty-eight that was not already saying so"
            ),
            rows_seen=("published_count_surfaces_compared",),
            rows_fired_on=("published_count_shortfalls",),
        )

    def test_an_attestation_is_refused_by_the_surface_that_made_it(self) -> None:
        refused = self.named(self.payload["depth_attestations_refused"], "brand")
        # Eight catalogues attest that the walk reached the last page; seven of
        # them also record that the catalogue page was never opened.
        self.assertEqual(self.payload["depth_attestations_scanned"], 8)
        self.assertEqual(len(self.payload["depth_attestations_refused"]), 7)
        for brand in ("Wechsel", "Robens"):
            with self.subTest(brand=brand):
                self.assertIn(brand, refused)
                self.assertTrue(scope_denies_catalogue_walk(refused[brand]["scope"]))
                self.assertIn("\u043a\u0430\u0442\u0430\u043b\u043e\u0433", refused[brand]["attested"])
        pipeline_measurement(
            "a depth attestation is refused where the surface says it did not walk",
            entry_point="merge_route_reports.py",
            project=str(real_project_path()), real_project=True,
            given=None, mutated=self.ATTESTS_A_WALK_IT_DENIES,
            mutation=(
                "an eighth catalogue attesting that its walk reached the last "
                "page, given another real surface's admission that the product "
                "grid never rendered. Two statements about one fact, held by one "
                "file, is the shape this check exists to refuse -- and the "
                "admission is this census's own sentence rather than one written "
                "to fit the rule"
            ),
            rows_seen=("depth_attestations_scanned",),
            rows_fired_on=("depth_attestations_refused",),
        )

    def test_a_brand_reached_only_through_shops_is_named(self) -> None:
        retail = self.named(self.payload["brands_without_manufacturer_surface"], "brand")
        self.assertEqual(self.payload["brands_scanned_for_manufacturer_surface"], 91)
        self.assertEqual(len(self.payload["brands_without_manufacturer_surface"]), 41)
        for brand, surfaces in (
            ("Tatonka", ["CAT-EX", "CAT-GLOBETROTTER"]),
            ("Hannah", ["CAT-MANDRIVNIK"]),
        ):
            with self.subTest(brand=brand):
                self.assertIn(brand, retail)
                self.assertEqual(retail[brand]["surfaces"], surfaces)
                self.assertEqual(
                    retail[brand]["state"], "manufacturer-catalogue-not-opened"
                )
        pipeline_measurement(
            "a brand reached only through shops is named, not counted as walked",
            entry_point="merge_route_reports.py",
            project=str(real_project_path()), real_project=True,
            given=None, mutated=self.THE_MAKER_BECOMES_A_SHOP,
            mutation=(
                "the buyer's own brand with its maker surface recorded as a "
                "shop. Pinguin then has thirty-four rows and nobody who went to "
                "the maker, which is exactly Tatonka's shape and exactly the "
                "state a row count cannot show"
            ),
            rows_seen=("brands_scanned_for_manufacturer_surface",),
            rows_fired_on=("brands_without_manufacturer_surface",),
        )


if __name__ == "__main__":
    unittest.main()
