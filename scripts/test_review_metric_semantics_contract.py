#!/usr/bin/env python3
"""Scored metrics name their meaning and the subject their evidence reviews."""

from __future__ import annotations

import unittest

import score_options
from _evidence_contract import resolve_evidence, validate_evidence_contract


def rating_criterion() -> dict[str, object]:
    return {
        "id": "build-quality",
        "evidence_policy": "fact",
        "measures": "owners' rating of the exact product's build quality",
        "metric_subject": "product",
        "metric_kind": "rating",
        "unit": "stars-out-of-5",
        "direction": "higher-is-better",
        "evidence_requirements": {
            "identity_scope": "exact-sku",
            "source_types": ["seller-card"],
            "required_conditions": [],
            "require_revision": False,
            "require_location": False,
        },
    }


def rating_value(*, subject: str, count: int | None) -> dict[str, object]:
    value: dict[str, object] = {
        "utility": 90,
        "evidence_status": "verified-primary",
        "evidence_source": "retailer product page",
        "evidence_checked": "2026-09-02",
        "evidence_source_type": "seller-card",
        "evidence_subject": subject,
        "evidence_identity": {"sku": "SKU-1"},
        "evidence_conditions": {},
    }
    if count is not None:
        value["review_count"] = count
    return value


class ReviewMetricSemanticsAcceptance(unittest.TestCase):
    def test_v3_metric_requires_a_human_readable_meaning(self) -> None:
        criterion = rating_criterion()
        criterion.pop("measures")
        with self.assertRaisesRegex(ValueError, "measures"):
            validate_evidence_contract(3, [criterion])

    def test_seller_review_cannot_score_product_quality(self) -> None:
        criterion = rating_criterion()
        strict = validate_evidence_contract(3, [criterion])
        adjusted, gap = resolve_evidence(
            rating_value(subject="seller", count=140),
            criterion,
            {"sku": "SKU-1"},
            strict,
        )
        self.assertEqual(adjusted["status"], "unknown")
        self.assertIn("subject-mismatch", gap["reason_codes"])

    def test_product_rating_without_review_count_is_not_quality_evidence(self) -> None:
        criterion = rating_criterion()
        strict = validate_evidence_contract(3, [criterion])
        adjusted, gap = resolve_evidence(
            rating_value(subject="product", count=None),
            criterion,
            {"sku": "SKU-1"},
            strict,
        )
        self.assertEqual(adjusted["status"], "unknown")
        self.assertIn("review-count-missing", gap["reason_codes"])

    def test_exact_product_rating_with_count_keeps_its_value(self) -> None:
        criterion = rating_criterion()
        strict = validate_evidence_contract(3, [criterion])
        adjusted, gap = resolve_evidence(
            rating_value(subject="product", count=140),
            criterion,
            {"sku": "SKU-1"},
            strict,
        )
        self.assertIsNone(gap)
        self.assertEqual(adjusted["utility"], 90)

    def test_rank_spot_check_reads_top_middle_and_bottom_from_ordered_rows(self) -> None:
        self.assertTrue(hasattr(score_options, "build_rank_spot_check"))
        rows = [
            {"id": f"M-{index}", "eligibility": "eligible", "score_low": 90-index,
             "score_mid": 90-index, "score_high": 90-index}
            for index in range(5)
        ]
        checked = score_options.build_rank_spot_check(rows)
        self.assertEqual([row["position"] for row in checked], ["top", "middle", "bottom"])
        self.assertEqual([row["id"] for row in checked], ["M-0", "M-2", "M-4"])
        self.assertEqual(checked[1]["score_mid"], rows[2]["score_mid"])


if __name__ == "__main__":
    unittest.main()
