#!/usr/bin/env python3
"""Executable acceptance invariants for package 9A.

This file is intentionally added before the 9A implementation.  Every test
exercises a public script against a temporary project or payload; none checks
for a sentence in the skill documentation.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"


def run_script(
    name: str, *args: str, stdin: dict[str, Any] | None = None
) -> subprocess.CompletedProcess[str]:
    command_args = list(args)
    if name == "init_project.py" and "--user-language" not in command_args:
        command_args.extend(["--user-language", "en"])
    if name == "init_project.py" and "--schema-version" not in command_args:
        command_args.extend(["--schema-version", "3"])
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *command_args],
        input=None if stdin is None else json.dumps(stdin),
        text=True,
        capture_output=True,
        check=False,
    )


def json_output(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    raw = result.stdout.strip() or result.stderr.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"Expected JSON output, got: {raw}") from exc
    if not isinstance(parsed, dict):
        raise AssertionError(f"Expected JSON object, got: {parsed!r}")
    return parsed


def materialize_user_templates(
    project: Path, profile: str, agent_mode: str, *, language: str = "en"
) -> None:
    """Test-only compatibility helper for fixtures that exercise later phases."""
    from _project_manifest import TEMPLATE_DIRECTORY, document_output_path, load_manifest, select_documents
    replacements = {
        "{{PROJECT_NAME}}": project.name,
        "{{PRODUCT_CATEGORY}}": "test products",
        "{{CREATED_DATE}}": "2026-08-13",
        "{{ARTIFACT_PROFILE}}": profile,
        "{{AGENT_MODE}}": agent_mode,
        "{{USER_LANGUAGE}}": language,
    }
    for document in select_documents(load_manifest(), profile, agent_mode):
        if document.get("audience") != "user":
            continue
        destination = project / document_output_path(document)
        if destination.exists():
            continue
        content = (TEMPLATE_DIRECTORY / str(document["template"])).read_text(encoding="utf-8")
        for marker, value in replacements.items():
            content = content.replace(marker, value)
        destination.write_text(content, encoding="utf-8")


def create_project(root: Path, *, schema_2: bool = True) -> Path:
    project = root / "project"
    result = run_script(
        "init_project.py",
        "--path",
        str(project),
        "--name",
        "Package 9A fixture",
        "--category",
        "test products",
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
        "--user-language",
        "en",
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    materialize_user_templates(project, "quick", "single-pass")
    state = managed_note(project, "state")
    content = state.read_text(encoding="utf-8")
    marker = "<!-- research-purchase:schema=3 -->"
    if not schema_2:
        content = content.replace(marker + "\n", "", 1)
    state.write_text(content, encoding="utf-8")
    return project


def managed_note(project: Path, document_id: str) -> Path:
    marker = f"<!-- research-purchase:id={document_id} -->"
    matches = [
        path
        for path in project.rglob("*.md")
        if marker in path.read_text(encoding="utf-8")
    ]
    if len(matches) != 1:
        raise AssertionError(f"Expected one {document_id!r} note, found {matches}")
    return matches[0]


def bind_legacy_merge_fixture(project: Path, brief_id: str = "BRIEF-1") -> None:
    """Give a pre-dispatch merge fixture the legacy brief it was written for.

    These old tests isolate census merge behaviour and intentionally do not
    build a complete E0 contract. Making that omission explicit as a populated
    legacy brief lets the production merge retain its strict refusal for real
    unbound projects. This helper is never called by shipped scripts.
    """
    if not brief_id or any(character.isspace() for character in brief_id):
        raise AssertionError(f"Invalid fixture brief ID: {brief_id!r}")
    state = managed_note(project, "state")
    content = state.read_text(encoding="utf-8")
    if "- `brief_id` / version:" in content:
        raise AssertionError("Fixture already declares a legacy brief")
    anchor = "<!-- research-purchase:section=next-action -->"
    if content.count(anchor) != 1:
        raise AssertionError("Fixture state has no unique next-action anchor")
    legacy = (
        f"- `brief_id` / version: {brief_id} / test-fixture\n"
        "- Agent mode: single-pass\n"
        "- Product and market scope: isolated merge-contract fixture\n"
        "- Exact unit of comparison: one canonical product model\n\n"
    )
    state.write_text(content.replace(anchor, legacy + anchor, 1), encoding="utf-8")


def inventory_gate(
    project: Path, *, allow_legacy: bool = False
) -> subprocess.CompletedProcess[str]:
    args = [
        str(project),
        "--profile",
        "quick",
        "--agent-mode",
        "single-pass",
        "--gate",
        "inventory-freeze",
    ]
    if allow_legacy:
        args.append("--allow-legacy")
    return run_script("validate_project.py", *args)


def write_inventory(project: Path, content: str) -> None:
    managed_note(project, "inventory").write_text(content.strip() + "\n", encoding="utf-8")


def surfaces_rows(brands: list[str]) -> list[str]:
    count = len(brands)
    return [
        f"| S-01 | retailer-brand-facet | Local surface | UA | local | 2026-08-12 | accessible | {count} |",
        f"| S-02 | independent-test-index | Regional test index | EU | non-local | 2026-08-12 | accessible | {count} |",
        f"| S-03 | manufacturer-directory | Official index | Global | non-local | 2026-08-12 | accessible | {count} |",
    ]


def census_model_count(brand: str, models: list[str]) -> int:
    """How many model rows this fixture's census holds for the brand."""
    return sum(1 for row in models if row.startswith(f"| {brand} |"))


