#!/usr/bin/env python3
"""Create a proportional purchase-research project from canonical templates."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

try:
    from _project_manifest import (
        ALL_AGENT_MODES,
        ALL_PROFILES,
        TEMPLATE_DIRECTORY,
        document_output_path,
        load_manifest,
        select_documents,
    )
except ModuleNotFoundError:  # Support `python -m scripts.init_project`.
    from ._project_manifest import (
        ALL_AGENT_MODES,
        ALL_PROFILES,
        TEMPLATE_DIRECTORY,
        document_output_path,
        load_manifest,
        select_documents,
    )


DOCUMENT_STATE_PATTERN = re.compile(r"<!--\s*research-purchase:id=state\s*-->")
PROFILE_MARKER_PATTERN = re.compile(
    r"<!--\s*research-purchase:profile=([a-z]+)\s*-->"
)
AGENT_MODE_MARKER_PATTERN = re.compile(
    r"<!--\s*research-purchase:agent-mode=([a-z-]+)\s*-->"
)
USER_LANGUAGE_MARKER_PATTERN = re.compile(
    r"<!--\s*research-purchase:user-language=([A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*)\s*-->"
)
USER_LANGUAGE_PATTERN = re.compile(r"^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$")


def add_created_artifact_baselines(
    target: Path, documents: list[dict[str, object]], created: list[str]
) -> None:
    state_document = next(item for item in documents if item.get("id") == "state")
    state_path = target / document_output_path(state_document)
    if not state_path.exists():
        return
    created_set = set(created)
    rows: list[str] = []
    for document in documents:
        if document.get("id") == "state":
            continue
        relative = document_output_path(document)
        if relative not in created_set:
            continue
        content = (target / relative).read_text(encoding="utf-8")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
        rows.append(f"| {document['id']} | sha256:{digest} |")
    if not rows:
        return
    content = state_path.read_text(encoding="utf-8")
    header = "| Document ID | Initial digest |\n|---|---|"
    if header not in content:
        raise ValueError("Managed state note is missing artifact-baselines table")
    state_path.write_text(
        content.replace(header, header + "\n" + "\n".join(rows), 1), encoding="utf-8"
    )


def prepare_state_marker_update(
    target: Path, profile: str, agent_mode: str, user_language: str
) -> tuple[Path, str] | None:
    if not target.exists():
        return None
    state_files: list[tuple[Path, str]] = []
    for candidate in target.rglob("*.md"):
        if not candidate.resolve().is_file():
            continue
        content = candidate.read_text(encoding="utf-8")
        if DOCUMENT_STATE_PATTERN.search(content):
            state_files.append((candidate, content))
    if not state_files:
        return None
    if len(state_files) != 1:
        raise ValueError(
            "Merge requires exactly one managed state note before any files are changed"
        )
    state_path, content = state_files[0]
    if len(PROFILE_MARKER_PATTERN.findall(content)) != 1:
        raise ValueError(
            "Merge requires exactly one artifact-profile marker in the managed state note"
        )
    if len(AGENT_MODE_MARKER_PATTERN.findall(content)) != 1:
        raise ValueError(
            "Merge requires exactly one agent-mode marker in the managed state note"
        )
    updated = PROFILE_MARKER_PATTERN.sub(
        f"<!-- research-purchase:profile={profile} -->", content, count=1
    )
    updated = AGENT_MODE_MARKER_PATTERN.sub(
        f"<!-- research-purchase:agent-mode={agent_mode} -->", updated, count=1
    )
    language_matches = USER_LANGUAGE_MARKER_PATTERN.findall(updated)
    if len(language_matches) != 1:
        raise ValueError(
            "Merge requires exactly one user-language marker in the managed state note"
        )
    if language_matches[0].lower() != user_language.lower():
        raise ValueError(
            "Merge user language differs from the existing managed project language"
        )
    return state_path, updated


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create the English canonical agent workspace in an explicitly selected "
            "folder. Buyer-facing notes use the user's project language and are added by "
            "the applicable workflow phase. Existing files are never overwritten."
        )
    )
    parser.add_argument("--path", required=True, help="Target project directory")
    parser.add_argument("--name", help="Project name; defaults to target folder name")
    parser.add_argument("--category", default="", help="Product category")
    parser.add_argument(
        "--user-language",
        required=True,
        help="BCP-47-style language tag for buyer-facing notes, for example uk or de-AT",
    )
    parser.add_argument(
        "--profile",
        choices=ALL_PROFILES,
        required=True,
        help=(
            "Artifact profile: quick creates 13 notes; standard/full create up to "
            "21/27 in sequential mode and 20/24 in single-pass mode"
        ),
    )
    parser.add_argument(
        "--agent-mode",
        choices=ALL_AGENT_MODES,
        required=True,
        help="Agent mode used to include only applicable route artifacts",
    )
    parser.add_argument(
        "--schema-version",
        choices=("3", "4"),
        default="4",
        help="Project contract version. New projects use schema 4; schema 3 is for regression fixtures and explicit legacy work.",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        help="Allow a non-empty target and add only missing profile files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show which files would be created without writing anything",
    )
    return parser.parse_args()


def validate_target(target: Path) -> Path:
    resolved = target.expanduser().resolve()
    broad_targets = {Path(resolved.anchor), Path.home().resolve()}
    if resolved in broad_targets:
        raise ValueError("Refusing to use a filesystem root or the home directory as a project")
    if resolved.exists() and not resolved.is_dir():
        raise ValueError(f"Target exists and is not a directory: {resolved}")
    return resolved


def main() -> int:
    args = parse_args()
    try:
        target = validate_target(Path(args.path))
        if not USER_LANGUAGE_PATTERN.fullmatch(args.user_language):
            raise ValueError("--user-language must be a non-empty BCP-47-style tag")
        manifest = load_manifest()
        documents = select_documents(manifest, args.profile, args.agent_mode)
        write_documents = [
            document for document in documents if document.get("audience") == "agent"
        ]
        deferred_user_documents = [
            document for document in documents if document.get("audience") == "user"
        ]
        for document in write_documents:
            template = TEMPLATE_DIRECTORY / str(document["template"])
            if not template.is_file():
                raise ValueError(f"Template listed in manifest is missing: {template}")
        state_update = (
            prepare_state_marker_update(
                target, args.profile, args.agent_mode, args.user_language
            )
            if args.merge
            else None
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    if target.exists() and any(target.iterdir()) and not args.merge and not args.dry_run:
        print(
            json.dumps(
                {
                    "error": (
                        "Target directory is not empty. Re-run with --merge to create only "
                        "missing files."
                    )
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    replacements = {
        "{{PROJECT_NAME}}": args.name or target.name,
        "{{PRODUCT_CATEGORY}}": args.category or "Not defined",
        "{{CREATED_DATE}}": date.today().isoformat(),
        "{{ARTIFACT_PROFILE}}": args.profile,
        "{{AGENT_MODE}}": args.agent_mode,
        "{{USER_LANGUAGE}}": args.user_language,
        "{{SCHEMA_VERSION}}": args.schema_version,
    }

    planned: list[str] = []
    created: list[str] = []
    skipped: list[str] = []
    updated_markers: list[str] = []
    if state_update is not None:
        state_path, updated_state = state_update
        updated_markers.append(state_path.name)
        if not args.dry_run:
            state_path.write_text(updated_state, encoding="utf-8")
    for document in write_documents:
        name = str(document["template"])
        relative_destination = document_output_path(document)
        template = TEMPLATE_DIRECTORY / name
        destination = target / relative_destination
        if destination.exists():
            skipped.append(relative_destination)
            continue
        planned.append(relative_destination)
        if args.dry_run:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = template.read_text(encoding="utf-8")
        for marker, value in replacements.items():
            content = content.replace(marker, value)
        destination.write_text(content, encoding="utf-8")
        created.append(relative_destination)

    if not args.dry_run:
        add_created_artifact_baselines(target, write_documents, created)

    print(
        json.dumps(
            {
                "project_path": str(target),
                "artifact_profile": args.profile,
                "agent_mode": args.agent_mode,
                "canonical_template_language": "English",
                "user_language": args.user_language,
                "user_views_require_localization": args.user_language.lower() != "en",
                "expected_document_ids": [item["id"] for item in documents],
                "deferred_user_document_ids": [item["id"] for item in deferred_user_documents],
                "dry_run": args.dry_run,
                "would_create": planned,
                "created": created,
                "skipped_existing": skipped,
                "updated_markers": updated_markers,
                "overwritten": [],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
