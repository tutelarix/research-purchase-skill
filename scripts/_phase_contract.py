"""Ordered phase closure rules for purchase-research projects."""

from __future__ import annotations

import hashlib
import re
from typing import Any

try:
    from _agent_brief_contract import validate_agent_brief_contract
    from _category_profile import category_table_contents, validate_category_profile
    from _coverage_rules import (
        section_marker_pattern,
        BUYER_LOCALE_ROWS, INTERNATIONAL_MARKET_SET,
        NATIONAL_CHANNEL_SURFACE_TYPES,
        NATIONAL_LADDER_CLASSES,
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
        validate_inventory_freeze,
    )
    from _finalists import validate_finalist_research
    from _narrowing import validate_narrowing_review
    from _process_contract import validate_intake_review, validate_process_review
    from _decision_provenance import (
        validate_decision_supersession, validate_hard_constraint_provenance,
        validate_reopen_disclosure,
    )
    from _scoring_readiness import validate_kit_compatibility, validate_scoring_readiness
except ModuleNotFoundError:
    from ._agent_brief_contract import validate_agent_brief_contract
    from ._category_profile import category_table_contents, validate_category_profile
    from ._coverage_rules import (
        section_marker_pattern,
        BUYER_LOCALE_ROWS, INTERNATIONAL_MARKET_SET,
        NATIONAL_CHANNEL_SURFACE_TYPES,
        NATIONAL_LADDER_CLASSES,
        parse_markdown_table_after_marker,
        parse_markdown_table_with_header_after_marker,
        validate_inventory_freeze,
    )
    from ._finalists import validate_finalist_research
    from ._narrowing import validate_narrowing_review
    from ._process_contract import validate_intake_review, validate_process_review
    from ._decision_provenance import (
        validate_decision_supersession, validate_hard_constraint_provenance,
        validate_reopen_disclosure,
    )
    from ._scoring_readiness import validate_kit_compatibility, validate_scoring_readiness


PHASES = (
    ("E0 intake", "intake-review", ("decision-contract", "decision-log", "user-intake")),
    ("E1 brand enumeration", "brand-enumeration", ("agent-brief", "inventory", "user-market-overview")),
    ("E2 model census and inventory", "inventory-freeze", ("coverage-a", "coverage-b", "decision-contract", "inventory", "user-market-overview")),
    ("E3 criteria and category facts", "category-profile-review", ("decision-contract", "facts", "features", "inventory", "prices", "user-market-overview")),
    ("E4 scoring and base ranking", "process-review", ("preferences", "shortlist", "user-shortlist")),
    ("E5 iterative narrowing", "narrowing-review", ("decision-log", "shortlist", "user-shortlist")),
    ("E6 finalist research", "finalist-research", ("finalists", "user-finalists")),
    ("E7 decision", "decision-review", ("purchase-plan", "user-purchase-plan")),
    ("E8 learning", "learning-review", ("acceptance", "user-learning")),
)
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PHASE_ORDER = {stage.split()[0]: index for index, (stage, _gate, _ids) in enumerate(PHASES)}
DIGEST = re.compile(r"sha256:[0-9a-f]{12}")


def contents(files: dict[str, str], document_id: str) -> list[str]:
    marker = f"research-purchase:id={document_id}"
    return [content for content in files.values() if marker in content]


def one(files: dict[str, str], document_id: str) -> str:
    found = contents(files, document_id)
    return found[0] if len(found) == 1 else ""


#: Template row counts by (document id, marker), filled on first use.
_TEMPLATE_SECTION_ROWS: dict[tuple[str, str], int] = {}


def _template_section_rows(
    manifest: dict[str, Any], document_id: str, marker: str
) -> int:
    """How many rows the shipped template already carries under one marker.

    Not every section ships empty. `coverage-contract-snapshot` ships eleven
    field rows with their values blank, and counting those as work made a
    project that had only been initialised look like a project that had done
    E2. What is subtracted here is the scaffold; what is left is what somebody
    typed.
    """
    key = (document_id, marker)
    if key in _TEMPLATE_SECTION_ROWS:
        return _TEMPLATE_SECTION_ROWS[key]
    try:
        from _project_manifest import TEMPLATE_DIRECTORY
    except ModuleNotFoundError:
        from ._project_manifest import TEMPLATE_DIRECTORY
    count = 0
    for document in manifest.get("documents", []):
        if str(document.get("id")) != document_id:
            continue
        path = TEMPLATE_DIRECTORY / str(document.get("template", ""))
        if path.is_file():
            count = len(
                parse_markdown_table_after_marker(
                    path.read_text(encoding="utf-8"), marker
                )
            )
        break
    _TEMPLATE_SECTION_ROWS[key] = count
    return count


def phase_section_rows(
    files: dict[str, str], phase_key: str, manifest: dict[str, Any]
) -> int:
    """How many table rows the sections one phase owns carry beyond the scaffold.

    The evidence a phase happened, read from the notes rather than from the
    ledger that claims it did not. Rows, because every section a phase owns is a
    table; minus the template's own rows, because some sections ship with their
    key column already written. A phase owning no sections -- E6 and later --
    counts zero and is therefore never accused, which is honest rather than
    convenient.
    """
    total = 0
    for document_id, markers in PHASE_SECTION_OWNERS.get(phase_key, {}).items():
        document = one(files, document_id)
        if not document:
            continue
        for marker in markers:
            written = len(parse_markdown_table_after_marker(document, marker))
            total += max(0, written - _template_section_rows(manifest, document_id, marker))
    return total