def brand_rows(
    brands: list[str], *, status: str = "relevant-models-found",
    models: list[str] | None = None,
) -> list[str]:
    """Brand coverage rows carrying the completeness columns R1-3 requires.

    A brand that claims `relevant-models-found` or `no-models-in-class` claims
    something about the maker's catalogue, so the fixture records what the census
    holds against what the catalogue publishes, with the source and the date.
    """
    models = models or []
    rows = []
    for brand in brands:
        ours = census_model_count(brand, models)
        rows.append(
            f"| {brand} | S-01, S-02, S-03 | {status} | Official category page | "
            f"2026-08-12 | {ours} | {ours} | Official catalogue {brand} | 2026-08-12 | |"
        )
    return rows


def catalogue_rows(
    brands: list[str],
    *,
    access: str = "accessible",
    models_in_class: str = "1",
    reason: str = "",
) -> list[str]:
    return [
        f"| CAT-{index:03d} | {brand} | UA | Official catalogue {brand} | 2026-08-12 | "
        f"{access} | {models_in_class} | {reason} |"
        for index, brand in enumerate(brands, start=1)
    ]


def model_rows(
    brands: list[str], *, status: str = "in-class-candidate"
) -> list[str]:
    return [
        f"| {brand} | Model {index:02d} | CAT-{index:03d} | {status} | "
        f"Official catalogue {brand} | 2026-08-12 | Hand-checked fixture |"
        for index, brand in enumerate(brands, start=1)
    ]


def candidate_rows(brands: list[str], *, exclude_last: bool = False) -> list[str]:
    rows: list[str] = []
    for index, brand in enumerate(brands, start=1):
        eligibility = "excluded" if exclude_last and index == len(brands) else "eligible"
        rows.append(
            f"| M-{index:03d} | {brand} | Model {index:02d} | Base | Current | new | "
            f"official catalogue | unknown | {eligibility} | target | discovered | | |"
        )
    return rows


def provenance_rows(brands: list[str], *, new_last: int = 0) -> list[str]:
    cutoff = len(brands) - new_last
    rows: list[str] = []
    for index, brand in enumerate(brands, start=1):
        first_step = "E2" if index <= cutoff else "E2.1"
        # R17-3: one surface per candidate, not one surface for the lot. The
        # helper used to write `S-01` for every E2 row, which is the shape the
        # concentration check refuses -- twenty candidates off one list. That
        # was never what these fixtures were about, and a fixture that models
        # a fault it does not mean to test makes every check downstream of it
        # unreadable. The replacement is the catalogue this row already names
        # in its next column, not an invented `S-NN`: an audit pointed out
        # that nothing validates an E2 first source, so invented IDs are the
        # one shape that evades the new check while looking spread.
        first_source = f"CAT-{index:03d}"
        rows.append(
            f"| M-{index:03d} | {first_step} | {first_source} | CAT-{index:03d} | "
            f"{brand.lower()}::model-{index:02d} |"
        )
    return rows


