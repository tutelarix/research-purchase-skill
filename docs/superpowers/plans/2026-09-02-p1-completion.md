# P1 Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete P1 so kit compatibility, finalist stability, and factual provenance are deterministically enforced without weakening model discovery or hiding products.

**Architecture:** Add three focused contracts around the existing scorer: pairwise kit compatibility, interval-based finalist stability, and structured factual evidence provenance. `score_options.py` orchestrates them; existing project gates and templates expose their results without adding a universal document or changing discovery/merge code.

**Tech Stack:** Python 3 standard library, `unittest`, Markdown templates, JSON scoring inputs, existing real-project acceptance harness.

**Spec:** `docs/superpowers/specs/2026-09-02-p1-completion-design.md`

Run Python test commands from `scripts/` unless a step explicitly says otherwise. Run Git and repository-wide inspection commands from the repository root.

## Global Constraints

- Preserve `true-independent`, `sequential-rederivation`, and `single-pass`.
- Preserve two primary discovery routes, supplemental routes, all four lanes, inventory union, promoted mentions, and late-model recovery.
- Unknown or incompatible facts may block a recommendation; they never remove a component or kit from visible results.
- Keep component scoring separate from kit compatibility.
- No PyYAML or new runtime dependency.
- No new synthetic product-research run; use focused fixtures derived from real defects and read-only checks over the three completed projects.
- Keep legacy completed projects readable and label legacy evidence explicitly.
- Keep `SKILL.md` at or below 12,500 bytes.
- Do not modify Obsidian, push, or touch `.DS_Store`, `.idea/`, or staged `scripts/__pycache__`.
- If a required change reaches discovery, route-report schema, agent brief, merge, census, or back-test behavior, stop and request a scope decision.
- One fix→retest cycle per task. If the second test round does not advance the task, stop with cause and options.

---

### Task 1: P1-2 Pairwise kit compatibility

**Files:**
- Create: `scripts/_compatibility_contract.py`
- Create: `scripts/test_component_compatibility_acceptance.py`
- Modify: `scripts/score_options.py`
- Modify: `scripts/_scoring_readiness.py`
- Modify: `scripts/_phase_contract.py`
- Modify: `scripts/_pipeline_acceptance.py`
- Modify: `assets/project-templates/33 — Robustness and shortlist.md`
- Modify: `SKILL.md`
- Modify: `references/scoring.md`
- Modify: `references/workflow.md`
- Modify: `references/project-structure.md`

**Interfaces:**
- Consumes: option objects with optional `component_ids`, exact component `identity` records, `compatibility_contract`, and optional `accepted_compatibility_uncertainty_decision`.
- Produces: `evaluate_compatibility_contract(option: dict[str, Any]) -> dict[str, Any]` with `status`, normalized `checks`, `blocking_check_ids`, and `unknown_check_ids`.
- Produces scorer groups: `compatible_kits`, `incompatible_kits`, and `needs_compatibility_research`.
- Produces shortlist section marker `research-purchase:section=kit-compatibility`.

- [ ] **Step 1: Write the failing compatibility tests**

Create `scripts/test_component_compatibility_acceptance.py` with a helper that builds one kit and its two component rows. The core failing cases must use real values from the third run:

