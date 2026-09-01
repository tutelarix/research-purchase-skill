"""What a score means, and what happens to the list once it is scored.

Sections C and D of the plan.  C decides the first, D the second, and the worst
single failure of the third pilot sits across both: a list that looked like a
ranking and was not, from which the tent the buyer eventually bought had been
replaced by lower-scoring models.

Everything here is a closed vocabulary plus the rule that reads it.  The
vocabularies are shipped so that a template, a gate and a report cannot drift
apart; the rules are deliberately small, because most of C and D is about what
the agent asks and shows, and only some of that leaves a record a check can
read.  Where a rule has nothing to read, it is written in the references and
said to rest on instruction -- never asserted here as if it were enforced.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

try:
    from _coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    from ._coverage_rules import (
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
    )


DECISION_ID = re.compile(r"D-\d{3,}")
HYPOTHESIS_ID = re.compile(r"H-\d{3,}")

# --------------------------------------------------------------------------
# C1 -- a value function has a shape, and the shape belongs to the buyer.
# --------------------------------------------------------------------------
#: The four shapes, with what each says about the buyer rather than about the
#: characteristic.  The owner's example is the whole argument: for a driver who
#: dislikes waiting at lights, 8 seconds to 100 is the limit and 12 seconds is
#: very bad -- the penalty accelerates downward while 6 and 5 seconds barely
#: differ.  For a racer the same characteristic is linear.  Same number, same
#: units, different shape, because the shape is a fact about the person.
VALUE_FUNCTION_SHAPES: dict[str, str] = {
    "threshold-with-saturation": (
        "falls away sharply below the buyer's level and is nearly flat above it"
    ),
    "linear": "rises across the whole range; more is always better",
    "stepped": "discrete levels the buyer treats as different in kind",
    "window": "an optimum, worse in both directions",
}
#: Shapes that break somewhere, so the place they break has to be recorded.
#: `linear` is the one that does not: it has no break point by definition, and
#: demanding one would be asking the buyer where a straight line bends.
SHAPES_NEEDING_BREAK_POINT = frozenset(
    {"threshold-with-saturation", "stepped", "window"}
)

# --------------------------------------------------------------------------
# C2 -- blocker, hard limit and soft limit are three mechanisms, not one scale.
# --------------------------------------------------------------------------
#: `level -> (what it does to the model, the scoring mode that does it)`.
#: Today all three were one weight scale, so a criterion the buyer called hard
#: filtered nothing and merely weighed a lot.
CRITERION_MECHANISMS: dict[str, tuple[str, str]] = {
    "blocker": ("removes the model and records why", "enforce"),
    "hard-limit": ("scores zero below the threshold; the model stays", "score-zero"),
    "soft-limit": ("ranks only", "rank-only"),
}


def threshold_is_confirmed(basis_id: object, boundary: object = "") -> bool:
    """Whether a threshold is a number the buyer confirmed, not one proposed to him.

    C3, and the defect is exactly one thing: where the number came from.  The
    mechanism was never at fault -- had the buyer named 3000 mm, removing the
    three tents would have been the skill working correctly, the 183 cm one
    included.  What happened instead is that `H-901`, an agent hypothesis
    recorded as deferred *until the census*, simply began to act.

    A threshold is confirmed when its basis is a buyer decision (`D-###`).  An
    `H-###` basis is a proposal, and a boundary whose own text still defers the
    number is not a threshold at all yet, whatever its basis says.
    """
    basis = str(basis_id or "").strip()
    if not DECISION_ID.fullmatch(basis):
        return False
    return not threshold_is_deferred(boundary)


#: How a boundary says, in any language, that its number has not been chosen.
#: Kept to phrases that state a postponement; a boundary that merely mentions
#: the census is describing evidence, not deferring a number.
DEFERRED_THRESHOLD_MARKERS = (
    "will be chosen", "to be chosen", "to be decided", "not yet chosen",
    "after the census", "until the census", "deferred",
    # The pilot states its own postponement in Ukrainian; escaped so the
    # package stays ASCII.
    "\u0431\u0443\u0434\u0435 \u043e\u0431\u0440\u0430\u043d\u043e", "\u043f\u0456\u0441\u043b\u044f \u043f\u0435\u0440\u0435\u043f\u0438\u0441\u0443",  # bude obrano, pislia perepysu
    "\u0434\u043e \u043f\u0435\u0440\u0435\u043f\u0438\u0441\u0443", "\u0432\u0456\u0434\u043a\u043b\u0430\u0434\u0435\u043d\u043e",  # do perepysu, vidkladeno
)


def threshold_is_deferred(boundary: object) -> bool:
    """Whether a boundary's own words postpone the number it is supposed to carry."""
    text = " ".join(str(boundary or "").casefold().split())
    return any(marker in text for marker in DEFERRED_THRESHOLD_MARKERS)


#: The requirement type whose whole meaning is `removes-before-ranking`.  A
#: threshold on any other type ranks, and an unconfirmed number that only ranks
#: is a warning; one that removes models is the third pilot's defect itself.
BLOCKING_REQUIREMENT_TYPE = "hard"