def inventory_document(
    brands: list[str],
    *,
    catalogue: list[str] | None = None,
    models: list[str] | None = None,
    candidates: list[str] | None = None,
    provenance: list[str] | None = None,
    brand_status: str = "relevant-models-found",
    freeze_basis: str = "none",
    extra: str = "",
) -> str:
    catalogue = catalogue or []
    models = models or []
    candidates = candidates or []
    provenance = provenance or []
    checked = sum(1 for _ in brands if brand_status != "unchecked")
    return f"""
<!-- research-purchase:id=inventory -->
<!-- research-purchase:audience=agent -->
# Candidate inventory

<!-- research-purchase:section=enumeration-surfaces -->
## Enumeration surfaces

| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---:|---|
{chr(10).join(surfaces_rows(brands))}

<!-- research-purchase:section=brand-coverage -->
## Brand coverage

| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |
|---|---|---|---|---|---:|---:|---|---|---|
{chr(10).join(brand_rows(brands, status=brand_status, models=models))}

### Coverage summary

- Enumerated total: {len(brands)}
- Checked total: {checked}
- Unchecked: {len(brands) - checked}
- Channel unavailable: 0
- Coverage fraction: {checked}/{len(brands)}
- Freeze gaps basis ID: {freeze_basis}

<!-- research-purchase:section=model-catalogue-surfaces -->
## Official catalogue surfaces

| Catalogue ID | Brand | Market | Official catalogue source | Date | Access | Models in class | Access reason |
|---|---|---|---|---|---|---:|---|
{chr(10).join(catalogue)}

<!-- research-purchase:section=model-coverage -->
## Model coverage

| Brand | Model | Catalogue ID | Status | Source | Checked date | Note |
|---|---|---|---|---|---|---|
{chr(10).join(models)}

<!-- research-purchase:section=candidate-inventory -->
## Candidate inventory

| ID | Brand | Model | Version/SKU | Generation | New/used | Discovery lane | Budget status | Eligibility | Research priority | Review state | Failed constraint IDs | Exclusion/reserve reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(candidates)}

<!-- research-purchase:section=candidate-provenance -->
## Candidate provenance

| Candidate ID | First seen step | First seen source ID | Source catalogue IDs | Identity key |
|---|---|---|---|---|
{chr(10).join(provenance)}

<!-- research-purchase:section=coverage-contract-snapshot -->
## Coverage contract snapshot

- Freeze basis ID: D-001
- Freeze date: 2026-08-12

| Field | Value |
|---|---|
| Market | |
| New / used scope | |
| Product class | |
| Model-year range | |
| Channel set | |
| Price band | |
| Hard product constraints | |
| Buyer market code | |
| International market set | US, UK, DE, IT, PL |

{extra}

<!-- research-purchase:section=availability-checks -->
## Availability checks

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help | Relevance evidence |
|---|---|---|---|---|---|---|---|---|---|

## Reconciliation and freeze
"""


def valid_inventory(brands: list[str], *, new_last: int = 0, extra: str = "") -> str:
    return inventory_document(
        brands,
        catalogue=catalogue_rows(brands),
        models=model_rows(brands),
        candidates=candidate_rows(brands),
        provenance=provenance_rows(brands, new_last=new_last),
        extra=extra,
    )


def legacy_inventory(brand: str = "Legacy Maker") -> str:
    return f"""
<!-- research-purchase:id=inventory -->
<!-- research-purchase:audience=agent -->
# Legacy inventory
<!-- research-purchase:section=enumeration-surfaces -->
| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---|---:|
| S-01 | retailer-brand-facet | Local | UA | local | 2026-08-12 | accessible | 1 |
| S-02 | independent-test-index | Tests | EU | non-local | 2026-08-12 | accessible | 1 |
| S-03 | manufacturer-directory | Official | Global | non-local | 2026-08-12 | accessible | 1 |
<!-- research-purchase:section=brand-coverage -->
- Enumerated total: 1
- Checked total: 1
- Unchecked: 0
- Channel unavailable: 0
- Coverage fraction: 1/1
- Freeze gaps basis ID: none
| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |
|---|---|---|---|---|---:|---:|---|---|---|
| {brand} | S-01, S-02, S-03 | relevant-models-found | Legacy source | 2026-08-12 | 0 | 0 | Legacy catalogue | 2026-08-12 | |
"""


