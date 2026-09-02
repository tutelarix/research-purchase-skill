# Decision workflow and gates

Use this phase order. A gate is a user decision, not a formatting checkpoint. In `quick`, phases may share a conversation checkpoint, but their technical closure remains ordered and separately validated. Numerical scoring may be skipped only through an explicit user decision after a verified profile comparison; deep research may be skipped when the user accepts that scope.

## E0 — Intake and niche pre-analysis

**Done when:** scope, two budget limits, depth, mode, criteria menu, process map, and intake gate are confirmed.
**User sees:** briefing, cost table, choices, hypotheses, and the plain-language process.
**Internal only:** IDs, artifact profile, capability record, hypotheses, and gate state.

Scale intake to depth: keep `quick` to 3–4 question groups, allow a compact second pass for `standard`, and use a fuller checklist for `full`. Cover the product, scenarios, market/timing/new-used scope, budget structure, desired depth, project-file mode, apparent must-haves, and any origin/reputation/service-region/ethical/environmental non-functional fields to enable. Show a checkbox menu for reliability, product age, service/parts, resale, appearance/emotional fit, and physical fit/installation; add category-specific items and mark criteria that can only emerge after viewing as `later-viewing`. Then summarize product classes, price segments, trade-offs, risks, overlooked needs, and an initial criterion tree. Label current market claims and hypotheses. Record every “I don't know yet” as an open item, propose a labeled working hypothesis, and state the phase before which it must be resolved.

**Gate:** user confirms scope; the comfortable ceiling and the absolute maximum -- both of them, neither optional -- plus the exploration band (the agent may propose +30-50%); requirement classification and non-functional activations; depth, agent mode, cadence, and file package. Above-budget discovery stays visible until a separate user-approved price cut. Record the numerical depth plan, route-B owner, forgotten-criteria menu, and first storage checkpoint, then pass `validate_project.py --gate intake-review`. When files are active, update state and canonical notes after every later gate before starting the next phase.

**Order is the contract, not a preference.** Questions and explanation first, then criteria and the research plan, and only then models. The package enforces both ends: `close_phase.py` refuses to close a phase whose predecessors are still open, and the E1 brand-enumeration gate raises `intake-not-closed-before-enumeration` while E0 is open, so enumeration cannot begin before the buyer has answered. Everything between those two ends is instruction.

**Teach before asking (the orienting briefing).** Write it into the buyer's intake note under `orienting-briefing`, before the budget question and before the first criterion question: the classes this product comes in, the five to seven axes they differ on, and one `###` block per axis carrying a paragraph — what the axis is, how it changes life for the owner, what range is normal in this class, what you give up choosing towards either end — then the price picture. Name no models: this teaches the space, it does not propose anything in it. The intake gate checks the shape it can check — that the section exists, that it covers at least five axes, that each is a paragraph rather than a label, and that the budget question follows it — and cannot judge whether the paragraphs teach anything. That part is on the writer.

**Budget is two numbers.** The comfortable limit, above which the price starts to hurt, and the absolute ceiling, above which the buyer does not look at all. Ask after the briefing and step the options by the real price distribution the briefing showed, not in equal increments. A contract that records neither is reported by name.

**Never put the depth question without its cost table.** Show all three rows with planned interview groups, enumeration surfaces, brands to triage, and likely omissions; the gate refuses a row whose numbers are missing.

**Multi-select stays.** Where an answer can legitimately be several things — the commonly-forgotten-needs menu is the worked example, with `include`, `exclude`, `later-viewing` and `not-applicable` per row — offer it as multi-select. The buyer called that form convenient, and it is recorded as a pattern rather than left to chance.

**Say what the whole process is, once the depth is chosen.** Write one paragraph in the buyer's language under `process-map`: the stages, what the buyer does, and which decisions are theirs. Use no phase codes or internal identifiers. The intake gate refuses a stub or a map placed before the briefing.

## E1 — Decision contract and brief

**Done when:** the exact comparison unit, scope, budgets, evidence rules, routes, and current generated brief agree.
**User sees:** what will be searched, where, at what depth, and with which limitations.
**Internal only:** Brief ID, route ownership, lane obligations, machine fields, and binding checks.

Define the exact comparison unit (model, SKU, generation, package), coverage scope, evidence rules, artifact profile, roles, search budgets, and gates. Version the brief. Do not let agent routes silently reinterpret it.