def validate_threshold_provenance(
    decision_contract: str,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """C3: no number becomes a blocker without the buyer confirming that number."""
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "hard-constraint-boundaries"
    )
    types = requirement_types(decision_contract)
    issues: list[str] = []
    warnings: list[str] = []
    unconfirmed: list[str] = []
    deferred: list[str] = []
    enforcing: list[str] = []
    if not header:
        return issues, warnings, {
            "thresholds_recorded": 0, "thresholds_unconfirmed": [],
            "thresholds_deferred": [], "thresholds_enforced_unconfirmed": [],
        }
    index = {name.strip(): position for position, name in enumerate(header)}
    basis_at = index.get("basis id")
    boundary_at = index.get("evidence policy")
    accepted_at = index.get("accepted source labels")
    requirement_boundaries = requirement_boundary_text(decision_contract)
    for row in rows:
        if len(row) != len(header) or basis_at is None:
            continue
        constraint_id = row[0].strip()
        basis = row[basis_at].strip()
        # The number, where a boundary states one, lives in the accepted-labels
        # cell; the evidence policy says what kind of source may carry it.
        boundary = " ".join(
            row[position].strip()
            for position in (boundary_at, accepted_at)
            if position is not None
        )
        if threshold_is_deferred(boundary):
            deferred.append(constraint_id)
        if not threshold_is_confirmed(basis, boundary):
            unconfirmed.append(constraint_id)
            # R13-F1(a). This used to require the declared type to be `hard`,
            # and so it stayed silent on the one case it was written for: the
            # third pilot records `H-002` as `soft-threshold` while a number in
            # its requirement boundary removed nine tents. A declared type is
            # what the contract says; a number is what acts. Any threshold the
            # buyer never confirmed that nevertheless states a number is
            # refused, whatever the type column says.
            states_a_number = _number(
                boundary + " " + requirement_boundaries.get(constraint_id, "")
            ) is not None
            if (
                types.get(constraint_id, "") == BLOCKING_REQUIREMENT_TYPE
                or states_a_number
            ):
                enforcing.append(constraint_id)
    if enforcing:
        issues.append(
            "hard-constraint-unconfirmed-threshold-enforced:" + ",".join(enforcing)
        )
    if unconfirmed:
        # Not a refusal of the project: a deferred threshold is a legitimate
        # state the buyer chose. It is a refusal of the threshold's *authority*,
        # and the caller turns it into one by refusing to let it filter.
        warnings.append("hard-constraint-threshold-not-confirmed:" + ",".join(unconfirmed))
    return issues, warnings, {
        "thresholds_recorded": len([row for row in rows if len(row) == len(header)]),
        "thresholds_unconfirmed": unconfirmed,
        "thresholds_deferred": deferred,
        "thresholds_enforced_unconfirmed": enforcing,
    }


def requirement_types(decision_contract: str) -> dict[str, str]:
    """`constraint id -> requirement type`, from the contract's requirements table."""
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "requirements"
    )
    if not header:
        return {}
    type_at = next(
        (
            position
            for position, name in enumerate(header)
            if name.strip().casefold().startswith("type")
        ),
        None,
    )
    if type_at is None:
        return {}
    found: dict[str, str] = {}
    for row in rows:
        if len(row) != len(header) or not row[0].strip():
            continue
        found[row[0].strip()] = row[type_at].strip()
    return found


def requirement_boundary_text(decision_contract: str) -> dict[str, str]:
    """`constraint id -> the boundary the requirements table states for it`.

    The numbers a constraint actually acts with live here, not in the taxonomy
    row: the third pilot's `H-002` boundary reads "published tent hydrostatic
    head: 3000 mm and above good, 2000 mm acceptable with a note, an absent
    figure does not remove".
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "requirements"
    )
    if not header:
        return {}
    boundary_at = next(
        (
            position for position, name in enumerate(header)
            if name.strip().casefold().startswith("boundary")
        ),
        None,
    )
    if boundary_at is None:
        return {}
    found: dict[str, str] = {}
    for row in rows:
        if len(row) != len(header) or not row[0].strip():
            continue
        found[row[0].strip()] = row[boundary_at].strip()
    return found


def blocker_levels(decision_contract: str) -> dict[str, str]:
    """`criterion id -> the level the buyer named as his blocker`, from B5's scale.

    C1's break point is not a second question; it is this number read from the
    record B5 already keeps.  Asking again would be the two-record shape the
    owner collapsed.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        decision_contract, "criterion-level-scale"
    )
    required = ["criterion id", "levels weakest to strongest", "blocker level", "decision id"]
    if [name.strip() for name in header] != required:
        return {}
    found: dict[str, str] = {}
    for row in rows:
        if len(row) != len(header):
            continue
        criterion_id, _levels, blocker, _decision = (cell.strip() for cell in row)
        if criterion_id and blocker:
            found[criterion_id] = blocker
    return found


def validate_filter_cost(decision_contract: str) -> tuple[list[str], dict[str, Any]]:
    """C3 rule 4: a filter that removed a noticeable share shows what it removed.

    Not so the rule can be overturned -- so the buyer can see its price and
    decide to keep it, change the number, or make a named exception.
    """
    rows = parse_markdown_table_after_marker(
        decision_contract, "hard-constraint-impact-confirmations"
    )
    issues: list[str] = []
    silent: list[str] = []
    for row in rows:
        if len(row) != 6:
            continue
        constraint_id, before_raw, after_raw, lost, _decision, _status = (
            cell.strip() for cell in row
        )
        if not before_raw.isdigit() or not after_raw.isdigit():
            continue
        removed = int(before_raw) - int(after_raw)
        if removed > 0 and lost.casefold() in {"", "none", "-", "—"}:
            silent.append(f"{constraint_id}:{removed}")
    if silent:
        issues.append("hard-constraint-removed-without-naming-what:" + ",".join(silent))
    return issues, {"filters_with_recorded_cost": len(rows), "filters_silent": silent}