class ResearchPurchasePackage9AAcceptance(unittest.TestCase):
    def test_rule_01_every_relevant_brand_has_real_or_accounted_catalogue_coverage(self) -> None:
        """Catches closing model coverage with a fake model status or invisible failures."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Brand One"]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, access="unchecked"),
                    models=[
                        "| Brand One | Fake row | CAT-001 | catalogue-unavailable | "
                        "— | 2026-08-12 | This is not a model status |"
                    ],
                ),
            )
            result = inventory_gate(project)
            self.assertEqual(result.returncode, 1, result.stdout)
            issues = json_output(result).get("gate_issues", [])
            self.assertIn("model-status-invalid", issues)

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = [f"Brand {index:02d}" for index in range(1, 22)]
            unavailable = catalogue_rows(
                brands,
                access="blocked-other",
                models_in_class="0",
                reason="Official catalogue denied access; evidence URL recorded",
            )
            write_inventory(project, inventory_document(brands, catalogue=unavailable))
            result = inventory_gate(project)
            report = json_output(result)
            details = report.get("gate_details", {})
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(details.get("catalogue_coverage_fraction"), "0/21")
            self.assertEqual(details.get("catalogue_unavailable_count"), 21)

    def test_rule_02_catalogue_claim_is_a_lower_bound_for_model_rows(self) -> None:
        """Catches a catalogue claiming eleven models while only four are represented."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Example Motors"]
            incomplete = [
                f"| Example Motors | Model {index} | CAT-001 | out-of-class | Official catalogue | "
                f"2026-08-12 | Checked |"
                for index in range(1, 5)
            ]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, models_in_class="11 (4 outside class)"),
                    models=incomplete,
                ),
            )
            result = inventory_gate(project)
            self.assertEqual(result.returncode, 1, result.stdout)
            issues = json_output(result).get("gate_issues", [])
            self.assertIn("model-table-smaller-than-catalogue-claim", issues)

    def test_rule_03_catalogue_discovery_reconciles_candidates_and_preserves_provenance(self) -> None:
        """Catches targeted two-model patching, duplicate IDs, and premature exclusion."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = [f"Maker {index:02d}" for index in range(1, 22)]
            write_inventory(project, valid_inventory(brands, new_last=2))
            result = inventory_gate(project)
            report = json_output(result)
            details = report.get("gate_details", {})
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(details.get("catalogues_terminal_count"), 21)
            self.assertEqual(details.get("new_class_evidenced_candidate_count"), 2)
            self.assertEqual(
                details.get("matched_existing_class_evidenced_candidate_count"), 19
            )
            self.assertTrue(details.get("candidate_delta_review_required"))
            self.assertEqual(len(details.get("per_brand_candidate_delta", [])), 21)
            self.assertTrue(
                all(
                    item.get("channel_readiness") == "unknown"
                    for item in details.get("candidate_readiness", [])
                )
            )

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Early Exit"]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands),
                    models=model_rows(brands),
                    candidates=candidate_rows(brands, exclude_last=True),
                    provenance=provenance_rows(brands, new_last=1),
                ),
            )
            result = inventory_gate(project)
            issues = json_output(result).get("gate_issues", [])
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("candidate-excluded-before-product-or-nonfunctional-check", issues)

    def test_rule_04_used_price_constraint_needs_used_price_evidence(self) -> None:
        """Catches excluding a used-market option from a new-product price."""
        payload: dict[str, Any] = {
            "criteria": [
                {"id": "quality", "weight": 1.0, "value_points": [[0, 0], [100, 100]]}
            ],
            "purchase_scope": {"new_in_scope": False, "used_in_scope": True},
            "fact_contract": [
                {
                    "field": "purchase_price",
                    "constraint_kind": "price",
                    "price_condition": "used",
                }
            ],
            "hard_constraints": [
                {
                    "id": "H_used_price",
                    "field": "purchase_price",
                    "op": "<=",
                    "value": 10000,
                    "cardinality": "single",
                    "constraint_kind": "price",
                    "price_condition": "used",
                    "activation_decision_id": "D-901",
                }
            ],
            "options": [
                {
                    "id": "model-a",
                    "values": {"quality": 80},
                    "facts": {
                        "purchase_price": {
                            "new": 11500,
                            "used": {"status": "unknown"},
                        }
                    },
                }
            ],
        }
        pending = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(pending.returncode, 0, pending.stderr)
        report = json_output(pending)
        self.assertEqual(report["result_groups"]["excluded"], [])
        self.assertEqual(report["result_groups"]["pending_verification"], ["model-a"])

        payload["options"][0]["facts"]["purchase_price"]["used"] = 12000
        excluded = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(excluded.returncode, 0, excluded.stderr)
        self.assertEqual(json_output(excluded)["result_groups"]["excluded"], ["model-a"])

    def test_rule_05_contract_change_reopens_coverage_from_structured_diff(self) -> None:
        """Catches an expanded requirement passing without a recorded coverage reopen."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Scope Maker"]
            snapshot = """
<!-- research-purchase:section=coverage-contract-snapshot -->
## Coverage contract snapshot

| Field | Value |
|---|---|
| Market | UA |
| Minimum model year | 2022 |
"""
            write_inventory(project, valid_inventory(brands, extra=snapshot))
            contract = managed_note(project, "decision-contract")
            contract_content = contract.read_text(encoding="utf-8")
            contract.write_text(
                contract_content
                + """
<!-- research-purchase:section=coverage-contract -->
## Coverage contract

| Field | Value |
|---|---|
| Market | UA |
| Minimum model year | 2020 |
""",
                encoding="utf-8",
            )
            log = managed_note(project, "decision-log")
            log_content = log.read_text(encoding="utf-8")
            log.write_text(
                log_content.replace(
                    "<!-- research-purchase:section=conflict-log -->",
                    """
### D-901
- Decision: Keep the existing coverage freeze.
- Coverage impact: no-reopen

<!-- research-purchase:section=conflict-log -->
""",
                    1,
                ),
                encoding="utf-8",
            )
            result = inventory_gate(project)
            self.assertEqual(result.returncode, 1, result.stdout)
            issues = json_output(result).get("gate_issues", [])
            self.assertIn("criterion-added-after-freeze-without-reopen", issues)

    def test_rule_06_freeze_basis_discloses_kind_record_and_user_words(self) -> None:
        """Catches a basis ID that hides whether the user actually said the quoted words."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Checked Maker", "Open Maker"]
            inventory = inventory_document(
                brands,
                catalogue=catalogue_rows(brands[:1]),
                models=model_rows(brands[:1]),
                candidates=candidate_rows(brands[:1]),
                provenance=provenance_rows(brands[:1]),
                freeze_basis="D-401",
            ).replace(
                "| Open Maker | S-01, S-02, S-03 | relevant-models-found |",
                "| Open Maker | S-01, S-02, S-03 | unchecked |",
            ).replace("- Coverage fraction: 2/2", "- Coverage fraction: 1/2").replace(
                "- Checked total: 2", "- Checked total: 1"
            ).replace(
                "- Unchecked: 0", "- Unchecked: 1"
            )
            write_inventory(project, inventory)
            log = managed_note(project, "decision-log")
            log_content = log.read_text(encoding="utf-8")
            log.write_text(
                log_content.replace(
                    "<!-- research-purchase:section=conflict-log -->",
                    """
