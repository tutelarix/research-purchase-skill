#!/usr/bin/env python3
"""Acceptance rules for fix round R8 -- section A of the plan, finished.

Section A is *completeness of the search*, and the six items left in it were
about where a list comes from and how honestly it is written down.

R8-1 A1 The brand list is built from the buyer's own market.  The ladder gate
    for this was implemented, dispatched, listed in `PHASES` -- and offered
    nowhere a buyer's agent could run it.  It is a `--gate` now, and over the
    third pilot it reports 0 of 1 national aggregator, 0 of 1 distributor and
    0 of 2 national retailers.
R8-2 A4 The country set of the international step is stated, editable in the
    contract, and the gate prints which of the row and the constant it used.
R8-3 A5 The buyer's locale -- market, search language, comparison currency --
    is one machine-readable question at the first gate.
R8-4 A6 Brand catalogue completeness is *measured* rather than waited for: the
    pair `ours N against M` is computed from the census's own surfaces.
R8-5 A8 Availability is four states, `to-order` among them, each with a line
    saying how it was established.
R8-6 A11 A value that carries a span is not silently ranked by one end of it,
    and a value may not declare a product unavailable outright.

**What this round does not move, and why.**  The back-test stays at 48 of 97.
Every item here changes how a *future* run collects: a brand list built from
the buyer's market, a locale asked before the first query, a fourth
availability state, a span kept instead of collapsed.  None of them can reach
back into six sealed route reports and collect what those routes did not.  The
one item that could have moved a number -- A11's merge check -- finds zero on
this census by construction, because the span it looks for was destroyed at
collection and there is nothing left to compare.
"""

from __future__ import annotations

import unittest
from typing import Any

from _buyer_page_probe import node_available
from _coverage_rules import (
    AVAILABILITY_STATES, BUYER_LOCALE_ROWS, INTERNATIONAL_MARKET_SET,
    availability_basis, derive_availability, measured_brand_catalogue_counts,
)
from _pipeline_acceptance import (
    PAGE_ENTRY_POINT, REAL_PROJECT_ENV, freeze_gate_over, notes_with,
    page_over, pipeline_measurement, project_notes, real_project_path,
)
from _category_profile import validate_category_profile
from _phase_contract import validate_phase_gate
from _semantic_contract import (
    absolute_unavailability_verdict, source_span, span_collapsed_to_one_number,
)
from merge_route_reports import collection_span_errors


#: What the generated page was asked, after its own script ran.
FINDINGS_PROBE = """
const spans=(DATA.notices||[]).filter(n=>n.kind==='span-collapsed-to-one-number');
const verdicts=(DATA.notices||[]).filter(n=>n.kind==='absolute-unavailability-verdict');
const printed=String(document.getElementById('notices').innerHTML||'');
JSON.stringify({
  values: DATA.rows.reduce((n,r)=>n+((r.facts||[]).length),0),
  cells: ROWS.length*DATA.fact_columns.length,
  spans: spans.length?spans[0].rows.length:0,
  span_rows: spans.length?spans[0].rows.map(r=>r.model_key+'|'+r.column+'|'+r.endpoint):[],
  verdicts: verdicts.length?verdicts[0].rows.length:0,
  verdict_rows: verdicts.length?verdicts[0].rows.map(r=>r.model_key):[],
  printed_span: printed.indexOf('ranked by one end')>=0,
  printed_verdict: printed.indexOf('declare the product unavailable')>=0,
  printed: printed
})
"""

#: R9-2: the availability column, asked for after the page's own script ran.
AVAILABILITY_PROBE = """
const col=COLS.find(c=>c.k==='availability');
const counts={};
ROWS.forEach(r=>{counts[r.availability]=(counts[r.availability]||0)+1});
render();
const side=String(document.getElementById('dists').innerHTML||'');
const sample=ROWS.filter(r=>r._avail&&r._avail.channels>0)[0];
JSON.stringify({
  column: col?col.l:null,
  type: col?col.t:null,
  distinct: distinct('availability'),
  counts: counts,
  side_panel: side.indexOf('data-k="availability"')>=0,
  csv: COLS.filter(c=>!c.h).some(c=>c.k==='availability'),
  sample_basis: sample?sample._avail.basis:null,
  detail_has_basis: sample?detail(sample).indexOf('How established')>=0:false
})
"""