PHASE_SECTION_OWNERS = {
    "E0": {
        "decision-contract": (
            "research-depth-plan", "forgotten-criteria-menu", "agent-mode-choice",
            "criterion-strength-elicitation", "criterion-level-scale",
            "research-budget", "requirements",
            "hard-constraint-provenance", "hard-constraint-boundaries",
            "fact-contract", "coverage-contract",
        ),
        "decision-log": ("user-source-items", "criterion-source-strengths"),
    },
    "E1": {
        "inventory": ("enumeration-surfaces", "brand-coverage"),
        "user-market-overview": ("market-summary-view",),
    },
    "E2": {
        "inventory": (
            "category-boundary", "census-facet-plan", "capacity-bands",
            "census-search-log", "execution-metrics",
            "model-catalogue-surfaces", "catalogue-depth-evidence",
            "catalogue-shortfall-waivers", "target-band-coverage", "model-coverage",
            "canonical-producer", "route-report-runs", "route-brand-findings",
            "route-report-gaps", "route-report-conflicts", "route-reconciliation",
            "unnamed-segments", "candidate-inventory", "candidate-provenance", "reference-regression-choice", "reference-regression-source",
            "reference-regression-results", "reference-regression-misses",
        "route-brand-alias-review", "census-corrections", "triage-yield",
        "coverage-contract-snapshot",
        ),
        "decision-contract": ("hard-constraint-impact-confirmations",),
        "user-market-overview": ("broad-list-view",),
    },
    "E3": {
        "user-market-overview": ("category-profile-view",),
        "decision-contract": (
            "category-fact-profile", "category-fact-parts", "category-fact-vocabulary",
            "evidence-contract",
        ),
        "inventory": (
            "category-profile-completion", "current-prices", "delivered-cost-gaps",
            "offer-lifecycle", "availability-checks",
        ),
    },
    "E4": {
        # R17-3.1: `preferences` has been an E4 document since this table was
        # written and owned no section in it, so the two tables where the
        # weights and the value functions actually live -- the whole of what
        # E4 is -- counted as no work at all. The motorcycle run filled both
        # while its ledger said E4 was not reached, and read as untouched.
        "preferences": ("value-functions", "weighting-result"),
        "shortlist": ("scoring-skip", "rejection-log"),
        "user-shortlist": ("shortlist-view",),
    },
    "E5": {
        "decision-log": ("narrowing-rounds",),
        "shortlist": (
            "profile-draft-review", "finalist-count-choice", "list-assembly-rule",
            "kit-compatibility", "final-list",
        ),
        "user-shortlist": ("narrowing-view",),
    },
}


def _section_for_digest(content: str, marker: str) -> str:
    # C4-3: the phase digest matched the marker as a bare substring, so
    # `coverage-contract` could have digested `coverage-contract-snapshot`'s
    # section. The two live in different documents, which is the only reason it
    # never bit -- a fact about the templates, not about this function.
    token = f"research-purchase:section={marker}"
    found = section_marker_pattern(marker).search(content)
    if found is None:
        return f"{marker}:missing"
    start = found.start()
    tail = content[start:]
    next_marker = re.search(r"\n<!--\s*research-purchase:section=", tail[len(token):])
    return tail if not next_marker else tail[: len(token) + next_marker.start()]


APPEND_ONLY_SEALS = {
    "E0": {"decision-log": ("decision-log", "conflict-log")},
    "E4": {"shortlist": ("ranking-history",)},
    "E5": {"shortlist": ("ranking-history",)},
}

OPTIONAL_E2_INVENTORY_SECTIONS = {
    "route-brand-alias-review": "written only when the routes produced brand-name variants; a census with none legitimately has no table",
    "census-corrections": "written only when the buyer authorised a correction to the census; a census nobody corrected legitimately has no table",
    "triage-yield": "written only when E2.1 triage ran",
    "coverage-contract-snapshot": "written only when the coverage contract was versioned during the census",
}

SECTIONS_SEALED_BY_NO_PHASE = {
    ("state", "next-action"): "the state note carries the checkpoints and the seals themselves; a digest of it stored inside it could never be verified",
    ("state", "active-decisions"): "a working index of decisions recorded elsewhere; the authoritative copy lives in the decision log and is sealed there",
    ("state", "write-checkpoints"): "holds the phase digests, so sealing it would seal the seal",
    ("state", "artifact-baselines"): "written once by init_project before any phase exists to own it",
    ("state", "phase-artifact-history"): "holds the phase digests, so sealing it would seal the seal",
    ("state", "phase-section-seals"): "holds the section seals, so sealing it would seal the seal",
    ("state", "phase-reopen-log"): "records why closed phases were reopened; it is chained into the digest of every later phase instead, which is what makes it tamper-evident",
    ("state", "route-handoff"): "compact handoff for the quick profile, rewritten for every research wave; the durable record is the route report with its own input digest",
    ("user-narrowing-r01", "narrowing-requests"): "a narrowing round is sealed whole by `round_digest`, recorded in the decision log's narrowing-rounds row; sealing one of its sections again by phase would seal the same bytes twice and under a phase that has no idea how many rounds there are",
}


def phase_owned_sections(phase_id: str, document_id: str) -> tuple[str, ...] | None:
    """Sections a phase owns: a tuple, or None when it owns the whole document.

    An explicit empty tuple is not the same as an absent entry.  Absent means
    "this phase seals the document whole"; empty means "this phase seals
    nothing here", which is what a later phase needs to say about a document an
    earlier phase produced.
    """
    return PHASE_SECTION_OWNERS.get(phase_id, {}).get(document_id)


# Sections a phase owns but does not require. A project written before one of
# these existed carries no such marker, and an absent optional section must
# contribute nothing: otherwise adding it to a phase's ownership rewrites the
# digest of every already-sealed document and retires the tamper evidence for
# every project that closed the phase before the section was invented. A section
# that IS present is sealed like any other, so removing it later still shows.
OPTIONAL_PHASE_SECTIONS = frozenset(
    # R11-F3: `criterion-level-scale` was added to E0's ownership by R10 and not
    # to this set, so every project that closed E0 before B5 existed started
    # reporting `phase-e0-artifact-digest-mismatch`. A tamper alarm that our own
    # upgrade trips is not an alarm, which is exactly what the comment above
    # this set was written to prevent.
    # R12 adds five more for the same reason: sections C and D put four records
    # on the shortlist and one rejection log where none existed, and every
    # project sealed before this round has none of them.
    {
        "category-fact-parts", "category-fact-vocabulary", "criterion-level-scale",
        "evidence-contract",
        "rejection-log", "profile-draft-review", "finalist-count-choice",
        "list-assembly-rule", "kit-compatibility", "final-list",
        # R14: F1's budget, which E0's decision-contract tuple owns.
        "research-budget",
        # R16 / E6, found by `test_every_optional_section_is_owned_by_some_phase`
        # the moment it was written: `finalist-evidence` was listed here and no
        # phase owns it, so the line did nothing. This set only has meaning for a
        # section some phase seals. The honest repair is to drop it rather than
        # give E6 ownership of the finalists note -- E6 owns no sections today,
        # so its projection is the whole document, and narrowing that would move
        # the sealed E6 digest of every existing project. That is R11-F3's own
        # fault, and it is not worth committing to make a list look tidy.
    }
)


