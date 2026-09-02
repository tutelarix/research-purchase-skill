---
name: research-purchase
description: "Use when choosing a physical product, discovering models or SKUs, narrowing a shortlist, comparing new or used options, or deciding whether a costlier upgrade is worthwhile. Applies to appliances, outdoor equipment, tools, vehicles, furniture, and electronics. Do not use for repairs, sale valuation, market share, SaaS, statistical or AI model selection, or financing an already chosen product."
---

# Evidence-first purchase research

Help the user decide. Research, verify, calculate, and explain. Keep gaps visible. Do not order or pay without separate authorization.

Resolve relative paths from this skill directory.

## Start with a short dialogue

1. Reply in the language of the user's first substantive message unless they choose another. Localize reports and buyer-facing project notes while keeping stable machine IDs in English. Keep `90 — Agent workspace` English. Read [modes and language](references/modes-and-language.md) before the first reply.
2. If the product or category is not named, ask for it first. Ask whether to work in chat or create project files. If files are wanted, obtain the exact folder and general approval for the write package; a missing folder never blocks intake. Record the project language.
3. **The buyer never sees a machine identifier.** Offer every option by its name in his language plus one line on what it means; the identifier goes in the record. Depth, research mode, criterion levels alike.
4. **Ask, never assume:** budget, country and market, new or used, his experience with the category, body or space dimensions, use scenario, running costs.
5. **Teach before asking.** Before the first criterion question, give the orienting briefing: the classes, the 5–7 axes they differ on, and **a paragraph under a `###` heading per axis** — what it is, how it changes the owner's life, the normal range, what you give up either way. No models. End with the price picture; this replaces a separate niche pre-analysis.
6. Then ask in 3–4 groups: scenarios, market, timing, new/used, depth. Budget is **two numbers asked after the briefing** and stepped by the distribution it showed — the comfortable limit, and the absolute ceiling above which you do not look.
7. **Never ask the depth question without the cost table**: per level, the interview groups, enumeration surfaces and brands to triage, and what it may miss.
8. Show the research modes and record the choice before discovery. Pass the intake gate.
9. **Questions and explanation first, then criteria and the research plan, only then models.**
10. Treat research depth and artifact profile as separate choices; default them to the same label.
11. If the user says “I don't know yet,” record the item as open, propose a labeled working hypothesis, and schedule it for confirmation before it affects eligibility, scoring, or a list cut.
12. Ask each criterion as **one scale, not two questions**: levels weakest to strongest, and below which one do we not go. Never a binary choice; every eliminating rule needs its own criterion-specific confirmation. Follow [scoring](references/scoring.md).
13. **A criterion is a number the maker publishes**, never the buyer's body — tent height, seat height, clearance.

## Run the decision workflow

1. **Decision contract.** Record scenarios, budget bands or open budget hypothesis, comparison currency, market scope, requirement types, exact model/SKU unit, evidence rules, artifact profile, delegation, and gates.
2. **Discovery.** After the intake gate, run `sync_agent_brief.py`; dispatch only its current brief with assigned catalog, retail, experience, and adjacent lanes. Read [route report schema](references/route-report-schema.md) before dispatch. Routes return JSON; validate them and pass `--check-binding-only` before the writing merge.
3. **Coverage and iterative narrowing.** Follow [evidence and coverage](references/evidence-and-coverage.md), then show inventory, gaps, and preliminary profiles before the user chooses list size and composition. After viewing real options, record new attractions, irritations, or needs in an append-only round. Reopen only affected phases; a new scoring criterion needs approved criteria and weight versions.
4. **Canonical evidence.** Agree category fields and shapes before a material cut. Keep tuples raw unless axes are labelled. Score facts only when their versioned contract in [scoring](references/scoring.md) passes; keep weaker claims/conflicts explicit. Map differentiating features to a criterion or capped `residual-bonus`. Show the table.
5. **Preferences and scoring.** Confirm criteria, value functions, materiality threshold, uncertainty mode, and weighting method before ranking. Every value function carries a **shape the buyer chose**, breaking at the level he already named. **No number removes a model until he confirms that number**, shown the class conventions first: a deferred threshold only ranks, a named blocker is never softened, and a rule that removed a noticeable share shows what it removed. `standard` and `full` need approved weights and a preserved base ranking; the agent never skips scoring on its own.
6. **Profiles and finalists.** Score components separately; rank a kit only after pairwise checks pass or the buyer accepts a named unknown. Keep every kit visible. Claim finalist membership/rank only when feasible intervals cannot change the chosen cutoff/order; unresolved weight is diagnostic. Profiles are buyer-edited drafts; he chooses their count after seeing each size's cost. Show price, contributions, uncertainty, rank range, and profile.
7. **The buyer leads the narrowing.** Show, he asks a change, recompute, show again — each turn a round; discard by a feature, add more, research deeper are equal, and **a feeling is a legitimate reason to discard**, kept in his words. **Name the selection rule before the resource is spent**: a list not assembled by score is not numbered consecutively and says what built it.
8. **Deep research and decision.** Cover separate video and written evidence routes for every finalist, keep experience labelled narrative, write availability nobody could confirm as exactly that with where he can check it, and deliver localized cards with primary/backup choices, switch conditions, risks, and an acceptance checklist.

