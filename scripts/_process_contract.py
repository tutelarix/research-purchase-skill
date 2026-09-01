"""Validate the user-approved intake and project-writing process contract."""

from __future__ import annotations

import re
from typing import Any

try:
    from _coverage_rules import (
        BUYER_LOCALE_ROWS, parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from _decision_provenance import (
        decision_user_words, is_placeholder_user_words,
        named_criteria_of_active_decisions, validate_decision_authority,
    )
except ModuleNotFoundError:
    from ._coverage_rules import (
        BUYER_LOCALE_ROWS, parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
    from ._decision_provenance import (
        decision_user_words, is_placeholder_user_words,
        named_criteria_of_active_decisions, validate_decision_authority,
    )


DECISION_ID = re.compile(r"^###\s+(D-\d{3,})\b", re.MULTILINE)
#: The same identifier as a whole cell, which is a different question from
#: finding the heading that declares it.
DECISION_ID_CELL = re.compile(r"D-\d{3,}")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MODES = {"true-independent", "sequential-rederivation", "single-pass"}
CRITERION_STRENGTHS = {"hard", "soft", "bonus", "not-considered"}
CRITERION_CONSEQUENCES = {
    "hard": "removes-before-ranking",
    "soft": "ranks-only",
    "bonus": "bonus-only",
    "not-considered": "revisit-after-broad-list",
}
#: C4-1. Two shipped vocabularies said different things about one word. The
#: questionnaire recorded `hard limit` with the consequence `ranks-only`, which
#: is the *soft* limit's behaviour, while C2's `CRITERION_MECHANISMS` says a hard
#: limit scores zero below the threshold and keeps the model. So the buyer chose
#: the middle mechanism and the record described the weakest one.
#:
#: Both levels record the legacy strength `soft`, and rightly: a hard limit does
#: not remove, so it is not `hard`. What was wrong is only what the buyer was
#: told. `soft` therefore accepts either consequence, and which one is the
#: difference between the two levels.
HARD_LIMIT_CONSEQUENCE = "scores-zero-below-your-line"
CONSEQUENCES_ALLOWED = {
    "hard": {"removes-before-ranking"},
    "soft": {"ranks-only", HARD_LIMIT_CONSEQUENCE},
    "bonus": {"bonus-only"},
    "not-considered": {"revisit-after-broad-list"},
}
# B6, in the owner's own words and deliberately unglossed -- he said they are
# self-explanatory and that is the point.  Weakest commitment last; the buyer
# sees these names and never the machine token beside them.  `bonus` is gone: it
# dissolves into the soft limit, because "nice to have" and "ranks but does not
# remove" were always the same instruction to the scorer.
#
# `level -> (buyer-facing name, recorded strength, consequence)`.  The strength
# column keeps the machine vocabulary every downstream rule already reads, so
# this is a change to what is asked and shown, not a re-keying of the scorer.
CRITERION_LEVELS: dict[str, tuple[str, str, str]] = {
    "blocker": ("\u0431\u043b\u043e\u043a\u0435\u0440", "hard", "removes-before-ranking"),
    # C4-1: what a hard limit actually does, not what the soft limit does.
    "hard-limit": (
        "\u0436\u043e\u0440\u0441\u0442\u043a\u0430 \u043c\u0435\u0436\u0430",
        "soft", "scores-zero-below-your-line",
    ),
    "soft-limit": ("\u043c\u2019\u044f\u043a\u0430 \u043c\u0435\u0436\u0430", "soft", "ranks-only"),
    "not-important": ("\u043d\u0435 \u0432\u0430\u0436\u043b\u0438\u0432\u043e", "not-considered", "revisit-after-broad-list"),
}
#: The shipped wording of the four levels, by language.  B6's words are the
#: owner's and go through verbatim; the English set is the canonical example the
#: templates use.  A project whose language is one of these is held to these
#: four names -- that is what stops `yes; no; maybe; whatever` from passing as
#: "four options were offered".
CRITERION_LEVEL_NAMES: dict[str, tuple[str, ...]] = {
    "uk": tuple(name for name, _strength, _consequence in CRITERION_LEVELS.values()),
    "en": ("blocker", "hard limit", "soft limit", "not important"),
}

#: The legacy strength each level supersedes, so an already-sealed contract
#: keeps validating and a reader can see which name replaced which token.
CRITERION_LEVEL_OF_STRENGTH = {
    "hard": "blocker",
    "soft": "soft-limit",
    "bonus": "soft-limit",
    "not-considered": "not-important",
}
#: Retired, still parsed.  A contract sealed before B6 carries it and may not be
#: rewritten without a reopen, so it is named rather than refused.
RETIRED_CRITERION_STRENGTHS = {"bonus"}
#: A hyphenated lowercase identifier is a machine token; a bare English word is
#: not.  B1: the buyer is offered names in his own language and the identifier
#: lives in the record, so a `Choices offered` cell carrying one of these is a
#: question that showed him the inside of the program.
MACHINE_CHOICE_TOKENS = (
    "true-independent", "sequential-rederivation", "single-pass",
    "not-considered", "residual-bonus", "soft-threshold",
    "non-functional-constraint", "removes-before-ranking", "ranks-only",
    "bonus-only", "revisit-after-broad-list",
)
# Every legal requirement `Type`, with the elicited strengths it may carry and
# the issue raised when it carries another.  Total on purpose: the chain used to
# recognise three types and let `preference`, `context`,
# `non-functional-constraint` -- and any typo -- fall off the end unchecked, so a
# criterion the buyer made `hard` could stop removing products with no issue at
# all.
REQUIREMENT_TYPES: dict[str, tuple[set[str], str]] = {
    "hard": ({"hard"}, "hard-requirement-strength-mismatch"),
    # NOT `hard`.  `hard` means removes-before-ranking, and every reference says
    # the opposite of this type: "mandatory to verify but not assumed from
    # incidental evidence" (scoring.md), "it does not automatically exclude the
    # model" (33 - Robustness and shortlist), "missing or conflicting ->
    # pending-verification" (20 - Canonical facts and sources).  It ranks and it
    # blocks a freeze until verified; it never eliminates.  Typing a criterion
    # the buyer made `hard` as this was a way to shed the whole provenance chain.
    "non-functional-constraint": (
        {"soft", "not-considered"}, "non-functional-requirement-strength-mismatch",
    ),
    "soft-threshold": ({"soft", "not-considered"}, "soft-requirement-strength-mismatch"),
    "preference": ({"soft", "not-considered"}, "preference-requirement-strength-mismatch"),
    # R11-F4.  `bonus` is retired by B6 and dissolves into the soft limit, so a
    # type that accepted only `bonus` left an agent following the new template
    # with a gate refusal it could not resolve from the shipped documents -- and
    # with B9 blocking E1 on an open E0, the run stops there.  Both spellings
    # are accepted: the retired one is still named where it is recorded.
    "residual-bonus": ({"bonus", "soft"}, "bonus-requirement-strength-mismatch"),
    "context": ({"not-considered"}, "context-requirement-strength-mismatch"),
}
def _validate_criterion_strengths(
    decision_contract: str,
    decisions: set[str],
    decision_log: str = "",
    language: str = "",
) -> tuple[list[str], list[str], dict[str, Any]]:
    issues: list[str] = []
    warnings: list[str] = []
    user_words = decision_user_words(decision_log)
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "criterion-strength-elicitation"
    )
    required_header = [
        "round",
        "criterion id",
        "raised by",
        "neutral question",
        "choices offered",
        "selected strength",
        "consequence shown",
        "decision id",
        "hard confirmation id",
    ]
    requirements = {
        row[0].strip(): row
        for row in parse_markdown_table_after_marker(decision_contract, "requirements")
        if len(row) == 8 and row[0].strip()
    }
    if not rows and requirements:
        return ["criterion-strength-elicitation-missing"], [], {
            "criterion_strength_rows": 0,
            "hard_strength_rows": 0,
        }
    if not rows:
        return [], [], {"criterion_strength_rows": 0, "hard_strength_rows": 0}
    if header != required_header:
        return ["criterion-strength-columns-invalid"], [], {
            "criterion_strength_rows": len(rows),
            "hard_strength_rows": 0,
        }

    # Append-only per round, in the spirit of `narrowing-rounds`: the buyer who
    # changes their mind after seeing real options gets a NEW row for a later
    # round.  One row per criterion meant the only way to record the change was
    # to erase the earlier answer, which is what the skill exists to prevent.
    elicited: dict[str, dict[str, str]] = {}
    rounds_seen: dict[str, list[int]] = {}
    cited: dict[str, set[str]] = {}
    for row in rows:
        if len(row) != len(header):
            issues.append("criterion-strength-row-invalid")
            continue
        (
            round_raw,
            criterion_id,
            raised_by,
            question,
            choices_raw,
            strength,
            consequence,
            decision_id,
            confirmation_id,
        ) = map(str.strip, row)
        choices = {
            item.strip().lower()
            for item in re.split(r"[;,/]", choices_raw)
            if item.strip()
        }
        if (
            not re.fullmatch(r"H-\d{3,}", criterion_id)
            or raised_by not in {"user", "agent"}
            or not question
            or strength not in CRITERION_STRENGTHS
            or decision_id not in decisions
        ):
            issues.append("criterion-strength-row-invalid")
            continue
        # Bounded on purpose: `int()` on an unbounded digit run raises out of
        # the validator instead of producing a named issue.
        if not re.fullmatch(r"[1-9]\d{0,2}", round_raw):
            issues.append("criterion-strength-round-invalid")
            continue
        round_number = int(round_raw)
        previous = rounds_seen.setdefault(criterion_id, [])
        if previous and round_number < previous[-1]:
            # History is only readable if it runs forwards down the table.
            issues.append("criterion-strength-round-order-invalid")
            continue
        if round_number in previous:
            issues.append("criterion-strength-round-duplicate")
            continue
        if round_number != (previous[-1] + 1 if previous else 1):
            # `narrowing-rounds` forbids a gap in the sequence; a round here is
            # the same kind of thing and is not a free label.  The first answer
            # for a criterion is round 1.
            issues.append("criterion-strength-round-sequence-gap")
            continue
        previous.append(round_number)
        # B1: the four options are offered in the buyer's own language, so the
        # cell can no longer be required to equal the machine set -- that rule
        # and the rule that he never sees an identifier cannot both hold. What
        # survives is the part that mattered: four choices were offered, not a
        # binary. Which four were shown is reported above by name.
        if len(choices) != len(CRITERION_STRENGTHS):
            issues.append("criterion-strength-options-incomplete")
        if consequence not in CONSEQUENCES_ALLOWED[strength]:
            issues.append("criterion-strength-consequence-invalid")
        if strength == "hard" and raised_by == "agent" and (
            confirmation_id not in decisions or confirmation_id == decision_id
        ):
            issues.append("criterion-agent-raised-hard-without-confirmation")
        prior = elicited.get(criterion_id)
        if prior is not None and strength != prior["strength"]:
            # Reversing an answer is a new decision, not a re-reading of an old
            # one.  Citing the decision in which the buyer asked for the opposite
            # made that decision the authority for reversing itself, and it was
            # the cheapest shape to write.  Compared against every decision this
            # criterion has already cited, not just the previous row: one
            # intervening round that repeats the strength used to launder the
            # buyer's original decision back into a reversal.
            if decision_id in cited.get(criterion_id, set()):
                issues.append("criterion-strength-change-reuses-decision")
            elif is_placeholder_user_words(user_words.get(decision_id, "")):
                issues.append("criterion-strength-change-without-user-words")
        cited.setdefault(criterion_id, set()).add(decision_id)
        elicited[criterion_id] = {
            "raised_by": raised_by,
            "strength": strength,
            "decision_id": decision_id,
            "confirmation_id": confirmation_id,
            # B1 reads this: it is the only column recording what the buyer was
            # actually offered, as opposed to what he chose.
            "choices": choices_raw.lower(),
        }

    for criterion_id, requirement in requirements.items():
        # Lower-cased, as `_coverage_rules._hard_product_constraint_ids` already
        # does: comparing exactly here made `Type: Hard` invalid at E0 and a hard
        # product constraint at E2 at the same time.
        requirement_type = requirement[2].strip().lower()
        allowed = REQUIREMENT_TYPES.get(requirement_type)
        if allowed is None:
            issues.append("requirement-type-invalid")
        # The latest round is the live answer; earlier rows are history and are
        # never re-validated against the requirement.
        elicitation = elicited.get(criterion_id)
        if not elicitation:
            issues.append("requirement-without-strength-elicitation")
            continue
        if allowed is None:
            continue
        selected = elicitation["strength"]
        if selected == "not-considered" and requirement_type == "hard":
            issues.append("criterion-not-considered-used-as-hard")
        elif selected not in allowed[0]:
            issues.append(allowed[1])

    # -- B1 and B6, read off the record of what the buyer was actually shown --
    # `Choices offered` is the only column that says what went in front of him.
    # On the third pilot all fifteen rows offered `hard; soft; bonus;
    # not-considered`, which is the fault K-01 named: the question was
    # localised and its answers were not.
    offered_machine_tokens = sorted(
        criterion_id
        for criterion_id, item in elicited.items()
        if any(token in item["choices"] for token in MACHINE_CHOICE_TOKENS)
    )
    # R11-F5.  B1 forced the exact-set rule open -- the buyer is offered names in
    # his own language, so the cell can no longer be required to equal the
    # machine set -- and nothing replaced it, which left four arbitrary words
    # passing clean.  Where this package ships wording for the project's
    # language, that wording is what the four have to be.
    shipped = CRITERION_LEVEL_NAMES.get(language)
    off_vocabulary = sorted(
        criterion_id
        for criterion_id, item in elicited.items()
        if shipped
        and not any(token in item["choices"] for token in MACHINE_CHOICE_TOKENS)
        and {part.strip() for part in re.split(r"[;,/]", item["choices"]) if part.strip()}
        != {name.casefold() for name in shipped}
    )
    if off_vocabulary:
        issues.append(
            "criterion-choices-offered-off-vocabulary:" + ",".join(off_vocabulary)
        )
    if offered_machine_tokens:
        # Named, not refused: a contract sealed before B6 cannot be rewritten
        # without a reopen, and refusing it here would invalidate an E0 the
        # buyer already closed.  The template and the reference are where a new
        # project is made to do it properly.
        warnings.append(
            "criterion-choices-offered-machine-tokens:" + ",".join(offered_machine_tokens)
        )
    retired = sorted(
        criterion_id
        for criterion_id, item in elicited.items()
        if item["strength"] in RETIRED_CRITERION_STRENGTHS
    )
    if retired:
        warnings.append("criterion-strength-retired-bonus:" + ",".join(retired))

    level_issues, level_warnings, level_details = _validate_criterion_levels(
        decision_contract, elicited
    )
    issues.extend(level_issues)
    warnings.extend(level_warnings)
    return sorted(set(issues)), sorted(set(warnings)), {
        "criterion_strength_rows": len(elicited),
        "hard_strength_rows": sum(
            1 for item in elicited.values() if item["strength"] == "hard"
        ),
        "criterion_levels": {
            level: {"name": name, "strength": strength, "consequence": consequence}
            for level, (name, strength, consequence) in CRITERION_LEVELS.items()
        },
        "criterion_choices_offered_machine_tokens": offered_machine_tokens,
        "criterion_choices_offered_off_vocabulary": off_vocabulary,
        "criterion_level_names": list(shipped) if shipped else [],
        "criterion_strengths_retired": retired,
        **level_details,
    }


#: B3: the orienting briefing is the expanded version the owner chose -- a
#: paragraph per axis, not a list of axis names.  Five is the floor of the
#: plan's "5-7 axes"; the word floor is what separates a paragraph that teaches
#: from a bullet that labels.
BRIEFING_MIN_AXES = 5
BRIEFING_MIN_WORDS_PER_AXIS = 40
#: The buyer-facing sections whose order B4 fixes: money is asked once the buyer
#: knows what the money buys, never before.
BRIEFING_MARKER = "research-purchase:section=orienting-briefing"
BUDGET_MARKER = "research-purchase:section=budget-question"
#: C3 rule 2, and the same shape as B4's rule about money.  The third pilot's
#: 3000 mm floor encoded a European convention as universal law; a buyer who
#: had been shown that a 1200-1500 floor is a design school with a footprint,
#: not a defect, would have been choosing rather than agreeing.
THRESHOLD_MARKER = "research-purchase:section=threshold-question"

#: R17-4.1. The buyer's comment: "it was not said when the weights would be
#: prepared, when the scoring would happen and how it would be done, when the
#: narrowing procedure comes." He worked through nine phases without ever being
#: told what they were. A word floor, because the map is a paragraph and the
#: fault it replaces was a sentence or nothing; whether the paragraph is any
#: good is not something a validator can say, and it is not claimed.
PROCESS_MAP_MARKER = "research-purchase:section=process-map"
PROCESS_MAP_MIN_WORDS = 60
#: Two limits of the floor, found by audit and left in place rather than
#: papered over. A short list of stage names clears sixty words as readily as a
#: paragraph does, and a map written as a list is a fair map -- so the check
#: does not try to tell them apart and does not claim to. And deleting the
#: section is a warning where a sixty-word stub is an issue, which points the
#: wrong way; it matches the orienting briefing beside it, and changing both is
#: its own round.


def _validate_orienting_briefing(user_intake: str) -> tuple[list[str], list[str], dict[str, Any]]:
    """B3 and B4: teach before asking, and ask about money after teaching.

    The third pilot's buyer arrived with a rough idea and the questionnaire went
    straight to criteria.  For a tent that nearly works; for a motorcycle it does
    not, and the owner's decision is the expanded briefing: for each axis, what
    it is, how it changes the owner's life, what range counts as normal, and what
    you give up by going either way.  A few minutes to read, and it actually
    teaches before anything is asked.

    What is checkable here is shape, not quality: that the section exists, that
    it covers enough axes, that each axis is a paragraph rather than a label,
    and that the budget question comes after it.  Whether the paragraphs are any
    good is not something a validator can say, and it is not claimed.
    """
    issues: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {"briefing_axes": 0, "briefing_shortest_axis_words": None}
    if not user_intake:
        # B10-3: this returned in silence -- no issue, no warning -- so a project
        # whose intake note is missing, or which has two of them, was reported as
        # having no briefing problem rather than as having no readable intake.
        # The same absent-versus-ambiguous confusion the gates carried; the note
        # says which, because the two need different acts.
        warnings.append("orienting-briefing-intake-note-unreadable")
        return issues, warnings, details
    if BRIEFING_MARKER not in user_intake:
        warnings.append("orienting-briefing-absent")
        return issues, warnings, details
    section = user_intake.split(BRIEFING_MARKER, 1)[1]
    section = re.split(r"<!--\s*research-purchase:section=", section, maxsplit=1)[0]
    axes: list[int] = []
    current: list[str] | None = None
    for line in section.splitlines():
        if line.startswith("### "):
            if current is not None:
                axes.append(len(" ".join(current).split()))
            current = []
            continue
        if current is not None and line.strip() and not line.lstrip().startswith("<!--"):
            current.append(line.strip())
    if current is not None:
        axes.append(len(" ".join(current).split()))
    details["briefing_axes"] = len(axes)
    details["briefing_shortest_axis_words"] = min(axes) if axes else 0
    if len(axes) < BRIEFING_MIN_AXES:
        issues.append("orienting-briefing-too-few-axes")
    if axes and min(axes) < BRIEFING_MIN_WORDS_PER_AXIS:
        # A named axis with two lines under it is the short briefing the owner
        # asked to replace, wearing the new section's marker.
        issues.append("orienting-briefing-axis-not-a-paragraph")
    if BUDGET_MARKER in user_intake and user_intake.index(BUDGET_MARKER) < user_intake.index(
        BRIEFING_MARKER
    ):
        # B4: the price steps are built from the distribution the briefing just
        # showed, so asking first is asking for a number out of nothing.
        issues.append("budget-asked-before-briefing")
    if THRESHOLD_MARKER in user_intake and user_intake.index(
        THRESHOLD_MARKER
    ) < user_intake.index(BRIEFING_MARKER):
        # C3 rule 2: a number named before the class conventions were shown is
        # a number taken from the first article the agent happened to read.
        issues.append("threshold-asked-before-briefing")
    return issues, warnings, details


def _validate_process_map(user_intake: str) -> tuple[list[str], list[str], dict[str, Any]]:
    """R17-4.1: say what the whole process is before running the buyer through it.

    "It was not said when the weights would be prepared, when the scoring would
    happen and how it would be done, when the narrowing procedure comes." The
    motorcycle buyer answered nine phases of questions without ever being shown
    the shape of what he was in. The briefing above teaches the category; this
    teaches the procedure, and it costs one paragraph.

    Shape, not quality, exactly as the briefing check above: that the section
    exists, that it is a paragraph rather than a heading, and that it comes
    after the briefing -- because a map of a process is read once the buyer
    knows what the process is about. Whether it names the right stages is a
    thing a reader judges and this does not pretend to.
    """
    issues: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {"process_map_words": 0}
    if not user_intake:
        warnings.append("process-map-intake-note-unreadable")
        return issues, warnings, details
    if PROCESS_MAP_MARKER not in user_intake:
        warnings.append("process-map-absent")
        return issues, warnings, details
    section = user_intake.split(PROCESS_MAP_MARKER, 1)[1]
    # The next marker OR the next `##` heading, whichever comes first. An audit
    # put this section last in the note and the whole tail of the file counted
    # towards it: `TBD.` plus somebody else's paragraphs read as a map.
    section = re.split(r"<!--\s*research-purchase:section=", section, maxsplit=1)[0]
    body: list[str] = []
    for index, line in enumerate(section.splitlines()):
        stripped = line.strip()
        # The first heading is this section's own; the second belongs to
        # whatever follows it.
        if stripped.startswith("#") and body:
            break
        if index == 0 and stripped.startswith("-->"):
            stripped = stripped[3:].strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("<!--"):
            continue
        body.append(stripped)
    words = " ".join(body).split()
    details["process_map_words"] = len(words)
    if len(words) < PROCESS_MAP_MIN_WORDS:
        issues.append("process-map-not-a-paragraph")
    if BRIEFING_MARKER in user_intake and user_intake.index(
        PROCESS_MAP_MARKER
    ) < user_intake.index(BRIEFING_MARKER):
        issues.append("process-map-before-briefing")
    return issues, warnings, details


#: F1: a budget with no unit is two legitimate readings of one number.
RESEARCH_BUDGET_HEADER = [
    "stage", "objects", "sources per object", "total", "named before spending",
    "decision id",
]


def _range_ends(cell: str) -> tuple[float, float] | None:
    """`12-17`, `12\u201317` or `14` as the two ends of what was promised."""
    found = re.findall(r"\d+(?:[.,]\d+)?", str(cell or "").replace(",", "."))
    if not found:
        return None
    numbers = [float(item) for item in found]
    return min(numbers), max(numbers)


def validate_research_budget(
    decision_contract: str, decisions: set[str], depth_chosen: bool
) -> tuple[list[str], list[str], dict[str, Any]]:
    """F1: the search budget is named in a unit, before it is spent.

    Sources per object of research, shown with the number of objects and the
    product of the two -- "7 tents x 12-17 sources ~ 100". The unit is the whole
    item: without it "10-15" is a total to one reader and a per-item allowance to
    the other, and both are right. Exceeding it takes its own `D-###`; there is
    no silent widening, which is what a second row for the same stage with a
    bigger number and no new decision would be.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "research-budget"
    )
    issues: list[str] = []
    warnings: list[str] = []
    live = [row for row in rows if header and len(row) == len(header) and row[0].strip()]
    if not header or not live:
        # Not the marker's presence: the template ships the marker with an empty
        # table, and a rule that keys on absence sleeps on every project made
        # from it. What matters is whether spending has been authorised.
        if depth_chosen:
            issues.append("research-budget-not-named-before-spending")
        else:
            warnings.append("research-budget-absent")
        return issues, warnings, {"research_budget_rows": 0, "research_budget_stages": []}
    if [name.strip() for name in header] != RESEARCH_BUDGET_HEADER:
        return ["research-budget-header-invalid"], warnings, {
            "research_budget_rows": 0, "research_budget_stages": [],
        }
    # R15-F2 and F3, which the audit showed are one bug from two ends.
    #
    # The old rule fired only on an appended row under an identical stage name
    # whose top exceeded the first -- one form out of four. A table is a thing
    # agents rewrite in place, and an in-place edit left no trace at all. A
    # *narrower* budget passed silently, and a search cut short is models never
    # enumerated. And the rule named "widened without a new decision" never read
    # the decision column, so the one compliant way to widen -- a wider row
    # carrying its own new `D-###` -- was the thing it refused.
    #
    # The ledger is therefore keyed on stage **and decision**, and any change in
    # either direction has to arrive with a decision ID that stage has not used
    # before. What still cannot be seen is a row edited in place with its
    # decision left alone; that is stated in the references rather than claimed
    # here, and the seal on the decision contract is what makes it visible.
    seen: dict[str, list[tuple[float, str]]] = {}
    unauthorised: list[str] = []
    for row in live:
        stage, objects, per_object, total, before, decision_id = (
            cell.strip() for cell in row
        )
        counts = _range_ends(objects)
        per = _range_ends(per_object)
        promised = _range_ends(total)
        if counts is None or per is None or promised is None:
            issues.append("research-budget-row-invalid")
            continue
        if before.casefold() != "yes":
            issues.append("research-budget-not-named-before-spending")
        if not DECISION_ID_CELL.fullmatch(decision_id) or decision_id not in decisions:
            issues.append("research-budget-without-decision")
        # The product is shown because the buyer is agreeing to the product, not
        # to a rate. A total that does not follow from the two numbers beside it
        # is a third number nobody chose.
        low, high = counts[0] * per[0], counts[1] * per[1]
        # E6-5: both ends. Checking only the top let `7 x 12-17` be totalled as
        # `0-119`, which promises the buyer a floor of nothing.
        if not (low * 0.9 <= promised[1] <= high * 1.1) or promised[0] < low * 0.9:
            issues.append("research-budget-total-does-not-follow")
        history = seen.setdefault(stage, [])
        if history:
            previous_total, _ = history[-1]
            changed = promised[1] != previous_total
            reused = any(decision_id == earlier for _amount, earlier in history)
            if changed and reused:
                # Either direction. Narrowing is the half nobody was watching,
                # and it is the half that loses models.
                unauthorised.append(
                    f"{stage}:{previous_total:g}->{promised[1]:g}:{decision_id}"
                )
        history.append((promised[1], decision_id))
    if unauthorised:
        issues.append(
            "research-budget-changed-without-a-new-decision:" + ",".join(unauthorised)
        )
    return issues, warnings, {
        "research_budget_rows": len(live),
        "research_budget_stages": sorted(seen),
        "research_budget_changes_without_a_decision": unauthorised,
    }


def _validate_criterion_levels(
    decision_contract: str, elicited: dict[str, dict[str, str]]
) -> tuple[list[str], list[str], dict[str, Any]]:
    """B5: one scale of levels with the blocker point marked.

    The owner collapsed two questions into one.  The old form asked how strong a
    requirement was *and* how hard it cut, and his objection is that they are not
    independent: he will not buy a tent that leaks in ordinary summer rain, and
    he does not need a storm tent either.  So the question shows the levels from
    weakest to strongest and asks a single thing -- below which level do we not
    go.  That point is the blocker; everything above it is automatically a soft
    limit, pleasant and ranking and never removing.

    One record, not two.  The scale row carries the levels and the point; the
    elicitation row keeps the one strength that point implies.  A second blocker
    above the point is the two-record shape this item exists to remove.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "criterion-level-scale"
    )
    issues: list[str] = []
    warnings: list[str] = []
    blockers = sorted(
        criterion_id for criterion_id, item in elicited.items()
        if item["strength"] == CRITERION_LEVELS["blocker"][1]
    )
    if not header:
        # A contract written before B5 carries no marker at all.  Named once,
        # so the gap is visible without failing a project that cannot be edited
        # without a reopen -- but a blocker in it is still refused below.
        warnings.append("criterion-level-scale-absent")
        return _blocker_scale_issues(blockers, set()), warnings, {
            "criterion_level_rows": 0, "criterion_blockers_without_scale": blockers,
        }
    required = ["criterion id", "levels weakest to strongest", "blocker level", "decision id"]
    if [name.strip() for name in header] != required:
        return ["criterion-level-scale-header-invalid"], warnings, {
            "criterion_level_rows": 0, "criterion_blockers_without_scale": blockers,
        }
    recorded = 0
    scaled: set[str] = set()
    for row in rows:
        if len(row) != len(header):
            issues.append("criterion-level-scale-row-invalid")
            continue
        criterion_id, levels_raw, blocker, decision_id = (cell.strip() for cell in row)
        levels = [item.strip() for item in levels_raw.split("\u00b7") if item.strip()]
        if not criterion_id or len(levels) < 2 or not decision_id:
            issues.append("criterion-level-scale-row-invalid")
            continue
        recorded += 1
        if blocker not in levels:
            # A point that is not on the scale is not a point on the scale.
            issues.append("criterion-blocker-level-not-on-scale")
            continue
        elicitation = elicited.get(criterion_id)
        if elicitation is None:
            issues.append("criterion-level-scale-without-elicitation")
            continue
        # The one strength this point implies.  A scale whose marked point says
        # `blocker` and whose elicitation says otherwise is the two-record shape
        # again, with the records disagreeing.
        expected = CRITERION_LEVELS["blocker"][1]
        if elicitation["strength"] != expected:
            issues.append("criterion-blocker-level-strength-mismatch")
        # B10-1: renamed to what it finds. It was called
        # `criterion-second-blocker-above-the-point` and claimed to catch the
        # two-record shape B5 removed; what it actually detects is the marked
        # level written twice on one scale, which is a malformed scale rather
        # than a second blocker. Catching the real thing would need the scale to
        # mark more than one point, and the format does not let it -- so the
        # claim is withdrawn rather than left standing over a different check.
        if levels.index(blocker) < len(levels) - 1 and blocker in levels[levels.index(blocker) + 1:]:
            issues.append("criterion-level-listed-twice-on-the-scale")
        scaled.add(criterion_id)
    # R11-F1.  The warning only ever fired when the *marker* was missing, and
    # the template R10 shipped carries the marker with an empty table -- so on
    # every project made from it the scale said nothing at all.  What matters is
    # not the table's presence but the elicited blockers it fails to cover: a
    # blocker is the one thing that removes models before the buyer sees them,
    # and B5 exists so that the cut-off point is one he set on a scale he was
    # shown, not one the agent chose for him.
    issues.extend(_blocker_scale_issues(blockers, scaled))
    return issues, warnings, {
        "criterion_level_rows": recorded,
        "criterion_blockers_without_scale": sorted(set(blockers) - scaled),
    }


