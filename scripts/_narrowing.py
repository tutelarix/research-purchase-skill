"""Rules for append-only iterative narrowing rounds."""

from __future__ import annotations

import re
import hashlib
import traceback
from pathlib import Path
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_after_marker
    from _choice_semantics import (
        validate_finalist_count_choice, validate_list_selection,
        validate_narrowing_requests, validate_profile_draft,
    )
except ModuleNotFoundError:
    from ._coverage_rules import parse_markdown_table_after_marker
    from ._choice_semantics import (
        validate_finalist_count_choice, validate_list_selection,
        validate_narrowing_requests, validate_profile_draft,
    )


REOPEN_SCOPE = {
    "presentation": (),
    "list-cut": ("E5",),
    "scoring": ("E4", "E5"),
    "evidence": ("E3", "E5"),
    "coverage": ("E2", "E3", "E4", "E5"),
}
ROUND_ID = re.compile(r"research-purchase:id=user-narrowing-r(\d{2})")
ROUND_MARKER = re.compile(r"research-purchase:round=r(\d{2})")
DECISION_ID = re.compile(r"^###\s+(D-\d{3,})\b", re.MULTILINE)


def _round_block(content: str, number: int) -> str:
    markers = list(ROUND_MARKER.finditer(content))
    match = next((item for item in markers if int(item.group(1)) == number), None)
    if match is None:
        return ""
    following = next((item for item in markers if item.start() > match.start()), None)
    if len(markers) == 1 or match is markers[0]:
        start = 0
    else:
        start = content.rfind("\n", 0, match.start()) + 1
    end = content.rfind("\n", 0, following.start()) + 1 if following else len(content)
    return content[start:end]


def round_digest(content: str, number: int) -> str:
    canonical_block = _round_block(content, number).rstrip() + "\n"
    return "sha256:" + hashlib.sha256(canonical_block.encode("utf-8")).hexdigest()[:12]


def classify_reopen_scope(change_kind: str) -> tuple[str, ...]:
    if change_kind not in REOPEN_SCOPE:
        raise ValueError(f"Unknown narrowing impact kind: {change_kind}")
    return REOPEN_SCOPE[change_kind]


def _marker(content: str, name: str) -> list[str]:
    return re.findall(
        # `[^>\\n]`, not `[^>]`: a negated class matches a newline, so an unclosed
        # marker used to run on and swallow whole lines into one marker value.
        rf"^[ \t\r]*<!--[ \t\r]*research-purchase:{re.escape(name)}=([^>\n]*?)[ \t\r]*-->[ \t\r]*$",
        content,
        re.MULTILINE,
    )