```python
def kit_payload(*, battery_current=100, inverter_current=135, protocol=True):
    return {
        "finalist_count": 1,
        "criteria": [{
            "id": "fit", "weight": 1.0, "shape": "linear",
            "value_points": [[0, 0], [100, 100]],
        }],
        "options": [
            {"id": "deye-inverter", "values": {"fit": 80}},
            {"id": "deye-battery", "values": {"fit": 80}},
            {
                "id": "deye-kit",
                "component_ids": ["deye-inverter", "deye-battery"],
                "component_identities": {
                    "deye-inverter": {"model": "Deye 6 kW", "sku": "SUN-6K-SG03LP1-EU"},
                    "deye-battery": {"model": "SE-F5 Pro-C", "sku": "SE-F5-PRO-C"},
                },
                "values": {"fit": 90},
                "compatibility_contract": {
                    "required_checks": ["current", "voltage", "protocol"],
                    "checks": [
                        {
                            "id": "current", "relation": "gte",
                            "left": {
                                "component_id": "deye-battery",
                                "field": "max_continuous_current",
                                "value": battery_current, "unit": "A",
                                "evidence_status": "verified-primary",
                                "evidence_source": "battery datasheet",
                            },
                            "right": {
                                "component_id": "deye-inverter",
                                "field": "required_dc_current",
                                "value": inverter_current, "unit": "A",
                                "evidence_status": "verified-primary",
                                "evidence_source": "inverter datasheet",
                            },
                        },
                        {
                            "id": "voltage", "relation": "range-contains",
                            "left": {
                                "component_id": "deye-inverter", "field": "battery_voltage_range",
                                "value": [40, 60], "unit": "V",
                                "evidence_status": "verified-primary", "evidence_source": "inverter manual",
                            },
                            "right": {
                                "component_id": "deye-battery", "field": "operating_voltage_range",
                                "value": [44.8, 57.6], "unit": "V",
                                "evidence_status": "verified-primary", "evidence_source": "battery datasheet",
                            },
                        },
                        {
                            "id": "protocol", "relation": "set-overlap",
                            "left": {
                                "component_id": "deye-inverter", "field": "battery_protocols",
                                "value": ["CAN2.0"], "unit": "protocol",
                                "evidence_status": "verified-primary", "evidence_source": "inverter manual",
                            },
                            "right": {
                                "component_id": "deye-battery", "field": "inverter_protocols",
                                "value": ["CAN2.0"] if protocol else None, "unit": "protocol",
                                "evidence_status": "verified-primary" if protocol else "unknown",
                                "evidence_source": "battery manual search",
                            },
                        },
                    ],
                },
            },
        ],
    }
```

Tests:

```python
def test_100a_battery_cannot_be_a_ready_135a_kit():
    report = score(kit_payload())
    kit = row(report, "deye-kit")
    assert kit["compatibility"]["status"] == "incompatible"
    assert kit["finalist_rank"] is None
    assert {item["id"] for item in report["results"]} == {
        "deye-inverter", "deye-battery", "deye-kit",
    }

def test_unknown_protocol_keeps_the_kit_visible_and_unranked():
    report = score(kit_payload(battery_current=150, protocol=False))
    assert row(report, "deye-kit")["compatibility"]["status"] == "unknown"
    assert report["result_groups"]["needs_compatibility_research"] == ["deye-kit"]

def test_named_unknown_can_be_accepted_but_never_becomes_compatible():
    payload = kit_payload(battery_current=150, protocol=False)
    payload["options"][-1]["accepted_compatibility_uncertainty_decision"] = "D-042"
    report = score(payload)
    kit = row(report, "deye-kit")
    assert kit["compatibility"]["status"] == "unknown"
    assert kit["compatibility"]["accepted_uncertainty_decision"] == "D-042"
    assert kit["finalist_membership"] in {"certain", "possible", "outside"}

def test_every_required_check_restores_a_compatible_kit():
    report = score(kit_payload(battery_current=150, protocol=True))
    assert row(report, "deye-kit")["compatibility"]["status"] == "compatible"
```

Add separate tests for incompatible units, missing required check IDs, and a same-brand statement that does not replace `current`, `voltage`, and `protocol`.

- [ ] **Step 2: Run the new module and verify RED**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_component_compatibility_acceptance.py
```

Expected: fail because scorer output has no `compatibility` result or compatibility groups. A schema-error-only failure is not sufficient; fix the fixture until the assertion reaches missing behavior.

- [ ] **Step 3: Implement the isolated compatibility evaluator**

In `_compatibility_contract.py`, define:

```python
RESOLVED_EVIDENCE = {"verified-primary", "corroborated"}
RELATIONS = {"gte", "lte", "eq", "range-contains", "range-overlap", "set-overlap"}

