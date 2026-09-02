<!-- research-purchase:id=shortlist -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — robustness and shortlist

Calculation scale: 0–100. User-facing display: 0–10.

In `quick`, keep `Eligible`, `Pending verification`, `Excluded`, `Profiles for user choice`, and `Agent recommendation`. Delete the detailed robustness/finalist sections when they do not change the choice. If scoring is not useful, omit score columns and compare verified profiles without fabricated numbers.

<!-- research-purchase:section=scoring-skip -->
## Quick-profile scoring exception

Only the user can approve skipping numerical scoring after seeing a profile-based comparison.

| Decision | Reason | Profile comparison location | Status |
|---|---|---|---|

## Approved narrowed list

- Full inventory size:
- User-approved size/range after discovery:
- Actual assessed count:
- Narrowing decision ID:

## Eligible base results

- Base `weight_matrix_id`:

| Rank | Finalist rank | Model/SKU | Product class | Price | Currency | Delivered cost | Price utility 0–10 | Base score before uncertainty penalty | Penalty | Base score low | Base score mid | Base score high | Unresolved weight (diagnostic) | Decision interval | Decisive unresolved criteria | Needs confirmation | Weight-rank range | Finalist membership | Finalist rank range | Finalist order stable | Status |
|---:|---:|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|---|---|---|

Sensitivity scenarios use a `scenario_id` and a separate score column or section; never merge different matrix IDs into one base ranking.

## Rank spot-check from the scorer output

After every recompute, copy the scorer's `rank_spot_check` rows for `top`, `middle`, and `bottom` and compare their IDs and low/mid/high scores with the displayed table. This is an inspection of actual output rows, not a second calculation.

| Position | Result index | Model/SKU | Score low | Score mid | Score high | Checked against displayed row |
|---|---:|---|---:|---:|---:|---|

<!-- research-purchase:section=ranking-history -->
## Ranking history after preference changes

Never overwrite a ranking the user has already reviewed. Put the base and every revision side by side or link their preserved matrices.

| Run ID | Role: base / revised | Criteria version | Weight matrix ID | Trigger decision ID | Changed criteria/weights | Result location | Rank/conclusion change |
|---|---|---:|---|---|---|---|---|

## Pending verification or targeted research

| Model/SKU | Provisional rank if eligible | Unknown hard requirements | Uncertain criteria | Analogy basis / interval | Penalty or interval-width contribution | Next check |
|---|---:|---|---|---|---:|---|

<!-- research-purchase:section=rejection-log -->
## Excluded

A blocker removes the model from the list; it does not make it disappear. Every removed model stays readable here with the constraint that removed it and the evidence that failed, so the buyer can see the price of his own rule and keep it, change the number, or make a named exception.

| Model/SKU | Failed hard constraint | Evidence | Return condition |
|---|---|---|---|

## Robustness and equivalence

- Stable leaders / overlapping intervals:
- Rank reversals and top-1/top-3 flips:
- Out-of-range values and unresolved uncertainty:
- Materiality threshold (default 0.3/10 unless changed):

| Anchor / leader | Models/SKUs | Reason: gap-within-materiality / overlap-from-unverified | Highest-value facts to check | What actually differentiates them |
|---|---|---|---|---|

- User comment on practically equal group:
- Boundary check: check the pair that crosses the proposed boundary; anchor groups are presentation, not proof that adjacent groups differ materially.
- Next step chosen: verify / narrow with current evidence / revise criteria
- `interval_equivalence_evidence`: explain each leader group formed by interval overlap and name the highest-value facts that could separate it.
- Provisional basis IDs (`H-###`), if any:

<!-- research-purchase:section=profile-draft-review -->
## Profile draft the buyer edited

Profiles are shown as a draft with where each one came from, and the buyer renames, merges, discards or adds before they select anything. Fill this before the profiles are used to assemble any list.

| Profile | Where it came from | Buyer action | Decision ID |
|---|---|---|---|

Buyer action is one of `kept`, `renamed`, `merged`, `discarded`, `added`.

## Profiles for user choice

Category format: `utility → weighted contribution / maximum contribution`. Use actual top-level groups and show their weights. For more than six groups, put category columns in a synchronized matrix below.

| Profile | Model/SKU | Primary/backup | Total 0–10 | Price | Currency | Price utility | Category 1 | Category 2 | Category 3 | Key advantage | Main trade-off | Evidence/robustness | User choice |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---|---|---|---|

- Target profile count: 3–5
- [ ] Category contributions sum to the total within rounding

<!-- research-purchase:section=finalist-count-choice -->
## How many finalists, and what each one costs

How many finalists is the buyer's question, not the agent's. Show at least two sizes with what each costs in sources and in hours, and record which one he chose. Ask before the list is built.

| Size | Sources per finalist | Hours | Selected | Decision ID |
|---:|---:|---:|---|---|

<!-- research-purchase:section=list-assembly-rule -->
## The rule this list was assembled by

Named before the research budget is spent, not after the buyer notices a gap. Rule is one of `score`, `profile`, `user-request`, `mixed`. A list assembled by anything other than `score` is not numbered consecutively, because consecutive numbers read as a ranking and this one is not.

| Rule | Size | Named before spending | Decision ID |
|---|---:|---|---|

The same applies to the research budget itself: when a vague instruction becomes a concrete split, show the split before spending it.

<!-- research-purchase:section=kit-compatibility -->
## Kit compatibility

Compatibility belongs to the complete kit, not to the individual component scores. `Compatible`, `Incompatible`, and `Unknown` contain the required check IDs. An incompatible kit stays visible and never enters the final list. An unknown kit needs either more research or a buyer decision accepting that named uncertainty.

| Kit | Components | Required checks | Compatible | Incompatible | Unknown | Recommendation status | Accepted uncertainty decision |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=final-list -->
## Final list for deep research

- Assemble a score-based list from `finalist_membership=certain`. Use `finalist_rank` only when order is stable; `possible` stays visible with its rank range and decisive research rather than being silently cut.
- Default shortlist size: 8–10.
- Keep at least one representative of every relevant profile; expand beyond 10 when required.
- State the Product class for every profile and surface any multi-class leader group.
- Agent recommendation and reason:
- User's desired size/range:
- Actual size:
- Backup retained:

| Model/SKU | Composition | Profile | Role | Why retained | Deep check needed | User approved |
|---|---|---|---|---|---|---|

- Final-list decision ID:
- Accepted uncertainty/risk decision IDs:

If an enabled `non-functional-constraint` is `conflicting`, open `CF-###`; it does not automatically exclude the model. Show it before the finalist list is frozen and retain 1–2 additional finalists until resolved.

## Agent recommendation

- Primary profile/model:
- Backup profile/model:
- Premium justification:
- Switch conditions:
- Evidence limitations and unresolved risks:
