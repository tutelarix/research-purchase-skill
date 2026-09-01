#!/usr/bin/env python3
"""Executable acceptance rules for P3-24 and P3-25.

P3-24: a one-line `- Field: value` must be read from that line only.  `\\s`
matches a newline, so an empty field used to swallow the line below it and the
IDs on that line were read as the field's own value.

P3-25: criterion-strength elicitation is append-only per narrowing round.  A
buyer who changes a strength after seeing real options gets a NEW row, never an
edit to the earlier answer.
"""

from __future__ import annotations

import unittest

from _coverage_rules import _summary_int
from _decision_provenance import (
    validate_decision_supersession,
    validate_hard_constraint_provenance,
    validate_reopen_authority,
)
from _coverage_rules import (
    _hard_product_constraint_ids, _matching_reopen_record, _summary_int as _summary,
)
from _narrowing import _marker
from _process_contract import validate_intake_review


# ---------------------------------------------------------------- P3-24 ----

EMPTY_LINKS_THEN_SUPERSEDING_LINE = """### D-018 - rain criterion recorded
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: rain must not get in
- Status: active
- Links / supersedes:
- Superseding decision: D-019 (rain moved to soft after the market was shown)

### D-019 - rain criterion after seeing the market
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: after the prices I can live with soft
- Status: active
- Links / supersedes:
"""

GENUINE_LINKS_LINE = """### D-019 - rain criterion recorded
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: rain must not get in
- Status: superseded
- Links / supersedes:

### D-020 - rain criterion after seeing the market
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: after the prices I can live with soft
- Status: active
- Links / supersedes: D-019 (strength moved from hard to soft)
"""

GENUINE_LINKS_LINE_TARGET_STILL_ACTIVE = GENUINE_LINKS_LINE.replace(
    "- Status: superseded", "- Status: active", 1
)

EMPTY_STATUS_THEN_NEXT_FIELD = """### D-030 - a decision whose status was left blank
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: keep going for now
- Status:
- Links / supersedes:
"""

EMPTY_USER_WORDS_THEN_NEXT_FIELD = """### D-040 - reopen request
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated:
- Normalized decision: reopen E2 because the buyer changed the rain criterion
- Reopens phase: E2
- Status: active
- Links / supersedes:
"""

LABEL_LINE_WITHOUT_A_COLON = """### D-041 - reopen request
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated - none were recorded
- Normalized decision: reopen E2 because the rain criterion changed after the census
- Reopens phase: E2
- Status: active
- Links / supersedes:
"""

EMPTY_REOPENS_PHASE_THEN_PROSE = """### D-041 - reopen request
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: please reopen the inventory, I changed my mind
- Reopens phase:
E2 had already been sealed when this came up
- Status: active
- Links / supersedes:
"""


class P324OneLineFields(unittest.TestCase):
    def test_p3_24_an_empty_links_field_does_not_swallow_the_next_line(self) -> None:
        report = validate_decision_supersession(EMPTY_LINKS_THEN_SUPERSEDING_LINE)
        self.assertEqual(report["details"]["supersession_links"], 0, report)
        self.assertEqual(report["details"]["superseded_decisions"], 0, report)
        self.assertNotIn("superseded-decision-still-active", report["issues"])

    def test_p3_24_a_declared_supersession_on_that_line_is_still_read(self) -> None:
        report = validate_decision_supersession(GENUINE_LINKS_LINE)
        self.assertEqual(report["details"]["supersession_links"], 1, report)
        self.assertEqual(report["details"]["superseded_decisions"], 1, report)
        self.assertTrue(report["valid"], report)

    def test_p3_24_a_declared_supersession_still_polices_an_active_target(self) -> None:
        report = validate_decision_supersession(GENUINE_LINKS_LINE_TARGET_STILL_ACTIVE)
        self.assertIn("superseded-decision-still-active", report["issues"])

    def test_p3_24_an_empty_status_field_does_not_read_the_next_line(self) -> None:
        report = validate_decision_supersession(EMPTY_STATUS_THEN_NEXT_FIELD)
        self.assertNotIn("decision-status-invalid", report["issues"])

    def test_p3_24_an_empty_user_words_field_does_not_read_the_next_line(self) -> None:
        report = validate_reopen_authority(EMPTY_USER_WORDS_THEN_NEXT_FIELD, "D-040", "E2")
        self.assertIn("reopen-decision-without-user-words", report["issues"])

    def test_p3_24_an_empty_reopens_phase_field_does_not_read_the_next_line(self) -> None:
        report = validate_reopen_authority(EMPTY_REOPENS_PHASE_THEN_PROSE, "D-041", "E2")
        self.assertIn("reopen-decision-does-not-name-the-phase", report["issues"])

    def test_p3_24_a_label_line_without_a_colon_does_not_run_into_the_next_field(self) -> None:
        """`[^:]` matches a newline exactly as `\\s` does."""
        report = validate_reopen_authority(LABEL_LINE_WITHOUT_A_COLON, "D-041", "E2")
        self.assertFalse(report["valid"], report)
        self.assertIn("reopen-decision-without-user-words", report["issues"])

    def test_p3_24_an_unclosed_marker_does_not_swallow_the_following_lines(self) -> None:
        unclosed = "<!-- research-purchase:viewing-action=\n- three tents were shown -->\n"
        self.assertEqual(_marker(unclosed, "viewing-action"), [])
        self.assertEqual(
            _marker("<!-- research-purchase:viewing-action=three tents shown -->\n", "viewing-action"),
            ["three tents shown"],
        )

    def test_p3_24_an_empty_summary_number_does_not_read_the_next_line(self) -> None:
        content = "- In-scope total:\n12\n"
        self.assertIsNone(_summary_int(content, "In-scope total"))
        self.assertEqual(_summary_int("- In-scope total: 12\n", "In-scope total"), 12)


