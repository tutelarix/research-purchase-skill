"""Validate source authority, strength conflicts, and hard-constraint confirmation."""

from __future__ import annotations

import re
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_after_marker
except ModuleNotFoundError:
    from ._coverage_rules import parse_markdown_table_after_marker


AUTHORITIES = {"user-stated", "user-approved-document", "agent-proposed"}
SOURCE_STRENGTHS = {"hard", "soft", "bonus", "not-considered"}


def _decision_user_words(decision_log: str) -> dict[str, str]:
    words: dict[str, str] = {}
    for decision_id, whole in _decision_blocks(decision_log).items():
        block = whole.split("\n", 1)[1] if "\n" in whole else ""
        user_words = re.search(
            r"research-purchase:field=user-words\s*-->\s*\n"
            # `[^:\\n]`, never `[^:]`: a negated class matches a newline too, so
            # a label line carrying no colon used to run on into the next field
            # and return the agent's own `Normalized decision:` as the buyer's
            # words.  Every one-line field is read from its own line.
            r"-[ \t\r]*User['’]s words[^:\n]*:[ \t\r]*(.+?)[ \t\r]*$",
            block,
            re.IGNORECASE | re.MULTILINE,
        )
        if user_words and user_words.group(1).strip():
            words[decision_id] = user_words.group(1).strip()
    return words


def named_criteria_of_active_decisions(decision_log: str) -> set[str]:
    """Criterion IDs that decisions still standing continue to name.

    `H-###` is a shared namespace: a working hypothesis carries its own
    `### H-###` record in the same log and is not a requirement, so those are
    excluded.  Everything left is a criterion an active decision speaks about,
    and it has to still exist -- deleting a requirement row and re-adding the
    same requirement under a fresh ID was a way to drop an elicited strength,
    its authority and its buyer words in one move, leaving nothing dangling.
    """
    hypotheses = set(re.findall(r"^###\s+(H-\d{3,})\b", decision_log, re.MULTILINE))
    named: set[str] = set()
    for block in _decision_blocks(decision_log).values():
        status = re.search(r"^-[ \t\r]*Status:[ \t\r]*(\S+)", block, re.MULTILINE)
        if status and status.group(1).strip() != "active":
            continue
        named |= set(re.findall(r"H-\d{3,}", block))
    return named - hypotheses


def decision_user_words(decision_log: str) -> dict[str, str]:
    """The buyer's own words per decision ID, for readers outside this module."""
    return _decision_user_words(decision_log)


DECISION_STATUSES = {"active", "superseded", "revoked", "exception"}


def _decision_blocks(decision_log: str) -> dict[str, str]:
    """A decision block ends at the next decision **or at the next section**.

    Without the second boundary the last decision in the log swallows every
    following section, so the source-item and criterion-strength tables get
    read as if that decision had named every ID in them.
    """
    blocks: dict[str, str] = {}
    matches = list(re.finditer(r"^###\s+(D-\d{3,})\b", decision_log, re.MULTILINE))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(decision_log)
        section = decision_log.find(
            "<!-- research-purchase:section=", match.end()
        )
        if 0 <= section < end:
            end = section
        blocks[match.group(1)] = decision_log[match.start() : end]
    return blocks