def phase_document_projection(content: str, phase_id: str, document_id: str) -> str:
    """The part of a document a phase owns.

    Every phase check must read this and nothing wider.  A digest, a freshness
    comparison and a localisation check that each decide separately what a
    phase owns will disagree, and the disagreement only shows up when one act
    of work satisfies two phases.
    """
    markers = phase_owned_sections(phase_id, document_id)
    if markers is None:
        return content
    return "\n".join(
        _section_for_digest(content, marker)
        for marker in markers
        if marker not in OPTIONAL_PHASE_SECTIONS
        or section_marker_pattern(marker).search(content)
    )


def _section_frame_and_entries(content: str, marker: str) -> tuple[str, list[str]]:
    """Split a section into the frame that gives it meaning and its entries.

    The frame is everything before the first entry: the heading, the prose that
    says what the records are, and a table's column header.  It does not grow
    when entries are appended, so sealing it costs nothing and closes the gap
    where the records stay untouched while what they assert is rewritten.
    """
    body = _section_for_digest(content, marker)
    headings = [match.start() for match in re.finditer(r"^###\s+\S+", body, re.MULTILINE)]
    if headings:
        bounds = headings + [len(body)]
        return (
            body[: headings[0]].strip(),
            [body[bounds[i] : bounds[i + 1]].strip() for i in range(len(headings))],
        )
    lines = body.splitlines()
    table = [index for index, line in enumerate(lines) if line.lstrip().startswith("|")]
    if len(table) <= 2:
        return body.strip(), []
    return "\n".join(lines[: table[2]]).strip(), [lines[index] for index in table[2:]]


def section_entries(content: str, marker: str) -> list[str]:
    """The append-only units of a section: decision blocks, or table rows."""
    return _section_frame_and_entries(content, marker)[1]


def section_prefix_digest(content: str, marker: str, entries: int) -> str:
    """Seal the frame plus the entries that existed when the phase closed.

    A whole-section digest over an append-only ledger breaks on the next
    append, which is what pushed these sections out of every seal in the first
    place.  Sealing frame-plus-prefix keeps later appends legal, detects a
    rewrite of anything already recorded, and detects a rewrite of the header
    or prose that says what those records mean.
    """
    frame, found = _section_frame_and_entries(content, marker)
    return document_digest("\n".join([frame, *found[:entries]]))


def _freshness_comparison(
    audience: str, markers: tuple[str, ...], phase_id: str, document_id: str,
    prior: list[tuple[str, str]], baselines: dict[str, str],
) -> str | None:
    """Compare only digests produced by the same projection.

    A buyer note carries prose no gate can read, so its freshness is proven by
    change since the last phase that owned the same sections.  An agent
    document is checked section by section by its own phase gate; the only
    thing a digest adds there is proof the scaffold was ever filled, and that
    is comparable only while nothing is section-scoped.
    """
    if audience == "user":
        same_projection = next(
            (
                value
                for phase, value in reversed(prior)
                if phase != phase_id
                and phase_owned_sections(phase, document_id) == markers
            ),
            None,
        )
        if same_projection:
            return same_projection
    return None if markers is not None else baselines.get(document_id)


def phase_artifact_digest(
    files: dict[str, str], document_ids: tuple[str, ...], *, stage: str = ""
) -> str:
    payload: list[str] = []
    for document_id in sorted(document_ids):
        found = contents(files, document_id)
        if len(found) != 1:
            payload.append(f"{document_id}:missing-or-ambiguous")
        else:
            phase_id = stage.split()[0] if stage else ""
            projected = phase_document_projection(found[0], phase_id, document_id)
            payload.append(f"{document_id}\0{projected}")
    phase_id = stage.split()[0] if stage else ""
    if phase_id in PHASE_ORDER:
        # The seal ledger lives in the state note, which nothing can seal
        # without sealing itself.  Chaining closes that: a phase covers the
        # seal records of the phases before it AND its own, so rewriting a seal
        # breaks the phase that wrote it rather than staying invisible until
        # some later phase happens to close and bless the forgery.  Covering
        # its own rows is not self-reference: this payload never reads
        # `write-checkpoints`, which is where the digest itself is stored.
        state = one(files, "state")
        earlier = [
            " | ".join(cell.strip() for cell in row)
            for marker in ("phase-section-seals", "phase-reopen-log")
            for row in parse_markdown_table_after_marker(state, marker)
            if row and PHASE_ORDER.get(row[0].strip(), len(PHASE_ORDER)) <= PHASE_ORDER[phase_id]
        ]
        if earlier:
            payload.append("phase-seal-chain\0" + "\n".join(earlier))
    value = hashlib.sha256("\n".join(payload).encode("utf-8")).hexdigest()[:12]
    return f"sha256:{value}"


def document_digest(content: str) -> str:
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def phase_owned_document_ids(
    manifest: dict[str, Any], stage: str, profile: str, agent_mode: str
) -> tuple[str, ...]:
    phase = stage.split()[0]
    modes = ("true-independent", "sequential-rederivation", "single-pass")
    return tuple(
        str(document["id"])
        for document in manifest.get("documents", [])
        if phase in document.get("phases", [])
        and profile in document.get("profiles", [])
        and agent_mode in document.get("agent_modes", modes)
    )


def _looks_like_english_template(content: str, template_content: str) -> bool:
    """Whether a buyer note still shows the English scaffold in a phase's own part.

    The comparison counts prose only. A section's own hidden marker survives
    every localisation by design, so counting it makes a short section look
    untouched purely because the marker matched itself.

    This is not a corner case. All five user-audience (document, phase) pairs
    carry that marker inside the part their phase owns, because a section marker
    sits on its own line above the heading. Counting it puts one always-equal
    line into both sides of the ratio, and a section left with a single line of
    real prose then reads as untouched however thoroughly it was localised.
    """

    def visible_lines(value: str) -> set[str]:
        return {
            line.strip()
            for line in value.splitlines()
            if line.strip()
            and not line.lstrip().startswith("<!--")
            and not line.lstrip().startswith("|")
            and "research-purchase:" not in line
            and "{{" not in line
        }
    template_lines = visible_lines(template_content)
    return bool(template_lines) and (
        len(template_lines & visible_lines(content)) / len(template_lines) >= 0.5
    )


