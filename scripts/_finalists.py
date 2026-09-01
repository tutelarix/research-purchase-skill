"""Validate canonical finalist research and localized buyer cards."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

try:
    from _coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from _choice_semantics import validate_finalist_availability
except ModuleNotFoundError:
    from ._coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from ._choice_semantics import validate_finalist_availability


REQUIRED_SLOTS = {
    "best-fit", "advantages", "tradeoffs", "cost", "experience-character",
    "risks", "inspect", "switch-condition",
    # E1. The buyer likes the format and the brevity, and that stays; what was
    # missing is the evidence itself. A block with nothing in it is written as
    # "looked, did not find" -- it never simply disappears, because a card that
    # drops an empty block cannot be told from a card nobody looked for.
    "reviews-found", "owner-reports", "shown-versus-said",
}
#: E1's evidence index, in the canonical note rather than the readable card.
EVIDENCE_KINDS = {"review", "owner-report"}
#: What separates a demonstration from a claim, which is the distinction the
#: buyer asked to see kept apart.
EVIDENCE_WITNESS = {"shown", "said"}
NOT_FOUND = {"looked-not-found", "looked, did not find"}
CARD_PATTERN = re.compile(
    r"^\s*<!--\s*research-purchase:finalist-card=([^|\s]+)\|([^\s]+)\s*-->\s*$",
    re.MULTILINE,
)
TERMINAL = {"checked", "gap", "not-applicable"}
DECISION_ID = re.compile(r"^###\s+(D-\d{3,})\b", re.MULTILINE)
TESTIMONY_LABELS = {
    "measurement", "demonstration", "reviewer-opinion",
    "advertising-claim", "personal-impression",
}


def validate_evidence_index(
    technical: str, finalists: list[str]
) -> tuple[list[str], list[str], dict[str, Any]]:
    """E1: the reviews behind a card, each with its link, channel and date.

    The card carries conclusions and the buyer likes it that way. What he could
    not do was check any of them: a card said a tent was praised for its poles
    and nothing said by whom, where, or when. This is the index the card's
    blocks are written from, and an empty result is a row saying so rather than
    a block that quietly disappears.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        technical, "finalist-evidence"
    )
    issues: list[str] = []
    warnings: list[str] = []
    live_finalists = [str(item).strip() for item in finalists if str(item).strip()]
    if not header:
        # R15-F1. This warned, so every project that existed before the rule --
        # the third pilot included -- sat in exactly the state the rule was
        # written for and heard nothing. Worse, the same round that wrote
        # "a rule that keys on absence sleeps on every project made from it"
        # over F1's budget check then keyed this one on absence. The resource
        # here is a finalist: once one is recorded, the sources behind its card
        # are owed. A project with no finalists yet owes nothing.
        if live_finalists:
            issues.append(
                "finalist-evidence-index-missing:" + ",".join(live_finalists)
            )
        else:
            warnings.append("finalist-evidence-index-absent")
        return issues, warnings, {
            "evidence_rows": 0, "finalists_without_evidence": live_finalists,
            "evidence_rows_incomplete": [],
        }
    # R15-F7: the join key is `Model key`, the identifier every other finalist
    # table in this note uses. The header asked for `Model/SKU` while the reader
    # compared model keys, so an agent writing what the header asked for was
    # refused on every finalist -- and this reader had never once accepted a
    # real record, including in the input its own measurement called `given`.
    required = ["model key", "kind", "link", "channel", "date", "shown or said"]
    if [name.strip().casefold() for name in header] != required:
        return ["finalist-evidence-header-invalid"], warnings, {
            "evidence_rows": 0, "finalists_without_evidence": [],
        }
    live = [row for row in rows if len(row) == len(header) and row[0].strip()]
    incomplete: list[str] = []
    covered: set[str] = set()
    for row in live:
        model, kind, link, channel, date, witness = (cell.strip() for cell in row)
        covered.add(model)
        # E6-1: read the marker in the KIND column only. Accepting it in the
        # link column freed a row that still called itself a review -- a review
        # that exists, with `looked-not-found` where its URL should be, is a
        # source nobody can reach wearing the words for a source nobody found.
        if kind.casefold() in NOT_FOUND:
            # "Looked, did not find" is a complete answer and needs no link.
            continue
        if kind not in EVIDENCE_KINDS or witness not in EVIDENCE_WITNESS:
            incomplete.append(model)
        elif not link or not channel or not date:
            # A conclusion the buyer cannot walk back to its source is the thing
            # this item exists to stop shipping.
            incomplete.append(model)
    missing = [model for model in live_finalists if model not in covered]
    if incomplete:
        issues.append("finalist-evidence-row-incomplete:" + ",".join(sorted(set(incomplete))))
    if missing:
        issues.append("finalist-evidence-missing:" + ",".join(missing))
    return issues, warnings, {
        "evidence_rows": len(live),
        "finalists_without_evidence": missing,
        "evidence_rows_incomplete": sorted(set(incomplete)),
    }


