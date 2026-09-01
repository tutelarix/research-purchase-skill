#!/usr/bin/env python3
"""Reopen a closed phase so a decision-changing correction can be made legally.

`workflow.md` has always required that a completed phase be reopened when
evidence arrives that can change eligibility, a list, or the recommendation.
No command performed it, so the only way through was to hand-edit the managed
state note -- the one thing the state note itself forbids.  Since every closed
phase's digest is now checked, an unsanctioned edit no longer fades from the
report as the project advances; it stays red forever.  This is the missing
mechanism, not a new rule.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

try:
    from _coverage_rules import section_marker_pattern
    from _decision_provenance import validate_reopen_authority
    from _phase_contract import PHASES, PHASE_ORDER
    from _project_files import load_project_markdown
except ModuleNotFoundError:
    from ._coverage_rules import section_marker_pattern
    from ._decision_provenance import validate_reopen_authority
    from ._phase_contract import PHASES, PHASE_ORDER
    from ._project_files import load_project_markdown


DECISION_ID = re.compile(r"D-\d{3,}")
REOPEN_MARKER = "<!-- research-purchase:section=phase-reopen-log -->"
REOPEN_HEADER = "| Phase | Reopened | Decision ID | Document | Section | Entries | Digest | Reason |"


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _section_bounds(lines: list[str], marker: str) -> tuple[int, int] | None:
    pattern = section_marker_pattern(marker)
    starts = [i for i, line in enumerate(lines) if pattern.search(line)]
    if len(starts) != 1:
        return None
    end = next(
        (
            i
            for i in range(starts[0] + 1, len(lines))
            if "research-purchase:section=" in lines[i]
        ),
        len(lines),
    )
    return starts[0], end


def main() -> int:
    parser = argparse.ArgumentParser(description="Reopen one closed research phase")
    parser.add_argument("--path", required=True)
    parser.add_argument("--phase", required=True, choices=[item[0].split()[0] for item in PHASES])
    parser.add_argument("--reason", required=True, help="what new evidence forces the reopen")
    parser.add_argument(
        "--decision-id", required=True,
        help="the user decision that authorises reopening, as recorded in the decision log",
    )
    args = parser.parse_args()
    try:
        source, files = load_project_markdown(args.path)
        state_matches = [
            name for name, content in files.items()
            if "research-purchase:id=state" in content
        ]
        if len(state_matches) != 1:
            raise ValueError("Project must contain exactly one managed state note")
        if not args.reason.strip():
            raise ValueError("Reopening needs a reason recorded in the project")
        if not DECISION_ID.fullmatch(args.decision_id.strip()):
            raise ValueError("Reopening needs a user decision ID of the form D-###")
        decision_log = next(
            (c for c in files.values() if "research-purchase:id=decision-log" in c), ""
        )
        authority = validate_reopen_authority(
            decision_log, args.decision_id.strip(), args.phase
        )
        if not authority["valid"]:
            raise ValueError(
                f"Decision {args.decision_id.strip()} does not authorise reopening "
                f"{args.phase}: {', '.join(authority['issues'])}. The decision must name "
                "the phase and carry the buyer's own words; an agent cannot authorise "
                "reopening on its own"
            )

        index = next(i for i, item in enumerate(PHASES) if item[0].startswith(args.phase + " "))
        lines = files[state_matches[0]].splitlines()
        rows = {
            stage: next(
                (i for i, line in enumerate(lines) if line.startswith(f"| {stage} |")), None
            )
            for stage, _gate, _ids in PHASES
        }
        stage, gate, _ids = PHASES[index]
        if rows[stage] is None:
            raise ValueError(f"Checkpoint row missing: {stage}")
        if _cells(lines[rows[stage]])[1] != "closed":
            raise ValueError(f"Phase is not closed, so there is nothing to reopen: {stage}")

        reopened = [stage]
        lines[rows[stage]] = f"| {stage} | open | pending | {gate} | | none |"
        for later_stage, later_gate, _later_ids in PHASES[index + 1 :]:
            position = rows[later_stage]
            if position is None:
                continue
            if _cells(lines[position])[1] != "not-reached":
                reopened.append(later_stage)
            lines[position] = (
                f"| {later_stage} | not-reached | pending | {later_gate} | | none |"
            )

        dropped = {"history": 0, "seals": 0}
        retired: list[list[str]] = []
        for marker, key, width in (
            ("phase-artifact-history", "history", 3),
            ("phase-section-seals", "seals", 5),
        ):
            bounds = _section_bounds(lines, marker)
            if not bounds:
                continue
            start, end = bounds
            kept = []
            for position in range(start, end):
                line = lines[position]
                cells = _cells(line) if line.startswith("|") else []
                if (
                    len(cells) == width
                    and PHASE_ORDER.get(cells[0], -1) >= PHASE_ORDER[args.phase]
                ):
                    dropped[key] += 1
                    if key == "seals":
                        # Retired, not destroyed: without the old digest nothing
                        # can compare a reseal with what it replaced.
                        retired.append(cells)
                    continue
                kept.append(line)
            lines[start:end] = kept

        reason = args.reason.strip().replace("|", chr(92) + "|")
        stamp = date.today().isoformat()
        head = f"| {args.phase} | {stamp} | {args.decision_id.strip()} |"
        records = [
            f"{head} {cells[1]} | {cells[2]} | {cells[3]} | {cells[4]} | {reason} |"
            for cells in retired
        ] or [f"{head} — | — | — | — | {reason} |"]
        bounds = _section_bounds(lines, "phase-reopen-log")
        if not bounds:
            lines.extend([
                "", REOPEN_MARKER, "## Phase reopen log", "",
                "Written by `reopen_phase.py`. Reopening is a recorded act with a user"
                " decision behind it, not a silent edit of the checkpoint table.", "",
                REOPEN_HEADER, "|---|---|---|---|---|---|---:|---|",
            ])
            bounds = _section_bounds(lines, "phase-reopen-log")
        start, end = bounds
        insert_at = end
        while insert_at > start and not lines[insert_at - 1].startswith("|"):
            insert_at -= 1
        lines[insert_at:insert_at] = records

        (Path(source) / state_matches[0]).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(json.dumps({
            "reopened": True,
            "phase": stage,
            "phases_returned_to_not_reached": reopened[1:],
            "dropped_history_rows": dropped["history"],
            "retired_seal_rows": dropped["seals"],
            "decision_id": args.decision_id.strip(),
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, StopIteration, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