**Order of work; see [workflow](references/workflow.md).** Close each phase with `close_phase.py` as you finish it, artefacts first — every seal, digest and gate check runs only over closed phases. No value function or weight before `inventory-freeze`. Owner impressions, when criteria, belong to E3. **Compare models, not one second-hand item**: give an inspection checklist, never report one checked.

Use the phase details in [workflow](references/workflow.md). Compress phases in `quick`; do not omit factual uncertainty or user ownership of the choice.

## Control evidence and search effort

- Distinguish verified fact, testimony, inference, anecdote, conflict, and unknown so the recommendation shows what can change.
- Build the brand list from the buyer's market before any open search: the national aggregator, the national distributor, then the two largest national retailers. E1 requires all three classes, accessible, and names any it lacks; only then go international, across US, UK, DE, IT, PL plus the buyer's market, asked once at intake. When a trail leads outside that set, enumerate that brand's own catalogue, not that country's market.
- Record every model named in a source a route read in `mentioned_models`. The merge promotes it as a lead — unchecked, no band, no coverage credit — into the data queue. A name the route found and had nowhere to put is how pilot 3 missed the tent the buyer chose.
- Use official sources for identity/specifications, sellers for price/availability, and independent tests/forums for measured behavior and experience. Rating without review count is not quality evidence.
- For an image-only fact, verify the exact SKU, label, unit, and meaning; do not infer an unlabeled value from pixels or perspective because the result is not auditable.
- For one unresolved model/fact, allow a primary pass, an independent pass, and at most one genuinely new targeted delta. Then ask for targeted user help or record `pending-verification`, accepted uncertainty, or exclusion so one model cannot consume the whole research budget. That budget is named in a unit before it is spent — sources per object, times the number of objects — and changing it in either direction is a new decision.
- Report channels, dates, access limitations, and remaining gaps instead of claiming market completeness.

## Preserve user control

Read [decision log](references/decision-log.md) before the first decision or conflict. Use `D-###` for user decisions and `CF-###` for contradictions. Agent proposals and quotations from agent-assisted documents are not user authority.

For `quick`, use three bundled gates: (1) scope/criteria/files, (2) candidate set plus narrowed-list composition, and (3) profile-based recommendation plus final choice. For `standard`/`full`, also pause for inventory freeze, scoring-model approval, final-list composition, and final recommendation. Do not ask twice about an active decision. Payment remains separately authorized in every depth.

**Propose, then do.** Before searching and before changing documents, name what you are about to do and wait for an answer. **A conditional or thinking-aloud remark is not permission** — "maybe we could look at X", "I'd probably pick between these two" — and neither is silence. Ask for the word.

Use the bounded-review protocol in [multi-agent protocol](references/multi-agent.md). Reopen a completed phase only for evidence that can change eligibility, a list, or the recommendation.

## Keep project artifacts proportional

Before creating, localizing, linking, or validating files, read [project structure](references/project-structure.md). Use only the approved artifact profile and applicable agent-mode notes. Localize buyer-facing filenames before writing cross-note links; keep technical workspace filenames English, preserve hidden IDs, and use the exact `NN — <name>.md` separator (space + em dash U+2014 + space).

Write for a human: lead with the conclusion, decision impact, user choice, and next action. End every substantive workflow message with 1–3 plain-language sentences covering current understanding, user input, and next action. Keep one home for each fact; crystallize notes instead of copying dumps.

## Load resources only when needed

- Read [modes and language](references/modes-and-language.md) at startup.
- Read [workflow](references/workflow.md) before phase planning or a gate.
- Read [decision log](references/decision-log.md) before decisions/conflicts.
- Read [evidence and coverage](references/evidence-and-coverage.md) before discovery or coverage claims.
- Read [scoring](references/scoring.md) before classifying requirements, treating features, weighting, PAPRIKA, or ranking.
- Read [route report schema](references/route-report-schema.md) before routes start, before any merge, and before correcting or repairing a census.
- Read [multi-agent protocol](references/multi-agent.md) before delegation, briefs, or multiple passes.
- Read [project structure](references/project-structure.md) before file creation, localization, linking, or validation.
- Read [platforms](references/platforms.md) only for installation or transfer between OpenAI and Claude.
- Read [video evidence route](references/video-evidence-route.md) before promising, planning, or reporting video evidence.
- Never write a project-specific script. The bundled ones own their acts: `init_project.py` and `new_user_note.py` create notes, `build_category_table.py` builds the buyer's table, `validate_route_report.py` and `merge_route_reports.py` produce every canonical census (corrections included), `normalize_route_report.py` repairs a report, `backtest_registry.py` back-tests, `ahp_weights.py` and `score_options.py` weight and score, `validate_project.py` validates, `close_phase.py` and `reopen_phase.py` move phases, `write_video_launcher.py` gives the buyer the video route as a double-clickable file (never the `.sh` itself), and `cleanup_project.py` clears up at the end. Read the reference above that owns the act before running one; each carries the flags, the refusals and the failure modes.