def validate_finalist_research(
    technical: str, user_view: str, agent_mode: str, decision_log: str = ""
) -> dict[str, Any]:
    issues: list[str] = []
    records = parse_markdown_table_after_marker(technical, "finalist-records")
    finalists: list[str] = []
    invalid_records: list[list[str]] = []
    for row in records:
        if len(row) != 12 or not all(cell.strip() for cell in row):
            invalid_records.append(row)
            continue
        finalists.append(row[0].strip())
    if not finalists or invalid_records:
        issues.append("finalist-record-invalid")

    cards: dict[str, set[str]] = {}
    for model, slot in CARD_PATTERN.findall(user_view):
        cards.setdefault(model, set()).add(slot)
    missing_slots = {
        model: sorted(REQUIRED_SLOTS - cards.get(model, set()))
        for model in finalists
        if REQUIRED_SLOTS - cards.get(model, set())
    }
    if missing_slots:
        issues.append("finalist-user-card-slot-missing")

    testimony_rows = parse_markdown_table_after_marker(technical, "experience-testimony")
    invalid_testimony: list[list[str]] = []
    invalid_treatments: list[str] = []
    scoring_errors: list[str] = []
    decision_errors: list[str] = []
    confirmed_decisions = set(DECISION_ID.findall(decision_log))
    testimony_models: set[str] = set()
    for row in testimony_rows:
        if len(row) != 14:
            invalid_testimony.append(row)
            continue
        values = [cell.strip() for cell in row]
        model, _, text, quote_kind, source_type, source, checked, label, treatment = values[:9]
        if not all((model, text, quote_kind, source_type, source, checked, label)):
            invalid_testimony.append(row)
            continue
        if quote_kind not in {"quote", "paraphrase"} or label not in TESTIMONY_LABELS:
            invalid_testimony.append(row)
            continue
        testimony_models.add(model)
        if treatment not in {"narrative-only", "criterion-candidate", "scoring-criterion"}:
            invalid_treatments.append(model)
            continue
        try:
            cb, ca, wb, wa = map(int, values[9:13])
        except ValueError:
            invalid_testimony.append(row)
            continue
        if treatment == "narrative-only" and (cb != ca or wb != wa):
            scoring_errors.append(model)
        if treatment == "scoring-criterion" and not (
            ca > cb and wa > wb and re.fullmatch(r"D-\d{3,}", values[13])
        ):
            scoring_errors.append(model)
        if (ca > cb or wa > wb) and values[13] not in confirmed_decisions:
            decision_errors.append(model)
    if invalid_testimony:
        issues.append("finalist-testimony-row-invalid")
    if invalid_treatments:
        issues.append("finalist-testimony-treatment-invalid")
    if scoring_errors:
        issues.append("finalist-testimony-scoring-not-approved")
    if decision_errors:
        issues.append("finalist-testimony-decision-missing")
    if set(finalists) - testimony_models:
        issues.append("finalist-experience-evidence-missing")

    route_rows = parse_markdown_table_after_marker(technical, "finalist-route-coverage")
    routes: dict[str, set[str]] = {model: set() for model in finalists}
    route_errors: list[list[str]] = []
    independence_claims: list[str] = []
    route_status_counts: Counter[str] = Counter()
    for row in route_rows:
        if len(row) != 7 or not all(cell.strip() for cell in row):
            route_errors.append(row)
            continue
        model, route, evidence_type, status, reason, checked, independent = (
            cell.strip() for cell in row
        )
        if status not in TERMINAL or evidence_type not in {"video", "written"} or independent.lower() not in {"true", "false"}:
            route_errors.append(row)
            continue
        routes.setdefault(model, set()).add(evidence_type)
        route_status_counts[status] += 1
        if independent.lower() == "true":
            independence_claims.append(model)
    missing_routes = {
        model: sorted({"video", "written"} - routes.get(model, set()))
        for model in finalists
        if {"video", "written"} - routes.get(model, set())
    }
    if route_errors:
        issues.append("finalist-route-row-invalid")
    if missing_routes:
        issues.append("finalist-route-missing")
    disclosure_match = re.search(
        r"^- Sequential limitation:[ \t\r]*(.*?)[ \t\r]*$", technical, re.MULTILINE
    )
    if agent_mode == "sequential-rederivation" and (
        not disclosure_match or not disclosure_match.group(1)
    ):
        issues.append("finalist-sequential-limit-undisclosed")
    if agent_mode in {"single-pass", "sequential-rederivation"} and independence_claims:
        issues.append("finalist-route-independence-claim")
        if agent_mode == "single-pass":
            issues.append("finalist-single-pass-independence-claim")

    deltas = parse_markdown_table_after_marker(technical, "coordinator-deltas")
    delta_keys: list[tuple[str, str]] = []
    invalid_deltas: list[list[str]] = []
    for row in deltas:
        if len(row) != 5 or not all(cell.strip() for cell in row):
            invalid_deltas.append(row)
            continue
        if row[4].strip() != "targeted":
            invalid_deltas.append(row)
        delta_keys.append((row[0].strip(), row[1].strip()))
    deltas_per_model = Counter(model for model, _ in delta_keys)
    if invalid_deltas or any(count > 1 for count in Counter(delta_keys).values()) or any(count > 3 for count in deltas_per_model.values()):
        issues.append("finalist-coordinator-delta-unbounded")

    evidence_issues, evidence_warnings, evidence_details = validate_evidence_index(
        technical, finalists
    )
    issues.extend(evidence_issues)

    warnings = ["finalist-route-gaps-visible"] if route_status_counts["gap"] else []
    warnings.extend(evidence_warnings)

    # D5 -- A8 from the finalist side.  The four states already existed and the
    # card the buyer reads never carried one.
    availability_issues, availability_warnings, availability_details = (
        validate_finalist_availability(technical, finalists)
    )
    issues.extend(availability_issues)
    warnings.extend(availability_warnings)

    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "details": {
            "finalists": finalists,
            "missing_user_card_slots": missing_slots,
            "missing_routes": missing_routes,
            "invalid_testimony_rows": invalid_testimony,
            "testimony_scoring_errors": scoring_errors,
            "testimony_decision_errors": decision_errors,
            "coordinator_delta_count": len(deltas),
            "route_status_counts": {status: route_status_counts[status] for status in sorted(TERMINAL)},
            **availability_details,
            **evidence_details,
        },
    }
