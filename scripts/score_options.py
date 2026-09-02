#!/usr/bin/env python3
"""Score purchase options with constraints, intervals, unknowns, and rank sensitivity."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    from _coverage_rules import (
        parse_availability_checks,
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
        validate_availability_review,
    )
    from _project_files import load_project_markdown
    from _choice_semantics import (
        VALUE_FUNCTION_SHAPES, SHAPES_NEEDING_BREAK_POINT, requirement_boundary_text,
        shape_contradicted_by_curve, threshold_is_confirmed,
    )
    from _compatibility_contract import evaluate_compatibility_contract
    from _finalist_stability import (
        annotate_finalist_stability,
        feasible_utility_interval,
    )
except ModuleNotFoundError:  # Support `python -m scripts.score_options`.
    from ._coverage_rules import (
        parse_availability_checks,
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
        validate_availability_review,
    )
    from ._project_files import load_project_markdown
    from ._choice_semantics import (
        VALUE_FUNCTION_SHAPES, SHAPES_NEEDING_BREAK_POINT, requirement_boundary_text,
        shape_contradicted_by_curve, threshold_is_confirmed,
    )
    from ._compatibility_contract import evaluate_compatibility_contract
    from ._finalist_stability import (
        annotate_finalist_stability,
        feasible_utility_interval,
    )


UNCERTAIN_STATUSES = {"unknown", "conflicting"}
KNOWN_STATUSES = {"known", "verified"}
UNKNOWN_FACT_SENTINELS = {"", "?", "unknown", "conflicting", "tbd", "n/a", "na"}
UNCERTAINTY_MODES = {"analogy-penalty", "interval"}
EVIDENCE_POLICIES = {"fact", "experience"}
EVIDENCE_STATUSES = {
    "verified-primary", "corroborated", "anecdotal", "conflicting", "unknown",
}
FACT_RESOLVED_EVIDENCE = {"verified-primary", "corroborated"}
EXPERIENCE_RESOLVED_EVIDENCE = {
    "verified-primary", "corroborated", "anecdotal",
}
CONSTRAINT_KINDS = {"product", "non-functional", "availability", "price"}
PRICE_CONDITIONS = {"new", "used", "delivered"}
DECISION_ID_PATTERN = re.compile(r"^D-\d{3,}$")
MANAGED_NOTE_PATTERN = re.compile(r"<!--\s*research-purchase:id=[a-z0-9-]+\s*-->")


def load_json(path: str) -> dict[str, Any]:
    if path == "-":
        return json.load(sys.stdin)
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def project_markdown_contents(path: str) -> list[str]:
    """Load one managed project through the shared safe Markdown reader."""
    _, files = load_project_markdown(path)
    contents = list(files.values())
    if not any(MANAGED_NOTE_PATTERN.search(content) for content in contents):
        raise ValueError("Project contains no managed research-purchase notes")
    return contents


def project_availability(path: str) -> dict[str, str]:
    """Derive channel readiness from the project's canonical Markdown rows."""
    contents = project_markdown_contents(path)
    checks = parse_availability_checks(contents)
    if not checks:
        return {}
    report = validate_availability_review(contents)
    if not report["valid"]:
        raise ValueError(
            "Project availability evidence is invalid: " + ", ".join(report["issues"])
        )
    return dict(report["details"]["availability_by_model"])


def project_threshold_bases(path: str) -> dict[str, tuple[str, str]]:
    """`constraint id -> (basis id, boundary text)` from the project's contract.

    R13-F4. `threshold_basis` was a key the payload could simply omit, no
    template wrote it, no schema asked for it, and nothing carried the contract's
    own `Basis ID` column into the scorer. The one record that knows where a
    number came from and the one place the number acts were not connected. They
    are now, and the contract wins: a payload cannot declare a friendlier basis
    than the project's.
    """
    contents = project_markdown_contents(path)
    contracts = [
        content for content in contents
        if "research-purchase:id=decision-contract" in content
    ]
    if len(contracts) != 1:
        raise ValueError("Project decision contract is ambiguous or missing")
    header, rows = parse_markdown_table_with_header_after_marker(
        contracts[0], "hard-constraint-boundaries"
    )
    boundaries = requirement_boundary_text(contracts[0])
    found: dict[str, tuple[str, str]] = {}
    if header:
        names = [name.strip() for name in header]
        basis_at = names.index("basis id") if "basis id" in names else None
        for row in rows:
            if len(row) != len(header) or not row[0].strip() or basis_at is None:
                continue
            constraint_id = row[0].strip()
            found[constraint_id] = (
                row[basis_at].strip(),
                " ".join(row[1:]) + " " + boundaries.get(constraint_id, ""),
            )
    for constraint_id, boundary in boundaries.items():
        found.setdefault(constraint_id, ("", boundary))
    return found


def project_fact_contract(path: str) -> list[dict[str, str]]:
    """Read the central field semantics declared in the project decision contract."""
    contents = project_markdown_contents(path)
    contracts: list[list[list[str]]] = []
    for content in contents:
        if "research-purchase:id=decision-contract" in content:
            contracts.append(parse_markdown_table_after_marker(content, "fact-contract"))
    if len(contracts) != 1:
        raise ValueError("Project fact contract is ambiguous or missing")
    rows: list[dict[str, str]] = []
    for row in contracts[0]:
        if len(row) != 3:
            raise ValueError("Project fact contract rows must have three columns")
        rows.append(
            {"field": row[0], "constraint_kind": row[1], "price_condition": row[2]}
        )
    return rows


def required(mapping: dict[str, Any], key: str, context: str) -> Any:
    if key not in mapping:
        raise ValueError(f"{context}: required key {key!r} is missing")
    return mapping[key]


def interpolate(points: list[tuple[float, float]], raw: float) -> float:
    """Interpolate inside the anchors and intentionally saturate outside them."""
    if raw <= points[0][0]:
        return points[0][1]
    if raw >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= raw <= x1:
            ratio = (raw - x0) / (x1 - x0)
            return y0 + ratio * (y1 - y0)
    raise AssertionError("Interpolation interval not found")


def parse_points(raw_points: Any, criterion_id: str) -> list[tuple[float, float]]:
    if not isinstance(raw_points, list) or len(raw_points) < 2:
        raise ValueError(f"Criterion {criterion_id}: value_points must contain at least two points")
    parsed: list[tuple[float, float]] = []
    for index, item in enumerate(raw_points):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError(
                f"Criterion {criterion_id}: value_points[{index}] must be [raw, utility]"
            )
        if isinstance(item[0], bool) or isinstance(item[1], bool):
            raise ValueError(
                f"Criterion {criterion_id}: value_points[{index}] must be numeric, not boolean"
            )
        try:
            parsed.append((float(item[0]), float(item[1])))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Criterion {criterion_id}: value_points[{index}] must contain numbers"
            ) from exc
    points = sorted(parsed)
    if any(not math.isfinite(raw) or not math.isfinite(utility) for raw, utility in points):
        raise ValueError(f"Criterion {criterion_id}: value_points must be finite")
    if any(points[index][0] == points[index + 1][0] for index in range(len(points) - 1)):
        raise ValueError(f"Criterion {criterion_id}: raw x values must be unique")
    if any(not 0 <= utility <= 100 for _, utility in points):
        raise ValueError(f"Criterion {criterion_id}: utilities must be in 0..100")
    return points


def out_of_range_details(
    points: list[tuple[float, float]], low_raw: float, high_raw: float
) -> dict[str, Any] | None:
    anchor_low, anchor_high = points[0][0], points[-1][0]
    sides: list[str] = []
    if low_raw < anchor_low:
        sides.append("below")
    if high_raw > anchor_high:
        sides.append("above")
    if not sides:
        return None
    return {
        "raw_interval": [low_raw, high_raw],
        "anchor_range": [anchor_low, anchor_high],
        "sides": sides,
        "handling": "saturated-to-edge-anchor; review anchors and eligibility",
    }


def evidence_adjusted_value(
    value: Any,
    criterion: dict[str, Any],
    criterion_id: str,
    *,
    project_aware: bool,
) -> tuple[Any, dict[str, Any] | None]:
    """Return the value the scorer may resolve and any visible evidence gap.

    A factual claim from a seller or owner remains useful as a lead, but it is
    not the same observation as an exact-model primary specification.  It is
    therefore scored through the existing unknown path rather than discarded
    or rewarded as a certain high number.  Experience criteria keep anecdotal
    evidence because their approved subject is experience itself.
    """
    policy = criterion.get("evidence_policy")
    if policy is None:
        if isinstance(value, dict) and (
            "evidence_status" in value or "evidence_source" in value
        ):
            raise ValueError(
                f"Criterion {criterion_id}: a value carrying evidence metadata "
                "requires evidence_policy"
            )
        return value, None
    if policy not in EVIDENCE_POLICIES:
        raise ValueError(
            f"Criterion {criterion_id}: evidence_policy must be one of "
            + ", ".join(sorted(EVIDENCE_POLICIES))
        )
    if value is None:
        return value, None
    if not isinstance(value, dict):
        context = "Project-aware scoring" if project_aware else f"Criterion {criterion_id}"
        raise ValueError(
            f"{context}: values governed by evidence_policy must be objects "
            "carrying evidence_status and evidence_source"
        )

    raw_status = value.get("evidence_status")
    evidence_status = str(raw_status or "").strip().lower()
    if evidence_status not in EVIDENCE_STATUSES:
        raise ValueError(
            f"Criterion {criterion_id}: evidence_status must be one of "
            + ", ".join(sorted(EVIDENCE_STATUSES))
        )
    evidence_source = str(value.get("evidence_source") or "").strip()
    if not evidence_source:
        raise ValueError(
            f"Criterion {criterion_id}: evidence_source must name the source or bounded search"
        )

    resolved = (
        FACT_RESOLVED_EVIDENCE if policy == "fact" else EXPERIENCE_RESOLVED_EVIDENCE
    )
    if evidence_status in resolved:
        return value, None

    adjusted = {
        key: item
        for key, item in value.items()
        if key not in {"utility", "utility_low", "utility_high", "low", "high"}
    }
    adjusted["status"] = "conflicting" if evidence_status == "conflicting" else "unknown"
    gap: dict[str, Any] = {
        "criterion": criterion_id,
        "evidence_policy": policy,
        "evidence_status": evidence_status,
        "evidence_source": evidence_source,
    }
    for key in ("utility", "utility_low", "utility_high", "low", "high"):
        if key in value:
            gap[f"claimed_{key}"] = value[key]
    gap["treatment"] = "unknown"
    return adjusted, gap