def _number(cell: object) -> float | None:
    """A cell as a number, ignoring units and thousands separators."""
    text = str(cell or "").replace("\u00a0", " ").replace(",", ".")
    found = re.search(r"-?\d+(?:\.\d+)?", text.replace(" ", ""))
    return float(found.group(0)) if found else None


def shape_contradicted_by_anchors(
    shape: str, break_point: object, anchors: "list[object]"
) -> str:
    """Whether the recorded anchors could not have come from the declared shape.

    R13-F5.  The shape was a label: a row saying `threshold-with-saturation`
    over four evenly spaced anchors is K-19 unchanged, and nothing said so.
    This does not reconstruct the buyer's curve -- it refuses the cases where
    the anchors and the word cannot both be true.

    `anchors` is worst, acceptable, good, best in the table's own order.
    """
    if shape == "linear":
        # A straight line has no break point, and a number in that cell means
        # the shape and the answer disagree about which question was asked.
        return "linear-with-a-break-point" if str(break_point or "").strip() else ""
    values = [_number(cell) for cell in anchors]
    if len(values) != 4 or any(value is None for value in values):
        return ""
    worst, acceptable, good, best = values  # type: ignore[misc]
    if shape == "window":
        # An optimum with worse on both sides cannot have its best value at an
        # end of the range the anchors span.
        span = sorted(values)
        return "" if span[0] < best < span[-1] else "window-whose-optimum-is-an-end"
    if shape == "threshold-with-saturation":
        first = abs(acceptable - worst)
        last = abs(best - good)
        point = _number(break_point)
        if point is not None and not min(worst, best) <= point <= max(worst, best):
            return "saturation-breaking-outside-its-own-anchors"
        if first and last < first:
            # Saturating means the same step of utility costs more and more
            # value once the buyer's level is passed. Anchors that tighten
            # towards `best` describe the opposite curve.
            return "saturation-whose-anchors-do-not-flatten"
    return ""


def shape_contradicted_by_curve(shape: str, value_points: "list[object]") -> str:
    """The same question asked of the curve the scorer will actually evaluate."""
    points: list[tuple[float, float]] = []
    for item in value_points or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                points.append((float(item[0]), float(item[1])))
            except (TypeError, ValueError):
                return ""
    if len(points) < 2:
        return ""
    points.sort()
    slopes = [
        (b[1] - a[1]) / (b[0] - a[0])
        for a, b in zip(points, points[1:]) if b[0] != a[0]
    ]
    if not slopes:
        return ""
    if shape == "linear":
        spread = max(slopes) - min(slopes)
        scale = max(abs(value) for value in slopes) or 1.0
        return "" if spread <= 1e-9 * scale else "linear-whose-curve-bends"
    if shape == "threshold-with-saturation":
        if len(slopes) < 2:
            # Two points are a straight line whatever the label says.
            return "saturation-declared-over-a-straight-line"
        # Saturation flattens towards the end the buyer wants, and which end
        # that is depends on the criterion, not on the order the points were
        # written in. This used to compare the last slope with the first, which
        # is only correct when more is better; every lower-better criterion --
        # mass, seat height, mileage -- was refused under every label it could
        # honestly wear. On the motorcycle run all three were simply left with
        # no shape at all, which is how the mass curve carrying twenty-two
        # percent of the weight went unexamined.
        good_end_is_last = points[-1][1] >= points[0][1]
        # Saturation flattens towards the end the buyer wants, and which end
        # that is depends on the criterion, not on the order the points were
        # written in. This used to compare the last slope with the first, which
        # is only correct when more is better; every lower-better criterion --
        # mass, seat height, mileage -- was refused under every label it could
        # honestly wear. On the motorcycle run all three were simply left with
        # no shape at all, which is how the mass curve carrying twenty-two
        # percent of the weight went unexamined.
        #
        # What this deliberately does NOT require is a slope that never rises
        # reading outward. A threshold curve is an S: nearly flat where every
        # value is already good, steep at the level the buyer named, and gentler
        # again out in the range where everything is bad. Demanding a monotone
        # slope refused exactly the shape the label describes -- the round that
        # added this tried it and had to take it back. A cliff nobody asked for
        # is caught where it actually goes wrong, in `threshold_basis`: the
        # motorcycle buyer declined a mass threshold in his own words, and that
        # is a provenance fault, not a geometry one.
        #
        # A curve that turns, though, is a window wearing another name.
        rising = [value > 1e-9 for value in slopes if abs(value) > 1e-9]
        if rising and len(set(rising)) > 1:
            return "saturation-over-a-curve-that-turns"
        good_end_is_last = points[-1][1] >= points[0][1]
        towards_good = abs(slopes[-1]) if good_end_is_last else abs(slopes[0])
        away_from_good = abs(slopes[0]) if good_end_is_last else abs(slopes[-1])
        return (
            "" if towards_good < away_from_good
            else "saturation-whose-curve-does-not-flatten"
        )
    if shape == "window":
        best_at = max(range(len(points)), key=lambda index: points[index][1])
        return (
            "" if 0 < best_at < len(points) - 1
            else "window-whose-optimum-is-an-end"
        )
    return ""