# ---------------------------------------------------------------- P3-25 ----

DECISIONS = """### D-001 - intake
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: standard depth and independent routes
- Status: active
- Links / supersedes:

### D-003 - the tent must keep us dry
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: the tent must keep us dry, that is not negotiable
- Status: superseded
- Links / supersedes:

### D-020 - rain criterion after the market was shown
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: after seeing the prices I can live with a soft rain rule
- Status: active
- Links / supersedes: D-003 (H-001 moves from hard to soft)

### D-021 - a decision recorded without the buyer saying anything
- Status: active
- Links / supersedes:

### D-022 - a decision whose buyer words are a placeholder
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: -
- Status: active
- Links / supersedes:

### D-040 - the rain rule reconfirmed after the impact was measured
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: yes, keep the hard rain rule after seeing what it removes
- Status: active
- Links / supersedes:
"""

NEW_HEADER = (
    "| Round | Criterion ID | Raised by | Neutral question | Choices offered "
    "| Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n"
    "|---:|---|---|---|---|---|---|---|---|\n"
)

OLD_HEADER = (
    "| Criterion ID | Raised by | Neutral question | Choices offered "
    "| Selected strength | Consequence shown | Decision ID | Hard confirmation ID |\n"
    "|---|---|---|---|---|---|---|---|\n"
)

CONSEQUENCE = {
    "hard": "removes-before-ranking",
    "soft": "ranks-only",
    "bonus": "bonus-only",
    "not-considered": "revisit-after-broad-list",
}


def elicitation_row(
    round_value: str,
    strength: str,
    *,
    criterion: str = "H-001",
    decision: str = "D-001",
) -> str:
    return (
        f"| {round_value} | {criterion} | user "
        "| How should rain protection affect the choice? "
        "| hard; soft; bonus; not-considered "
        f"| {strength} | {CONSEQUENCE[strength]} | {decision} | not-required |\n"
    )


def old_shaped_row(strength: str, *, criterion: str = "H-001") -> str:
    return (
        f"| {criterion} | user "
        "| How should rain protection affect the choice? "
        "| hard; soft; bonus; not-considered "
        f"| {strength} | {CONSEQUENCE[strength]} | D-001 | not-required |\n"
    )


#: B5/R11-F1: a blocker stands on a scale the buyer was shown, so a fixture that
#: elicits `hard` carries the row that scale lives in.  Harmless for the rest:
#: a scale row for a criterion whose strength is not `hard` is refused, so this
#: is written only when the fixture asks for one.
LEVEL_SCALE_ROW = (
    "| H-001 | dew · ordinary summer rain · heavy thunderstorm "
    "| ordinary summer rain | D-001 |"
)