def unresolved_scoring_value(value: Any) -> bool:
    """Whether a criterion value is still a claim or gap, not a resolved value."""
    if value is None:
        return True
    if not isinstance(value, dict):
        return False
    return str(value.get("status") or "").strip().lower() in UNCERTAIN_STATUSES


def utility_interval(
    value: Any, criterion: dict[str, Any], criterion_id: str
) -> tuple[float, float, dict[str, Any] | None, str | None]:
    unknown = criterion.get("unknown_utility", [0.0, 100.0])
    if value is None:
        low, high = sorted((float(unknown[0]), float(unknown[1])))
        return low, high, None, "null"

    if isinstance(value, bool):
        raise ValueError(
            f"Option value for {criterion_id}: boolean is not a numeric criterion value"
        )

    status: str | None = None
    if isinstance(value, dict):
        raw_status = value.get("status")
        if raw_status is not None:
            status = str(raw_status).strip().lower()
            allowed = UNCERTAIN_STATUSES | KNOWN_STATUSES
            if status not in allowed:
                raise ValueError(
                    f"Option value for {criterion_id}: unsupported status {raw_status!r}; "
                    f"use one of {sorted(allowed)}"
                )

        families: list[str] = []
        if "utility" in value:
            families.append("utility")
        if "utility_low" in value or "utility_high" in value:
            if not ("utility_low" in value and "utility_high" in value):
                raise ValueError(
                    f"Option value for {criterion_id}: utility_low and utility_high are both required"
                )
            families.append("utility-interval")
        if "low" in value or "high" in value:
            if not ("low" in value and "high" in value):
                raise ValueError(
                    f"Option value for {criterion_id}: low and high are both required"
                )
            families.append("raw-interval")
        if len(families) > 1:
            raise ValueError(
                f"Option value for {criterion_id}: conflicting value encodings: "
                + ", ".join(families)
            )
        if not families:
            if status in UNCERTAIN_STATUSES:
                low, high = sorted((float(unknown[0]), float(unknown[1])))
                return low, high, None, "status"
            raise ValueError(f"Option value for {criterion_id}: unsupported value {value!r}")

    if isinstance(value, dict) and "utility" in value:
        if value["utility"] is None and status in UNCERTAIN_STATUSES:
            low, high = sorted((float(unknown[0]), float(unknown[1])))
            return low, high, None, "status"
        if isinstance(value["utility"], bool):
            raise ValueError(
                f"Option value for {criterion_id}: direct utility must not be boolean"
            )
        utility = float(value["utility"])
        if not math.isfinite(utility) or not 0 <= utility <= 100:
            raise ValueError(
                f"Option value for {criterion_id}: direct utility must be finite and in 0..100"
            )
        return utility, utility, None, "status" if status in UNCERTAIN_STATUSES else None
    if isinstance(value, dict) and "utility_low" in value and "utility_high" in value:
        if isinstance(value["utility_low"], bool) or isinstance(value["utility_high"], bool):
            raise ValueError(
                f"Option value for {criterion_id}: direct utility interval must not be boolean"
            )
        low, high = float(value["utility_low"]), float(value["utility_high"])
        if not all(math.isfinite(item) and 0 <= item <= 100 for item in (low, high)):
            raise ValueError(
                f"Option value for {criterion_id}: direct utility interval must be in 0..100"
            )
        source = "status" if status in UNCERTAIN_STATUSES else "utility-interval"
        return min(low, high), max(low, high), None, source

    points = criterion["_points"]
    if isinstance(value, dict) and "low" in value and "high" in value:
        if isinstance(value["low"], bool) or isinstance(value["high"], bool):
            raise ValueError(f"Option value for {criterion_id}: raw interval must not be boolean")
        low_raw, high_raw = sorted((float(value["low"]), float(value["high"])))
        if not math.isfinite(low_raw) or not math.isfinite(high_raw):
            raise ValueError(f"Option value for {criterion_id}: raw interval must be finite")
        samples = [interpolate(points, low_raw), interpolate(points, high_raw)]
        samples.extend(utility for raw, utility in points if low_raw <= raw <= high_raw)
        return (
            min(samples),
            max(samples),
            out_of_range_details(points, low_raw, high_raw),
            "status" if status in UNCERTAIN_STATUSES else "raw-interval",
        )

    try:
        raw_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Option value for {criterion_id}: unsupported value {value!r}") from exc
    if not math.isfinite(raw_value):
        raise ValueError(f"Option value for {criterion_id}: raw value must be finite")
    utility = interpolate(points, raw_value)
    return utility, utility, out_of_range_details(points, raw_value, raw_value), None


def values_are_compatible(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool)
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return True
    return type(left) is type(right) and isinstance(left, (str, int, float))


