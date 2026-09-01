#!/usr/bin/env python3
"""Close one canonical phase only after its current semantic gate passes."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

try:
    from _decision_provenance import validate_reopen_disclosure
    from _phase_contract import (
        APPEND_ONLY_SEALS, PHASES, one, phase_artifact_digest, section_entries,
        phase_closure_status, section_prefix_digest, validate_phase_artifacts,
        validate_phase_gate,
    )
    from _project_files import load_project_files
    from _project_manifest import load_manifest
except ModuleNotFoundError:
    from ._decision_provenance import validate_reopen_disclosure
    from ._phase_contract import (
        APPEND_ONLY_SEALS, PHASES, one, phase_artifact_digest, section_entries,
        phase_closure_status, section_prefix_digest, validate_phase_artifacts,
        validate_phase_gate,
    )
    from ._project_files import load_project_files
    from ._project_manifest import load_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Close one validated research phase")
    parser.add_argument("--path", required=True)
    parser.add_argument("--phase", required=True, choices=[item[0].split()[0] for item in PHASES])
    parser.add_argument("--profile", required=True, choices=("quick", "standard", "full"))
    parser.add_argument(
        "--agent-mode", required=True,
        choices=("true-independent", "sequential-rederivation", "single-pass"),
    )
    args = parser.parse_args()
    try:
        source, files = load_project_files(args.path)
        state_matches = [
            name for name, content in files.items()
            if "research-purchase:id=state" in content
        ]
        if len(state_matches) != 1:
            raise ValueError("Project must contain exactly one managed state note")
        index = next(i for i, item in enumerate(PHASES) if item[0].startswith(args.phase + " "))
        stage, gate, artifact_ids = PHASES[index]
        # B9: a phase closes in its place in the order or not at all.  This
        # command checked only the phase's own gate, so E2 could be closed while
        # E0 was still open -- the whole-project validator noticed afterwards,
        # which is late for a rule whose point is that the questions come first.
        closures = phase_closure_status(one(files, "state"))
        unclosed = [
            earlier for earlier, _gate, _ids in PHASES[:index]
            if closures.get(earlier, "open") != "closed"
        ]
        if closures and unclosed:
            print(
                json.dumps(
                    {
                        "closed": False, "phase": stage,
                        "reason": "earlier-phase-not-closed",
                        "earlier_phases_open": unclosed,
                    },
                    ensure_ascii=False, indent=2,
                )
            )
            return 1
        gate_result = validate_phase_gate(files, args.profile, args.agent_mode, gate)
        artifact_result = validate_phase_artifacts(files, load_manifest(), stage)
        disclosure = validate_reopen_disclosure(
            one(files, "state"), one(files, "user-state"), one(files, "decision-log")
        )
        if (
            not gate_result.get("valid")
            or not artifact_result.get("valid")
            or not disclosure.get("valid")
        ):
            print(json.dumps({"closed": False, "phase": stage, "gate": gate, "gate_result": gate_result, "artifact_result": artifact_result, "reopen_disclosure": disclosure}, ensure_ascii=False, indent=2))
            return 1
        state_name = state_matches[0]
        state_content = files[state_name]
        lines = state_content.splitlines()
        phase_rows = [i for i, line in enumerate(lines) if line.startswith(f"| {stage} |")]
        if len(phase_rows) != 1:
            raise ValueError(f"Checkpoint row missing or ambiguous: {stage}")
        row_index = phase_rows[0]
        cells = [cell.strip() for cell in lines[row_index].strip().strip("|").split("|")]
        if len(cells) != 6 or cells[1] != "open":
            raise ValueError(f"Phase must be the single open checkpoint before closure: {stage}")
        for earlier_stage, _, _ in PHASES[:index]:
            earlier = [line for line in lines if line.startswith(f"| {earlier_stage} |")]
            if len(earlier) != 1:
                raise ValueError(f"Earlier checkpoint row missing or ambiguous: {earlier_stage}")
            earlier_cells = [cell.strip() for cell in earlier[0].strip().strip("|").split("|")]
            if len(earlier_cells) != 6 or earlier_cells[1] != "closed":
                raise ValueError("Every earlier phase must be closed first")
        history_marker = "<!-- research-purchase:section=phase-artifact-history -->"
        history_markers = [i for i, line in enumerate(lines) if history_marker in line]
        if len(history_markers) != 1:
            raise ValueError("Managed state note is missing phase-artifact-history")
        table_start = next(
            i for i in range(history_markers[0] + 1, len(lines))
            if lines[i].startswith("|")
        )
        insert_at = table_start + 2
        while insert_at < len(lines) and lines[insert_at].startswith("|"):
            insert_at += 1
        history_rows = [
            f"| {stage.split()[0]} | {document_id} | {artifact_digest} |"
            for document_id, artifact_digest
            in artifact_result["details"]["current_digests"].items()
        ]
        lines[insert_at:insert_at] = history_rows
        seal_rows = []
        for document_id, markers in APPEND_ONLY_SEALS.get(stage.split()[0], {}).items():
            document = one(files, document_id)
            if not document:
                continue
            for marker in markers:
                entries = len(section_entries(document, marker))
                seal_rows.append(
                    f"| {stage.split()[0]} | {document_id} | {marker} | {entries} | "
                    f"{section_prefix_digest(document, marker, entries)} |"
                )
        seal_marker = "<!-- research-purchase:section=phase-section-seals -->"
        seal_markers = [i for i, line in enumerate(lines) if seal_marker in line]
        if seal_rows and not seal_markers:
            # A project created before section seals existed has nowhere to put
            # them.  Without this the project would carry an unclearable
            # warning for the rest of its life, which teaches people to ignore
            # warnings.  Only the empty table is added; no data is invented.
            lines.extend([
                "", seal_marker, "## Phase section seals", "",
                "Written by `close_phase.py`. The seal covers the entries that"
                " existed when the phase closed; later appends are legal.", "",
                "| Phase | Document ID | Section | Entries | Digest |",
                "|---|---|---|---|---|",
            ])
            seal_markers = [i for i, line in enumerate(lines) if seal_marker in line]
        if seal_rows and len(seal_markers) == 1:
            seal_start = next(
                i for i in range(seal_markers[0] + 1, len(lines)) if lines[i].startswith("|")
            )
            seal_at = seal_start + 2
            while seal_at < len(lines) and lines[seal_at].startswith("|"):
                seal_at += 1
            lines[seal_at:seal_at] = seal_rows
        # The digest must see the seal rows this closure just wrote, or a phase
        # cannot sign its own seals.  `files` was loaded before any of the edits
        # above, so rebuild the state note from `lines` first.
        files = {**files, state_name: "\n".join(lines) + "\n"}
        digest = phase_artifact_digest(files, artifact_ids, stage=stage)
        lines[row_index] = f"| {stage} | closed | current | {gate} | {date.today().isoformat()} | {digest} |"
        if index + 1 < len(PHASES):
            next_stage = PHASES[index + 1][0]
            next_rows = [i for i, line in enumerate(lines) if line.startswith(f"| {next_stage} |")]
            if len(next_rows) == 1:
                cells = [cell.strip() for cell in lines[next_rows[0]].strip().strip("|").split("|")]
                if len(cells) == 6 and cells[1] == "not-reached":
                    lines[next_rows[0]] = f"| {next_stage} | open | pending | {PHASES[index + 1][1]} | | none |"
        state_path = Path(source) / state_name
        state_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(json.dumps({"closed": True, "phase": stage, "gate": gate, "artifact_digest": digest}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, StopIteration, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