After the intake gate passes, run `python3 scripts/sync_agent_brief.py --project <folder>`. It writes the verified dispatch contract to `state` in `quick` and to `agent-brief` in `standard`/`full`; no discovery route starts unless the command succeeds. Re-run it after any approved change to scope, depth, agent mode, search budget, or route assignment. That change creates a new `Brief ID`: keep reports under the old ID immutable and dispatch new work instead of mixing or rewriting them.

For hard constraints, split the user's confirmed wording into atomic source items in the decision log and map each hard row one-to-one. An agent inference or technical operationalization not separately confirmed remains a hypothesis: it may be discussed, but it cannot exclude products or filter census. One blanket decision never authorizes additional hard rows absent from its source items.

## E2 — Discovery and coverage

**Done when:** route union, promoted mentions, inventory, gaps, profiles, and the inventory-freeze gate are current.
**User sees:** the full model list, source spread, unchecked areas, route-only finds, and preliminary profiles.
**Internal only:** route JSON, census IDs, aliases, producer seals, metrics, and reconciliation records.

Start with E2.0: enumerate manufacturers before product queries from at least three different surface types, two markets, and one non-local market. Deduplicate them into the canonical inventory brand table; every brand remains visible as `relevant-models-found`, `no-models-in-class`, `unchecked`, or `channel-unavailable`. A negative `no-models-in-class` status requires a named source.

For schema 4, agree the category boundary before E2 census. It defines the unit and does not apply buyer requirements. Use listing-tile/catalogue-facet category and capacity fields to prioritize effort: exhaust the target band, sample adjacent bands, retain near misses, and account for unnamed OEM volume as one decided segment. Merge route output only through the shipped route-report pipeline.

Then run E2.1 only for brands marked `relevant-models-found`. Open at most one official catalogue page per brand, preferring the confirmed buying market and labeling any global fallback. Record every terminal catalogue state and every visible model row including generation. Use a numeric model-count claim only when the catalogue itself publishes it; otherwise write `not-published` with a reason. Report how many enumerated catalogues had an independently published claim. A blocked catalogue stays in the denominator and never becomes a fake model.

E2.1 is a census before it is classification. Its search logs must show `Constraint IDs applied = none`; never search only for products that already pass hard constraints, budget, materials, construction, or preferred features. Copy every visible model in the broad class, then apply boundaries and constraint verdicts to those recorded rows. If no independent catalogue total is published, finish pagination and cross-check one second catalogue-like surface. A relevant inaccessible brand follows the bounded fallback chain in `evidence-and-coverage.md` and blocks E2 until resolved or explicitly removed from scope by the user.

The `none` field records what the route claims it did; it does not prove the absence of filtering. Present declaration status separately from objective coverage checks. Each route also records its surfaces, pages/partitions, unique models, duplicates, elapsed time, available token usage, and stop reason before E2 closes.

Classify after enumeration, not while deciding what to copy. First agree a categorical hard-constraint boundary map (`B-###`) with accepted, excluded, and edge source labels. A conditionally accepted label records `label=>required same-source contrast`; its evidence token is `H-###@B-###=label+contrast:required contrast`. For every model, record each hard product result as `H-###=pass` or `H-###=fail` plus the boundary evidence token from the linked source; use `unchecked` when the source does not resolve the class. Only then assign `in-class-candidate` or `out-of-class`. Historical model rows created before the boundary-evidence column remain visible as `unchecked`; preserve an old verdict only in the note as unverified history. They cannot satisfy target readiness. Reconcile every evidenced in-class model into candidate inventory, preserving an existing ID on an unambiguous identity match. Assign each new candidate a research priority: `target`, `watchlist`, or `not-prioritized`. Priority limits E3 effort but never silently removes an above-budget or low-preference option. A target without a matching evidenced model row is not ready for E3. Report all metrics under `model_metric_semantics: boundary-evidence-v1`: total model rows, class-evidenced versus without-class-evidence rows, class-evidenced candidate delta and matched-existing count, all three evidenced priority deltas, both coverage levels, and the last triage batch yield. Do not reuse pre-boundary raw counter names for evidence-scoped values. Visible unchecked models use the freeze-gaps decision/hypothesis path rather than disappearing or blocking unconditionally. If the yield row is missing, present the validator warning instead of hiding the omission. In a multi-brand run, the small-delta review signal uses the new evidenced `target` count rather than the raw catalogue count; two expected discoveries alone do not prove completion.