#: One of the four real price rows whose span survived collection, reworded so
#: the span is gone. The amount the buyer ranks by does not change.
ONE_SPAN_REWRITTEN = {
    "5410-6553 UAH depending on seller on Rozetka":
        "6553 UAH at the dearest seller on Rozetka",
}
#: One of the eight outright verdicts, bounded to the shop that was checked.
ONE_VERDICT_BOUNDED = {
    "| M-156 | F-07 | unavailable |":
        "| M-156 | F-07 | not found in stock on rozetka.ua |",
}


def real_notes() -> dict[str, str]:
    return project_notes(real_project_path())


class TheBrandListComesFromTheBuyersMarket(unittest.TestCase):
    """R8-1, R8-2 and R8-3, over the third pilot through the gate that reads them."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.files = {
            document_id: text
            for document_id, text in _documents(real_notes()).items()
        }
        self.report = validate_phase_gate(
            self.files, "quick", "single-pass", "brand-enumeration"
        )

    def test_the_ladder_is_reported_class_by_class(self) -> None:
        ladder = self.report["details"]["national_ladder"]
        # A1, on the buyer's own census: not one of the three national classes
        # the ladder requires was ever recorded.
        self.assertEqual(
            {name: item["recorded"] for name, item in ladder.items()},
            {
                "national-aggregator": 0,
                "national-distributor": 0,
                "national-retailer": 0,
            },
        )
        self.assertEqual(
            {name: item["required"] for name, item in ladder.items()},
            {
                "national-aggregator": 1,
                "national-distributor": 1,
                "national-retailer": 2,
            },
        )
        # And the gate says why it could not check: this contract predates the
        # row that names the buyer's market.
        self.assertIn(
            "buyer-market-code-not-declared-pre-r1:"
            "national-aggregator,national-distributor,national-retailer",
            self.report["warnings"],
        )

    def test_the_country_set_is_stated_and_its_source_named(self) -> None:
        details = self.report["details"]
        self.assertEqual(details["international_market_set"], list(INTERNATIONAL_MARKET_SET))
        self.assertEqual(
            details["international_market_set_source"],
            "default-constant:INTERNATIONAL_MARKET_SET in scripts/_coverage_rules.py",
        )
        # A4's set is US, UK, DE, IT, PL plus the buyer's own market; Czechia is
        # deliberately absent, because Pinguin should have been found by
        # searching Ukraine.
        self.assertNotIn("CZ", details["international_market_set"])

    def test_the_locale_is_one_question_and_the_gate_names_what_is_missing(self) -> None:
        details = self.report["details"]
        self.assertEqual(
            sorted(details["buyer_locale"]),
            sorted(key for key, _label in BUYER_LOCALE_ROWS),
        )
        # Every part absent on this contract, and named rather than assumed.
        self.assertEqual(
            details["buyer_locale_rows_absent"],
            ["market", "search_language", "comparison_currency"],
        )
        self.assertIn(
            "buyer-locale-not-declared:comparison_currency,market,search_language",
            self.report["warnings"],
        )

    def test_a_market_code_turns_the_ladder_from_unchecked_into_checked(self) -> None:
        """The gate stops warning and starts counting the moment it can."""
        files = dict(self.files)
        # This contract predates the row, so the row is added rather than
        # filled -- which is exactly the migration a real project would make.
        files["decision-contract"] = files["decision-contract"].replace(
            "| Hard product constraints |",
            "| Buyer market code | UA |\n| Hard product constraints |",
            1,
        )
        report = validate_phase_gate(files, "quick", "single-pass", "brand-enumeration")
        ladder = report["details"]["national_ladder"]
        # ES-02 is a UA retailer-brand-facet row, so the retailer class scores
        # one of the two it needs and the other two classes stay at zero.
        self.assertEqual(ladder["national-retailer"]["recorded"], 1)
        self.assertEqual(ladder["national-aggregator"]["recorded"], 0)
        self.assertIn(
            "national-enumeration-ladder-incomplete:UA:"
            "national-aggregator(0/1),national-distributor(0/1),national-retailer(1/2)",
            report["issues"],
        )


class BrandCompletenessIsMeasured(unittest.TestCase):
    """R8-4, and the shape of teeth that survives R6's refusal."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        self.census = _census(real_notes())

    def test_the_pair_is_computed_from_the_census_itself(self) -> None:
        measured = measured_brand_catalogue_counts(self.census)
        # 28 maker surfaces publish a total; every one of them is now a pair.
        self.assertEqual(len(measured), 28)
        self.assertEqual(measured["pinguin"]["models_ours"], 17)
        self.assertEqual(measured["pinguin"]["models_catalogue"], 50)
        self.assertFalse(measured["pinguin"]["complete"])
        # The one brand whose catalogue was walked to its published end.
        self.assertTrue(measured["alpsmountaineering"]["complete"])
        # The evidence is the surface row, which already records both.
        self.assertEqual(
            measured["pinguin"]["catalogue_source"], "pinguin.cz/stany/pinguin"
        )
        self.assertEqual(measured["pinguin"]["catalogue_checked"], "2026-08-13")

    def test_a_measured_shortfall_names_the_brand_and_does_not_block(self) -> None:
        report = freeze_gate_over(real_project_path())
        completeness = report["gate_details"]["brand_catalogue_completeness"]
        states = {}
        for item in completeness["per_brand"]:
            states[item["state"]] = states.get(item["state"], 0) + 1
        # Before this round every one of the 84 read `not-recorded`.
        self.assertEqual(states.get("below-threshold"), 25)
        self.assertEqual(states.get("complete"), 1)
        self.assertEqual(states.get("not-recorded"), 58)
        named = [
            warning for warning in report["gate_warnings"]
            if warning.startswith("brand-catalogue-incomplete:")
        ]
        self.assertEqual(len(named), 1)
        for brand in ("Pinguin", "Vango", "Terra Nova", "Nordisk"):
            with self.subTest(brand=brand):
                self.assertIn(brand, named[0])
        # The count of names is a report, never the whole story: R9-1 is the
        # round where the same numbers looked fine and the gate had stopped
        # refusing. A measured shortfall is named *and* refuses the claim; only
        # a measured pair that reached the catalogue's published end is
        # evidence that the catalogue was walked.
        self.assertNotIn("brand-catalogue-incomplete", report["gate_issues"])
        blocked = completeness["claim_without_catalogue_enumeration"]
        self.assertEqual(len(blocked), 82)
        for brand in ("Coleman", "Pinguin", "Vango", "Husky"):
            with self.subTest(brand=brand):
                self.assertIn(brand, blocked)
        # The one brand whose catalogue was walked to its published end.
        self.assertNotIn("ALPS Mountaineering", blocked)

    def test_a_forged_maker_surface_buys_nothing(self) -> None:
        """The auditor's attack on R8, kept as a test.

        R8 filled the catalogue count, the source and the date from any maker
        surface that published a total, so the page's *existence* became the
        evidence that its catalogue had been walked. Adding one fabricated row
        took Husky off the blocked list carrying `ours 0 against 90`.
        """
        forged = notes_with(
            real_notes(),
            {
                "| CAT-HUSKY | Husky |":
                    "| CAT-HUSKY-SHOP | Husky | CZ | manufacturer | husky.cz | "
                    "2026-08-13 | accessible | products: 90 |  |  |\n| CAT-HUSKY | Husky |",
            },
        )
        report = freeze_gate_over(_written(forged))
        completeness = report["gate_details"]["brand_catalogue_completeness"]
        measured = {item["brand"]: item for item in completeness["per_brand"]}
        # The pair is still measured and still reported -- that part of R8 was
        # right and stays.
        self.assertEqual(measured["Husky"]["models_ours"], 0)
        self.assertEqual(measured["Husky"]["models_catalogue"], 90)
        # And it buys the claim nothing at all.
        self.assertIn("Husky", completeness["claim_without_catalogue_enumeration"])
        self.assertEqual(len(completeness["claim_without_catalogue_enumeration"]), 82)

    def test_the_measurement_watches_what_the_gate_refuses(self) -> None:
        """R9-1's other half, and the general lesson it carries.

        R8 pointed this measurement at `below_threshold` -- the list of brands
        the gate *names* -- and watched it move 25 -> 24 under a mutation, green.
        In the same round the list of brands the gate *refused* went 57 -> 58 and
        nothing was looking at it. A gate that weakens always shows up as fewer
        refusals; it need not shorten the report at all. So the count named here
        is the one the refusal is spelled in.
        """
        pipeline_measurement(
            "brand catalogue completeness is measured, not waited for",
            entry_point="validate_project.py --gate inventory-freeze",
            project=str(real_project_path()), real_project=True,
            given=real_project_path(),
            mutated=_written(
                notes_with(
                    real_notes(),
                    {"alpsmountaineering.com/tents/camping.html | 2026-08-13 | accessible | products: 7 |":
                     "alpsmountaineering.com/tents/camping.html | 2026-08-13 | accessible | products: 70 |"},
                )
            ),
            mutation=(
                "the one brand in this census whose collected rows reach its "
                "maker's published total, told to publish ten times as many. It "
                "is the only brand the claim check currently accepts, so it is "
                "the only row on which an acceptance can be shown to be earned "
                "rather than assumed -- and a mutation that merely lengthened "
                "the report would leave this number where it was"
            ),
            rows_seen=(
                "gate_details", "brand_catalogue_completeness", "per_brand",
            ),
            rows_fired_on=(
                "gate_details", "brand_catalogue_completeness",
                "claim_without_catalogue_enumeration",
            ),
        )