### D-401
- Decision: Freeze with one visible unchecked brand.
<!-- research-purchase:field=user-words -->
- User's words: Keep the remaining gap visible and continue.

<!-- research-purchase:section=conflict-log -->
""",
                    1,
                ),
                encoding="utf-8",
            )
            result = inventory_gate(project)
            report = json_output(result)
            details = report.get("gate_details", {})
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(details.get("freeze_basis_kind"), "user-decision")
            self.assertIn("Freeze with one visible unchecked brand", details.get("freeze_basis_record_excerpt", ""))
            self.assertEqual(
                details.get("freeze_basis_user_words"),
                "Keep the remaining gap visible and continue.",
            )

    def test_rule_07_last_triage_batch_yield_is_visible_without_becoming_a_gate(self) -> None:
        """Catches a large search batch whose low yield disappears from the report."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            triage = """
<!-- research-purchase:section=triage-yield -->
## Last triage batch

| Batch ID | Brand IDs | Candidate IDs added | Unchecked remaining |
|---|---|---|---:|
| TB-003 | B-001, B-002, B-003, B-004, B-005, B-006 | M-004, M-005 | 122 |
"""
            brands = ["Yield Maker"]
            write_inventory(project, valid_inventory(brands, extra=triage))
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(
                report.get("gate_details", {}).get("triage_yield"),
                {"brand_count": 6, "candidates_added": 2, "unchecked_remaining": 122},
            )

    def test_rule_08_current_schema_is_default_and_legacy_is_explicit_on_every_gate(self) -> None:
        """Catches silently treating fresh or unmarked projects as the same schema."""
        with tempfile.TemporaryDirectory() as raw:
            fresh = create_project(Path(raw))
            state = managed_note(fresh, "state").read_text(encoding="utf-8")
            self.assertIn("<!-- research-purchase:schema=3 -->", state)

        with tempfile.TemporaryDirectory() as raw:
            legacy = create_project(Path(raw), schema_2=False)
            write_inventory(legacy, legacy_inventory())
            normal = inventory_gate(legacy)
            self.assertEqual(normal.returncode, 1, normal.stdout)
            self.assertIn("legacy-project-requires-allow-legacy", json_output(normal).get("issues", []))

            allowed = inventory_gate(legacy, allow_legacy=True)
            report = json_output(allowed)
            self.assertEqual(allowed.returncode, 0, report)
            self.assertTrue(report.get("legacy"))
            self.assertEqual(report.get("model_coverage"), "not-evaluated-legacy")

    def test_rule_09_model_sections_without_schema_marker_are_never_accepted_as_legacy(self) -> None:
        """Catches bypassing schema-2 validation by deleting only the version marker."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw), schema_2=False)
            write_inventory(project, valid_inventory(["Markerless Maker"]))
            result = inventory_gate(project, allow_legacy=True)
            combined = (result.stdout + "\n" + result.stderr).strip()
            self.assertEqual(result.returncode, 1, combined)
            report = json_output(result)
            self.assertIn("schema-marker-missing-with-model-sections", report.get("issues", []))

    def test_rule_10_exclusion_requires_a_verified_product_or_nonfunctional_constraint(self) -> None:
        """C17-01: free availability text cannot justify excluding a catalogue candidate."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Availability Trap"]
            rows = candidate_rows(brands, exclude_last=True)
            rows[0] = rows[0][:-1] + "availability in Ukraine unknown |"
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands),
                    models=model_rows(brands),
                    candidates=rows,
                    provenance=provenance_rows(brands, new_last=1),
                ),
            )
            result = inventory_gate(project)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(
                "candidate-excluded-without-verified-constraint",
                json_output(result).get("gate_issues", []),
            )

    def test_rule_11_fact_contract_prevents_price_from_being_relabeled_product(self) -> None:
        """C17-02: a central fact contract, not a per-constraint label, owns semantics."""
        payload: dict[str, Any] = {
            "criteria": [
                {"id": "quality", "weight": 1.0, "value_points": [[0, 0], [100, 100]]}
            ],
            "purchase_scope": {"new_in_scope": False, "used_in_scope": True},
            "fact_contract": [
                {"field": "cina_grn", "constraint_kind": "price", "price_condition": "new"}
            ],
            "hard_constraints": [
                {
                    "id": "H_budget",
                    "field": "cina_grn",
                    "op": "<=",
                    "value": 400000,
                    "cardinality": "single",
                    "constraint_kind": "product",
                }
            ],
            "options": [
                {
                    "id": "hornet",
                    "values": {"quality": 80},
                    "facts": {"cina_grn": 472000},
                }
            ],
        }
        chat = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(chat.returncode, 2, chat.stdout)
        self.assertIn("fact contract", json_output(chat).get("error", "").lower())

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            contract = managed_note(project, "decision-contract")
            content = contract.read_text(encoding="utf-8")
            content += """