def evaluate_compatibility_contract(option: dict[str, Any]) -> dict[str, Any]:
    contract = option.get("compatibility_contract")
    if contract is None:
        return {"status": "not-applicable", "checks": [],
                "blocking_check_ids": [], "unknown_check_ids": []}
    required = list(dict.fromkeys(contract.get("required_checks", [])))
    checks = _normalize_checks(contract.get("checks", []))
    missing = [check_id for check_id in required if check_id not in {c["id"] for c in checks}]
    evaluated = [_evaluate_check(check) for check in checks]
    blocking = [c["id"] for c in evaluated if c["id"] in required and c["status"] == "incompatible"]
    unknown = missing + [c["id"] for c in evaluated if c["id"] in required and c["status"] == "unknown"]
    status = "incompatible" if blocking else "unknown" if unknown else "compatible"
    return {"status": status, "checks": evaluated,
            "blocking_check_ids": blocking, "unknown_check_ids": unknown}
```

`_evaluate_check` must first require matching non-empty units and resolved evidence on both sides. Then apply exactly one relation:

```python
if relation == "gte": passed = left >= right
elif relation == "lte": passed = left <= right
elif relation == "eq": passed = left == right
elif relation == "range-contains": passed = left[0] <= right[0] and left[1] >= right[1]
elif relation == "range-overlap": passed = max(left[0], right[0]) <= min(left[1], right[1])
elif relation == "set-overlap": passed = bool(set(left) & set(right))
```

Require every side's component ID to appear in both `component_ids` and `component_identities`; copy that exact identity into normalized output. Return `unknown` for missing/conflicting evidence or values, and raise `ValueError` only for malformed structures, unsupported relations, duplicate IDs, invalid ranges, or incomparable units.

- [ ] **Step 4: Integrate compatibility into scoring without changing component scores**

In `score_options.py`, call `evaluate_compatibility_contract(option)` before finalist readiness. Store its result under `compatibility`. Keep `score_low/mid/high` unchanged.

Readiness order:

```python
if eligibility == "excluded": readiness = "excluded"
elif eligibility == "uncertain": readiness = "pending-hard-verification"
elif compatibility["status"] == "incompatible": readiness = "incompatible-kit"
elif compatibility["status"] == "unknown" and not compatibility["accepted_uncertainty_decision"]: readiness = "needs-compatibility-research"
else: readiness = "ready-for-finalist-stability"
```

Create the three compatibility groups from ordered visible results. Never filter `ranked["ordered"]`.

- [ ] **Step 5: Add the project table and machine gate**

Add to `33 — Robustness and shortlist.md`:

```markdown
<!-- research-purchase:section=kit-compatibility -->
## Kit compatibility

| Kit | Components | Required checks | Compatible | Incompatible | Unknown | Recommendation status | Accepted uncertainty decision |
|---|---|---|---|---|---|---|---|
```

In `_scoring_readiness.py`, parse eight columns. If a kit appears in the final-list section, require a row whose recommendation status is `compatible`, or `accepted-uncertainty` with a real `D-###`. `incompatible` can never be overridden into ready. If the section is absent and no multi-component kit appears, it is not applicable.

Register the section as optional for older projects in `_phase_contract.py`, but seal it when present.

- [ ] **Step 6: Add concise skill guidance and real measurement**

Replace, rather than append to, the current finalist sentence in `SKILL.md`: compatibility is kit-level, derived from required pairwise fields, and unknown/incompatible kits stay visible but unranked. Put the full JSON/table contract in `references/scoring.md`; route workflow detail through `references/workflow.md`.

Add a real measurement that reads the completed third project's `Уроки для скіла.md`, confirms the recorded 100 A / 135 A defect, runs the same scorer entry point, and fires on `incompatible_kits`. Its mutation changes only battery current from 100 to 150; fired rows must move `1 → 0`.

- [ ] **Step 7: Verify P1-2 GREEN and related regressions**

Run the focused module, scoring packages 6/8b, finalist-readiness tests, scoring-readiness tests, and the real third-project measurement. Expected: all pass; existing model count remains unchanged.

