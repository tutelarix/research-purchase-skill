"""Readiness rules for the scoring phase before iterative narrowing.

Section C of the plan lives here: what a score means.  Three mechanisms instead
of one weight scale, a value function whose shape belongs to the buyer, and a
threshold that removes models only when the buyer named that number.
"""

from __future__ import annotations

import re
from typing import Any

try:
    from _coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from _choice_semantics import (
        blocker_levels, validate_filter_cost,
        validate_impact_against_the_narrowed_list, validate_rejection_log,
        validate_threshold_provenance, validate_value_function_shapes,
    )
except ModuleNotFoundError:
    from ._coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from ._choice_semantics import (
        blocker_levels, validate_filter_cost,
        validate_impact_against_the_narrowed_list, validate_rejection_log,
        validate_threshold_provenance, validate_value_function_shapes,
    )


def _decisions(content: str) -> set[str]:
    return set(re.findall(r"^###\s+(D-\d{3,})\b", content, re.MULTILINE))


def _recorded(cell: str) -> bool:
    return cell.strip().casefold() not in {"", "-", "none", "n/a", "na"}


def validate_kit_compatibility(shortlist: str, decision_log: str) -> dict[str, Any]:
    """Keep a declared multi-component kit out of the final list until ready."""
    issues: list[str] = []
    warnings: list[str] = []
    decisions = _decisions(decision_log)
    final_header, final_rows = parse_markdown_table_with_header_after_marker(
        shortlist, "final-list"
    )
    final_names = [name.strip().casefold() for name in final_header]
    live_final_rows = [
        row for row in final_rows
        if len(row) == len(final_header) and any(cell.strip() for cell in row)
    ]
    if not live_final_rows:
        return {
            "valid": True,
            "issues": [],
            "warnings": [],
            "details": {
                "kit_compatibility_rows": 0,
                "final_kits": [],
                "final_kits_compatible": [],
                "final_kits_with_accepted_uncertainty": [],
                "final_kits_missing_compatibility": [],
            },
        }
    if "composition" not in final_names:
        warnings.append("legacy-final-list-composition-unmeasured")
        return {
            "valid": True,
            "issues": [],
            "warnings": warnings,
            "details": {
                "kit_compatibility_rows": 0,
                "final_kits": [],
                "final_kits_compatible": [],
                "final_kits_with_accepted_uncertainty": [],
                "final_kits_missing_compatibility": [],
            },
        }
    name_at = next(
        (
            index for index, name in enumerate(final_names)
            if name in {"model/sku", "model", "model key"}
        ),
        None,
    )
    composition_at = final_names.index("composition")
    if name_at is None:
        issues.append("final-list-model-column-missing")
        final_kits: list[str] = []
    else:
        invalid_compositions = sorted(
            {
                row[name_at].strip()
                for row in live_final_rows
                if row[composition_at].strip().casefold() not in {"single", "kit"}
            }
        )
        if invalid_compositions:
            issues.append(
                "final-list-composition-invalid:" + ",".join(invalid_compositions)
            )
        final_kits = [
            row[name_at].strip()
            for row in live_final_rows
            if row[composition_at].strip().casefold() == "kit"
        ]

    expected_header = [
        "kit", "components", "required checks", "compatible", "incompatible",
        "unknown", "recommendation status", "accepted uncertainty decision",
    ]
    compatibility_header, compatibility_rows = (
        parse_markdown_table_with_header_after_marker(shortlist, "kit-compatibility")
    )
    normalized_header = [name.strip().casefold() for name in compatibility_header]
    if compatibility_header and normalized_header != expected_header:
        issues.append("kit-compatibility-header-invalid")
    rows_by_kit: dict[str, list[str]] = {}
    for row in compatibility_rows:
        if len(row) != 8 or not row[0].strip():
            if any(cell.strip() for cell in row):
                issues.append("kit-compatibility-row-invalid")
            continue
        kit = row[0].strip()
        if kit in rows_by_kit:
            issues.append(f"kit-compatibility-row-duplicate:{kit}")
            continue
        rows_by_kit[kit] = [cell.strip() for cell in row]
        compatible, incompatible, unknown = row[3], row[4], row[5]
        recommendation, decision_id = row[6].casefold(), row[7]
        if recommendation == "compatible":
            if not _recorded(compatible) or _recorded(incompatible) or _recorded(unknown):
                issues.append(f"kit-compatibility-row-contradictory:{kit}")
        elif recommendation == "incompatible":
            if not _recorded(incompatible):
                issues.append(f"kit-compatibility-row-contradictory:{kit}")
        elif recommendation == "accepted-uncertainty":
            if not _recorded(unknown) or decision_id not in decisions:
                issues.append(f"kit-compatibility-acceptance-invalid:{kit}")
        elif recommendation == "needs-research":
            if not _recorded(unknown) or _recorded(decision_id):
                issues.append(f"kit-compatibility-row-contradictory:{kit}")
        else:
            issues.append(f"kit-compatibility-status-invalid:{kit}")

    compatible_final: list[str] = []
    accepted_final: list[str] = []
    missing_final: list[str] = []
    for kit in final_kits:
        row = rows_by_kit.get(kit)
        if row is None:
            issues.append(f"final-kit-compatibility-missing:{kit}")
            missing_final.append(kit)
            continue
        recommendation, decision_id = row[6].casefold(), row[7]
        if recommendation == "compatible":
            compatible_final.append(kit)
        elif recommendation == "incompatible":
            issues.append(f"final-kit-incompatible:{kit}")
        elif recommendation == "accepted-uncertainty" and decision_id in decisions:
            accepted_final.append(kit)
        else:
            issues.append(f"final-kit-uncertainty-not-accepted:{kit}")

    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "details": {
            "kit_compatibility_rows": len(rows_by_kit),
            "final_kits": final_kits,
            "final_kits_compatible": compatible_final,
            "final_kits_with_accepted_uncertainty": accepted_final,
            "final_kits_missing_compatibility": missing_final,
        },
    }