def intake_contract(
    elicitation: str,
    *,
    requirement_type: str = "soft-threshold",
    header: str = NEW_HEADER,
    extra_requirements: str = "",
    level_scale: str = "",
) -> str:
    menu = "".join(
        f"| item-{index} | later-viewing | discuss | D-001 |\n" for index in range(6)
    )
    return f"""<!-- research-purchase:section=research-depth-plan -->
| Depth | Selected | Groups | Surfaces | Brands | E2.1 | Decision ID |
|---|---|---|---|---|---|---|
| quick | no | 3 | 3 | 10 | triaged-relevant-brands | none |
| standard | yes | 5 | 5 | 30 | triaged-relevant-brands | D-001 |
| full | no | 8 | 8 | 60 | triaged-relevant-brands | none |

<!-- research-purchase:section=research-budget -->
| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |
|---|---|---|---|---|---|
| finalists | 7 | 12-17 | 84-119 | yes | D-001 |

<!-- research-purchase:section=forgotten-criteria-menu -->
| Family | Treatment | Wording | Decision |
|---|---|---|---|
{menu}
<!-- research-purchase:section=agent-mode-choice -->
| Mode | Owner | Independent | Decision |
|---|---|---|---|
| true-independent | cross-system-ai | true | D-001 |

<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-001 | rain must not get in | {requirement_type} | product | single | none | camping in rain | D-001 |
{extra_requirements}
<!-- research-purchase:section=coverage-contract -->
| Field | Value |
|---|---|
| Market | EU |
| New / used scope | new |
| Product class | family tent |
| Model-year range | current |
| Channel set | retail |
| Price band | up to 1200 |
| Hard product constraints | none |

<!-- research-purchase:section=criterion-level-scale -->
| Criterion ID | Levels weakest to strongest | Blocker level | Decision ID |
|---|---|---|---|
{level_scale}
<!-- research-purchase:section=criterion-strength-elicitation -->
{header}{elicitation}"""


def review(contract: str) -> dict:
    return validate_intake_review(contract, "", DECISIONS, "true-independent")


CHANGED = elicitation_row("1", "hard") + elicitation_row("2", "soft", decision="D-020")


class P325ElicitationRounds(unittest.TestCase):
    def test_p3_25_a_changed_strength_is_a_new_row_for_the_next_round(self) -> None:
        """The pilot case: rain moved hard -> soft after the market was shown."""
        report = review(intake_contract(CHANGED, requirement_type="soft-threshold"))
        self.assertTrue(report["valid"], report)

    def test_p3_25_the_requirement_type_is_checked_against_the_latest_round(self) -> None:
        report = review(intake_contract(CHANGED, requirement_type="hard"))
        self.assertIn("hard-requirement-strength-mismatch", report["issues"])

    def test_p3_25_two_rows_for_one_criterion_in_one_round_are_named(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard") + elicitation_row("1", "soft", decision="D-020")
            )
        )
        self.assertIn("criterion-strength-round-duplicate", report["issues"])

    def test_p3_25_rounds_out_of_order_for_one_criterion_are_named(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard")
                + elicitation_row("2", "soft", decision="D-020")
                + elicitation_row("1", "bonus", decision="D-020")
            )
        )
        self.assertIn("criterion-strength-round-order-invalid", report["issues"])

    def test_p3_25_a_round_that_is_not_a_positive_integer_is_named(self) -> None:
        for value in ("0", "-1", "two", "1.5", ""):
            with self.subTest(round=value):
                report = review(intake_contract(elicitation_row(value, "soft")))
                self.assertIn("criterion-strength-round-invalid", report["issues"])

    def test_p3_25_a_single_row_project_is_still_valid(self) -> None:
        report = review(intake_contract(elicitation_row("1", "soft")))
        self.assertTrue(report["valid"], report)

    def test_p3_25_the_old_shaped_table_fails_on_the_header_not_silently(self) -> None:
        report = review(intake_contract(old_shaped_row("soft"), header=OLD_HEADER))
        self.assertFalse(report["valid"], report)
        self.assertIn("criterion-strength-columns-invalid", report["issues"])

    def test_p3_25_two_criteria_each_with_their_own_rounds_stay_independent(self) -> None:
        elicitation = (
            elicitation_row("1", "hard", criterion="H-001")
            + elicitation_row("1", "soft", criterion="H-002")
            + elicitation_row("2", "soft", criterion="H-001", decision="D-020")
        )
        report = review(
            intake_contract(
                elicitation,
                requirement_type="soft-threshold",
                extra_requirements=(
                    "| H-002 | vestibule | soft-threshold | product | single | none | wet gear | D-001 |"
                ),
            )
        )
        self.assertTrue(report["valid"], report)


