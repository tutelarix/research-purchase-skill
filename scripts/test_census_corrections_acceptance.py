#!/usr/bin/env python3
"""Acceptance invariants for buyer-authorised census corrections.

The workflow has always permitted the buyer to correct the census -- "this row
is a range, not a product", "these two rows are one tent in two colours" -- and
no tool performed it.  The two ways through were hand-editing the inventory,
which breaks the producer seal, and rewriting a route report, which falsifies
evidence.  These tests hold the third way open: the sanctioned writer takes a
corrections file, rebuilds, recounts, and re-seals.

The rule underneath every test here is that only positive evidence may remove a
row.  Two "does not exist" verdicts were produced against the third pilot and
both were wrong; a kind that deleted on failure to find would have removed two
real tents.  `test_no_kind_removes_a_row_for_not_being_found` is that rule made
executable.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _census_contract import validate_schema_four_census_contract
from _census_corrections import validate_corrections_payload
from _route_report import identity
from normalize_route_report import (
    ABSENCE_STATUS, STATUS_MAP, check_repair_table, normalize_payload,
)
from test_package9a_acceptance import (
    bind_legacy_merge_fixture, json_output, managed_note, run_script,
)


TARGET_BAND_HEADER = (
    "| Catalogue ID | Target band | Expected | Recorded | Terminal | Basis ID | Reason |"
)


def route_report(route: str, models: list[tuple[str, str, str]], brands: list[str]) -> dict[str, Any]:
    return {
        # R1-1: schema 3 adds the `mentioned_models` array, which may be empty.
        "schema_version": 3,
        "route_id": route,
        "brief_id": "BRIEF-1",
        "lane_ids": ["catalog"],
        "census_filters": [],
        "filter_declaration": "none-applied",
        "surfaces": [
            {
                "catalogue_id": f"CAT-{route}", "brand": "Maker", "market": "UA",
                "surface_type": "manufacturer", "source": "https://maker.test/tents",
                "date": "2026-08-13", "access": "accessible", "claim": "not-published",
                "access_reason": "no counter published", "alternative_scope": "local",
            }
        ],
        "brands": [
            {"brand": brand, "status": "relevant-models-found", "source_ids": [f"CAT-{route}"]}
            for brand in brands
        ],
        "models": [
            {
                "brand": brand, "model": model, "generation": generation,
                "catalogue_id": f"CAT-{route}", "category_fit": "inside",
                "category_fit_reason": "", "status": "in-class-candidate",
                "census_band": "target", "hard_results": "", "boundary_evidence": "",
                "source": "https://maker.test/tents", "checked": "2026-08-13", "note": "",
            }
            for brand, model, generation in models
        ],
        "metrics": {
            "surfaces": 1, "pages_partitions": 1, "unique_models": len(models),
            "duplicates": 0, "elapsed_minutes": 1, "token_usage": "not-available",
            "stop_reason": "terminal",
        },
        "mentioned_models": [],
        "gaps": [],
        "conflicts": [],
        "unnamed_volume_declaration": "none-found",
        "unnamed_segments": [],
    }


def resolution(
    kind: str, brand: str, model: str, *, generation: str = "", identifier: str = "RES-001",
    decision_id: str = "D-022", evidence: dict[str, str] | None = None,
    duplicate_of: dict[str, str] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "resolution_id": identifier,
        "kind": kind,
        "brand": brand,
        "model": model,
        "generation": generation,
        "evidence": {
            "source": "https://maker.test/tents/family",
            "checked": "2026-08-14",
            "observed": "the maker page lists 2, 4 and 6 sleeper variants under this name",
        } if evidence is None else evidence,
        "decision_id": decision_id,
    }
    if duplicate_of is not None:
        item["duplicate_of"] = duplicate_of
    return item


def corrections_file(path: Path, resolutions: list[dict[str, Any]]) -> Path:
    path.write_text(
        json.dumps(
            {"schema_version": 1, "corrections_id": "COR-1", "resolutions": resolutions},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


class CensusCorrectionsAcceptance(unittest.TestCase):
    maxDiff = None

    def build(
        self, root: Path, *,
        models: list[tuple[str, str, str]] | None = None,
        brands: list[str] | None = None,
        target_recorded: int | None = None,
        decisions: str = "\n### D-022 — clean the census of ranges and duplicates\n\n"
                         "- Status: active\n"
                         "- User's words: clear the ranges and the colour duplicates out of the census\n",
    ) -> tuple[Path, Path]:
        """A schema-4 project with one merged route report, ready to correct."""
        models = models or [
            ("Deryan", "Namiot Pop-Up 4-osobowy", ""),
            ("Big Agnes", "Blacktail 4 - Warm Olive", ""),
            ("Big Agnes", "Blacktail 4 - Vetiver", ""),
            ("Browning Camping", "Spartan 4", ""),
            ("Husky", "Baren 4 Classic", ""),
        ]
        brands = brands or sorted({brand for brand, _model, _generation in models})
        project = root / "project"
        created = run_script(
            "init_project.py", "--path", str(project), "--name", "Corrections",
            "--category", "tents", "--user-language", "en", "--profile", "quick",
            "--agent-mode", "single-pass", "--schema-version", "4",
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        bind_legacy_merge_fixture(project)
        log = managed_note(project, "decision-log")
        log.write_text(log.read_text(encoding="utf-8") + decisions, encoding="utf-8")
        report_path = root / "route-a.json"
        report_path.write_text(
            json.dumps(route_report("A", models, brands), ensure_ascii=False), encoding="utf-8"
        )
        if target_recorded is not None:
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            self.assertIn(TARGET_BAND_HEADER, content)
            inventory.write_text(
                content.replace(
                    TARGET_BAND_HEADER + "\n|---|---|---|---:|---|---|---|",
                    TARGET_BAND_HEADER + "\n|---|---|---|---:|---|---|---|\n"
                    f"| CAT-A | target |  | {target_recorded} | yes | none |  |",
                    1,
                ),
                encoding="utf-8",
            )
        merged = run_script(
            "merge_route_reports.py", "--project", str(project), "--report", str(report_path)
        )
        self.assertEqual(merged.returncode, 0, merged.stderr)
        self.first_merge = json_output(merged)
        return project, report_path

    def correct(
        self, project: Path, report_path: Path, corrections: Path
    ) -> Any:
        return run_script(
            "merge_route_reports.py", "--project", str(project),
            "--report", str(report_path), "--corrections", str(corrections),
        )

    def section(self, project: Path, marker: str) -> str:
        content = managed_note(project, "inventory").read_text(encoding="utf-8")
        start = content.find(f"research-purchase:section={marker}")
        self.assertGreater(start, -1, marker)
        end = content.find("<!-- research-purchase:section=", start + 10)
        return content[start : end if end > 0 else len(content)]

    def test_range_removes_the_row_adds_the_gap_and_recomputes_the_counts(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            before = self.section(project, "model-coverage")
            self.assertIn("Namiot Pop-Up 4-osobowy", before)
            self.assertIn("| CAT-A | target |  | 5 | yes | none |  |", self.section(project, "target-band-coverage"))

            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["unique_models"], 4)
            self.assertEqual(payload["rows_removed"], 1)
            self.assertEqual(payload["correction_gaps"], ["GAP-COR-001"])
            self.assertEqual(payload["target_band_models"], 4)
            self.assertEqual(payload["target_band_rows_recounted"], 1)

            after = self.section(project, "model-coverage")
            self.assertNotIn("Namiot Pop-Up 4-osobowy", after)
            gaps = self.section(project, "route-report-gaps")
            self.assertIn("GAP-COR-001", gaps)
            self.assertIn("Deryan Namiot Pop-Up 4-osobowy", gaps)
            self.assertIn("the maker page lists 2, 4 and 6 sleeper variants", gaps)
            self.assertIn("https://maker.test/tents/family", gaps)
            self.assertIn("| D-022 |", gaps)
            self.assertIn(
                "| CAT-A | target |  | 4 | yes | none |  |",
                self.section(project, "target-band-coverage"),
            )
            self.assertIn("RES-001", self.section(project, "census-corrections"))

    def test_duplicate_of_collapses_two_rows_into_one_without_losing_the_variant(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            before = self.section(project, "model-coverage")
            self.assertIn("Blacktail 4 - Warm Olive", before)
            self.assertIn("Blacktail 4 - Vetiver", before)

            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "duplicate-of", "Big Agnes", "Blacktail 4 - Warm Olive",
                        evidence={
                            "source": "https://bigagnes.test/blacktail-4",
                            "checked": "2026-08-14",
                            "observed": "one product page, one specification sheet, two colourways",
                        },
                        duplicate_of={
                            "brand": "Big Agnes", "model": "Blacktail 4 - Vetiver", "generation": "",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json_output(result)["unique_models"], 4)
            after = self.section(project, "model-coverage")
            self.assertNotIn("Blacktail 4 - Warm Olive |", after)
            self.assertIn("Blacktail 4 - Vetiver", after)
            self.assertIn(
                "Variant collapsed: Big Agnes Blacktail 4 - Warm Olive (RES-001, D-022)", after
            )
            self.assertNotIn("GAP-COR", self.section(project, "route-report-gaps"))

    def test_a_resolution_without_evidence_is_refused_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            item = resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")
            item.pop("evidence")
            corrections = corrections_file(root / "corrections.json", [item])
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-evidence-missing", result.stderr)
            self.assertEqual(untouched, inventory.read_bytes())

    def test_evidence_that_is_not_a_source_reference_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "range", "Deryan", "Namiot Pop-Up 4-osobowy",
                        evidence={
                            "source": "checked by the research agent",
                            "checked": "2026-08-14",
                            "observed": "looks like a family name",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-evidence-not-a-source", result.stderr)
            self.assertEqual(untouched, inventory.read_bytes())

    def test_a_resolution_naming_an_unknown_candidate_is_refused_not_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy"),
                    resolution(
                        "range", "Nortent", "Gamme 4", identifier="RES-002",
                    ),
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-candidate-not-in-census", result.stderr)
            # The whole file is refused: the resolvable row is not applied either.
            self.assertEqual(untouched, inventory.read_bytes())

    def test_no_kind_removes_a_row_for_not_being_found(self) -> None:
        """Both "does not exist" verdicts in the third pilot were wrong.

        Browning Camping Spartan 4 has a live manufacturer page and Husky
        Baren 4 Classic is sold across CZ and SK.  A kind that deleted on
        failure to find would have removed both.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            for kind in ("not-found", "does-not-exist", "phantom", "unverifiable"):
                with self.subTest(kind=kind):
                    corrections = corrections_file(
                        root / "corrections.json",
                        [resolution(kind, "Browning Camping", "Spartan 4")],
                    )
                    result = self.correct(project, report_path, corrections)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("census-correction-absence-kind-refused", result.stderr)
            self.assertEqual(untouched, inventory.read_bytes())
            surviving = self.section(project, "model-coverage")
            self.assertIn("Spartan 4", surviving)
            self.assertIn("Baren 4 Classic", surviving)

    def test_every_removal_except_a_collapsed_duplicate_writes_a_gap(self) -> None:
        """Only `duplicate-of` leaves no gap, and only because nothing left.

        The product is still in the census under the surviving row.  Every other
        kind either takes a row out or leaves it unresolved, and must say so in
        the table the buyer reads -- `census-corrections` alone is not where they
        look, and a removal invisible there is a removal nobody reviews.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "duplicate-of", "Big Agnes", "Blacktail 4 - Warm Olive",
                        duplicate_of={
                            "brand": "Big Agnes", "model": "Blacktail 4 - Vetiver", "generation": "",
                        },
                    ),
                    resolution(
                        "not-this-category", "Husky", "Baren 4 Classic", identifier="RES-002",
                        evidence={
                            "source": "https://maker.test/awnings",
                            "checked": "2026-08-14",
                            "observed": "the product page classifies it as a caravan awning",
                        },
                    ),
                    resolution(
                        "unconfirmed", "Browning Camping", "Spartan 4", identifier="RES-003",
                        evidence={
                            "source": "https://browningcamping.test/spartan-4",
                            "checked": "2026-08-14",
                            "observed": "maker page is live, the catalogue does not name this generation",
                        },
                    ),
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json_output(result)["correction_gaps"], ["GAP-COR-001", "GAP-COR-002"]
            )
            gaps = self.section(project, "route-report-gaps")
            self.assertIn("Husky Baren 4 Classic — removed as outside the category", gaps)
            self.assertIn("Browning Camping Spartan 4 — kept in the census", gaps)
            self.assertNotIn("Blacktail", gaps)
            ledger = self.section(project, "census-corrections")
            for identifier in ("RES-001", "RES-002", "RES-003"):
                self.assertIn(identifier, ledger)

    def test_a_repaired_reason_is_not_printed_twice_in_the_note(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project = root / "project"
            created = run_script(
                "init_project.py", "--path", str(project), "--name", "Notes",
                "--category", "tents", "--user-language", "en", "--profile", "quick",
                "--agent-mode", "single-pass", "--schema-version", "4",
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            bind_legacy_merge_fixture(project)
            payload = route_report("A", [("Maker", "Sun Shelter", "")], ["Maker"])
            reason = "listed among tents but is a beach shelter, not a sleeping tent"
            payload["models"][0].update(
                {"category_fit": "outside", "category_fit_reason": reason,
                 "note": reason, "status": "out-of-class"}
            )
            report_path = root / "route-a.json"
            report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            merged = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(report_path)
            )
            self.assertEqual(merged.returncode, 0, merged.stderr)
            models = self.section(project, "model-coverage")
            self.assertIn(f"Category fit: {reason} |", models)
            self.assertNotIn(f"{reason}; {reason}", models)

    def test_unconfirmed_marks_the_row_and_leaves_it_standing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "unconfirmed", "Husky", "Baren 4 Classic",
                        evidence={
                            "source": "https://sportisimo.test/husky-baren-4-classic",
                            "checked": "2026-08-14",
                            "observed": "retailer listing found, maker catalogue does not name this generation",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["rows_removed"], 0)
            self.assertEqual(payload["unique_models"], 5)
            models = self.section(project, "model-coverage")
            self.assertIn("Baren 4 Classic", models)
            self.assertIn("Unconfirmed: retailer listing found", models)
            self.assertIn("| Husky | Baren 4 Classic |  | CAT-A | inside | unchecked |", models)

    def test_an_unconfirmed_only_brand_no_longer_reports_models_found(self) -> None:
        """A row nobody could confirm cannot hold up a brand-level claim.

        Otherwise the census says both that this brand's models were found and
        that its only model could not be confirmed.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            self.assertIn(
                "| Deryan | relevant-models-found |", self.section(project, "route-brand-findings")
            )
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "unconfirmed", "Deryan", "Namiot Pop-Up 4-osobowy",
                        evidence={
                            "source": "https://deryan.test/pop-up",
                            "checked": "2026-08-14",
                            "observed": "the maker site is live but never names this product",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["rows_removed"], 0)
            self.assertEqual(payload["brands_no_longer_reporting_models"], ["Deryan"])
            findings = self.section(project, "route-brand-findings")
            self.assertIn("| Deryan | unchecked |", findings)
            self.assertNotIn("| Deryan | relevant-models-found |", findings)
            self.assertIn("Namiot Pop-Up 4-osobowy", self.section(project, "model-coverage"))

    def test_a_brand_left_with_zero_models_no_longer_reports_models_found(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            self.assertIn(
                "| Deryan | relevant-models-found |", self.section(project, "route-brand-findings")
            )
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json_output(result)["brands_no_longer_reporting_models"], ["Deryan"])
            findings = self.section(project, "route-brand-findings")
            self.assertNotIn("| Deryan | relevant-models-found |", findings)
            self.assertIn("| Deryan | unchecked |", findings)
            # A brand that still has rows keeps its finding.
            self.assertIn("| Big Agnes | relevant-models-found |", findings)

    def test_a_resolved_brand_keeps_the_enumeration_the_correction_did_not_undo(self) -> None:
        """Removing a brand's last row does not un-enumerate the brand.

        The catalogue was opened and the row was found there; what the
        correction says is that the row is not a product.  The brand's coverage
        must show zero models, not "nobody checked this brand".
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            content = inventory.read_text(encoding="utf-8")
            self.assertIn("| Brand | Enumeration surface IDs | Status |", content)
            inventory.write_text(
                content.replace(
                    "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Relevant models / note |\n|---|---|---|---|---|---|",
                    "| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Relevant models / note |\n|---|---|---|---|---|---|\n"
                    "| Deryan | S-01 | relevant-models-found | Official category page | 2026-08-13 | census holds models |",
                    1,
                ),
                encoding="utf-8",
            )
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "range", "Deryan", "Namiot Pop-Up 4-osobowy",
                        evidence={
                            "source": "CAT-A",
                            "checked": "2026-08-14",
                            "observed": "the recorded surface lists this name across several capacities",
                        },
                    )
                ],
            )
            self.assertEqual(self.correct(project, report_path, corrections).returncode, 0)
            gate = run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            self.assertNotIn("relevant-brand-without-model-coverage", json_output(gate)["issues"])

    def test_the_seal_after_a_corrected_merge_validates_through_the_freeze_gate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy"),
                    resolution(
                        "duplicate-of", "Big Agnes", "Blacktail 4 - Warm Olive",
                        identifier="RES-002",
                        evidence={
                            "source": "https://bigagnes.test/blacktail-4",
                            "checked": "2026-08-14",
                            "observed": "one product page, one specification sheet, two colourways",
                        },
                        duplicate_of={
                            "brand": "Big Agnes", "model": "Blacktail 4 - Vetiver", "generation": "",
                        },
                    ),
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            gate = run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            issues = json_output(gate)["issues"]
            for issue in (
                "canonical-producer-seal-missing",
                "canonical-producer-seal-invalid",
                "canonical-producer-managed-digest-mismatch",
                "census-correction-row-invalid",
                "census-correction-without-buyer-decision",
                "target-band-recorded-count-mismatch",
            ):
                self.assertNotIn(issue, issues)

    def test_a_correction_row_is_inside_the_producer_seal(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")],
            )
            self.assertEqual(self.correct(project, report_path, corrections).returncode, 0)
            inventory = managed_note(project, "inventory")
            sealed = validate_schema_four_census_contract(
                inventory.read_text(encoding="utf-8"), ""
            )
            self.assertNotIn("canonical-producer-managed-digest-mismatch", sealed["issues"])
            inventory.write_text(
                inventory.read_text(encoding="utf-8").replace("RES-001", "RES-009", 1),
                encoding="utf-8",
            )
            tampered = validate_schema_four_census_contract(
                inventory.read_text(encoding="utf-8"), ""
            )
            self.assertIn("canonical-producer-managed-digest-mismatch", tampered["issues"])

    def test_a_corrected_merge_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy"),
                    resolution(
                        "not-this-category", "Husky", "Baren 4 Classic", identifier="RES-003",
                        evidence={
                            "source": "https://maker.test/tents/awning",
                            "checked": "2026-08-14",
                            "observed": "the product page classifies it as a caravan awning",
                        },
                    ),
                ],
            )
            first = self.correct(project, report_path, corrections)
            self.assertEqual(first.returncode, 0, first.stderr)
            inventory = managed_note(project, "inventory")
            once = inventory.read_bytes()
            second = self.correct(project, report_path, corrections)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(once, inventory.read_bytes())
            self.assertEqual(json_output(first)["producer_run_id"], json_output(second)["producer_run_id"])

    def test_a_decision_the_log_does_not_carry_cannot_authorise_a_correction(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy", decision_id="D-777")],
            )
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-decision-not-in-log", result.stderr)
            self.assertEqual(untouched, inventory.read_bytes())

    def test_a_duplicate_cannot_collapse_into_a_row_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "duplicate-of", "Big Agnes", "Blacktail 4 - Warm Olive",
                        duplicate_of={
                            "brand": "Big Agnes", "model": "Blacktail 4 - Sand", "generation": "",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-duplicate-target-not-in-census", result.stderr)

    def test_a_duplicate_cannot_collapse_into_a_row_another_resolution_removes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "duplicate-of", "Big Agnes", "Blacktail 4 - Warm Olive",
                        duplicate_of={
                            "brand": "Big Agnes", "model": "Blacktail 4 - Vetiver", "generation": "",
                        },
                    ),
                    resolution(
                        "range", "Big Agnes", "Blacktail 4 - Vetiver", identifier="RES-002",
                    ),
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("census-correction-duplicate-target-removed", result.stderr)

    def test_a_re_merge_reports_every_row_it_adds_removes_and_relabels(self) -> None:
        """A re-merge rewrites the whole canonical layer; nothing may arrive silently.

        The third pilot lost two real rows this way: an older identity rule
        collapsed them into other rows, and the census that replaced it said
        nothing about their return.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            self.assertTrue(self.first_merge["census_drift"]["first_merge"])

            grown = route_report(
                "A",
                [
                    ("Deryan", "Namiot Pop-Up 4-osobowy", ""),
                    ("Big Agnes", "Blacktail 4 - Warm Olive", ""),
                    ("Big Agnes", "Blacktail 4 - Vetiver", ""),
                    ("Browning Camping", "Spartan 4", ""),
                    ("Husky", "Baren 4 Classic", ""),
                    ("Nortent", "Gamme 4", ""),
                ],
                ["Big Agnes", "Browning Camping", "Deryan", "Husky", "Nortent"],
            )
            grown["models"][3]["status"] = "out-of-class"
            report_path.write_text(json.dumps(grown, ensure_ascii=False), encoding="utf-8")
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")],
            )
            second = json_output(self.correct(project, report_path, corrections))
            drift = second["census_drift"]
            self.assertFalse(drift["first_merge"])
            self.assertEqual(drift["previous_census_rows"], 5)
            self.assertEqual(
                drift["models_added"],
                [{"identity": "nortent::gamme4::", "model": "Nortent Gamme 4"}],
            )
            self.assertEqual(len(drift["models_removed_by_correction"]), 1)
            self.assertEqual(drift["models_removed_without_a_correction"], [])
            self.assertEqual(
                drift["model_status_relabelled"],
                [{
                    "identity": "browningcamping::spartan4::",
                    "from": "in-class-candidate", "to": "out-of-class",
                }],
            )
            self.assertEqual(drift["brands_added"], ["Nortent"])
            self.assertEqual(
                drift["brand_status_relabelled"],
                [{"brand": "Deryan", "from": "relevant-models-found", "to": "unchecked"}],
            )

    def test_a_generation_is_not_folded_into_the_model_name(self) -> None:
        """The identity rule that lost the third pilot two real rows.

        A field-concatenated identity reads `model="Topeka", generation="4"` and
        `model="Topeka 4", generation=""` as one row, so the second route's row
        was recorded as a conflict and dropped.  The pilot's own conflict table
        still carries the old form -- `grandcanyontopeka4`, no separators.  They
        may well be one tent, but that is a `duplicate-of` correction with
        evidence behind it, not something a merger decides by string shape.
        """
        self.assertNotEqual(
            identity("Grand Canyon", "Topeka", "4"),
            identity("Grand Canyon", "Topeka 4", ""),
        )
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(
                root,
                models=[("Grand Canyon", "Topeka", "4"), ("Grand Canyon", "Topeka 4", "")],
                brands=["Grand Canyon"],
            )
            models = self.section(project, "model-coverage")
            self.assertIn("| Grand Canyon | Topeka | 4 |", models)
            self.assertIn("| Grand Canyon | Topeka 4 |  |", models)
            self.assertEqual(self.first_merge["unique_models"], 2)
            self.assertEqual(self.first_merge["conflicts"], 0)

    def test_a_row_that_vanishes_without_a_correction_stops_the_merge(self) -> None:
        """A deletion by omission is refused, not printed.

        Dropping one route from a re-merge used to take its rows out of the
        census with exit 0 and no issue: no correction, no evidence, no trace,
        announced only to whoever was watching the console.  A declared drop is
        allowed and lands in the gaps table.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            inventory = managed_note(project, "inventory")
            untouched = inventory.read_bytes()
            shrunk = route_report(
                "A",
                [
                    ("Deryan", "Namiot Pop-Up 4-osobowy", ""),
                    ("Big Agnes", "Blacktail 4 - Warm Olive", ""),
                    ("Big Agnes", "Blacktail 4 - Vetiver", ""),
                    ("Browning Camping", "Spartan 4", ""),
                ],
                ["Big Agnes", "Browning Camping", "Deryan", "Husky"],
            )
            report_path.write_text(json.dumps(shrunk, ensure_ascii=False), encoding="utf-8")
            refused = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(report_path)
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("census-rows-dropped-without-declaration", refused.stderr)
            self.assertIn("husky::baren4classic::", refused.stderr)
            self.assertEqual(untouched, inventory.read_bytes())

            undeclared = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(report_path),
                "--accept-dropped-rows", "D-777",
            )
            self.assertNotEqual(undeclared.returncode, 0)
            self.assertIn("census-dropped-rows-decision-not-in-log", undeclared.stderr)

            accepted = run_script(
                "merge_route_reports.py", "--project", str(project), "--report", str(report_path),
                "--accept-dropped-rows", "D-022",
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            payload = json_output(accepted)
            self.assertEqual(payload["dropped_rows_declared"], ["husky::baren4classic::"])
            self.assertEqual(
                payload["census_drift"]["models_removed_without_a_correction"],
                ["husky::baren4classic::"],
            )
            gaps = self.section(project, "route-report-gaps")
            self.assertIn("GAP-DROP-001", gaps)
            self.assertIn("husky::baren4classic::", gaps)
            self.assertIn("| D-022 |", gaps)

    def test_a_catalogue_that_gains_its_first_target_row_gets_one_opened(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            second_report = root / "route-b.json"
            second_report.write_text(
                json.dumps(route_report("B", [("Nortent", "Gamme 4", "")], ["Nortent"]),
                           ensure_ascii=False),
                encoding="utf-8",
            )
            corrections = corrections_file(
                root / "corrections.json",
                [resolution("range", "Deryan", "Namiot Pop-Up 4-osobowy")],
            )
            result = run_script(
                "merge_route_reports.py", "--project", str(project),
                "--report", str(report_path), "--report", str(second_report),
                "--corrections", str(corrections),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["target_band_rows_opened"], ["CAT-B"])
            self.assertEqual(payload["target_band_rows_recounted"], 1)
            table = self.section(project, "target-band-coverage")
            self.assertIn("| CAT-A | target |  | 4 | yes | none |  |", table)
            self.assertIn("| CAT-B | target |  | 1 |  |  |  |", table)
            gate = run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            report = json_output(gate)
            self.assertNotIn("target-band-coverage-missing", report["issues"])
            self.assertNotIn("target-band-recorded-count-mismatch", report["issues"])
            # The walk is the agent's observation, so the opened row is
            # deliberately incomplete -- and the gate now names which one.
            details = report["gate_details"]["schema_four_census_contract"]
            self.assertEqual(details["target_band_rows_incomplete"], ["CAT-B"])
            self.assertEqual(details["target_band_rows_missing"], [])

    def test_the_target_band_is_repaired_on_a_merge_with_no_corrections(self) -> None:
        """The ordinary recovery path: repair the reports, merge again, no corrections.

        The target-band repair used to run only when a corrections file was
        supplied, so this run — the one this package exists to enable — got a
        stale table and a gate complaining about a row it could have opened.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            second_report = root / "route-b.json"
            second_report.write_text(
                json.dumps(route_report("B", [("Nortent", "Gamme 4", "")], ["Nortent"]),
                           ensure_ascii=False),
                encoding="utf-8",
            )
            result = run_script(
                "merge_route_reports.py", "--project", str(project),
                "--report", str(report_path), "--report", str(second_report),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["corrections_applied"], 0)
            self.assertEqual(payload["target_band_rows_opened"], ["CAT-B"])
            self.assertIn("| CAT-B | target |  | 1 |  |  |  |", self.section(project, "target-band-coverage"))
            gate = run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            )
            report = json_output(gate)
            self.assertNotIn("target-band-coverage-missing", report["issues"])
            self.assertEqual(
                report["gate_details"]["schema_four_census_contract"]["target_band_rows_missing"], []
            )

    def test_removing_a_catalogues_last_target_row_cannot_turn_the_gate_green(self) -> None:
        """The cheapest attack on a red freeze gate, closed twice over.

        A `not-this-category` resolution against a real target-band row used to
        drop the catalogue out of the set the gate requires rows for, so the
        complaint disappeared instead of being answered — and that kind was the
        one removing kind leaving no gap. Now the emptied catalogue keeps a row
        at zero, and the removal writes a gap.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root, target_recorded=5)
            second_report = root / "route-b.json"
            second_report.write_text(
                json.dumps(route_report("B", [("Nortent", "Gamme 4", "")], ["Nortent"]),
                           ensure_ascii=False),
                encoding="utf-8",
            )
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "not-this-category", "Nortent", "Gamme 4",
                        evidence={
                            "source": "https://www.example-retailer.test/",
                            "checked": "2026-08-14",
                            "observed": "retailer page",
                        },
                    )
                ],
            )
            result = run_script(
                "merge_route_reports.py", "--project", str(project),
                "--report", str(report_path), "--report", str(second_report),
                "--corrections", str(corrections),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json_output(result)
            self.assertEqual(payload["rows_removed"], 1)
            self.assertEqual(payload["correction_gaps"], ["GAP-COR-001"])
            self.assertEqual(payload["target_band_rows_opened"], ["CAT-B"])
            self.assertIn("| CAT-B | target |  | 0 |  |  |  |", self.section(project, "target-band-coverage"))
            self.assertIn("Nortent Gamme 4 — removed as outside the category boundary",
                          self.section(project, "route-report-gaps"))
            gate = json_output(run_script(
                "validate_project.py", str(project), "--profile", "quick",
                "--agent-mode", "single-pass", "--gate", "inventory-freeze",
            ))
            self.assertFalse(gate["gate_valid"])
            self.assertEqual(
                gate["gate_details"]["schema_four_census_contract"]["target_band_rows_incomplete"],
                ["CAT-B"],
            )

    def test_the_evidence_check_does_not_verify_that_the_source_supports_the_claim(self) -> None:
        """The known limit, pinned so a future change has to restate it.

        A real page unrelated to the claim passes.  The check buys cost and
        visibility -- a source, a date, an observation and a `D-###` written
        next to the row that went -- not verification.  The reviewer is the
        buyer; `census-corrections` is what they review.
        """
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            project, report_path = self.build(root)
            corrections = corrections_file(
                root / "corrections.json",
                [
                    resolution(
                        "range", "Browning Camping", "Spartan 4",
                        evidence={
                            "source": "https://en.wikipedia.org/wiki/Tent",
                            "checked": "2026-08-14",
                            "observed": "an article about tents in general",
                        },
                    )
                ],
            )
            result = self.correct(project, report_path, corrections)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("Spartan 4 |", self.section(project, "model-coverage"))
            ledger = self.section(project, "census-corrections")
            self.assertIn("https://en.wikipedia.org/wiki/Tent", ledger)
            self.assertIn("an article about tents in general", ledger)

    def test_the_schema_refuses_a_file_that_is_not_a_corrections_file(self) -> None:
        self.assertEqual(
            validate_corrections_payload({"schema_version": 2, "corrections_id": "COR-1", "resolutions": []})["issues"],
            ["corrections-resolutions-invalid", "corrections-schema-invalid"],
        )
        self.assertIn(
            "corrections-not-object", validate_corrections_payload(["RES-001"])["issues"]
        )
        self.assertIn(
            "census-correction-resolution-id-invalid",
            validate_corrections_payload({
                "schema_version": 1, "corrections_id": "COR-1",
                "resolutions": [resolution("range", "A", "B", identifier="001")],
            })["issues"],
        )


class RouteReportRepairAcceptance(unittest.TestCase):
    """A sealed report the contract has outgrown must have a repair path.

    The third pilot's three reports carry sha256 digests that match its producer
    seal exactly and fail today's validator, so the merge refuses the very
    inputs the seal names.  Without this the project cannot re-run its own
    pipeline, and the only ways round it are the two the skill forbids.
    """

    def report_with(self, **changes: Any) -> dict[str, Any]:
        payload = route_report("A", [("Maker", "Sun Shelter", "")], ["Maker"])
        payload["models"][0].pop("category_fit_reason")
        payload["models"][0].update(changes.get("model", {}))
        payload["brands"][0].update(changes.get("brand", {}))
        return payload

    def test_a_failure_never_becomes_a_claim_that_there_are_no_models(self) -> None:
        """`no-models-in-class` asserts absence and needs a named triage source.

        A blocked fetch or a failed extraction establishes only that nobody
        looked successfully.  The difference is invisible once written, so the
        repair table may never produce it.
        """
        self.assertNotIn(ABSENCE_STATUS, set(STATUS_MAP.values()))
        for status, expected in (
            ("blocked", "channel-unavailable"),
            ("unreachable", "channel-unavailable"),
            ("no-models-extracted", "unchecked"),
            ("seen-brand-only-no-model-named", "unchecked"),
            # Names that sound like absence are still not absence.
            ("no-models-found", "unchecked"),
            ("none-in-class", "unchecked"),
            ("invented-status", "unchecked"),
        ):
            with self.subTest(status=status):
                payload = self.report_with(
                    brand={"status": status}, model={"category_fit": "inside"}
                )
                result = normalize_payload(payload)
                self.assertEqual(result["payload"]["brands"][0]["status"], expected)
                self.assertEqual(result["absence_claims_created"], 0)
                self.assertEqual(
                    result["rewrites"][0],
                    {"route_id": "A", "field": "brand.status", "subject": "Maker",
                     "from": status, "to": expected},
                )

    def test_a_contract_status_is_left_alone(self) -> None:
        payload = self.report_with(
            brand={"status": "no-models-in-class"}, model={"category_fit": "inside"}
        )
        result = normalize_payload(payload)
        self.assertEqual(result["payload"]["brands"][0]["status"], "no-models-in-class")
        self.assertEqual(
            [item for item in result["rewrites"] if item["field"] == "brand.status"], []
        )

    def test_the_reason_is_copied_from_the_row_and_the_repair_validates(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            reason = "footprint accessory, explicitly excluded per the category boundary"
            payload = self.report_with(
                brand={"status": "blocked"},
                model={"category_fit": "outside", "note": reason, "status": "out-of-class"},
            )
            source = root / "route.json"
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            target = root / "repaired" / "route.json"
            result = run_script(
                "normalize_route_report.py", "--report", str(source), "--output", str(target)
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            log = json_output(result)
            self.assertEqual(log["rewrite_count"], 2)
            self.assertEqual(log["absence_claims_created"], 0)
            repaired = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(repaired["models"][0]["category_fit_reason"], reason)
            checked = run_script("validate_route_report.py", str(target))
            self.assertEqual(checked.returncode, 0, checked.stdout)
            self.assertEqual(json.loads(source.read_text(encoding="utf-8")), payload)

    def test_a_row_with_no_note_to_take_a_reason_from_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            payload = self.report_with(
                model={"category_fit": "boundary-unclear", "note": "", "status": "unchecked"}
            )
            source = root / "route.json"
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            target = root / "repaired.json"
            result = run_script(
                "normalize_route_report.py", "--report", str(source), "--output", str(target)
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("carries no note to take it from", result.stderr)
            self.assertFalse(target.exists())

    def test_the_absence_guard_survives_python_dash_o(self) -> None:
        """The guard is a check, not an `assert`; `-O` would strip an assert."""
        import normalize_route_report as repair

        repair.check_repair_table()
        original = dict(repair.STATUS_MAP)
        try:
            repair.STATUS_MAP["blocked"] = repair.ABSENCE_STATUS
            with self.assertRaises(ValueError) as caught:
                repair.normalize_payload(self.report_with())
            self.assertIn("route-report-repair-table-invalid", str(caught.exception))
        finally:
            repair.STATUS_MAP.clear()
            repair.STATUS_MAP.update(original)
        repair.check_repair_table()

    def test_the_log_reports_the_shape_change_it_makes_to_every_row(self) -> None:
        """The output is a full re-serialisation, so the log is the audit trail."""
        payload = route_report(
            "A", [("Maker", "One", ""), ("Maker", "Two", ""), ("Maker", "Three", "")], ["Maker"]
        )
        for model in payload["models"]:
            model.pop("category_fit_reason")
        payload["models"][0].update(
            {"category_fit": "outside", "note": "a footprint, not a tent", "status": "out-of-class"}
        )
        result = normalize_payload(payload)
        self.assertEqual(result["category_fit_reason_key_added"], 3)
        self.assertEqual(len(result["rewrites"]), 1)

    def test_the_repair_refuses_to_overwrite_the_evidence_it_reads(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            source = Path(raw) / "route.json"
            source.write_text(json.dumps(self.report_with()), encoding="utf-8")
            result = run_script(
                "normalize_route_report.py", "--report", str(source), "--output", str(source)
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Refusing to repair a route report in place", result.stderr)


if __name__ == "__main__":
    unittest.main()
