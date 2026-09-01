#!/usr/bin/env python3
"""Validate a folder or connector JSON representation of a purchase project."""

from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from pathlib import Path, PurePosixPath
from typing import Any

try:
    from _project_manifest import (
        ALL_AGENT_MODES,
        ALL_PROFILES,
        document_matches_agent_mode,
        document_matches_profile,
        document_output_path,
        load_manifest,
        select_documents,
    )
    from _coverage_rules import validate_availability_review, validate_inventory_freeze
    from _category_profile import (
        TABLE_VIEW_MARKER, category_table_contents, validate_category_profile,
    )
    from _narrowing import validate_narrowing_review
    from _finalists import validate_finalist_research
    from _process_contract import validate_intake_review, validate_process_review
    from _scoring_readiness import validate_scoring_readiness
    from _project_files import (
        is_generated_view,
        load_project_files,
        normalize_connector_markdown_name,
    )
    from _phase_contract import validate_phase_contract, validate_phase_gate
except ModuleNotFoundError:  # Support `python -m scripts.validate_project`.
    from ._project_manifest import (
        ALL_AGENT_MODES,
        ALL_PROFILES,
        document_matches_agent_mode,
        document_matches_profile,
        document_output_path,
        load_manifest,
        select_documents,
    )
    from ._coverage_rules import validate_availability_review, validate_inventory_freeze
    from ._category_profile import (
        TABLE_VIEW_MARKER, category_table_contents, validate_category_profile,
    )
    from ._narrowing import validate_narrowing_review
    from ._finalists import validate_finalist_research
    from ._process_contract import validate_intake_review, validate_process_review
    from ._scoring_readiness import validate_scoring_readiness
    from ._project_files import (
        is_generated_view,
        load_project_files,
        normalize_connector_markdown_name,
    )
    from ._phase_contract import validate_phase_contract, validate_phase_gate


NOTE_TARGET_TEXT_LINES = 200
NOTE_MAX_TEXT_LINES = 300
DOCUMENT_ID_PATTERN = re.compile(r"<!--\s*research-purchase:id=([a-z0-9-]+)\s*-->")
PROFILE_PATTERN = re.compile(r"<!--\s*research-purchase:profile=([a-z]+)\s*-->")
AGENT_MODE_PATTERN = re.compile(r"<!--\s*research-purchase:agent-mode=([a-z-]+)\s*-->")
SCHEMA_PATTERN = re.compile(r"<!--\s*research-purchase:schema=(\d+)\s*-->")
AUDIENCE_PATTERN = re.compile(r"<!--\s*research-purchase:audience=(agent|user)\s*-->")
USER_LANGUAGE_PATTERN = re.compile(
    r"<!--\s*research-purchase:user-language=([A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*)\s*-->"
)
NUMBERED_NOTE_PATTERN = re.compile(r"^\d{2} — .+\.md$")
INTERNAL_ID_PATTERN = re.compile(r"\b(?:WM|H|D|U|CF|B|M|CAT)-\d{3,}\b|\bR-14\b|\bS-\d{2}\b")
SCENARIO_FIELD_PATTERN = re.compile(r"\bscenario:\s*[A-Za-z0-9-]+", re.IGNORECASE)
MODIFIER_FIELD_PATTERN = re.compile(r"\bmodifier:\s*[A-Za-z0-9_-]+", re.IGNORECASE)
# B1: the buyer never sees a machine identifier. The question is localised and
# its answer options were not -- all fifteen of the third pilot's elicitation
# rows offered `hard; soft; bonus; not-considered`, and the research-mode
# question offered `true-independent` and its two siblings. Only unambiguous
# hyphenated identifiers are listed: `quick`, `hard` and `soft` are ordinary
# words in both languages and refusing them would refuse ordinary prose.
MACHINE_STATUS_PATTERN = re.compile(
    r"\b(?:verified-primary|pending-verification|not-found-in-accessible-channels|"
    r"not-found-in-checked-channels|in-class-candidate|out-of-category-scope|"
    r"channel-unavailable|relevant-models-found|out-of-class|not-prioritized|narrative-only|"
    r"criterion-candidate|scoring-criterion|not-applicable|"
    r"true-independent|sequential-rederivation|single-pass|"
    r"not-considered|residual-bonus|soft-threshold|non-functional-constraint|"
    r"removes-before-ranking|ranks-only|bonus-only|revisit-after-broad-list)\b"
)
AMBIGUOUS_STATUS_WORD_PATTERN = re.compile(
    r"\b(?:discontinued|unchecked|conflicting|corroborated|anecdotal|watchlist)\b",
    re.IGNORECASE,
)
TEMPLATE_MARKERS = {
    "{{PROJECT_NAME}}",
    "{{PRODUCT_CATEGORY}}",
    "{{CREATED_DATE}}",
    "{{ARTIFACT_PROFILE}}",
    "{{AGENT_MODE}}",
}