# --------------------------------------------------- P3-25 round 2: B/D/E ----


class P325ChangeAuthority(unittest.TestCase):
    """B: a new round that changes a strength needs its own decision."""

    def test_b_reusing_the_earlier_decision_for_a_reversal_is_named(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "soft", decision="D-003"),
            )
        )
        self.assertIn("criterion-strength-change-reuses-decision", report["issues"])

    def test_b_a_reversal_citing_a_decision_without_buyer_words_is_named(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "soft", decision="D-021"),
            )
        )
        self.assertIn("criterion-strength-change-without-user-words", report["issues"])

    def test_b_a_reversal_with_its_own_decision_in_the_buyers_words_is_valid(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "soft", decision="D-020"),
            )
        )
        self.assertTrue(report["valid"], report)

    def test_b_repeating_the_same_strength_may_reuse_the_decision(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "soft", decision="D-001")
                + elicitation_row("2", "soft", decision="D-001"),
            )
        )
        self.assertTrue(report["valid"], report)

    def test_b_a_reversal_declaring_every_earlier_active_decision_is_valid(self) -> None:
        """The honest shape declares each earlier active decision about the criterion.

        Round 2 accepted a declaration against ONE decision as cover for the
        rest; that let a decision supersede a stale note the agent wrote itself
        and contradict the buyer for free.  The declaration is per earlier
        decision: `D-###` for what it overturns, `no-supersede: D-###` for what
        it leaves standing.
        """
        report = validate_decision_supersession(DECLARED_REVERSAL)
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["supersession_links"], 1, report)

    def test_b_declaring_only_one_of_two_earlier_decisions_still_fires(self) -> None:
        report = validate_decision_supersession(
            DECLARED_REVERSAL.replace("; no-supersede: D-010", "", 1)
        )
        self.assertIn("decision-contradiction-undeclared", report["issues"])

    def test_b_superseding_a_stale_agent_note_is_not_cover_for_the_buyer(self) -> None:
        """The round-2 escape clause read this as declared. It is not."""
        report = validate_decision_supersession(STALE_NOTE_AS_COVER)
        self.assertIn("decision-contradiction-undeclared", report["issues"])

    def test_b_a_silent_reversal_is_still_an_undeclared_contradiction(self) -> None:
        report = validate_decision_supersession(SILENT_REVERSAL)
        self.assertIn("decision-contradiction-undeclared", report["issues"])

    def test_b_a_declared_reversal_still_needs_the_target_marked_superseded(self) -> None:
        report = validate_decision_supersession(
            DECLARED_REVERSAL.replace(
                "- Status: superseded", "- Status: active", 1
            )
        )
        self.assertIn("superseded-decision-still-active", report["issues"])


def _decision(identifier: str, words: str, status: str, links: str) -> str:
    body = "### %s - rain criterion\n" % identifier
    if words:
        body += "<!-- research-purchase:field=user-words -->\n"
        body += "- User's words, only if actually stated: %s\n" % words
    body += "- Status: %s\n- Links / supersedes: %s\n- Criterion: H-001\n\n" % (
        status,
        links,
    )
    return body


# D-010 is the measured-impact confirmation every hard rule must carry, so a
# real project always has a third active decision naming the same criterion.
DECLARED_REVERSAL = (
    _decision("D-003", "the tent must keep us dry, that is not negotiable", "superseded", "")
    + _decision("D-010", "yes, keep the hard rule after seeing what it removes", "active", "")
    + _decision(
        "D-020",
        "after seeing the prices I can live with a soft rain rule",
        "active",
        "D-003 (H-001 moves from hard to soft); no-supersede: D-010",
    )
)

# The audit shape for finding 4: D-050 supersedes a stale note the agent wrote
# itself, and says nothing about the buyer's own still-active hard decision.
STALE_NOTE_AS_COVER = (
    _decision("D-002", "", "superseded", "")
    + _decision("D-003", "the tent must keep us dry, that is not negotiable", "active", "")
    + _decision("D-050", "-", "active", "D-002")
)

