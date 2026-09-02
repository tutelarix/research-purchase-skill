# Post-Run-3 Remaining Work Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the open work from the third real purchase run and the buyer's comments without weakening model discovery, inventory union, or late-model recovery.

**Architecture:** Repair the existing phase invalidation instead of adding a new state machine; then strengthen the existing brief, route, evidence, and scoring contracts. Simplify operational guidance only after behavioral checks are green so documentation refactoring cannot silently change discovery or ranking behavior.

**Tech Stack:** Python 3 standard library, `unittest`, Markdown templates, JSON route/scoring payloads, existing real-project acceptance harness.

**Spec:** The approved plan in the 2026-09-02 Codex task, derived from the completed third run, `Уроки для скіла.md`, the buyer's 17 comments, and the original post-run-3 audit plan.

## Global Constraints

- Preserve `true-independent`, `sequential-rederivation`, and `single-pass`.
- Preserve two primary discovery routes where the mode requires them, supplemental routes, all four lanes, inventory union, promoted mentions, and late-model recovery.
- Every previously visible candidate remains visible unless the buyer explicitly removes it; unknown or weak evidence never becomes absence.
- No PyYAML or other new runtime dependency.
- No new synthetic product-research run; use real completed projects, archived route reports, focused mutations of copies, and the next natural purchase as the forward test.
- Keep `SKILL.md` at or below 12,500 bytes.
- Do not modify Obsidian, push, or touch `.DS_Store`, `.idea/`, or staged `scripts/__pycache__`.
- One fix→retest cycle per task. If the second round does not advance the task, stop with cause and options.

---

### Task 1: Late-model and reopen reachability

**Files:**
- Create: `scripts/test_phase_reopen_reachability_contract.py`
- Modify: `scripts/_phase_contract.py`
- Modify only if the RED test proves necessary: `scripts/reopen_phase.py`, `scripts/close_phase.py`
- Modify: `references/workflow.md`, `references/project-structure.md`, `SKILL.md`

**Contract:** A new model inside the approved scope reopens E2; a new brand in the approved market reopens E1; a scope/depth/mode/budget change reopens E0 and creates a new Brief ID. Later artifacts stay visible but are never exempt from stale-work checks.

- [ ] Reproduce the current `reopened_from` bypass on a copied real project.
- [ ] Remove the permanent downstream exemption with the smallest contract change.
- [ ] Verify old candidates remain a subset of the new inventory and stale ranking is refused.
- [ ] Verify affected phases can be refreshed and closed again.
- [ ] Run phase, seal, discovery, brief, and real-data regressions.

### Task 2: Query-family and channel-capability completeness

**Files:**
- Create: `scripts/test_query_channel_completeness_contract.py`
- Modify: `scripts/_agent_brief_contract.py`, `scripts/sync_agent_brief.py`, `scripts/_route_report.py`, `scripts/_coverage_rules.py`
- Modify as required by the verified contract: decision-contract, agent-brief, and inventory templates
- Modify: `references/route-report-schema.md`, `references/evidence-and-coverage.md`, `references/multi-agent.md`, `references/workflow.md`, `SKILL.md`

**Contract:** The brief carries required query families, not identical query strings. A blocked channel is a gap; a newly available capability reopens only its affected channel; no unsearched channel supports an absence claim.

- [ ] Write RED tests for a missing query family and an accessible-but-unsearched channel.
- [ ] Extend the smallest existing brief/route structures that can carry the contract.
- [ ] Verify independent routes may use different concrete queries.
- [ ] Verify candidate union and the international/buyer-market scope do not shrink.

### Task 3: Review and metric semantics

**Files:**
- Create: `scripts/test_review_metric_semantics_contract.py`
- Modify: `scripts/_evidence_contract.py`, `scripts/_scoring_readiness.py`, `scripts/score_options.py`, `scripts/_phase_contract.py`
- Modify as required: canonical-facts, preferences, and shortlist templates
- Modify: `references/scoring.md`, `references/evidence-and-coverage.md`, `references/workflow.md`, `SKILL.md`

**Contract:** Product, seller, service, and platform reviews are distinct subjects. Every scored metric names what it measures, and a top/middle/bottom spot-check binds displayed rows to scorer output. Reliability, build quality/durability, and category-relevant noise/vibration are explicit intake probes.

- [ ] Write RED tests from the third-run defects.
- [ ] Add evidence subject and metric-meaning validation without changing raw facts.
- [ ] Add rank spot-check output/validation without filtering results.
- [ ] Verify unknown evidence cannot improve a score or stable rank.

### Task 4: Operational simplification

**Files:**
- Create: `scripts/test_skill_focus_contract.py`
- Modify: `SKILL.md`, `references/workflow.md`, `references/multi-agent.md`, `references/evidence-and-coverage.md`, `references/project-structure.md`

**Contract:** The north star is explicit; each workflow phase states `Done when`, `User sees`, and `Internal only`; buyer-facing output hides machine states; capability preflight precedes project-mode selection; operational text contains no pilot/audit narrative.

- [ ] Use the third run and buyer comments as the existing RED baseline.
- [ ] Add static contract tests for the required structure and preserved discovery invariants.
- [ ] Rewrite minimally, removing historical prose to pay for new guidance.
- [ ] Verify candidate, route, brief, and scorer outputs are unchanged.

### Task 5: Release verification and original-plan audit

- [ ] Run focused RED→GREEN checks for every task.
- [ ] Run the complete real-data suite with all six inputs.
- [ ] Compare candidate sets and recall measurements before/after.
- [ ] Run an independent no-web cold read; the next real weak-model purchase remains the natural forward test.
- [ ] Audit every item in the original post-run-3 plan and all 17 buyer comments as done, partial, open, or intentionally deferred.
- [ ] Do not install, symlink, push, or edit Obsidian without a separate user decision.