def unknown_fact(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in UNKNOWN_FACT_SENTINELS
    if isinstance(value, dict):
        status = value.get("status")
        return status is not None and str(status).strip().lower() in UNCERTAIN_STATUSES
    if isinstance(value, (list, tuple, set)):
        return any(unknown_fact(item) for item in value)
    return False


def require_list_boundary(expected: Any, operator: str) -> list[Any]:
    if isinstance(expected, str) or not isinstance(expected, (list, tuple, set)):
        raise TypeError(f"{operator} requires a list-like boundary")
    return list(expected)


def compare(actual: Any, operator: str, expected: Any) -> bool:
    if operator == "exists":
        if not isinstance(expected, bool):
            raise TypeError("exists requires a boolean boundary")
        present = not unknown_fact(actual) and actual != ""
        return present is expected
    for label, value in (("fact", actual), ("boundary", expected)):
        if isinstance(value, float) and not math.isfinite(value):
            raise TypeError(f"{label} must be finite")
    if operator in {"<=", "<", ">=", ">"}:
        if (
            isinstance(actual, bool)
            or isinstance(expected, bool)
            or not isinstance(actual, (int, float))
            or not isinstance(expected, (int, float))
        ):
            raise TypeError("ordered comparison requires two non-boolean numbers")
        if operator == "<=":
            return actual <= expected
        if operator == "<":
            return actual < expected
        if operator == ">=":
            return actual >= expected
        return actual > expected
    if operator == "==":
        if isinstance(expected, bool) != isinstance(actual, bool):
            raise TypeError("boolean equality requires a boolean fact and boundary")
        if not isinstance(expected, bool) and type(actual) is not type(expected):
            if not (
                isinstance(actual, (int, float))
                and not isinstance(actual, bool)
                and isinstance(expected, (int, float))
                and not isinstance(expected, bool)
            ):
                raise TypeError("equality comparison requires compatible types")
        return actual == expected
    if operator == "!=":
        if isinstance(expected, bool) != isinstance(actual, bool):
            raise TypeError("boolean inequality requires a boolean fact and boundary")
        if not isinstance(expected, bool) and type(actual) is not type(expected):
            if not (
                isinstance(actual, (int, float))
                and not isinstance(actual, bool)
                and isinstance(expected, (int, float))
                and not isinstance(expected, bool)
            ):
                raise TypeError("inequality comparison requires compatible types")
        return actual != expected
    if operator == "in":
        boundary = require_list_boundary(expected, operator)
        if not boundary or not all(values_are_compatible(actual, item) for item in boundary):
            raise TypeError("in requires a scalar fact and compatible boundary items")
        return actual in boundary
    if operator == "not-in":
        boundary = require_list_boundary(expected, operator)
        if not boundary or not all(values_are_compatible(actual, item) for item in boundary):
            raise TypeError("not-in requires a scalar fact and compatible boundary items")
        return actual not in boundary
    if operator in {"any-in", "none-in"}:
        if isinstance(actual, str) or not isinstance(actual, (list, tuple, set)):
            raise TypeError(f"{operator} requires a list-like fact")
        facts = list(actual)
        boundary = require_list_boundary(expected, operator)
        if not facts or not boundary:
            raise TypeError(f"{operator} requires non-empty fact and boundary lists")
        if not all(any(values_are_compatible(fact, item) for item in boundary) for fact in facts):
            raise TypeError(f"{operator} requires compatible fact and boundary items")
        matched = any(fact in boundary for fact in facts)
        return matched if operator == "any-in" else not matched
    raise ValueError(f"Unsupported hard-constraint operator: {operator}")


#: C2: three mechanisms, not one weight scale. `enforce` removes the model and
#: records why; `score-zero` scores zero below the threshold and leaves it in
#: the table; `record-only` reports and ranks. Their names in the buyer's
#: vocabulary live in `_choice_semantics.CRITERION_MECHANISMS`.
CONSTRAINT_MODES = frozenset({"enforce", "score-zero", "record-only"})


def hard_status(
    option: dict[str, Any], constraints: list[dict[str, Any]]
) -> tuple[str, list[str], list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    option_id = str(required(option, "id", "Option"))
    facts = option.get("facts", {})
    if not isinstance(facts, dict):
        raise ValueError("Option facts must be an object")
    failed: list[str] = []
    unknown: list[dict[str, Any]] = []
    recorded: list[dict[str, Any]] = []
    for constraint in constraints:
        constraint_id = str(constraint["id"])
        field = str(constraint["field"])
        mode = str(constraint.get("mode", "enforce"))
        actual = facts.get(field)
        if constraint.get("constraint_kind") == "price":
            price_condition = str(constraint.get("price_condition", ""))
            if isinstance(actual, dict) and price_condition in actual:
                actual = actual[price_condition]
            else:
                actual = None
        fact_status: str | None = None
        if isinstance(actual, dict):
            fact_status_raw = actual.get("status")
            if fact_status_raw is None:
                raise ValueError(
                    f"Option {option_id}, hard constraint {constraint_id}: fact {field!r} "
                    "objects require a status"
                )
            fact_status = str(fact_status_raw).strip().lower()
            if fact_status in UNCERTAIN_STATUSES:
                actual = None
            elif fact_status in KNOWN_STATUSES:
                actual = required(
                    actual,
                    "value",
                    f"Option {option_id}, hard constraint {constraint_id}, fact {field!r}",
                )
            else:
                raise ValueError(
                    f"Option {option_id}, hard constraint {constraint_id}: unsupported fact "
                    f"status {fact_status_raw!r}"
                )
        if isinstance(actual, str) and actual.strip().lower() in UNKNOWN_FACT_SENTINELS:
            fact_status = actual.strip().lower() or "unknown"
            actual = None
        cardinality = constraint.get("cardinality")
        if cardinality == "single" and isinstance(actual, (list, tuple, set)):
            raise ValueError(
                f"Option {option_id}, hard constraint {constraint_id}: single-valued hard fact "
                f"{field!r} cannot be a bare list; encode source conflict as "
                '{"status":"conflicting","values":[...]}'
            )
        # C2: `score-zero` leaves the model in the table exactly as `record-only`
        # does. The difference is downstream -- what it costs the model is a
        # zeroed criterion, not a removal.
        keeps_the_model = mode in {"record-only", "score-zero"}
        stamp = {"mode": mode, "criterion": str(constraint.get("criterion", ""))}
        if str(constraint["op"]) == "exists":
            try:
                satisfied = compare(actual, "exists", constraint["value"])
            except TypeError as exc:
                raise ValueError(
                    f"Option {option_id}, hard constraint {constraint_id}: invalid exists boundary: {exc}"
                ) from exc
            if keeps_the_model:
                recorded.append(
                    {"id": constraint_id, "field": field, "status": "matched" if satisfied else "not-matched", **stamp}
                )
            elif not satisfied:
                failed.append(constraint_id)
            continue
        if unknown_fact(actual):
            if keeps_the_model:
                recorded.append({"id": constraint_id, "field": field, "status": "unknown", **stamp})
                continue
            unknown.append(
                {
                    "id": constraint_id,
                    "field": field,
                    "status": fact_status or "unknown",
                    "action": constraint.get("unknown_action")
                    or f"Verify hard-constraint field: {field}",
                }
            )
            continue
        try:
            satisfied = compare(actual, str(constraint["op"]), constraint["value"])
        except TypeError as exc:
            raise ValueError(
                f"Option {option_id}, hard constraint {constraint_id}: field {field!r} has "
                f"value {actual!r} incomparable with {constraint['value']!r}: {exc}"
            ) from exc
        if not satisfied:
            if keeps_the_model:
                recorded.append({"id": constraint_id, "field": field, "status": "not-matched", "value": actual, **stamp})
            else:
                failed.append(constraint_id)
        elif keeps_the_model:
            recorded.append({"id": constraint_id, "field": field, "status": "matched", "value": actual, **stamp})
    unknown_ids = [item["id"] for item in unknown]
    notes = [f"failed:{item}" for item in failed] + [f"unknown:{item}" for item in unknown_ids]
    if failed:
        return "excluded", notes, unknown, failed, recorded
    if unknown:
        return "uncertain", notes, unknown, failed, recorded
    return "eligible", notes, unknown, failed, recorded


def weighted_score(
    utilities: dict[str, tuple[float, float]], weights: dict[str, float]
) -> tuple[float, float, float]:
    low = sum(weights[key] * utilities[key][0] for key in weights)
    high = sum(weights[key] * utilities[key][1] for key in weights)
    mid = sum(weights[key] * ((utilities[key][0] + utilities[key][1]) / 2) for key in weights)
    return low, mid, high


def category_breakdown(
    utilities: dict[str, tuple[float, float]],
    weights: dict[str, float],
    criterion_map: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    categories: dict[str, dict[str, float]] = {}
    for criterion_id, weight in weights.items():
        if weight <= 0:
            continue
        category_id = criterion_map[criterion_id]["_category"]
        low, high = utilities[criterion_id]
        mid = (low + high) / 2
        category = categories.setdefault(
            category_id,
            {"weight": 0.0, "low": 0.0, "mid": 0.0, "high": 0.0},
        )
        category["weight"] += weight
        category["low"] += weight * low
        category["mid"] += weight * mid
        category["high"] += weight * high

    breakdown: dict[str, dict[str, Any]] = {}
    for category_id, category in categories.items():
        weight = category["weight"]
        utility_low = category["low"] / weight
        utility_mid = category["mid"] / weight
        utility_high = category["high"] / weight
        breakdown[category_id] = {
            "weight": weight,
            "utility_interval": [utility_low, utility_high],
            "utility_mid": utility_mid,
            "contribution_interval": [category["low"], category["high"]],
            "contribution_mid": category["mid"],
            "maximum_contribution": weight * 100.0,
            "display_0_10": {
                "utility_interval": [utility_low / 10.0, utility_high / 10.0],
                "utility_mid": utility_mid / 10.0,
                "contribution_interval": [category["low"] / 10.0, category["high"] / 10.0],
                "contribution_mid": category["mid"] / 10.0,
                "maximum_contribution": weight * 10.0,
            },
        }
    return breakdown


def weight_scenarios(weights: dict[str, float], variation: float) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = [
        {
            "id": "base",
            "changed_criterion": None,
            "factor": 1.0,
            "weights": dict(weights),
        }
    ]
    if variation == 0:
        return scenarios
    for selected in weights:
        for label, factor in (("down", 1.0 - variation), ("up", 1.0 + variation)):
            changed = dict(weights)
            changed[selected] *= factor
            total = sum(changed.values())
            scenarios.append(
                {
                    "id": f"{selected}:{label}",
                    "changed_criterion": selected,
                    "factor": factor,
                    "weights": {key: value / total for key, value in changed.items()},
                }
            )
    return scenarios


def scenario_score(
    utilities: dict[str, tuple[float, float]], weights: dict[str, float], penalty: float = 0.0
) -> float:
    score = sum(
        weights[key] * ((utilities[key][0] + utilities[key][1]) / 2) for key in weights
    )
    return max(0.0, score - penalty)


def prepare_criteria(
    payload: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, float], dict[str, float], float]:
    criteria = required(payload, "criteria", "Input")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("At least one criterion is required")
    criterion_map: dict[str, dict[str, Any]] = {}
    raw_weights: dict[str, float] = {}
    for index, item in enumerate(criteria):
        if not isinstance(item, dict):
            raise ValueError(f"Criterion[{index}] must be an object")
        criterion = dict(item)
        context = f"Criterion[{index}]"
        criterion_id = str(required(criterion, "id", context))
        if not criterion_id:
            raise ValueError("Criterion id must not be empty")
        if criterion_id in criterion_map:
            raise ValueError(f"Duplicate criterion id: {criterion_id}")
        raw_weight = required(criterion, "weight", f"Criterion {criterion_id}")
        if isinstance(raw_weight, bool):
            raise ValueError(f"Criterion {criterion_id}: weight must not be boolean")
        weight = float(raw_weight)
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"Criterion {criterion_id}: weight must be finite and non-negative")
        category_id = str(criterion.get("category") or criterion_id).strip()
        if not category_id:
            raise ValueError(f"Criterion {criterion_id}: category must not be empty")
        criterion["_category"] = category_id
        criterion["_points"] = parse_points(
            required(criterion, "value_points", f"Criterion {criterion_id}"), criterion_id
        )
        # R13-F5. `grep shape score_options.py` returned nothing: the four
        # shapes were a column in a table and a vocabulary in a module, and the
        # thing that computes the score had never heard of them. A criterion may
        # now declare the shape the buyer chose, and the curve has to be one
        # that shape could have produced -- otherwise `threshold-with-saturation`
        # over a straight line is K-19 with a label on it.
        shape = criterion.get("shape")
        if shape is not None:
            if shape not in VALUE_FUNCTION_SHAPES:
                raise ValueError(
                    f"Criterion {criterion_id}: shape must be one of "
                    + ", ".join(sorted(VALUE_FUNCTION_SHAPES))
                )
            contradiction = shape_contradicted_by_curve(
                str(shape), criterion.get("value_points") or []
            )
            if contradiction:
                raise ValueError(
                    f"Criterion {criterion_id}: shape {shape!r} contradicts its own "
                    f"value_points ({contradiction})"
                )
        uncertainty_class = criterion.get("uncertainty_class")
        if uncertainty_class is not None and uncertainty_class not in {"required", "important"}:
            raise ValueError(
                f"Criterion {criterion_id}: uncertainty_class must be required or important"
            )
        evidence_policy = criterion.get("evidence_policy")
        if evidence_policy is not None and evidence_policy not in EVIDENCE_POLICIES:
            raise ValueError(
                f"Criterion {criterion_id}: evidence_policy must be one of "
                + ", ".join(sorted(EVIDENCE_POLICIES))
            )
        unknown = criterion.get("unknown_utility", [0.0, 100.0])
        if (
            not isinstance(unknown, list)
            or len(unknown) != 2
            or any(isinstance(value, bool) for value in unknown)
            or not all(math.isfinite(float(value)) and 0 <= float(value) <= 100 for value in unknown)
        ):
            raise ValueError(
                f"Criterion {criterion_id}: unknown_utility must be [low, high] in 0..100"
            )
        criterion_map[criterion_id] = criterion
        raw_weights[criterion_id] = weight
    weight_total = sum(raw_weights.values())
    if not math.isfinite(weight_total) or weight_total <= 0:
        raise ValueError("The criterion-weight sum must be finite and positive")
    return (
        criterion_map,
        {key: value / weight_total for key, value in raw_weights.items()},
        raw_weights,
        weight_total,
    )


def validate_constraints(
    payload: dict[str, Any],
    *,
    project_aware: bool = False,
    fact_contract_rows: list[dict[str, Any]] | None = None,
    threshold_bases: dict[str, tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    constraints = payload.get("hard_constraints", [])
    if not isinstance(constraints, list):
        raise ValueError("hard_constraints must be a list")
    raw_fact_contract = (
        payload.get("fact_contract", [])
        if fact_contract_rows is None
        else fact_contract_rows
    )
    if not isinstance(raw_fact_contract, list):
        raise ValueError("fact contract must be a list")
    fact_contract: dict[str, dict[str, str]] = {}
    for index, item in enumerate(raw_fact_contract):
        if not isinstance(item, dict):
            raise ValueError(f"fact contract[{index}] must be an object")
        field = str(required(item, "field", f"fact contract[{index}]")).strip()
        kind = str(required(item, "constraint_kind", f"fact contract[{index}]")).strip()
        price_condition = str(item.get("price_condition", "")).strip()
        if not field or field in fact_contract:
            raise ValueError(f"fact contract has a duplicate or empty field: {field!r}")
        if kind not in CONSTRAINT_KINDS:
            raise ValueError(
                f"fact contract {field}: constraint_kind must be product, non-functional, "
                "availability, or price"
            )
        if kind == "price" and price_condition not in PRICE_CONDITIONS:
            raise ValueError(
                f"fact contract {field}: price_condition must be new, used, or delivered"
            )
        if kind != "price" and price_condition:
            raise ValueError(
                f"fact contract {field}: price_condition is allowed only for price fields"
            )
        fact_contract[field] = {
            "constraint_kind": kind,
            "price_condition": price_condition,
        }

    seen: set[str] = set()
    provenance_gaps: list[str] = []
    for index, constraint in enumerate(constraints):
        if not isinstance(constraint, dict):
            raise ValueError(f"Hard constraint[{index}] must be an object")
        context = f"Hard constraint[{index}]"
        constraint_id = str(required(constraint, "id", context))
        if not constraint_id or constraint_id in seen:
            raise ValueError(f"Duplicate or empty hard-constraint id: {constraint_id}")
        seen.add(constraint_id)
        field = required(constraint, "field", f"Hard constraint {constraint_id}")
        if not str(field):
            raise ValueError(f"Hard constraint {constraint_id}: field must not be empty")
        operator = str(required(constraint, "op", f"Hard constraint {constraint_id}"))
        required(constraint, "value", f"Hard constraint {constraint_id}")
        mode = str(constraint.get("mode", "enforce"))
        if mode not in CONSTRAINT_MODES:
            raise ValueError(
                f"Hard constraint {constraint_id}: mode must be one of "
                + ", ".join(sorted(CONSTRAINT_MODES))
            )
        if mode == "score-zero":
            # C2's missing middle mechanism. A hard limit has to know which
            # criterion it zeroes; without that it is a blocker with a softer
            # name, which is the collapse this item exists to undo.
            zeroed = str(constraint.get("criterion", "")).strip()
            if not zeroed:
                raise ValueError(
                    f"Hard constraint {constraint_id}: mode score-zero requires "
                    "a criterion id to score zero"
                )
        # C3 rule 1. A threshold whose basis is the agent's own hypothesis, or
        # whose boundary still says the number is deferred, may not remove
        # models. This does not soften a blocker the buyer named -- rule 3
        # forbids that and nothing here touches a confirmed threshold. It
        # refuses to let an unconfirmed number act, and it refuses out loud
        # rather than quietly demoting it, so the number goes back to the buyer.
        basis = constraint.get("threshold_basis")
        boundary_text = str(constraint.get("threshold_boundary", ""))
        if threshold_bases is not None:
            # R13-F4: the contract owns provenance, so it overrides whatever the
            # payload says, and a constraint the contract never declared has no
            # provenance at all. That is the third pilot's 3000 mm rule exactly:
            # a filter that acted on the census and was never a contract row.
            declared = threshold_bases.get(constraint_id)
            if declared is None:
                # Migration discipline, the same rule this package applies to
                # every section: a contract that declares no boundaries at all
                # is older than this rule and is named, not refused. A contract
                # that declares boundaries and omits this one is a rule acting
                # outside the record, which is the fault itself.
                if mode == "enforce":
                    if threshold_bases:
                        raise ValueError(
                            f"Hard constraint {constraint_id}: this project's "
                            "decision contract declares boundaries and none of "
                            "them is this rule, so its number was never "
                            "confirmed and may not remove models. Record it in "
                            "the contract, or run it as mode record-only."
                        )
                    provenance_gaps.append(constraint_id)
            else:
                basis, contract_boundary = declared
                boundary_text = f"{boundary_text} {contract_boundary}"
        if basis is not None and mode == "enforce" and not threshold_is_confirmed(
            basis, boundary_text
        ):
            raise ValueError(
                f"Hard constraint {constraint_id}: threshold_basis {basis!r} is not a "
                "buyer decision, so this number may not remove models. Take it back "
                "to the buyer, or run it as mode record-only until he confirms it."
            )
        if threshold_bases is None and mode == "enforce" and basis is None:
            # Without a project there is no contract to read, so this is named
            # rather than refused -- but it is named, because an eliminating
            # rule whose number nobody can trace is how three tents were lost.
            provenance_gaps.append(constraint_id)
        declared = fact_contract.get(str(field))
        constraint_kind = constraint.get("constraint_kind")
        if constraint_kind is None and declared:
            constraint_kind = declared["constraint_kind"]
            constraint["constraint_kind"] = constraint_kind
        if constraint_kind is not None and constraint_kind not in CONSTRAINT_KINDS:
            raise ValueError(
                f"Hard constraint {constraint_id}: constraint_kind must be product, "
                "non-functional, availability, or price"
            )
        if constraints and declared is None:
            raise ValueError(
                f"Hard constraint {constraint_id}: field {field!r} is missing from the fact contract"
            )
        if declared and constraint_kind != declared["constraint_kind"]:
            raise ValueError(
                f"Hard constraint {constraint_id}: fact contract declares field {field!r} as "
                f"{declared['constraint_kind']}, not {constraint_kind}"
            )
        cardinality = constraint.get("cardinality")
        if cardinality is not None and cardinality not in {"single", "multi"}:
            raise ValueError(
                f"Hard constraint {constraint_id}: cardinality must be single or multi"
            )
        if cardinality == "single" and operator in {"any-in", "none-in"}:
            raise ValueError(
                f"Hard constraint {constraint_id}: single cardinality cannot use {operator}"
            )
        if cardinality == "multi" and operator not in {"any-in", "none-in"}:
            raise ValueError(
                f"Hard constraint {constraint_id}: multi cardinality requires any-in or none-in"
            )
        if constraint_kind == "non-functional":
            if cardinality != "single":
                raise ValueError(
                    f"Hard constraint {constraint_id}: enabled non-functional constraints "
                    "require cardinality single"
                )
            activation_id = str(constraint.get("activation_decision_id", ""))
            if not DECISION_ID_PATTERN.fullmatch(activation_id):
                raise ValueError(
                    f"Hard constraint {constraint_id}: activation_decision_id must match D-###"
                )
        if constraint_kind == "availability":
            if cardinality != "single":
                raise ValueError(
                    f"Hard constraint {constraint_id}: availability constraints require "
                    "cardinality single"
                )
            decision_id = str(constraint.get("decision_id", ""))
            if not DECISION_ID_PATTERN.fullmatch(decision_id):
                raise ValueError(
                    f"Hard constraint {constraint_id}: availability decision_id must match D-###"
                )
        if constraint_kind == "price":
            price_condition = constraint.get("price_condition")
            if price_condition not in PRICE_CONDITIONS:
                raise ValueError(
                    f"Hard constraint {constraint_id}: price_condition must be new, used, or delivered"
                )
            if declared and price_condition != declared["price_condition"]:
                raise ValueError(
                    f"Hard constraint {constraint_id}: fact contract declares price_condition "
                    f"{declared['price_condition']}, not {price_condition}"
                )
            scope = payload.get("purchase_scope", {})
            if not isinstance(scope, dict):
                raise ValueError("purchase_scope must be an object")
            scope_key = f"{price_condition}_in_scope"
            if price_condition in {"new", "used"} and scope.get(scope_key) is not True:
                raise ValueError(
                    f"Hard constraint {constraint_id}: purchase_scope.{scope_key} must be true"
                )
    payload["_threshold_provenance_gaps"] = provenance_gaps
    return constraints


def parse_uncertainty_handling(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("uncertainty_handling", {})
    if not isinstance(raw, dict):
        raise ValueError("uncertainty_handling must be an object")
    mode = raw.get("mode", "analogy-penalty")
    if mode not in UNCERTAINTY_MODES:
        raise ValueError(
            "uncertainty_handling.mode must be analogy-penalty or interval"
        )
    parsed: dict[str, Any] = {"mode": mode}
    for key, default in (("required_penalty", 5.0), ("important_penalty", 2.5)):
        value = raw.get(key, default)
        if isinstance(value, bool):
            raise ValueError(f"uncertainty_handling.{key} must not be boolean")
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(
                f"uncertainty_handling.{key} must be finite and non-negative"
            )
        parsed[key] = number
    legacy_decision_id = raw.get("classification_decision_id")
    preferred_basis_id = raw.get("classification_basis_id")
    if legacy_decision_id is not None and preferred_basis_id is not None:
        raise ValueError(
            "uncertainty_handling must use exactly one of classification_basis_id or "
            "classification_decision_id"
        )
    basis_id = preferred_basis_id if preferred_basis_id is not None else legacy_decision_id
    if basis_id is not None:
        basis_id = str(basis_id)
        if not re.fullmatch(r"[DH]-\d{3,}", basis_id):
            raise ValueError(
                "uncertainty_handling.classification_basis_id must match H-### or D-###"
            )
        if legacy_decision_id is not None and not basis_id.startswith("D-"):
            raise ValueError(
                "uncertainty_handling.classification_decision_id must match D-###"
            )
    parsed["classification_basis_id"] = basis_id
    parsed["classification_decision_id"] = (
        basis_id if legacy_decision_id is not None else None
    )
    return parsed


def shape_and_threshold_gaps(payload: dict[str, Any]) -> dict[str, list[str]]:
    """Which criteria never said what curve they are, or where they break.

    Both gaps were invisible before. `shape` was optional, so the mass criterion
    on the motorcycle run declared nothing and its cliff was never compared with
    a declared curve -- the one check that could have refused it never ran. And
    a shape that breaks somewhere kept the break point unexplained: the buyer
    had declined a mass threshold in his own words, and a threshold at 190 kg
    scored anyway, worth twenty-two percent of the weight.

    A curve without a name cannot be contradicted, and a break nobody sourced is
    the agent's opinion wearing the buyer's authority. Neither is refused here --
    an ad-hoc calculation may legitimately be rough -- but both are named in the
    output, and a run that charges for unknowns without a recorded basis marks
    itself ``provisional``. There is no scoring gate yet; saying there was one
    would be this package's oldest fault, a record nothing asserts on.
    """
    without_shape: list[str] = []
    without_basis: list[str] = []
    for criterion in payload.get("criteria") or []:
        if not isinstance(criterion, dict):
            continue
        criterion_id = str(criterion.get("id") or "").strip()
        if not criterion_id:
            continue
        shape = criterion.get("shape")
        if not isinstance(shape, str) or not shape.strip():
            without_shape.append(criterion_id)
            continue
        if shape.strip() in SHAPES_NEEDING_BREAK_POINT:
            basis = criterion.get("threshold_basis")
            # Checked in the same shape the constraint level checks it. The
            # first version of this accepted any non-empty string, which made
            # the field prove only that something had been typed -- the exact
            # fault this round was written to remove, reproduced one layer down.
            if not isinstance(basis, str) or not re.fullmatch(
                r"[DH]-\d{3,}", basis.strip()
            ):
                without_basis.append(criterion_id)
    return {
        "criteria_without_declared_shape": without_shape,
        # Kept apart from the constraint-level list on purpose: both are spelled
        # `H-###` and they are different faults -- a hard limit whose threshold
        # has no basis, and a value curve whose bend has none. Merged into one
        # field, as they were first, the reader cannot tell which he is looking
        # at and the deduplication across the two namespaces means nothing.
        "criteria_without_recorded_break_point": without_basis,
    }


def bare_unknown_penalty(
    value: Any,
    criterion: dict[str, Any],
    criterion_id: str,
    handling: dict[str, Any],
) -> dict[str, Any] | None:
    """A value nobody found still costs something.

    Before this, only the *analogy* encoding was charged: a dict that names a
    substitute utility and its basis. A bare ``null`` -- the encoding every real
    project actually writes -- got a wide interval and a penalty of zero, and
    the ranking reads the midpoint. So on the motorcycle run a model with seven
    percent of its fields known outscored one where everything was known and
    bad. Not finding a number was cheaper than finding it.

    The analogy path asserts a value and needs a basis for that assertion. A
    bare unknown asserts nothing, so it needs no basis -- only its class, which
    says how much the gap matters. Without a declared class the penalty is zero
    and the criterion is named in ``criteria_without_uncertainty_class``;
    silently guessing a class would be the same fault one layer down. No gate
    reads that field yet -- the scorer names it, and wiring a scoring gate is
    the next round's work, recorded rather than implied.
    """
    if handling["mode"] != "analogy-penalty":
        return None
    is_bare = value is None or (
        isinstance(value, dict)
        and str(value.get("status", "")).strip().lower() in UNCERTAIN_STATUSES
        and "utility" not in value
    )
    if not is_bare:
        return None
    uncertainty_class = criterion.get("uncertainty_class")
    if uncertainty_class not in {"required", "important"}:
        return {"criterion": criterion_id, "uncertainty_class": None, "penalty": 0.0}
    penalty = float(handling[f"{uncertainty_class}_penalty"])
    # One missing datasheet is one gap, however many fields it leaves empty.
    # `coalesce_confirmations` already charges the largest penalty once per
    # `uncertainty_source_id`; a bare unknown had nowhere to carry that id, so a
    # motorcycle with seven fields from one unfound source paid seven times --
    # 22.5 points of 100. The id may sit on the value or, for a plain `null`
    # which has no room for one, on the criterion.
    source_id = None
    if isinstance(value, dict):
        source_id = value.get("uncertainty_source_id")
    if source_id is None:
        source_id = criterion.get("uncertainty_source_id")
    declared_interval = isinstance(value, dict) and any(
        key in value for key in ("utility_low", "utility_high", "low", "high")
    )
    status = (
        str(value.get("status", "")).strip().lower() if isinstance(value, dict) else ""
    )
    if status == "conflicting":
        reason = "sources disagree; charged by uncertainty_class"
    elif declared_interval:
        reason = "value bounded but not settled; charged by uncertainty_class"
    else:
        reason = "value not found; charged by uncertainty_class, no substitute claimed"
    item = {
        "criterion": criterion_id,
        "uncertainty_class": uncertainty_class,
        "penalty": penalty,
        "display_penalty_0_10": penalty / 10.0,
        "reason": reason,
    }
    if source_id is not None:
        text = str(source_id).strip()
        if not re.fullmatch(r"U-\d{3,}", text):
            raise ValueError(
                f"Criterion {criterion_id}: uncertainty_source_id must be U-### ; got {source_id!r}"
            )
        item["uncertainty_source_id"] = text
    return item


def analogy_confirmation(
    value: Any,
    criterion: dict[str, Any],
    criterion_id: str,
    handling: dict[str, Any],
) -> dict[str, Any] | None:
    if handling["mode"] != "analogy-penalty":
        return None
    if not isinstance(value, dict):
        return None
    status = str(value.get("status", "")).strip().lower()
    if status not in UNCERTAIN_STATUSES or "utility" not in value:
        return None
    uncertainty_class = criterion.get("uncertainty_class")
    basis_id = handling.get("classification_basis_id")
    if uncertainty_class not in {"required", "important"} or not basis_id:
        raise ValueError(
            f"Criterion {criterion_id}: analogy-penalty unknown requires a user-approved "
            "uncertainty_class (required or important), or the same class proposed provisionally "
            "under H-###, and classification_basis_id H-### or D-###"
        )
    basis = value.get("analogy_basis")
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError(
            f"Criterion {criterion_id}: analogy-penalty unknown requires a non-empty analogy_basis"
        )
    penalty = handling[f"{uncertainty_class}_penalty"]
    confirmation = {
        "criterion": criterion_id,
        "uncertainty_class": uncertainty_class,
        "classification_basis_id": basis_id,
        "classification_decision_id": basis_id if str(basis_id).startswith("D-") else None,
        "analogy_basis": basis.strip(),
        "penalty": penalty,
        "display_penalty_0_10": penalty / 10.0,
    }
    source_id = value.get("uncertainty_source_id")
    if source_id is not None:
        source_id = str(source_id).strip()
        if not re.fullmatch(r"U-\d{3,}", source_id):
            raise ValueError(
                f"Criterion {criterion_id}: uncertainty_source_id must match U-###"
            )
        confirmation["uncertainty_source_id"] = source_id
    return confirmation


def coalesce_confirmations(confirmations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply one largest penalty for criteria sharing one unresolved evidence source."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    independent: list[dict[str, Any]] = []
    for item in confirmations:
        source_id = item.get("uncertainty_source_id")
        if source_id:
            grouped.setdefault(str(source_id), []).append(item)
        else:
            independent.append(item)
    combined = list(independent)
    for source_id, items in grouped.items():
        strongest = max(items, key=lambda item: float(item["penalty"]))
        combined.append(
            {
                **strongest,
                "uncertainty_source_id": source_id,
                "linked_criteria": sorted(str(item["criterion"]) for item in items),
            }
        )
    return combined


def intervals_overlap(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return max(left["score_low"], right["score_low"]) <= min(
        left["score_high"], right["score_high"]
    ) + 1e-12


def practical_equivalence_reasons(
    left: dict[str, Any], right: dict[str, Any], materiality: float
) -> list[str]:
    reasons: list[str] = []
    if abs(left["score_mid"] - right["score_mid"]) <= materiality + 1e-12:
        reasons.append("gap-within-materiality")
    if intervals_overlap(left, right) and (
        left["unknowns"]["criteria"] or right["unknowns"]["criteria"]
    ):
        reasons.append("overlap-from-unverified")
    return reasons


def practically_equal_groups(
    eligible: list[dict[str, Any]], materiality: float
) -> list[dict[str, Any]]:
    ordered = sorted(eligible, key=lambda item: (-item["score_mid"], item["id"]))
    unassigned = {item["id"] for item in ordered}
    groups: list[dict[str, Any]] = []
    for anchor in ordered:
        if anchor["id"] not in unassigned:
            continue
        members = [anchor]
        member_reasons: dict[str, list[str]] = {anchor["id"]: ["anchor"]}
        unassigned.remove(anchor["id"])
        for candidate in ordered:
            if candidate["id"] not in unassigned:
                continue
            reasons = practical_equivalence_reasons(anchor, candidate, materiality)
            if reasons:
                members.append(candidate)
                member_reasons[candidate["id"]] = reasons
                unassigned.remove(candidate["id"])
        if len(members) < 2:
            continue
        member_ids = sorted(item["id"] for item in members)
        groups.append(
            {
                "anchor_id": anchor["id"],
                "ids": member_ids,
                "mid_span": [
                    min(item["score_mid"] for item in members),
                    max(item["score_mid"] for item in members),
                ],
                "score_envelope": [
                    min(item["score_low"] for item in members),
                    max(item["score_high"] for item in members),
                ],
                "reasons_by_member": member_reasons,
            }
        )
    return sorted(groups, key=lambda group: (-max(group["mid_span"]), group["ids"]))


def rank_results(
    results: list[dict[str, Any]],
    scenarios: list[dict[str, Any]],
    materiality: float,
) -> dict[str, Any]:
    eligible = [item for item in results if item["eligibility"] == "eligible"]
    pending = [item for item in results if item["eligibility"] == "uncertain"]
    excluded = [item for item in results if item["eligibility"] == "excluded"]

    for item in results:
        item["_scenario_scores"] = {
            scenario["id"]: scenario_score(
                item["_utilities"], scenario["weights"], item.get("_uncertainty_penalty", 0.0)
            )
            for scenario in scenarios
        }
        scenario_values = list(item["_scenario_scores"].values())
        item["weight_sensitivity_low"] = min(scenario_values)
        item["weight_sensitivity_high"] = max(scenario_values)
        item["display_weight_sensitivity_0_10"] = [
            min(scenario_values) / 10.0,
            max(scenario_values) / 10.0,
        ]

    base_eligible = sorted(eligible, key=lambda item: (-item["score_mid"], item["id"]))
    base_pending = sorted(pending, key=lambda item: (-item["score_mid"], item["id"]))
    base_excluded = sorted(excluded, key=lambda item: (-item["score_mid"], item["id"]))
    base_provisional = sorted(
        eligible + pending, key=lambda item: (-item["score_mid"], item["id"])
    )

    for index, item in enumerate(base_eligible, start=1):
        item["eligible_rank"] = index
        item["rank"] = index
    provisional_base_ranks = {item["id"]: index for index, item in enumerate(base_provisional, 1)}
    for item in base_pending:
        item["eligible_rank"] = None
        item["rank"] = None
        item["provisional_rank_if_eligible"] = provisional_base_ranks[item["id"]]
    for item in base_excluded:
        item["eligible_rank"] = None
        item["rank"] = None
        item["provisional_rank_if_eligible"] = None

    eligible_rank_history: dict[str, list[int]] = {item["id"]: [] for item in eligible}
    pending_rank_history: dict[str, list[int]] = {item["id"]: [] for item in pending}
    base_top3 = [item["id"] for item in base_eligible[:3]]
    base_top1 = base_top3[0] if base_top3 else None
    leader = base_eligible[0] if base_eligible else None
    top1_candidates: set[str] = set()
    top3_candidates: set[str] = set()
    reversal_scenarios: list[dict[str, Any]] = []

    for scenario in scenarios:
        scenario_id = scenario["id"]
        eligible_order = sorted(
            eligible, key=lambda item: (-item["_scenario_scores"][scenario_id], item["id"])
        )
        provisional_order = sorted(
            eligible + pending,
            key=lambda item: (-item["_scenario_scores"][scenario_id], item["id"]),
        )
        for index, item in enumerate(eligible_order, start=1):
            eligible_rank_history[item["id"]].append(index)
        for index, item in enumerate(provisional_order, start=1):
            if item["id"] in pending_rank_history:
                pending_rank_history[item["id"]].append(index)
        top3 = [item["id"] for item in eligible_order[:3]]
        top1 = top3[0] if top3 else None
        if top1:
            top1_candidates.add(top1)
        top3_candidates.update(top3)
        if scenario_id != "base" and (top1 != base_top1 or set(top3) != set(base_top3)):
            reversal_scenarios.append(
                {
                    "scenario": scenario_id,
                    "changed_criterion": scenario["changed_criterion"],
                    "factor": scenario["factor"],
                    "top_1": top1,
                    "top_3": top3,
                }
            )

    for item in eligible:
        history = eligible_rank_history[item["id"]]
        item["rank_min"] = min(history)
        item["rank_max"] = max(history)
        item["provisional_rank_if_eligible"] = provisional_base_ranks[item["id"]]
        item["interval_rank_min"] = 1 + sum(
            1
            for other in eligible
            if other["id"] != item["id"] and other["score_low"] > item["score_high"]
        )
        item["interval_rank_max"] = len(eligible) - sum(
            1
            for other in eligible
            if other["id"] != item["id"] and other["score_high"] < item["score_low"]
        )
        item["tie_broken_by_id"] = any(
            other["id"] != item["id"]
            and abs(other["score_mid"] - item["score_mid"]) <= 1e-9
            for other in eligible
        )
        item["score_interval_overlaps_eligible_leader"] = bool(
            leader and intervals_overlap(item, leader)
        )
        leader_reasons = practical_equivalence_reasons(leader, item, materiality) if leader else []
        item["practically_equal_to_eligible_leader"] = bool(leader_reasons)
        item["practical_equivalence_reasons"] = leader_reasons
    for item in pending:
        history = pending_rank_history[item["id"]]
        item["provisional_rank_min"] = min(history)
        item["provisional_rank_max"] = max(history)
        item["rank_min"] = None
        item["rank_max"] = None
        item["interval_rank_min"] = None
        item["interval_rank_max"] = None
        item["tie_broken_by_id"] = False
        item["score_interval_overlaps_eligible_leader"] = bool(
            leader and intervals_overlap(item, leader)
        )
        item["practically_equal_to_eligible_leader"] = False
        item["practical_equivalence_reasons"] = []
    for item in excluded:
        item["rank_min"] = None
        item["rank_max"] = None
        item["interval_rank_min"] = None
        item["interval_rank_max"] = None
        item["tie_broken_by_id"] = False
        item["score_interval_overlaps_eligible_leader"] = False
        item["practically_equal_to_eligible_leader"] = False
        item["practical_equivalence_reasons"] = []

    equivalence_groups = practically_equal_groups(eligible, materiality)
    base_top_practically_equal = next(
        (group["ids"] for group in equivalence_groups if base_top1 in group["ids"]),
        [base_top1] if base_top1 else [],
    )
    leader_group_ids = set(base_top_practically_equal)

    return {
        "ordered": base_eligible + base_pending + base_excluded,
        "groups": {
            "eligible": [item["id"] for item in base_eligible],
            "pending_verification": [item["id"] for item in base_pending],
            "excluded": [item["id"] for item in base_excluded],
        },
        "sensitivity": {
            "scenario_count": len(scenarios),
            "base_top_1": base_top1,
            "base_top_3": base_top3,
            "top_1_candidates": sorted(top1_candidates),
            "top_3_candidates": sorted(top3_candidates),
            "top_1_changed": len(top1_candidates) > 1,
            "top_3_membership_changed": any(
                set(item["top_3"]) != set(base_top3) for item in reversal_scenarios
            ),
            "rank_reversal_scenarios": reversal_scenarios,
            "materiality_0_100": materiality,
            "display_materiality_0_10": materiality / 10.0,
            "interval_equivalence_evidence": (
                "available"
                if any(
                    item["id"] in leader_group_ids
                    and item["score_high"] > item["score_low"] + 1e-12
                    for item in eligible
                )
                else "unavailable-no-nonzero-intervals"
            ),
            "practically_equal_groups": equivalence_groups,
            "base_top_practically_equal": base_top_practically_equal,
        },
    }


def clean_result(item: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in item.items() if not key.startswith("_")}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read a JSON decision model and print separate eligible/pending/excluded groups, "
            "unknowns, evidence gaps, robust weighted scores, and rank sensitivity. Values may be "
            "raw numbers, {low,high}, {utility}, {utility_low,utility_high}, or null."
        )
    )
    parser.add_argument("input", help="Input JSON path or - for stdin")
    parser.add_argument(
        "--weight-variation",
        type=float,
        default=0.20,
        help="One-at-a-time relative weight variation for sensitivity (default 0.20)",
    )
    parser.add_argument(
        "--materiality",
        type=float,
        default=3.0,
        help="Practical-equivalence threshold on the 0..100 scale (default 3.0 = 0.3/10)",
    )
    parser.add_argument(
        "--project",
        help="Optional project directory whose canonical channel rows determine readiness",
    )
    parser.add_argument("--profile", help="Artifact profile for the project-aware run")
    parser.add_argument(
        "--save",
        nargs="?",
        const="",
        help=(
            "Write the report beside the input as <input>.result.json instead of "
            "only printing it, or to the path given. R17-5.5: the tent and the "
            "second run both kept the input and the note, and neither kept the "
            "run, so three numbers that disagreed across three files went "
            "unnoticed for weeks."
        ),
    )
    parser.add_argument("--agent-mode", help="Agent mode for the project-aware run")
    args = parser.parse_args()

    try:
        if not 0 <= args.weight_variation < 1:
            raise ValueError("--weight-variation must be in [0, 1)")
        if not math.isfinite(args.materiality) or args.materiality < 0:
            raise ValueError("--materiality must be finite and non-negative")
        payload = load_json(args.input)
        if not isinstance(payload, dict):
            raise ValueError("Input must be a JSON object")
        if args.project and (not args.profile or not args.agent_mode):
            raise ValueError("--project requires --profile and --agent-mode")
        if not args.project and (args.profile or args.agent_mode):
            raise ValueError("--profile and --agent-mode require --project")
        if args.project and "purchase_scope" not in payload:
            raise ValueError("Project-aware scoring requires purchase_scope")
        derived_availability = project_availability(args.project) if args.project else {}
        fact_contract_rows = project_fact_contract(args.project) if args.project else None
        threshold_bases = project_threshold_bases(args.project) if args.project else None
        criterion_map, weights, raw_weights, raw_weight_total = prepare_criteria(payload)
        constraints = validate_constraints(
            payload,
            project_aware=bool(args.project),
            threshold_bases=threshold_bases,
            fact_contract_rows=fact_contract_rows,
        )
        if args.project:
            missing_evidence_policy = sorted(
                criterion_id
                for criterion_id, criterion in criterion_map.items()
                if criterion.get("evidence_policy") not in EVIDENCE_POLICIES
            )
            if missing_evidence_policy:
                raise ValueError(
                    "Project-aware scoring requires evidence_policy (fact or experience) "
                    "for every criterion; missing: "
                    + ", ".join(missing_evidence_policy)
                )
        product_constraints = [
            item for item in constraints if item.get("constraint_kind") != "availability"
        ]
        availability_constraints = [
            item for item in constraints if item.get("constraint_kind") == "availability"
        ]
        uncertainty_handling = parse_uncertainty_handling(payload)
        options = required(payload, "options", "Input")
        if not isinstance(options, list):
            raise ValueError("Input options must be a list")
        if not options:
            raise ValueError("Input options must be a non-empty list")

        results: list[dict[str, Any]] = []
        unclassified_unknowns: set[str] = set()
        seen_options: set[str] = set()
        expected_value_keys = set(criterion_map)
        for option_index, option in enumerate(options):
            if not isinstance(option, dict):
                raise ValueError(f"Option[{option_index}] must be an object")
            option_id = str(required(option, "id", f"Option[{option_index}]"))
            if not option_id or option_id in seen_options:
                raise ValueError(f"Duplicate or empty option id: {option_id}")
            seen_options.add(option_id)
            compatibility = evaluate_compatibility_contract(option)
            values = option.get("values", {})
            if not isinstance(values, dict):
                raise ValueError(f"Option {option_id}: values must be an object")
            unexpected_keys = sorted(set(values) - expected_value_keys)
            if unexpected_keys:
                raise ValueError(
                    f"Option {option_id}: unexpected criterion ids in values: "
                    + ", ".join(unexpected_keys)
                )

            status, reasons, unknown_constraints, failed_constraints, recorded_constraints = hard_status(
                option, product_constraints
            )
            derived_status = derived_availability.get(option_id, "unknown") if args.project else None
            if not args.project or not availability_constraints:
                channel_readiness = "not-assessed"
            elif derived_status == "available":
                channel_readiness = "ready"
            elif derived_status == "to-order":
                # A8: a shop that will order it in is a way to buy it. Left in
                # `pending-verification` it would score like a blocked page.
                channel_readiness = "ready-to-order"
            elif derived_status == "not-found-in-checked-channels":
                channel_readiness = "not-ready-verified"
            else:
                channel_readiness = "pending-verification"
            utilities: dict[str, tuple[float, float]] = {}
            decision_utilities: dict[str, tuple[float, float]] = {}
            decision_uncertainty: list[dict[str, Any]] = []
            out_of_range: list[dict[str, Any]] = []
            unknown_criteria: list[dict[str, Any]] = []
            unresolved_criteria: list[dict[str, Any]] = []
            evidence_gaps: list[dict[str, Any]] = []
            confirmations: list[dict[str, Any]] = []
            # C2: a hard limit scores zero below its threshold and the model
            # stays in the table, visible and comparable. Today the only two
            # settings were "remove it" and "do nothing", so a criterion the
            # buyer called hard could only weigh a lot.
            # R13-F2: `unknown` was in this set, so a maker that publishes no
            # number scored a certain zero and left `unknown_criteria` entirely.
            # A Hilleberg that says nothing scored exactly what a tent measured
            # at 1200 mm scored, and nothing anywhere said it was unverified.
            # That contradicts the buyer's own D-019 -- an absent figure does
            # not remove anything -- and it is the older rule of this package
            # besides: unknown stays `pending-verification` and is never
            # resolved against the buyer by default. Only a value verified
            # below the threshold scores zero.
            scored_zero = {
                str(item.get("criterion", "")): str(item["id"])
                for item in recorded_constraints
                if item.get("mode") == "score-zero"
                and item.get("status") == "not-matched"
                and str(item.get("criterion", ""))
            }
            zeroed_criteria: list[dict[str, str]] = []
            bare_penalties: list[dict[str, Any]] = []
            for criterion_id, criterion in criterion_map.items():
                if criterion_id in scored_zero:
                    utilities[criterion_id] = (0.0, 0.0)
                    decision_utilities[criterion_id] = (0.0, 0.0)
                    zeroed_criteria.append(
                        {"criterion": criterion_id, "by_constraint": scored_zero[criterion_id]}
                    )
                    continue
                value, evidence_gap = evidence_adjusted_value(
                    values.get(criterion_id),
                    criterion,
                    criterion_id,
                    project_aware=bool(args.project),
                )
                if evidence_gap is not None:
                    evidence_gaps.append(evidence_gap)
                if unresolved_scoring_value(value):
                    unresolved_criteria.append(
                        {
                            "criterion": criterion_id,
                            "weight": weights[criterion_id],
                            "display_weight_percent": weights[criterion_id] * 100.0,
                            "status": (
                                str(value.get("status") or "unknown").strip().lower()
                                if isinstance(value, dict)
                                else "unknown"
                            ),
                            "action": criterion.get("unknown_action")
                            or f"Verify criterion value: {criterion_id}",
                        }
                    )
                confirmation = analogy_confirmation(
                    value, criterion, criterion_id, uncertainty_handling
                )
                if confirmation:
                    confirmations.append(confirmation)
                else:
                    bare = bare_unknown_penalty(
                        value, criterion, criterion_id, uncertainty_handling
                    )
                    if bare is not None:
                        if bare.get("uncertainty_class") is None:
                            unclassified_unknowns.add(criterion_id)
                        else:
                            bare_penalties.append(bare)
                low, high, range_details, interval_source = utility_interval(
                    value, criterion, criterion_id
                )
                utilities[criterion_id] = (low, high)
                feasible = feasible_utility_interval(value, criterion, criterion_id)
                decision_utilities[criterion_id] = feasible or (low, high)
                if feasible is not None:
                    decision_uncertainty.append(
                        {
                            "criterion": criterion_id,
                            "utility_interval": [feasible[0], feasible[1]],
                            "score_width_contribution": (
                                weights[criterion_id] * (feasible[1] - feasible[0])
                            ),
                            "action": criterion.get("unknown_action")
                            or f"Verify criterion value: {criterion_id}",
                        }
                    )
                if range_details:
                    out_of_range.append({"criterion": criterion_id, **range_details})
                value_status = value.get("status") if isinstance(value, dict) else None
                status_is_uncertain = value_status in {"unknown", "conflicting"}
                if status_is_uncertain or high > low or interval_source is not None:
                    width_contribution = weights[criterion_id] * (high - low)
                    source = "status" if status_is_uncertain else interval_source or "interval"
                    unknown_criteria.append(
                        {
                            "criterion": criterion_id,
                            "status": value_status or "interval",
                            "source": source,
                            "utility_interval": [low, high],
                            "score_width_contribution": width_contribution,
                            "display_score_width_contribution_0_10": width_contribution / 10.0,
                            "action": criterion.get("unknown_action")
                            or f"Verify criterion value: {criterion_id}",
                        }
                    )

            score_low_before_penalty, score_mid_before_penalty, score_high_before_penalty = (
                weighted_score(utilities, weights)
            )
            decision_low, _decision_mid, decision_high = weighted_score(
                decision_utilities, weights
            )
            confirmations = coalesce_confirmations(confirmations + bare_penalties)
            uncertainty_penalty = sum(item["penalty"] for item in confirmations)
            low = max(0.0, score_low_before_penalty - uncertainty_penalty)
            mid = max(0.0, score_mid_before_penalty - uncertainty_penalty)
            high = max(0.0, score_high_before_penalty - uncertainty_penalty)
            unresolved_weight_total = sum(
                item["weight"] for item in unresolved_criteria
            )
            if status == "excluded":
                finalist_readiness = "excluded"
            elif status == "uncertain":
                finalist_readiness = "pending-hard-verification"
            elif compatibility["status"] == "incompatible":
                finalist_readiness = "incompatible-kit"
            elif (
                compatibility["status"] == "unknown"
                and not compatibility["accepted_uncertainty_decision"]
            ):
                finalist_readiness = "needs-compatibility-research"
            else:
                finalist_readiness = "ready-for-finalist-stability"
            results.append(
                {
                    "id": option_id,
                    "eligibility": status,
                    "channel_readiness": channel_readiness,
                    "derived_availability": derived_status,
                    "constraint_notes": reasons,
                    "failed_hard_constraints": failed_constraints,
                    "recorded_constraint_results": recorded_constraints,
                    "criteria_scored_zero": zeroed_criteria,
                    "score_low": low,
                    "score_mid": mid,
                    "score_high": high,
                    "score_before_uncertainty_penalty": {
                        "low": score_low_before_penalty,
                        "mid": score_mid_before_penalty,
                        "high": score_high_before_penalty,
                    },
                    "uncertainty_penalty": uncertainty_penalty,
                    "display_uncertainty_penalty_0_10": uncertainty_penalty / 10.0,
                    "needs_confirmation": confirmations,
                    "evidence_gaps": evidence_gaps,
                    "unresolved_weight_total": unresolved_weight_total,
                    "display_unresolved_weight_percent": unresolved_weight_total * 100.0,
                    "compatibility": compatibility,
                    "finalist_readiness": finalist_readiness,
                    "finalist_rank": None,
                    "display_score_0_10": {
                        "low": low / 10.0,
                        "mid": mid / 10.0,
                        "high": high / 10.0,
                    },
                    "criterion_utility_intervals": {
                        key: [value[0], value[1]] for key, value in utilities.items()
                    },
                    "display_criterion_utility_intervals_0_10": {
                        key: [value[0] / 10.0, value[1] / 10.0]
                        for key, value in utilities.items()
                    },
                    "category_scores": category_breakdown(utilities, weights, criterion_map),
                    "unknowns": {
                        "hard_constraints": unknown_constraints,
                        "criteria": unknown_criteria,
                        "total_score_width_from_unknowns": sum(
                            item["score_width_contribution"] for item in unknown_criteria
                        ),
                        "display_total_score_width_from_unknowns_0_10": sum(
                            item["display_score_width_contribution_0_10"]
                            for item in unknown_criteria
                        ),
                    },
                    "out_of_range": out_of_range,
                    "_utilities": utilities,
                    "_uncertainty_penalty": uncertainty_penalty,
                    "_decision_interval": [decision_low, decision_high],
                    "_decision_uncertainty": decision_uncertainty,
                }
            )

        scenarios = weight_scenarios(weights, args.weight_variation)
        ranked = rank_results(results, scenarios, args.materiality)
        stability_groups = annotate_finalist_stability(
            ranked["ordered"], payload.get("finalist_count"), args.materiality
        )
        ranked["groups"].update(stability_groups)
        needs_targeted_research = [
            item
            for item in ranked["ordered"]
            if item.get("finalist_readiness") == "needs-targeted-research"
        ]
        compatible_kits = [
            item
            for item in ranked["ordered"]
            if item.get("compatibility", {}).get("status") == "compatible"
        ]
        incompatible_kits = [
            item
            for item in ranked["ordered"]
            if item.get("compatibility", {}).get("status") == "incompatible"
        ]
        needs_compatibility_research = [
            item
            for item in ranked["ordered"]
            if item.get("finalist_readiness") == "needs-compatibility-research"
        ]
        ranked["groups"]["needs_targeted_research"] = [
            item["id"] for item in needs_targeted_research
        ]
        ranked["groups"]["compatible_kits"] = [
            item["id"] for item in compatible_kits
        ]
        ranked["groups"]["incompatible_kits"] = [
            item["id"] for item in incompatible_kits
        ]
        ranked["groups"]["needs_compatibility_research"] = [
            item["id"] for item in needs_compatibility_research
        ]
        ranked["unclassified_unknowns"] = sorted(unclassified_unknowns)
        _shape_gaps = shape_and_threshold_gaps(payload)
        _basis = str(uncertainty_handling.get("classification_basis_id") or "").strip()
        _charged = [
            item["id"]
            for item in ranked["ordered"]
            if any(
                entry.get("reason")
                for entry in item.get("needs_confirmation", [])
            )
        ]
        _unapproved_penalty = sorted(_charged) if _charged and not _basis else []
    except (KeyError, TypeError, ValueError, ZeroDivisionError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    normalized_category_weights: dict[str, float] = {}
    for criterion_id, weight in weights.items():
        if weight <= 0:
            continue
        category_id = criterion_map[criterion_id]["_category"]
        normalized_category_weights[category_id] = (
            normalized_category_weights.get(category_id, 0.0) + weight
        )

    output = {
        "calculation_scale": "0..100",
        "display_scale": "0..10",
        "raw_weights": raw_weights,
        "raw_weight_total": raw_weight_total,
        "normalized_weights": weights,
        "weight_normalization_warning": (
            None
            if math.isclose(raw_weight_total, 1.0, rel_tol=1e-9, abs_tol=1e-9)
            else "Input weights did not sum to 1 and were normalized; verify that no criterion is missing."
        ),
        "normalized_category_weights": normalized_category_weights,
        "weight_variation": args.weight_variation,
        "materiality_0_100": args.materiality,
        "display_materiality_0_10": args.materiality / 10.0,
        "finalist_count": payload.get("finalist_count"),
        "uncertainty_handling": uncertainty_handling,
        # A charge levied on classes nobody approved is still a charge. The
        # analogy path refuses that outright; the bare path cannot, because
        # refusing would restore the hole where a gap was free. So it is applied
        # and the run says out loud that its ranking rests on an unapproved
        # classification -- which is what `provisional` is for.
        "provisional": bool(
            str(uncertainty_handling.get("classification_basis_id") or "").startswith("H-")
        )
        or bool(_unapproved_penalty),
        "unknown_penalty_without_recorded_basis": _unapproved_penalty,
        "hypothesis_ids": (
            [str(uncertainty_handling["classification_basis_id"])]
            if str(uncertainty_handling.get("classification_basis_id") or "").startswith("H-")
            else []
        ),
        # R13-F4: named where the operator reads the run, not buried. Empty on a
        # project-aware run, because there the contract supplies provenance and
        # a constraint it never declared cannot enforce at all.
        # R17-1.4: computed here, not echoed back from the input. The old line
        # read a key the caller wrote itself, so a run that declared no gaps had
        # none -- the field reported the claim, never the fact.
        "thresholds_without_recorded_provenance": sorted(
            set(payload.get("_threshold_provenance_gaps", []) or [])
        ),
        "criteria_without_recorded_break_point": _shape_gaps[
            "criteria_without_recorded_break_point"
        ],
        "criteria_without_declared_shape": _shape_gaps["criteria_without_declared_shape"],
        "criteria_without_uncertainty_class": sorted(ranked.get("unclassified_unknowns", [])),
        "options_with_unresolved_evidence": sum(
            1 for item in ranked["ordered"] if item.get("evidence_gaps")
        ),
        "options_needing_targeted_research": sum(
            1
            for item in ranked["ordered"]
            if item.get("finalist_readiness") == "needs-targeted-research"
        ),
        "options_with_unstable_finalist_membership": len(
            ranked["groups"]["finalist_membership_possible"]
        ),
        "options_with_decisive_unresolved_membership": sum(
            1
            for item in ranked["ordered"]
            if item.get("finalist_membership") == "possible"
            and item.get("decisive_unresolved_criteria")
        ),
        "options_with_unstable_finalist_order": len(
            ranked["groups"]["finalist_order_unstable"]
        ),
        "incompatible_kits": len(ranked["groups"]["incompatible_kits"]),
        "options_needing_compatibility_research": len(
            ranked["groups"]["needs_compatibility_research"]
        ),
        # How many options paid for a gap nobody closed. Named at the top level
        # because a per-option field cannot be read as one number, and the whole
        # point of the charge is that it is visible without opening every row.
        "options_charged_for_unknowns": sum(
            1 for item in ranked["ordered"] if item.get("uncertainty_penalty", 0)
        ),
        "result_groups": ranked["groups"],
        "sensitivity": ranked["sensitivity"],
        "results": [clean_result(item) for item in ranked["ordered"]],
        "interpretation": (
            "Use finalist_membership to assemble the chosen finalist set and finalist_rank only when "
            "the feasible decision interval makes both membership and order stable. Unresolved weight "
            "is diagnostic, not a threshold: research the decisive criteria when feasible ranges cross "
            "the chosen cutoff. If finalist_count is absent, choose it before claiming finalists. Keep "
            "pending or compatibility-blocked options visible, and treat practically_equal_groups as "
            "profiles rather than winners."
        ),
    }
    rendered = json.dumps(output, ensure_ascii=False, indent=2)
    # The run itself, kept as a file, and written BEFORE the report is printed.
    # An audit found the save sitting outside this script's error contract: a
    # read-only folder raised a bare traceback and exited 1, after a valid
    # report had already gone to stdout -- so a caller reading exit codes got a
    # failure holding good JSON, and a caller reading stdout got a report whose
    # file does not exist.
    if args.save is not None:
        try:
            if args.save:
                destination = Path(args.save).expanduser()
            elif args.input == "-":
                raise ValueError("--save needs a path when the input is stdin")
            else:
                source = Path(args.input).expanduser()
                destination = source.with_name(source.name + ".result.json")
            if args.input != "-" and destination.resolve() == Path(
                args.input
            ).expanduser().resolve():
                raise ValueError(
                    "--save would overwrite the input it was computed from; "
                    "the point of keeping the run is having both"
                )
            destination.write_text(rendered + "\n", encoding="utf-8")
        except (OSError, ValueError) as exc:
            print(
                json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2),
                file=sys.stderr,
            )
            return 2
        print(f"saved: {destination}", file=sys.stderr)
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
