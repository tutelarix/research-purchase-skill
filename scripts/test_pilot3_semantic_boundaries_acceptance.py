#!/usr/bin/env python3
"""Executable acceptance rules for the pilot-3 semantic-boundary repair."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _coverage_rules import (
    _hard_constraint_impact_confirmations,
    _validate_schema_two_model_coverage,
    parse_markdown_table_with_header_after_marker,
)
from _census_contract import validate_schema_four_census_contract
from _route_report import validate_route_payload
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, managed_note, run_script,
)
from test_second_pilot_k033_acceptance import report as route_report


class Pilot3SemanticBoundariesAcceptance(unittest.TestCase):
    def test_p307_route_rejects_every_invalid_canonical_enum(self) -> None:
        cases = (
            ("surface access", lambda p: p["surfaces"][0].__setitem__("access", "invalid-value"), "route-report-surface-access-invalid"),
            ("surface type", lambda p: p["surfaces"][0].__setitem__("surface_type", "invalid-value"), "route-report-surface-type-invalid"),
            ("claim", lambda p: p["surfaces"][0].__setitem__("claim", "models: 1+"), "route-report-surface-claim-invalid"),
            ("category fit", lambda p: p["models"][0].__setitem__("category_fit", "invalid-value"), "route-report-category-fit-invalid"),
            ("census band", lambda p: p["models"][0].__setitem__("census_band", "invalid-value"), "route-report-census-band-invalid"),
            ("model status", lambda p: p["models"][0].__setitem__("status", "invalid-value"), "route-report-model-status-invalid"),
            ("brand status", lambda p: p["brands"][0].__setitem__("status", "invalid-value"), "route-report-brand-status-invalid"),
        )
        for label, mutate, expected in cases:
            with self.subTest(label=label):
                payload = route_report("A", "One")
                mutate(payload)
                self.assertIn(expected, validate_route_payload(payload)["issues"])

    def test_p301_clean_480_row_unicode_merge_keeps_valid_producer_seal(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "Unicode census",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            bind_legacy_merge_fixture(project)
            payload = route_report("A", "placeholder")
            payload["surfaces"][0]["claim"] = "listings: 480"
            payload["surfaces"][0]["surface_type"] = "marketplace"
            payload["models"] = []
            names = [f"Model {index:03d}" for index in range(478)]
            names.extend([
                "\u0414\u043e\u0434\u0430\u0442\u043a\u043e\u0432\u0430 \u043f\u0456\u0434\u043b\u043e\u0433\u0430",
                "\u041a\u0456\u043b\u043a\u0438 \u0442\u0430 \u0440\u0435\u0437\u0438\u043d\u043a\u0430",
            ])
            for name in names:
                payload["models"].append(
                    {
                        "brand": "Quechua", "model": name, "generation": "",
                        "catalogue_id": "CAT-A", "category_fit": "inside", "category_fit_reason": "",
                        "status": "in-class-candidate", "census_band": "target",
                        "hard_results": "", "boundary_evidence": "", "source": "market",
                        "checked": "2026-08-13", "note": "",
                    }
                )
            payload["metrics"]["unique_models"] = 480
            route = root / "route.json"
            route.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            merged = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(route)
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            result = validate_schema_four_census_contract(inventory, "")
            self.assertNotIn("canonical-producer-managed-digest-mismatch", result["issues"])

    def test_p302_route_and_canonical_claim_syntax_are_identical(self) -> None:
        payload = route_report("A", "One")
        payload["surfaces"][0]["claim"] = "listings: 65+"
        self.assertIn("route-report-surface-claim-invalid", validate_route_payload(payload)["issues"])

    def test_p303_route_rejects_prose_boundary_evidence_and_requires_category_reason(self) -> None:
        prose = route_report("A", "One")
        prose["models"][0]["boundary_evidence"] = "listing says this is an awning"
        self.assertIn("route-report-boundary-evidence-invalid", validate_route_payload(prose)["issues"])

        outside = route_report("A", "One")
        outside["models"][0]["category_fit"] = "outside"
        outside["models"][0]["status"] = "out-of-class"
        outside["models"][0]["category_fit_reason"] = ""
        self.assertIn("route-report-category-fit-reason-missing", validate_route_payload(outside)["issues"])
        outside["models"][0]["category_fit_reason"] = "Official listing identifies an awning."
        self.assertNotIn("route-report-category-fit-reason-missing", validate_route_payload(outside)["issues"])

    def test_p304_pipe_in_free_text_round_trips_through_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "Pipe census",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            bind_legacy_merge_fixture(project)
            payload = route_report("A", "One")
            payload["models"][0]["note"] = "Capacity 4|6 people"
            route = root / "route.json"
            route.write_text(json.dumps(payload), encoding="utf-8")
            merged = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(route)
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            header, rows = parse_markdown_table_with_header_after_marker(inventory, "model-coverage")
            self.assertEqual(len(rows[0]), len(header))
            self.assertEqual(rows[0][header.index("note")], "Capacity 4|6 people")
            result = validate_schema_four_census_contract(inventory, "")
            self.assertNotIn("canonical-producer-managed-digest-mismatch", result["issues"])

    def test_p305_marketplace_models_satisfy_ten_brand_coverage_rows(self) -> None:
        brands = [f"Brand {index}" for index in range(10)]
        brand_rows = "\n".join(
            f"| {brand} | S-01 | relevant-models-found | market | 2026-08-13 | found |"
            for brand in brands
        )
        model_rows = "\n".join(
            f"| {brand} | Model | | CAT-MULTI | inside | in-class-candidate | target | | | market | 2026-08-13 | |"
            for brand in brands
        )
        content = f"""