SILENT_REVERSAL = (
    _decision("D-003", "the tent must keep us dry, that is not negotiable", "active", "")
    + _decision(
        "D-020", "after seeing the prices I can live with a soft rain rule", "active", ""
    )
)


class P325RoundSequence(unittest.TestCase):
    """D and E: a round number is not a free label, and it is bounded."""

    def test_d_a_round_that_skips_a_number_is_named(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard")
                + elicitation_row("97", "soft", decision="D-020"),
            )
        )
        self.assertIn("criterion-strength-round-sequence-gap", report["issues"])

    def test_d_a_first_round_other_than_one_is_named(self) -> None:
        report = review(intake_contract(elicitation_row("2", "soft")))
        self.assertIn("criterion-strength-round-sequence-gap", report["issues"])

    def test_d_contiguous_rounds_from_one_are_valid(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard")
                + elicitation_row("2", "soft", decision="D-020")
                + elicitation_row("3", "soft", decision="D-020"),
            )
        )
        self.assertTrue(report["valid"], report)

    def test_e_a_very_long_round_cell_is_a_named_issue_not_an_exception(self) -> None:
        report = review(intake_contract(elicitation_row("9" * 100000, "soft")))
        self.assertIn("criterion-strength-round-invalid", report["issues"])


class P3ProvenanceAfterDowngrade(unittest.TestCase):
    """C: a downgraded requirement may not keep its hard-provenance row."""

    CONTRACT = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-001 | rain must not get in | TYPE | product | single | none | camping in rain | D-003 |
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-001 | US-001 | user-stated | D-003 | D-003 |
"""

    def test_c_a_provenance_row_for_a_downgraded_requirement_is_named(self) -> None:
        report = validate_hard_constraint_provenance(
            self.CONTRACT.replace("TYPE", "soft-threshold"), DECISIONS
        )
        self.assertFalse(report["valid"], report)
        self.assertIn(
            "hard-constraint-provenance-requirement-not-hard", report["issues"]
        )

    def test_c_a_downgrade_beside_another_hard_rule_is_still_named(self) -> None:
        contract = self.CONTRACT.replace("TYPE", "soft-threshold").replace(
            "<!-- research-purchase:section=hard-constraint-provenance -->",
            "| H-002 | poles must be alloy | hard | product | single | alloy | strength | D-003 |\n"
            "<!-- research-purchase:section=hard-constraint-provenance -->",
        )
        report = validate_hard_constraint_provenance(contract, DECISIONS)
        self.assertIn(
            "hard-constraint-provenance-requirement-not-hard", report["issues"]
        )

    def test_c_a_row_naming_an_unknown_requirement_is_still_unknown(self) -> None:
        contract = self.CONTRACT.replace("TYPE", "soft-threshold").replace(
            "| H-001 | US-001 |", "| H-404 | US-001 |"
        )
        report = validate_hard_constraint_provenance(contract, DECISIONS)
        self.assertIn(
            "hard-constraint-provenance-requirement-unknown", report["issues"]
        )
        self.assertNotIn(
            "hard-constraint-provenance-requirement-not-hard", report["issues"]
        )

    def test_c_a_row_for_a_still_hard_requirement_is_not_flagged(self) -> None:
        report = validate_hard_constraint_provenance(
            self.CONTRACT.replace("TYPE", "hard"), DECISIONS
        )
        self.assertNotIn(
            "hard-constraint-provenance-requirement-not-hard", report["issues"]
        )


class P3RequirementTypeEnum(unittest.TestCase):
    """1: the requirement `Type` cell is an enum, and the mapping is total."""

    def test_a_type_outside_the_enum_is_named(self) -> None:
        for value in ("junk", "", "soft", "bonus"):
            with self.subTest(type=value):
                report = review(
                    intake_contract(elicitation_row("1", "hard"), requirement_type=value)
                )
                self.assertIn("requirement-type-invalid", report["issues"])

    def test_a_buyer_hard_recorded_as_preference_no_longer_passes(self) -> None:
        """The audit repro: the criterion stops removing products, silently."""
        report = review(
            intake_contract(elicitation_row("1", "hard"), requirement_type="preference")
        )
        self.assertFalse(report["valid"], report)
        self.assertIn("preference-requirement-strength-mismatch", report["issues"])

    def test_a_buyer_hard_recorded_as_context_no_longer_passes(self) -> None:
        report = review(
            intake_contract(elicitation_row("1", "hard"), requirement_type="context")
        )
        self.assertIn("context-requirement-strength-mismatch", report["issues"])

    def test_a_a_non_functional_constraint_never_carries_a_hard_strength(self) -> None:
        """`hard` removes before ranking; this type explicitly does not exclude.

        `references/scoring.md` calls it "mandatory to verify but not assumed
        from incidental evidence"; the robustness template says "it does not
        automatically exclude the model"; the facts template routes it to
        `pending-verification`.  It ranks and it blocks a freeze until verified.
        """
        report = review(
            intake_contract(
                elicitation_row("1", "hard"),
                requirement_type="non-functional-constraint",
            )
        )
        self.assertIn(
            "non-functional-requirement-strength-mismatch", report["issues"]
        )

    def test_a_retyping_a_buyer_hard_criterion_cannot_shed_the_provenance_chain(self) -> None:
        """The exploit: no elicitation row changes, so no authority check runs.

        `validate_hard_constraint_provenance` and
        `_coverage_rules._hard_product_constraint_ids` both key on `Type ==
        hard`, so retyping the cell alone used to switch off the provenance
        chain and the E2 measured-impact confirmation together.
        """
        contract = intake_contract(
            elicitation_row("1", "hard"), requirement_type="non-functional-constraint"
        )
        report = review(contract)
        self.assertFalse(report["valid"], report)
        self.assertIn(
            "non-functional-requirement-strength-mismatch", report["issues"]
        )
        # The retyped row is indeed invisible to both hard-constraint readers --
        # which is exactly why the intake gate has to stop it.
        self.assertEqual(_hard_product_constraint_ids(contract), set())
        self.assertEqual(
            validate_hard_constraint_provenance(contract, DECISIONS)["details"][
                "hard_constraints"
            ],
            0,
        )

    def test_a_the_two_type_readers_agree_on_case(self) -> None:
        contract = intake_contract(
            elicitation_row("1", "hard"), requirement_type="Hard",
            level_scale=LEVEL_SCALE_ROW,
        )
        self.assertTrue(review(contract)["valid"], review(contract))
        self.assertEqual(_hard_product_constraint_ids(contract), {"H-001"})
        self.assertEqual(
            validate_hard_constraint_provenance(contract, DECISIONS)["details"][
                "hard_constraints"
            ],
            1,
        )

    def test_a_every_legal_type_has_a_strength_that_validates(self) -> None:
        for requirement_type, strength in (
            ("hard", "hard"),
            ("non-functional-constraint", "soft"),
            ("non-functional-constraint", "not-considered"),
            ("soft-threshold", "soft"),
            ("preference", "soft"),
            ("residual-bonus", "bonus"),
            ("context", "not-considered"),
        ):
            with self.subTest(type=requirement_type):
                report = review(
                    intake_contract(
                        elicitation_row("1", strength),
                        requirement_type=requirement_type,
                        level_scale=LEVEL_SCALE_ROW if strength == "hard" else "",
                    )
                )
                self.assertTrue(report["valid"], report)


class P3ChangeAuthorityDepth(unittest.TestCase):
    """2 and 3: no-op laundering, and placeholders are not the buyer's words."""

    def test_b_an_intervening_no_op_round_cannot_launder_the_old_decision(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "hard", decision="D-040")
                + elicitation_row("3", "soft", decision="D-003"),
            )
        )
        self.assertIn("criterion-strength-change-reuses-decision", report["issues"])

    def test_b_a_no_op_round_followed_by_a_fresh_decision_is_valid(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "hard", decision="D-040")
                + elicitation_row("3", "soft", decision="D-020"),
            )
        )
        self.assertTrue(report["valid"], report)

    def test_c_a_placeholder_is_not_the_buyers_words_for_a_change(self) -> None:
        report = review(
            intake_contract(
                elicitation_row("1", "hard", decision="D-003")
                + elicitation_row("2", "soft", decision="D-022"),
            )
        )
        self.assertIn("criterion-strength-change-without-user-words", report["issues"])

    def test_c_a_placeholder_is_not_the_buyers_words_for_a_supersession(self) -> None:
        for placeholder in ("-", "n/a", "tbd", "none", "?", "unknown"):
            with self.subTest(words=placeholder):
                log = (
                    _decision(
                        "D-003",
                        "the tent must keep us dry, that is not negotiable",
                        "superseded",
                        "",
                    )
                    + _decision("D-020", placeholder, "active", "D-003")
                )
                report = validate_decision_supersession(log)
                self.assertIn("supersede-without-fresh-user-words", report["issues"])

    def test_c_real_buyer_words_still_carry_a_supersession(self) -> None:
        log = (
            _decision(
                "D-003", "the tent must keep us dry, that is not negotiable", "superseded", ""
            )
            + _decision(
                "D-020", "after seeing the prices I can live with soft", "active", "D-003"
            )
        )
        self.assertTrue(validate_decision_supersession(log)["valid"])


