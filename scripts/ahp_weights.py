#!/usr/bin/env python3
"""Calculate AHP weights and consistency diagnostics from a JSON matrix."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


RANDOM_INDEX = {
    1: 0.0,
    2: 0.0,
    3: 0.58,
    4: 0.90,
    5: 1.12,
    6: 1.24,
    7: 1.32,
    8: 1.41,
    9: 1.45,
    10: 1.49,
    11: 1.51,
    12: 1.48,
    13: 1.56,
    14: 1.57,
    15: 1.59,
}
DECISION_ID_PATTERN = re.compile(r"^D-\d{3,}$")


def validate_accepted_cr(raw: Any, actual_cr: float) -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("accepted_cr must be an object")
    decision_id = str(required(raw, "decision_id", "accepted_cr"))
    if not DECISION_ID_PATTERN.fullmatch(decision_id):
        raise ValueError("accepted_cr.decision_id must match D-###")
    threshold_raw = required(raw, "threshold", "accepted_cr")
    if isinstance(threshold_raw, bool):
        raise ValueError("accepted_cr.threshold must not be boolean")
    threshold = float(threshold_raw)
    if not math.isfinite(threshold) or threshold < actual_cr:
        raise ValueError(
            "accepted_cr.threshold must be finite and at least the actual consistency ratio"
        )
    if actual_cr <= 1.0 and threshold > 1.0:
        raise ValueError(
            "accepted_cr.threshold must be at most 1.0 when the actual consistency ratio "
            "is at most 1.0"
        )
    reason = required(raw, "reason", "accepted_cr")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("accepted_cr.reason must be a non-empty string")
    return {
        "decision_id": decision_id,
        "threshold": threshold,
        "reason": reason.strip(),
    }


def load_json(path: str) -> dict[str, Any]:
    if path == "-":
        return json.load(sys.stdin)
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def required(mapping: dict[str, Any], key: str, context: str) -> Any:
    if key not in mapping:
        raise ValueError(f"{context}: required key {key!r} is missing")
    return mapping[key]


def validate_shape(criteria: list[str], matrix: list[list[float]]) -> None:
    n = len(criteria)
    if n == 0 or n > 15:
        raise ValueError("The script supports 1 to 15 criteria")
    if len(set(criteria)) != n:
        raise ValueError("Criterion names must be unique")
    if len(matrix) != n or any(len(row) != n for row in matrix):
        raise ValueError("matrix must be square and match criteria length")
    if any(not math.isfinite(value) or value <= 0 for row in matrix for value in row):
        raise ValueError("All matrix values must be finite and greater than zero")
    if any(abs(matrix[index][index] - 1.0) > 1e-9 for index in range(n)):
        raise ValueError("Every pairwise-matrix diagonal value must equal 1")


def normalize_reciprocal_pairs(
    criteria: list[str],
    matrix: list[list[float]],
    warning_tolerance: float,
    rejection_tolerance: float,
) -> tuple[list[list[float]], list[dict[str, Any]]]:
    """Symmetrize rounded reciprocal pairs and reject material disagreement."""
    n = len(criteria)
    normalized = [row[:] for row in matrix]
    adjustments: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            product = matrix[i][j] * matrix[j][i]
            log_deviation = abs(math.log(product))
            rejection_limit = math.log1p(rejection_tolerance)
            warning_limit = math.log1p(warning_tolerance)
            if log_deviation > rejection_limit + 1e-12:
                raise ValueError(
                    "matrix must be reciprocal within "
                    f"{rejection_tolerance:.2%}; pair {criteria[i]!r}/{criteria[j]!r} "
                    f"has a_ij*a_ji={product:.8g}, expected 1"
                )
            ratio = math.sqrt(matrix[i][j] / matrix[j][i])
            normalized[i][j] = ratio
            normalized[j][i] = 1.0 / ratio
            if log_deviation > 1e-12 and log_deviation + 1e-12 >= warning_limit:
                adjustments.append(
                    {
                        "pair": [criteria[i], criteria[j]],
                        "input": [matrix[i][j], matrix[j][i]],
                        "input_product": product,
                        "log_deviation": log_deviation,
                        "multiplicative_deviation": math.expm1(log_deviation),
                        "normalized": [ratio, 1.0 / ratio],
                        "status": "rounded-pair-symmetrized",
                    }
                )
    return normalized, adjustments


def principal_weights(matrix: list[list[float]]) -> list[float]:
    n = len(matrix)
    weights = [1.0 / n] * n
    for _ in range(10_000):
        updated = [sum(matrix[i][j] * weights[j] for j in range(n)) for i in range(n)]
        total = sum(updated)
        updated = [value / total for value in updated]
        if max(abs(updated[i] - weights[i]) for i in range(n)) < 1e-13:
            return updated
        weights = updated
    raise ValueError("Power iteration did not converge")


def diagnostics(
    criteria: list[str], matrix: list[list[float]], weights: list[float]
) -> tuple[float, float, float, list[dict[str, Any]]]:
    n = len(criteria)
    aw = [sum(matrix[i][j] * weights[j] for j in range(n)) for i in range(n)]
    lambda_max = sum(aw[i] / weights[i] for i in range(n)) / n
    ci = 0.0 if n < 2 else max(0.0, (lambda_max - n) / (n - 1))
    ri = RANDOM_INDEX[n]
    cr = 0.0 if ri == 0 else ci / ri

    triads: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                implied = matrix[i][j] * matrix[j][k]
                observed = matrix[i][k]
                deviation = abs(math.log(observed / implied))
                if deviation > math.log(1.5):
                    triads.append(
                        {
                            "criteria": [criteria[i], criteria[j], criteria[k]],
                            "observed_first_vs_third": observed,
                            "implied_via_middle": implied,
                            "log_deviation": deviation,
                        }
                    )
    triads.sort(key=lambda item: item["log_deviation"], reverse=True)
    return lambda_max, ci, cr, triads[:5]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read JSON with criteria and a positive pairwise matrix; print AHP weights, "
            "consistency ratio, and the strongest reciprocal/triad warnings."
        )
    )
    parser.add_argument("input", help="Input JSON path or - for stdin")
    parser.add_argument(
        "--cr-threshold", type=float, default=0.10, help="Acceptable CR threshold (default 0.10)"
    )
    parser.add_argument(
        "--reciprocal-tolerance",
        type=float,
        default=0.05,
        help="Maximum symmetric multiplicative reciprocal deviation before rejection (default 0.05)",
    )
    parser.add_argument(
        "--reciprocal-warning-tolerance",
        type=float,
        default=0.01,
        help="Deviation above which a rounded pair is reported (default 0.01)",
    )
    args = parser.parse_args()

    try:
        payload = load_json(args.input)
        if not math.isfinite(args.cr_threshold) or args.cr_threshold < 0:
            raise ValueError("--cr-threshold must be finite and non-negative")
        if not math.isfinite(args.reciprocal_tolerance) or not 0 <= args.reciprocal_tolerance < 1:
            raise ValueError("--reciprocal-tolerance must be in [0, 1)")
        if (
            not math.isfinite(args.reciprocal_warning_tolerance)
            or not 0 <= args.reciprocal_warning_tolerance <= args.reciprocal_tolerance
        ):
            raise ValueError(
                "--reciprocal-warning-tolerance must be in [0, --reciprocal-tolerance]"
            )
        if not isinstance(payload, dict):
            raise ValueError("Input must be a JSON object")
        raw_criteria = required(payload, "criteria", "Input")
        raw_matrix = required(payload, "matrix", "Input")
        if not isinstance(raw_criteria, list):
            raise ValueError("Input criteria must be a list")
        if not isinstance(raw_matrix, list):
            raise ValueError("Input matrix must be a list of rows")
        criteria = [str(item) for item in raw_criteria]
        matrix: list[list[float]] = []
        for row_index, row in enumerate(raw_matrix):
            if not isinstance(row, list):
                raise ValueError(f"matrix row {row_index} must be a list")
            converted: list[float] = []
            for column_index, value in enumerate(row):
                if isinstance(value, bool):
                    raise ValueError(
                        f"matrix[{row_index}][{column_index}] must be numeric, not boolean"
                    )
                try:
                    converted.append(float(value))
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"matrix[{row_index}][{column_index}] must be numeric; got {value!r}"
                    ) from exc
            matrix.append(converted)
        validate_shape(criteria, matrix)
        normalized_matrix, reciprocal_adjustments = normalize_reciprocal_pairs(
            criteria,
            matrix,
            args.reciprocal_warning_tolerance,
            args.reciprocal_tolerance,
        )
        weights = principal_weights(normalized_matrix)
        lambda_max, ci, cr, triads = diagnostics(criteria, normalized_matrix, weights)
        accepted_cr = validate_accepted_cr(payload.get("accepted_cr"), cr)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    if cr <= args.cr_threshold:
        consistency_status = "acceptable"
    elif accepted_cr is not None and cr <= accepted_cr["threshold"]:
        consistency_status = "accepted-by-user"
    else:
        consistency_status = "review"

    result = {
        "weights": [
            {"criterion": criterion, "weight": weight}
            for criterion, weight in sorted(
                zip(criteria, weights), key=lambda pair: pair[1], reverse=True
            )
        ],
        "lambda_max": lambda_max,
        "consistency_index": ci,
        "consistency_ratio": cr,
        "cr_threshold": args.cr_threshold,
        "reciprocal_tolerance": args.reciprocal_tolerance,
        "reciprocal_warning_tolerance": args.reciprocal_warning_tolerance,
        "consistency_status": consistency_status,
        "accepted_cr": accepted_cr,
        "reciprocal_adjustments": reciprocal_adjustments,
        "strongest_triad_warnings": triads,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
