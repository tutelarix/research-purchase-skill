#!/usr/bin/env python3
"""List what a finished project no longer needs, and delete it only when told to.

F2. The last step of the skill is to clear away what was temporary -- intermediate
page builds, draft tables, run logs, scratch scripts, duplicates -- so that what
survives is what has value in a year. The order matters more than the sweeping:
**the list is shown to the buyer before anything is removed**, because the agent
is not the one who has to live with the folder afterwards.

So this script defaults to listing. Deleting takes `--confirm D-###`: an explicit
decision that names itself, exactly like every other irreversible act in this
package. There is no flag that deletes without one.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from _project_files import is_generated_view
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    from ._project_files import is_generated_view


DECISION_ID = re.compile(r"D-\d{3,}")
DOCUMENT_ID = re.compile(r"research-purchase:id=([a-z0-9-]+)")
WIKI_LINK = re.compile(r"\[\[([^\]|#]+)")

#: Files that are nobody's record: the operating system's, the shell's, or a
#: tool's own scratch. Named rather than pattern-guessed, because a rule that
#: sweeps by extension eventually sweeps something the buyer wanted.
NOISE_NAMES = {".DS_Store", "Thumbs.db", ".localized"}
NOISE_SUFFIXES = (".log", ".tmp", ".bak", ".orig", ".swp")
#: A folder whose whole purpose was to hold the previous attempt.
SCRATCH_DIRS = {"_old", "_tmp", "__pycache__", ".ipynb_checkpoints"}


DECISION_HEADING = re.compile(r"^###\s+(D-\d{3,})\b", re.MULTILINE)


def recorded_decisions(project: Path) -> set[str]:
    """Every decision the buyer's own log actually records."""
    found: set[str] = set()
    for path in sorted(project.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if "research-purchase:id=decision-log" in text:
            found.update(DECISION_HEADING.findall(text))
    return found


def classify(project: Path) -> list[dict[str, str]]:
    """Every file under the project, with a verdict and the reason for it."""
    notes: dict[str, Path] = {}
    linked: set[str] = set()
    for path in sorted(project.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        match = DOCUMENT_ID.search(text)
        if match:
            notes[match.group(1)] = path
        for target in WIKI_LINK.findall(text):
            leaf = target.strip().split("/")[-1]
            linked.add(leaf)
            linked.add(leaf if leaf.lower().endswith(".html") else leaf + ".html")

    findings: list[dict[str, str]] = []
    for path in sorted(project.rglob("*")):
        if path.is_dir():
            continue
        relative = path.relative_to(project).as_posix()
        parts = set(path.relative_to(project).parts[:-1])
        name = path.name
        # R15-F10. A managed note is a canonical record and a census does not
        # come back. Where it is filed does not change what it is, so this is
        # asked FIRST -- before the scratch-folder rule that used to sweep it.
        # The promise was that anything the tool cannot place goes to the buyer;
        # a note it can place perfectly well, and deleting it was the one thing
        # it must never do.
        if name.lower().endswith(".md") and DOCUMENT_ID.search(
            path.read_text(encoding="utf-8", errors="replace")
        ):
            verdict, reason = "stays", "a managed note carrying a document ID"
            if parts & SCRATCH_DIRS:
                verdict = "review"
                reason = (
                    "a managed note carrying a document ID, filed under a scratch "
                    "folder; the buyer decides, and it is never swept"
                )
        elif name in NOISE_NAMES:
            verdict, reason = "delete", "operating-system scratch file, no record of anything"
        elif parts & SCRATCH_DIRS:
            verdict, reason = "delete", f"inside a scratch folder ({', '.join(sorted(parts & SCRATCH_DIRS))})"
        elif name.lower().endswith(NOISE_SUFFIXES):
            verdict, reason = "delete", "a run log or an editor's leftover, not a finding"
        elif name.lower().endswith(".md"):
            verdict, reason = "review", "markdown carrying no document ID; the buyer decides"
        elif is_generated_view(relative) or name.lower().endswith(".html"):
            if name in linked:
                verdict, reason = "stays", "a generated page a note links to"
            else:
                # A superseded build is the commonest kind: the same table
                # rebuilt under a new name while the old one stayed behind, and
                # nothing said which was current.
                verdict, reason = "review", "a generated page no note links to; likely a superseded build"
        else:
            verdict, reason = "review", "not a note and not a linked page; the buyer decides"
        findings.append(
            {
                "path": relative,
                "verdict": verdict,
                "reason": reason,
                "bytes": str(path.stat().st_size),
            }
        )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--project", required=True, help="Project directory")
    parser.add_argument(
        "--confirm",
        help="The buyer's decision ID authorising deletion of everything listed as delete",
    )
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    args = parser.parse_args()
    try:
        project = Path(args.project).expanduser().resolve()
        if not project.is_dir():
            raise ValueError("--project must be a directory")
        findings = classify(project)
        removable = [item for item in findings if item["verdict"] == "delete"]
        report = {
            "project": str(project),
            "files": findings,
            "counts": {
                verdict: len([i for i in findings if i["verdict"] == verdict])
                for verdict in ("stays", "review", "delete")
            },
            "bytes_removable": sum(int(item["bytes"]) for item in removable),
            "deleted": [],
        }
        if args.confirm:
            # R15-F9. The shape of an identifier is not the existence of a
            # decision: `--confirm D-000` deleted files although no such decision
            # was recorded anywhere. The promise is that the buyer agreed, and
            # the only evidence of that is his decision log.
            if not DECISION_ID.fullmatch(args.confirm):
                raise ValueError("--confirm takes a decision ID of the form D-###")
            recorded = recorded_decisions(project)
            if not recorded:
                raise ValueError(
                    "this project has no decision log to confirm against, so no "
                    "deletion can be authorised here"
                )
            if args.confirm not in recorded:
                raise ValueError(
                    f"{args.confirm} is not a decision recorded in this project's "
                    "decision log; deletion needs the buyer's own decision, not an "
                    "identifier of the right shape"
                )
            for item in removable:
                (project / item["path"]).unlink()
                report["deleted"].append(item["path"])
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            for verdict in ("delete", "review", "stays"):
                rows = [item for item in findings if item["verdict"] == verdict]
                if not rows:
                    continue
                print(f"\n{verdict} ({len(rows)}):")
                for item in rows:
                    print(f"  {item['path']}  — {item['reason']}")
            if not args.confirm and removable:
                print(
                    f"\nNothing was deleted. {len(removable)} files "
                    f"({report['bytes_removable']} bytes) are listed above as removable; "
                    "show this list to the buyer and re-run with --confirm D-### once he "
                    "has agreed."
                )
        return 0
    except Exception as error:  # noqa: BLE001 -- CLI boundary
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
