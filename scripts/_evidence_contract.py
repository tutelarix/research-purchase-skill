"""Structured provenance contract for scoreable evidence."""

from __future__ import annotations

from typing import Any, Iterable


EVIDENCE_POLICIES = {"fact", "experience"}
EVIDENCE_STATUSES = {
    "verified-primary", "corroborated", "anecdotal", "conflicting", "unknown",
}
FACT_RESOLVED_EVIDENCE = {"verified-primary", "corroborated"}
EXPERIENCE_RESOLVED_EVIDENCE = {
    "verified-primary", "corroborated", "anecdotal",
}
IDENTITY_SCOPES = {"exact-sku", "generation", "family"}
SOURCE_TYPES = {
    "manufacturer-datasheet", "manufacturer-manual", "manufacturer-page",
    "independent-test", "seller-card", "owner-report", "bounded-search",
}
EVIDENCE_SUBJECTS = {"product", "seller", "service-delivery", "platform-marketplace"}
METRIC_KINDS = {"measurement", "rating", "binary", "count", "narrative"}
REASON_CODES = {
    "source-type-not-accepted", "identity-missing", "identity-mismatch",
    "required-condition-missing", "revision-missing", "location-missing",
    "unresolved-source-conflict", "evidence-status-unresolved",
    "subject-missing", "subject-invalid", "subject-mismatch", "review-count-missing",
}


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def _nonempty_text(value: Any) -> bool:
    return bool(str(value or "").strip())


def _adjusted_unknown(value: dict[str, Any], *, conflicting: bool) -> dict[str, Any]:
    adjusted = {
        key: item
        for key, item in value.items()
        if key not in {"utility", "utility_low", "utility_high", "low", "high"}
    }
    adjusted["status"] = "conflicting" if conflicting else "unknown"
    return adjusted