- [ ] **Step 8: Commit only P1-2**

Inspect `git diff --name-status`, stage only the files listed in Task 1, and commit:

```bash
git commit --only -m "Validate component compatibility before recommendation" -- \
  scripts/_compatibility_contract.py \
  scripts/test_component_compatibility_acceptance.py \
  scripts/score_options.py \
  scripts/_scoring_readiness.py \
  scripts/_phase_contract.py \
  scripts/_pipeline_acceptance.py \
  "assets/project-templates/33 — Robustness and shortlist.md" \
  SKILL.md \
  references/scoring.md \
  references/workflow.md \
  references/project-structure.md
```

Do not push.

---

### Task 2: P1-4 Interval-based finalist stability

**Files:**
- Create: `scripts/_finalist_stability.py`
- Modify: `scripts/test_finalist_readiness_scoring_acceptance.py`
- Modify: `scripts/score_options.py`
- Modify: `scripts/_scoring_readiness.py`
- Modify: `scripts/_pipeline_acceptance.py`
- Modify: `assets/project-templates/33 — Robustness and shortlist.md`
- Modify: `SKILL.md`
- Modify: `references/scoring.md`
- Modify: `references/project-structure.md`

**Interfaces:**
- Consumes: compatibility-ready ordered results with private `_decision_interval`, `finalist_count`, and materiality.
- Produces: `annotate_finalist_stability(results, finalist_count, materiality) -> dict[str, list[str]]`.
- Adds per-option `finalist_membership`, `finalist_rank_range`, `finalist_order_stable`, and conditional `finalist_rank`.

- [ ] **Step 1: Replace threshold tests with decision-impact RED tests**

Delete the test asserting that exactly 20% is ready. Add these cases:

```python
def test_three_eighteen_percent_unknowns_can_jointly_destabilize_membership():
    report = score(payload_with_unknown_weights([0.18, 0.18, 0.18], finalist_count=1))
    row = option(report, "uncertain-leader")
    assert row["unresolved_weight_total"] == 0.54
    assert row["finalist_membership"] == "possible"
    assert row["finalist_rank"] is None

def test_one_twenty_five_percent_unknown_does_not_block_when_it_cannot_cross_the_boundary():
    report = score(dominant_leader_payload(unknown_weight=0.25, finalist_count=1))
    row = option(report, "dominant-leader")
    assert row["finalist_membership"] == "certain"
    assert row["finalist_rank_range"] == [1, 1]
    assert row["finalist_rank"] == 1

def test_no_finalist_count_means_no_definitive_finalist_claim():
    payload = fully_resolved_payload()
    payload.pop("finalist_count", None)
    report = score(payload)
    assert report["result_groups"]["finalist_choice_required"]
    assert all(item["finalist_rank"] is None for item in report["results"])
```

Keep the real 51.7% test, but assert `finalist_membership == "possible"` and a rank range crossing the chosen cutoff, not the presence of a >20% criterion.

- [ ] **Step 2: Run and verify RED**

Run the finalist module. Expected failures: current code blocks the 25% stable leader, lets the 54% split case through, and invents ranks without `finalist_count`.

- [ ] **Step 3: Implement epistemic utility intervals**

In `_finalist_stability.py`:

```python
def feasible_utility_interval(value, criterion):
    if not unresolved_scoring_value(value):
        return None
    explicit = value.get("feasible_utility") if isinstance(value, dict) else None
    if explicit is not None:
        low, high = map(float, explicit)
        return min(low, high), max(low, high)
    utilities = [float(point[1]) for point in criterion["_points"]]
    return min(utilities), max(utilities)

def rank_range(item, peers, materiality):
    low, high = item["_decision_interval"]
    certainly_above = sum(1 for other in peers if other is not item and other["_decision_interval"][0] > high + materiality)
    not_certainly_below = sum(1 for other in peers if other is not item and other["_decision_interval"][1] >= low - materiality)
    return [1 + certainly_above, 1 + not_certainly_below]
```