Then assign the `catalog`, `retail`, `experience`, and `adjacent` lanes across the approved routes. Across their query-log union cover `category-synonyms`, `use-scenarios`, `buyer-circumstances`, `feature-terms`, `brands-families`, and `market-retail`; ask once for the buyer's own wording. Independent routes choose different concrete queries. Reconcile `A ∪ B`, `A − B`, and `B − A`, then do one gap search. In `single-pass`, record all four lanes in one register. Report access limitations and candidates rather than claiming market completeness.

When reports return, validate each one and then run `merge_route_reports.py --check-binding-only` over the complete report set. Only a passing preflight proceeds to the writing merge. Do not omit or rewrite a stale report to force a pass: re-run its route under the current brief. Supplemental routes and their additional models remain part of the merge.

Define a preliminary profile before scoring as a group sharing 2–3 decision-relevant traits, such as full-height/two-room, compact freestanding, or low-weight. **Gate:** show the full inventory, brand and catalogue coverage fractions, unavailable/unchecked catalogues, candidate delta, open gaps, and these profiles. The user chooses the narrowed-list size/range and composition. Inventory freeze means the user reviewed this report, the structured coverage-contract snapshot is saved with a non-empty `Freeze basis ID` and ISO date, open gaps and their actual `D-###`/`H-###` basis record are visible, and `validate_project.py --gate inventory-freeze` passes. Snapshot metadata is always disclosed by the validator, even when the current contract is identical. Any newly discovered eligible candidate or structural change to market, new/used scope, product class, model years, channels, price band, or hard product constraints reopens the gate. Do not begin scoring or narrow until coverage is closed again.

**A candidate list may not come from one surface.** Record where each candidate was first seen. The freeze refuses one surface supplying more than four fifths of five or more candidates, or a blank first source. Repair this by enumerating a second surface type and reconciling, never by relabeling provenance.

Before this gate, ask once whether the buyer has an earlier registry/list for explicit back-testing and record either the supplied registry or a confirmed `none-exists`. Do not search adjacent folders. Validate every route-report declaration, merge through the shipped command, and make unnamed volume explicit as `none-found` or canonical segment rows.

When the buyer authorizes a correction to the census — a row that names a range, two rows that are one product — express it as a corrections file and re-run the merge with `--corrections`; see [route report schema](route-report-schema.md). Hand-editing the inventory breaks the producer seal and rewriting a route report falsifies evidence. Only positive evidence may remove a row: a row an agent searched for and failed to find becomes a gap or an `unconfirmed` mark, never a deletion.

## E3 — Canonical evidence and features

**Done when:** agreed category fields, exact-source facts, review subjects, availability, unknowns, and category-profile gate are current.
**User sees:** the factual table, sources, conflicts, unknowns, and what each missing fact can change.
**Internal only:** evidence statuses, source locations, revisions, contracts, conversions, and conflict IDs.

**An unavailability sentence needs a channel behind it, in prose and in a cell.** Both fact cells and buyer notes need a dated recorded check for the named candidate. Run `validate_project.py --gate availability-review` before any card or plan says something cannot be bought.

**The buyer's table is built in the buyer's language or not at all.** `build_category_table.py` reads the language the state note declares and looks for `table-labels-<lang>.json` beside the technical notes; with no such file and no `--labels`, it refuses to build. Write that file — a JSON object replacing keys of `DEFAULT_LABELS` — before the first table, not after he asks. `--allow-untranslated` overrides the refusal and says so on stderr; a real run taking it has decided to hand him an interface he did not ask for.

**Owner experience is part of this pass, not a later one.** If reliability, recurring failures, build quality, noise, or owner impressions are active criteria, collect them before the list cut. Mark early thin evidence `preliminary`; no evidence stays unknown.

Before a material narrowing cut, agree 10–15 category-specific fields with the user. Collect them for `target` candidates during the existing official catalogue/fact visit, not as a second market-wide crawl. Give every target-field pair a value, explicit unknown, or conflict.