def blocker_level_for(
    criterion_cell: object, blocker_levels: Mapping[str, str] | None
) -> str:
    """Find B5's blocker level for a value-function row, however the row names it.

    The two records were built for different readers and they key differently.
    B5's scale is keyed by constraint id (`H-002`); the value-function table the
    third pilot actually wrote keys its rows by the criterion's name in the
    buyer's language (`\u0414\u043e\u0449 \u2014 \u0432\u043e\u0434\u043e\u0441\u0442\u0456\u0439\u043a\u0456\u0441\u0442\u044c \u0442\u0435\u043d\u0442\u0443`).  Comparing the two
    columns directly matches nothing on any real project, so the check that C1
    and B5 name one number would have been dead code on the only data we have.

    So the id may be the whole cell or may sit inside it, and the template
    shipped with this round puts it there.  A name-only cell finds nothing and
    is treated as a row with no blocker level, which is the honest reading: we
    do not know which criterion it is.
    """
    if not blocker_levels:
        return ""
    cell = str(criterion_cell or "").strip()
    direct = blocker_levels.get(cell)
    if direct:
        return direct
    for identifier in HYPOTHESIS_ID.findall(cell) + DECISION_ID.findall(cell):
        found = blocker_levels.get(identifier)
        if found:
            return found
    folded = cell.casefold()
    for key, level in blocker_levels.items():
        if key and key.casefold() == folded:
            return level
    return ""


#: The three summary lines where a shortlist says how big the pool was and what
#: cut it. They are prose in the buyer's language, but the rules they name carry
#: numbers, and a number is the same in every language.
NARROWED_LIST_LINES = (
    "Full inventory size", "User-approved size/range after discovery",
    "Actual assessed count",
)


def _numbers_in(text: str) -> set[str]:
    return set(re.findall(r"(?<!\d)(\d{2,})(?!\d)", str(text or "")))


def narrowed_list_summary(shortlist: str) -> str:
    """What the shortlist itself says about the pool and the rules that cut it."""
    found: list[str] = []
    for label in NARROWED_LIST_LINES:
        match = re.search(
            rf"^-[ \t]*{re.escape(label)}:[ \t]*(.*)$", shortlist, re.MULTILINE
        )
        if match:
            found.append(match.group(1))
    return " ".join(found)


def validate_impact_against_the_narrowed_list(
    decision_contract: str, shortlist: str
) -> tuple[list[str], list[str], dict[str, Any]]:
    """C3 rule 4, cross-checked instead of taken on trust.

    R13-F1.  Every other C3 reader keys on the contract having declared the
    constraint, so a rule that acted on the census and never became a contract
    row was invisible -- which is exactly what the 3000 mm floor was. The
    impact table is the agent's own before/after pair and it says `H-002 | 480 |
    480 | none`: nothing lost. The project's own shortlist says the list reached
    the ranking "after the rules he set (price 7000-35000, **floor from 3000
    mm**, no thin fibreglass, duplicates merged)". A documented cut stands
    beside a self-report of zero and nothing compared them. Now something does,
    and it compares by number, because a number survives translation.
    """
    issues: list[str] = []
    warnings: list[str] = []
    rows = parse_markdown_table_after_marker(
        decision_contract, "hard-constraint-impact-confirmations"
    )
    boundaries = requirement_boundary_text(decision_contract)
    header, taxonomy = parse_markdown_table_with_header_after_marker(
        decision_contract, "hard-constraint-boundaries"
    )
    for row in taxonomy:
        if header and len(row) == len(header) and row[0].strip():
            boundaries[row[0].strip()] = (
                boundaries.get(row[0].strip(), "") + " " + " ".join(row[1:])
            )
    cutting = _numbers_in(narrowed_list_summary(shortlist))
    contradicted: list[str] = []
    for row in rows:
        if len(row) != 6:
            continue
        constraint_id, before, after, lost = (cell.strip() for cell in row[:4])
        claims_nothing = lost.casefold() in {"", "none", "-", "\u2014"} and (
            not before.isdigit() or not after.isdigit() or before == after
        )
        if not claims_nothing:
            continue
        acted_with = _numbers_in(boundaries.get(constraint_id, "")) & cutting
        if acted_with:
            contradicted.append(f"{constraint_id}:{','.join(sorted(acted_with))}")
    if contradicted:
        issues.append(
            "hard-constraint-impact-contradicts-the-narrowed-list:"
            + ";".join(contradicted)
        )
    if rows and not cutting:
        warnings.append("narrowed-list-summary-names-no-rule-to-check-against")
    return issues, warnings, {
        "impact_rows_contradicted": contradicted,
        "narrowed_list_numbers": sorted(cutting),
    }