The decision interval is a separate weighted sum. For unresolved criteria, use `feasible_utility_interval`; for resolved criteria, use the ordinary utility interval. Do not subtract the temporary uncertainty penalty from a future resolved outcome.

- [ ] **Step 4: Annotate membership and stable rank**

```python
if finalist_count is None:
    membership = "choice-required"
elif worst_rank <= finalist_count:
    membership = "certain"
elif best_rank <= finalist_count:
    membership = "possible"
else:
    membership = "outside"

item["finalist_rank"] = (
    best_rank if membership == "certain" and best_rank == worst_rank else None
)
item["finalist_order_stable"] = (
    membership == "certain" and best_rank == worst_rank
)
```

Only eligible items with compatibility status `compatible`, `not-applicable`, or `unknown` plus a real accepted-uncertainty decision participate. Other incompatible/unknown kits retain their compatibility readiness and no finalist rank. Store the decisive unresolved criteria by calculating which criterion's feasible interval materially changes the option's score interval. Add a test where membership is certain but overlapping score intervals make order unstable, so membership stays `certain` while `finalist_rank` stays `None`.

- [ ] **Step 5: Update project contract and wording**

The selected row in `finalist-count-choice` must be unique and its size must match the final-list rule. Add that validation to `_scoring_readiness.py`.

Replace `Unresolved weight` threshold language in the shortlist template with membership and rank-range fields. Remove all `>20%` blocking statements, constants, output fields, and interpretations from code, `SKILL.md`, and references. Keep unresolved total as a displayed diagnostic.

- [ ] **Step 6: Register the corrected real measurement**

The third-project measurement keeps the two 31.4%/20.3% gaps, adds the actual chosen cutoff to its input, and must report one possible finalist before resolution and zero after resolving only those two values. The measurement fires on `options_with_unstable_finalist_membership`.

- [ ] **Step 7: Verify P1-4 GREEN and regressions**

Run the finalist, compatibility, package 6, package 8b, scoring-readiness, and real third-project tests. Confirm no result row is removed and no threshold field remains:

```bash
rg -n "FINALIST_UNRESOLVED_WEIGHT_LIMIT|finalist_unresolved_weight_limit|Exactly 20%|over 20%" SKILL.md references scripts assets
```

Expected: no active contract occurrence; historical design/audit documents may remain.

- [ ] **Step 8: Commit only P1-4**

```bash
git commit --only -m "Rank finalists by decision stability" -- \
  scripts/_finalist_stability.py \
  scripts/test_finalist_readiness_scoring_acceptance.py \
  scripts/score_options.py \
  scripts/_scoring_readiness.py \
  scripts/_pipeline_acceptance.py \
  "assets/project-templates/33 — Robustness and shortlist.md" \
  SKILL.md \
  references/scoring.md \
  references/project-structure.md
```

Do not push.

---

### Task 3: P1-3 Structured factual evidence provenance

**Files:**
- Create: `scripts/_evidence_contract.py`
- Modify: `scripts/test_source_strength_scoring_acceptance.py`
- Modify: `scripts/score_options.py`
- Modify: `scripts/_pipeline_acceptance.py`
- Modify: `assets/project-templates/01 — Decision contract.md`
- Modify: `assets/project-templates/20 — Canonical facts and sources.md`
- Modify: `SKILL.md`
- Modify: `references/scoring.md`
- Modify: `references/project-structure.md`

**Interfaces:**
- Consumes: `evidence_contract_version`, criterion `evidence_requirements`, option `identity`, and value evidence metadata.
- Produces: `resolve_evidence(value, criterion, option_identity, strict) -> tuple[Any, dict[str, Any] | None]`.
- Preserves existing `evidence_gaps` while adding exact reason codes.

- [ ] **Step 1: Write strict provenance RED tests**

Extend the existing source-strength payload:

```python
criterion["evidence_requirements"] = {
    "identity_scope": "exact-sku",
    "source_types": ["manufacturer-datasheet", "independent-test"],
    "required_conditions": ["temperature", "end_of_life"],
    "require_revision": True,
    "require_location": True,
}
payload["evidence_contract_version"] = 2
option["identity"] = {"model": "SE-F5 Pro-C", "generation": "2026", "sku": "SE-F5-PRO-C"}
```

