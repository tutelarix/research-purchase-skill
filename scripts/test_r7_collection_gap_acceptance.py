#!/usr/bin/env python3
"""Acceptance rules for fix round R7 -- make the hole visible to the buyer.

R6 established three facts about the third pilot's collection, every one of
them out of the census's own words: 27 of 28 manufacturer catalogues gave fewer
models than the brand itself publishes, 7 of 8 attestations that a walk reached
the last page are contradicted by that surface's own scope note, and 41 of 91
brands have no manufacturer surface at all.  All three were printed in the
merge's JSON, which no buyer opens.  This round moves them to the page he does.

R7-1 A block above the list, before the table, saying what the list does not
    contain -- with each number beside the population it came from, and beside
    the smaller population that reached his table.
R7-2 A column on the row: one short state per brand, sorting, filtering and
    exporting like every other fact.
R7-3 The short reference note points at the block instead of restating it.

**This round does not move the back-test and does not claim to.** 48 of 97 is
the ceiling of what pilot 3 collected; a display changes nothing about that.
The measure here is whether a list says what it does not contain.

**And one thing this deliberately does not claim.** The page does not separate
a maker nobody visited from a shop's own label with nothing to visit -- Tatonka
is the first and Quechua is the second, and no census records which.  The
wording is provenance ("these brands are here because a shop listed them"), the
whole-census and in-table populations are both printed, and the one case a
census can decide -- the brand spelled the same as its shop -- is counted apart.

Both registered checks run the page's own JavaScript through the shipped probe:
buyer-facing behaviour is executed, not read.
"""

from __future__ import annotations

import json
import unittest
from typing import Any

from _buyer_page_probe import node_available
from _collection_depth import (
    BRAND_STATE_ATTESTED_NOT_WALKED, BRAND_STATE_NOT_OPENED,
    BRAND_STATE_SHORT_OF_PUBLISHED, brand_states, census_collection_depth,
)
from _pipeline_acceptance import (
    PAGE_ENTRY_POINT, REAL_PROJECT_ENV, notes_with, page_over,
    pipeline_measurement, project_notes, real_project_path, table_over,
)


#: What the rendered block is asked for: the populations the page scanned, the
#: findings it printed, and the text it printed them in.  Everything is read
#: back out of the page after its own script has run.
GAP_PROBE = """
const box=document.getElementById('gap');
const html=String(box.innerHTML||'');
const g=DATA.collection_gap||{};
JSON.stringify({
  hidden: !!box.hidden,
  populations: (g.brands_scanned||0)+(g.catalogues_compared||0)+(g.attestations_scanned||0),
  named: (html.match(/class="chip/g)||[]).length,
  text: html.replace(/<[^>]*>/g,' '),
  rows: ROWS.length,
  rows_with_state: ROWS.filter(r=>r.brand_state).length,
  state_column: COLS.filter(c=>c.k==='brand_state').length,
  states: ROWS.filter(r=>r.brand_state).map(r=>r.brand+'|'+r.brand_state),
  detail_names_state: ROWS.some(r=>r.brand_state&&detail(r).indexOf(r.brand_state)>=0)
})
"""

#: R7-2 exercised: the state has to filter, group and export like a column,
#: because a buyer cannot ask a marker for the rows it applies to.
COLUMN_PROBE = """
const col=COLS.find(c=>c.k==='brand_state');
const dist=distinct('brand_state');
const before=ROWS.filter(pass).length;
filt['brand_state']={eq:L['brand_state_""" + BRAND_STATE_NOT_OPENED + """']};
const filtered=ROWS.filter(pass).length;
render();
const side=String(document.getElementById('dists').innerHTML||'');
delete filt['brand_state'];
JSON.stringify({
  column_type: col?col.t:null,
  distinct_values: dist,
  rows_before_filter: before,
  rows_when_filtered_to_never_opened: filtered,
  side_panel_offers_it: side.indexOf('brand_state')>=0,
  csv_header_has_it: COLS.filter(c=>!c.h).some(c=>c.k==='brand_state')
})
"""

#: The one manufacturer surface in this census whose published total and
#: collected rows agree, told to publish ten times what it gave.
ALPS_PUBLISHES_MORE = {
    "alpsmountaineering.com/tents/camping.html | 2026-08-13 | accessible | products: 7 |":
        "alpsmountaineering.com/tents/camping.html | 2026-08-13 | accessible | products: 70 |",
}
#: The buyer's own brand, with its maker's published total set to exactly what
#: this census collected from it.
PINGUIN_PUBLISHES_WHAT_IT_GAVE = {
    "pinguin.cz/stany/pinguin | 2026-08-13 | accessible | products: 50 |":
        "pinguin.cz/stany/pinguin | 2026-08-13 | accessible | products: 17 |",
}


