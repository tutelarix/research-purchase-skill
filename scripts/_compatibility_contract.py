"""Deterministic pairwise compatibility checks for multi-component kits."""

from __future__ import annotations

import math
import re
from typing import Any


RESOLVED_EVIDENCE = {"verified-primary", "corroborated"}
RELATIONS = {
    "gte", "lte", "eq", "range-contains", "range-overlap", "set-overlap",
}
DECISION_ID_PATTERN = re.compile(r"^D-\d{3,}$")


def _non_empty_text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _number(value: Any, *, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{context}: expected a number")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{context}: number must be finite")
    return numeric


def _range(value: Any, *, context: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{context}: expected a two-value range")
    low = _number(value[0], context=f"{context} low")
    high = _number(value[1], context=f"{context} high")
    if low > high:
        raise ValueError(f"{context}: range low cannot exceed range high")
    return [low, high]


def _set_values(value: Any, *, context: str) -> list[Any]:
    if not isinstance(value, (list, tuple, set)):
        raise ValueError(f"{context}: expected a list of comparable values")
    normalized = list(value)
    try:
        set(normalized)
    except TypeError as exc:
        raise ValueError(f"{context}: set values must be hashable") from exc
    return normalized


def _normalize_side(
    raw: Any,
    *,
    check_id: str,
    side_name: str,
    component_ids: set[str],
    component_identities: dict[str, Any],
) -> dict[str, Any]:
    context = f"Compatibility check {check_id} {side_name}"
    if not isinstance(raw, dict):
        raise ValueError(f"{context}: side must be an object")
    component_id = _non_empty_text(raw.get("component_id"))
    if component_id not in component_ids:
        raise ValueError(
            f"{context}: component_id {component_id!r} is not in component_ids"
        )
    identity = component_identities.get(component_id)
    if not isinstance(identity, dict) or not any(
        _non_empty_text(identity.get(key)) for key in ("sku", "model", "generation")
    ):
        raise ValueError(
            f"{context}: component {component_id!r} needs an exact identity record"
        )
    field = _non_empty_text(raw.get("field"))
    if not field:
        raise ValueError(f"{context}: field must be non-empty")
    return {
        "component_id": component_id,
        "identity": dict(identity),
        "field": field,
        "value": raw.get("value"),
        "unit": _non_empty_text(raw.get("unit")),
        "evidence_status": _non_empty_text(raw.get("evidence_status")).lower(),
        "evidence_source": _non_empty_text(raw.get("evidence_source")),
    }


def _normalize_checks(
    raw_checks: Any,
    *,
    component_ids: set[str],
    component_identities: dict[str, Any],
) -> list[dict[str, Any]]:
    if not isinstance(raw_checks, list):
        raise ValueError("Compatibility contract checks must be a list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_checks):
        if not isinstance(raw, dict):
            raise ValueError(f"Compatibility check[{index}] must be an object")
        check_id = _non_empty_text(raw.get("id"))
        if not check_id or check_id in seen:
            raise ValueError(f"Duplicate or empty compatibility check id: {check_id}")
        seen.add(check_id)
        relation = _non_empty_text(raw.get("relation")).lower()
        if relation not in RELATIONS:
            raise ValueError(
                f"Compatibility check {check_id}: unsupported relation {relation!r}"
            )
        normalized.append(
            {
                "id": check_id,
                "relation": relation,
                "left": _normalize_side(
                    raw.get("left"),
                    check_id=check_id,
                    side_name="left",
                    component_ids=component_ids,
                    component_identities=component_identities,
                ),
                "right": _normalize_side(
                    raw.get("right"),
                    check_id=check_id,
                    side_name="right",
                    component_ids=component_ids,
                    component_identities=component_identities,
                ),
            }
        )
    return normalized


def _evaluate_check(check: dict[str, Any]) -> dict[str, Any]:
    check_id = check["id"]
    left = check["left"]
    right = check["right"]
    left_unit = left["unit"]
    right_unit = right["unit"]
    if left_unit and right_unit and left_unit != right_unit:
        raise ValueError(
            f"Compatibility check {check_id}: incomparable units "
            f"{left_unit!r} and {right_unit!r}"
        )
    unresolved_reasons: list[str] = []
    for side_name, side in (("left", left), ("right", right)):
        if not side["unit"]:
            unresolved_reasons.append(f"{side_name}-unit-missing")
        if side["value"] is None:
            unresolved_reasons.append(f"{side_name}-value-missing")
        if side["evidence_status"] not in RESOLVED_EVIDENCE:
            unresolved_reasons.append(f"{side_name}-evidence-unresolved")
        if not side["evidence_source"]:
            unresolved_reasons.append(f"{side_name}-source-missing")
    if unresolved_reasons:
        return {
            **check,
            "status": "unknown",
            "passed": None,
            "unknown_reasons": unresolved_reasons,
        }

    relation = check["relation"]
    left_value = left["value"]
    right_value = right["value"]
    if relation == "gte":
        passed = _number(left_value, context=f"Compatibility check {check_id} left") >= _number(
            right_value, context=f"Compatibility check {check_id} right"
        )
    elif relation == "lte":
        passed = _number(left_value, context=f"Compatibility check {check_id} left") <= _number(
            right_value, context=f"Compatibility check {check_id} right"
        )
    elif relation == "eq":
        passed = left_value == right_value
    elif relation == "range-contains":
        left_range = _range(left_value, context=f"Compatibility check {check_id} left")
        right_range = _range(right_value, context=f"Compatibility check {check_id} right")
        passed = left_range[0] <= right_range[0] and left_range[1] >= right_range[1]
    elif relation == "range-overlap":
        left_range = _range(left_value, context=f"Compatibility check {check_id} left")
        right_range = _range(right_value, context=f"Compatibility check {check_id} right")
        passed = max(left_range[0], right_range[0]) <= min(
            left_range[1], right_range[1]
        )
    else:
        left_set = _set_values(
            left_value, context=f"Compatibility check {check_id} left"
        )
        right_set = _set_values(
            right_value, context=f"Compatibility check {check_id} right"
        )
        passed = bool(set(left_set) & set(right_set))
    return {
        **check,
        "status": "compatible" if passed else "incompatible",
        "passed": passed,
        "unknown_reasons": [],
    }


def evaluate_compatibility_contract(option: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one kit without changing its component scores or visibility."""
    accepted = _non_empty_text(
        option.get("accepted_compatibility_uncertainty_decision")
    )
    if accepted and not DECISION_ID_PATTERN.fullmatch(accepted):
        raise ValueError(
            "accepted_compatibility_uncertainty_decision must match D-###"
        )
    contract = option.get("compatibility_contract")
    if contract is None:
        if accepted:
            raise ValueError(
                "accepted_compatibility_uncertainty_decision requires "
                "compatibility_contract"
            )
        return {
            "status": "not-applicable",
            "checks": [],
            "blocking_check_ids": [],
            "unknown_check_ids": [],
            "accepted_uncertainty_decision": None,
        }
    if not isinstance(contract, dict):
        raise ValueError("compatibility_contract must be an object")
    raw_component_ids = option.get("component_ids")
    if not isinstance(raw_component_ids, list) or len(raw_component_ids) < 2:
        raise ValueError(
            "A compatibility contract requires at least two component_ids"
        )
    component_ids = [_non_empty_text(item) for item in raw_component_ids]
    if any(not item for item in component_ids) or len(set(component_ids)) != len(
        component_ids
    ):
        raise ValueError("component_ids must be non-empty and unique")
    component_identities = option.get("component_identities")
    if not isinstance(component_identities, dict):
        raise ValueError("A compatibility contract requires component_identities")
    missing_identities = sorted(set(component_ids) - set(component_identities))
    if missing_identities:
        raise ValueError(
            "Missing component identity records: " + ", ".join(missing_identities)
        )

    raw_required = contract.get("required_checks")
    if not isinstance(raw_required, list) or not raw_required:
        raise ValueError("Compatibility contract required_checks must be non-empty")
    required = [_non_empty_text(item) for item in raw_required]
    if any(not item for item in required) or len(set(required)) != len(required):
        raise ValueError("required_checks must be non-empty and unique")
    checks = _normalize_checks(
        contract.get("checks", []),
        component_ids=set(component_ids),
        component_identities=component_identities,
    )
    check_ids = {check["id"] for check in checks}
    missing = [check_id for check_id in required if check_id not in check_ids]
    evaluated = [_evaluate_check(check) for check in checks]
    blocking = [
        check["id"]
        for check in evaluated
        if check["id"] in required and check["status"] == "incompatible"
    ]
    unknown = missing + [
        check["id"]
        for check in evaluated
        if check["id"] in required and check["status"] == "unknown"
    ]
    status = "incompatible" if blocking else "unknown" if unknown else "compatible"
    return {
        "status": status,
        "checks": evaluated,
        "blocking_check_ids": blocking,
        "unknown_check_ids": unknown,
        "accepted_uncertainty_decision": accepted or None,
    }