def count_non_table_text_lines(content: str) -> int:
    """Count non-empty Markdown lines except pipe-table rows and hidden markers."""
    return sum(
        1
        for line in content.splitlines()
        if line.strip()
        and not line.lstrip().startswith("|")
        and not line.lstrip().startswith("<!-- research-purchase:")
    )


def required_documents(
    manifest: dict[str, Any], profile: str, agent_mode: str
) -> dict[str, str]:
    return {
        str(item["id"]): document_output_path(item)
        for item in select_documents(manifest, profile, agent_mode)
    }


def load_folder(path: str) -> tuple[str, dict[str, str]]:
    return load_project_files(path)


def load_connector_json() -> tuple[str, dict[str, str]]:
    payload = json.load(sys.stdin)
    if isinstance(payload, dict) and "files" in payload:
        payload = payload["files"]
    if not isinstance(payload, dict):
        raise ValueError(
            "stdin JSON must be {filename: content} or {\"files\": {filename: content}}"
        )
    files: dict[str, str] = {}
    for raw_name, raw_content in payload.items():
        name = normalize_connector_markdown_name(raw_name)
        if not name.lower().endswith(".md") and not is_generated_view(name):
            continue
        if not isinstance(raw_content, str):
            raise ValueError(f"Connector content for {name!r} must be a string")
        files[name] = raw_content
    return "stdin-json", files


def content_for_document_id(files: dict[str, str], document_id: str) -> list[str]:
    """Return managed note contents matching one hidden document ID."""
    marker = f"research-purchase:id={document_id}"
    return [content for content in files.values() if marker in content]


def visible_markdown_lines(content: str) -> list[tuple[int, str]]:
    """Return all user-visible lines, including fenced blocks."""
    visible: list[tuple[int, str]] = []
    for number, line in enumerate(content.splitlines(), 1):
        if line.lstrip().startswith("<!--"):
            continue
        visible.append((number, line))
    return visible


PAYLOAD_SCRIPT = re.compile(
    r'<script id="research-purchase-data" type="application/json">([\s\S]*?)</script>'
)


WIKI_LINK = re.compile(r"\[\[([^\]|#]+)")
BACK_LINK = re.compile(r"research-purchase:view-back-link=([^>\n]*?)\s*-->")


def documents_unavailable(named: dict[str, list[str]]) -> dict[str, Any] | None:
    """Why a gate cannot run over these documents, or `None` if it can.

    R16. Both of this package's two long-standing breakages were one fault, and
    the fault was this verdict. Every guard here asked `len(items) == 1` and
    reported "ambiguous" for anything else -- so **absent** was reported as
    **ambiguous**, and three rounds looked for a duplicate document that never
    existed. On the third pilot no document ID resolves to more than one file;
    `user-market-overview` and `user-finalists` resolve to *none*, because the
    gate was pointed at `90 — Agent workspace`, a subfolder holding only the
    technical half of a project. The buyer-facing notes live at project root by
    design, exactly as the manifest says.

    Absent and duplicated need different words because they need different acts:
    one means point at the whole project or write the note, the other means
    resolve a genuine collision.
    """
    absent = sorted(name for name, items in named.items() if not items)
    duplicated = sorted(name for name, items in named.items() if len(items) > 1)
    if not absent and not duplicated:
        return None
    issues: list[str] = []
    if absent:
        issues.append("gate-documents-absent:" + ",".join(absent))
    if duplicated:
        issues.append("gate-documents-duplicated:" + ",".join(duplicated))
    return {
        "valid": False,
        "issues": issues,
        "details": {"documents_absent": absent, "documents_duplicated": duplicated},
    }


def generated_view_links(
    files: dict[str, str], views: list[str]
) -> tuple[list[str], list[str]]:
    """Which pages no note points at, and which pages point at no note."""
    linked: set[str] = set()
    for name, text in files.items():
        if not name.lower().endswith(".md"):
            continue
        for target in WIKI_LINK.findall(text):
            stem = PurePosixPath(target.strip()).name
            linked.add(stem)
            linked.add(stem[:-5] if stem.lower().endswith(".html") else stem + ".html")
    names = {PurePosixPath(name).name for name in files}
    unlinked: list[str] = []
    without_back: list[str] = []
    for view in views:
        if TABLE_VIEW_MARKER not in files.get(view, ""):
            continue
        leaf = PurePosixPath(view).name
        if leaf not in linked and leaf[:-5] not in linked:
            unlinked.append(view)
        if TABLE_VIEW_MARKER not in files.get(view, ""):
            continue
        match = BACK_LINK.search(files.get(view, ""))
        # Absent is an older page, not a page in breach; present and pointing at
        # a note that is not here is a link the buyer would follow to nothing.
        target = match.group(1).strip() if match else ""
        if not target or target not in names:
            without_back.append(view)
    return sorted(unlinked), sorted(without_back)