Agree the shape as well as the name. A field that measures more than one thing declares its parts, and each part is then recorded as its own fact with its own evidence; a price declares a `money` part so that the amount and its currency stay two facts. Recording those as one sentence costs the buyer the comparison: it cannot be sorted, ranged or counted. A field that declares no parts stays a plain value, and a project converts one field at a time.

The buyer-facing presentation of that evidence is one generated interactive table, not a Markdown list of pairs. Build it with `python3 scripts/build_category_table.py --project <folder> --output 'NN — <localized name>.html'`; the command reads candidate inventory, canonical category facts, the agreed profile, and current prices, and writes one self-contained HTML file into the project root. Columns, filters and side analytics come from the agreed fields and from the shape of their values, so no category needs its own script. Never hand-write or hand-edit that file: the gate compares its embedded row data with canonical evidence, and an edit that the canonical tables do not carry fails as a divergence. Regenerate with `--force` after every fact change, and read the warnings it prints: a column that sorts as numbers reports how many of its values could be read as one, and a project with no recorded price or no comparison currency is told so rather than left with a column that quietly disappeared. Interface wording comes from `table-labels-<lang>.json` beside the technical notes and the build refuses without it (see the paragraph opening E3); `--labels <path>` names a different file, and `--scores <json>` once E4 exists so scores become columns beside the physical facts in the same table.

Then pass `validate_project.py --gate category-profile-review`. The gate reads the generated table when the project has one and the Markdown `projection=` markers otherwise; a project carrying both is measured on the table, while every surface the buyer can still read is checked for status divergence.

Before spending, state the search budget in its unit: sources per object of research, the number of objects, and the product of the two. Changing it is a new decision in either direction — widening it, and cutting it too, because a search stopped early is models nobody enumerated. The ledger is keyed on stage and decision: a second row for a stage carries a `D-###` that stage has not used before. A row rewritten in place leaves no trace in that table, and the contract's own seal is what makes such an edit visible. Verify decision-relevant facts primary-source-first. Keep `unknown`, `conflicting`, and `pending-verification` explicit. Review differentiating features and decide whether each maps to a criterion, becomes a capped residual bonus, creates a new criterion, or is non-material.

**Gate:** user confirms final criteria, requirement types, which scoring criteria are `required` or `important` for uncertainty penalties, and any new feature treatment. The agent may recommend these classes but cannot assign them as a user decision.

## E4 — Preferences and scoring model

**Done when:** value functions, metric meanings, weights, uncertainty treatment, base run, and process-review gate are approved.
**User sees:** criteria in their words, trade-offs, weights, contradictions, and what the score measures.
**Internal only:** matrices, scorer payload, contract versions, consistency calculations, and run IDs.

**E4 does not open until `inventory-freeze` is closed.** Not one importance question, not one value function, not one row in any E4 table while the list can still grow: a scoring model built on a partial list is a model of a partial picture, and re-deriving it later means re-asking the buyer everything he has already answered. `scoring-model-started-before-inventory-freeze` refuses the pair, and it reads every table E4 owns — the value functions, the weighting result, the scoring-skip and rejection registers, and the buyer's shortlist view.

Build value functions before weights. Use AHP, swing, BWM, PAPRIKA-style checks, or full PAPRIKA as agreed. Discuss contradictions; never average away incompatible judgments.

Before price utility, replace any temporary budget hypothesis with a user decision or explicitly keep price contextual. **Gate:** user approves criteria, anchors, uncertainty handling, weights, the materiality threshold (default 0.3/10), and sensitivity plan. Show the top three calculated weights beside the user's verbatim priority statements and ask: confirm, revise comparisons, or keep an alternative as a sensitivity scenario. Record the answer as `D-###`; mismatch does not block automatically. If AHP CR exceeds the agreed threshold, explain the strongest inconsistent triad in plain language and ask whether to revise judgments or accept the measured CR; record acceptance as `D-###`.

## E5 — Robust scores and profiles

**Done when:** compatibility, stability, rank spot-check, profiles, buyer-led rounds, list rule, and narrowing gate are current.
**User sees:** every option, profiles, uncertainty, ties, lost options, and the chosen final-list composition.
**Internal only:** intervals, contribution math, rank ranges, digests, and machine readiness statuses.