def _crlf(value: str) -> str:
    return value.replace("\n", "\r\n")


class P3CrlfProjects(unittest.TestCase):
    """6: a project saved with CRLF must not fail partially and silently.

    Tables survive CRLF because they go through `splitlines()` and `.strip()`,
    so a CRLF project used to pass its table checks while every one-line field
    read as absent -- the worst possible shape for a validator to fail in.
    """

    def test_d_a_summary_number_is_read_from_a_crlf_note(self) -> None:
        self.assertEqual(_summary(_crlf("- In-scope total: 12\n"), "In-scope total"), 12)

    def test_d_a_marker_value_is_read_from_a_crlf_note(self) -> None:
        self.assertEqual(
            _marker(
                _crlf("<!-- research-purchase:viewing-action=three tents shown -->\n"),
                "viewing-action",
            ),
            ["three tents shown"],
        )

    def test_d_a_reopen_authority_is_read_from_a_crlf_log(self) -> None:
        log = _crlf(
            "### D-041 - reopen request\n"
            "<!-- research-purchase:field=user-words -->\n"
            "- User's words, only if actually stated: please reopen the inventory, I changed my mind\n"
            "- Reopens phase: E2\n"
            "- Status: active\n"
            "- Links / supersedes:\n"
        )
        self.assertTrue(validate_reopen_authority(log, "D-041", "E2")["valid"])

    def test_d_a_supersession_is_read_from_a_crlf_log(self) -> None:
        log = _crlf(
            _decision(
                "D-003", "the tent must keep us dry, that is not negotiable", "superseded", ""
            )
            + _decision(
                "D-020", "after seeing the prices I can live with soft", "active", "D-003"
            )
        )
        report = validate_decision_supersession(log)
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["details"]["supersession_links"], 1, report)

    def test_d_a_coverage_reopen_record_is_read_from_a_crlf_log(self) -> None:
        record = _crlf(
            "### D-030 - reopen coverage\n"
            "- Coverage impact: reopen\n"
            "- Reopens freeze basis: D-020\n"
            "- Changed coverage fields: Market, Price band\n"
        )
        self.assertEqual(
            _matching_reopen_record(
                record, basis_id="D-020", changed_fields=["Market", "Price band"]
            ),
            "D-030",
        )

    def test_d_an_empty_crlf_field_still_does_not_read_the_next_line(self) -> None:
        log = _crlf(
            "### D-018 - rain criterion recorded\n"
            "<!-- research-purchase:field=user-words -->\n"
            "- User's words, only if actually stated: rain must not get in\n"
            "- Status: active\n"
            "- Links / supersedes:\n"
            "- Superseding decision: D-019 (rain moved to soft)\n"
            "\n"
            "### D-019 - later note\n"
            "<!-- research-purchase:field=user-words -->\n"
            "- User's words, only if actually stated: keep the rain rule visible\n"
            "- Status: active\n"
            "- Links / supersedes:\n"
        )
        self.assertEqual(
            validate_decision_supersession(log)["details"]["supersession_links"], 0
        )


