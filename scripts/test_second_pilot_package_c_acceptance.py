#!/usr/bin/env python3
"""Executable acceptance rules for the directed schema-4 census funnel."""

from __future__ import annotations

import unittest

from _census_contract import validate_schema_four_census_contract


def table(marker: str, header: str, rows: list[str]) -> str:
    separator = "|" + "|".join("---" for _ in header.strip("|").split("|")) + "|"
    return f"<!-- research-purchase:section={marker} -->\n{header}\n{separator}\n" + "\n".join(rows) + "\n"


def funnel(
    *,
    boundary: list[str] | None = None,
    facets: list[str] | None = None,
    bands: list[str] | None = None,
    models: list[str] | None = None,
    segments: list[str] | None = None,
) -> str:
    return "\n".join(
        (
            table("category-boundary", "| Boundary ID | Comparison unit | Included | Excluded | Basis ID |", boundary or []),
            table("census-facet-plan", "| Facet | Visible on | Purpose |", facets or []),
            table("capacity-bands", "| Band | Values | Walk rule | Terminal | Basis ID |", bands or []),
            table(
                "model-coverage",
                "| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |",
                models or [],
            ),
            table("unnamed-segments", "| Segment ID | Market | Estimated size | Why not enumerated | Basis ID |", segments or []),
        )
    )


class SecondPilotPackageCAcceptance(unittest.TestCase):
    def test_d1_category_boundary_is_required(self) -> None:
        report = validate_schema_four_census_contract(funnel(), "")
        self.assertIn("category-boundary-missing", report["issues"])

    def test_d1_out_of_boundary_product_cannot_be_an_ordinary_model(self) -> None:
        content = funnel(
            boundary=["| BND-1 | ground sleeping tent | backpacking and camping tents | roof tents; caravan awnings | D-101 |"],
            models=["| Wigo | Rolli | | CAT-1 | outside | in-class-candidate | target | | | seller | 2026-08-13 | caravan awning |"],
        )
        report = validate_schema_four_census_contract(content, "### D-101 — boundary")
        self.assertIn("outside-boundary-model-treated-as-candidate", report["issues"])

    def test_d2_only_listing_tile_facets_can_direct_census(self) -> None:
        good = funnel(
            boundary=["| BND-1 | ground tent | tents | awnings | D-101 |"],
            facets=["| sleeper-count | listing-tile | census-priority |"],
        )
        self.assertNotIn(
            "census-facet-not-tile-visible",
            validate_schema_four_census_contract(good, "### D-101 — boundary")["issues"],
        )
        bad = good.replace("sleeper-count | listing-tile", "hydrostatic-head | product-page")
        self.assertIn(
            "census-facet-not-tile-visible",
            validate_schema_four_census_contract(bad, "### D-101 — boundary")["issues"],
        )

    def test_d3_target_band_must_be_terminal_and_near_miss_stays_visible(self) -> None:
        content = funnel(
            boundary=["| BND-1 | ground tent | tents | awnings | D-101 |"],
            facets=["| sleeper-count | listing-tile | census-priority |"],
            bands=[
                "| target | 4 | exhaustive | yes | D-102 |",
                "| adjacent-lower | 3; 3+1 | shallow | no | D-102 |",
                "| adjacent-upper | 5; 6 | shallow | no | D-102 |",
            ],
            models=["| Vango | Voyager 3+1 | | CAT-1 | inside | in-class-candidate | adjacent-lower | | | official | 2026-08-13 | near miss kept for buyer review |"],
        )
        report = validate_schema_four_census_contract(content, "### D-101 — boundary\n### D-102 — capacity bands")
        self.assertNotIn("target-capacity-band-not-terminal", report["issues"])
        self.assertEqual(report["details"]["near_miss_models"], 1)
        broken = content.replace("| target | 4 | exhaustive | yes | D-102 |", "| target | 4 | exhaustive | no | D-102 |")
        self.assertIn(
            "target-capacity-band-not-terminal",
            validate_schema_four_census_contract(broken, "### D-101 — boundary\n### D-102 — bands")["issues"],
        )

    def test_d4_unnamed_oem_volume_is_one_visible_decided_segment(self) -> None:
        content = funnel(
            boundary=["| BND-1 | ground tent | tents | awnings | D-101 |"],
            segments=["| SEG-1 | UA marketplaces | 150-250 | no stable model or brand identity | D-103 |"],
        )
        report = validate_schema_four_census_contract(
            content, "### D-101 — boundary\n### D-103 — account for unnamed volume"
        )
        self.assertNotIn("unnamed-segment-invalid", report["issues"])
        missing_basis = content.replace("D-103", "none")
        self.assertIn(
            "unnamed-segment-invalid",
            validate_schema_four_census_contract(missing_basis, "### D-101 — boundary")["issues"],
        )


if __name__ == "__main__":
    unittest.main()