Calculate deterministic scores and category contributions. Separate eligible, pending-verification, and excluded options. Under the default analogy-penalty mode, show the analogy, penalty, and facts needing confirmation separately. Test weight sensitivity, interval overlap, top-1/top-3 changes, and out-of-range anchors. Treat differences smaller than method/data uncertainty as practically equal and state whether equivalence comes from a small gap or unverified evidence.

When the purchase object is a kit, score its components separately and evaluate the assembled kit before recommending it. Define the category's required pairwise checks, compare the actual fields and units from both components, and record compatible, incompatible, and unknown check IDs in `kit-compatibility`. Same brand or an approved-list row is evidence, not a substitute for the derived comparisons. Keep every component and kit visible; only a compatible kit, or an unknown kit whose named uncertainty the buyer accepted under `D-###`, may proceed to finalist ranking.

Build 3–5 meaningfully different profiles, not merely the top rows by score. Mark product class. Recommend 8–10 shortlisted options by default, retain every relevant profile even if this expands the list, and inspect the equivalence pair across the proposed cut. Show actual price, currency, price utility, total interval, category utilities, and weighted contributions.

**Gate:** after seeing this table, the user chooses the final-list size/range and composition for deep research.

Before treating the ranking and operational records as transferable, pass `validate_project.py --gate process-review`. It also runs scoring readiness, so it is where the value-function shapes, the threshold provenance and the rejection log are checked. It verifies that ranking revisions preserve a base run and carry a user decision, each displayed current price points to an active offer, incomplete delivered-cost evidence is not presented as a complete total, reliability evidence follows the approved treatment ladder, and multi-route work has a recoverable handoff. This gate validates process records; it does not replace the user's narrowing decision.

Narrowing is a loop the buyer leads, not a calculation he watches: **show, he asks for a change, recompute, show again**, and each turn is a round. Three requests are equal in standing and recorded in `narrowing-requests`: `discard-by-feature`, `add-more-by-feature`, `research-deeper`. **A feeling is a legitimate reason to discard** — "I just do not like the look of it" — and it is written down in his own words and never translated into a criterion it was not meant to be. The `In the buyer's words` column is not optional; an agent paraphrase in it is the translation this rule exists to prevent. Nor is the table optional once a round exists: a round that recorded no request at all is refused unless that round's own observation says `none-noticed`, which is the buyer's statement rather than the agent's silence.

Narrowing may be iterative because real products reveal needs that an intake questionnaire cannot. After each material viewing, ask what became attractive, irritating, or missing; accept explicit `none-noticed`. Preserve every round append-only. Classify its impact as `presentation`, `list-cut`, `scoring`, `evidence`, or `coverage` and reopen only the minimum required phases. A narrative observation never changes weights. A new scoring criterion needs incremented criteria and weight versions plus user approval. Keep at least one representative of every still-relevant profile unless the user explicitly accepts the loss. Pass `validate_project.py --gate narrowing-review` before treating a new cut as settled; the gate also refuses an incompatible final kit or compatibility uncertainty the buyer did not accept.

## E6 — Finalist deep research

**Done when:** every finalist and reserve has terminal written/video evidence, localized cards, gaps, and finalist gate.
**User sees:** advantages, irritations, real-use evidence, risks, cost, inspection points, and switch conditions.
**Internal only:** route labels, evidence slots, testimony types, launcher details, and validator fields.

Hand the buyer the video route as something he can run, not as a command line to reconstruct: `write_video_launcher.py --project <folder> --list "<NN — video-routes.txt>" --labels <path to a JSON file>` writes the double-clickable file beside the list. That JSON is an object carrying the seven strings the launcher prints — `double_click`, `project_folder`, `missing_tool`, `impersonate_ok`, `impersonate_missing`, `done`, `close` — and any it omits stay English; the defaults are `DEFAULT_TEXT` at the top of the script. Without `--labels` the whole launcher prints English and says so on stderr, and the buyer is the one who reads it. Read what comes back before using it: `_retry.txt` is the short list worth a second attempt, and `_low-signal.txt` names videos with no comments, no human captions and almost no description — open those before citing them, and record the verdict as your own.

Check official documentation, independent tests, long-term reports, common failures, service, warranty, parts, delivered cost, returns, package contents, and required accessories. Route A covers video demonstrations, direct comparisons, long-term use, exact generation/SKU, comfort/quality impressions, and experience/character. Route B covers written comparisons, forums and owner communities, long-term reports, recurring failures, service/parts, complaints, satisfaction/regret, and ownership costs. Every finalist and material reserve gets a terminal `checked`, `gap`, or `not-applicable` row for both evidence types. The coordinator may run one topic-specific delta per material issue, never a third broad route.