class AvailabilityIsFourStates(unittest.TestCase):
    """R8-5.  A page that would not open is not a product that cannot be bought."""

    def test_the_four_states_and_the_order_between_them(self) -> None:
        self.assertEqual(
            sorted(AVAILABILITY_STATES),
            [
                "available", "not-found-in-accessible-channels",
                "not-found-in-checked-channels", "to-order", "unknown",
            ],
        )
        for checks, expected in (
            ([_channel("accessible", "in-stock")], "available"),
            ([_channel("accessible", "to-order")], "to-order"),
            ([_channel("403", "unknown")], "not-found-in-accessible-channels"),
            ([_channel("accessible", "out-of-stock")], "not-found-in-checked-channels"),
            (
                [_channel("accessible", "out-of-stock"), _channel("403", "unknown")],
                "not-found-in-accessible-channels",
            ),
            (
                [_channel("accessible", "to-order"), _channel("403", "unknown")],
                "to-order",
            ),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(derive_availability(checks), expected)

    def test_a_blocked_channel_says_so_in_words(self) -> None:
        line = availability_basis([_channel("403", "unknown", "CH-9")])
        self.assertIn("page exists", line)
        self.assertIn("check it yourself", line)
        # And it never reads as an absence.
        self.assertFalse(absolute_unavailability_verdict(line))

    def test_the_verdict_rule_reads_the_headline_and_not_the_detail(self) -> None:
        self.assertTrue(absolute_unavailability_verdict("unavailable"))
        self.assertTrue(
            absolute_unavailability_verdict("unavailable (sold out at one reseller)")
        )
        # A brand status this package defines, and a bounded observation.
        self.assertFalse(absolute_unavailability_verdict("channel-unavailable"))
        self.assertFalse(
            absolute_unavailability_verdict("in-ua (prom.ua; listing marked unavailable)")
        )
        self.assertFalse(absolute_unavailability_verdict("eu-order (bergfreunde.eu)"))


class AFieldCarriesWhatTheSourceWrote(unittest.TestCase):
    """R8-6.  A span the source gave, and one number the buyer ranks by."""

    def test_the_span_rule_reads_both_sides_the_same_way(self) -> None:
        self.assertEqual(source_span("4-5"), (4.0, 5.0))
        self.assertEqual(source_span("5410-6553 UAH"), (5410.0, 6553.0))
        self.assertIsNone(source_span("5"))
        # A descending pair is two numbers, not a span.
        self.assertIsNone(source_span("2024-2019"))
        # The plan's own fixture: the source says `4-5`, the row says `5`.
        self.assertTrue(span_collapsed_to_one_number("4–5 osob", "5 osob"))
        self.assertFalse(span_collapsed_to_one_number("4–5 osob", "4–5"))
        self.assertFalse(span_collapsed_to_one_number("4–5", "7"))

    def test_the_merge_check_finds_nothing_here_and_says_why(self) -> None:
        """The honest half of A11, kept as an assertion rather than a claim.

        `Pinguin Tornado 4 Duralu` reads `stated 5 osob` where the maker writes
        `4-5`.  The collector wrote a reading in place of the quote, so the
        census holds no span to compare a number against -- which is precisely
        the fault, and precisely why rule 1 is about collecting and not about
        merging.  A check that fired here would be finding something the data
        cannot contain.
        """
        rows = [
            {"brand": "Pinguin", "model": "Tornado 4 Duralu",
             "note": "stated 5 osob", "hard_results": "", "boundary_evidence": ""},
        ]
        self.assertEqual(collection_span_errors(rows), [])
        # And it does fire the moment the quote survives collection.
        kept = [
            {"brand": "Pinguin", "model": "Tornado 4 Duralu",
             "note": "maker states 4–5 osob", "hard_results": "5",
             "boundary_evidence": ""},
        ]
        found = collection_span_errors(kept)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["quoted_in"], "note")
        self.assertEqual(found[0]["carried"], "5")