A resolved value uses:

```python
{
    "utility": 60,
    "evidence_status": "verified-primary",
    "evidence_source": "manufacturer datasheet",
    "evidence_source_type": "manufacturer-datasheet",
    "evidence_checked": "2026-08-30",
    "evidence_identity": {"sku": "SE-F5-PRO-C"},
    "evidence_revision": "2026-04",
    "evidence_location": "p. 12, cycle-life table",
    "evidence_conditions": {"temperature": "25±2 C", "end_of_life": "70%"},
    "evidence_conflicts": [],
}
```

Add tests proving:

- seller `8000 cycles` with missing conditions becomes unknown;
- manufacturer value for the wrong SKU becomes unknown;
- missing location or revision becomes unknown;
- two unresolved revisions become conflicting;
- a complete exact-SKU primary value resolves;
- anecdotal experience remains resolved under `evidence_policy: experience`;
- a legacy payload returns `legacy_evidence_provenance_unmeasured: true` and cannot claim strict provenance.

- [ ] **Step 2: Run and verify RED**

Run `test_source_strength_scoring_acceptance.py`. Expected: current scorer accepts `verified-primary` using only its label and source string, so wrong-SKU/missing-condition assertions fail.

- [ ] **Step 3: Extract and implement the evidence contract**

Move evidence-specific constants and validation from `score_options.py` into `_evidence_contract.py`. Define:

```python
IDENTITY_SCOPES = {"exact-sku", "generation", "family"}
SOURCE_TYPES = {
    "manufacturer-datasheet", "manufacturer-manual", "manufacturer-page",
    "independent-test", "seller-card", "owner-report", "bounded-search",
}

def resolve_evidence(value, criterion, option_identity, strict):
    policy = criterion.get("evidence_policy")
    # Preserve the existing experience/fact distinction first.
    # Under strict fact mode, validate requirements and return an unknown/conflicting
    # copy with a reasoned gap whenever provenance is incomplete or inconsistent.
```

Reason codes are closed vocabulary:

```python
{
    "source-type-not-accepted", "identity-missing", "identity-mismatch",
    "required-condition-missing", "revision-missing", "location-missing",
    "unresolved-source-conflict", "evidence-status-unresolved",
}
```

Identity matching follows the criterion's declared scope and never falls back from exact SKU to family. Required conditions compare normalized keys, not free-text substring matches. Non-empty `evidence_conflicts` forces `conflicting` until every entry carries a disposition of `resolved` with a reason/source.

- [ ] **Step 4: Integrate strict versioning and visible legacy behavior**

`evidence_contract_version == 2` activates strict validation. Every factual criterion under version 2 must declare `evidence_requirements`; otherwise the input is invalid. Missing version keeps the old parser for completed projects and adds top-level `legacy_evidence_provenance_unmeasured: true`; it never claims the strict contract passed. Unsupported versions are input errors.

Replace the body of `evidence_adjusted_value` with the helper call while preserving its public return shape and all existing evidence-gap fields.

- [ ] **Step 5: Update templates and concise instructions**

Add an evidence-contract version and criterion-requirements table to the decision contract, and add identity/revision/location/conditions/conflicts columns to the canonical evidence template. Keep these tables category-specific and do not require cycle-life fields for unrelated criteria.

In `SKILL.md`, replace the current generic primary/corroborated sentence with one concise rule pointing to `references/scoring.md`. Put the complete field contract in the reference. Keep the entrypoint under 12,500 bytes.

- [ ] **Step 6: Register real third-run provenance measurements**

Use the existing audit evidence to create two mutations:

1. PowerHaus seller `8000 cycles` without conditions versus complete manufacturer conditions.
2. Victron 48/3000 row attributed to 48/8000 versus the correct exact-SKU row.

Each measurement changes only provenance metadata while the claimed utility stays fixed. It fires on `options_with_unresolved_evidence`; strict complete provenance moves `1 → 0`.