NAMES_H001 = DECISIONS + """
### D-060 - the rain criterion H-001 was agreed here
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: rain protection is what I care about most
- Status: active
- Links / supersedes:
"""


class P3RequirementIdentity(unittest.TestCase):
    """2: a requirement may not vanish out from under the decisions naming it."""

    def test_e_re_adding_a_criterion_under_a_fresh_id_is_named(self) -> None:
        """Deleting H-001's requirement AND elicitation rows left nothing dangling."""
        contract = intake_contract(
            elicitation_row("1", "soft", criterion="H-002")
        ).replace("| H-001 | rain must not get in |", "| H-002 | rain must not get in |", 1)
        report = validate_intake_review(contract, "", NAMES_H001, "true-independent")
        self.assertFalse(report["valid"], report)
        self.assertIn("intake-criterion-requirement-missing", report["issues"])

    def test_e_the_criterion_still_present_is_not_named(self) -> None:
        report = validate_intake_review(
            intake_contract(elicitation_row("1", "soft")), "", NAMES_H001, "true-independent"
        )
        self.assertTrue(report["valid"], report)

    def test_e_a_working_hypothesis_is_not_a_missing_requirement(self) -> None:
        """The live pilot's shape: `H-901` is an agent hypothesis, not a criterion."""
        log = NAMES_H001 + """
### D-061 - freeze reopened
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: yes, reopen it and show me the spread
- Reopens freeze basis: H-901
- Status: active
- Links / supersedes:

### H-901 - agent working hypothesis: waterproof threshold
- Status: resolved
- Kind: agent-hypothesis, not a user decision
"""
        report = validate_intake_review(
            intake_contract(elicitation_row("1", "soft")), "", log, "true-independent"
        )
        self.assertTrue(report["valid"], report)

    def test_e_a_criterion_named_only_by_a_retired_decision_is_not_named(self) -> None:
        log = DECISIONS.replace(
            "(H-001 moves from hard to soft)", "(strength moved after the market)", 1
        ) + """
### D-060 - the rain criterion H-001 was agreed here
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated: rain protection is what I care about most
- Status: superseded
- Links / supersedes:
"""
        contract = intake_contract(
            elicitation_row("1", "soft", criterion="H-002")
        ).replace("| H-001 | rain must not get in |", "| H-002 | rain must not get in |", 1)
        report = validate_intake_review(contract, "", log, "true-independent")
        self.assertNotIn("intake-criterion-requirement-missing", report["issues"])


