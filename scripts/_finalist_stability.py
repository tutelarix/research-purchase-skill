"""Decision-impact finalist membership and rank stability."""

from __future__ import annotations

import math
from typing import Any


UNCERTAIN_STATUSES = {"unknown", "conflicting"}


def unresolved_scoring_value(value: Any) -> bool:
    """Whether a criterion value is still a claim or gap."""
    if value is None:
        return True
    if not isinstance(value, dict):
        return False
    return str(value.get("status") or "").strip().lower() in UNCERTAIN_STATUSES


def feasible_utility_interval(
    value: Any, criterion: dict[str, Any], criterion_id: str,
) -> tuple[float, float] | None:
    """Return the epistemic interval for an unresolved value, if any."""
    if not unresolved_scoring_value(value):
        return None
    explicit = value.get("feasible_utility") if isinstance(value, dict) else None
    if explicit is not None:
        if not isinstance(explicit, (list, tuple)) or len(explicit) != 2:
            raise ValueError(
                f"Criterion {criterion_id}: feasible_utility must contain two numbers"
            )
        try:
            values = [float(explicit[0]), float(explicit[1])]
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Criterion {criterion_id}: feasible_utility must contain two numbers"
            ) from exc
        if any(not math.isfinite(item) or not 0 <= item <= 100 for item in values):
            raise ValueError(
                f"Criterion {criterion_id}: feasible_utility must be finite in 0..100"
            )
        return min(values), max(values)
    points = criterion.get("_points")
    if not isinstance(points, list) or not points:
        raise ValueError(
            f"Criterion {criterion_id}: decision interval needs value_points"
        )
    utilities = [float(point[1]) for point in points]
    return min(utilities), max(utilities)


def rank_range(
    item: dict[str, Any], peers: list[dict[str, Any]], materiality: float,
) -> list[int]:
    """Best and worst rank consistent with all independent score intervals."""
    low, high = item["_decision_interval"]
    certainly_above = sum(
        1
        for other in peers
        if other is not item
        and other["_decision_interval"][0] > high + materiality
    )
    can_be_above = sum(
        1
        for other in peers
        if other is not item
        and other["_decision_interval"][1] >= low - materiality
    )
    return [1 + certainly_above, 1 + can_be_above]


def _compatibility_ready(item: dict[str, Any]) -> bool:
    compatibility = item.get("compatibility", {})
    status = compatibility.get("status", "not-applicable")
    return status in {"compatible", "not-applicable"} or (
        status == "unknown" and bool(compatibility.get("accepted_uncertainty_decision"))
    )


def annotate_finalist_stability(
    results: list[dict[str, Any]],
    finalist_count: Any,
    materiality: float,
) -> dict[str, list[str]]:
    """Annotate visible results and return ordered finalist groups."""
    if finalist_count is not None and (
        isinstance(finalist_count, bool)
        or not isinstance(finalist_count, int)
        or finalist_count <= 0
    ):
        raise ValueError("finalist_count must be a positive integer")
    participants = [
        item
        for item in results
        if item.get("eligibility") == "eligible" and _compatibility_ready(item)
    ]
    certain: list[str] = []
    possible: list[str] = []
    outside: list[str] = []
    choice_required: list[str] = []
    stable_rank: list[str] = []
    needs_research: list[str] = []
    unstable_order: list[str] = []

    for item in results:
        item["finalist_membership"] = None
        item["finalist_rank_range"] = None
        item["finalist_order_stable"] = False
        item["finalist_rank"] = None
        item["decisive_unresolved_criteria"] = []

    for item in participants:
        best_rank, worst_rank = rank_range(item, participants, materiality)
        item["finalist_rank_range"] = [best_rank, worst_rank]
        if finalist_count is None:
            membership = "choice-required"
        elif worst_rank <= finalist_count:
            membership = "certain"
        elif best_rank <= finalist_count:
            membership = "possible"
        else:
            membership = "outside"
        order_stable = membership == "certain" and best_rank == worst_rank
        own_decisive = [
            entry["criterion"]
            for entry in item.get("_decision_uncertainty", [])
            if entry.get("score_width_contribution", 0.0) > 1e-12
        ]
        if membership == "possible" or (membership == "certain" and not order_stable):
            item["decisive_unresolved_criteria"] = own_decisive
        item["finalist_membership"] = membership
        item["finalist_order_stable"] = order_stable
        item["finalist_rank"] = best_rank if order_stable else None

        if membership == "choice-required":
            choice_required.append(item["id"])
            item["finalist_readiness"] = "finalist-choice-required"
        elif membership == "certain":
            certain.append(item["id"])
            if order_stable:
                stable_rank.append(item["id"])
                item["finalist_readiness"] = "ready"
            else:
                unstable_order.append(item["id"])
                item["finalist_readiness"] = "finalist-order-unstable"
        elif membership == "possible":
            possible.append(item["id"])
            if own_decisive:
                needs_research.append(item["id"])
                item["finalist_readiness"] = "needs-targeted-research"
            else:
                item["finalist_readiness"] = "affected-by-peer-uncertainty"
        else:
            outside.append(item["id"])
            item["finalist_readiness"] = "outside-finalist-range"

    return {
        "finalist_ready": stable_rank,
        "finalist_membership_certain": certain,
        "finalist_membership_possible": possible,
        "finalist_outside": outside,
        "finalist_choice_required": choice_required,
        "finalist_order_unstable": unstable_order,
        "needs_targeted_research": needs_research,
    }