The card carries the sources behind it, not only the conclusions drawn from them, and an empty block is written as "looked, did not find" rather than dropped; the rule and the `finalist-evidence` index it is written from are in [evidence and coverage](evidence-and-coverage.md). Read that before writing a card.

Label a quote or paraphrase with source type, source, date, and testimony type: `measurement`, `demonstration`, `reviewer-opinion`, `advertising-claim`, or `personal-impression`. Treat experience as narrative by default. Moving it into scoring requires a new user-approved criteria/weight version. Pass `validate_project.py --gate finalist-research`, then derive localized cards covering best fit, genuine advantages, irritations/trade-offs, cost, experience/character, risks, personal inspection, and switch condition. Explain priorities, practical ties, sensitivity, and evidence gaps without internal IDs or formulas.

For finalists, include the compact “Premium / What it buys” table against the cheapest eligible finalist; exclude the price criterion from the utility difference.

**The comparison unit stays the model, including for a used purchase.** Used scope changes the model's price/risk band and adds an inspection checklist. Never report a particular listing or unit as checked.

## E7 — Recommendation and purchase decision

**Done when:** primary, backup, switch conditions, purchase risks, acceptance checklist, and the buyer's decision are recorded.
**User sees:** the recommendation, why it can change, what to inspect, and the next action.
**Internal only:** decision IDs, gate records, cleanup inventory, and authorization boundaries.

Present a primary and backup option, switch conditions, evidence limitations, and a pre-payment/acceptance checklist. For a used unit, require identity/legal-document checks and an independent pre-payment inspection as hard gates where applicable. The user makes the final decision. Do not pay, order, or contact an external party without separate explicit authorization.

For a used-market decision, keep a dated target set of 3–6 models with acceptable price/condition ranges and roles, plus a watchlist covering channels, signs of a good unit, inspection points, buy price, expected wait horizon, and exit conditions. An old snapshot must not be presented as current.

**Before E8 closes, clear away what was temporary.** Run `scripts/cleanup_project.py --project <folder>`; it lists every file with a verdict — stays, review, delete — and the reason for it, and it deletes nothing. Show that list to the buyer, and only then re-run with `--confirm D-###`. Intermediate page builds, draft tables, run logs and scratch folders go; what has value in a year stays; anything the tool cannot place goes to him rather than being swept.

## E8 — Learning

**Done when:** actual purchase/use, decisive evidence, regret, acceptance, and one transferable lesson are recorded.
**User sees:** what worked, what did not, and what should carry into a future purchase.
**Internal only:** canonical learning fields, links to evidence, and proposed skill changes.

After purchase, complete the canonical R-14 block: exact SKU/package, seller/date/paid price, whether it matched the recommendation, decisive evidence, rejected alternative/regret, and one transferable lesson. The purchase reason must be the user's own words; record `unknown` rather than infer it. A later same-category project may propose the lesson but applies it only after fresh user confirmation. Capture acceptance and real use separately. Propose skill changes through an audit with examples and regression tests; never let one project silently rewrite the canonical skill.

## Closing a phase

Close a phase only through `scripts/close_phase.py --path <project> --phase E<n> --profile <p> --agent-mode <m>`. Closing is not a bookkeeping act: it recomputes the phase's own semantic gate, and it refuses on four separate grounds, any one of which is enough — the first, that an earlier phase is still open, is checked before the three below.

- **The gate does not pass.** The same check `validate_project.py --gate` runs, over the same documents.
- **A buyer-facing note for this phase is untouched or still English.** `validate_phase_artifacts` compares each artifact against the baseline recorded when it was scaffolded and against the project's declared user language: a note nobody wrote, or a template left in English for a buyer who does not read English, closes nothing. A phase is finished when the buyer can read what it produced, not when the agent has stopped working on it.
- **A recorded reopen is missing from the buyer's state note**; see the reopening rule below.

Ordinary validation rechecks the digest of every closed phase and its section seals on every run, so an unsanctioned edit to a closed phase stays visible for the life of the project rather than fading as the project advances.

