# P1 Completion Design

## Goal

Finish P1 without changing discovery, route independence, inventory union, late-model recovery, or the three research modes.

P1 is complete when:

- P1-1 still keeps unlabeled physical dimension tuples out of numeric decisions.
- P1-2 prevents an incompatible or unverified multi-component kit from being presented as ready to recommend.
- P1-3 prevents a factual score from resting on the wrong SKU, missing measurement conditions, or unresolved source/revision conflicts.
- P1-4 gives a definitive finalist membership or rank only when unresolved evidence cannot change it.

## Constraints

- Preserve `true-independent`, `sequential-rederivation`, and `single-pass`.
- Preserve two primary discovery routes, supplemental routes, and all four lanes.
- Preserve the union of every enumerated model and promoted mention; no P1 rule removes a model from inventory.
- Keep individual component scoring separate from kit compatibility.
- Do not add PyYAML or another runtime dependency.
- Do not add synthetic product-research runs. Use focused fixtures derived from real defects plus the three completed projects.
- Keep old completed projects readable. New strict contracts apply to newly generated/current-schema scoring inputs; legacy inputs remain visible with an explicit warning rather than being silently reinterpreted.
- Keep `SKILL.md` within its enforced byte limit by replacing obsolete wording and routing detail to existing references.
- Do not change Obsidian during implementation. The Git repository is the working copy.
- Do not push. Keep user-owned `.DS_Store`, `.idea/`, and staged `scripts/__pycache__` untouched and out of commits.

## Architecture choice

Use three small deterministic contracts integrated with the existing scorer and phase validation:

1. A pairwise kit compatibility contract.
2. An interval-based finalist stability contract.
3. A structured factual evidence provenance contract.

Reject an instructions-only solution because all three failures already happened despite prose guidance. Reject a generic compatibility graph or rules engine because P1 needs bounded pairwise checks, not a new product-modeling platform.

## P1-2 — Kit compatibility

### Input model

A scored kit may name `component_ids` and a `compatibility_contract`. The contract names the checks required for this category and records each pairwise check with:

- check ID and kit ID;
- left and right component IDs and exact identities;
- semantic fields being compared;
- relation: numeric limit, range containment/overlap, exact match, or set/protocol overlap;
- values and units from both sides;
- source and evidence status for both values;
- whether the check is required for recommendation.

Category-specific requirements decide which checks are mandatory. The runtime must not assume that current, voltage, or protocol applies to every product category.

### Evaluation

- `incompatible`: at least one required derived comparison is false.
- `unknown`: no required comparison is false, but at least one is missing, incomparable, conflicted, or lacks resolved evidence.
- `compatible`: every required comparison is resolved and true.

An approved-list or same-manufacturer statement may be recorded as one check. It never replaces other required derived checks. Same-brand is not automatically compatible.

### Decision effect

- Compatibility never changes the score of an individual component.
- An incompatible kit remains visible but receives no recommendation/finalist rank.
- An unknown kit remains visible in `needs_compatibility_research` and receives no recommendation/finalist rank unless the buyer explicitly accepts that named uncertainty.
- A compatible kit proceeds to ordinary scoring and finalist stability.
- The existing shortlist artifact gains a separate kit-compatibility table. No universal new project document is added.

### Real defect reproduced

One Deye SE-F5 Pro-C battery supplies 100 A while the Deye 6 kW inverter requires 135 A. The pair must not be reported as a fully capable 6 kW kit. The test also covers voltage-range and protocol checks and proves that all component models remain visible.

## P1-4 — Finalist stability

### Remove the current threshold

Delete the universal `FINALIST_UNRESOLVED_WEIGHT_LIMIT = 0.20` blocking rule. Unresolved weight remains a useful displayed diagnostic, not the decision rule.

### Separate comparison score from epistemic range

The current midpoint/imputation may remain for provisional comparison. Finalist readiness uses a separate feasible score envelope:

- a resolved value contributes its resolved interval;
- an unresolved value contributes the full feasible utility range from the criterion unless evidence provides a narrower justified range;
- an imputed point such as `40` is not treated as proof that the true value is exactly `40`.

### Membership and rank

The scoring input records the finalist count chosen by the buyer. For every eligible, compatibility-ready option, calculate:

- best possible rank;
- worst possible rank;
- whether it is certainly inside, possibly inside, or certainly outside the finalist set;
- whether its order within the set is stable or overlaps another option within the agreed materiality rule.

`finalist_rank` exists only when membership and order are stable. Otherwise the option remains visible with `finalist_rank_range`, the blocking criteria, and the smallest useful research action.

If the buyer has not chosen finalist count, no definitive finalist membership is claimed. The output asks for that decision instead of inventing a default.

### Required cases

- Several unresolved criteria, each at or below 20%, can jointly make membership unstable.
- One unresolved criterion above 20% does not block when its full feasible range cannot change membership or order.
- Resolving the decisive facts restores a stable finalist rank automatically.
- The real 51.7% PowerHaus/Felicity gaps remain provisional for the correct reason: their feasible ranges cross the finalist decision boundary.

## P1-3 — Factual evidence provenance

### Criterion requirements

Every scoreable factual criterion in the current contract declares:

- accepted identity scope: exact SKU, generation, or family;
- accepted source types;
- required measurement/context fields;
- whether document revision and exact location are required.

These requirements are category-specific. For cycle life they can include temperature, C-rate/DoD, and end-of-life threshold; they are not imposed on unrelated criteria.

### Value provenance

A resolved factual value records:

- source type and source reference;
- checked date;
- claimed model/SKU/generation;
- document revision;
- page, table, row, diagram, or other exact location;
- required measurement conditions;
- competing claims and their dispositions.

The scorer validates structure and identity consistency. It does not pretend to read the source or prove that a cited page supports the claim.

### Decision effect

- Wrong identity scope, missing required conditions, missing required location, or unresolved revision conflict turns the scoreable value into `unknown` or `conflicting`.
- The original claim remains visible in evidence gaps.
- Experience criteria continue to accept properly labelled anecdotal evidence.
- Legacy evidence metadata is accepted only under the legacy contract and is reported as provenance-unmeasured; new/current-schema projects cannot silently fall back to it.

### Required cases

- A retailer's `8000 cycles` without conditions cannot beat a manufacturer value with stated conditions.
- A number from the Victron 48/3000 row cannot score the 48/8000.
- A clearance for parallel inverters cannot silently become a single-unit requirement.
- Conflicting 2024 and 2026 document revisions remain conflicting until resolved.

## Files and boundaries

Expected focused changes:

- New `scripts/_compatibility_contract.py` for pairwise evaluation.
- New or extracted `scripts/_evidence_contract.py` for factual provenance validation.
- `scripts/score_options.py` for orchestration and output only; avoid adding another large block of domain logic.
- `scripts/_finalists.py` or a focused new finalist helper for membership/rank envelopes.
- Existing phase/gate module only where needed to prevent an unready kit from reaching a recommendation.
- Existing shortlist, evidence, and decision-contract templates; no new universal artifact.
- `SKILL.md`, `references/scoring.md`, `references/workflow.md`, and `references/project-structure.md` only for concise routing and maintained contracts.
- One focused acceptance module per P1 item plus real-project measurements registered in `_pipeline_acceptance.py`.

Do not modify discovery, route-report schema, agent brief, merge, census, or back-test behavior unless a failing no-regression test proves a direct integration defect. Any such finding stops the current task for a scope decision.

## Test and delivery strategy

Each item is a separate RED-GREEN cycle and separate commit:

1. P1-2 compatibility.
2. P1-4 finalist stability.
3. P1-3 provenance.
4. Full P1 verification without a behavior change commit unless verification exposes a regression.

For each item:

- write the minimal behavioural test first;
- run it and confirm it fails for the missing/wrong production behavior;
- implement only that item;
- run its focused tests and related regression group;
- run the relevant measurement on the completed third project;
- inspect the commit file list before committing.

Final acceptance:

- all focused P1 tests pass;
- the current full canonical suite passes on all configured real projects;
- the targeted discovery/no-regression suite passes;
- corrected census recall stays at least 47/97 and raw replay remains diagnostic-only;
- three modes, two primary routes, supplemental routes, and four lanes remain intact;
- no discovered model disappears because of unknown compatibility, evidence, or score;
- no user-owned service files enter a commit;
- no push is performed.
