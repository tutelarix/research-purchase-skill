#!/usr/bin/env python3
"""Materialize one deferred buyer-facing note at an explicitly chosen filename."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePath

try:
    from _project_manifest import TEMPLATE_DIRECTORY, load_manifest
    from _project_files import load_project_markdown
except ModuleNotFoundError:
    from ._project_manifest import TEMPLATE_DIRECTORY, load_manifest
    from ._project_files import load_project_markdown


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--document", required=True)
    parser.add_argument("--filename", required=True)
    args = parser.parse_args()
    try:
        project = Path(args.project).expanduser().resolve()
        filename = PurePath(args.filename)
        if filename.name != args.filename or not re.fullmatch(r"\d+\s+—\s+.+\.md", args.filename):
            raise ValueError("--filename must be one numbered Markdown filename without folders")
        _, files = load_project_markdown(str(project))
        marker = f"research-purchase:id={args.document}"
        if any(marker in content for content in files.values()):
            raise ValueError("The requested buyer note already exists")
        manifest = load_manifest()
        document = next(
            (item for item in manifest.get("documents", []) if item.get("id") == args.document),
            None,
        )
        if not document or document.get("audience") != "user":
            raise ValueError("--document must name a buyer-facing manifest document")
        state = next((content for content in files.values() if "research-purchase:id=state" in content), "")
        language_match = re.search(r"research-purchase:user-language=([^\s]+)", state)
        language = language_match.group(1) if language_match else ""
        template = (TEMPLATE_DIRECTORY / str(document["template"])).read_text(encoding="utf-8")
        project_name = project.name
        content = template.replace("{{PROJECT_NAME}}", project_name)
        destination = project / args.filename
        if destination.exists():
            raise ValueError("Destination already exists")
        destination.write_text(content, encoding="utf-8")
        print(json.dumps({"created": str(destination), "document_id": args.document, "user_language": language}, ensure_ascii=False))
        return 0
    except (OSError, StopIteration, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