def validate_phase_artifacts(
    files: dict[str, str], manifest: dict[str, Any], stage: str,
    *, require_history: bool = False,
) -> dict[str, Any]:
    state = one(files, "state")
    language_match = re.findall(
        r"research-purchase:user-language=([A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*)",
        state,
    )
    language = language_match[0].lower() if len(language_match) == 1 else ""
    profile_match = re.findall(r"research-purchase:profile=([a-z]+)", state)
    profile = profile_match[0] if len(profile_match) == 1 else ""
    mode_match = re.findall(r"research-purchase:agent-mode=([a-z-]+)", state)
    agent_mode = mode_match[0] if len(mode_match) == 1 else ""
    baselines = {
        row[0].strip(): row[1].strip()
        for row in parse_markdown_table_after_marker(state, "artifact-baselines")
        if len(row) == 2 and DIGEST.fullmatch(row[1].strip())
    }
    history: dict[str, list[tuple[str, str]]] = {}
    for row in parse_markdown_table_after_marker(state, "phase-artifact-history"):
        if len(row) == 3 and DIGEST.fullmatch(row[2].strip()):
            history.setdefault(row[1].strip(), []).append(
                (row[0].strip(), row[2].strip())
            )
    known = {str(item["id"]): item for item in manifest.get("documents", [])}
    owned = phase_owned_document_ids(manifest, stage, profile, agent_mode)
    phase_id = stage.split()[0]
    issues: list[str] = []
    missing: list[str] = []
    unchanged: list[str] = []
    current_digests: dict[str, str] = {}
    for document_id in owned:
        matches = [
            (name, content)
            for name, content in files.items()
            if f"research-purchase:id={document_id}" in content
        ]
        if len(matches) != 1:
            missing.append(document_id)
            issues.append("phase-owned-document-missing-or-ambiguous")
            continue
        name, content = matches[0]
        document = known.get(document_id, {})
        audience = str(document.get("audience", ""))
        template_name = str(document.get("template", "")).split("/")[-1]
        if (
            audience == "user" and language and language != "en"
            and name.split("/")[-1] == template_name
        ):
            issues.append("phase-user-filename-not-localized")
        markers = phase_owned_sections(phase_id, document_id)
        projection = phase_document_projection(content, phase_id, document_id)
        digest = document_digest(projection)
        current_digests[document_id] = digest
        prior = history.get(document_id, [])
        stage_record = next(
            (value for phase, value in prior if phase == phase_id), None
        )
        comparison = _freshness_comparison(
            audience, markers, phase_id, document_id, prior, baselines
        )
        if require_history:
            if not stage_record:
                issues.append("phase-artifact-history-missing")
            elif comparison and stage_record == comparison:
                unchanged.append(document_id)
                issues.append("phase-owned-document-not-updated")
            continue
        if comparison and digest == comparison:
            unchanged.append(document_id)
            issues.append("phase-owned-document-not-updated")
        if audience == "user" and not comparison:
            try:
                from _project_manifest import TEMPLATE_DIRECTORY
            except ModuleNotFoundError:
                from ._project_manifest import TEMPLATE_DIRECTORY
            template_path = TEMPLATE_DIRECTORY / str(document.get("template", ""))
            if template_path.is_file() and _looks_like_english_template(
                projection,
                phase_document_projection(
                    template_path.read_text(encoding="utf-8"), phase_id, document_id
                ),
            ):
                unchanged.append(document_id)
                issues.append("phase-user-note-untouched-template")
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "required_document_ids": list(owned),
            "missing_document_ids": missing,
            "unchanged_document_ids": sorted(set(unchanged)),
            "current_digests": current_digests,
        },
    }


def _coverage_contract_row(decision_contract: str, label: str) -> str | None:
    """Return a coverage-contract value, or None when the row is not there at all.

    An empty string and a missing row are different statements: the first is a
    row someone left blank, the second is a contract written before the row
    existed.  The migration decision of 2026-08-20 turns on exactly that
    difference, so the two are never collapsed.
    """
    for row in parse_markdown_table_after_marker(decision_contract, "coverage-contract"):
        if len(row) == 2 and row[0].strip().casefold() == label:
            return row[1].strip()
    return None


def _buyer_market(decision_contract: str) -> str | None:
    """Return the declared machine-readable buying market.

    The prose line in the decision context is written for a human -- the third
    pilot's is a sentence in Ukrainian about ordering from abroad -- and
    enumeration surfaces record a code.  The gate reads the machine-readable coverage
    contract only, and refuses rather than guessing a code out of a sentence.
    """
    return _coverage_contract_row(decision_contract, "buyer market code")


def _international_market_set(decision_contract: str) -> tuple[list[str], str]:
    """Return the international country set and where it was read from.

    The template invites the buyer to edit the row, so the gate reads the row.
    Printing a constant while the buyer edits a table is how a decorative
    contract row happens.  An absent or empty row falls back to the owner-approved
    default, and the gate says which of the two it used.
    """
    default_source = (
        "default-constant:INTERNATIONAL_MARKET_SET in scripts/_coverage_rules.py"
    )
    raw = _coverage_contract_row(decision_contract, "international market set")
    if raw is None:
        return list(INTERNATIONAL_MARKET_SET), default_source
    declared = [item.strip() for item in raw.replace(";", ",").split(",") if item.strip()]
    if not declared:
        return list(INTERNATIONAL_MARKET_SET), default_source
    return declared, "decision-contract:International market set"


def _buyer_locale(decision_contract: str) -> dict[str, Any]:
    """Read the locale triple, telling a blank row from a row that never existed.

    A5: the locale decides what the search returns, and until R8 only the market
    code was machine-readable.  The language was nowhere at all, so nothing could
    say whether a query had been written in the buyer's language or
    transliterated -- and a US-localised index answering a Latin-letter query is
    how the third pilot missed Bergans, Rejka, Fjord Nansen, Helsport and
    Regatta.  Recording the language does not write the query; it makes the
    omission visible instead of invisible.
    """
    declared: dict[str, str | None] = {}
    for key, label in BUYER_LOCALE_ROWS:
        declared[key] = _coverage_contract_row(decision_contract, label)
    absent = [key for key, value in declared.items() if value is None]
    blank = [key for key, value in declared.items() if value is not None and not value]
    return {
        "declared": declared,
        "rows_absent": absent,
        "rows_blank": blank,
        # Every row missing is a contract written before these rows existed; a
        # row present and empty is a new project that skipped the question.
        "pre_rule_contract": len(absent) == len(BUYER_LOCALE_ROWS),
    }