<!-- research-purchase:section=brand-coverage -->
| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Relevant models / note |
|---|---|---|---|---|---|
{brand_rows}
<!-- research-purchase:section=model-catalogue-surfaces -->
| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |
|---|---|---|---|---|---|---|---|---|---|
| CAT-MULTI | multi | UA | marketplace | market | 2026-08-13 | accessible | listings: 10 | none | local |
<!-- research-purchase:section=model-coverage -->
| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
{model_rows}
"""
        report = _validate_schema_two_model_coverage(content, schema_version=4)
        self.assertNotIn("relevant-brand-without-model-coverage", report["issues"])
        self.assertEqual(len(report["details"]["per_brand_model_coverage"]), 10)

    def test_p306_deferred_impact_is_valid_only_before_first_elimination(self) -> None:
        deferred = """<!-- research-purchase:section=hard-constraint-impact-confirmations -->
| Constraint ID | Before count | After count | Strongest lost option / none | Decision ID | Status |
|---|---:|---:|---|---|---|
| H-002 | 480 | 480 | none | D-002 | deferred |
"""
        log = "### D-002 — defer threshold until the market is visible"
        issues, count = _hard_constraint_impact_confirmations(deferred, log, {"H-002"})
        self.assertEqual(issues, [])
        self.assertEqual(count, 1)

        eliminating = deferred.replace("| 480 | 480 | none |", "| 480 | 479 | Model X |")
        issues, _ = _hard_constraint_impact_confirmations(eliminating, log, {"H-002"})
        self.assertIn("hard-constraint-deferred-after-elimination", issues)

    def test_p308_case_and_diacritic_brand_variants_auto_merge_with_audit_row(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "Brand aliases",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            bind_legacy_merge_fixture(project)

            reports: list[Path] = []
            for route, brand, model in (
                ("A", "Fjallraven", "Abisko"),
                ("B", "Fj\u00e4llr\u00e4ven", "Abisko"),
                ("C", "SKIF Outdoor", "Adventure"),
                ("D", "Skif Outdoor", "Adventure"),
            ):
                payload = route_report(route, model)
                payload["surfaces"][0]["brand"] = brand
                payload["brands"][0]["brand"] = brand
                payload["models"][0]["brand"] = brand
                path = root / f"{route}.json"
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                reports.append(path)

            args: list[str] = ["merge_route_reports.py", "--project", str(project)]
            for path in reports:
                args.extend(["--report", str(path)])
            merged = run_script(*args)
            self.assertEqual(merged.returncode, 0, merged.stderr)
            self.assertEqual(json.loads(merged.stdout)["unique_models"], 2)
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            _, brands = parse_markdown_table_with_header_after_marker(inventory, "route-brand-findings")
            self.assertEqual(len(brands), 2)
            header, aliases = parse_markdown_table_with_header_after_marker(inventory, "route-brand-alias-review")
            self.assertEqual(header, ["kind", "canonical brand", "observed spellings", "route ids", "status"])
            exact = [row for row in aliases if row[0] == "exact-normalized"]
            self.assertEqual(len(exact), 2)
            self.assertTrue(any("Fjallraven" in row[2] and "Fj\u00e4llr\u00e4ven" in row[2] for row in exact))
            self.assertTrue(any("SKIF Outdoor" in row[2] and "Skif Outdoor" in row[2] for row in exact))

    def test_p308_ambiguous_brand_alias_is_visible_but_not_auto_merged(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            initialized = run_script(
                "init_project.py", "--path", str(project), "--name", "Brand candidates",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            bind_legacy_merge_fixture(project)
            reports: list[Path] = []
            for route, brand, model in (
                ("A", "Nemo", "Aurora"),
                ("B", "NEMO Equipment", "Dagger"),
            ):
                payload = route_report(route, model)
                payload["surfaces"][0]["brand"] = brand
                payload["brands"][0]["brand"] = brand
                payload["models"][0]["brand"] = brand
                path = root / f"{route}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                reports.append(path)
            merged = run_script(
                "merge_route_reports.py", "--project", str(project),
                "--report", str(reports[0]), "--report", str(reports[1]),
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            inventory = managed_note(project, "inventory").read_text(encoding="utf-8")
            _, brands = parse_markdown_table_with_header_after_marker(inventory, "route-brand-findings")
            self.assertEqual(len(brands), 2)
            _, aliases = parse_markdown_table_with_header_after_marker(inventory, "route-brand-alias-review")
            candidates = [row for row in aliases if row[0] == "candidate"]
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0][4], "needs-review")
            report = validate_schema_four_census_contract(inventory, "")
            self.assertNotIn("brand-alias-candidate-unresolved", report["issues"])
            self.assertIn("brand-alias-candidate-unresolved", report["warnings"])
            self.assertEqual(len(report["details"]["brand_alias_candidates"]), 1)

    def test_p308_legacy_inventory_surfaces_unrecorded_alias_candidate_at_freeze(self) -> None:
        content = """<!-- research-purchase:section=route-brand-findings -->
| Brand | Status | Route IDs | Source IDs |
|---|---|---|---|
| Nemo | relevant-models-found | A | CAT-A |
| NEMO Equipment | relevant-models-found | B | CAT-B |
"""
        report = validate_schema_four_census_contract(content, "")
        self.assertIn("brand-alias-candidate-unrecorded", report["warnings"])
        self.assertEqual(
            report["details"]["brand_alias_candidates"],
            [{"brand_a": "Nemo", "brand_b": "NEMO Equipment", "route_ids": "A,B"}],
        )


if __name__ == "__main__":
    unittest.main()
