# Multi-agent and bounded-review protocol

## Roles

- **Coordinator:** owns user dialogue, decision log, canonical facts, gates, the agreed preference model, one base calculation, and final synthesis. Coordinator is a role, not necessarily a separate agent, and may be one of the research agents.
- **Route A / Route B:** receive assigned discovery lanes rather than fixed conclusions.
- **Verifier:** checks only material differences after reconciliation. It is a bounded pass, not a third full discovery.

The user owns normative decisions: scope, requirement types, criteria, weights, list sizes/composition, accepted uncertainty, and final choice.

## Versioned brief

Give every route the same brief version: scope, exact comparison unit, market, confirmed hard constraints, soft preferences, depth, evidence rules, lane assignment, tool/access limits, search budget, and required result fields. Assign all four lanes across the available agents: `catalog`, `retail`, `experience`, and `adjacent`. A route may flag a scope problem but cannot silently change it.

The coordinator runs `sync_agent_brief.py` after the intake gate and sends the generated contract unchanged. A route copies its `Brief ID`; it never invents or edits one. An approved change to scope, depth, mode, budget, or minimum route assignment requires a new generated contract and new reports under its ID. Finding an additional model is not a scope change: keep it in the current report or a supplemental route under the same current brief, so late discoveries expand the census rather than disappear.

The route union covers six query families: `category-synonyms`, `use-scenarios`, `buyer-circumstances`, `feature-terms`, `brands-families`, and `market-retail`, plus the buyer's exact wording when supplied. These are obligations, not shared strings. Independent routes derive different concrete queries from the same brief and record the family beside each query; the coordinator checks the union before freeze.

## Isolation modes

In `true-independent`, do not expose one route's candidate list, rankings, or conclusions to the other before both production passes finish. Shared user decisions and brief facts are allowed. In `sequential-rederivation`, the same model must restart route B from the original brief and independent channels without consulting route A's candidate list until reconciliation. Label the limitation. In `single-pass`, do not pretend a second route existed and do not create B/joint artifacts.

## Reconciliation

The coordinator compares inventories, exact SKUs, discovery lanes, evidence statuses, exclusions, and differentiated features. A candidate found in only one lane triggers a neighbor check, not an automatic full rerun. Verify only disagreements that can change eligibility, profile representation, narrowed/final-list membership, or the recommendation.

## Bounded review

Allow one production pass per route, one reconciliation, and one targeted delta per material issue. A second delta requires a genuinely new source or changed scope. After the per-fact search budget is exhausted, ask the user for targeted help or a treatment decision.

Do not let agents repeatedly review the same notes for formatting. The coordinator validates structure once per material write package and crystallizes oversized notes. Reopen a phase only for decision-changing evidence.

## Handoff format

Each route returns a compact structured handoff. Same-scale continuation requires the shared contract fields below; otherwise return a facts-only handoff or an explicitly separate scale:

- `brief_id`, route, and `lane_id`;
- common `weight_matrix_id` and `criteria_value_function_version` when scores are supplied;
- brief version, route owner (`isolated-agent`, `cross-system-ai`, `human`, or same-model rederivation), completed lanes, sources with dates, candidate/model IDs, fact statuses, open gaps, last stable gate, and one next bounded action. Another system must be able to continue from canonical notes without hidden chat history.
- `new_skus`, `evidence_status`, and `eligibility_unknowns`;
- `conflict_ids` (`CF-###`) and `coverage_gaps`;
- channels checked, access method, date, and limitations;
- exclusions with rule and evidence;
- differentiating features;
- the single highest-value next check.

The coordinator conducts the user's AHP/PAPRIKA dialogue, shows the resulting model, and freezes one confirmed `weight_matrix_id`. All routes use it for comparable results. Route-specific weights require a `scenario_id` and remain a separate sensitivity scenario; never merge different matrix IDs into one base ranking.

Routes can recommend research actions but never log `D-###` on behalf of the user.

## Finalist deep-research routes

For every finalist and material reserve, separate evidence by medium because each reveals different failures.

- **Video route:** exact generation/SKU, real behavior, demonstrations, direct comparisons, long-term use, comfort/quality impressions, and experience/character. Label each claim as measurement, demonstration, reviewer opinion, advertising claim, or personal impression.
- **Written route:** written comparisons, independent tests, forums and owner communities, long-term reports, recurring failures, service/parts, repeated complaints, satisfaction/regret, and ownership costs.

Each applicable route ends `checked`, `gap`, or `not-applicable`, with reason and date. In `true-independent`, use isolated routes. In `sequential-rederivation`, cover both from the original brief and disclose that the passes were not isolated. In `single-pass`, one coordinated pass may cover both evidence types but must not claim independence. The coordinator gets one targeted delta per material issue with a named new source; `coordinator-broad` is never a valid third route.