def phase_closure_status(state: str) -> dict[str, str]:
    """Every phase's recorded closure status, by stage name.

    Empty when the project has no `write-checkpoints` table at all -- a project
    older than the phase contract, which is told apart from a project that has
    the table and left a row open.
    """
    rows = parse_markdown_table_after_marker(state, "write-checkpoints")
    return {
        row[0].strip(): row[1].strip()
        for row in rows
        if len(row) == 6 and row[0].strip()
    }


def _brand_enumeration(files: dict[str, str]) -> dict[str, Any]:
    inventory = one(files, "inventory")
    surfaces = parse_markdown_table_after_marker(inventory, "enumeration-surfaces")
    brands = parse_markdown_table_after_marker(inventory, "brand-coverage")
    issues: list[str] = []
    if not surfaces:
        issues.append("enumeration-surfaces-missing")
    if not brands:
        issues.append("brand-coverage-missing")

    # The brand list is built from the buyer's market, not from the search
    # index.  Five brands were absent from the third pilot's 515-row census
    # entirely, and a US-localised index returns the brands a US retailer
    # stocks.  Until now this gate could be satisfied without a single national
    # channel ever being opened -- and then, with one, while steps 1-3 of the
    # ladder were still two thirds unwalked.
    decision_contract = one(files, "decision-contract")
    market = _buyer_market(decision_contract)
    international, international_source = _international_market_set(decision_contract)
    required = "|".join(sorted(NATIONAL_CHANNEL_SURFACE_TYPES))
    warnings: list[str] = []
    ladder: dict[str, Any] = {
        name: {
            "surface_types": list(types), "required": count, "recorded": 0, "surfaces": [],
        }
        for name, types, count in NATIONAL_LADDER_CLASSES
    }
    national: list[list[str]] = []
    accessible_national: list[list[str]] = []
    if market:
        national = [
            row for row in surfaces
            if len(row) == 8
            and row[3].strip().casefold() == market.casefold()
            and row[1].strip() in NATIONAL_CHANNEL_SURFACE_TYPES
        ]
        accessible_national = [row for row in national if row[6].strip() == "accessible"]
        for name, types, _count in NATIONAL_LADDER_CLASSES:
            matched = [row for row in accessible_national if row[1].strip() in types]
            ladder[name]["recorded"] = len(matched)
            ladder[name]["surfaces"] = [row[0].strip() for row in matched]
    missing_ladder = [
        f"{name}({ladder[name]['recorded']}/{count})"
        for name, _types, count in NATIONAL_LADDER_CLASSES
        if ladder[name]["recorded"] < count
    ]
    if market is None:
        # The contract was written before the row existed, so the project was
        # sealed before R1: adding the row now would trip
        # `criterion-added-after-freeze-without-reopen`.  The owner's decision of
        # 2026-08-20 takes the simpler road -- warn and name what could not be
        # checked, do not fail.  A contract that has the row and left it blank is
        # a new project and is refused below.
        warnings.append(
            "buyer-market-code-not-declared-pre-r1:"
            + ",".join(name for name, _types, _count in NATIONAL_LADDER_CLASSES)
        )
    elif not market:
        issues.append("buyer-market-code-not-declared")
    elif not national:
        issues.append(f"national-enumeration-surface-missing:{market}:{required}")
    elif not accessible_national:
        issues.append(f"national-enumeration-surface-not-accessible:{market}:{required}")
    elif missing_ladder:
        # Steps 1-3 of the ladder are three different looks at the same market
        # and one of them is not the other two.  The third pilot's census had a
        # national channel and still missed Bergans, Rejka, Fjord Nansen,
        # Helsport and Regatta.
        issues.append(
            f"national-enumeration-ladder-incomplete:{market}:" + ",".join(missing_ladder)
        )
    # B9, the order rule read earlier than it used to be.  Questions and
    # explanation first, then criteria and the research plan, and only then
    # looking for models.  E1 is where looking begins, so E1 is where an
    # unclosed intake stops it.
    #
    # What this does NOT claim, corrected after the section-B audit caught the
    # overstatement: the order was already refused.  `phase-order-invalid` in
    # `validate_phase_contract` has always rejected a project whose phases close
    # out of sequence, and it would have rejected the run that started before
    # the buyer answered.  What R10 added is two readers that speak *earlier* --
    # this gate, and `close_phase.py` -- so the refusal arrives when the work is
    # attempted rather than when the whole project is next validated.
    closures = phase_closure_status(one(files, "state"))
    intake_status = closures.get("E0 intake")
    if intake_status is not None and intake_status != "closed":
        issues.append("intake-not-closed-before-enumeration")

    # A5: the locale the whole ladder rests on. A blank row is a question the
    # intake skipped; every row absent is a contract older than the rule.
    locale = _buyer_locale(decision_contract)
    unanswered = sorted(set(locale["rows_blank"]) | set(locale["rows_absent"]))
    if unanswered:
        # Named, not blocking.  A5 asks for the question to be put and the
        # answer recorded where a gate can read it; the market code is the part
        # with teeth, because the ladder cannot be checked without it, and the
        # language and the currency are read by the agent rather than by a
        # check.  Failing here would also fail every project sealed before these
        # two rows existed, which is the migration this package has already
        # answered once, the same way.
        warnings.append("buyer-locale-not-declared:" + ",".join(unanswered))
    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "details": {
            "surfaces": len(surfaces),
            "brands": len(brands),
            "intake_phase_status": intake_status or "not-recorded",
            "buyer_locale": locale["declared"],
            "buyer_locale_rows_absent": locale["rows_absent"],
            "buyer_locale_rows_blank": locale["rows_blank"],
            "buyer_market_code": market or None,
            "buyer_market_code_source": (
                "absent-pre-r1-contract" if market is None
                else "decision-contract:Buyer market code"
            ),
            "national_channel_surface_types": sorted(NATIONAL_CHANNEL_SURFACE_TYPES),
            "national_surfaces": [row[0].strip() for row in national],
            "national_surfaces_accessible": [row[0].strip() for row in accessible_national],
            "national_ladder": ladder,
            "national_ladder_missing": missing_ladder,
            "international_market_set": international,
            "international_market_set_source": international_source,
        },
    }


