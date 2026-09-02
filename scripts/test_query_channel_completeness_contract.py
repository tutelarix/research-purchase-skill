#!/usr/bin/env python3
"""Query diversity and channel rechecks are explicit coverage contracts."""

from __future__ import annotations

import unittest
from pathlib import Path

from _phase_contract import _census_logs


ROOT = Path(__file__).resolve().parents[1]
NEW_HEADER = (
    "| Pass: census / classification | Lane | Query family | Surface | "
    "Query/partition | Constraint IDs applied | Rows found |\n"
    "|---|---|---|---|---|---|---:|\n"
)
LEGACY_HEADER = (
    "| Pass: census / classification | Lane | Surface | Query/partition | "
    "Constraint IDs applied | Rows found |\n"
    "|---|---|---|---|---|---:|\n"
)
METRICS = (
    "<!-- research-purchase:section=execution-metrics -->\n"
    "| Route | Surfaces | Pages/partitions | Unique models | Duplicates | "
    "Elapsed minutes | Token usage | Stop reason |\n"
    "|---|---:|---:|---:|---:|---:|---|---|\n"
    "| {route} | 3 | 6 | 12 | 1 | 5 | not-available | plateau |\n"
)


def register(document_id: str, route: str, rows: list[tuple[str, str]]) -> str:
    body = "".join(
        f"| census | {lane} | {family} | {route}-surface | {query} | none | 2 |\n"
        for family, lane, query in (
            (family, "catalog" if family in {"category-synonyms", "brands-families"} else "adjacent", query)
            for family, query in rows
        )
    )
    return (
        f"<!-- research-purchase:id={document_id} -->\n"
        "<!-- research-purchase:section=census-search-log -->\n"
        + NEW_HEADER + body + METRICS.format(route=route)
    )


class QueryFamilyCompletenessAcceptance(unittest.TestCase):
    def test_two_independent_routes_may_use_different_queries_and_cover_the_union(self) -> None:
        files = {
            "a.md": register("coverage-a", "A", [
                ("category-synonyms", "all portable power stations"),
                ("brands-families", "maker series catalogue"),
                ("feature-terms", "lifepo4 expandable battery"),
            ]),
            "b.md": register("coverage-b", "B", [
                ("use-scenarios", "backup during long outages"),
                ("buyer-circumstances", "apartment no generator"),
                ("market-retail", "available Ukraine retailers"),
            ]),
        }
        report = _census_logs(files, "true-independent")
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["query_families_missing"], [])
        self.assertEqual(report["details"]["query_family_rows"], 6)

    def test_one_missing_family_is_a_named_coverage_gap(self) -> None:
        files = {
            "a.md": register("coverage-a", "A", [
                ("category-synonyms", "all products"),
                ("brands-families", "maker families"),
                ("feature-terms", "feature aliases"),
            ]),
            "b.md": register("coverage-b", "B", [
                ("use-scenarios", "real use"),
                ("market-retail", "local shops"),
            ]),
        }
        report = _census_logs(files, "true-independent")
        self.assertIn(
            "census-query-family-missing:buyer-circumstances", report["issues"]
        )

    def test_legacy_six_column_logs_remain_readable(self) -> None:
        content = (
            "<!-- research-purchase:id=coverage-a -->\n"
            "<!-- research-purchase:section=census-search-log -->\n"
            + LEGACY_HEADER
            + "| census | catalog | maker | all models | none | 12 |\n"
            + METRICS.format(route="A")
        )
        report = _census_logs({"a.md": content}, "single-pass")
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["query_family_contract"], "legacy-unmeasured")

    def test_newly_available_channel_has_a_targeted_recheck_rule(self) -> None:
        evidence = (ROOT / "references" / "evidence-and-coverage.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("newly available", evidence.lower())
        self.assertIn("affected channel", evidence.lower())
        self.assertIn("supplemental route", evidence.lower())


if __name__ == "__main__":
    unittest.main()