def _gap(
    value: dict[str, Any], criterion_id: str, policy: str, evidence_status: str,
    evidence_source: str, *, reason_codes: list[str] | None = None,
    conflicting: bool = False, details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gap: dict[str, Any] = {
        "criterion": criterion_id,
        "evidence_policy": policy,
        "evidence_status": evidence_status,
        "evidence_source": evidence_source,
    }
    if reason_codes is not None:
        gap["reason_codes"] = reason_codes
    if details:
        gap.update(details)
    for key in ("utility", "utility_low", "utility_high", "low", "high"):
        if key in value:
            gap[f"claimed_{key}"] = value[key]
    gap["treatment"] = (
        "conflicting" if conflicting and reason_codes is not None else "unknown"
    )
    return gap


def _identity_keys(scope: str) -> tuple[str, ...]:
    if scope == "exact-sku":
        return ("sku",)
    if scope == "generation":
        return ("model", "generation")
    return ("family",)


def _identity_reason(
    option_identity: Any, evidence_identity: Any, scope: str,
) -> str | None:
    keys = _identity_keys(scope)
    if not isinstance(option_identity, dict) or not isinstance(evidence_identity, dict):
        return "identity-missing"
    option_values = [_text(option_identity.get(key)) for key in keys]
    evidence_values = [_text(evidence_identity.get(key)) for key in keys]
    if not all(option_values) or not all(evidence_values):
        return "identity-missing"
    if option_values != evidence_values:
        return "identity-mismatch"
    return None


def _unresolved_conflicts(raw: Any) -> bool:
    if raw in (None, []):
        return False
    if not isinstance(raw, list):
        return True
    return any(
        not isinstance(item, dict)
        or _text(item.get("disposition")) != "resolved"
        or not _nonempty_text(item.get("reason"))
        or not _nonempty_text(item.get("source"))
        for item in raw
    )


def validate_evidence_contract(
    version: Any, criteria: Iterable[dict[str, Any]],
) -> int:
    """Validate the input-level contract and return its active strict version."""
    if version is None:
        return 0
    if isinstance(version, bool) or version not in {2, 3}:
        raise ValueError("evidence_contract_version must be 2 or 3 when present")
    for criterion in criteria:
        criterion_id = str(criterion.get("id") or "").strip()
        if version >= 3:
            for key in ("measures", "unit", "direction"):
                if not _nonempty_text(criterion.get(key)):
                    raise ValueError(
                        f"Criterion {criterion_id}: evidence contract v3 requires {key}"
                    )
            if criterion.get("metric_subject") not in EVIDENCE_SUBJECTS:
                raise ValueError(
                    f"Criterion {criterion_id}: metric_subject must be one of "
                    + ", ".join(sorted(EVIDENCE_SUBJECTS))
                )
            if criterion.get("metric_kind") not in METRIC_KINDS:
                raise ValueError(
                    f"Criterion {criterion_id}: metric_kind must be one of "
                    + ", ".join(sorted(METRIC_KINDS))
                )
        if criterion.get("evidence_policy") != "fact":
            continue
        requirements = criterion.get("evidence_requirements")
        if not isinstance(requirements, dict):
            raise ValueError(
                f"Criterion {criterion_id}: strict fact evidence requires evidence_requirements"
            )
        scope = requirements.get("identity_scope")
        if scope not in IDENTITY_SCOPES:
            raise ValueError(
                f"Criterion {criterion_id}: evidence identity_scope must be one of "
                + ", ".join(sorted(IDENTITY_SCOPES))
            )
        source_types = requirements.get("source_types")
        if (
            not isinstance(source_types, list)
            or not source_types
            or any(item not in SOURCE_TYPES for item in source_types)
        ):
            raise ValueError(
                f"Criterion {criterion_id}: evidence source_types must be a non-empty list from "
                + ", ".join(sorted(SOURCE_TYPES))
            )
        conditions = requirements.get("required_conditions", [])
        if (
            not isinstance(conditions, list)
            or any(not _nonempty_text(item) for item in conditions)
            or len({_text(item) for item in conditions}) != len(conditions)
        ):
            raise ValueError(
                f"Criterion {criterion_id}: required_conditions must be unique non-empty keys"
            )
        for key in ("require_revision", "require_location"):
            if key in requirements and not isinstance(requirements[key], bool):
                raise ValueError(f"Criterion {criterion_id}: {key} must be boolean")
    return int(version)


def resolve_evidence(
    value: Any, criterion: dict[str, Any], option_identity: Any, strict: int,
) -> tuple[Any, dict[str, Any] | None]:
    """Return the value the scorer may resolve and a reasoned visible gap."""
    criterion_id = str(criterion.get("id") or "").strip()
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
        raise ValueError(
            f"Criterion {criterion_id}: values governed by evidence_policy must be objects "
            "carrying evidence_status and evidence_source"
        )

    evidence_status = _text(value.get("evidence_status"))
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
    if strict and policy == "fact" and not _nonempty_text(value.get("evidence_checked")):
        raise ValueError(
            f"Criterion {criterion_id}: strict factual evidence requires evidence_checked"
        )

    resolved = (
        FACT_RESOLVED_EVIDENCE if policy == "fact" else EXPERIENCE_RESOLVED_EVIDENCE
    )
    if evidence_status not in resolved:
        conflicting = evidence_status == "conflicting"
        return _adjusted_unknown(value, conflicting=conflicting), _gap(
            value, criterion_id, policy, evidence_status, evidence_source,
            reason_codes=["evidence-status-unresolved"] if strict else None,
            conflicting=conflicting,
        )
    semantic_reasons: list[str] = []
    if strict >= 3:
        evidence_subject = _text(value.get("evidence_subject"))
        if not evidence_subject:
            semantic_reasons.append("subject-missing")
        elif evidence_subject not in EVIDENCE_SUBJECTS:
            semantic_reasons.append("subject-invalid")
        elif evidence_subject != _text(criterion.get("metric_subject")):
            semantic_reasons.append("subject-mismatch")
        if criterion.get("metric_kind") == "rating":
            review_count = value.get("review_count")
            if (
                isinstance(review_count, bool)
                or not isinstance(review_count, int)
                or review_count <= 0
            ):
                semantic_reasons.append("review-count-missing")
    if policy == "experience" or not strict:
        if semantic_reasons:
            return _adjusted_unknown(value, conflicting=False), _gap(
                value, criterion_id, policy, evidence_status, evidence_source,
                reason_codes=semantic_reasons,
            )
        return value, None

    requirements = criterion["evidence_requirements"]
    reasons: list[str] = list(semantic_reasons)
    details: dict[str, Any] = {}
    source_type = _text(value.get("evidence_source_type"))
    if source_type not in requirements["source_types"]:
        reasons.append("source-type-not-accepted")

    identity_reason = _identity_reason(
        option_identity, value.get("evidence_identity"), requirements["identity_scope"]
    )
    if identity_reason:
        reasons.append(identity_reason)

    conditions = value.get("evidence_conditions")
    normalized_conditions = (
        {_text(key): item for key, item in conditions.items()}
        if isinstance(conditions, dict)
        else {}
    )
    missing_conditions = [
        key for key in requirements.get("required_conditions", [])
        if not _nonempty_text(normalized_conditions.get(_text(key)))
    ]
    if missing_conditions:
        reasons.append("required-condition-missing")
        details["missing_conditions"] = missing_conditions
    if requirements.get("require_revision") and not _nonempty_text(
        value.get("evidence_revision")
    ):
        reasons.append("revision-missing")
    if requirements.get("require_location") and not _nonempty_text(
        value.get("evidence_location")
    ):
        reasons.append("location-missing")
    conflicting = _unresolved_conflicts(value.get("evidence_conflicts"))
    if conflicting:
        reasons.append("unresolved-source-conflict")

    if not reasons:
        return value, None
    if any(reason not in REASON_CODES for reason in reasons):
        raise AssertionError("evidence reason escaped the closed vocabulary")
    return _adjusted_unknown(value, conflicting=conflicting), _gap(
        value, criterion_id, policy, evidence_status, evidence_source,
        reason_codes=reasons, conflicting=conflicting, details=details,
    )