def validate_narrowing_review(files: dict[str, str], decision_log: str) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    rounds: dict[int, str] = {}
    duplicates: list[int] = []
    for content in files.values():
        id_matches = ROUND_ID.findall(content)
        if not id_matches:
            continue
        marker_numbers = [int(item) for item in ROUND_MARKER.findall(content)]
        if not marker_numbers:
            marker_numbers = [int(id_matches[0])]
        for number in marker_numbers:
            if number in rounds:
                duplicates.append(number)
            rounds[number] = content
    numbers = sorted(rounds)
    if not numbers or numbers != list(range(1, max(numbers) + 1)):
        issues.append("narrowing-round-sequence-gap")
    if duplicates:
        issues.append("narrowing-round-duplicate")

    missing_actions: list[int] = []
    missing_observations: list[int] = []
    invalid_treatments: list[int] = []
    treatments: dict[int, str] = {}
    allowed_treatments = {"narrative-only", "criterion-candidate", "scoring-criterion"}
    for number, content in rounds.items():
        actions = [item.strip() for item in _marker(content, "viewing-action") if item.strip()]
        observations = [item.strip() for item in _marker(content, "user-observation") if item.strip()]
        values = [item.strip() for item in _marker(content, "observation-treatment")]
        if not actions:
            missing_actions.append(number)
        if not observations:
            missing_observations.append(number)
        if len(values) != 1 or values[0] not in allowed_treatments:
            invalid_treatments.append(number)
        else:
            treatments[number] = values[0]
    if missing_actions:
        issues.append("narrowing-round-viewing-action-missing")
    if missing_observations:
        issues.append("narrowing-round-user-observation-missing")
    if invalid_treatments:
        issues.append("narrowing-round-treatment-invalid")

    # Section D, and it runs BEFORE the round-record loop below.
    # R12 appended it after that loop, which raises on the third pilot's
    # project -- the open fault at `_narrowing.py:212` -- so on the only real
    # project we have, none of these four readers was ever reached. A reader
    # standing behind an uncaught crash is a reader that does not exist.
    # The fault itself is out of scope and untouched; nothing here depends on
    # the records that loop reads.
    # The shortlist document carries the three records about how the list was
    # built; the round documents carry what the buyer asked for.
    shortlist = next(
        (text for text in files.values() if "research-purchase:id=shortlist" in text), ""
    )
    count_issues, count_warnings, count_details = validate_finalist_count_choice(shortlist)
    profile_issues, profile_warnings, profile_details = validate_profile_draft(shortlist)
    selection_issues, selection_warnings, selection_details = validate_list_selection(
        shortlist
    )
    request_issues, request_warnings, request_details = validate_narrowing_requests(
        rounds.values()
    )
    issues.extend(count_issues)
    issues.extend(profile_issues)
    issues.extend(selection_issues)
    issues.extend(request_issues)
    warnings.extend(count_warnings)
    warnings.extend(profile_warnings)
    warnings.extend(selection_warnings)
    warnings.extend(request_warnings)


    rows = parse_markdown_table_after_marker(decision_log, "narrowing-rounds")
    records: dict[int, list[str]] = {}
    invalid_records: list[list[str]] = []
    for row in rows:
        if len(row) != 14:
            invalid_records.append(row)
            continue
        try:
            number = int(row[0])
        except ValueError:
            invalid_records.append(row)
            continue
        records[number] = [cell.strip() for cell in row]
    if invalid_records:
        issues.append("narrowing-round-record-invalid")
    if set(records) != set(rounds):
        issues.append("narrowing-round-record-missing")

    reopen_errors: list[int] = []
    scoring_errors: list[int] = []
    decision_errors: list[int] = []
    profile_loss_errors: list[int] = []
    profile_enumeration_errors: list[int] = []
    digest_errors: list[int] = []
    confirmed_decisions = set(DECISION_ID.findall(decision_log))
    prior_profiles: set[str] | None = None
    record_order = [int(row[0]) for row in rows if len(row) == 14 and row[0].isdigit()]
    if record_order != sorted(record_order):
        issues.append("narrowing-round-record-order-invalid")
    prior_all_unenumerated = False
    # R13-F6/F7.  The loop below raises on the third pilot's project -- the open
    # fault at `_narrowing.py:212`, which every work order since R8 has put out
    # of scope. Moving section D above it made the four D readers run; it did not
    # make their answers reachable, because the whole command still died before
    # printing anything. So the crash is contained here exactly as R8 contained
    # the phase walk's: named as an issue, invalidating the report, and leaving
    # everything already computed readable. The fault is not fixed and is not
    # hidden.
    try:
        for number in sorted(records):
            row = records[number]
            impact = row[1]
            if impact not in REOPEN_SCOPE:
                reopen_errors.append(number)
                continue
            reopened = tuple(item.strip() for item in row[2].split(",") if item.strip() and item.strip() != "none")
            required = REOPEN_SCOPE[impact]
            if any(item not in reopened for item in required):
                reopen_errors.append(number)
            elif any(item not in required for item in reopened) and row[12].lower() in {"", "none"}:
                reopen_errors.append(number)
            try:
                cb, ca, wb, wa = map(int, row[3:7])
            except ValueError:
                scoring_errors.append(number)
                continue
            treatment = treatments.get(number)
            if treatment == "narrative-only" and (cb != ca or wb != wa):
                scoring_errors.append(number)
            if treatment == "scoring-criterion" and not (
                ca > cb and wa > wb and re.fullmatch(r"D-\d{3,}", row[7])
            ):
                scoring_errors.append(number)
            versions_changed = ca > cb or wa > wb
            if versions_changed and row[7] not in confirmed_decisions:
                decision_errors.append(number)
            current_all_relevant = row[9].strip().lower() == "all relevant"
            was_all_unenumerated = prior_all_unenumerated
            current_profiles = {
                item.strip() for item in row[9].split(",")
                if item.strip() and item.strip().lower() not in {"none", "all relevant"}
            }
            declared_lost = {
                item.strip() for item in row[10].split(",")
                if item.strip() and item.strip().lower() not in {"none", "enumerated"}
            }
            if current_all_relevant:
                derived_lost = set()
                if prior_profiles is None:
                    prior_all_unenumerated = True
                    current_profiles = set()
                else:
                    current_profiles = prior_profiles
            elif prior_all_unenumerated:
                derived_lost = set()
                if row[10].strip().lower() != "enumerated" or row[11] not in confirmed_decisions:
                    profile_enumeration_errors.append(number)
            else:
                derived_lost = (prior_profiles - current_profiles) if prior_profiles is not None else set()
            if current_all_relevant:
                loss_mismatch = bool(declared_lost)
            elif was_all_unenumerated:
                loss_mismatch = False
            else:
                loss_mismatch = derived_lost != declared_lost
            if loss_mismatch or (derived_lost and row[11] not in confirmed_decisions):
                profile_loss_errors.append(number)
            prior_profiles = current_profiles
            if not current_all_relevant:
                prior_all_unenumerated = False
            # R16-1, diagnosed rather than guessed. The three candidate causes
            # were: the log is wrong, the note is missing, or the parser cannot
            # see a note that exists. Measured on the third pilot, none of them
            # is true -- point the gate at the project and the log is right, the
            # note is there, and the walk completes. The crash happened only
            # when the gate was pointed at `90 — Agent workspace`, a SUBFOLDER
            # of the project, where the buyer-facing round note is by design not
            # present. So the fault is here: a record whose note is absent is a
            # state this loop has already named `narrowing-round-record-missing`
            # two dozen lines up, and then it indexed `rounds[number]` anyway.
            #
            # Digest a round that exists; say nothing about one that does not,
            # because the missing note is already reported and reporting it
            # twice as a digest mismatch would name the wrong fault.
            note = rounds.get(number)
            if note is None:
                continue
            if row[13] != round_digest(note, number):
                digest_errors.append(number)
    except Exception as error:  # noqa: BLE001 -- a crash is a finding, not an exit
        trace = traceback.extract_tb(error.__traceback__)
        where = (
            f"{Path(trace[-1].filename).name}:{trace[-1].lineno}"
            if trace else "unknown"
        )
        issues.append(f"narrowing-round-walk-crashed:{where}")
        details_walk_error = f"{error.__class__.__name__}: {error}"
    else:
        details_walk_error = ""
    if reopen_errors:
        issues.append("narrowing-reopen-scope-invalid")
    if scoring_errors:
        issues.append("narrowing-scoring-version-not-advanced")
    if decision_errors:
        issues.append("narrowing-scoring-decision-missing")
    if profile_loss_errors:
        issues.append("narrowing-profile-loss-without-decision")
    if profile_enumeration_errors:
        issues.append("narrowing-profile-enumeration-needs-decision")
    if digest_errors:
        issues.append("narrowing-round-digest-mismatch")

    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "details": {
            **count_details,
            **profile_details,
            **selection_details,
            **request_details,
            "round_numbers": numbers,
            "round_count": len(numbers),
            "missing_viewing_actions": missing_actions,
            "missing_user_observations": missing_observations,
            "invalid_treatments": invalid_treatments,
            "reopen_scope_errors": reopen_errors,
            "scoring_version_errors": scoring_errors,
            "decision_errors": decision_errors,
            "profile_loss_errors": profile_loss_errors,
            "profile_enumeration_errors": profile_enumeration_errors,
            "digest_errors": digest_errors,
            "narrowing_round_walk_error": details_walk_error,
        },
    }
