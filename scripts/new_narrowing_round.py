#!/usr/bin/env python3
"""Create the next append-only buyer-facing narrowing round."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from _project_files import load_project_markdown
    from _narrowing import round_digest
except ModuleNotFoundError:
    from ._project_files import load_project_markdown
    from ._narrowing import round_digest


ID_RE = re.compile(r"research-purchase:id=user-narrowing-r(\d{2})")
ROUND_RE = re.compile(r"research-purchase:round=r(\d{2})")
PROFILE_RE = re.compile(r"research-purchase:profile=([a-z]+)")
LANG_RE = re.compile(r"research-purchase:user-language=([A-Za-z0-9-]+)")


def render_round(template: str, number: int, project_name: str) -> str:
    return (
        template.replace("user-narrowing-r01", f"user-narrowing-r{number:02d}")
        .replace("round 1", f"round {number}")
        .replace("round=r01", f"round=r{number:02d}")
        .replace("{{PROJECT_NAME}}", project_name)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the next narrowing round")
    parser.add_argument("--path", required=True)
    parser.add_argument("--user-language")
    parser.add_argument("--digest-only", action="store_true")
    parser.add_argument("--round", type=int)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        project = Path(args.path).resolve()
        _, files = load_project_markdown(project)
        if args.digest_only:
            if args.round is None:
                raise ValueError("--digest-only requires --round")
            matches = [content for content in files.values() if f"round=r{args.round:02d}" in content]
            if len(matches) != 1:
                raise ValueError("Requested narrowing round is missing or ambiguous")
            print(round_digest(matches[0], args.round))
            return 0
        if not args.user_language:
            raise ValueError("--user-language is required when creating a round")
        state = next(
            content for content in files.values()
            if "research-purchase:id=state" in content
        )
        profile_match = PROFILE_RE.search(state)
        language_match = LANG_RE.search(state)
        if not profile_match or not language_match:
            raise ValueError("Project state lacks profile or user-language marker")
        if language_match.group(1) != args.user_language:
            raise ValueError("--user-language does not match the approved project language")
        profile = profile_match.group(1)
        rounds: set[int] = set()
        quick_path: Path | None = None
        for relative, content in files.items():
            match = ID_RE.search(content)
            if not match:
                continue
            quick_path = project / relative if int(match.group(1)) == 1 else quick_path
            markers = ROUND_RE.findall(content)
            rounds.update(int(item) for item in (markers or [match.group(1)]))
        if not rounds or sorted(rounds) != list(range(1, max(rounds) + 1)):
            raise ValueError("Existing narrowing rounds are missing or non-contiguous")
        number = max(rounds) + 1
        if number > 9:
            raise ValueError("All nine narrowing round slots are already used")
        template_path = Path(__file__).resolve().parent.parent / "assets/project-templates/user/30 — Narrowing round.md"
        rendered = render_round(template_path.read_text(encoding="utf-8"), number, project.name)
        if profile == "quick":
            if quick_path is None:
                raise ValueError("Quick project lacks its first narrowing note")
            destination = quick_path
            round_marker = f"<!-- research-purchase:round=r{number:02d} -->"
            block = "\n\n" + rendered[rendered.index(round_marker):].strip() + "\n"
            action = "append"
        else:
            destination = project / f"{29 + number:02d} — Narrowing round {number}.md"
            if destination.exists():
                raise ValueError(f"Destination already exists: {destination.name}")
            block = rendered
            action = "create"
        report = {"round": number, "action": action, "path": destination.name}
        if not args.dry_run:
            if action == "append":
                destination.write_text(destination.read_text(encoding="utf-8") + block, encoding="utf-8")
            else:
                destination.write_text(block, encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, StopIteration) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