def validate_finalist_count_alignment(shortlist: str) -> dict[str, Any]:
    """The buyer's one selected count is the size the list rule spends."""
    issues: list[str] = []
    count_header, count_rows = parse_markdown_table_with_header_after_marker(
        shortlist, "finalist-count-choice"
    )
    rule_header, rule_rows = parse_markdown_table_with_header_after_marker(
        shortlist, "list-assembly-rule"
    )
    live_counts = [
        row for row in count_rows
        if len(row) == len(count_header) and row and row[0].strip()
    ]
    live_rules = [
        row for row in rule_rows
        if len(row) == len(rule_header) and row and row[0].strip()
    ]
    selected = [
        row for row in live_counts
        if len(row) >= 4 and row[3].strip().casefold() == "yes"
    ]
    if not live_counts and not live_rules:
        return {
            "valid": True,
            "issues": [],
            "warnings": [],
            "details": {
                "selected_finalist_count": None,
                "list_rule_size": None,
            },
        }
    if len(selected) != 1:
        issues.append("finalist-count-selection-invalid")
    if len(live_rules) != 1:
        issues.append("finalist-list-rule-row-invalid")
    selected_size = selected[0][0].strip() if len(selected) == 1 else None
    rule_size = live_rules[0][1].strip() if len(live_rules) == 1 else None
    if selected_size is not None and rule_size is not None:
        if not selected_size.isdigit() or not rule_size.isdigit():
            issues.append("finalist-count-or-list-rule-size-invalid")
        elif int(selected_size) != int(rule_size):
            issues.append(
                f"finalist-count-does-not-match-list-rule:{selected_size}:{rule_size}"
            )
    return {
        "valid": not issues,
        "issues": issues,
        "warnings": [],
        "details": {
            "selected_finalist_count": selected_size,
            "list_rule_size": rule_size,
        },
    }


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
    compatibility = validate_kit_compatibility(shortlist, decision_log)
    count_alignment = validate_finalist_count_alignment(shortlist)
    issues.extend(shape_issues)
    issues.extend(provenance_issues)
    issues.extend(cost_issues)
    issues.extend(contradiction_issues)
    issues.extend(rejection_issues)
    issues.extend(compatibility["issues"])
    issues.extend(count_alignment["issues"])
    warnings.extend(shape_warnings)
    warnings.extend(provenance_warnings)
    warnings.extend(contradiction_warnings)
    warnings.extend(rejection_warnings)
    warnings.extend(compatibility["warnings"])
    warnings.extend(count_alignment["warnings"])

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
            **compatibility["details"],
            **count_alignment["details"],
        },
    }