class P3ContradictionDiagnostic(unittest.TestCase):
    """3: the rule is unchanged; the report now says which pair is undeclared."""

    THREE_EARLIER = (
        _decision("D-003", "the tent must keep us dry, that is not negotiable", "active", "")
        + _decision("D-010", "yes, keep the hard rule after seeing what it removes", "active", "")
        + _decision("D-011", "and keep it after the second measurement too", "active", "")
    )

    def test_f_the_offending_pairs_are_named(self) -> None:
        log = self.THREE_EARLIER + _decision(
            "D-020",
            "after seeing the prices I can live with a soft rain rule",
            "active",
            "no-supersede: D-003; no-supersede: D-010",
        )
        report = validate_decision_supersession(log)
        self.assertIn("decision-contradiction-undeclared", report["issues"])
        self.assertIn("D-020 vs D-011", report["details"]["undeclared_contradictions"])
        self.assertNotIn("D-020 vs D-003", report["details"]["undeclared_contradictions"])

    def test_f_one_missing_declaration_is_distinguishable_from_none(self) -> None:
        almost = self.THREE_EARLIER + _decision(
            "D-020", "I can live with a soft rain rule", "active",
            "no-supersede: D-003; no-supersede: D-010",
        )
        nothing = self.THREE_EARLIER + _decision(
            "D-020", "I can live with a soft rain rule", "active", ""
        )
        almost_pairs = validate_decision_supersession(almost)["details"][
            "undeclared_contradictions"
        ]
        nothing_pairs = validate_decision_supersession(nothing)["details"][
            "undeclared_contradictions"
        ]
        self.assertEqual(
            validate_decision_supersession(almost)["issues"],
            validate_decision_supersession(nothing)["issues"],
        )
        # The declarations D-020 did make are visible as the pairs it no longer
        # appears in; only the missing one is left to act on.
        self.assertEqual(
            [pair for pair in almost_pairs if pair.startswith("D-020 ")],
            ["D-020 vs D-011"],
        )
        self.assertEqual(
            [pair for pair in nothing_pairs if pair.startswith("D-020 ")],
            ["D-020 vs D-003", "D-020 vs D-010", "D-020 vs D-011"],
        )

    def test_f_a_clean_log_names_no_pairs(self) -> None:
        report = validate_decision_supersession(DECLARED_REVERSAL)
        self.assertEqual(report["details"]["undeclared_contradictions"], [])


if __name__ == "__main__":
    unittest.main()