def validate_value_function_shapes(
    preferences: str, blocker_levels: Mapping[str, str] | None = None
) -> tuple[list[str], list[str], dict[str, Any]]:
    """C1: the shape is recorded, and its break point is B5's answer, not a new one.

    B5 and C1 are one change from two ends.  There the buyer names the level
    below which he does not go; here that level is the point where the curve
    breaks.  A second question for the same number means the pair was built
    wrong, so where a criterion has a blocker level the break point has to be
    it.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        preferences, "value-functions"
    )
    issues: list[str] = []
    warnings: list[str] = []
    shapes: dict[str, str] = {}
    contradictions: list[str] = []
    if not header:
        return issues, warnings, {
            "value_function_shapes": {}, "shapes_not_recorded": 0,
            "value_function_shape_contradictions": [],
        }
    index = {name.strip(): position for position, name in enumerate(header)}
    shape_at = index.get("shape")
    break_at = index.get("break point")
    not_recorded = 0
    for row in rows:
        if len(row) != len(header):
            continue
        criterion = row[0].strip()
        if shape_at is None:
            # A table written before C1 carries no shape column at all. Named
            # once by the caller; every such row is unrecorded, not wrong.
            not_recorded += 1
            continue
        shape = row[shape_at].strip()
        if not shape:
            not_recorded += 1
            continue
        if shape not in VALUE_FUNCTION_SHAPES:
            issues.append("value-function-shape-invalid")
            continue
        shapes[criterion] = shape
        point = row[break_at].strip() if break_at is not None else ""
        if shape in SHAPES_NEEDING_BREAK_POINT and not point:
            issues.append("value-function-break-point-missing")
            continue
        blocker = blocker_level_for(criterion, blocker_levels)
        if point and blocker and point.casefold() != blocker.casefold():
            issues.append("value-function-break-point-not-the-blocker-level")
        # R13-F5: the word has to be true of the numbers beside it.
        anchors = [
            row[index[name]] for name in ("worst", "acceptable", "good", "best")
            if index.get(name) is not None
        ]
        contradiction = shape_contradicted_by_anchors(shape, point, anchors)
        if contradiction:
            issues.append(f"value-function-shape-contradicts-its-anchors:{contradiction}")
            contradictions.append(f"{criterion}:{contradiction}")
    if shape_at is None or not_recorded:
        warnings.append(f"value-function-shape-not-recorded:{not_recorded or len(rows)}")
    return issues, warnings, {
        "value_function_shapes": shapes,
        "shapes_not_recorded": not_recorded or (len(rows) if shape_at is None else 0),
        "value_function_shape_contradictions": contradictions,
    }


def validate_rejection_log(
    shortlist: str, removals_claimed: "Iterable[str]" = ()
) -> tuple[list[str], list[str], dict[str, Any]]:
    """C2's blocker half: a removed model stays visible, with its reason.

    A blocker does not make a model disappear -- it moves it to a list where it
    is still readable, with the constraint that removed it and the evidence that
    failed.  The table for this has existed since the first package and nothing
    read it, so a row naming no constraint at all passed.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        shortlist, "rejection-log"
    )
    issues: list[str] = []
    warnings: list[str] = []
    claimed = sorted({str(item).strip() for item in removals_claimed if str(item).strip()})
    if not header:
        # Absent means a project older than this rule, not a project in breach --
        # unless the project's own records say a rule removed models, in which
        # case the log is the one place that would have said which.
        warnings.append("rejection-log-absent")
        if claimed:
            issues.append(
                "rejection-log-does-not-account-for:" + ",".join(claimed)
            )
        return issues, warnings, {
            "rejections_logged": 0, "rejections_without_reason": [],
            "rejections_unaccounted": claimed,
        }
    required = ["model/sku", "failed hard constraint", "evidence", "return condition"]
    if [name.strip().casefold() for name in header] != required:
        return ["rejection-log-header-invalid"], warnings, {
            "rejections_logged": 0, "rejections_without_reason": [],
        }
    silent: list[str] = []
    live = [row for row in rows if len(row) == len(header) and row[0].strip()]
    for row in live:
        model, constraint, evidence, _return = (cell.strip() for cell in row)
        if not HYPOTHESIS_ID.fullmatch(constraint) or not evidence:
            # "removed for not fitting" is the sentence this refuses. The buyer
            # has to be able to read which rule took it and what it read.
            silent.append(model)
    if silent:
        issues.append("rejection-without-a-named-constraint:" + ",".join(silent))
    # R13-F1(c). A rule the project's own records say cut the list has to have
    # left names behind. "480 to 480, none lost" beside an empty Excluded table
    # is a removal nobody can inspect, argue with, or reverse.
    logged_constraints = {
        row[1].strip() for row in live if HYPOTHESIS_ID.fullmatch(row[1].strip())
    }
    unaccounted = [item for item in claimed if item not in logged_constraints]
    if unaccounted:
        issues.append("rejection-log-does-not-account-for:" + ",".join(unaccounted))
    return issues, warnings, {
        "rejections_logged": len(live), "rejections_without_reason": silent,
        "rejections_unaccounted": unaccounted,
    }


#: D5 and A8 speak the same four words plus `not-assessed`; `score_options.py`
#: derives them and the finalist card has to carry the one it derived, not a
#: cheerful summary of it.
CHANNEL_READINESS_STATES = frozenset(
    {"ready", "ready-to-order", "not-ready-verified", "pending-verification", "not-assessed"}
)
#: The states that are honestly "we could not confirm this".  A card in one of
#: them owes the buyer a way to check for himself.
UNCONFIRMED_READINESS = frozenset({"pending-verification", "not-assessed"})


