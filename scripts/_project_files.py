"""Safe shared loading rules for purchase-project Markdown files."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath


WINDOWS_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")
MARKDOWN_SUFFIX = ".md"
VIEW_SUFFIX = ".html"
PROJECT_SUFFIXES = (MARKDOWN_SUFFIX, VIEW_SUFFIX)


def _load_by_suffix(path: str, suffixes: tuple[str, ...]) -> tuple[str, dict[str, str]]:
    """Return recursively loaded project text keyed by project-relative POSIX path."""
    target = Path(path).expanduser().resolve()
    if not target.is_dir():
        raise ValueError(f"Not a directory: {target}")
    files: dict[str, str] = {}
    for suffix in suffixes:
        label = "Markdown" if suffix == MARKDOWN_SUFFIX else "View"
        for item in sorted(target.rglob(f"*{suffix}")):
            resolved = item.resolve()
            try:
                resolved.relative_to(target)
            except ValueError as exc:
                raise ValueError(f"{label} symlink leaves the project: {item}") from exc
            if not resolved.is_file():
                continue
            relative_name = item.relative_to(target).as_posix()
            files[relative_name] = resolved.read_text(encoding="utf-8")
    return str(target), dict(sorted(files.items()))


def load_project_markdown(path: str) -> tuple[str, dict[str, str]]:
    """Return recursively loaded Markdown keyed by project-relative POSIX path."""
    return _load_by_suffix(path, (MARKDOWN_SUFFIX,))


def load_project_files(path: str) -> tuple[str, dict[str, str]]:
    """Return Markdown notes plus generated HTML buyer views for one project.

    Managed notes stay Markdown. A generated buyer view is HTML, carries no
    document ID, and is read only by the checks that compare it with canonical
    evidence, so it never enters managed-note bookkeeping.
    """
    return _load_by_suffix(path, PROJECT_SUFFIXES)


def is_generated_view(name: str) -> bool:
    """Return whether one project-relative name is a generated HTML view."""
    return name.lower().endswith(VIEW_SUFFIX)


def normalize_connector_markdown_name(raw_name: object) -> str:
    """Normalize one connector key while rejecting non-portable project paths."""
    name = str(raw_name)
    if "\\" in name or WINDOWS_DRIVE_PATTERN.match(name):
        raise ValueError(f"Connector filename must stay inside the project: {name!r}")
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.name:
        raise ValueError(f"Connector filename must stay inside the project: {name!r}")
    return relative.as_posix()