<!-- research-purchase:section=fact-contract -->
## Fact contract
| Field | Constraint kind | Price condition |
|---|---|---|
| cina_grn | price | new |
"""
            contract.write_text(content, encoding="utf-8")
            project_payload = {key: value for key, value in payload.items() if key != "fact_contract"}
            project_result = run_script(
                "score_options.py",
                "-",
                "--project",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                stdin=project_payload,
            )
            self.assertEqual(project_result.returncode, 2, project_result.stdout)
            self.assertIn(
                "fact contract", json_output(project_result).get("error", "").lower()
            )

    def test_rule_12_small_candidate_delta_review_is_not_tied_to_twenty_one_brands(self) -> None:
        """C17-03: the review signal applies to the class, not one motorcycle fixture."""
        for count in (20, 22):
            with self.subTest(brand_count=count), tempfile.TemporaryDirectory() as raw:
                project = create_project(Path(raw))
                brands = [f"Maker {index:02d}" for index in range(1, count + 1)]
                write_inventory(project, valid_inventory(brands, new_last=2))
                result = inventory_gate(project)
                report = json_output(result)
                self.assertEqual(result.returncode, 0, report)
                self.assertTrue(
                    report.get("gate_details", {}).get("candidate_delta_review_required")
                )

    def test_rule_13_identity_normalization_collapses_spacing_and_punctuation(self) -> None:
        """C17-04: CB750, CB 750, and CB-750 cannot inflate candidate delta."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Honda"]
            models = [
                "| Honda | CB750 Hornet | CAT-001 | in-class-candidate | Official Honda | 2026-08-12 | |",
                "| Honda | CB 750 Hornet | CAT-001 | in-class-candidate | Official Honda | 2026-08-12 | |",
            ]
            candidates = [
                "| M-001 | Honda | CB750 Hornet | Base | Current | used | listing | unknown | eligible | not-prioritized | discovered | | |",
                "| M-002 | Honda | CB 750 Hornet | Base | Current | used | catalogue | unknown | eligible | target | discovered | | |",
            ]
            provenance = [
                "| M-001 | E2 | S-01 | CAT-001 | honda::cb750hornet |",
                "| M-002 | E2.1 | CAT-001 | CAT-001 | honda::cb750hornet |",
            ]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, models_in_class="2"),
                    models=models,
                    candidates=candidates,
                    provenance=provenance,
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            self.assertIn("candidate-identity-duplicate", report.get("gate_issues", []))
            self.assertTrue(
                report.get("gate_details", {}).get("identity_matches_after_normalization")
            )

    def test_rule_14_unchecked_models_do_not_close_catalogue_coverage(self) -> None:
        """C17-05: copied names are not classified model coverage."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Unchecked Maker"]
            models = [
                f"| Unchecked Maker | Model {index} | CAT-001 | unchecked | Official catalogue | 2026-08-12 | |"
                for index in range(1, 3)
            ]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, models_in_class="2"),
                    models=models,
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            self.assertIn("open-model-gaps-without-decision", report.get("gate_issues", []))
            details = report.get("gate_details", {})
            self.assertEqual(details.get("models_class_evidenced_total"), 0)
            self.assertEqual(details.get("models_without_class_evidence_total"), 2)

    def test_rule_15_reopen_record_must_target_the_current_freeze_and_changed_fields(self) -> None:
        """C17-06: an unrelated historical reopen cannot authorize a later contract diff."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            snapshot = """
<!-- research-purchase:section=coverage-contract-snapshot -->
## Coverage contract snapshot
- Freeze basis ID: D-401
- Freeze date: 2026-08-12
| Field | Value |
|---|---|
| Market | UA |
| Model-year range | 2015+ |
"""
            write_inventory(
                project,
                inventory_document(
                    ["Reopen Maker"],
                    catalogue=catalogue_rows(["Reopen Maker"]),
                    models=[
                        "| Reopen Maker | Old model | CAT-001 | out-of-class | Official | 2026-08-12 | Fixture |"
                    ],
                    freeze_basis="D-401",
                    extra=snapshot,
                ),
            )
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                contract.read_text(encoding="utf-8")
                + """