- [ ] **Step 7: Verify P1-3 GREEN and regressions**

Run source-strength, finalist-stability, compatibility, scoring packages, template/phase tests, and both real measurements. Confirm legacy fixtures are labelled rather than broken and strict payloads cannot resolve without all declared requirements.

- [ ] **Step 8: Commit only P1-3**

```bash
git commit --only -m "Bind factual scores to exact evidence" -- \
  scripts/_evidence_contract.py \
  scripts/test_source_strength_scoring_acceptance.py \
  scripts/score_options.py \
  scripts/_pipeline_acceptance.py \
  "assets/project-templates/01 — Decision contract.md" \
  "assets/project-templates/20 — Canonical facts and sources.md" \
  SKILL.md \
  references/scoring.md \
  references/project-structure.md
```

Do not push.

---

### Task 4: Full P1 verification and handoff

**Files:**
- Verify: all files changed by Tasks 1–3
- Do not create a behavior-change commit unless a failing acceptance test identifies a current regression and the user approves its classification.

**Interfaces:**
- Consumes: three completed P1 commits.
- Produces: test evidence, commit audit, and a remaining P2 list.

- [ ] **Step 1: Run focused P1 tests together**

Run the dimensions, compatibility, finalist stability, and evidence provenance modules in one process with `PYTHONDONTWRITEBYTECODE=1`. Expected: all pass with no warnings or skipped real tests when the three real-project variables are set.

- [ ] **Step 2: Run targeted discovery/no-regression tests**

Run the previously audited 117-test group covering current brief binding, modes/routes, international scope, promoted mentions, census completeness, range gaps, and recall. Expected: 117 tests pass; if the count changes because a P1 module was added, the original 117 named tests still all pass.

- [ ] **Step 3: Run canonical real acceptance**

Run `scripts/run_real_acceptance.py` with:

```bash
export RESEARCH_PURCHASE_REAL_PROJECT="${RESEARCH_PURCHASE_REAL_PROJECT:?Set the local directory path}"
export RESEARCH_PURCHASE_REAL_SECOND_PROJECT="${RESEARCH_PURCHASE_REAL_SECOND_PROJECT:?Set the local directory path}"
export RESEARCH_PURCHASE_REAL_THIRD_PROJECT="${RESEARCH_PURCHASE_REAL_THIRD_PROJECT:?Set the local directory path}"
export RESEARCH_PURCHASE_REAL_SCORING_INPUT="${RESEARCH_PURCHASE_REAL_SCORING_INPUT:?Set the local file path}"
export RESEARCH_PURCHASE_REAL_ROUTE_REPORTS="${RESEARCH_PURCHASE_REAL_ROUTE_REPORTS:?Set the local directory path}"
export RESEARCH_PURCHASE_REAL_REGISTRY="${RESEARCH_PURCHASE_REAL_REGISTRY:?Set the local file path}"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/run_real_acceptance.py
```

Set the six environment variables above to the local paths for the approved test inputs. Expected: all tests and all registered measurements pass.

- [ ] **Step 4: Verify the search-preservation contract**

Confirm:

- corrected final census recall is at least 47/97;
- raw replay is still 48/97 and `diagnostic_only`;
- no P1 commit modifies route-report schema, agent brief, merge, census, or back-test behavior;
- three modes, two primary routes, supplemental routes, and four lanes remain in the current contracts;
- the result count in each new P1 mutation is unchanged before/after.

- [ ] **Step 5: Verify packaging and commit boundaries**

Run `git diff --check`, confirm `wc -c SKILL.md` is at most 12,500, inspect every P1 commit with `git show --stat`, and verify no `.pyc`, `.DS_Store`, `.idea`, or Obsidian file entered a commit. Do not push.

- [ ] **Step 6: Report completion honestly**

Report P1-1 through P1-4 separately, the exact test/measurement totals, corrected recall, remaining limitations, and P2 backlog. State that the evidence gives practical no-regression confidence, not an absolute guarantee that every future product search will find every model.