def generated_view_freshness(
    files: dict[str, str], views: list[str]
) -> tuple[list[str], list[str]]:
    """Which derived pages were built from data that has since changed.

    A digest rather than a modification time, and the third pilot is the reason:
    an unsynced file, a cached browser copy and a page never rebuilt all look
    identical in an mtime, and nobody could say which had happened. The digest
    travels inside the page, so copying or syncing it changes nothing.
    """
    try:
        from build_category_table import source_digest
    except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
        from .build_category_table import source_digest  # type: ignore[no-redef]
    markdown = {name: text for name, text in files.items() if name.lower().endswith(".md")}
    current = source_digest(markdown)
    stale: list[str] = []
    unstamped: list[str] = []
    for name in views:
        text = files.get(name, "")
        # E6-2. `is_generated_view` calls any `.html` in the folder a generated
        # page, so a saved web page, an invoice or a receipt the buyer filed
        # beside his notes became a finding about our own builder. R15 made
        # unstamped pages a warning, which turned that from harmless into noise
        # on every project with a stray file. A page this package generated says
        # so in its own marker; a page that does not is somebody else's file and
        # none of our business.
        if TABLE_VIEW_MARKER not in text:
            continue
        match = PAYLOAD_SCRIPT.search(text)
        if not match:
            # R15-F4. This used to `continue`, so a page with no payload at all
            # got no verdict of any kind -- and ten of the third pilot's eleven
            # pages were written by hand and have no payload. The rule returned
            # nothing on the very folder it was built from. A page nobody can
            # place is the finding.
            unstamped.append(name)
            continue
        try:
            payload = json.loads(match.group(1).replace("<\\/", "</"))
        except ValueError:
            unstamped.append(name)
            continue
        recorded = str(payload.get("source_digest", ""))
        if not recorded:
            # A page built before this rule carries no digest. Named, not
            # refused: it is an older project, not a project in breach.
            unstamped.append(name)
        elif recorded != current:
            stale.append(name)
    return sorted(stale), sorted(unstamped)