<!-- research-purchase:section=coverage-contract -->
| Field | Value |
|---|---|
| Market | UA |
| Model-year range | 2020+ |
""",
                encoding="utf-8",
            )
            log = managed_note(project, "decision-log")
            log.write_text(
                log.read_text(encoding="utf-8").replace(
                    "<!-- research-purchase:section=conflict-log -->",
                    """
### D-100 — Old reopen
- Coverage impact: reopen
- Reopens freeze basis: D-099
- Changed coverage fields: Market

### D-401 — Current freeze
- Decision: Freeze current coverage.
<!-- research-purchase:field=user-words -->
- User's words: Freeze this coverage.

<!-- research-purchase:section=conflict-log -->
""",
                    1,
                ),
                encoding="utf-8",
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            self.assertIn(
                "criterion-added-after-freeze-without-reopen",
                report.get("gate_issues", []),
            )
            self.assertEqual(
                report.get("gate_details", {}).get("coverage_contract_changed_fields"),
                ["Model-year range"],
            )

    def test_rule_16_missing_triage_yield_is_a_visible_nonblocking_warning(self) -> None:
        """C17-07: omission stays visible but does not turn the gate into a blocker."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            write_inventory(project, valid_inventory(["Yieldless Maker"]))
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertIn("triage-yield-not-recorded", report.get("gate_warnings", []))
            self.assertIsNone(report.get("gate_details", {}).get("triage_yield"))

    def test_rule_17_structure_only_report_does_not_claim_model_coverage_was_evaluated(self) -> None:
        """C17-08: a run without inventory gate reports exactly that limitation."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            result = run_script(
                "validate_project.py",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
            )
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertEqual(report.get("model_coverage"), "not-evaluated-no-gate")

    def test_rule_18_invalid_model_count_reports_the_expected_machine_format(self) -> None:
        """C17-09: safe rejection explains the parseable count contract."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Count Maker"]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, models_in_class="11(4 outside class)"),
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            errors = report.get("gate_details", {}).get("model_catalogue_count_errors", [])
            self.assertTrue(errors, report)
            self.assertEqual(errors[0].get("raw_value"), "11(4 outside class)")
            self.assertEqual(errors[0].get("expected_format"), "leading integer + optional space and text")

    def test_rule_19_fact_contract_is_not_optional_when_purchase_scope_is_omitted(self) -> None:
        """C18-01: omitting purchase_scope cannot disable central field semantics."""
        payload: dict[str, Any] = {
            "criteria": [
                {"id": "quality", "weight": 1.0, "value_points": [[0, 0], [100, 100]]}
            ],
            "hard_constraints": [
                {
                    "id": "H_budget",
                    "field": "cina_grn",
                    "op": "<=",
                    "value": 400000,
                    "cardinality": "single",
                    "constraint_kind": "product",
                }
            ],
            "options": [
                {
                    "id": "hornet",
                    "values": {"quality": 80},
                    "facts": {"cina_grn": 472000},
                }
            ],
        }
        chat = run_script("score_options.py", "-", stdin=payload)
        self.assertEqual(chat.returncode, 2, chat.stdout)
        self.assertIn("fact contract", json_output(chat).get("error", "").lower())

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            project_result = run_script(
                "score_options.py",
                "-",
                "--project",
                str(project),
                "--profile",
                "quick",
                "--agent-mode",
                "single-pass",
                stdin=payload,
            )
            self.assertEqual(project_result.returncode, 2, project_result.stdout)
            self.assertIn(
                "purchase_scope",
                json_output(project_result).get("error", ""),
            )

    def test_rule_20_unchecked_models_use_the_existing_provisional_gap_path(self) -> None:
        """C18-02: visible model gaps do not force agents to omit unchecked rows."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            brands = ["Provisional Maker"]
            models = [
                "| Provisional Maker | Model 01 | CAT-001 | in-class-candidate | Official | 2026-08-12 | Verified |",
                "| Provisional Maker | Model B | CAT-001 | unchecked | Official | 2026-08-12 | Needs classification |",
            ]
            write_inventory(
                project,
                inventory_document(
                    brands,
                    catalogue=catalogue_rows(brands, models_in_class="2"),
                    models=models,
                    candidates=candidate_rows(brands),
                    provenance=provenance_rows(brands),
                    freeze_basis="H-777",
                ),
            )
            log = managed_note(project, "decision-log")
            log.write_text(
                log.read_text(encoding="utf-8").replace(
                    "<!-- research-purchase:section=conflict-log -->",
                    """### H-777 — Proceed with one visible model gap
- Hypothesis: Classify Model B before narrowing.