def validate_decision_supersession(decision_log: str) -> dict[str, Any]:
    """An append-only ledger is honest about history and can still lie about conclusions.

    The prefix seal proves a recorded decision was not rewritten.  Nothing
    stopped a later entry from quietly overturning it, so superseding is made
    an act with the same evidence the original needed.
    """
    issues: list[str] = []
    blocks = _decision_blocks(decision_log)
    words = _decision_user_words(decision_log)
    statuses: dict[str, str] = {}
    supersedes: dict[str, list[str]] = {}
    declared_clear: dict[str, set[str]] = {}
    mentions: dict[str, set[str]] = {}
    for decision_id, block in blocks.items():
        status = re.search(r"^-[ \t\r]*Status:[ \t\r]*(\S+)", block, re.MULTILINE)
        statuses[decision_id] = status.group(1).strip() if status else ""
        if statuses[decision_id] and statuses[decision_id] not in DECISION_STATUSES:
            issues.append("decision-status-invalid")
        # `[ \t\r]*`, never `\\s*`: `\\s` matches a newline, so an empty field used to
        # eat the line break and read the line below as its own value.  A block
        # with an empty `Links / supersedes:` above `- Superseding decision:
        # D-019` then declared that it superseded D-019 -- the exact opposite of
        # what the log said.  Every one-line field here is read from its own line.
        links_text = links.group(1) if (links := re.search(
            r"^-[ \t\r]*Links / supersedes:[ \t\r]*(.*)$", block, re.MULTILINE
        )) else ""
        declared_clear[decision_id] = set(
            re.findall(r"no-supersede:\s*(D-\d{3,})", links_text)
        )
        supersedes[decision_id] = [
            item for item in re.findall(r"D-\d{3,}", links_text)
            if item != decision_id and item not in declared_clear[decision_id]
        ]
        mentions[decision_id] = set(re.findall(r"H-\d{3,}", block))

    superseded_by: dict[str, list[str]] = {}
    for decision_id, named in supersedes.items():
        for target in named:
            if target not in blocks:
                issues.append("decision-supersedes-unknown")
                continue
            superseded_by.setdefault(target, []).append(decision_id)
            if statuses.get(target) == "active":
                issues.append("superseded-decision-still-active")
            if words.get(target) and is_placeholder_user_words(
                words.get(decision_id, "")
            ):
                # Reversing something the buyer said in their own words needs
                # the buyer's words again, exactly as recording it did -- and a
                # dash or `n/a` is the absence of words wearing their shape.
                issues.append("supersede-without-fresh-user-words")

    for decision_id, status in statuses.items():
        if status in {"superseded", "revoked"} and not superseded_by.get(decision_id):
            issues.append("superseded-decision-without-successor")

    # The four rules above bind only an honest writer: they police a reversal
    # that is dressed as one.  A later decision about the same criterion that
    # simply says something else, with no `Links / supersedes:` line, satisfied
    # all of them.  Declaring the relationship is now the writer's job -- either
    # it supersedes the earlier active decision, or it says `no-supersede: D-###`.
    contradictions: list[str] = []
    order = list(blocks)
    for index, later in enumerate(order):
        for earlier in order[:index]:
            if not (mentions.get(later, set()) & mentions.get(earlier, set())):
                continue
            if statuses.get(earlier) != "active":
                continue
            # Declared against THIS decision, never against some other one that
            # merely shares the criterion: superseding a stale note the agent
            # wrote itself must not buy a free pass to contradict the buyer.
            # The honest reversal declares each earlier active decision about the
            # criterion -- `D-###` for the ones it overturns, `no-supersede:
            # D-###` for the ones it leaves standing.
            if earlier in supersedes.get(later, []) or earlier in declared_clear.get(later, set()):
                continue
            # `issues` is deduped, so ten missing declarations and one look
            # identical there.  The pairs go in `details` so a writer who got
            # most of it right can see which declaration is missing.
            contradictions.append(f"{later} vs {earlier}")
            issues.append("decision-contradiction-undeclared")

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "decisions": len(blocks),
            "supersession_links": sum(len(v) for v in supersedes.values()),
            "superseded_decisions": len(superseded_by),
            "undeclared_contradictions": contradictions,
        },
    }


# ASCII only: this package is English.  Localised placeholders such as a
# two-word "not stated" are rejected by the word-count rule below rather than
# by an unmaintainable list of phrases in every project language.
PLACEHOLDER_WORDS = {"n/a", "na", "none", "tbd", "todo", "unknown", "not stated"}


def is_placeholder_user_words(value: str) -> bool:
    """A weaker test than `is_substantive_user_words`, for confirmations.

    A fresh confirmation can legitimately be a short answer -- the buyer says
    "standard" and means it.  What it can never be is a dash or a stock
    placeholder, so this rejects only the degenerate cases and leaves the
    three-word rule to the reopen authority, which should be a sentence.
    """
    text = value.strip().strip("()[]\"'“”«»").strip()
    if text.casefold() in PLACEHOLDER_WORDS:
        return True
    return not [word for word in re.split(r"\W+", text, flags=re.UNICODE) if word]


def is_substantive_user_words(value: str) -> bool:
    """Whether a `user-words` field carries a quotation rather than a placeholder.

    Non-emptiness was the whole test, and the decision-log reference tells the
    agent to leave the field empty rather than reconstruct words -- so an agent
    following house style writes a dash and clears the bar.
    """
    text = value.strip().strip("()[]\"'“”«»").strip()
    if text.casefold() in PLACEHOLDER_WORDS:
        return False
    words = [word for word in re.split(r"\W+", text, flags=re.UNICODE) if word]
    return len(words) >= 3 and sum(len(word) for word in words) >= 10


