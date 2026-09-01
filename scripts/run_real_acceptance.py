#!/usr/bin/env python3
"""Run the complete acceptance suite with every real-data input present."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from _pipeline_acceptance import (
    REAL_PROJECT_ENV,
    REAL_REGISTRY_ENV,
    REAL_ROUTE_REPORTS_ENV,
    REAL_SCORING_INPUT_ENV,
    REAL_SECOND_PROJECT_ENV,
    REAL_THIRD_PROJECT_ENV,
    project_notes,
    real_agent_workspace_path,
    real_project_path,
)


SCRIPTS = Path(__file__).resolve().parent
REAL_INPUTS = (
    (REAL_PROJECT_ENV, "directory"),
    (REAL_SECOND_PROJECT_ENV, "directory"),
    (REAL_THIRD_PROJECT_ENV, "directory"),
    (REAL_SCORING_INPUT_ENV, "file"),
    (REAL_ROUTE_REPORTS_ENV, "directory"),
    (REAL_REGISTRY_ENV, "file"),
)


def preflight_issues() -> list[str]:
    """Every reason this process is not a complete real-data acceptance run."""
    issues: list[str] = []
    for name, kind in REAL_INPUTS:
        raw = os.environ.get(name, "").strip()
        if not raw:
            issues.append(f"{name} is not set")
            continue
        path = Path(raw).expanduser()
        exists = path.is_dir() if kind == "directory" else path.is_file()
        if not exists:
            issues.append(f"{name} must point to an existing {kind}: {path}")

    raw_project = os.environ.get(REAL_PROJECT_ENV, "").strip()
    supplied_project = Path(raw_project).expanduser() if raw_project else None
    if supplied_project is not None and supplied_project.is_dir():
        project = real_project_path()
        if project is None:
            issues.append(
                f"{REAL_PROJECT_ENV} must be the complete project root carrying "
                "both research-purchase:id=state and research-purchase:id=user-state; "
                "do not point it at the agent workspace"
            )
        else:
            if real_agent_workspace_path() is None:
                issues.append(
                    f"{REAL_PROJECT_ENV} must contain exactly one agent workspace "
                    "whose state and inventory document IDs share a directory"
                )
            if not any(
                "research-purchase:id=user-narrowing-r" in text
                for text in project_notes(project).values()
            ):
                issues.append(
                    f"{REAL_PROJECT_ENV} must carry a buyer narrowing-round note "
                    "for all registered real-data checks to run"
                )

    if shutil.which("node") is None:
        issues.append("node is required for the buyer-page acceptance checks")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="validate real-data inputs without running the test suite",
    )
    args = parser.parse_args()

    issues = preflight_issues()
    if issues:
        for issue in issues:
            print(f"real-acceptance preflight: {issue}", file=sys.stderr)
        return 2
    if args.preflight_only:
        print("real-acceptance preflight passed")
        return 0

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(SCRIPTS),
            "-p",
            "test_*.py",
            "-q",
        ],
        cwd=SCRIPTS,
        check=False,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