<!-- research-purchase:section=conflict-log -->""",
                    1,
                ),
                encoding="utf-8",
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertTrue(report.get("gate_provisional"))
            self.assertNotIn("model-coverage-unchecked", report.get("gate_issues", []))
            details = report.get("gate_details", {})
            self.assertEqual(details.get("models_class_evidenced_total"), 1)
            self.assertEqual(details.get("models_without_class_evidence_total"), 1)
            self.assertTrue(details.get("has_open_model_gaps"))

    def test_rule_21_identity_includes_generation_without_losing_name_normalization(self) -> None:
        """C18-03: real generations coexist while punctuation variants still collapse."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            models = [
                "| Honda | CB500F | 2019 | CAT-001 | in-class-candidate | Official Honda | 2026-08-12 | |",
                "| Honda | CB 500F | 2022 | CAT-001 | in-class-candidate | Official Honda | 2026-08-12 | |",
            ]
            candidates = [
                "| M-001 | Honda | CB500F | Base | 2019 | used | listing | unknown | eligible | not-prioritized | discovered | | |",
                "| M-002 | Honda | CB-500F | Base | 2022 | used | catalogue | unknown | eligible | target | discovered | | |",
            ]
            provenance = [
                "| M-001 | E2 | S-01 | CAT-001 | honda::cb500f::2019 |",
                "| M-002 | E2.1 | CAT-001 | CAT-001 | honda::cb500f::2022 |",
            ]
            write_inventory(
                project,
                inventory_document(
                    ["Honda"],
                    catalogue=catalogue_rows(["Honda"], models_in_class="2"),
                    models=models,
                    candidates=candidates,
                    provenance=provenance,
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            self.assertNotIn("candidate-identity-duplicate", report.get("gate_issues", []))
            self.assertNotIn("model-identity-duplicate", report.get("gate_issues", []))
            self.assertEqual(
                report.get("gate_details", {}).get(
                    "new_class_evidenced_candidate_count"
                ),
                1,
            )

    def test_rule_22_snapshot_metadata_is_always_visible_and_required(self) -> None:
        """C18-04: an equal snapshot still discloses its basis and date."""
        contract_section = """
<!-- research-purchase:section=coverage-contract -->
| Field | Value |
|---|---|
| Market | UA |
| Model-year range | 2020+ |
"""
        snapshot = """
<!-- research-purchase:section=coverage-contract-snapshot -->
## Coverage contract snapshot
- Freeze basis ID: D-501
- Freeze date: 2026-08-12
| Field | Value |
|---|---|
| Market | UA |
| Model-year range | 2020+ |
"""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                contract.read_text(encoding="utf-8") + contract_section,
                encoding="utf-8",
            )
            write_inventory(project, valid_inventory(["Snapshot Maker"], extra=snapshot))
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 0, report)
            details = report.get("gate_details", {})
            self.assertEqual(details.get("coverage_snapshot_basis_id"), "D-501")
            self.assertEqual(details.get("coverage_snapshot_date"), "2026-08-12")

        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                contract.read_text(encoding="utf-8") + contract_section,
                encoding="utf-8",
            )
            missing_metadata = snapshot.replace(
                "- Freeze basis ID: D-501", "- Freeze basis ID:"
            ).replace("- Freeze date: 2026-08-12", "- Freeze date:")
            write_inventory(
                project,
                valid_inventory(["Snapshot Maker"], extra=missing_metadata),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            self.assertIn(
                "coverage-snapshot-metadata-missing",
                report.get("gate_issues", []),
            )
            details = report.get("gate_details", {})
            self.assertIsNone(details.get("coverage_snapshot_basis_id"))
            self.assertIsNone(details.get("coverage_snapshot_date"))

    def test_rule_23_blank_generation_cannot_create_a_second_candidate_identity(self) -> None:
        """C19-01: a blank generation cannot inflate the E2.1 candidate delta."""
        with tempfile.TemporaryDirectory() as raw:
            project = create_project(Path(raw))
            models = [
                "| Honda | CB500F | | CAT-001 | in-class-candidate | Official Honda | 2026-08-12 | Generation omitted |"
            ]
            candidates = [
                "| M-001 | Honda | CB500F | Base | 2019 | used | listing | unknown | eligible | not-prioritized | discovered | | |",
                "| M-002 | Honda | CB 500F | Base | | used | catalogue | unknown | eligible | target | discovered | | |",
            ]
            provenance = [
                "| M-001 | E2 | S-01 | | honda::cb500f::2019 |",
                "| M-002 | E2.1 | CAT-001 | CAT-001 | honda::cb500f:: |",
            ]
            write_inventory(
                project,
                inventory_document(
                    ["Honda"],
                    catalogue=catalogue_rows(["Honda"]),
                    models=models,
                    candidates=candidates,
                    provenance=provenance,
                ),
            )
            result = inventory_gate(project)
            report = json_output(result)
            self.assertEqual(result.returncode, 1, report)
            self.assertIn(
                "candidate-generation-missing-or-ambiguous",
                report.get("gate_issues", []),
            )
            details = report.get("gate_details", {})
            self.assertEqual(details.get("new_class_evidenced_candidate_count"), 0)
            self.assertTrue(details.get("candidate_identity_ambiguities"))


if __name__ == "__main__":
    unittest.main()
