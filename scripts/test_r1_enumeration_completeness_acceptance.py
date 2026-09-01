#!/usr/bin/env python3
"""Acceptance invariants for work order R1 -- enumeration completeness.

The skill exists so the buyer does not miss an interesting model, and the third
pilot recalled 47 % of his hand-built registry.  Every rule here is one of the
four ways that number was lost:

- R1-1: a name a route read in a source had nowhere to go, so `Pinguin Campus 4`
  -- the tent the buyer finally bought -- was quoted in prose and never became a
  census row.  Now it is promoted, and promoted as a lead: never a finding, never
  coverage, never a candidate on its own.
- R1-2: the brand list was built from a US-localised index for a buyer who shops
  in Ukraine, and the gate could be satisfied without a single national channel.
- R1-3: a truncated enumeration is internally consistent, so a brand stopped at
  its front page reported the same as one walked to its end.
- R1-4: `Coleman 4/6/8/10 Person Instant Camping` is four products, and the
  census took the marketplace title as one model.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _census_contract import validate_schema_four_census_contract
from _census_corrections import (
    LINE_NAME_PATTERN_LABELS, LINE_NAME_SOURCE_SURFACE_TYPES, line_name_match,
    line_name_note_label,
)
from _coverage_rules import (
    BRAND_CATALOGUE_COMPLETENESS_THRESHOLD, NATIONAL_CHANNEL_SURFACE_TYPES,
    NATIONAL_LADDER_CLASSES, RETAIL_CHANNEL_SURFACE_TYPES,
    _validate_brand_inventory_freeze, _validate_schema_two_model_coverage,
)
from _semantic_contract import MODEL_STATUSES
from _phase_contract import validate_phase_gate
from _route_report import validate_route_payload
from normalize_route_report import normalize_payload
from test_census_corrections_acceptance import route_report
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, json_output, managed_note, run_script,
)


def mention(
    brand: str = "Pinguin", model_text: str = "Pinguin Campus 4", **overrides: Any
) -> dict[str, Any]:
    """One recorded mention: a name that went past, and nothing else."""
    row = {
        "brand": brand,
        "model_text": model_text,
        "source": "https://guide.test/family-tents-2026",
        "context": (
            "Czech guides for 2026 put Pinguin Campus 4 second among family tents"
        ),
        "checked": "2026-08-14",
    }
    row.update(overrides)
    return row


def marketplace_report(
    route: str, models: list[tuple[str, str, str]], brands: list[str]
) -> dict[str, Any]:
    """A route report whose one surface is a marketplace, not a maker catalogue.

    The line-name detector scans every surface -- the marketplace here is the
    case the rule was written for, not the only place it fires.
    """
    payload = route_report(route, models, brands)
    payload["surfaces"][0]["surface_type"] = "marketplace"
    payload["surfaces"][0]["source"] = "https://market.test/tents"
    return payload


def merged_model_rows(project: Path) -> list[list[str]]:
    from _coverage_rules import parse_markdown_table_with_header_after_marker

    content = managed_note(project, "inventory").read_text(encoding="utf-8")
    _header, rows = parse_markdown_table_with_header_after_marker(content, "model-coverage")
    return rows


def gap_rows(project: Path) -> list[list[str]]:
    from _coverage_rules import parse_markdown_table_with_header_after_marker

    content = managed_note(project, "inventory").read_text(encoding="utf-8")
    _header, rows = parse_markdown_table_with_header_after_marker(content, "route-report-gaps")
    return rows


class R1EnumerationCompletenessAcceptance(unittest.TestCase):
    maxDiff = None

    def merge(
        self, root: Path, payloads: list[dict[str, Any]]
    ) -> tuple[Path, dict[str, Any]]:
        project = root / "project"
        created = run_script(
            "init_project.py", "--path", str(project), "--name", "R1",
            "--category", "tents", "--user-language", "en", "--profile", "quick",
            "--agent-mode", "single-pass", "--schema-version", "4",
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        bind_legacy_merge_fixture(project)
        arguments: list[str] = []
        for index, payload in enumerate(payloads, 1):
            path = root / f"route-{index}.json"
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            arguments.extend(["--report", str(path)])
        merged = run_script(
            "merge_route_reports.py", "--project", str(project), *arguments
        )
        self.assertEqual(merged.returncode, 0, merged.stderr)
        return project, json_output(merged)

    # ---------------- R1-1: a mention becomes a census row ----------------

    def test_r1_1_a_mention_the_route_read_becomes_an_unchecked_census_row(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4 Duralu", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention()]
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [payload])
            model_rows = merged_model_rows(project)
        rows = [row for row in model_rows if "Campus" in row[1]]
        self.assertEqual(len(rows), 1, model_rows)
        row = rows[0]
        self.assertEqual(row[3], "MEN-A")
        self.assertEqual(row[5], "unchecked")
        self.assertEqual(row[6], "unknown")
        self.assertEqual(row[4], "boundary-unclear")
        self.assertIn("Mentioned, not enumerated", row[11])
        self.assertEqual(report["mentioned_models_recorded"], 1)
        self.assertEqual(report["mentioned_models_promoted"], 1)

    def test_r1_1_promotion_provenance_is_not_an_enumeration_provenance(self) -> None:
        """The lead names no catalogue surface, so no per-catalogue count sees it."""
        payload = route_report("A", [("Pinguin", "Storm 4 Duralu", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention()]
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
        surfaces = [line for line in content.splitlines() if line.startswith("| MEN-A |")]
        self.assertEqual(surfaces, [])
        census = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertNotIn("model-catalogue-reference-invalid", census["issues"])
        self.assertEqual(census["details"]["census_models_by_brand"].get("pinguin"), 1)

    def test_r1_1_a_brand_prefixed_mention_dedupes_against_the_enumerated_row(self) -> None:
        """A source writes `Pinguin Campus 4`; the census row is `Pinguin | Campus 4`."""
        payload = route_report("A", [("Pinguin", "Campus 4", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention(model_text="Pinguin Campus 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [payload])
            model_rows = merged_model_rows(project)
        self.assertEqual(report["mentioned_models_promoted"], 0)
        self.assertEqual(report["mentioned_models_dropped_as_already_enumerated"], 1)
        self.assertEqual(len([row for row in model_rows if "Campus 4" in row[1]]), 1)

    def test_r1_1_a_promoted_mention_keeps_the_verbatim_text_in_its_note(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention(model_text="Pinguin Campus 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            model_rows = merged_model_rows(project)
        row = [item for item in model_rows if "Campus 4" in item[1]][0]
        self.assertEqual(row[1], "Campus 4")
        self.assertIn("as written: Pinguin Campus 4", row[11])

    def test_r1_1_a_mention_that_matches_an_enumerated_model_is_dropped_and_counted(self) -> None:
        payload = route_report("A", [("Pinguin", "Campus 4", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention(model_text="Campus 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [payload])
            model_rows = merged_model_rows(project)
        self.assertEqual(report["mentioned_models_recorded"], 1)
        self.assertEqual(report["mentioned_models_promoted"], 0)
        self.assertEqual(report["mentioned_models_dropped_as_already_enumerated"], 1)
        self.assertEqual(len([row for row in model_rows if row[1] == "Campus 4"]), 1)

    def test_r1_1_a_mention_another_route_enumerated_is_dropped_whatever_the_order(self) -> None:
        """Promotion runs after every route's models are in hand, not during."""
        mentions_first = route_report("A", [("Other", "Thing 4", "")], ["Other"])
        mentions_first["mentioned_models"] = [mention(model_text="Campus 4")]
        enumerated_later = route_report("B", [("Pinguin", "Campus 4", "")], ["Pinguin"])
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [mentions_first, enumerated_later])
            model_rows = merged_model_rows(project)
        self.assertEqual(report["mentioned_models_promoted"], 0)
        self.assertEqual(report["mentioned_models_dropped_as_already_enumerated"], 1)
        campus = [row for row in model_rows if row[1] == "Campus 4"]
        self.assertEqual(len(campus), 1)
        self.assertEqual(campus[0][3], "CAT-B")

    def test_r1_1_a_mention_may_not_arrive_with_a_claim_already_made(self) -> None:
        for field, value in (
            ("status", "in-class-candidate"),
            ("census_band", "target"),
            ("category_fit", "inside"),
            ("catalogue_id", "CAT-A"),
        ):
            with self.subTest(field=field):
                payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
                payload["mentioned_models"] = [mention(**{field: value})]
                issues = validate_route_payload(payload)["issues"]
                self.assertIn("route-report-mention-carries-a-claim", issues)

    def test_r1_1_a_mention_without_source_context_or_date_is_refused(self) -> None:
        cases = (
            ({"source": ""}, "route-report-mention-evidence-missing"),
            ({"context": ""}, "route-report-mention-evidence-missing"),
            ({"checked": "yesterday"}, "route-report-mention-date-invalid"),
            ({"model_text": ""}, "route-report-mention-name-missing"),
        )
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
                payload["mentioned_models"] = [mention(**overrides)]
                self.assertIn(expected, validate_route_payload(payload)["issues"])

    def test_r1_1_a_promoted_mention_cannot_raise_a_surface_count(self) -> None:
        """The lead is not a model of any catalogue, so the shortfall stands."""
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["surfaces"][0]["claim"] = "models: 2"
        payload["mentioned_models"] = [mention()]
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
        census = validate_schema_four_census_contract(content, "")
        shortfalls = {
            item["catalogue_id"]: item for item in census["details"]["catalogue_shortfalls"]
        }
        self.assertIn("CAT-A", shortfalls)
        self.assertEqual(shortfalls["CAT-A"]["recorded"], 1)
        self.assertEqual(shortfalls["CAT-A"]["published"], 2)
        self.assertEqual(census["details"]["mentioned_model_rows"], 1)

    def test_r1_1_a_mention_row_that_claims_candidacy_or_a_band_is_refused(self) -> None:
        """The canonical layer refuses the claim too, not only the route report."""
        content = MENTION_CENSUS.replace("| unchecked | unknown |", "| in-class-candidate | target |")
        issues = validate_schema_four_census_contract(content, "")["issues"]
        self.assertIn("mentioned-model-treated-as-candidate", issues)
        self.assertIn("mentioned-model-carries-a-band", issues)

    def test_r1_1_a_mention_cannot_make_a_brand_relevant_models_found(self) -> None:
        """A lead is not a finding, and a brand whose only row is a lead is unchecked."""
        payload = route_report("A", [("Maker", "One", "")], ["Maker"])
        payload["mentioned_models"] = [mention(brand="Ghost", model_text="Phantom 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
        content = add_brand_row(
            content,
            "| Ghost | S-01 | relevant-models-found | a source | 2026-08-13 | 1 | 3 | https://ghost.test | 2026-08-13 |  |",
        )
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertIn("relevant-brand-without-model-coverage", report["issues"])
        self.assertIn("brand-models-ours-mismatch", report["issues"])
        self.assertNotIn("ghost", report["details"]["census_models_by_brand"])

    def test_r1_1_route_metrics_report_mentions_recorded_and_promoted(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention(), mention(model_text="Minima 4")]
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [payload])
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
        self.assertEqual(report["mentioned_models_by_route"]["A"], {"recorded": 2, "promoted": 2})
        run_row = [line for line in content.splitlines() if line.startswith("| A | BRIEF-1 |")]
        self.assertEqual(len(run_row), 1)
        self.assertTrue(run_row[0].rstrip().endswith("| 2 | 2 |"), run_row[0])

    # ---------------- R1-1: the v2 to v3 upgrade path ----------------

    def test_r1_1_a_schema_two_report_is_upgraded_by_inserting_an_empty_array(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["schema_version"] = 2
        payload.pop("mentioned_models")
        result = normalize_payload(payload)
        self.assertEqual(result["payload"]["schema_version"], 3)
        self.assertEqual(result["payload"]["mentioned_models"], [])
        self.assertEqual(result["mentioned_models_arrays_added"], 1)
        self.assertTrue(validate_route_payload(result["payload"])["valid"])
        fields = sorted(item["field"] for item in result["rewrites"])
        self.assertEqual(fields, ["mentioned_models", "schema_version"])

    def test_r1_1_the_upgrade_invents_nothing_beyond_the_empty_array(self) -> None:
        payload = route_report(
            "A", [("Pinguin", "Storm 4", ""), ("Pinguin", "Campus 4", "")], ["Pinguin"]
        )
        payload["schema_version"] = 2
        payload.pop("mentioned_models")
        before = json.loads(json.dumps(payload))
        result = normalize_payload(payload)
        after = result["payload"]
        self.assertEqual(after["models"], before["models"])
        self.assertEqual(after["brands"], before["brands"])
        self.assertEqual(after["surfaces"], before["surfaces"])
        self.assertEqual(after["metrics"], before["metrics"])
        self.assertEqual(result["refusals"], [])

    def test_r1_1_a_schema_three_report_missing_the_array_is_not_repaired(self) -> None:
        """Guessing what a route saw is the one thing the repair may not do."""
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload.pop("mentioned_models")
        result = normalize_payload(payload)
        self.assertEqual(result["mentioned_models_arrays_added"], 0)
        self.assertNotIn("mentioned_models", result["payload"])
        self.assertFalse(validate_route_payload(result["payload"])["valid"])

    # ---------------- R1-2: the brand list comes from the buyer's market ----------------

    def gate(self, files: dict[str, str]) -> dict[str, Any]:
        return validate_phase_gate(files, "standard", "true-independent", "brand-enumeration")

    def test_r1_2_gate_fails_when_no_national_surface_is_recorded(self) -> None:
        gate = self.gate(enumeration_files(
            surfaces=[(surface_id, surface_type, "US", access)
                      for surface_id, surface_type, _market, access in ladder_rows()]
        ))
        self.assertFalse(gate["valid"])
        missing = [item for item in gate["issues"] if item.startswith("national-enumeration-surface-missing")]
        self.assertEqual(len(missing), 1, gate["issues"])
        # The message names the market and the surface classes it wanted.
        self.assertIn(":UA:", missing[0])
        for surface_type in NATIONAL_CHANNEL_SURFACE_TYPES:
            self.assertIn(surface_type, missing[0])

    def test_r1_2_gate_passes_on_the_whole_national_ladder(self) -> None:
        gate = self.gate(enumeration_files())
        self.assertTrue(gate["valid"], gate["issues"])
        self.assertEqual(gate["details"]["buyer_market_code"], "UA")
        self.assertEqual(gate["details"]["national_ladder_missing"], [])

    def test_r1_2_an_independent_index_in_the_local_market_is_not_a_national_channel(self) -> None:
        gate = self.gate(enumeration_files(
            surfaces=[("S-01", "independent-test-index", "UA", "accessible")]
        ))
        self.assertFalse(gate["valid"])
        self.assertTrue(
            any(item.startswith("national-enumeration-surface-missing") for item in gate["issues"])
        )

    def test_r1_2_a_blocked_national_channel_is_not_an_opened_one(self) -> None:
        gate = self.gate(enumeration_files(
            surfaces=[(surface_id, surface_type, market, "403")
                      for surface_id, surface_type, market, _access in ladder_rows()]
        ))
        self.assertFalse(gate["valid"])
        self.assertTrue(
            any(
                item.startswith("national-enumeration-surface-not-accessible")
                for item in gate["issues"]
            ),
            gate["issues"],
        )

    def test_r1_2_an_undeclared_buyer_market_refuses_rather_than_guesses(self) -> None:
        """A row that exists and was left blank is a new project that skipped it."""
        gate = self.gate(enumeration_files(market=""))
        self.assertIn("buyer-market-code-not-declared", gate["issues"])
        self.assertFalse(gate["valid"])

    def test_r1_2_the_international_country_set_is_printed_by_the_gate(self) -> None:
        gate = self.gate(enumeration_files())
        self.assertEqual(
            gate["details"]["international_market_set"], ["US", "UK", "DE", "IT", "PL"]
        )

    # ---------------- R1-3: brand completeness is measured ----------------

    def test_r1_3_relevant_models_found_without_a_catalogue_count_is_refused(self) -> None:
        report = _validate_brand_inventory_freeze(
            brand_inventory("| Trimm | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 |  |  |  |  |")
        )
        self.assertIn("relevant-models-found-without-catalogue-enumeration", report["issues"])

    def test_r1_3_catalogue_not_enumerated_is_a_visible_state(self) -> None:
        report = _validate_brand_inventory_freeze(
            brand_inventory(
                "| Trimm | S-01 | catalogue-not-enumerated | maker page | 2026-08-13 | 4 |  |  |  | maker catalogue not walked |",
                catalogue_not_enumerated=1,
            )
        )
        self.assertNotIn("brand-status-invalid", report["issues"])
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(completeness["catalogue_not_enumerated"], ["Trimm"])
        self.assertIn("brand-catalogue-not-enumerated", report["warnings"])

    def test_r1_3_the_gate_reports_the_ratio_and_names_every_brand_below_it(self) -> None:
        report = _validate_brand_inventory_freeze(
            brand_inventory(
                "| Trimm | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 | 9 | https://trimm.test/tents | 2026-08-13 |  |"
            )
        )
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(completeness["threshold"], BRAND_CATALOGUE_COMPLETENESS_THRESHOLD)
        self.assertIn("_coverage_rules.py", completeness["threshold_constant"])
        self.assertEqual(completeness["below_threshold"], ["Trimm"])
        entry = completeness["per_brand"][0]
        self.assertEqual((entry["models_ours"], entry["models_catalogue"]), (4, 9))
        self.assertAlmostEqual(entry["ratio"], 4 / 9)

    def test_r1_3_a_walked_catalogue_that_publishes_no_total_is_visibly_unmeasurable(self) -> None:
        """`not-published` is not the same statement as `not enumerated`."""
        report = _validate_brand_inventory_freeze(
            brand_inventory(
                "| Robens | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 | not-published | https://robens.test/tents | 2026-08-13 |  |"
            )
        )
        self.assertNotIn(
            "relevant-models-found-without-catalogue-enumeration", report["issues"]
        )
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(completeness["count_not_published"], ["Robens"])
        self.assertEqual(completeness["below_threshold"], [])
        self.assertIsNone(completeness["per_brand"][0]["ratio"])
        self.assertIn("brand-catalogue-count-not-published", report["warnings"])

    def test_r1_3_a_catalogue_count_that_is_neither_a_number_nor_not_published_is_refused(self) -> None:
        report = _validate_brand_inventory_freeze(
            brand_inventory(
                "| Robens | S-01 | relevant-models-found | maker page | 2026-08-13 | 4 | many | https://robens.test/tents | 2026-08-13 |  |"
            )
        )
        self.assertIn("brand-models-catalogue-invalid", report["issues"])

    def test_r1_3_a_pre_r1_brand_table_is_reported_as_not_recorded(self) -> None:
        """Six columns carry no completeness data; unmeasured must not read as complete."""
        report = _validate_brand_inventory_freeze(
            brand_inventory("| Trimm | S-01 | relevant-models-found | maker page | 2026-08-13 |  |", legacy=True)
        )
        completeness = report["details"]["brand_catalogue_completeness"]
        self.assertEqual(completeness["not_recorded"], ["Trimm"])
        self.assertIn("brand-catalogue-completeness-not-recorded", report["warnings"])

    def test_r1_3_models_ours_is_checked_against_the_census(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            content = add_brand_row(
                content,
                "| Pinguin | S-01 | relevant-models-found | maker page | 2026-08-13 | 7 | 7 | https://pinguin.test/tents | 2026-08-13 |  |",
            )
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertIn("brand-models-ours-mismatch", report["issues"])
        self.assertEqual(report["details"]["census_models_by_brand"]["pinguin"], 1)

    def test_r1_3_a_promoted_mention_does_not_count_toward_models_ours(self) -> None:
        payload = route_report("A", [("Pinguin", "Storm 4", "")], ["Pinguin"])
        payload["mentioned_models"] = [mention()]
        with tempfile.TemporaryDirectory() as raw:
            project, _report = self.merge(Path(raw), [payload])
            content = managed_note(project, "inventory").read_text(encoding="utf-8")
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertEqual(report["details"]["census_models_by_brand"]["pinguin"], 1)

    # ---------------- R1-4: a marketplace line title is not a model ----------------

    def test_r1_4_size_collapsing_names_are_detected_and_ordinary_names_are_not(self) -> None:
        detected = {
            "Coleman 4/6/8/10 Person Instant Camping": "capacity-list-person",
            "Instant Camping Tent (4/6/8/10 Person)": "capacity-list-person",
            "Dome Tent 4-6 Person": "capacity-range-person",
            "Cloud Up Size S/M/L": "size-list",
            "Earth 3/4/5": "capacity-list-bare",
        }
        for name, label in detected.items():
            with self.subTest(name=name):
                self.assertEqual(line_name_match(name), label)
        for name in ("Campus 4 Duralu", "Baltora 4 Alu", "Arpenaz 4.1", "Beta 350XL", "Rock 4 v2"):
            with self.subTest(name=name):
                self.assertIsNone(line_name_match(name))
        self.assertEqual(
            sorted(LINE_NAME_PATTERN_LABELS),
            ["capacity-list-bare", "capacity-list-person", "capacity-range-person", "size-list"],
        )

    def test_r1_4_a_line_title_is_flagged_and_raises_an_enumeration_task(self) -> None:
        """D3: the row keeps its status and its band; only the flag is added."""
        payload = marketplace_report(
            "A",
            [("Coleman", "Instant Camping Tent (4/6/8/10 Person)", ""), ("Coleman", "Sundome 4", "")],
            ["Coleman"],
        )
        with tempfile.TemporaryDirectory() as raw:
            project, report = self.merge(Path(raw), [payload])
            model_rows = merged_model_rows(project)
            tasks = [row for row in gap_rows(project) if row[0].startswith("GAP-LINE-")]
        rows = {row[1]: row for row in model_rows}
        line = rows["Instant Camping Tent (4/6/8/10 Person)"]
        self.assertEqual(line[5], "in-class-candidate")
        self.assertEqual(line[6], "target")
        self.assertEqual(line_name_note_label(line[11]), "capacity-list-person")
        self.assertIn("looks like a product line", line[11])
        self.assertEqual(rows["Sundome 4"][5], "in-class-candidate")
        self.assertEqual(
            [item["pattern"] for item in report["line_name_rows"]], ["capacity-list-person"]
        )
        self.assertEqual(
            [item["status_kept"] for item in report["line_name_rows"]], ["in-class-candidate"]
        )
        self.assertEqual(report["line_name_patterns_applied"], list(LINE_NAME_PATTERN_LABELS))
        self.assertEqual(
            report["line_name_source_surface_types"], list(LINE_NAME_SOURCE_SURFACE_TYPES)
        )
        self.assertEqual(len(tasks), 1, model_rows)
        self.assertIn("manufacturer's catalogue", tasks[0][3])
        self.assertIn("capacity-list-person", tasks[0][3])
        self.assertIn("stays a candidate", tasks[0][3])

    def test_r1_4_a_flagged_row_still_reaches_the_candidate_inventory(self) -> None:
        """The reversal of R1-4: a regular expression may not remove a product."""
        report = _validate_schema_two_model_coverage(LINE_NAME_CENSUS, schema_version=4)
        self.assertNotIn("line-name-row-treated-as-candidate", report["issues"])
        self.assertNotIn("candidate-without-census-row", report["issues"])
        flagged = report["details"]["line_name_flagged_models"]
        self.assertEqual([item["pattern"] for item in flagged], ["capacity-list-person"])
        self.assertEqual([item["status"] for item in flagged], ["in-class-candidate"])
        self.assertIn("model-name-looks-like-a-product-line", report["warnings"])

    def test_r1_4_line_name_is_no_longer_a_model_status(self) -> None:
        """It was a status that removed the row; the flag replaced it."""
        self.assertNotIn("line-name", MODEL_STATUSES)
        content = LINE_NAME_CENSUS.replace("| in-class-candidate |", "| line-name |")
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertIn("model-status-invalid", report["issues"])

    def test_r1_4_a_flagged_row_keeps_its_band_in_the_canonical_contract(self) -> None:
        content = MENTION_CENSUS.replace(
            "| Pinguin | Campus 4 |  | MEN-A | boundary-unclear | unchecked | unknown |  |  | "
            "https://guide.test | 2026-08-14 | Mentioned, not enumerated |",
            "| Coleman | 4/6/8 Person Instant |  | CAT-A | inside | in-class-candidate | target "
            "|  |  | https://market.test | 2026-08-14 | Line name (capacity-list-person): "
            "looks like a product line \u2014 check |",
        )
        report = validate_schema_four_census_contract(content, "")
        self.assertNotIn("line-name-model-carries-a-band", report["issues"])
        self.assertNotIn("census-band-invalid", report["issues"])
        self.assertEqual(report["details"]["line_name_flagged_rows"], 1)


def add_brand_row(content: str, row: str) -> str:
    token = "<!-- research-purchase:section=brand-coverage -->"
    start = content.index(token)
    separator = content.index("\n|---", start)
    line_end = content.index("\n", separator + 1)
    return content[: line_end + 1] + row + "\n" + content[line_end + 1 :]


def brand_inventory(
    row: str, *, legacy: bool = False, catalogue_not_enumerated: int = 0
) -> str:
    """The smallest inventory the brand half of the freeze gate reads."""
    header = (
        "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Relevant models / note |"
        if legacy else
        "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |"
    )
    separator = "|" + "|".join("---" for _ in header.strip("|").split("|")) + "|"
    return f"""<!-- research-purchase:section=enumeration-surfaces -->

| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---|---|
| S-01 | marketplace | https://market.test/tents | UA | local | 2026-08-13 | accessible | 1 |
| S-02 | independent-test-index | https://tests.test | DE | non-local | 2026-08-13 | accessible | 1 |
| S-03 | manufacturer-directory | https://directory.test | PL | non-local | 2026-08-13 | accessible | 1 |

<!-- research-purchase:section=brand-coverage -->

- Enumerated total: 1
- Checked total: {0 if catalogue_not_enumerated else 1}
- Unchecked: 0
- Channel unavailable: 0
- Catalogue not enumerated: {catalogue_not_enumerated}
- Coverage fraction: {0 if catalogue_not_enumerated else 1}/1
- Freeze gaps basis ID: D-001

{header}
{separator}
{row}
"""


def ladder_rows(market: str = "UA", access: str = "accessible") -> list[tuple[str, str, str, str]]:
    """The whole ladder: aggregator, distributor and the two largest retailers."""
    return [
        ("S-01", "marketplace", market, access),
        ("S-02", "distributor", market, access),
        ("S-03", "retailer", market, access),
        ("S-04", "retailer-brand-facet", market, access),
    ]


def enumeration_files(
    *, market: str | None = "UA",
    surfaces: list[tuple[str, str, str, str]] | None = None,
    international: str | None = "US, UK, DE, IT, PL",
) -> dict[str, str]:
    """The two documents the E1 gate reads, and nothing else.

    `market=None` writes a contract with no `Buyer market code` row at all, which
    is what a project sealed before R1 looks like.
    """
    rows = "".join(
        f"| {surface_id} | {surface_type} | https://surface.test | {surface_market} | "
        f"local | 2026-08-13 | {access} | 12 |\n"
        for surface_id, surface_type, surface_market, access in (
            ladder_rows() if surfaces is None else surfaces
        )
    )
    contract = (
        "<!-- research-purchase:id=decision-contract -->\n"
        "<!-- research-purchase:section=coverage-contract -->\n\n"
        "| Field | Value |\n|---|---|\n"
        "| Market | prose the buyer wrote |\n"
        + ("" if market is None else f"| Buyer market code | {market} |\n")
        + ("" if international is None else f"| International market set | {international} |\n")
    )
    inventory = (
        "<!-- research-purchase:id=inventory -->\n"
        "<!-- research-purchase:section=enumeration-surfaces -->\n\n"
        "| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |\n"
        "|---|---|---|---|---|---|---|---|\n"
        + rows
        + "\n<!-- research-purchase:section=brand-coverage -->\n\n"
        "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Relevant models / note |\n"
        "|---|---|---|---|---|---|\n"
        "| Trimm | S-01 | unchecked |  |  |  |\n"
    )
    return {"01 — Decision contract.md": contract, "12 — Canonical inventory.md": inventory}


MENTION_CENSUS = """<!-- research-purchase:section=category-boundary -->
<!-- research-purchase:section=census-facet-plan -->
<!-- research-purchase:section=capacity-bands -->
<!-- research-purchase:section=census-search-log -->
<!-- research-purchase:section=execution-metrics -->
<!-- research-purchase:section=catalogue-depth-evidence -->
<!-- research-purchase:section=catalogue-shortfall-waivers -->
<!-- research-purchase:section=target-band-coverage -->
<!-- research-purchase:section=canonical-producer -->
<!-- research-purchase:section=route-report-runs -->
<!-- research-purchase:section=route-brand-findings -->
<!-- research-purchase:section=route-report-gaps -->
<!-- research-purchase:section=route-report-conflicts -->
<!-- research-purchase:section=route-reconciliation -->
<!-- research-purchase:section=unnamed-segments -->
<!-- research-purchase:section=candidate-inventory -->
<!-- research-purchase:section=candidate-provenance -->
<!-- research-purchase:section=reference-regression-choice -->
<!-- research-purchase:section=reference-regression-source -->
<!-- research-purchase:section=reference-regression-results -->
<!-- research-purchase:section=reference-regression-misses -->
<!-- research-purchase:section=model-catalogue-surfaces -->

| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |
|---|---|---|---|---|---|---|---|---|---|
| CAT-A | Pinguin | UA | manufacturer | https://pinguin.test/tents | 2026-08-13 | accessible | not-published | none | local |

<!-- research-purchase:section=model-coverage -->

| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Pinguin | Campus 4 |  | MEN-A | boundary-unclear | unchecked | unknown |  |  | https://guide.test | 2026-08-14 | Mentioned, not enumerated |
"""


LINE_NAME_CENSUS = """<!-- research-purchase:section=model-catalogue-surfaces -->

| Catalogue ID | Brand | Market | Source | Date | Access | Claim | Access reason |
|---|---|---|---|---|---|---|---|
| CAT-A | Coleman | US | https://coleman.test/tents | 2026-08-13 | accessible | not-published | none |

<!-- research-purchase:section=model-coverage -->

| Brand | Model | Generation | Catalogue ID | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| Coleman | 4/6/8/10 Person Instant Camping |  | CAT-A | in-class-candidate | target |  |  | https://coleman.test | 2026-08-13 | Line name (capacity-list-person): looks like a product line \u2014 check |

<!-- research-purchase:section=candidate-inventory -->

| ID | Brand | Model | Version/SKU | Generation | New/used | Discovery lane | Budget status | Eligibility | Review state | Research priority | Failed constraint IDs | Exclusion/reserve reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M-001 | Coleman | 4/6/8/10 Person Instant Camping |  |  | new | catalog | within | eligible | ready | target |  |  |
"""


if __name__ == "__main__":
    unittest.main()
