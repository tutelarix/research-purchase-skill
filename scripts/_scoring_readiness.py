"""Readiness rules for the scoring phase before iterative narrowing.

Section C of the plan lives here: what a score means.  Three mechanisms instead
of one weight scale, a value function whose shape belongs to the buyer, and a
threshold that removes models only when the buyer named that number.
"""

from __future__ import annotations

import re
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_after_marker
    from _choice_semantics import (
        blocker_levels, validate_filter_cost,
        validate_impact_against_the_narrowed_list, validate_rejection_log,
        validate_threshold_provenance, validate_value_function_shapes,
    )
except ModuleNotFoundError:
    from ._coverage_rules import parse_markdown_table_after_marker
    from ._choice_semantics import (
        blocker_levels, validate_filter_cost,
        validate_impact_against_the_narrowed_list, validate_rejection_log,
        validate_threshold_provenance, validate_value_function_shapes,
    )


def _decisions(content: str) -> set[str]:
    return set(re.findall(r"^###\s+(D-\d{3,})\b", content, re.MULTILINE))


def validate_scoring_readiness(
    preferences: str, shortlist: str, decision_log: str, profile: str,
    decision_contract: str = "",
) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    decisions = _decisions(decision_log)
    value_rows = parse_markdown_table_after_marker(preferences, "value-functions")
    weight_rows = parse_markdown_table_after_marker(preferences, "weighting-result")
    ranking_rows = parse_markdown_table_after_marker(shortlist, "ranking-history")

    approved_weights = [
        row for row in weight_rows
        if len(row) == 5
        and row[0].strip()
        and row[1].strip()
        and row[2].strip()
        and row[3].strip() in decisions
        and row[4].strip() == "approved"
    ]
    base_rankings = [
        row for row in ranking_rows
        if len(row) == 8 and row[1].strip() == "base" and row[4].strip() in decisions
    ]
    full_scoring_ready = bool(value_rows and approved_weights and base_rankings)

    skip_rows = parse_markdown_table_after_marker(
        preferences or shortlist, "scoring-skip"
    )
    approved_skip = [
        row for row in skip_rows
        if len(row) == 4
        and row[0].strip() in decisions
        and row[1].strip()
        and row[2].strip()
        and row[3].strip() == "approved"
    ]

    if profile in {"standard", "full"}:
        if not full_scoring_ready:
            issues.append("scoring-phase-skipped")
    elif not full_scoring_ready and not approved_skip:
        issues.append("scoring-skip-not-user-approved")

    # C1 -- the shape belongs to the buyer, and its break point is B5's answer
    # rather than a second question about the same number.
    shape_issues, shape_warnings, shape_details = validate_value_function_shapes(
        preferences, blocker_levels(decision_contract)
    )
    # C3 -- where the number came from, and what the rule it built cost.
    provenance_issues, provenance_warnings, provenance_details = (
        validate_threshold_provenance(decision_contract)
    )
    cost_issues, cost_details = validate_filter_cost(decision_contract)
    # R13-F1: the impact table is the agent's own before/after pair, so it is
    # cross-checked against what the project's own shortlist says cut the list.
    contradiction_issues, contradiction_warnings, contradiction_details = (
        validate_impact_against_the_narrowed_list(decision_contract, shortlist)
    )
    # C2 -- a blocker removes the model and leaves it readable, with its reason.
    # Whatever the two checks above say removed models has to be named there.
    claimed = [
        item.split(":", 1)[0]
        for item in contradiction_details["impact_rows_contradicted"]
    ] + provenance_details["thresholds_enforced_unconfirmed"]
    rejection_issues, rejection_warnings, rejection_details = validate_rejection_log(
        shortlist, claimed
    )
    issues.extend(shape_issues)
    issues.extend(provenance_issues)
    issues.extend(cost_issues)
    issues.extend(contradiction_issues)
    issues.extend(rejection_issues)
    warnings.extend(shape_warnings)
    warnings.extend(provenance_warnings)
    warnings.extend(contradiction_warnings)
    warnings.extend(rejection_warnings)

    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "details": {
            "value_functions": len(value_rows),
            "approved_weighting_results": len(approved_weights),
            "base_rankings": len(base_rankings),
            "approved_quick_skips": len(approved_skip),
            **shape_details,
            **provenance_details,
            **cost_details,
            **contradiction_details,
            **rejection_details,
        },
    }