def validate_files(
    source: str,
    files: dict[str, str],
    profile: str,
    agent_mode: str,
    manifest: dict[str, Any],
    *,
    allow_legacy: bool = False,
) -> dict[str, Any]:
    expected_all = required_documents(manifest, profile, agent_mode)
    known = {str(item["id"]): item for item in manifest["documents"]}
    by_id: dict[str, list[str]] = {}
    empty: list[str] = []
    unresolved_markers: list[str] = []
    extra_markdown_files: list[str] = []
    generated_views: list[str] = []
    for name, content in files.items():
        if is_generated_view(name):
            # A generated buyer view carries no document ID; the category gate
            # compares it with canonical evidence instead.
            generated_views.append(name)
            continue
        match = DOCUMENT_ID_PATTERN.search(content)
        if match:
            by_id.setdefault(match.group(1), []).append(name)
            if not content.strip():
                empty.append(name)
            if any(marker in content for marker in TEMPLATE_MARKERS):
                unresolved_markers.append(name)
        else:
            extra_markdown_files.append(name)

    # E4. The buyer never saw the last version of a table, and on the third
    # pilot's run folder all eleven derived pages predate the last write to the
    # canonical layer they project -- the page named "current" by 47 minutes
    # against the layer it shows, the oldest by 87 hours.
    #
    # What that rules out, precisely: a sync, because a sync makes a file newer,
    # never older. What it does NOT rule out is the browser cache -- it is
    # excluded as an explanation of the *file times*, not of what the buyer saw,
    # and a page can be stale on disk AND served from cache. R14's comment read
    # as though both were excluded; only one is.
    #
    # The argument that needs no clock at all is simpler and stronger: the run
    # folder holds `30 - Robocha tablytsia shyrokoho spysku` and
    # `40 - ... (aktualna)`, the same table rebuilt under a new name with the
    # old one left beside it and nothing marking which is current.
    #
    # So a page carries a digest of the data it was built from, and a page whose
    # data has moved on says so here rather than waiting to be noticed.
    stale_views, unstamped_views = generated_view_freshness(files, generated_views)
    # E3: every generated page is reachable from a note by `[[wiki-link]]`, and
    # links back. Done by hand until now, and not always -- which leaves a page
    # the buyer can only find if he remembers it exists.
    unlinked_views, viewless_links = generated_view_links(files, generated_views)

    state_content = "".join(files[name] for name in by_id.get("state", []))
    schema_matches = SCHEMA_PATTERN.findall(state_content)
    explicit_schema = int(schema_matches[0]) if len(schema_matches) == 1 else None
    schema_version = explicit_schema if explicit_schema is not None else 1
    schema_source = "explicit" if explicit_schema is not None else "inferred-legacy"
    legacy = schema_version == 1
    expected = {
        document_id: path
        for document_id, path in expected_all.items()
        if str(known[document_id].get("audience")) == "agent"
    }

    missing_ids = sorted(set(expected) - set(by_id))
    out_of_profile_ids = sorted(
        document_id
        for document_id in by_id
        if document_id in known
        and not document_matches_profile(known[document_id], profile)
        and document_matches_agent_mode(known[document_id], agent_mode)
    )
    inapplicable_ids = sorted(
        document_id
        for document_id in by_id
        if document_id in known
        and not document_matches_agent_mode(known[document_id], agent_mode)
    )
    unknown_document_ids = sorted(set(by_id) - set(known))
    duplicate_ids = {
        document_id: names for document_id, names in by_id.items() if len(names) > 1
    }
    filename_pattern_violations = sorted(
        name
        for names in by_id.values()
        for name in names
        if not NUMBERED_NOTE_PATTERN.fullmatch(PurePosixPath(name).name)
    )

    audience_path_violations: list[str] = []
    audience_marker_violations: list[str] = []
    user_internal_token_violations: list[dict[str, object]] = []
    user_language_token_warnings: list[dict[str, object]] = []
    user_view_source_violations: list[str] = []
    for document_id, names in by_id.items():
        document = known.get(document_id)
        if document is None:
            continue
        if schema_version < 3:
            continue
        declared_audience = str(document.get("audience", ""))
        for name in names:
            content = files[name]
            markers = AUDIENCE_PATTERN.findall(content)
            if declared_audience == "agent" and (len(markers) != 1 or markers[0] != "agent"):
                audience_marker_violations.append(name)
            elif declared_audience == "user" and markers:
                audience_marker_violations.append(name)
            path = PurePosixPath(name)
            if declared_audience == "agent" and path.parent.as_posix() != "90 — Agent workspace":
                audience_path_violations.append(name)
            elif declared_audience == "user" and path.parent != PurePosixPath("."):
                audience_path_violations.append(name)
            if declared_audience != "user":
                continue
            view_sources = document.get("view_sources", [])
            if not isinstance(view_sources, list) or not view_sources or any(str(item) not in known for item in view_sources):
                user_view_source_violations.append(name)
            for line_number, line in visible_markdown_lines(content):
                matches = list(INTERNAL_ID_PATTERN.finditer(line))
                matches += list(SCENARIO_FIELD_PATTERN.finditer(line))
                matches += list(MODIFIER_FIELD_PATTERN.finditer(line))
                matches += list(MACHINE_STATUS_PATTERN.finditer(line))
                for match in sorted(matches, key=lambda item: item.start()):
                    user_internal_token_violations.append(
                        {"file": name, "line": line_number, "token": match.group(0)}
                    )
                for match in AMBIGUOUS_STATUS_WORD_PATTERN.finditer(line):
                    user_language_token_warnings.append(
                        {"file": name, "line": line_number, "token": match.group(0)}
                    )
    audience_path_violations.sort()
    audience_marker_violations.sort()

    decision_content = "".join(files[name] for name in by_id.get("decision-log", []))
    state_has_next_action = "<!-- research-purchase:section=next-action -->" in state_content
    state_has_active_decisions = (
        "<!-- research-purchase:section=active-decisions -->" in state_content
    )
    decision_log_has_decision_section = (
        "<!-- research-purchase:section=decision-log -->" in decision_content
    )
    decision_log_has_conflict_section = (
        "<!-- research-purchase:section=conflict-log -->" in decision_content
    )
    decision_log_has_initial_id = "D-001" in decision_content
    decision_log_has_schema = all(
        (
            decision_log_has_decision_section,
            decision_log_has_conflict_section,
            decision_log_has_initial_id,
        )
    )
    profile_matches = PROFILE_PATTERN.findall(state_content)
    agent_mode_matches = AGENT_MODE_PATTERN.findall(state_content)
    embedded_profile = profile_matches[0] if len(profile_matches) == 1 else None
    embedded_agent_mode = agent_mode_matches[0] if len(agent_mode_matches) == 1 else None
    profile_marker_valid = embedded_profile == profile
    agent_mode_marker_valid = embedded_agent_mode == agent_mode
    user_language_matches = USER_LANGUAGE_PATTERN.findall(state_content)
    user_language = (
        user_language_matches[0] if len(user_language_matches) == 1 else None
    )
    user_language_issues = (
        ["user-language-marker-invalid"]
        if schema_version >= 3 and len(user_language_matches) != 1
        else []
    )
    has_model_sections = any(
        "research-purchase:section=model-catalogue-surfaces" in content
        or "research-purchase:section=model-coverage" in content
        for content in files.values()
    )
    schema_issues: list[str] = []
    if len(schema_matches) > 1 or schema_version not in {1, 2, 3, 4}:
        schema_issues.append("schema-marker-invalid")
    if legacy and has_model_sections:
        schema_issues.append("schema-marker-missing-with-model-sections")
    elif legacy and not allow_legacy:
        schema_issues.append("legacy-project-requires-allow-legacy")

    managed_note_path_violations: list[dict[str, str]] = []
    if schema_version >= 3:
        for document_id, names in by_id.items():
            if document_id not in known:
                continue
            declared_path = PurePosixPath(document_output_path(known[document_id]))
            declared_folder = declared_path.parent
            for name in names:
                actual_path = PurePosixPath(name)
                if actual_path.parent != declared_folder:
                    managed_note_path_violations.append(
                        {
                            "document_id": document_id,
                            "actual": actual_path.as_posix(),
                            "expected": (declared_folder / actual_path.name).as_posix(),
                        }
                    )
    managed_note_path_violations.sort(
        key=lambda item: (item["document_id"], item["actual"])
    )
    path_issues = (
        ["managed-note-outside-declared-folder"]
        if managed_note_path_violations
        else []
    )

    note_text_line_counts: dict[str, int] = {}
    warnings: list[dict[str, object]] = []
    over_limit: list[dict[str, object]] = []
    managed_names = sorted(name for names in by_id.values() for name in names)
    for name in managed_names:
        content = files[name]
        count = count_non_table_text_lines(content)
        note_text_line_counts[name] = count
        entry = {
            "file": name,
            "non_table_text_lines": count,
            "action": "crystallize or split before the next material update",
        }
        if count > NOTE_MAX_TEXT_LINES:
            over_limit.append(entry)
        elif count > NOTE_TARGET_TEXT_LINES:
            warnings.append(entry)

    valid = (
        bool(files)
        and not missing_ids
        and not inapplicable_ids
        and not unknown_document_ids
        and not duplicate_ids
        and not empty
        and not unresolved_markers
        and not filename_pattern_violations
        and state_has_next_action
        and state_has_active_decisions
        and decision_log_has_schema
        and profile_marker_valid
        and agent_mode_marker_valid
        and not schema_issues
        and not managed_note_path_violations
        and not audience_path_violations
        and not audience_marker_violations
        and not user_internal_token_violations
        and not user_view_source_violations
        and not user_language_issues
        and not over_limit
    )
    return {
        "valid": valid,
        "project_source": source,
        "artifact_profile": profile,
        "agent_mode": agent_mode,
        "schema_version": schema_version,
        "schema_source": schema_source,
        "legacy": legacy,
        "model_coverage": "not-evaluated-legacy" if legacy else "not-evaluated-no-gate",
        "issues": (
            schema_issues + path_issues + user_language_issues
            + ([f"generated-view-stale:{','.join(stale_views)}"] if stale_views else [])
            + (
                [f"generated-view-not-linked-from-a-note:{','.join(unlinked_views)}"]
                if unlinked_views else []
            )
        ),
        # R15-F4. These two were details, and a detail no gate reads is not a
        # finding. On the run folder E4 was built from, ten of eleven pages were
        # made by hand, carry no stamp, and so were skipped entirely: the rule
        # returned nothing on the evidence that produced it. Naming them is the
        # least this can do, and "named rather than refused" now means named
        # somewhere a reader looks.
        "structure_warnings": (
            [f"generated-view-unstamped:{','.join(unstamped_views)}"]
            if unstamped_views else []
        ) + (
            [f"generated-view-without-a-link-back:{','.join(viewless_links)}"]
            if viewless_links else []
        ),
        "expected_document_count": len(expected),
        "expected_document_ids": sorted(expected),
        "found_document_ids": sorted(by_id),
        "missing_document_ids": missing_ids,
        "out_of_profile_document_ids": out_of_profile_ids,
        "inapplicable_document_ids": inapplicable_ids,
        "unknown_document_ids": unknown_document_ids,
        "canonical_names_for_missing_ids": [expected[item] for item in missing_ids],
        "duplicate_document_ids": duplicate_ids,
        "empty": empty,
        "unresolved_template_markers": unresolved_markers,
        "extra_markdown_files": sorted(extra_markdown_files),
        "generated_views": sorted(generated_views),
        "stale_generated_views": stale_views,
        "unstamped_generated_views": unstamped_views,
        "generated_views_not_linked_from_a_note": unlinked_views,
        "generated_views_without_a_link_back": viewless_links,
        "embedded_artifact_profile": embedded_profile,
        "embedded_agent_mode": embedded_agent_mode,
        "profile_marker_valid": profile_marker_valid,
        "agent_mode_marker_valid": agent_mode_marker_valid,
        "state_has_next_action": state_has_next_action,
        "state_has_active_decisions": state_has_active_decisions,
        "decision_log_has_schema": decision_log_has_schema,
        "decision_log_has_decision_section": decision_log_has_decision_section,
        "decision_log_has_conflict_section": decision_log_has_conflict_section,
        "decision_log_has_initial_id": decision_log_has_initial_id,
        "filename_pattern_violations": filename_pattern_violations,
        "managed_note_path_violations": managed_note_path_violations,
        "audience_path_violations": audience_path_violations,
        "audience_marker_violations": audience_marker_violations,
        "user_internal_token_violations": user_internal_token_violations,
        "user_language_token_warnings": user_language_token_warnings,
        "user_view_source_violations": sorted(user_view_source_violations),
        "user_language": user_language,
        "expected_filename_pattern": "NN — <localized name>.md (space + em dash U+2014 + space)",
        "note_length_policy": {
            "count": "non-empty Markdown lines excluding pipe-table rows and hidden markers",
            "target_max": NOTE_TARGET_TEXT_LINES,
            "hard_max": NOTE_MAX_TEXT_LINES,
        },
        "note_text_line_counts": note_text_line_counts,
        "note_length_warnings": warnings,
        "note_length_over_limit": over_limit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a purchase-research folder or connector JSON from stdin"
    )
    parser.add_argument("path", nargs="?", help="Project directory")
    parser.add_argument(
        "--stdin-json",
        action="store_true",
        help="Read {filename: content} or {files: {filename: content}} from stdin",
    )
    parser.add_argument(
        "--allow-legacy",
        action="store_true",
        help="Explicitly validate an unmarked historical schema-1 project",
    )
    parser.add_argument(
        "--profile",
        choices=ALL_PROFILES,
        required=True,
        help="Artifact profile embedded in the state note",
    )
    parser.add_argument(
        "--agent-mode",
        choices=ALL_AGENT_MODES,
        required=True,
        help="Agent mode used to determine applicable route artifacts",
    )
    parser.add_argument(
        "--gate",
        choices=(
            # R8-1: the E1 ladder gate was implemented, dispatched by
            # `validate_phase_gate`, listed in `PHASES` -- and offered nowhere a
            # buyer's agent could run it. The only path to it was the whole
            # phase walk, which crashes on a real project before it arrives.
            "brand-enumeration",
            "inventory-freeze",
            "availability-review",
            "category-profile-review",
            "narrowing-review",
            "finalist-research",
            "intake-review",
            "process-review",
        ),
        help="Optionally validate semantic readiness for one workflow gate",
    )
    args = parser.parse_args()

    try:
        if args.stdin_json == bool(args.path):
            raise ValueError("Provide exactly one of path or --stdin-json")
        manifest = load_manifest()
        source, files = load_connector_json() if args.stdin_json else load_folder(args.path)
        report = validate_files(
            source,
            files,
            args.profile,
            args.agent_mode,
            manifest,
            allow_legacy=args.allow_legacy,
        )
        # R17-5.3: a video list with nothing beside it to run. The buyer was
        # handed three lines with placeholder paths and had to find the script
        # inside the skill package; what he confirmed works is a file in his
        # own folder he double-clicks. `write_video_launcher.py` writes it, and
        # this is the line that notices when nobody ran it. Only on a real
        # folder: the connector path has no directory to look in.
        if args.path:
            report.setdefault("structure_warnings", [])
            folder = Path(args.path).expanduser()
            lists = sorted(
                item.name for item in folder.glob("*.txt")
                if "video-route" in item.name.lower()
            )
            launchers = [item.name for item in folder.glob("*.command")]
            if lists and not launchers:
                report["structure_warnings"] = sorted(
                    set(report["structure_warnings"])
                    | {"video-list-without-launcher:" + ",".join(lists)}
                )
                report["video_lists_without_launcher"] = lists
        if int(report.get("schema_version", 1)) >= 3:
            try:
                phase_report = validate_phase_contract(
                    files, args.profile, args.agent_mode, manifest
                )
            except Exception as error:  # noqa: BLE001 -- a crash is a finding
                # R8: one phase gate raising took the whole command with it, and
                # with it every *other* gate the operator asked for. The third
                # pilot's project has crashed here at `_narrowing.py:212` in
                # every version of this package, so no gate has ever been
                # runnable over it -- including the ones that would have said
                # its brand list was never built from the buyer's market.
                # The fault is not fixed here and is not hidden: it is named,
                # it invalidates the report, and `--gate` still answers.
                trace = traceback.extract_tb(error.__traceback__)
                where = (
                    f"{Path(trace[-1].filename).name}:{trace[-1].lineno}"
                    if trace else "unknown"
                )
                phase_report = {
                    "valid": False,
                    "issues": [f"phase-contract-crashed:{where}"],
                    "warnings": [],
                    "disclosures": [],
                    "details": {
                        "phase_contract_error": f"{error.__class__.__name__}: {error}",
                        "phase_contract_error_at": where,
                    },
                }
            report["phase_contract_valid"] = bool(phase_report["valid"])
            report["phase_issues"] = phase_report["issues"]
            report["phase_warnings"] = phase_report.get("warnings", [])
            report["phase_disclosures"] = phase_report.get("disclosures", [])
            report["phase_details"] = phase_report["details"]
            report["issues"] = sorted(
                set(report.get("issues", [])) | set(phase_report["issues"])
            )
            report["valid"] = bool(report["valid"]) and bool(phase_report["valid"])
        if args.gate:
            structure_valid = bool(report["valid"])
            if args.gate in {"intake-review", "brand-enumeration"}:
                gate_report = validate_phase_gate(
                    files, args.profile, args.agent_mode, args.gate
                )
            elif args.gate == "process-review":
                shortlists = content_for_document_id(files, "shortlist")
                prices = content_for_document_id(files, "prices")
                facts = content_for_document_id(files, "facts")
                briefs = content_for_document_id(files, "agent-brief")
                states = content_for_document_id(files, "state")
                inventories = content_for_document_id(files, "inventory")
                logs = content_for_document_id(files, "decision-log")
                preferences = content_for_document_id(files, "preferences")
                contracts = content_for_document_id(files, "decision-contract")
                price_sources = inventories if args.profile == "quick" else prices
                process_report = (
                    validate_process_review(
                        shortlists[0] if len(shortlists) == 1 else "",
                        price_sources[0],
                        facts[0] if len(facts) == 1 else "",
                        briefs[0] if len(briefs) == 1 else (states[0] if len(states) == 1 else ""),
                        logs[0] if len(logs) == 1 else "",
                        args.agent_mode,
                    )
                    if len(shortlists) == len(facts) == len(price_sources) == 1
                    else documents_unavailable({
                        "shortlist": shortlists, "facts": facts,
                        ("inventory" if args.profile == "quick" else "prices"): price_sources,
                    }) or {"valid": False, "issues": [], "details": {}}
                )
                # R12.  This branch ran the process review alone, while the
                # phase walk's own `process-review` also ran scoring readiness.
                # So every rule about what a score means -- sections C and D --
                # was reachable only through the walk, which crashes at
                # `_narrowing.py:212` on the third pilot's project. That is the
                # R8-1 shape exactly: implemented, dispatched, and offered
                # nowhere a buyer's agent could run it. The two now answer the
                # same question.
                scoring_report = validate_scoring_readiness(
                    preferences[0] if len(preferences) == 1 else "",
                    shortlists[0] if len(shortlists) == 1 else "",
                    logs[0] if len(logs) == 1 else "",
                    args.profile,
                    contracts[0] if len(contracts) == 1 else "",
                )
                gate_report = {
                    "valid": bool(process_report["valid"]) and bool(scoring_report["valid"]),
                    "issues": sorted(
                        set(process_report.get("issues", []))
                        | set(scoring_report.get("issues", []))
                    ),
                    "warnings": sorted(
                        set(process_report.get("warnings", []))
                        | set(scoring_report.get("warnings", []))
                    ),
                    "details": {
                        **process_report.get("details", {}),
                        "scoring_readiness": scoring_report["details"],
                    },
                }
            elif args.gate == "inventory-freeze":
                if int(report["schema_version"]) >= 4:
                    gate_report = validate_phase_gate(
                        files, args.profile, args.agent_mode, "inventory-freeze"
                    )
                else:
                    inventories = content_for_document_id(files, "inventory")
                    contracts = content_for_document_id(files, "decision-contract")
                    logs = content_for_document_id(files, "decision-log")
                    gate_report = (
                        validate_inventory_freeze(
                            inventories[0],
                            schema_version=int(report["schema_version"]),
                            decision_contract_content=contracts[0] if len(contracts) == 1 else "",
                            decision_log_content=logs[0] if len(logs) == 1 else "",
                        )
                        if len(inventories) == 1
                        else documents_unavailable({"inventory": inventories})
                    )
            elif args.gate == "availability-review":
                # Facts joins inventory and prices here because the claim and
                # the evidence for it live in different notes: the sentence
                # "not found in the channels checked" is written in the fact
                # row, and what was actually checked is this gate's own table.
                inventories = content_for_document_id(files, "inventory")
                prices = content_for_document_id(files, "prices")
                facts = content_for_document_id(files, "facts")
                # Not guarded by `documents_unavailable`: a `quick` project
                # keeps its availability rows in the inventory and ships neither
                # a prices nor a facts note, and refusing those would fail
                # projects that did nothing wrong. What the gate must not do is
                # go quiet, so the count of fact notes it actually read is in
                # the report beside the numbers derived from them.
                # R17-2.3: and the buyer's own notes, because the sentence
                # that decided the motorcycle run was in one of them. Which
                # notes those are is the manifest's answer, not a list kept
                # here: every document it declares for the `user` audience.
                buyer_notes = [
                    content
                    for document_id in sorted(
                        str(document["id"])
                        for document in manifest.get("documents", [])
                        if str(document.get("audience")) == "user"
                    )
                    for content in content_for_document_id(files, document_id)
                ]
                gate_report = validate_availability_review(
                    inventories + prices + facts, buyer_notes
                )
                if isinstance(gate_report, dict):
                    gate_report.setdefault("details", {})["fact_notes_read"] = len(facts)
                    gate_report["details"]["buyer_notes_read"] = len(buyer_notes)
            elif args.gate == "category-profile-review":
                contracts = content_for_document_id(files, "decision-contract")
                inventories = content_for_document_id(files, "inventory")
                facts = content_for_document_id(files, "facts")
                user_market = content_for_document_id(files, "user-market-overview")
                unavailable = documents_unavailable({
                    "decision-contract": contracts, "inventory": inventories,
                    "facts": facts, "user-market-overview": user_market,
                })
                gate_report = unavailable or validate_category_profile(
                    contracts[0], inventories[0], facts[0], user_market[0],
                    category_table_contents(files),
                )
            elif args.gate == "narrowing-review":
                decision_logs = content_for_document_id(files, "decision-log")
                unavailable = documents_unavailable({"decision-log": decision_logs})
                gate_report = unavailable or validate_narrowing_review(
                    files, decision_logs[0]
                )
            else:
                finalists = content_for_document_id(files, "finalists")
                user_finalists = content_for_document_id(files, "user-finalists")
                decision_logs = content_for_document_id(files, "decision-log")
                unavailable = documents_unavailable(
                    {"finalists": finalists, "user-finalists": user_finalists}
                )
                gate_report = unavailable or validate_finalist_research(
                    finalists[0], user_finalists[0], args.agent_mode,
                    decision_logs[0] if len(decision_logs) == 1 else "",
                )
            report.update(
                {
                    "structure_valid": structure_valid,
                    "gate_valid": bool(gate_report["valid"]),
                    "gate_provisional": bool(gate_report.get("provisional", False)),
                    "gate": args.gate,
                    "gate_issues": gate_report["issues"],
                    "gate_warnings": gate_report.get("warnings", []),
                    "gate_details": gate_report["details"],
                    "valid": structure_valid and bool(gate_report["valid"]),
                }
            )
            if args.gate == "inventory-freeze":
                # Printed at the top level, with the threshold and the constant
                # that holds it: a completeness ratio buried in gate details is a
                # ratio nobody reads, and a hidden threshold is how the 3000 mm
                # floor rule happened.
                report["brand_catalogue_completeness"] = gate_report.get(
                    "details", {}
                ).get("brand_catalogue_completeness", {})
                report["census_logs"] = gate_report.get("details", {}).get(
                    "census_logs", {}
                )
                report["objective_coverage_checks"] = gate_report.get(
                    "details", {}
                ).get("objective_coverage_checks", {})
            if args.gate == "inventory-freeze" and not report["legacy"]:
                report["model_coverage"] = f"evaluated-schema-{report['schema_version']}-gate"
            report["issues"] = sorted(
                set(report.get("issues", [])) | set(gate_report.get("issues", []))
            )
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(
            json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False, indent=2),
            file=sys.stderr,
        )
        return 2

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