def _blocker_scale_issues(blockers: list[str], scaled: set[str]) -> list[str]:
    """One issue when any elicited blocker has no scale row to stand on."""
    return ["criterion-blocker-without-level-scale"] if set(blockers) - scaled else []


def validate_intake_review(
    decision_contract: str,
    state: str,
    decision_log: str,
    agent_mode: str,
    profile: str | None = None,
    user_intake: str = "",
) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    decisions = set(DECISION_ID.findall(decision_log))

    depth_rows = parse_markdown_table_after_marker(decision_contract, "research-depth-plan")
    selected_depths: list[str] = []
    if len(depth_rows) != 3:
        issues.append("intake-depth-options-incomplete")
    for row in depth_rows:
        if len(row) != 7:
            issues.append("intake-depth-row-invalid")
            continue
        depth, selected, groups, surfaces, brands, e21, decision_id = map(str.strip, row)
        if depth not in {"quick", "standard", "full"} or selected not in {"yes", "no"}:
            issues.append("intake-depth-row-invalid")
            continue
        if (
            not groups.isdigit() or int(groups) < 1
            or not surfaces.isdigit() or int(surfaces) < 1
            or not brands.isdigit() or int(brands) < 1
        ):
            issues.append("intake-depth-cost-invalid")
        if e21 not in {"triaged-relevant-brands", "skip-with-user-decision"}:
            issues.append("intake-depth-e21-invalid")
        if selected == "yes":
            selected_depths.append(depth)
            if decision_id not in decisions:
                issues.append("intake-depth-decision-missing")
    if len(selected_depths) != 1:
        issues.append("intake-depth-selection-invalid")
    elif profile is not None and selected_depths[0] != profile:
        issues.append("intake-depth-profile-mismatch")

    # F1. The buyer said "10-15 at the top maximum", the agent read a total, he
    # meant per item, and both readings were legitimate because the skill had no
    # unit. A bigger number would not have helped; the unit does. Owed the moment
    # a depth is chosen, because that is when the spending starts.
    budget_issues, budget_warnings, budget_details = validate_research_budget(
        decision_contract, decisions, bool(selected_depths)
    )
    issues.extend(budget_issues)
    warnings.extend(budget_warnings)

    # F3: names the decisions whose recorded words read as suspended rather than
    # settled. A warning, not a refusal -- see `validate_decision_authority` for
    # why nothing here is enforced.
    warnings.extend(validate_decision_authority(decision_log)["warnings"])

    criteria_rows = parse_markdown_table_after_marker(decision_contract, "forgotten-criteria-menu")
    allowed_treatments = {"include", "exclude", "later-viewing", "not-applicable"}
    if len(criteria_rows) < 6:
        issues.append("intake-forgotten-criteria-menu-incomplete")
    for row in criteria_rows:
        if len(row) != 4 or row[1].strip() not in allowed_treatments or row[3].strip() not in decisions:
            issues.append("intake-forgotten-criterion-row-invalid")

    mode_rows = parse_markdown_table_after_marker(decision_contract, "agent-mode-choice")
    if len(mode_rows) != 1 or len(mode_rows[0]) != 4:
        issues.append("intake-agent-mode-choice-invalid")
    else:
        mode, owner, independent, decision_id = map(str.strip, mode_rows[0])
        compatible = {
            "true-independent": ({"isolated-agent", "cross-system-ai", "human"}, "true"),
            "sequential-rederivation": ({"same-model-rederivation"}, "false"),
            "single-pass": ({"none"}, "false"),
        }
        if (
            mode not in MODES
            or mode != agent_mode
            or owner not in compatible.get(mode, (set(), ""))[0]
            or independent != compatible.get(mode, (set(), ""))[1]
            or decision_id not in decisions
        ):
            issues.append("intake-agent-mode-choice-invalid")

    requirement_rows = parse_markdown_table_after_marker(decision_contract, "requirements")
    requirement_ids = {
        row[0].strip() for row in requirement_rows if len(row) == 8 and row[0].strip()
    }
    if not requirement_ids:
        issues.append("intake-requirements-missing")
    for row in requirement_rows:
        if len(row) != 8 or not row[0].strip() or not row[1].strip():
            issues.append("intake-requirement-row-invalid")
    for marker, source, issue in (
        ("hard-constraint-provenance", decision_contract, "intake-provenance-requirement-unknown"),
        ("criterion-source-strengths", decision_log, "intake-strength-requirement-unknown"),
    ):
        for row in parse_markdown_table_after_marker(source, marker):
            if row and row[0].strip() and row[0].strip() not in requirement_ids:
                issues.append(issue)
    for criterion_id in sorted(named_criteria_of_active_decisions(decision_log)):
        if criterion_id not in requirement_ids:
            issues.append("intake-criterion-requirement-missing")
    # The elicitation table leads with `Round`, so its criterion ID is located
    # by column name; column meaning must not depend on position.
    elicitation_header, elicitation_rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "criterion-strength-elicitation"
    )
    if "criterion id" in elicitation_header:
        column = elicitation_header.index("criterion id")
        for row in elicitation_rows:
            value = row[column].strip() if len(row) > column else ""
            if value and value not in requirement_ids:
                issues.append("intake-elicitation-requirement-unknown")

    # E0 is the phase that agrees the coverage contract, so E0 is where it must
    # exist.  `hard-constraint-boundaries` is deliberately NOT checked here: a
    # boundary value may legitimately be deferred to E2 (SKILL.md item 6), and
    # the freeze gate is the right place to catch a boundary that never arrived.
    coverage_rows = parse_markdown_table_after_marker(decision_contract, "coverage-contract")
    # R8-3: the locale rows are agreed at this gate and checked at the next one,
    # by name, with a blank row told apart from a row that never existed. A
    # blanket "every row filled" here would fail every project scaffolded from
    # the template before the buyer has answered, and would say `the coverage
    # contract is incomplete` where the E1 gate says which of market, search
    # language and comparison currency is missing.
    locale_labels = {label for _key, label in BUYER_LOCALE_ROWS}
    if not coverage_rows or any(
        len(row) != 2
        or (not row[1].strip() and row[0].strip().casefold() not in locale_labels)
        for row in coverage_rows
    ):
        issues.append("intake-coverage-contract-incomplete")
    locale_blank = sorted(
        row[0].strip()
        for row in coverage_rows
        if len(row) == 2
        and row[0].strip().casefold() in locale_labels
        and not row[1].strip()
    )
    if locale_blank:
        # Named, and a warning at E0: the buyer is asked here and the answer is
        # required before the brand list is built, not before the criteria are.
        warnings.append("intake-buyer-locale-not-answered:" + ",".join(locale_blank))
    coverage_fields = [row[0].strip() for row in coverage_rows if len(row) == 2]
    if len(coverage_fields) != len(set(coverage_fields)):
        # Filling the contract by appending rows under the template ones leaves
        # each field twice, once empty, and whichever a reader takes is luck.
        issues.append("intake-coverage-contract-duplicate-field")

    language_marker = re.search(
        r"research-purchase:user-language=([A-Za-z]{2,8})", state or ""
    )
    language = language_marker.group(1).lower() if language_marker else ""
    strength_issues, strength_warnings, strength_details = _validate_criterion_strengths(
        decision_contract, decisions, decision_log, language
    )
    issues.extend(strength_issues)
    warnings.extend(strength_warnings)
    briefing_issues, briefing_warnings, briefing_details = _validate_orienting_briefing(
        user_intake
    )
    issues.extend(briefing_issues)
    warnings.extend(briefing_warnings)
    strength_details.update(briefing_details)
    map_issues, map_warnings, map_details = _validate_process_map(user_intake)
    issues.extend(map_issues)
    warnings.extend(map_warnings)
    strength_details.update(map_details)
    # B4: two numbers, not one. The comfortable limit is where the buyer stops
    # being comfortable and the absolute ceiling is where he stops looking; a
    # single "target" collapses them and the third pilot's contract left both
    # bullets empty and put the real answer in prose.
    budget_missing = [
        label for label in ("Comfortable ceiling", "Absolute maximum")
        if not re.search(
            rf"^-[^\S\n]*{re.escape(label)}[^:\n]*:[^\S\n]*\S",
            decision_contract, re.MULTILINE
        )
    ]
    if len(budget_missing) == 1:
        # R11-F2.  Three states were collapsed into one warning, and the middle
        # one is the third pilot's own shape: his note records
        # "comfortable ceiling 45 000, above the ceiling we do not look" -- one
        # number doing the work of two, used as a hard cut, and the note itself
        # concedes models fell out through it.  Recording neither bound is a
        # contract older than the rule and stays a warning; recording exactly
        # one is a contract that answered the question wrongly today.
        issues.append("budget-bound-recorded-alone:" + budget_missing[0])
    elif budget_missing:
        warnings.append("budget-bounds-not-recorded:" + ",".join(budget_missing))

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "details": {
            "selected_depth": selected_depths[0] if len(selected_depths) == 1 else None,
            "forgotten_criteria_count": len(criteria_rows),
            "agent_mode": agent_mode,
            "checkpoint_owner": "phase-contract",
            **strength_details,
        },
    }


