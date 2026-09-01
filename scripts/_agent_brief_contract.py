"""Deterministic scope contract shared by a decision and its agent brief."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_after_marker
except ModuleNotFoundError:
    from ._coverage_rules import parse_markdown_table_after_marker


CONTRACT_SCHEMA = "2"
EVIDENCE_POLICY = "no-invention-v1"
ROUTE_ASSIGNMENT_POLICY = "minimum-obligations-not-exclusive-v1"
SCOPE_SHARING_POLICY = "same-verified-contract-for-every-route-v1"
COVERAGE_FIELDS = (
    "Market",
    "New / used scope",
    "Product class",
    "Model-year range",
    "Channel set",
    "Price band",
    "Hard product constraints",
    "Buyer market code",
    "Search language",
    "Comparison currency",
    "International market set",
)
PLACEHOLDER = re.compile(r"\{\{[^{}]+\}\}|__[A-Z0-9][A-Z0-9_-]*__")


def _single_marker(content: str, pattern: str) -> str:
    matches = re.findall(pattern, content, flags=re.MULTILINE)
    return matches[0].strip() if len(matches) == 1 else ""


def _unique_field_table(content: str, marker: str) -> tuple[dict[str, str], list[str]]:
    result: dict[str, str] = {}
    duplicates: list[str] = []
    for row in parse_markdown_table_after_marker(content, marker):
        if len(row) != 2:
            continue
        field, value = (cell.strip() for cell in row)
        if field in result:
            duplicates.append(field)
        else:
            result[field] = value
    return result, duplicates


def _source_contract(
    decision_contract: str,
    state: str,
    agent_mode: str,
    profile: str,
) -> tuple[dict[str, str], list[str]]:
    issues: list[str] = []
    state_profile = _single_marker(state, r"research-purchase:profile=([a-z]+)")
    state_mode = _single_marker(state, r"research-purchase:agent-mode=([a-z-]+)")
    if state_profile != profile:
        issues.append("dispatch-source-profile-mismatch")
    if state_mode != agent_mode:
        issues.append("dispatch-source-mode-mismatch")

    mode_rows = [
        row for row in parse_markdown_table_after_marker(
            decision_contract, "agent-mode-choice"
        )
        if len(row) == 4 and row[0].strip()
    ]
    if len(mode_rows) != 1 or mode_rows[0][0].strip() != agent_mode:
        issues.append("dispatch-source-mode-choice-invalid")
    route_b_owner = mode_rows[0][1].strip() if len(mode_rows) == 1 else ""

    depth_rows = [
        row for row in parse_markdown_table_after_marker(
            decision_contract, "research-depth-plan"
        )
        if len(row) == 7 and row[1].strip().lower() == "yes"
    ]
    depth = depth_rows[0][0].strip() if len(depth_rows) == 1 else ""
    if not depth:
        issues.append("dispatch-source-depth-invalid")

    exact_unit = _single_marker(
        decision_contract,
        r"^- Product and exact unit of comparison:[ \t]*(\S.*?)[ \t]*$",
    )
    if not exact_unit:
        issues.append("dispatch-source-exact-unit-missing")

    coverage, duplicates = _unique_field_table(decision_contract, "coverage-contract")
    if duplicates:
        issues.append("dispatch-source-coverage-duplicate-field")
    missing_coverage = [field for field in COVERAGE_FIELDS if not coverage.get(field, "")]
    if missing_coverage:
        issues.append("dispatch-source-coverage-incomplete")

    budget_rows = [
        tuple(cell.strip() for cell in row)
        for row in parse_markdown_table_after_marker(
            decision_contract, "research-budget"
        )
        if len(row) == 6 and any(cell.strip() for cell in row)
    ]
    if not budget_rows or any(not all(row) for row in budget_rows):
        issues.append("dispatch-source-budget-invalid")

    route_contracts: dict[str, dict[str, str]] = {
        "true-independent": {
            "Primary route count": "2",
            "Route A owner": "isolated-agent",
            "Route A minimum lanes": "catalog, adjacent",
            "Route A prior-route visibility": "no-peer-results-before-merge",
            "Route B owner": route_b_owner,
            "Route B minimum lanes": "retail, experience",
            "Route B prior-route visibility": "no-peer-results-before-merge",
        },
        "sequential-rederivation": {
            "Primary route count": "2",
            "Route A owner": "same-model-first-pass",
            "Route A minimum lanes": "catalog, adjacent",
            "Route A prior-route visibility": "no-route-b-results",
            "Route B owner": route_b_owner,
            "Route B minimum lanes": "retail, experience",
            "Route B prior-route visibility": "no-route-a-results",
        },
        "single-pass": {
            "Primary route count": "1",
            "Route A owner": "coordinator",
            "Route A minimum lanes": "catalog, retail, experience, adjacent",
            "Route A prior-route visibility": "not-applicable",
        },
    }
    route_contract = route_contracts.get(agent_mode, {})
    if not route_contract:
        issues.append("dispatch-source-mode-unsupported")

    source = {
        "Contract schema": CONTRACT_SCHEMA,
        "Artifact profile": profile,
        "Agent mode": agent_mode,
        "Research depth": depth,
        "Exact unit of comparison": exact_unit,
        "Evidence policy": EVIDENCE_POLICY,
        "Route assignment policy": ROUTE_ASSIGNMENT_POLICY,
        "Scope sharing policy": SCOPE_SHARING_POLICY,
    }
    source.update(
        {f"Coverage: {field}": coverage.get(field, "") for field in COVERAGE_FIELDS}
    )
    source.update(route_contract)
    source.update(
        {
            f"Budget {index}": (
                f"{stage}; objects={objects}; sources-per-object={sources}; "
                f"total={total}; named-before-spending={named}; decision={decision_id}"
            )
            for index, (stage, objects, sources, total, named, decision_id)
            in enumerate(budget_rows, start=1)
        }
    )
    if any(PLACEHOLDER.search(value) for value in source.values() if value):
        issues.append("dispatch-source-placeholder")
    digest = hashlib.sha256(
        json.dumps(
            source, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()[:12].upper()
    expected = {
        "Contract schema": CONTRACT_SCHEMA,
        "Brief ID": f"BRIEF-{digest}",
        **{key: value for key, value in source.items() if key != "Contract schema"},
    }
    return expected, sorted(set(issues))


def render_dispatch_contract(
    decision_contract: str,
    state: str,
    agent_mode: str,
    profile: str,
) -> str:
    """Render the controlled brief section or refuse an incomplete source."""
    expected, issues = _source_contract(decision_contract, state, agent_mode, profile)
    if issues:
        raise ValueError("; ".join(issues))
    rows = "\n".join(f"| {field} | {value} |" for field, value in expected.items())
    return (
        "<!-- research-purchase:section=dispatch-contract -->\n"
        "## Verified dispatch contract\n\n"
        "| Field | Value |\n"
        "|---|---|\n"
        f"{rows}\n"
    )


def _legacy_brief_has_scope(agent_brief: str) -> bool:
    patterns = (
        r"^- `brief_id` / version:[ \t]*(\S.*?)[ \t]*$",
        r"^- Agent mode:[ \t]*(\S.*?)[ \t]*$",
        r"^- Product and market scope:[ \t]*(\S.*?)[ \t]*$",
        r"^- Exact unit of comparison:[ \t]*(\S.*?)[ \t]*$",
    )
    return all(_single_marker(agent_brief, pattern) for pattern in patterns)


def _enumeration_started(state: str) -> bool:
    for row in parse_markdown_table_after_marker(state, "write-checkpoints"):
        if len(row) == 6 and row[0].strip().startswith("E1 "):
            return row[1].strip() != "not-reached"
    return False


def validate_agent_brief_contract(
    decision_contract: str,
    state: str,
    agent_brief: str,
    agent_mode: str,
    profile: str,
) -> dict[str, Any]:
    """Compare the dispatch scope with the decisions it must reproduce."""
    expected, source_issues = _source_contract(
        decision_contract, state, agent_mode, profile
    )
    issues: list[str] = []
    warnings: list[str] = []
    refused_fields: list[str] = []
    contract_marker = "research-purchase:section=dispatch-contract" in agent_brief
    contract_required = "research-purchase:dispatch-contract-required=1" in agent_brief
    current, duplicates = _unique_field_table(agent_brief, "dispatch-contract")

    if duplicates:
        issues.append("dispatch-contract-duplicate-field")
    if not contract_marker or not current:
        if _legacy_brief_has_scope(agent_brief):
            warnings.extend(source_issues)
            warnings.append("dispatch-contract-legacy-unverified")
        elif contract_marker or contract_required or _enumeration_started(state):
            issues.extend(source_issues)
            issues.append("dispatch-contract-missing")
            refused_fields = list(expected)
        else:
            warnings.extend(source_issues)
            warnings.append("dispatch-contract-not-yet-materialized")
        return {
            "valid": not issues,
            "issues": sorted(set(issues)),
            "warnings": sorted(set(warnings)),
            "details": {
                "expected_fields": list(expected),
                "refused_fields": refused_fields,
                "expected_contract": expected,
                "received_contract": current,
                "migration": (
                    "legacy-populated" if _legacy_brief_has_scope(agent_brief)
                    else "required-not-materialized" if contract_required
                    else "missing-after-enumeration" if _enumeration_started(state)
                    else "not-yet-materialized"
                ),
            },
        }

    issues.extend(source_issues)
    for field, expected_value in expected.items():
        received = current.get(field, "")
        if not received:
            issues.append(f"dispatch-contract-field-missing:{field}")
            refused_fields.append(field)
            continue
        if PLACEHOLDER.search(received):
            issues.append(f"dispatch-contract-placeholder:{field}")
            refused_fields.append(field)
            continue
        if received != expected_value:
            label = field.removeprefix("Coverage: ")
            issue = (
                "dispatch-contract-brief-id-mismatch"
                if field == "Brief ID"
                else f"dispatch-contract-scope-mismatch:{label}"
            )
            issues.append(issue)
            refused_fields.append(field)

    unexpected = sorted(set(current) - set(expected))
    if unexpected:
        issues.append("dispatch-contract-unexpected-field")

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": {
            "expected_fields": list(expected),
            "refused_fields": refused_fields,
            "expected_contract": expected,
            "received_contract": current,
            "unexpected_fields": unexpected,
            "migration": "verified-contract",
        },
    }


def resolve_dispatch_binding(
    decision_contract: str,
    state: str,
    agent_brief: str,
    agent_mode: str,
    profile: str,
) -> dict[str, Any]:
    """Return the brief identity and route obligations a merge may trust.

    A verified contract carries machine-readable route obligations. A populated
    legacy brief predates them, so it can bind reports to its recorded brief ID
    but may not be retroactively credited with obligations it never stated.
    Every other migration state is unsafe for dispatch and therefore unsafe for
    merge.
    """
    report = validate_agent_brief_contract(
        decision_contract, state, agent_brief, agent_mode, profile
    )
    migration = str(report.get("details", {}).get("migration", ""))
    if not report.get("valid"):
        raise ValueError(
            "dispatch-contract-invalid:" + ",".join(report.get("issues", []))
        )

    if migration == "legacy-populated":
        raw_id = _single_marker(
            agent_brief,
            r"^- `brief_id` / version:[ \t]*([A-Z][A-Z0-9-]*)(?:\s|/|$)",
        )
        if not raw_id:
            raise ValueError("dispatch-contract-legacy-brief-id-invalid")
        return {
            "brief_id": raw_id,
            "migration": migration,
            "agent_mode": agent_mode,
            "required_route_lanes": [],
        }

    if migration != "verified-contract":
        raise ValueError(f"dispatch-contract-not-mergeable:{migration or 'unknown'}")
    current = report["details"]["received_contract"]
    brief_id = str(current.get("Brief ID", ""))
    try:
        route_count = int(str(current.get("Primary route count", "")))
    except ValueError as exc:
        raise ValueError("dispatch-contract-route-count-invalid") from exc
    required_route_lanes: list[list[str]] = []
    for index in range(route_count):
        label = chr(ord("A") + index)
        raw_lanes = str(current.get(f"Route {label} minimum lanes", ""))
        lanes = [lane.strip() for lane in raw_lanes.split(",") if lane.strip()]
        if not lanes:
            raise ValueError(f"dispatch-contract-route-{label.lower()}-lanes-missing")
        required_route_lanes.append(lanes)
    return {
        "brief_id": brief_id,
        "migration": migration,
        "agent_mode": agent_mode,
        "required_route_lanes": required_route_lanes,
    }
