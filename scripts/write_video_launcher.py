#!/usr/bin/env python3
"""Write the double-clickable launcher that runs the video route.

R17-5.3. The buyer's own words: "the command to run it was not very
convenient." What he was handed was three lines with placeholder paths and a
script living somewhere inside the skill package, which meant opening a
terminal, finding the package, and getting two paths right. What he confirmed
works is a file in his own project folder that he double-clicks in Finder --
and that file was assembled by hand, once, which is exactly the kind of step
that happens on the run somebody remembers to do it on.

So it is generated. This copies the fetch script into the project beside the
list, writes a `.command` next to it with both paths already filled in, and
marks both executable. The launcher checks its dependencies and says what to
install rather than printing a stack trace, because the person running it is
the buyer, not the agent.

The wording of the launcher is the buyer's, not this file's: `--labels` takes a
JSON object of the six strings it prints, exactly as the buyer table does.
"""

from __future__ import annotations

import argparse
import json
import shutil
import stat
import sys
from pathlib import Path

SCRIPT_NAME = "fetch_video_evidence.sh"

DEFAULT_TEXT = {
    "double_click": "Double-click in Finder and the script finds everything it needs.",
    "project_folder": "Project folder:",
    "missing_tool": "yt-dlp was not found. Install it with one of:",
    "impersonate_ok": "curl_cffi: present",
    "impersonate_missing": (
        "curl_cffi: MISSING - HTTP 429 errors are likely. Fix with:"
    ),
    "done": "Done. The files are in the folder named below.",
    "close": "Press any key to close this window.",
}

TEMPLATE = """#!/usr/bin/env bash
# {double_click}
cd "$(dirname "$0")" || exit 1

echo "{project_folder} $(pwd)"
echo

if ! command -v yt-dlp >/dev/null 2>&1; then
  echo "{missing_tool}"
  echo "    brew install yt-dlp"
  echo "    pipx install 'yt-dlp[default,curl-cffi]'"
  echo
  read -n 1 -s -r -p "{close}"
  exit 1
fi

echo "yt-dlp: $(yt-dlp --version)"
if yt-dlp --list-impersonate-targets 2>/dev/null \\
     | grep -iE '^(chrome|safari|edge|firefox)' | grep -qv 'unavailable'; then
  echo "{impersonate_ok}"
else
  echo "{impersonate_missing}"
  echo "    pipx install 'yt-dlp[default,curl-cffi]'"
fi
echo

bash {script} \\
     {list} \\
     {output}

echo
echo "{done}"
echo "  {output_plain}"
read -n 1 -s -r -p "{close}"
"""


def shell_quote(value: str) -> str:
    """One path as a shell word, safe for a name with spaces or an em dash."""
    return '"./' + shell_text(value) + '"'


def shell_text(value: str) -> str:
    """One name as it may appear inside a double-quoted shell string."""
    return value.replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('`', '\\`')


def numeric_prefix(name: str) -> str:
    """The `NN` a project's filenames are ordered by, or empty when there is none."""
    head = name.split(" ", 1)[0]
    return head if head.isdigit() else ""


def write_launcher(
    project: Path, list_name: str, output_name: str, launcher_name: str,
    text: dict[str, str], force: bool,
) -> list[Path]:
    """Copy the fetch script into the project and write the launcher beside it."""
    if not (project / list_name).is_file():
        raise ValueError(
            f"The video list {list_name!r} is not in {project.name!r}. Write the "
            "list first: the launcher exists to run one that is already there."
        )
    for name in (list_name, output_name, launcher_name):
        # `..` too, not only a separator: an audit passed `--output ".."` and
        # every caption file the buyer collected landed in the folder above his
        # project. A name is a name.
        if "/" in name or "\\" in name or name.strip() in {"", ".", ".."}:
            raise ValueError(f"{name!r} must be a name inside the project, not a path")
    script_source = Path(__file__).resolve().parent / SCRIPT_NAME
    prefix = numeric_prefix(launcher_name) or numeric_prefix(list_name)
    script_target = project / (f"{prefix} \u2014 {SCRIPT_NAME}" if prefix else SCRIPT_NAME)
    launcher = project / launcher_name
    # Both destinations checked before either is written. The first version
    # copied the script, then refused on the launcher, and left half a write in
    # the buyer's folder for him to find.
    if not force:
        for existing in (script_target, launcher):
            if existing.exists():
                raise ValueError(
                    f"{existing.name} exists; pass --force to replace it"
                )
    written: list[Path] = []
    shutil.copyfile(script_source, script_target)
    script_target.chmod(script_target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)
    written.append(script_target)

    body = TEMPLATE.format(
        script=shell_quote(script_target.name),
        list=shell_quote(list_name),
        output=shell_quote(output_name),
        output_plain=shell_text(output_name),
        **{key: shell_text(text[key]) for key in DEFAULT_TEXT},
    )
    launcher.write_text(body, encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)
    written.append(launcher)
    (project / output_name).mkdir(exist_ok=True)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write the double-clickable launcher for the video route"
    )
    parser.add_argument("--project", required=True, help="Project directory")
    parser.add_argument(
        "--list", required=True,
        help="The video list, a filename inside the project (not a path)",
    )
    parser.add_argument(
        "--output", default="85 — Video subtitles",
        help="Folder inside the project for the captured files",
    )
    parser.add_argument(
        "--name", default="85 — Collect video.command",
        help="Filename for the launcher; localize it for the buyer",
    )
    parser.add_argument(
        "--labels", help="JSON overriding the launcher's wording in the buyer's language"
    )
    parser.add_argument("--force", action="store_true", help="Replace existing files")
    args = parser.parse_args()
    try:
        text = dict(DEFAULT_TEXT)
        if args.labels:
            supplied = json.loads(Path(args.labels).expanduser().read_text(encoding="utf-8"))
            if not isinstance(supplied, dict):
                raise ValueError("Label input must be a JSON object")
            unknown = sorted(set(supplied) - set(DEFAULT_TEXT))
            if unknown:
                raise ValueError(
                    "Unknown launcher label(s): " + ", ".join(unknown)
                    + ". Known: " + ", ".join(sorted(DEFAULT_TEXT))
                )
            text.update({key: str(value) for key, value in supplied.items()})
        else:
            print(
                "no --labels given, so the launcher prints in English; the buyer "
                "reads this file, so translate it unless English is his language",
                file=sys.stderr,
            )
        written = write_launcher(
            Path(args.project).expanduser().resolve(),
            args.list, args.output, args.name, text, bool(args.force),
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(
        {"written": [str(path) for path in written]}, ensure_ascii=False, indent=2
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
