"""Shared manifest rules for project initialization and validation."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any


SKILL_DIRECTORY = Path(__file__).resolve().parent.parent
TEMPLATE_DIRECTORY = SKILL_DIRECTORY / "assets" / "project-templates"
MANIFEST_PATH = TEMPLATE_DIRECTORY / "manifest.json"
ALL_AGENT_MODES = ("true-independent", "sequential-rederivation", "single-pass")
ALL_PROFILES = ("quick", "standard", "full")


def document_output_path(document: dict[str, Any]) -> str:
    """Return a safe project-relative POSIX destination for one template."""
    template_name = Path(str(document.get("template", ""))).name
    if not template_name:
        raise ValueError("Template manifest document has an empty template name")
    raw_directory = str(document.get("output_path", "")).strip()
    directory = PurePosixPath(raw_directory) if raw_directory else PurePosixPath()
    if directory.is_absolute() or ".." in directory.parts:
        raise ValueError(
            f"Template manifest output_path must stay inside the project: {raw_directory!r}"
        )
    if any(part in {"", "."} for part in directory.parts):
        raise ValueError(f"Template manifest output_path is invalid: {raw_directory!r}")
    return (directory / template_name).as_posix()


def load_manifest() -> dict[str, Any]:
    with MANIFEST_PATH.open(encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest.get("documents"), list):
        raise ValueError("Template manifest must contain a documents list")
    for document in manifest["documents"]:
        if not isinstance(document, dict):
            raise ValueError("Every template manifest document must be an object")
        document_id = str(document.get("id", "")).strip()
        audience = str(document.get("audience", "")).strip()
        if audience not in {"agent", "user"}:
            raise ValueError(
                f"Template manifest document {document_id!r} must declare audience "
                "as 'agent' or 'user'"
            )
        document_output_path(document)
    existing_ids = {str(item["id"]) for item in manifest["documents"]}
    for number in range(2, 10):
        document_id = f"user-narrowing-r{number:02d}"
        if document_id in existing_ids:
            continue
        manifest["documents"].append(
            {
                "id": document_id,
                "template": f"user/{29 + number:02d} — Narrowing round.md",
                "output_path": "",
                "audience": "user",
                "view_sources": ["inventory", "preferences", "shortlist", "decision-log"],
                "profiles": ["standard", "full"],
                "optional": True,
            }
        )
    return manifest


def document_matches_profile(document: dict[str, Any], profile: str) -> bool:
    return profile in document.get("profiles", [])


def document_matches_agent_mode(document: dict[str, Any], agent_mode: str) -> bool:
    return agent_mode in document.get("agent_modes", ALL_AGENT_MODES)


def document_applies(document: dict[str, Any], profile: str, agent_mode: str) -> bool:
    return document_matches_profile(document, profile) and document_matches_agent_mode(
        document, agent_mode
    )


def select_documents(
    manifest: dict[str, Any], profile: str, agent_mode: str
) -> list[dict[str, Any]]:
    selected = [
        document
        for document in manifest["documents"]
        if document_applies(document, profile, agent_mode)
        and not bool(document.get("optional", False))
    ]
    if not selected:
        raise ValueError(f"No templates are assigned to profile {profile!r}")
    return selected
