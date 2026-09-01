#!/usr/bin/env python3
"""Compare canonical model census against an explicitly supplied registry.

The number this script prints is the deliverable of the enumeration work, so it
says exactly what it counted: a model recovered as an enumerated census row and a
model recovered only as an unchecked lead are two different states and are never
added together.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from _coverage_rules import parse_markdown_table_with_header_after_marker
from _semantic_contract import (
    VERSION_SUFFIXES, brand_tokens, fold_capacity_tokens, is_mention_provenance,
    parse_markdown_cells,
)


def tokens(value: str) -> list[str]:
    """One model name as the tokens two spellings of it have in common.

    R6-1: this routed through `normalized_tokens`, which normalises NFKC and so
    keeps combining marks, while `brand_tokens` -- NFKD plus mark-strip, three
    lines below it in the same module -- is the function this comparison wants.
    The registry spells the brand `Fj\u00e4llr\u00e4ven` and the census spells it
    `Fjallraven`, so two models this pipeline had already delivered were
    reported missing by the instrument that measures it.  Note 48 records the
    same fault being found and fixed in a draft script in August; the fix never
    reached the shipped one.

    R6-2 folds the capacity spellings on top of it.  It stops there: see
    `CAPACITY_SLEEPER_WORDS` for the wider version and the two false recoveries
    that refused it.
    """
    value = value.split("/", 1)[0]
    value = re.sub(r"\([^)]*\)", " ", value)
    return fold_capacity_tokens(
        part for part in brand_tokens(value) if part not in VERSION_SUFFIXES
    )


def norm(value: str) -> str:
    return "".join(tokens(value))


def range_placeholders(inventory: str) -> set[str]:
    """Names explicitly resolved as ranges rather than exact models."""
    header, rows = parse_markdown_table_with_header_after_marker(
        inventory, "census-corrections"
    )
    required = ("kind", "brand", "model")
    if any(name not in header for name in required):
        return set()
    index = {name: header.index(name) for name in required}
    return {
        norm(f"{row[index['brand']]} {row[index['model']]}")
        for row in rows
        if len(row) == len(header) and row[index["kind"]].strip().lower() == "range"
    }


def matched(reference: str, census: list[str]) -> bool:
    reference_norm = norm(reference)
    reference_list = tokens(reference)
    reference_tokens = set(reference_list)
    for candidate in census:
        candidate_norm = norm(candidate)
        candidate_list = tokens(candidate)
        candidate_tokens = set(candidate_list)
        if (
            reference_norm == candidate_norm
            or reference_list[: len(candidate_list)] == candidate_list
            or candidate_list[: len(reference_list)] == reference_list
            or (reference_tokens and reference_tokens <= candidate_tokens)
        ):
            return True
    return False


# A lead is not an enumeration.  A promoted mention is a name a route read in a
# source and nobody has checked; R1-1's own rule is that it never counts toward a
# surface's `models: N`.  Counting it in the recall number would make the
# deliverable inflatable by promotion alone -- injecting two mentions moved the
# reported figure 46 -> 49 -- so the two are reported apart and never summed.
RECALL_METRIC = "recovered_enumerated"


def registry_models(path: Path) -> list[str]:
    if path.suffix.lower() == ".json":
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError("JSON registry must be a list of model names")
        return value
    models: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|[-:| ]+\|$", line):
            continue
        cells = [cell.strip().strip("*") for cell in parse_markdown_cells(line)]
        if len(cells) >= 2 and cells[0].isdigit() and cells[1].lower() not in {"model", "\u043c\u043e\u0434\u0435\u043b\u044c / sku"}:
            models.append(cells[1])
    return models


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--registry", required=True)
    args = parser.parse_args()
    try:
        inventory = Path(args.inventory).read_text(encoding="utf-8")
        header, rows = parse_markdown_table_with_header_after_marker(inventory, "model-coverage")
        index = {name: i for i, name in enumerate(header)}
        catalogue_index = index.get("catalogue id")
        enumerated: list[str] = []
        leads: list[str] = []
        for row in rows:
            if len(row) != len(header):
                continue
            name = f"{row[index.get('brand', 0)]} {row[index.get('model', 1)]}".strip()
            lead = catalogue_index is not None and is_mention_provenance(row[catalogue_index])
            (leads if lead else enumerated).append(name)
        ranges = range_placeholders(inventory)
        matchable_enumerated = [name for name in enumerated if norm(name) not in ranges]
        matchable_leads = [name for name in leads if norm(name) not in ranges]
        expected_models = registry_models(Path(args.registry))
        if not expected_models:
            raise ValueError("registry contains no model rows")
        recovered_enumerated: list[str] = []
        recovered_as_lead: list[str] = []
        missing: list[str] = []
        for item in expected_models:
            if matched(item, matchable_enumerated):
                recovered_enumerated.append(item)
            elif matched(item, matchable_leads):
                recovered_as_lead.append(item)
            else:
                missing.append(item)
        output = {
            "valid": True,
            "expected": len(expected_models),
            # Split, never summed: the second number is a queue of names nobody
            # has checked, and only the first one is recall.
            "recall_metric": RECALL_METRIC,
            "recovered_enumerated": len(recovered_enumerated),
            "recovered_as_lead": len(recovered_as_lead),
            "missing": len(missing),
            "census_rows_enumerated": len(enumerated),
            "census_rows_promoted_leads": len(leads),
            "recovered_as_lead_models": recovered_as_lead,
            "missing_models": missing,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
