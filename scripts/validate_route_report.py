#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

from _route_report import validate_route_payload


def main() -> int:
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        report = validate_route_payload(payload)
    except (IndexError, OSError, json.JSONDecodeError) as exc:
        report = {"valid": False, "issues": ["route-report-unreadable"], "error": str(exc)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
