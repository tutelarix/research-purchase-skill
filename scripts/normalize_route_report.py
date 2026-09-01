#!/usr/bin/env python3
"""Repair a route report to the current contract using only what it already says.

A sealed route report can stop validating when the contract tightens under it.
The third pilot is the live case: the three reports in its route-report folder
have sha256 digests that match the canonical producer seal exactly, and they
fail `validate_route_report.py`, so `merge_route_reports.py` refuses the very
inputs the seal names.  Without a repair path the project cannot re-run its own
pipeline at all, and the only ways round it are the two this skill forbids --
hand-editing the canonical layer, or editing the evidence in place.

This tool writes a repaired COPY and never touches the original.  It repairs
only what the report already contains, and refuses rather than invent:

- `category_fit_reason` is copied from the row's own `note` when the row needs a
  reason and the note carries one.  A row with `outside` or `boundary-unclear`
  fit and an empty note is refused: the reason would have to be written by the
  repairer, and a fabricated reason is worse than a report that does not merge.
- A brand status outside the closed contract is mapped to the most conservative
  contract value that is still true.  See `STATUS_MAP` below for the rule that
  governs it.
- A `schema_version: 2` report is upgraded to 3 by inserting an empty
  `mentioned_models` array.  This is the one shape change the tool may make
  without evidence, and only because an absent array and an empty array say
  exactly the same thing about a schema-2 report: that route had no channel for
  a name it read in prose, so it recorded none.  The insert is printed like
  every other rewrite.  A schema-3 report missing the array is not upgraded --
  it is malformed, and guessing what a route did or did not see is the one thing
  this tool exists not to do.

Every rewrite is printed, so the mapping is auditable line by line rather than
disappearing into the repaired file.  The output is a full re-serialisation, so
the log also reports `category_fit_reason_key_added`: every model row gains the
key the current contract requires, and most gain it empty, which no per-row
rewrite line would show.

**What this tool cannot do.** It cannot tell whether a repaired report says what
the route actually saw.  It only guarantees that no claim in the output is
stronger than the claim in the input.  A report that was wrong before is wrong
after.  Prefer re-running the route to repairing its report whenever the route
can still be run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from _route_report import SCHEMA_VERSION, validate_route_payload
    from _semantic_contract import BRAND_STATUSES
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    from ._route_report import SCHEMA_VERSION, validate_route_payload
    from ._semantic_contract import BRAND_STATUSES


# Off-contract brand statuses, mapped conservatively.
#
# `no-models-in-class` is an absence claim: it asserts that this brand makes
# nothing in the category, and `evidence-and-coverage.md` requires a named
# triage source before anyone may say it.  A route that was blocked, that could
# not extract rows, or that saw a brand name with no product behind it has not
# established absence -- it has established that nobody looked successfully.
# So this table never produces `no-models-in-class`, and `check_repair_table`
# refuses to run at all if it ever does -- a real check rather than an `assert`,
# which `python -O` would strip.  The difference matters because it is invisible
# afterwards: once a row reads `no-models-in-class`, nothing in the census
# records that it started life as "the fetch failed".
#
# `channel-unavailable` is used only where the report itself says the channel
# failed.  Everything else becomes `unchecked`, which claims nothing at all.
ABSENCE_STATUS = "no-models-in-class"
STATUS_MAP = {
    "blocked": "channel-unavailable",
    "unreachable": "channel-unavailable",
    "channel-blocked": "channel-unavailable",
    "403": "channel-unavailable",
    "fetch-failed": "channel-unavailable",
    "no-models-extracted": "unchecked",
    "seen-brand-only-no-model-named": "unchecked",
    "not-enumerated": "unchecked",
    "no-models-found": "unchecked",
    "none-in-class": "unchecked",
    "not-checked": "unchecked",
}
FALLBACK_STATUS = "unchecked"
NEEDS_REASON = {"outside", "boundary-unclear"}


def check_repair_table() -> None:
    """Refuse to run at all if the repair table could produce an absence claim.

    A bare `assert` disappears under `python -O`, and the one invariant that must
    never disappear is the one that keeps a failed search from being written into
    the census as "this brand makes nothing in the category".
    """
    manufactured = sorted(
        source for source, target in STATUS_MAP.items() if target == ABSENCE_STATUS
    )
    if manufactured or FALLBACK_STATUS == ABSENCE_STATUS:
        raise ValueError(
            "route-report-repair-table-invalid: the repair table may never turn a "
            f"failure into a claim of absence, and it maps {manufactured or [FALLBACK_STATUS]} "
            f"to {ABSENCE_STATUS}"
        )


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the repaired payload plus a line-by-line log of every rewrite."""
    check_repair_table()
    repaired = json.loads(json.dumps(payload))
    rewrites: list[dict[str, str]] = []
    refusals: list[dict[str, str]] = []
    reason_keys_added = 0
    mentioned_models_arrays_added = 0
    route_id = str(repaired.get("route_id", ""))

    if repaired.get("schema_version") == 2:
        if "mentioned_models" not in repaired:
            repaired["mentioned_models"] = []
            mentioned_models_arrays_added = 1
            rewrites.append({
                "route_id": route_id, "field": "mentioned_models",
                "subject": route_id, "from": "absent", "to": "[] (empty array)",
            })
        repaired["schema_version"] = SCHEMA_VERSION
        rewrites.append({
            "route_id": route_id, "field": "schema_version",
            "subject": route_id, "from": "2", "to": str(SCHEMA_VERSION),
        })

    for brand in repaired.get("brands", []) if isinstance(repaired.get("brands"), list) else []:
        if not isinstance(brand, dict):
            continue
        status = str(brand.get("status", ""))
        if status in BRAND_STATUSES:
            continue
        mapped = STATUS_MAP.get(status, FALLBACK_STATUS)
        rewrites.append({
            "route_id": route_id, "field": "brand.status",
            "subject": str(brand.get("brand", "")), "from": status, "to": mapped,
        })
        brand["status"] = mapped

    for model in repaired.get("models", []) if isinstance(repaired.get("models"), list) else []:
        if not isinstance(model, dict) or "category_fit_reason" in model:
            continue
        subject = f"{model.get('brand', '')} {model.get('model', '')}".strip()
        note = str(model.get("note", "")).strip()
        reason_keys_added += 1
        if str(model.get("category_fit", "")) not in NEEDS_REASON:
            model["category_fit_reason"] = ""
            continue
        if not note:
            refusals.append({
                "route_id": route_id, "field": "model.category_fit_reason",
                "subject": subject,
                "reason": "the row needs a category-fit reason and carries no note to take it from",
            })
            model["category_fit_reason"] = ""
            continue
        rewrites.append({
            "route_id": route_id, "field": "model.category_fit_reason",
            "subject": subject, "from": "", "to": note,
        })
        model["category_fit_reason"] = note

    return {
        "payload": repaired,
        "rewrites": rewrites,
        "refusals": refusals,
        # The whole file is re-serialised, so the log is the only audit trail:
        # say how many rows gained the key even though most gained an empty one,
        # rather than leaving the shape change unreported.
        "category_fit_reason_key_added": reason_keys_added,
        "mentioned_models_arrays_added": mentioned_models_arrays_added,
        "absence_claims_created": sum(1 for item in rewrites if item["to"] == ABSENCE_STATUS),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write a contract-valid copy of a route report without inventing evidence"
    )
    parser.add_argument("--report", required=True, help="route report to repair; never modified")
    parser.add_argument("--output", required=True, help="path of the repaired copy to write")
    args = parser.parse_args()
    try:
        source = Path(args.report).resolve()
        target = Path(args.output).resolve()
        if source == target:
            raise ValueError("Refusing to repair a route report in place; write a copy")
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Route report is not an object")
        result = normalize_payload(payload)
        report = validate_route_payload(result["payload"])
        if result["refusals"] or not report["valid"]:
            print(
                json.dumps(
                    {
                        "normalized": False,
                        "issues": report["issues"],
                        "refusals": result["refusals"],
                        "rewrites": result["rewrites"],
                    },
                    ensure_ascii=False, indent=2,
                ),
                file=sys.stderr,
            )
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(result["payload"], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(json.dumps({
            "normalized": True,
            "output": str(target),
            "rewrites": result["rewrites"],
            "rewrite_count": len(result["rewrites"]),
            "category_fit_reason_key_added": result["category_fit_reason_key_added"],
            "mentioned_models_arrays_added": result["mentioned_models_arrays_added"],
            "absence_claims_created": result["absence_claims_created"],
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"normalized": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