#: F3. The agent twice started work on a conditional remark. A reader cannot see
#: a message that was or was not sent, so it cannot enforce "propose, then do" --
#: but it can see the one artefact the mistake leaves behind: a decision whose
#: recorded buyer words are the buyer thinking aloud rather than agreeing.
#: Closed list, both languages, because guessing at intent is what produced the
#: fault in the first place.
#: Softeners are deliberately NOT here. "I think we can drop the vestibule --
#: let's go by overall size, I'll check the finalists by hand" is a decision
#: wearing a polite prefix, and the third pilot's `D-030` is exactly that. A
#: first draft of this list flagged it, which is the R13 lesson arriving again:
#: a rule built for a real fault must not fire on its lookalike. What stays are
#: constructions that suspend the statement rather than soften it.
CONDITIONAL_MARKERS = (
    "maybe", "perhaps", "probably", "what if", "i wonder",
    "we could", "you could", "one could", "might be worth",
    "i was thinking", "if we wanted", "in principle",
    # \u043c\u043e\u0436\u043b\u0438\u0432\u043e (perhaps), \u043c\u0430\u0431\u0443\u0442\u044c (probably)
    "\u043c\u043e\u0436\u043b\u0438\u0432\u043e", "\u043c\u0430\u0431\u0443\u0442\u044c",
    # \u043c\u043e\u0436\u043d\u0430 \u0431\u0443\u043b\u043e \u0431 (one could have),
    # \u044f\u043a\u0431\u0438 (if only)
    "\u043c\u043e\u0436\u043d\u0430 \u0431\u0443\u043b\u043e \u0431", "\u044f\u043a\u0431\u0438",
)


def is_conditional_user_words(value: str) -> bool:
    """Whether a quotation is the buyer wondering rather than the buyer deciding."""
    text = " ".join(str(value or "").casefold().split())
    return any(marker in text for marker in CONDITIONAL_MARKERS)


def validate_decision_authority(decision_log: str) -> dict[str, Any]:
    """F3, in the one place the mistake leaves a trace -- and it only names it.

    Be exact about what this is, because the last three section audits each
    caught an item labelled enforced that was not.

    **Not enforced, and not enforceable by anything in this package:** that the
    agent said what it was about to do and waited for an answer. No file records
    a message that was never sent. That half is instruction and lives in
    `SKILL.md`.

    **Not enforced either:** whether a particular sentence was permission.
    "I think we can drop the vestibule" is a decision; "I would probably choose
    between these two, if we stop looking" is not; and no regex should be the
    one to tell them apart. This *names* the decisions whose recorded words read
    as suspended rather than settled, as a warning, so a person can look.

    **Enforced:** nothing here. The warning is the whole of it.
    """
    conditional = sorted(
        decision_id
        for decision_id, words in decision_user_words(decision_log).items()
        if words and is_conditional_user_words(words)
    )
    warnings = (
        [f"decision-authority-may-be-conditional:{','.join(conditional)}"]
        if conditional else []
    )
    return {
        "valid": True,
        "issues": [],
        "warnings": warnings,
        "details": {"conditional_decisions": conditional},
    }


def validate_reopen_authority(
    decision_log: str, decision_id: str, phase: str
) -> dict[str, Any]:
    """Reopening is a stronger act than adding a hard constraint.

    A hard constraint needs a separate, criterion-specific confirmation in the
    buyer's own words.  Reopening rewrites sealed history, and used to need
    only an ID that existed in a log the agent writes -- which proves the ID
    has the right shape, not that anyone asked for anything.
    """
    issues: list[str] = []
    blocks = _decision_blocks(decision_log)
    block = blocks.get(decision_id)
    if block is None:
        issues.append("reopen-decision-unknown")
        return {"valid": False, "issues": issues, "details": {"decision": decision_id}}
    # Read the phase from a structured field, never from prose: a buyer quote
    # that merely mentions an earlier phase used to authorise reopening it.
    declared = re.search(r"^-[ \t\r]*Reopens phase:[ \t\r]*(E\d)\b", block, re.MULTILINE)
    if not declared:
        issues.append("reopen-decision-does-not-name-the-phase")
    elif declared.group(1) != phase:
        issues.append("reopen-decision-names-another-phase")
    words = _decision_user_words(decision_log).get(decision_id, "")
    if not words:
        issues.append("reopen-decision-without-user-words")
    elif not is_substantive_user_words(words):
        issues.append("reopen-decision-user-words-are-a-placeholder")
    return {
        "valid": not issues,
        "issues": issues,
        "details": {"decision": decision_id, "phase": phase},
    }