class ThePageSaysWhatTheRankingDid(unittest.TestCase):
    """R8-5 and R8-6 on the buyer's own page, executed."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        if not node_available():
            self.skipTest("needs node")
        self.notes = real_notes()
        self.documents = _documents(self.notes)
        self.seen = page_over(self.notes, FINDINGS_PROBE)

    def test_four_real_values_are_ranked_by_one_end_of_a_span(self) -> None:
        # One former fifth row is a physical dimension tuple. It is no longer
        # ranked by its first axis, so only genuine scalar spans reach this rule.
        self.assertEqual(self.seen["spans"], 4)
        self.assertTrue(self.seen["printed_span"])
        endpoints = {
            item.split("|")[0]: item.split("|")[2] for item in self.seen["span_rows"]
        }
        # One price is ranked at the bottom of its range and three at the top,
        # and the buyer sorts them against each other.
        self.assertEqual(endpoints["M-050"], "low")
        self.assertEqual(endpoints["M-086"], "high")
        self.assertEqual(endpoints["M-147"], "high")

    def test_eight_real_values_declare_a_product_unavailable_outright(self) -> None:
        self.assertEqual(self.seen["verdicts"], 8)
        self.assertTrue(self.seen["printed_verdict"])

    def test_a_span_the_census_does_not_carry_is_not_reported(self) -> None:
        pipeline_measurement(
            "a value ranked by one end of a span says so",
            entry_point=PAGE_ENTRY_POINT,
            project=str(real_project_path()), real_project=True,
            given=self.notes,
            mutated=notes_with(self.notes, ONE_SPAN_REWRITTEN),
            mutation=(
                "one of the four real prices whose span survived collection, "
                "reworded to name only the amount it is ranked by. The number "
                "the buyer sorts on does not change, so a check reading the "
                "sort key alone could not tell the two inputs apart; only "
                "reading what the source wrote can"
            ),
            rows_seen=("values",),
            rows_fired_on=("spans",),
            probe=FINDINGS_PROBE,
        )

    def test_the_four_states_reach_the_column_the_buyer_reads(self) -> None:
        """R9-2.  The derivation governed a table the buyer never opens.

        The pilot's own limit, recorded rather than papered over: this project
        has 98 channel rows, **zero blocked and zero `to-order`**, so those two
        branches cannot be exercised further on this data.  What can be shown
        here is that every row carries a derived state and the line that says
        how it was established, and that `no channel checked` stays a different
        answer from `not available`.
        """
        seen = page_over(self.notes, AVAILABILITY_PROBE)
        self.assertEqual(seen["column"], "Availability")
        self.assertEqual(seen["type"], "cat")
        self.assertEqual(
            seen["counts"],
            {
                "in stock": 97,
                "not available in the channels checked": 1,
                "no channel checked": 106,
            },
        )
        # Never collapsed: 106 rows nobody checked are not 106 rows that cannot
        # be bought.
        self.assertIn("no channel checked", seen["distinct"])
        self.assertTrue(seen["side_panel"])
        self.assertTrue(seen["csv"])
        self.assertTrue(seen["detail_has_basis"])
        self.assertEqual(seen["sample_basis"], "CH-001: in-stock")

    def test_the_gate_refuses_the_verdict_the_page_only_named(self) -> None:
        """R9-2's other half: the record itself, not the view of it."""
        report = validate_category_profile(
            self.documents["decision-contract"], self.documents["inventory"],
            self.documents["facts"], "", None,
        )
        self.assertIn("availability-verdict-not-bounded", report["issues"])
        named = report["details"]["unbounded_availability_verdicts"]
        self.assertEqual(len(named), 8)
        for model_key in ("M-025", "M-077", "M-104", "M-119", "M-156"):
            with self.subTest(model_key=model_key):
                self.assertTrue(any(item.startswith(f"{model_key}/") for item in named))
        # And a bounded rewrite of the same claim is accepted.
        bounded = validate_category_profile(
            self.documents["decision-contract"], self.documents["inventory"],
            self.documents["facts"].replace(
                "| M-156 | F-07 | unavailable |",
                "| M-156 | F-07 | not found in stock on rozetka.ua |", 1,
            ),
            "", None,
        )
        self.assertEqual(
            len(bounded["details"]["unbounded_availability_verdicts"]), 7
        )

    def test_a_bounded_absence_is_not_a_verdict(self) -> None:
        pipeline_measurement(
            "a recorded value may not declare a product unavailable outright",
            entry_point=PAGE_ENTRY_POINT,
            project=str(real_project_path()), real_project=True,
            given=self.notes,
            mutated=notes_with(self.notes, ONE_VERDICT_BOUNDED),
            mutation=(
                "the one bare `unavailable` in this census, rewritten as the "
                "bounded observation it should always have been. It is the same "
                "claim about the same tent, minus the part a finite search "
                "cannot establish, and the third pilot wrote the unbounded form "
                "twice on tents the buyer then found in seconds"
            ),
            rows_seen=("values",),
            rows_fired_on=("verdicts",),
            probe=FINDINGS_PROBE,
        )


def _channel(access: str, offer: str, channel_id: str = "CH-1") -> dict[str, str]:
    return {
        "relevant": "yes", "access_status": access, "offer_status": offer,
        "channel_id": channel_id, "channel_type": "retailer",
    }


def _documents(notes: dict[str, str]) -> dict[str, str]:
    """Notes keyed by the document id each one declares."""
    import re

    documents: dict[str, str] = {}
    for text in notes.values():
        found = re.search(r"research-purchase:id=([a-z0-9-]+)", text)
        if found:
            documents[found.group(1)] = text
    return documents


def _census(notes: dict[str, str]) -> str:
    for text in notes.values():
        if "research-purchase:section=model-coverage" in text:
            return text
    return ""


def _written(notes: dict[str, str]) -> Any:
    """A mutated set of notes written out as a project directory."""
    import tempfile
    from pathlib import Path

    from _pipeline_acceptance import write_notes

    root = Path(tempfile.mkdtemp())
    return write_notes(notes, root)


if __name__ == "__main__":
    unittest.main()