def _process(files: dict[str, str], profile: str, agent_mode: str) -> dict[str, Any]:
    price_source = one(files, "inventory") if profile == "quick" else one(files, "prices")
    handoff = one(files, "agent-brief") or one(files, "state")
    return validate_process_review(
        one(files, "shortlist"), price_source, one(files, "facts"), handoff,
        one(files, "decision-log"), agent_mode,
    )


def _census_logs(files: dict[str, str], agent_mode: str) -> dict[str, Any]:
    if not one(files, "coverage-a") and one(files, "inventory"):
        route_ids = ("inventory",)
    else:
        route_ids = ("coverage-a",) if agent_mode == "single-pass" else ("coverage-a", "coverage-b")
    issues: list[str] = []
    rows_total = 0
    census_rows = 0
    metrics_rows = 0
    declared_none = True
    query_families: set[str] = set()
    query_family_rows = 0
    legacy_query_rows = 0
    required_query_families = {
        "category-synonyms", "use-scenarios", "buyer-circumstances",
        "feature-terms", "brands-families", "market-retail",
    }
    for document_id in route_ids:
        content = one(files, document_id)
        header, rows = parse_markdown_table_with_header_after_marker(content, "census-search-log")
        accepted_headers = {
            (
                "pass: census / classification", "lane", "query family", "surface",
                "query/partition", "constraint ids applied", "rows found",
            ),
            (
                "pass: census / classification", "lane", "surface", "query/partition",
                "constraint ids applied", "rows found",
            ),
            (
                "pass", "lane", "surface", "query", "constraint ids applied", "rows found",
            ),
        }
        if header and tuple(header) not in accepted_headers:
            issues.append("census-search-log-header-invalid")
        if not rows:
            issues.append("census-search-log-missing")
            continue
        for row in rows:
            rows_total += 1
            if len(row) not in {6, 7} or row[0].strip() not in {"census", "classification"}:
                issues.append("census-search-log-row-invalid")
                continue
            if len(row) == 7:
                family = row[2].strip()
                if family not in required_query_families:
                    issues.append("census-query-family-invalid")
                else:
                    query_families.add(family)
                    query_family_rows += 1
                constraint_index = 5
            else:
                legacy_query_rows += 1
                constraint_index = 4
            if row[0].strip() == "census":
                census_rows += 1
                if row[constraint_index].strip().lower() not in {"none", "n/a"}:
                    declared_none = False
                    issues.append("census-used-constraint-filter")
        metrics_header, metrics = parse_markdown_table_with_header_after_marker(content, "execution-metrics")
        expected_metrics = [
            "route", "surfaces", "pages/partitions", "unique models", "duplicates",
            "elapsed minutes", "token usage", "stop reason",
        ]
        if metrics_header and metrics_header != expected_metrics:
            issues.append("census-execution-metrics-header-invalid")
        if not metrics:
            issues.append("census-execution-metrics-missing")
        for row in metrics:
            if (
                len(row) != 8
                or not row[0].strip()
                or any(not row[index].strip().isdigit() for index in (1, 2, 3, 4))
                or not re.fullmatch(r"\d+(?:\.\d+)?", row[5].strip())
                or not (row[6].strip().isdigit() or row[6].strip() == "not-available")
                or not row[7].strip()
            ):
                issues.append("census-execution-metrics-row-invalid")
            else:
                metrics_rows += 1
    if census_rows == 0:
        issues.append("census-search-log-missing")
    if query_family_rows and legacy_query_rows:
        issues.append("census-query-family-contract-mixed")
    missing_query_families = sorted(required_query_families - query_families)
    if query_family_rows:
        issues.extend(
            f"census-query-family-missing:{family}"
            for family in missing_query_families
        )
    return {
        "valid": not issues,
        "issues": issues,
        "details": {
            "rows": rows_total,
            "census_rows": census_rows,
            "execution_metrics_rows": metrics_rows,
            "query_family_contract": (
                "query-family-v1" if query_family_rows else "legacy-unmeasured"
            ),
            "query_family_rows": query_family_rows,
            "query_families_seen": sorted(query_families),
            "query_families_missing": missing_query_families if query_family_rows else [],
            "procedure_declaration": (
                "procedure-declared" if declared_none and census_rows else "declaration-conflicted"
            ),
        },
    }