class TheCensusStillAnswersTheSameWay(unittest.TestCase):
    """R7's rule is R6's rule, in a module both readers import.

    The merge computes this over the route reports it is merging and the page
    computes it over the census as it stands.  Two copies of one comparison
    would be two answers, and the second one would be the one the buyer reads.
    """

    def setUp(self) -> None:
        source = real_project_path()
        if source is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        inventory = ""
        for name, text in project_notes(source).items():
            if "research-purchase:section=model-coverage" in text:
                inventory = text
                break
        if not inventory:
            self.skipTest("this real project carries no census")
        self.report = census_collection_depth(inventory)

    def test_the_three_comparisons_fire_on_this_census(self) -> None:
        report = self.report
        self.assertEqual(report["published_count_surfaces_compared"], 28)
        self.assertEqual(len(report["published_count_shortfalls"]), 27)
        self.assertEqual(report["depth_attestations_scanned"], 8)
        self.assertEqual(len(report["depth_attestations_refused"]), 7)
        self.assertEqual(report["brands_scanned_for_manufacturer_surface"], 91)
        self.assertEqual(len(report["brands_without_manufacturer_surface"]), 41)

    def test_one_state_per_brand_worst_first(self) -> None:
        states = brand_states(self.report)
        self.assertEqual(states["tatonka"]["state"], BRAND_STATE_NOT_OPENED)
        self.assertEqual(states["wechsel"]["state"], BRAND_STATE_ATTESTED_NOT_WALKED)
        self.assertEqual(states["pinguin"]["state"], BRAND_STATE_SHORT_OF_PUBLISHED)
        self.assertEqual(states["pinguin"]["published"], 50)
        self.assertEqual(states["pinguin"]["recorded"], 17)

    def test_only_a_shop_named_after_its_brand_is_counted_as_one(self) -> None:
        """The refusal, kept as an assertion.

        `Obelink` is sold on `CAT-OBELINK` at `obelink.nl`, and that is the
        whole of what a census can decide.  `Quechua` is Decathlon's label and
        `GreenCamp` is a marketplace label; neither is separable from Tatonka
        by anything recorded here, so neither is claimed.
        """
        named = {
            item["brand"]
            for item in self.report["brands_without_manufacturer_surface"]
            if item["named_after_its_shop"]
        }
        self.assertEqual(named, {"Obelink"})
        listed = {
            item["brand"] for item in self.report["brands_without_manufacturer_surface"]
        }
        for brand in ("Tatonka", "Quechua", "GreenCamp"):
            with self.subTest(brand=brand):
                self.assertIn(brand, listed)


class TheBuyerMeetsTheHoleBeforeTheList(unittest.TestCase):
    """R7-1 and R7-2, executed: the page's own script, run over the real project."""

    def setUp(self) -> None:
        source = real_project_path()
        if source is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        if not node_available():
            self.skipTest("needs node")
        self.notes = project_notes(source)
        self.seen = page_over(self.notes, GAP_PROBE)

    def test_the_page_names_the_shortfall_with_both_numbers(self) -> None:
        text = self.seen["text"]
        self.assertFalse(self.seen["hidden"])
        # Every brand the work order names, with the number its maker publishes
        # and the number this census holds.
        for brand, published, recorded in (
            ("Vango", 93, 14), ("Coleman", 62, 2), ("Yate", 43, 2),
            ("Pinguin", 50, 17), ("Terra Nova", 31, 3),
        ):
            with self.subTest(brand=brand):
                self.assertIn(f"{brand} {published} → {recorded}", text)
        # And the counts, each beside the population it came out of.
        self.assertIn("27 of 28", text)
        self.assertIn("7 of 8", text)
        self.assertIn("41 of 91", text)
        self.assertIn("30 of 65", text)

    def test_the_page_does_not_accuse_a_shop_label_of_a_missing_catalogue(self) -> None:
        text = self.seen["text"]
        self.assertIn("only because a shop listed them", text)
        self.assertIn("no separate maker catalogue", text)
        self.assertIn("does not record which", text)

    def test_the_summary_is_a_summary(self) -> None:
        """75 findings, one block: the rest sit behind a control he opens."""
        self.assertEqual(self.seen["named"], 41 + 27 + 6)
        raw = json.dumps(self.seen["text"])
        self.assertLess(len(raw), 4000, "the block above the list is a summary")

    def test_a_gap_the_census_does_not_hold_is_not_printed(self) -> None:
        pipeline_measurement(
            "the buyer's page names what the list does not contain",
            entry_point=PAGE_ENTRY_POINT,
            project=str(real_project_path()), real_project=True,
            given=self.notes,
            mutated=notes_with(self.notes, ALPS_PUBLISHES_MORE),
            mutation=(
                "the one maker surface in this census whose published total and "
                "collected rows agree, told to publish ten times what it gave. "
                "It is the only one of the twenty-eight not already short, so a "
                "page that printed a constant instead of reading the census "
                "would print the same block over both inputs"
            ),
            rows_seen=("populations",),
            rows_fired_on=("named",),
            probe=GAP_PROBE,
        )

    def test_a_row_carries_its_brands_state(self) -> None:
        self.assertEqual(self.seen["rows"], 204)
        self.assertEqual(self.seen["state_column"], 1)
        self.assertEqual(self.seen["rows_with_state"], 141)
        self.assertTrue(self.seen["detail_names_state"])
        states = dict(item.split("|", 1) for item in self.seen["states"])
        self.assertEqual(states["Tatonka"], "maker's catalogue never opened")
        self.assertEqual(
            states["Pinguin"], "fewer collected than the maker publishes"
        )

    def test_the_state_is_a_working_column_and_not_an_ornament(self) -> None:
        """Filter, side panel, sort and export, run rather than read.

        A marker beside a brand would have been cheaper and would have been
        decoration: the buyer cannot ask a marker for the rows it applies to.
        """
        seen = page_over(self.notes, COLUMN_PROBE)
        self.assertEqual(seen["column_type"], "cat")
        self.assertIn("maker's catalogue never opened", seen["distinct_values"])
        # Clicking the state filters the list rather than only labelling it.
        self.assertEqual(seen["rows_before_filter"], 98)
        self.assertEqual(seen["rows_when_filtered_to_never_opened"], 32)
        self.assertTrue(seen["side_panel_offers_it"])
        self.assertTrue(seen["csv_header_has_it"])

    def test_a_brand_whose_catalogue_was_fully_collected_carries_no_state(self) -> None:
        pipeline_measurement(
            "a brand's own line says how its catalogue was collected",
            entry_point=PAGE_ENTRY_POINT,
            project=str(real_project_path()), real_project=True,
            given=self.notes,
            mutated=notes_with(self.notes, PINGUIN_PUBLISHES_WHAT_IT_GAVE),
            mutation=(
                "the buyer's own brand with its maker's published total set to "
                "exactly the seventeen rows this census holds. A brand whose "
                "catalogue was collected to its published end is the row this "
                "column must leave blank, and Pinguin is the brand whose eleven "
                "rows make that visible on the largest line count in the table"
            ),
            rows_seen=("rows",),
            rows_fired_on=("rows_with_state",),
            probe=GAP_PROBE,
        )