def _rows(content: str, marker: str, width: int, issues: list[str]) -> list[list[str]]:
    rows = parse_markdown_table_after_marker(content, marker)
    bad = [row for row in rows if len(row) != width]
    if bad:
        issues.append(f"{marker}-row-invalid")
    return [row for row in rows if len(row) == width]


def validate_process_review(
    shortlist: str,
    prices: str,
    facts: str,
    handoff: str,
    decision_log: str,
    agent_mode: str,
) -> dict[str, Any]:
    """Validate process records that must survive handoffs and preference changes."""
    issues: list[str] = []
    decisions = set(DECISION_ID.findall(decision_log))

    ranking = _rows(shortlist, "ranking-history", 8, issues)
    run_ids = [row[0].strip() for row in ranking]
    if not ranking:
        issues.append("ranking-history-missing")
    if ranking and (any(not item for item in run_ids) or len(run_ids) != len(set(run_ids))):
        issues.append("ranking-history-run-id-invalid")
    bases = [row for row in ranking if row[1].strip() == "base"]
    revisions = [row for row in ranking if row[1].strip() == "revised"]
    if ranking and len(bases) != 1:
        issues.append("ranking-history-base-invalid")
    if any(row[1].strip() not in {"base", "revised"} for row in ranking):
        issues.append("ranking-history-role-invalid")
    if revisions:
        base = bases[0] if len(bases) == 1 else None
        for row in revisions:
            if row[4].strip() not in decisions:
                issues.append("ranking-revision-decision-missing")
            if base and row[2].strip() == base[2].strip() and row[3].strip() == base[3].strip():
                issues.append("ranking-revision-version-not-advanced")

    if "research-purchase:section=current-prices" not in prices:
        issues.append("current-prices-missing")
    current_header, current_raw = parse_markdown_table_with_header_after_marker(prices, "current-prices")
    required_current = {"model/sku", "offer id", "delivered cost", "currency", "checked"}
    current: list[list[str]] = []
    if current_raw and not required_current.issubset(set(current_header)):
        issues.append("current-prices-columns-missing")
    elif current_raw:
        indices = [current_header.index(name) for name in ("model/sku", "offer id", "delivered cost", "currency", "checked")]
        for row in current_raw:
            if len(row) != len(current_header):
                issues.append("current-prices-row-invalid")
            else:
                current.append([row[index] for index in indices])
    lifecycle = _rows(prices, "offer-lifecycle", 8, issues)
    offers: dict[str, list[str]] = {}
    for row in lifecycle:
        offer_id, state = row[0].strip(), row[3].strip()
        if not offer_id or offer_id in offers or state not in {"active", "sold", "withdrawn", "expired", "unknown"}:
            issues.append("offer-lifecycle-row-invalid")
        else:
            offers[offer_id] = row
    gaps = _rows(prices, "delivered-cost-gaps", 8, issues)
    open_gap_models = {
        row[0].strip() for row in gaps
        if row[2].strip().lower() not in {"", "none", "not-applicable"}
    }
    for row in current:
        model, offer_id, delivered = row[0].strip(), row[1].strip(), row[2].strip().lower()
        if not offer_id or offer_id not in offers:
            issues.append("current-price-offer-missing")
        elif offers[offer_id][3].strip() != "active":
            issues.append("current-price-offer-not-active")
        if model in open_gap_models and delivered not in {"unknown", "pending", "not-calculated"}:
            issues.append("delivered-cost-overstates-open-gap")

    reliability = _rows(facts, "reliability-evidence", 9, issues)
    allowed_tiers = {
        "recall-regulator", "owner-survey", "recurring-failure-thread",
        "service-bulletin", "parts-service-evidence",
    }
    allowed_treatments = {"narrative-only", "record-only", "scoring-criterion"}
    for row in reliability:
        tier, treatment, approval = row[2].strip(), row[6].strip(), row[7].strip()
        if tier not in allowed_tiers or treatment not in allowed_treatments:
            issues.append("reliability-evidence-row-invalid")
        if treatment == "scoring-criterion" and approval not in decisions:
            issues.append("reliability-scoring-decision-missing")

    handoffs = _rows(handoff, "route-handoff", 9, issues)
    if agent_mode in {"true-independent", "sequential-rederivation"} and not handoffs:
        issues.append("route-handoff-missing")
    if any(not all(cell.strip() for cell in row) for row in handoffs):
        issues.append("route-handoff-row-incomplete")

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "ranking_runs": len(ranking),
            "ranking_revisions": len(revisions),
            "current_offers": len(current),
            "active_offer_records": sum(1 for row in lifecycle if row[3].strip() == "active"),
            "open_delivered_cost_gaps": len(open_gap_models),
            "reliability_rows": len(reliability),
            "handoff_rows": len(handoffs),
        },
    }