def validate_phase_gate(files: dict[str, str], profile: str, agent_mode: str, gate: str) -> dict[str, Any]:
    if gate == "intake-review":
        intake = validate_intake_review(
            one(files, "decision-contract"), one(files, "state"), one(files, "decision-log"),
            agent_mode, profile, one(files, "user-intake"),
        )
        provenance = validate_hard_constraint_provenance(
            one(files, "decision-contract"), one(files, "decision-log")
        )
        supersession = validate_decision_supersession(one(files, "decision-log"))
        dispatch_document = (
            one(files, "state") if profile == "quick" else one(files, "agent-brief")
        )
        dispatch = validate_agent_brief_contract(
            one(files, "decision-contract"), one(files, "state"),
            dispatch_document, agent_mode, profile,
        )
        return {
            "valid": all(
                bool(part["valid"])
                for part in (intake, provenance, supersession, dispatch)
            ),
            "issues": sorted(
                set(intake.get("issues", []))
                | set(provenance.get("issues", []))
                | set(supersession.get("issues", []))
                | set(dispatch.get("issues", []))
            ),
            "warnings": sorted(
                set(intake.get("warnings", []))
                | set(dispatch.get("warnings", []))
            ),
            "details": {
                **intake.get("details", {}),
                "hard_constraint_provenance": provenance["details"],
                "decision_supersession": supersession["details"],
                "dispatch_contract": dispatch["details"],
            },
        }
    if gate == "brand-enumeration":
        return _brand_enumeration(files)
    if gate == "inventory-freeze":
        state = one(files, "state")
        schema_match = re.search(r"research-purchase:schema=(\d+)", state)
        schema_version = int(schema_match.group(1)) if schema_match else 1
        inventory = validate_inventory_freeze(
            one(files, "inventory"), schema_version=schema_version,
            decision_contract_content=one(files, "decision-contract"),
            decision_log_content=one(files, "decision-log"),
        )
        logs = _census_logs(files, agent_mode)
        return {
            "valid": bool(inventory["valid"]) and bool(logs["valid"]),
            "issues": sorted(set(inventory.get("issues", [])) | set(logs.get("issues", []))),
            "warnings": inventory.get("warnings", []),
            "details": {
                **inventory.get("details", {}),
                "census_logs": logs["details"],
                "objective_coverage_checks": {
                    "candidate_census_provenance": inventory.get("details", {}).get("candidates_with_census_provenance", 0),
                    "model_rows_total": inventory.get("details", {}).get("model_rows_total", 0),
                    "catalogues_with_published_claim": inventory.get("details", {}).get("catalogues_with_published_claim", "0/0"),
                    "catalogue_coverage_fraction": inventory.get("details", {}).get("catalogue_coverage_fraction", "0/0"),
                },
            },
        }
    if gate == "category-profile-review":
        return validate_category_profile(
            one(files, "decision-contract"), one(files, "inventory"), one(files, "facts"),
            one(files, "user-market-overview"), category_table_contents(files),
        )
    if gate == "process-review":
        process = _process(files, profile, agent_mode)
        scoring = validate_scoring_readiness(
            one(files, "preferences"), one(files, "shortlist"),
            one(files, "decision-log"), profile, one(files, "decision-contract"),
        )
        return {
            "valid": bool(process["valid"]) and bool(scoring["valid"]),
            "issues": sorted(set(process.get("issues", [])) | set(scoring.get("issues", []))),
            "warnings": sorted(
                set(process.get("warnings", [])) | set(scoring.get("warnings", []))
            ),
            "details": {**process.get("details", {}), "scoring_readiness": scoring["details"]},
        }
    if gate == "narrowing-review":
        narrowing = validate_narrowing_review(files, one(files, "decision-log"))
        compatibility = validate_kit_compatibility(
            one(files, "shortlist"), one(files, "decision-log")
        )
        return {
            "valid": bool(narrowing["valid"]) and bool(compatibility["valid"]),
            "issues": sorted(
                set(narrowing.get("issues", [])) | set(compatibility.get("issues", []))
            ),
            "warnings": sorted(
                set(narrowing.get("warnings", []))
                | set(compatibility.get("warnings", []))
            ),
            "details": {
                **narrowing.get("details", {}),
                "kit_compatibility": compatibility["details"],
            },
        }
    if gate == "finalist-research":
        return validate_finalist_research(
            one(files, "finalists"), one(files, "user-finalists"), agent_mode,
            one(files, "decision-log"),
        )
    if gate == "decision-review":
        present = bool(one(files, "purchase-plan") and one(files, "user-purchase-plan"))
        return {"valid": present, "issues": [] if present else ["decision-artifacts-missing"], "details": {}}
    if gate == "learning-review":
        present = bool(one(files, "acceptance") and one(files, "user-learning"))
        return {"valid": present, "issues": [] if present else ["learning-artifacts-missing"], "details": {}}
    return {"valid": False, "issues": ["phase-gate-unknown"], "details": {}}