class TheShortNoteSendsTheBuyerToTheBlock(unittest.TestCase):
    """R7-3.

    The buyer's own note is prose he and his agent write, and this package has
    been bitten every time it tried to gate prose.  What is asserted is the
    template that seeds the note: the pointer is one line, it does not restate
    the gaps, and deleting it is a visible change to a file under review.
    """

    def test_the_market_overview_template_points_at_the_block(self) -> None:
        from _pipeline_acceptance import SCRIPTS

        template = (
            SCRIPTS.parent / "assets" / "project-templates" / "user"
            / "20 — Market overview and broad list.md"
        )
        text = template.read_text(encoding="utf-8")
        section = text.split(
            "<!-- research-purchase:section=category-profile-view -->", 1
        )[1]
        self.assertIn("does **not** contain", section)
        self.assertIn("Known to be incomplete", section)
        # It points; it does not restate. A second copy of the findings in a
        # note is the drift the same section already refuses for the rows.
        self.assertNotIn("27 of 28", section)
        self.assertNotIn("41 of 91", section)


class TheGeneratorReportsTheSameNumbersItRendered(unittest.TestCase):
    """The payload behind the block, read from the shipped builder's own output."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.payload = table_over(project_notes(real_project_path()))

    def gap(self) -> dict[str, Any]:
        gap = self.payload.get("collection_gap")
        self.assertIsNotNone(gap, "the payload carries no collection gap")
        return gap

    def test_the_populations_travel_with_the_counts(self) -> None:
        gap = self.gap()
        self.assertEqual(gap["catalogues_compared"], 28)
        self.assertEqual(len(gap["shortfalls"]), 27)
        self.assertEqual(gap["shortfalls_in_table"], 16)
        self.assertEqual(gap["attestations_scanned"], 8)
        self.assertEqual(len(gap["attestations_refused"]), 7)
        self.assertEqual(len(gap["attestations_refused_brands"]), 6)
        self.assertEqual(gap["brands_scanned"], 91)
        self.assertEqual(len(gap["brands_not_opened"]), 41)
        self.assertEqual(gap["brands_in_table"], 65)
        self.assertEqual(gap["brands_not_opened_in_table"], 30)
        self.assertEqual(gap["brands_named_after_their_shop"], 1)

    def test_the_shortfall_the_merge_reports_is_the_shortfall_the_page_shows(
        self,
    ) -> None:
        """One rule, two readers, and the census is what both of them read."""
        by_brand = {item["brand"]: item for item in self.gap()["shortfalls"]}
        self.assertEqual(by_brand["Coleman"]["published"], 62)
        # 2 here and 3 after a re-merge: this census is the frozen one, and the
        # page reports the project it was given rather than an earlier run's
        # number. That is the whole reason the rule is computed and not quoted.
        self.assertEqual(by_brand["Coleman"]["recorded"], 2)
        self.assertTrue(by_brand["Vango"]["in_table"])
        self.assertFalse(by_brand["Yate"]["in_table"])


if __name__ == "__main__":
    unittest.main()