Checks must remain reachable. A phase whose owned sections contain work cannot remain `not-reached`; `phase-worked-while-recorded-not-reached` refuses that contradiction. Close phases as they finish; use `open` while genuinely mid-phase.

## Reopening rule

Perform the reopen with `scripts/reopen_phase.py --path <project> --phase E<n> --reason "<what forces it>" --decision-id D-###`. The decision must carry `- Reopens phase: E<n>` and a real quotation from the buyer; see [decision log](decision-log.md).

**Then tell the buyer, before the phase closes again.** The next `close_phase.py` refuses while any recorded reopen is missing from the buyer's state note. The note must carry the date of the reopen and the words the decision claims the buyer said, in their language. It must **not** carry the decision ID: buyer notes stay free of machine tokens, and the quotation is the part the buyer can recognise or deny. This is the only check that reaches outside the vault: nothing here can prove who wrote a sentence, but a fabricated authority presented to the buyer as a claim about their own words is something they can deny in one glance.

**A reopen that changed sealed records says so.** Retired seals are recompared with the current text on every validation, and any sealed record that now hashes differently is reported as `phase-section-reseal-differs:<phase>/<document>/<section>`. This is a disclosure, not an error. The command returns the affected phase to `open` and every later phase to `not-reached`, but their existing artefacts remain visible and are still checked as stale work until refreshed and closed again. A historical reopen never exempts downstream checks. Never hand-edit the checkpoint table.

**A deferred boundary is confirmed by reopening, not by editing quietly.** Item 6 of the intake dialogue lets the buyer choose the kind of evidence for a hard rule and postpone the value. E0 seals the boundary section, so writing the confirmed threshold during E2 breaks E0's seal — correctly. Reopen E0 with the buyer decision that confirms the threshold, write it, and close again. The reopen log then records that the boundary changed and when.

Reopen only the earliest affected phase: E2 for a new model inside the approved scope, E1 for a new brand inside the approved market, E0 for a changed market/scope/depth/mode/budget (then regenerate the Brief ID), E3 for a new fact, and E3/E4 for a new criterion or weight. Add a late model as visible `pending-verification`; never restart unaffected earlier work and never keep an old ranking current over the changed inventory. At inventory freeze, compare the structured coverage contract with its snapshot. An unrelated historical reopen never authorizes a new change.

## Known limit: a digest proves movement, not work

Phase closure checks that a phase-owned buyer note changed since the previous phase. A digest cannot tell a real update from a cosmetic one — an inserted comment satisfies it exactly as well as a written account of what the census produced. Hardening the digest does not change this and should not be attempted.

The real answer is on the gate side: a phase gate should read something in the buyer note that has to be true — a figure, a count, a named list that must match the canonical tables — rather than relying on the digest to prove the file moved. Treat that as an open design question for the phase gates. It is recorded here so it is not rediscovered as a seal defect.

## Phase detail moved out of SKILL.md

`SKILL.md` states these three workflow steps in one sentence each. The full text lives here, verbatim, so nothing was lost when the top-level file ran out of room.

**4. Canonical evidence and feature treatment.** Before a material narrowing cut, agree 10–15 category-specific fields and complete them for target candidates during the existing official catalogue/fact visit. Verify decision-relevant facts primary-source-first, including official diagrams and image labels. Keep unknown/conflicting values explicit in both canonical facts and the generated buyer table. Review every material differentiating feature, map it to an existing criterion or a capped `residual-bonus`, and check double counting before scoring.

**5. Preferences and scoring.** Confirm final criteria, user-approved `required`/`important` uncertainty classes, value functions, materiality threshold, uncertainty mode, and weighting method. `standard` and `full` require approved weights and a preserved base ranking before narrowing. In `quick`, the user may explicitly approve a profile-based comparison without numerical scoring; the agent cannot skip scoring on its own. Use scripts for deterministic calculations and keep eligible, pending-verification, and excluded options separate.

**7. Deep research and decision.** For every finalist and material reserve, cover separate video and written evidence routes under [multi-agent protocol](multi-agent.md). Experience stays labeled narrative unless the user approves scoring it. Give localized cards, primary/backup choices, switch conditions, risks, and an acceptance checklist. For used goods the comparison unit stays the model: produce the inspection checklist the buyer takes with him, and never report a particular item as checked. After purchase, record R-14 and the user's own reason without inference.