def validate_finalist_availability(
    technical: str, finalists: Iterable[str]
) -> tuple[list[str], list[str], dict[str, Any]]:
    """D5: availability nobody could confirm is written as that, with a way to check.

    A8 from the finalist side.  The four states exist and `score_options.py`
    derives them; what was missing is that the card the buyer reads never
    carried one, so "could not be confirmed" reached him as silence or as a
    verdict.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        technical, "finalist-availability"
    )
    issues: list[str] = []
    warnings: list[str] = []
    wanted = [str(item).strip() for item in finalists if str(item).strip()]
    if not header:
        # R15-F1, the same defect in the same shape one table over. A finalist
        # exists, so its availability is owed; nothing recorded yet owes nothing.
        if wanted:
            issues.append("finalist-availability-index-missing:" + ",".join(wanted))
        else:
            warnings.append("finalist-availability-absent")
        return issues, warnings, {
            "availability_rows": 0, "availability_unowned": [],
            "availability_missing": wanted,
        }
    # R15-F7, again: `Model key` is the identifier the finalist records use, and
    # comparing a SKU column against model keys matched nothing on any real note.
    required = [
        "model key", "channel readiness", "what was checked", "what the buyer can check",
    ]
    if [name.strip().casefold() for name in header] != required:
        return ["finalist-availability-header-invalid"], warnings, {
            "availability_rows": 0, "availability_unowned": [],
        }
    unowned: list[str] = []
    invalid: list[str] = []
    recorded: set[str] = set()
    live = [row for row in rows if len(row) == len(header) and row[0].strip()]
    for row in live:
        model, readiness, checked, buyer_can_check = (cell.strip() for cell in row)
        recorded.add(model)
        if readiness not in CHANNEL_READINESS_STATES:
            invalid.append(model)
            continue
        if readiness in UNCONFIRMED_READINESS and not buyer_can_check:
            # The whole item: not confirmed is a legitimate answer, and it comes
            # with the buyer being invited to check rather than being told.
            unowned.append(model)
        elif not checked:
            invalid.append(model)
    missing = [model for model in wanted if model not in recorded]
    if invalid:
        issues.append("finalist-availability-state-invalid:" + ",".join(invalid))
    if unowned:
        issues.append("finalist-availability-uncertainty-not-owned:" + ",".join(unowned))
    if missing:
        issues.append("finalist-availability-missing:" + ",".join(missing))
    return issues, warnings, {
        "availability_rows": len(live),
        "availability_unowned": unowned,
        "availability_missing": missing,
    }


# --------------------------------------------------------------------------
# D -- what happens to the list once it is scored.
# --------------------------------------------------------------------------
#: How a list may have been assembled.  Only the first one earns consecutive
#: numbering; every other one has to say what rule built it.
LIST_ASSEMBLY_RULES = frozenset(
    {"score", "profile", "user-request", "mixed"}
)
#: D4: the three requests the buyer may make of a finalist round, equal in
#: standing.  A feeling is a legitimate reason to discard and is recorded in his
#: own words, never translated into a criterion.
NARROWING_REQUEST_TYPES = frozenset(
    {"discard-by-feature", "add-more-by-feature", "research-deeper"}
)


def final_list_rows(shortlist: str) -> list[list[str]]:
    """The list the deep research is actually spent on, once it exists."""
    return [
        row for row in parse_markdown_table_after_marker(shortlist, "final-list")
        if row and row[0].strip()
    ]


def same_model(reference: str, candidates: "list[str]") -> bool:
    """Whether a model name appears among these, however either spells it.

    The back-test's own matcher, reused rather than reinvented: casefold, strip
    marks, drop version suffixes, fold the capacity spellings, then exact,
    prefix or all-tokens-present. R6 is the reason this is not `in`.
    """
    try:
        from backtest_registry import matched
    except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
        from .backtest_registry import matched  # type: ignore[no-redef]
    return matched(reference, list(candidates))


def _all_tables(content: str) -> "list[tuple[list[str], list[list[str]]]]":
    """Every markdown table in a document, header plus rows.

    Needed because the ranking a shortlist was cut from is not a managed
    section: it has lived under `## Eligible base results` since the first
    package, with no marker of its own, and every project that exists carries it
    that way.
    """
    tables: list[tuple[list[str], list[list[str]]]] = []
    block: list[str] = []
    for line in content.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        if len(block) >= 2:
            cells = [
                [item.strip() for item in row.strip().strip("|").split("|")]
                for row in block
            ]
            separator = all(
                set(item) <= set("-: ") and "-" in item for item in cells[1]
            )
            if separator:
                tables.append(([name.casefold() for name in cells[0]], cells[2:]))
        block = []
    return tables


def score_order(shortlist: str) -> list[str]:
    """The models in the order the scoring put them, best first.

    Read from the eligible-results table by the shape of its header rather than
    by a marker, so it works on every project this package has ever produced.
    """
    for header, rows in _all_tables(shortlist):
        if "rank" not in header:
            continue
        name_at = next(
            (
                position for position, name in enumerate(header)
                if name in {"model/sku", "model", "model key"}
            ),
            None,
        )
        if name_at is None:
            continue
        rank_at = header.index("rank")
        ordered: list[tuple[float, str]] = []
        for row in rows:
            if len(row) != len(header) or not row[name_at].strip():
                continue
            place = _number(row[rank_at])
            if place is None:
                continue
            ordered.append((place, row[name_at].strip()))
        if ordered:
            return [name for _place, name in sorted(ordered)]
    return []


def final_list_models(shortlist: str) -> list[str]:
    """The models on the final list, whichever column holds their names.

    Not column zero: a list that is numbered puts `Rank` first, which is
    precisely the list this rule exists to look at.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        shortlist, "final-list"
    )
    if not header:
        return []
    name_at = next(
        (
            position for position, name in enumerate(header)
            if name.strip() in {"model/sku", "model", "model key"}
        ),
        0,
    )
    return [
        row[name_at].strip() for row in rows
        if len(row) == len(header) and row[name_at].strip()
    ]