def validate_reopen_disclosure(
    state: str, buyer_state: str, decision_log: str
) -> dict[str, Any]:
    """Every recorded reopen must appear in the buyer's own note.

    The whole justification for reopening is "the buyer authorised this", and
    the record of it lived in the agent workspace, which the buyer never opens.
    Nothing inside the vault can prove who wrote a sentence; putting the claim
    in front of the buyer, in the words it claims they said, makes a fabricated
    authority something a human can deny in one glance.
    """
    words = _decision_user_words(decision_log)
    issues: list[str] = []
    undisclosed: list[str] = []
    for row in parse_markdown_table_after_marker(state, "phase-reopen-log"):
        if len(row) != 8:
            continue
        phase, stamp, decision_id = (cell.strip() for cell in row[:3])
        reason = row[7].strip().replace(chr(92) + "|", "|")
        # Deliberately NOT the decision ID: buyer notes are human notes, and an
        # older project rule keeps machine tokens such as `D-###` out of them
        # (`user_internal_token_violations`).  The load-bearing part is the
        # quotation anyway -- that is what the buyer can recognise or deny.
        # The reason is included so two reopens on one day, authorised by the
        # same sentence, are still told apart in the buyer's note.
        required = [
            part for part in (stamp, words.get(decision_id, ""), reason) if part
        ]
        if any(part not in buyer_state for part in required):
            issues.append("phase-reopen-not-disclosed-to-buyer")
            undisclosed.append(f"{phase}/{decision_id}")
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {"undisclosed_reopens": sorted(set(undisclosed))},
    }