def validate_phase_contract(
    files: dict[str, str], profile: str, agent_mode: str, manifest: dict[str, Any]
) -> dict[str, Any]:
    state = one(files, "state")
    rows = parse_markdown_table_after_marker(state, "write-checkpoints")
    expected_stages = [item[0] for item in PHASES]
    issues: list[str] = []
    warnings: list[str] = []
    disclosures: list[str] = []
    for row in parse_markdown_table_after_marker(state, "phase-reopen-log"):
        if len(row) != 8:
            continue
        phase_key, _stamp, _decision, document_id, marker, entries, sealed = (
            cell.strip() for cell in row[:7]
        )
        if not entries.isdigit() or not DIGEST.fullmatch(sealed):
            continue
        document = one(files, document_id)
        # A retired seal is evidence, and evidence nobody reads is decoration.
        # A legitimate reopen changes sealed records on purpose, so this is not
        # an error -- it is a disclosure that always names what changed.
        if document and section_prefix_digest(document, marker, int(entries)) != sealed:
            disclosures.append(
                f"phase-section-reseal-differs:{phase_key}/{document_id}/{marker}"
            )
    disclosure = validate_reopen_disclosure(
        state, one(files, "user-state"), one(files, "decision-log")
    )
    issues.extend(disclosure.get("issues", []))
    seals: dict[tuple[str, str, str], tuple[int, str]] = {}
    seals_recorded = "research-purchase:section=phase-section-seals" in state
    for row in parse_markdown_table_after_marker(state, "phase-section-seals"):
        if len(row) == 5 and row[3].strip().isdigit() and DIGEST.fullmatch(row[4].strip()):
            key = (row[0].strip(), row[1].strip(), row[2].strip())
            entries = int(row[3].strip())
            if key in seals and entries < seals[key][0]:
                # An append-only ledger cannot shrink.  Without this, appending
                # one row with a smaller count silently supersedes the real seal.
                issues.append("phase-section-seal-count-decreased")
            seals[key] = (entries, row[4].strip())
    if len(rows) != len(PHASES) or any(len(row) != 6 for row in rows):
        safety_results = {
            "intake-review": validate_phase_gate(files, profile, agent_mode, "intake-review"),
            "inventory-freeze": validate_phase_gate(files, profile, agent_mode, "inventory-freeze"),
        }
        scoring = validate_scoring_readiness(
            one(files, "preferences"), one(files, "shortlist"),
            one(files, "decision-log"), profile, one(files, "decision-contract"),
        )
        safety_results["scoring-readiness"] = scoring
        diagnostic_issues = {"phase-checkpoint-schema-invalid"}
        for result in safety_results.values():
            diagnostic_issues.update(result.get("issues", []))
        for stage, _, _ in PHASES:
            diagnostic_issues.update(
                validate_phase_artifacts(files, manifest, stage).get("issues", [])
            )
        return {
            "valid": False,
            "issues": sorted(diagnostic_issues),
            "details": {"rows": len(rows), "safety_results": safety_results},
        }
    if [row[0].strip() for row in rows] != expected_stages or [row[3].strip() for row in rows] != [item[1] for item in PHASES]:
        issues.append("phase-checkpoint-schema-invalid")

    statuses = [row[1].strip() for row in rows]
    if any(status not in {"open", "closed", "not-reached"} for status in statuses):
        issues.append("phase-status-invalid")
    first_not_closed = next((index for index, status in enumerate(statuses) if status != "closed"), len(statuses))
    if any(status == "closed" for status in statuses[first_not_closed + 1:]):
        issues.append("phase-order-invalid")
    open_indices = [index for index, status in enumerate(statuses) if status == "open"]
    if len(open_indices) > 1 or (open_indices and open_indices[0] != first_not_closed):
        issues.append("phase-order-invalid")
    if any(status == "open" for status in statuses[first_not_closed + 1:]):
        issues.append("phase-order-invalid")

    # R17-3.5: `not-reached` is a claim, and the notes can contradict it.
    #
    # The motorcycle run closed E0 and never touched this table again. Its
    # census, its weights, its finalists, its decision and the purchase itself
    # all happened while every row from E2 down read `not-reached`. Nothing
    # noticed, because every rule below runs only over rows marked `closed`: a
    # project that closes nothing is validated against nothing, and the buyer
    # was six hundred rows of research past a ledger that said he had not
    # started. This is measured against the sections each phase owns, so it
    # cannot be satisfied by editing the word without doing the work, nor
    # triggered by an agent midway through a phase it has honestly declared
    # `open`.
    rows_by_stage = {
        stage.split()[0]: phase_section_rows(files, stage.split()[0], manifest)
        for stage, _gate, _ids in PHASES
    }
    # Only once the ledger is in use. A project that has closed nothing has not
    # started keeping this record, and half the acceptance fixtures in this
    # package are exactly that: a single gate's tables filled in over the
    # untouched template state note, testing something else entirely. The rule
    # this states is "once you keep the ledger, keep it", and the motorcycle
    # run is inside it -- E0 closed on the first day and nothing after.
    ledger_in_use = any(status == "closed" for status in statuses)
    # Reopening retires closure claims; it never retires the work already in
    # the notes.  Downstream artefacts therefore remain visible and must keep
    # participating in the same reachability and ordering checks until their
    # phases are refreshed and closed again.  A permanent exemption attached
    # to a historical reopen row made one E0 reopen silence every later check.
    worked_without_closing = sorted(
        f"{stage}: {rows_by_stage[stage.split()[0]]} rows written"
        for index, (stage, _gate, _ids) in enumerate(PHASES)
        if ledger_in_use
        and rows[index][1].strip() == "not-reached"
        and rows_by_stage[stage.split()[0]]
    )
    if worked_without_closing:
        issues.append("phase-worked-while-recorded-not-reached")

    # R17-3.1: "the data were not finished being collected and we had already
    # started on the weights" -- the buyer's own words. A scoring model built
    # on a partial list is a model of a partial picture, and it cannot be
    # re-derived later without re-asking every question. E2 is where the list
    # stops moving, so E2 is what E4 waits for.
    #
    # Every E4-owned table, not the weighting table alone. An audit measured
    # the motorcycle run and found its `weighting-result` empty and its
    # `value-functions` carrying the eight rows this fires on -- and a value
    # function is a scale drawn against a range of models, so it goes stale
    # with the list exactly as a weight does. Naming this after weights alone
    # would have described a table with nothing in it.
    freeze_closed = rows[PHASE_ORDER["E2"]][1].strip() == "closed"
    scoring_model_before_freeze = (
        rows_by_stage["E4"]
        if ledger_in_use and not freeze_closed
        else 0
    )
    if scoring_model_before_freeze:
        issues.append("scoring-model-started-before-inventory-freeze")

    results: dict[str, Any] = {}
    for index, (stage, gate, document_ids) in enumerate(PHASES):
        row = rows[index]
        if row[1].strip() != "closed":
            continue
        if row[2].strip() != "current" or not ISO_DATE.fullmatch(row[4].strip()) or not DIGEST.fullmatch(row[5].strip()):
            issues.append(f"phase-{stage[:2].lower()}-closure-record-invalid")
        expected_digest = phase_artifact_digest(files, document_ids, stage=stage)
        if row[5].strip() != expected_digest:
            # Every closed phase, not only the newest one.  Checking the last
            # closed phase alone meant a broken seal disappeared from the report
            # as soon as the project advanced past it.
            issues.append(f"phase-{stage[:2].lower()}-artifact-digest-mismatch")
        phase_key = stage.split()[0]
        for document_id, markers in APPEND_ONLY_SEALS.get(phase_key, {}).items():
            document = one(files, document_id)
            for marker in markers:
                record = seals.get((phase_key, document_id, marker))
                if record is None:
                    if seals_recorded:
                        # The table exists, so this project is not a pre-seal
                        # project: a missing row is a removal, not a migration.
                        issues.append(f"phase-{stage[:2].lower()}-section-seal-missing")
                    else:
                        warnings.append(
                            f"phase-section-seal-unrecorded:{phase_key}/{document_id}/{marker}"
                        )
                    continue
                entries, sealed_digest = record
                if not document or section_prefix_digest(document, marker, entries) != sealed_digest:
                    issues.append(f"phase-{stage[:2].lower()}-section-seal-mismatch")
        result = validate_phase_gate(files, profile, agent_mode, gate)
        artifacts = validate_phase_artifacts(
            files, manifest, stage, require_history=True
        )
        results[stage] = {"gate": result, "artifacts": artifacts}
        if not result.get("valid"):
            issues.append(f"phase-{stage[:2].lower()}-{gate}-not-passed")
        if not artifacts.get("valid"):
            issues.extend(artifacts.get("issues", []))

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "warnings": sorted(set(warnings)),
        "disclosures": sorted(set(disclosures)),
        "details": {
            "current_phase": expected_stages[first_not_closed] if first_not_closed < len(PHASES) else None,
            "highest_closed_phase": expected_stages[first_not_closed - 1] if first_not_closed else None,
            "next_allowed_phase": expected_stages[first_not_closed] if first_not_closed < len(PHASES) else None,
            "gate_results": results,
            # The population this reads: every section every phase owns.
            "phase_section_rows_written": sum(rows_by_stage.values()),
            "phase_rows_written_by_stage": rows_by_stage,
            "phase_worked_while_recorded_not_reached": worked_without_closing,
            "scoring_model_rows_written_before_inventory_freeze": (
                scoring_model_before_freeze
            ),
            # The ledger itself, as a population: one row per phase. The count
            # of phases accused is a share of this, not of the section rows.
            "phase_checkpoint_rows_read": len(rows),
        },
    }
