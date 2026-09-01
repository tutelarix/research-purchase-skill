#!/usr/bin/env python3
"""Synchronize one verified dispatch contract from canonical project decisions."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from _agent_brief_contract import (
        render_dispatch_contract,
        validate_agent_brief_contract,
    )
    from _project_files import load_project_markdown
except ModuleNotFoundError:
    from ._agent_brief_contract import (
        render_dispatch_contract,
        validate_agent_brief_contract,
    )
    from ._project_files import load_project_markdown


SECTION_MARKER = "<!-- research-purchase:section=dispatch-contract -->"
SECTION_PATTERN = re.compile(
    r"^<!-- research-purchase:section=dispatch-contract -->\n.*?"
    r"(?=^<!-- research-purchase:section=|\Z)",
    flags=re.MULTILINE | re.DOTALL,
)


def _one_name(files: dict[str, str], document_id: str) -> str:
    marker = f"research-purchase:id={document_id}"
    matches = [name for name, content in files.items() if marker in content]
    if len(matches) != 1:
        raise ValueError(
            f"Project must contain exactly one {document_id!r} note; found {len(matches)}"
        )
    return matches[0]


def _single_marker(content: str, pattern: str, label: str) -> str:
    matches = re.findall(pattern, content, flags=re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"State must declare exactly one {label}; found {len(matches)}")
    return matches[0].strip()


def target_document_id(profile: str) -> str:
    """Return the canonical compact or wider-profile dispatch document."""
    if profile == "quick":
        return "state"
    if profile in {"standard", "full"}:
        return "agent-brief"
    raise ValueError(f"Unsupported artifact profile: {profile!r}")


def upsert_dispatch_contract(content: str, rendered: str, target_id: str) -> str:
    """Replace exactly one generated block, or insert it at its stable anchor."""
    matches = list(SECTION_PATTERN.finditer(content))
    block = rendered.rstrip() + "\n\n"
    if len(matches) > 1:
        raise ValueError("Dispatch contract section is duplicated")
    if matches:
        match = matches[0]
        return content[: match.start()] + block + content[match.end() :]

    preferred_anchor = "<!-- research-purchase:dispatch-contract-anchor -->"
    if preferred_anchor in content:
        if content.count(preferred_anchor) != 1:
            raise ValueError("Dispatch contract insertion anchor is duplicated")
        return content.replace(preferred_anchor, block + preferred_anchor, 1)

    anchor_name = "next-action" if target_id == "state" else "route-handoff"
    anchor = f"<!-- research-purchase:section={anchor_name} -->"
    if content.count(anchor) != 1:
        raise ValueError(
            f"Managed {target_id!r} note must contain exactly one {anchor_name!r} anchor"
        )
    return content.replace(anchor, block + anchor, 1)


def synchronize(project: str) -> dict[str, object]:
    """Build, validate, and if needed write one deterministic dispatch block."""
    source, files = load_project_markdown(project)
    state_name = _one_name(files, "state")
    decision_name = _one_name(files, "decision-contract")
    state = files[state_name]
    decision = files[decision_name]
    profile = _single_marker(
        state, r"research-purchase:profile=([a-z]+)", "artifact profile"
    )
    agent_mode = _single_marker(
        state, r"research-purchase:agent-mode=([a-z-]+)", "agent mode"
    )
    target_id = target_document_id(profile)
    target_name = _one_name(files, target_id)
    rendered = render_dispatch_contract(decision, state, agent_mode, profile)
    updated = upsert_dispatch_contract(files[target_name], rendered, target_id)
    validation_state = updated if target_id == "state" else state
    validation = validate_agent_brief_contract(
        decision,
        validation_state,
        updated,
        agent_mode,
        profile,
    )
    if not validation["valid"]:
        raise ValueError(
            "Generated dispatch contract did not validate: "
            + "; ".join(validation["issues"])
        )

    changed = updated != files[target_name]
    if changed:
        (Path(source) / target_name).write_text(updated, encoding="utf-8")
    brief_id = validation["details"]["expected_contract"]["Brief ID"]
    return {
        "synced": True,
        "changed": changed,
        "profile": profile,
        "agent_mode": agent_mode,
        "target_document_id": target_id,
        "target_path": target_name,
        "brief_id": brief_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Synchronize a verified research-agent dispatch contract"
    )
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    try:
        result = synchronize(args.project)
    except (OSError, ValueError) as exc:
        print(json.dumps({"synced": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