def validate_list_selection(
    shortlist: str,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """D3: the rule is named before the resource is spent, and a non-score list
    is not numbered consecutively.

    The worst case of the third pilot.  The "already-checked 10" were never the
    top ten by score -- five picked by profile and five added after the buyer
    demanded standing height -- and the "15 finalists" were not the top fifteen
    either: real places 10, 12, 13, 14 and 15 were replaced by lower-scoring
    models, and among the replaced was the tent he bought.
    """
    header, rows = parse_markdown_table_with_header_after_marker(
        shortlist, "list-assembly-rule"
    )
    issues: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {"list_rule": None, "list_named_before_spending": None}
    spent = bool(final_list_rows(shortlist))
    details["final_list_size"] = len(final_list_rows(shortlist))
    live = [
        row for row in rows
        if header and len(row) == len(header) and row[0].strip()
    ]
    if not header or not live:
        if spent:
            # This is the third pilot exactly: a list existed, work was spent on
            # it, and how it had been assembled was learned afterwards.
            issues.append("final-list-built-without-a-named-rule")
            details["final_list_refusals"] = ["built-without-a-named-rule"]
        else:
            warnings.append("list-assembly-rule-absent")
            details["final_list_refusals"] = []
        return issues, warnings, details
    required = ["rule", "size", "named before spending", "decision id"]
    if [name.strip() for name in header] != required:
        return ["list-assembly-rule-header-invalid"], warnings, details
    if len(live) != 1:
        return ["list-assembly-rule-row-invalid"], warnings, details
    rule, size, named_before, decision_id = (cell.strip() for cell in live[0])
    details["list_rule"] = rule
    details["list_named_before_spending"] = named_before
    refused: list[str] = []
    details["final_list_refusals"] = refused
    if rule not in LIST_ASSEMBLY_RULES:
        issues.append("final-list-rule-invalid")
        refused.append("rule-invalid")
    if named_before.casefold() != "yes":
        # The rule after the fact is what the third pilot did: the buyer noticed
        # a gap and only then learned how the list had been built.
        issues.append("final-list-rule-not-named-before-spending")
        refused.append("named-after-spending")
    if not DECISION_ID.fullmatch(decision_id):
        issues.append("final-list-rule-without-decision")
        refused.append("no-decision")
    listed = final_list_models(shortlist)
    details["final_list_models"] = listed
    if not size.isdigit():
        issues.append("final-list-size-invalid")
        refused.append("size-invalid")
    elif int(size) != len(listed):
        # R13-F3: "15 finalists" over a table of some other length was never
        # compared with the table.
        issues.append(
            f"final-list-size-does-not-match-the-list:{size}:{len(listed)}"
        )
        refused.append("size-mismatch")
    # R13-F3, and the heart of it. Everything above checks the *declaration*:
    # that a rule was named, named in time, and carries a decision. An agent
    # that assembled by profile and wrote `score` in this table passed clean --
    # and consecutive numbering became legal on the strength of a word. That is
    # exactly the shape that put a lower-scoring model where `Pinguin Campus 4
    # Duralu` stood at real place 14. So a list that claims the score order is
    # compared with the score order.
    ordered = score_order(shortlist)
    details["score_order_length"] = len(ordered)
    if rule == "score" and listed:
        if not ordered:
            warnings.append("final-list-claims-score-order-with-no-ranking-to-check")
        else:
            expected = ordered[: len(listed)]
            # Compared by the same matcher the back-test uses, not by string
            # equality. The pilot's ranking spells one model
            # `Naturehike Ranch Fire 4-Person Pyramid Hot Tent` and its final
            # list spells it `Naturehike Ranch Fire 4P`; calling that a
            # displacement would be R6's instrument fault repeated inside the
            # rule meant to catch a real one.
            displaced = [
                name for name in expected if not same_model(name, listed)
            ]
            out_of_order = not displaced and [
                position for position, name in enumerate(listed)
                if not same_model(name, [expected[position]])
            ]
            if displaced or out_of_order:
                issues.append(
                    "final-list-rule-contradicts-the-score-order:"
                    + (",".join(displaced) if displaced else "out-of-order")
                )
                refused.append("contradicts-the-score-order")
                details["final_list_displaced_models"] = displaced
    numbered = _consecutively_numbered(shortlist, "final-list")
    details["final_list_consecutively_numbered"] = numbered
    if numbered and rule != "score":
        issues.append("non-score-list-numbered-as-a-ranking")
        refused.append("numbered-as-a-ranking")
    return issues, warnings, details


def _consecutively_numbered(content: str, marker: str) -> bool:
    """Whether a managed table's first column runs 1, 2, 3 ... down the rows."""
    rows = parse_markdown_table_after_marker(content, marker)
    first = [row[0].strip() for row in rows if row and row[0].strip()]
    if len(first) < 2 or not all(item.isdigit() for item in first):
        return False
    return [int(item) for item in first] == list(range(1, len(first) + 1))


def validate_finalist_count_choice(
    shortlist: str,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """D1: how many finalists is a question with a price, not the agent's pick."""
    header, rows = parse_markdown_table_with_header_after_marker(
        shortlist, "finalist-count-choice"
    )
    issues: list[str] = []
    warnings: list[str] = []
    # R11-F1's lesson: do not key on the table being there. A fresh project
    # carries the marker with an empty table, and a rule that only fires on a
    # missing marker is asleep on every project made from the template. What
    # matters is whether the resource has been spent: before there is a list,
    # nothing is owed; once there is one, the question was owed before it.
    spent = bool(final_list_rows(shortlist))
    live = [
        row for row in rows
        if header and len(row) == len(header) and row[0].strip()
    ]
    refused_early: list[str] = []
    if not header or not live:
        if spent:
            issues.append("finalist-count-not-asked-before-the-list-was-built")
            refused_early.append("not-asked-before-the-list-was-built")
        else:
            warnings.append("finalist-count-choice-absent")
        return issues, warnings, {
            "finalist_count_options": 0, "finalist_count": None,
            "finalist_count_refusals": refused_early,
        }
    required = ["size", "sources per finalist", "hours", "selected", "decision id"]
    if [name.strip() for name in header] != required:
        return ["finalist-count-choice-header-invalid"], warnings, {
            "finalist_count_options": 0, "finalist_count": None,
            "finalist_count_refusals": ["header-invalid"],
        }
    selected = [row for row in live if row[3].strip().casefold() == "yes"]
    refused: list[str] = []
    if len(live) < 2:
        # One row is the agent's pick wearing a menu's clothes.
        issues.append("finalist-count-options-not-shown")
        refused.append("options-not-shown")
    priceless = [row[0].strip() for row in live if not row[1].strip() or not row[2].strip()]
    if priceless:
        # The price is the whole point: the agent took five and did not ask.
        issues.append("finalist-count-option-without-cost")
        refused.extend(f"no-cost:{size}" for size in priceless)
    if len(selected) != 1:
        issues.append("finalist-count-not-selected")
        refused.append("not-selected")
    elif not DECISION_ID.fullmatch(selected[0][4].strip()):
        issues.append("finalist-count-without-decision")
        refused.append("no-decision")
    return issues, warnings, {
        "finalist_count_options": len(live),
        "finalist_count": selected[0][0].strip() if len(selected) == 1 else None,
        "finalist_count_refusals": refused,
    }


def validate_profile_draft(
    shortlist: str,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """D2: profiles are shown as a draft with their provenance, then edited."""
    header, rows = parse_markdown_table_with_header_after_marker(
        shortlist, "profile-draft-review"
    )
    issues: list[str] = []
    warnings: list[str] = []
    actions = {"kept", "renamed", "merged", "discarded", "added"}
    spent = bool(final_list_rows(shortlist))
    live = [
        row for row in rows
        if header and len(row) == len(header) and row[0].strip()
    ]
    profiles_refused_early: list[str] = []
    if not header or not live:
        if spent:
            # The profiles did the selecting before the buyer had seen them.
            issues.append("profiles-applied-without-a-draft-the-buyer-edited")
            profiles_refused_early.append("applied-without-a-draft")
        else:
            warnings.append("profile-draft-review-absent")
        return issues, warnings, {
            "profiles_reviewed": 0, "profiles_refused": profiles_refused_early,
        }
    required = ["profile", "where it came from", "buyer action", "decision id"]
    if [name.strip() for name in header] != required:
        return ["profile-draft-review-header-invalid"], warnings, {
            "profiles_reviewed": 0, "profiles_refused": ["header-invalid"],
        }
    refused: list[str] = []
    for row in live:
        if not row[1].strip():
            issues.append("profile-without-provenance")
            refused.append(row[0].strip())
        if row[2].strip().casefold() not in actions:
            issues.append("profile-without-buyer-action")
            refused.append(row[0].strip())
        elif not DECISION_ID.fullmatch(row[3].strip()):
            issues.append("profile-action-without-decision")
            refused.append(row[0].strip())
    return issues, warnings, {
        "profiles_reviewed": len(live), "profiles_refused": sorted(set(refused)),
    }


def validate_narrowing_requests(
    contents: Iterable[str],
) -> tuple[list[str], list[str], dict[str, Any]]:
    """D4: the finalist stage is a loop, and a feeling is a reason.

    Show, the buyer asks for a change, recompute, show again -- each turn a
    round.  The three request types are equal in standing, and a discard for a
    feeling is recorded in his own words rather than translated into a criterion
    it was never meant to be.
    """
    issues: list[str] = []
    warnings: list[str] = []
    recorded: list[str] = []
    wordless: list[str] = []
    silent_rounds: list[int] = []
    rounds_seen = 0
    for position, content in enumerate(contents, start=1):
        rounds_seen += 1
        header, rows = parse_markdown_table_with_header_after_marker(
            content, "narrowing-requests"
        )
        live = [
            row for row in rows
            if header and len(row) == len(header) and row[0].strip()
        ]
        if not live:
            # R13-F8, and the section-B lesson landing where the work order said
            # it would land hardest. This keyed on the marker being absent, and
            # the round template ships the marker with an empty table -- so a
            # round that recorded nothing gave no signal at all. The resource
            # here is the round itself: a round happened, the buyer looked, and
            # what he asked for is the record. Saying he asked for nothing is
            # `none-noticed` on the round's own observation, which is his
            # statement rather than the agent's silence.
            if not _round_says_nothing_changed(content):
                silent_rounds.append(position)
            continue
        required = ["request type", "what the buyer asked", "in the buyer's words", "decision id"]
        if [name.strip() for name in header] != required:
            issues.append("narrowing-requests-header-invalid")
            continue
        for row in live:
            request_type = row[0].strip()
            if request_type not in NARROWING_REQUEST_TYPES:
                issues.append("narrowing-request-type-invalid")
                continue
            if not row[2].strip():
                # The buyer's own words are the record; an agent paraphrase is
                # the translation this rule exists to prevent.
                issues.append("narrowing-request-without-buyer-words")
                wordless.append(row[1].strip() or request_type)
            recorded.append(request_type)
    if silent_rounds:
        issues.append(
            "narrowing-round-recorded-no-request:"
            + ",".join(str(number) for number in silent_rounds)
        )
    if not rounds_seen:
        warnings.append("narrowing-requests-absent")
    return issues, warnings, {
        "narrowing_requests": len(recorded),
        "narrowing_request_types": sorted(set(recorded)),
        "narrowing_requests_without_buyer_words": wordless,
        "narrowing_rounds_recording_no_request": silent_rounds,
        "narrowing_rounds_seen": rounds_seen,
    }


#: A round where the buyer looked and asked for nothing says so in his own
#: record; `none-noticed` is the package's existing word for it.
NOTHING_CHANGED = re.compile(
    r"research-purchase:user-observation=[ \t]*none-noticed[ \t]*(?:-->)?", re.I
)


def _round_says_nothing_changed(content: str) -> bool:
    return bool(NOTHING_CHANGED.search(content or ""))