def validate_hard_constraint_provenance(
    decision_contract: str, decision_log: str
) -> dict[str, Any]:
    issues: list[str] = []
    requirement_rows = parse_markdown_table_after_marker(
        decision_contract, "requirements"
    )
    hard: dict[str, str] = {}
    for row in requirement_rows:
        if len(row) == 8 and row[2].strip().lower() == "hard":
            hard[row[0].strip()] = row[7].strip()
    requirement_ids = {
        row[0].strip() for row in requirement_rows if len(row) == 8 and row[0].strip()
    }
    declared_provenance = parse_markdown_table_after_marker(
        decision_contract, "hard-constraint-provenance"
    )
    # A requirement whose strength was lowered keeps its provenance row, and the
    # contract then asserts both "the buyer's words make this hard" and "this is
    # no longer hard".  The stale half has to be named, not silently outlived.
    downgraded = [
        row for row in declared_provenance
        if row and row[0].strip() in requirement_ids and row[0].strip() not in hard
    ]
    if not hard:
        # An empty requirements table used to make this validator return "valid"
        # before reading anything.  Rows that name a hard constraint which does
        # not exist are the evidence that the table was emptied, not that the
        # project has no hard rules -- so they must still be reported.
        dangling = [
            row for row in declared_provenance
            if row and row[0].strip() and row[0].strip() not in requirement_ids
        ]
        return {
            "valid": not (dangling or downgraded),
            "issues": sorted(
                (["hard-constraint-provenance-requirement-unknown"] if dangling else [])
                + (["hard-constraint-provenance-requirement-not-hard"] if downgraded else [])
            ),
            "details": {
                "hard_constraints": 0,
                "dangling_provenance_rows": len(dangling),
                "downgraded_provenance_rows": len(downgraded),
                "confirmed_source_items": 0,
                "mapped_hard_constraints": 0,
                "fresh_confirmations": 0,
                "strength_conflicts": 0,
            },
        }

    decisions = set(
        re.findall(r"^###\s+(D-\d{3,})\b", decision_log, re.MULTILINE)
    )
    decision_words = _decision_user_words(decision_log)
    source_rows = parse_markdown_table_after_marker(
        decision_log, "user-source-items"
    )
    sources: dict[str, dict[str, str]] = {}
    for row in source_rows:
        if len(row) != 5:
            issues.append("user-source-item-invalid")
            continue
        source_id, wording, authority, source_decision, status = map(str.strip, row)
        if (
            not re.fullmatch(r"US-\d{3,}", source_id)
            or not wording
            or authority not in AUTHORITIES
            or source_decision not in decisions
            or status != "confirmed"
            or source_id in sources
        ):
            issues.append("user-source-item-invalid")
            continue
        sources[source_id] = {
            "authority": authority,
            "decision": source_decision,
            "wording": wording,
        }
        if authority == "user-stated" and wording.casefold() not in decision_words.get(
            source_decision, ""
        ).casefold():
            issues.append("user-stated-source-words-missing")

    strength_rows = parse_markdown_table_after_marker(
        decision_log, "criterion-source-strengths"
    )
    strengths: dict[str, set[str]] = {}
    for row in strength_rows:
        if len(row) != 5:
            issues.append("criterion-source-strength-row-invalid")
            continue
        criterion_id, source_id, strength, location, status = map(str.strip, row)
        if (
            not re.fullmatch(r"H-\d{3,}", criterion_id)
            or source_id not in sources
            or strength not in SOURCE_STRENGTHS
            or not location
            or status not in {"active", "superseded"}
        ):
            issues.append("criterion-source-strength-row-invalid")
            continue
        if status == "active":
            strengths.setdefault(criterion_id, set()).add(strength)

    conflicts = parse_markdown_table_after_marker(decision_log, "conflict-log")
    resolved_strength_conflicts: set[str] = set()
    for row in conflicts:
        if len(row) != 7:
            continue
        conflict_id, kind, active, new, impact, resolution_id, status = map(
            str.strip, row
        )
        if (
            re.fullmatch(r"CF-\d{3,}", conflict_id)
            and kind == "criterion-strength"
            and resolution_id in decisions
            and status == "resolved"
        ):
            for criterion_id in hard:
                if criterion_id in active or criterion_id in new or criterion_id in impact:
                    resolved_strength_conflicts.add(criterion_id)

    conflicting_criteria = {
        criterion_id for criterion_id, values in strengths.items() if len(values) > 1
    }
    if conflicting_criteria - resolved_strength_conflicts:
        issues.append("criterion-strength-conflict-unresolved")

    provenance_rows = parse_markdown_table_after_marker(
        decision_contract, "hard-constraint-provenance"
    )
    provenance: dict[str, list[str]] = {}
    used_sources: dict[str, str] = {}
    fresh_confirmations = 0
    for row in provenance_rows:
        if len(row) != 5:
            issues.append("hard-constraint-provenance-row-invalid")
            continue
        if row[0].strip() not in hard:
            issues.append(
                "hard-constraint-provenance-requirement-not-hard"
                if row[0].strip() in requirement_ids
                else "hard-constraint-provenance-row-invalid"
            )
            continue
        constraint_id, source_id, authority, decision_id, confirmation_id = map(
            str.strip, row
        )
        if constraint_id in provenance:
            issues.append("hard-constraint-provenance-row-invalid")
            continue
        provenance[constraint_id] = row
        source = sources.get(source_id)
        if not source or source.get("authority") != authority:
            issues.append("hard-constraint-source-item-invalid")
        if decision_id != hard[constraint_id] or decision_id not in decisions:
            issues.append("hard-constraint-source-item-invalid")
        if authority not in AUTHORITIES:
            issues.append("hard-constraint-authority-invalid")
        elif (
            confirmation_id not in decisions
            or confirmation_id != decision_id
            or (source and confirmation_id == source.get("decision"))
            or confirmation_id not in decision_words
        ):
            issues.append("hard-constraint-fresh-confirmation-missing")
        elif is_placeholder_user_words(decision_words[confirmation_id]):
            issues.append("hard-constraint-confirmation-words-are-a-placeholder")
        else:
            fresh_confirmations += 1
        if source_id in used_sources and used_sources[source_id] != constraint_id:
            issues.append("hard-constraint-source-item-reused")
        used_sources[source_id] = constraint_id
        if "hard" not in strengths.get(constraint_id, set()):
            issues.append("hard-constraint-source-strength-missing")

    if set(provenance) != set(hard):
        issues.append("hard-constraint-provenance-missing")

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "hard_constraints": len(hard),
            "confirmed_source_items": len(sources),
            "mapped_hard_constraints": len(provenance),
            "fresh_confirmations": fresh_confirmations,
            "strength_conflicts": len(conflicting_criteria),
            "downgraded_provenance_rows": len(downgraded),
            "resolved_strength_conflicts": len(
                conflicting_criteria & resolved_strength_conflicts
            ),
        },
    }
