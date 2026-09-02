# Preference modeling, scoring, and robustness

Scores support a decision; they do not replace user judgment or weak evidence with false precision.

## 1. Confirm criteria and requirement types first

Discuss the criterion tree with the user before comparisons. More criteria are acceptable when they represent distinct decision mechanisms. Prevent double counting and classify each requirement as:

- `hard`: a verified failure makes the option infeasible, such as a product that physically cannot fit;
- `soft-threshold`: crossing the boundary is strongly undesirable but negotiable;
- `preference`: graded utility;
- `context`: explanatory, not scored;
- `residual-bonus`: a capped differentiating feature not already counted elsewhere.
- `non-functional-constraint`: a user-enabled origin, sanctions/reputation, service-region, ethical, or environmental field that is mandatory to verify but not assumed from incidental evidence.

Elicit strength as **one scale, not two questions**. The old form asked how strong a requirement was and, separately, how hard it should cut; those are not independent. A buyer will not take a tent that leaks in ordinary summer rain, and he does not need a storm tent either — so show him the levels from weakest to strongest and ask a single thing: **below which level do we not go**. That point is the blocker. Everything above it becomes a soft limit automatically: pleasant, it ranks, it never removes. Record the scale and the marked point in `criterion-level-scale`, one row per criterion — one record, not two.

The four names the buyer sees are **blocker · hard limit · soft limit · not important**, in his own language and without parenthetical glosses; they are meant to be self-explanatory and a gloss is a sign the wrong word was chosen.

**Show the four with one product, not four definitions.** The motorcycle buyer read the four names and asked back: how does "removes" differ from "not important", and what is "zeroes" for. He understood on the second try, when the same four were shown against ABS on one bike he could picture — that bike is out of the list entirely; that bike stays in the list but loses points; that bike stays and this changes nothing. So run the four through one concrete example from his own category, at the moment the scale is first offered, and let the definitions follow the example rather than replace it. Two of the four differ only in consequence, and a consequence is a thing you show, not a thing you define.

`score-zero` is the one to watch: it is the only level whose name describes an arithmetic operation rather than an outcome the buyer can see, and it was the one he asked about. Offer it only with its example attached — what this does to that bike's position — and if it still needs explaining after the example, do not offer it at all: three levels the buyer can hold beat four he has to be taught.

`bonus` is retired — it dissolves into the soft limit, because "nice to have" and "ranks but does not remove" were always the same instruction to the scorer. The recorded `Selected strength` keeps the machine vocabulary (`hard`, `soft`, `not-considered`) that the rest of the pipeline reads; the buyer never sees it, and a `Choices offered` cell containing a machine identifier is reported by name. Do not use yes/no or leading wording. Ask what happens just outside a proposed blocker level and what evidence is required to enforce exclusion.

**A criterion is expressed in a value the maker publishes**, never in the buyer's body: tent height, seat height, ground clearance. His measurements may inform how the question is phrased — "at your height, sitting up freely needs roughly this much" — but only the product parameter enters the criterion tree, because only that can be compared between models.

Record every answer in the `criterion-strength-elicitation` table of the decision contract, which is append-only. Real options change minds -- a rain criterion that was `hard` at intake becomes `soft` once the market is visible -- and a changed strength is recorded as a NEW row, never by editing or deleting the earlier one. The requirement `Type` is validated against the latest round only; earlier rows are the history of the answer.

`Round` is the answer index for that criterion, not the narrowing round it happened in: per criterion the rounds are contiguous from 1 and strictly increasing down the table, so a criterion first elicited during narrowing round 2 still starts at `1`. A row that changes a criterion's strength must cite a `Decision ID` that criterion has not cited in any earlier round, and that decision must carry the buyer's own words -- a placeholder such as `-`, `n/a` or `tbd` is the absence of words wearing their shape. Citing the decision in which the buyer asked for the opposite makes it the authority for reversing itself, which is how a criterion erodes without anyone deciding anything; an intervening row that merely repeats the strength does not launder it back. A row repeating the previous strength may reuse the decision.

The requirement `Type` is itself an enum -- `hard`, `soft-threshold`, `preference`, `context`, `residual-bonus`, `non-functional-constraint` -- matched case-insensitively, and every value is checked against the elicited strength: `hard` needs `hard`; `soft-threshold`, `preference` and `non-functional-constraint` need `soft` or `not-considered`; `residual-bonus` needs `soft` -- or the retired `bonus`, which a contract sealed before B6 may still carry; `context` needs `not-considered`. Anything else is `requirement-type-invalid`. A free-text `Type` was how a criterion the buyer made `hard` could quietly stop removing products.

`non-functional-constraint` is deliberately not on the `hard` side. It is mandatory to verify, and missing or conflicting evidence sends the model to `pending-verification` and opens `CF-###` -- but it does not automatically exclude anything, so it cannot carry the strength whose whole meaning is `removes-before-ranking`. Retyping a criterion the buyer made `hard` as `non-functional-constraint` is a downgrade, and it needs the same new round, new decision and buyer words as any other downgrade.

**Migration.** The table gained a leading `Round` column (`| Round | Criterion ID | ... |`, separator `|---:|---|...`). Migration is two steps. First, replace the header and separator and prefix each existing row with `| 1 `; existing answers become round 1 and no answer is lost. Second, retire any `hard-constraint-provenance` row whose requirement is no longer `hard`. Step one alone is not enough: on a project where a criterion has already been lowered out of `hard`, the E0 gate then fails on `hard-constraint-provenance-requirement-not-hard`, and that row -- not the migration -- is what has to go.

Every hard constraint must trace one-to-one to a source item with authority `user-stated`, `user-approved-document`, or `agent-proposed`. A broad approval such as “these requirements look right” cannot activate several rules. A quotation from an agent-assisted document proves wording, not user authority. Every authority needs a separate criterion-specific confirmation in the current project before it can eliminate products. When E2 first measures a hard rule, show before/after counts and the strongest lost option and reconfirm it before freeze. Conflicting source strengths require `CF-###` resolution.

At E0 ask `Enable / disable / undecided` for relevant non-functional fields and record an Activation decision ID (`D-###`). For an enabled field, `missing or conflicting → pending-verification` through the existing hard-fact path. Unselected incidental facts remain context and cannot silently change eligibility.

## 1a. Ask the shape, and name what two criteria share

Before a numeric criterion gets a curve, ask which of three it is: more is better, less is better, or there is an optimum and both directions are worse. Do not infer it from the quantity's name. Capacity is the standing example — for a first season more is worse past a point, for a touring buyer it is not — and on the motorcycle run the power curve became a window only because the buyer volunteered a sentence about risk. Record whose words the shape came from; a shape nobody chose is the agent's assumption carrying the buyer's authority.

Declare `shape` on every numeric criterion, and record where a breaking shape breaks in `threshold_basis` as a `D-###` or `H-###`. The scorer does not refuse a payload that omits either -- an ad-hoc calculation may be rough -- but it names both, and a run charging for unknowns with no approved classification marks itself `provisional`. `score_options.py` names them separately — `criteria_without_declared_shape` and `criteria_without_recorded_break_point` — computed from the payload, not read back from a key the caller wrote. `thresholds_without_recorded_provenance` stays what it was, the constraint-level list; both are spelled `H-###` and merging them told the reader nothing.

Then show the buyer which criteria describe one mechanism and ask him. Two names for one thing double its weight; two mechanisms that merely correlate are not one thing. Power and low-end torque on the motorcycle run correlate closely and are still different — engine layout is exactly what the buyer feels — while capacity beside them adds a third name for the same cause. Neither merging nor keeping is the default: the overlap is shown, the buyer decides, and the decision is recorded.

## 2. Build value functions before weights

For each criterion define direction, unit, worst/acceptable/good/best anchors, a piecewise utility function on 0–100, and an uncertainty interval. Saturating outside anchors is allowed only when intentional; every out-of-range observation must be reported for anchor/eligibility review.

For new scoring payloads use `evidence_contract_version: 3`. Every criterion then names `measures`, `metric_subject` (`product`, `seller`, `service-delivery`, or `platform-marketplace`), `metric_kind`, `unit`, and `direction`. Every evidence value names the same `evidence_subject`. A subject mismatch becomes an explicit unknown rather than a score. A `rating` also needs a positive `review_count`; stars without their population are not product-quality evidence. Version 2 remains readable for completed runs and is explicitly less measured.

**The shape belongs to the buyer, not to the characteristic.** A linear function from market minimum to maximum always rewards excess: 5000 mm reads as better than 4000 when everything above 3000 already keeps the rain out. Record a `Shape` for every value function, one of four:

- `threshold-with-saturation` — falls away sharply below his level and is nearly flat above it. The penalty accelerates downward: 8 seconds to 100 scores 8, 10 seconds 6, 12 seconds 3, while 6 seconds scores 9 and 5 seconds 9.5.
- `linear` — rises across the whole range; more is always better. **For a racer that same acceleration is linear** — same characteristic, same units, different shape, because the shape is a fact about the person.
- `stepped` — discrete levels he treats as different in kind: height, number of rooms, licence category.
- `window` — an optimum, worse in both directions: packed size, sometimes weight.

The shape is not a label on a table: `score_options.py` reads it, and a criterion whose `value_points` could not have come from the shape it declares is refused. `threshold-with-saturation` over an evenly rising curve is K-19 with a word attached, and it is the first thing the scorer checks. The recorded anchors are held to the same standard: saturation whose `good`-to-`best` step is smaller than its `worst`-to-`acceptable` step describes the opposite curve, a `window` whose `best` sits at an end of its own range is not a window, and `linear` with a break point is two answers to one question.

Ask by drawing two curves in words for this very product — "I need it to be enough" against "more is always better" — and ask which is closer. Ask only where the answer changes the order; a shape that reorders nothing is not worth a question.

**The break point is the level he already named.** It is the blocker level from the criterion scale, copied, not asked again: one number from two ends. A second question about the same number means the pair was built wrong. `linear` has no break point, and demanding one is asking where a straight line bends.

Price is both an actual number with currency/delivered cost and a utility. Define one comparison currency in the decision contract; record every conversion rate, source, and date. Price anchors and price utility apply only to delivered cost converted into that common currency. For a cross-border candidate, state tax and duty uncertainty once at this delivered-cost decision point. Do not invent a duty rate, threshold, or amount without a current authoritative source. Never show only “price score.” Avoid treating rating without review count as a quality measure.

Every scorer output carries `rank_spot_check`, copied from the actual ordered rows at the top, middle, and bottom. After a recompute compare those IDs and low/mid/high scores with the rendered table before describing the ranking; do not calculate substitute sample rows by hand.

Map differentiating features such as premium zippers, through-ventilation, direct-to-frame guylines, an extra probe, or motorcycle safety systems through their benefit mechanism and scenario. Prefer mapping to an existing criterion. Otherwise create a user-approved new criterion or a small capped residual bonus. Record downside/cost and prevent double counting.

### Blocker, hard limit and soft limit are three mechanisms

Not one weight scale with three labels. A criterion the buyer called hard that merely weighs a lot filters nothing.

| Level | What it does to the model | Said with one bike the buyer can picture | Scoring mode |
|---|---|---|---|
| blocker | removes it and records why, where it stays readable as rejected with its reason | "no ABS, so this one is out of the list — it stays visible under 'rejected', with the reason" | `enforce` |
| hard limit | scores zero below the threshold; the model stays in the table | "no ABS, so it stays in the list and loses every point this criterion carries — it can still win on the rest" | `score-zero` |
| soft limit | ranks only | "no ABS costs it a little against the ones that have it, nothing more" | `record-only` |
| not important | not scored now, and asked again once he has seen real options | "ABS changes nothing in this comparison — and if a bike you like turns out to have it, tell me and we put it back" | not scored |

The third column is the point. The first two rows differ only in consequence, and the buyer who asked "how does removes differ from not important" was reading two definitions that both ended in a model he never saw again.

A `score-zero` constraint names the criterion it zeroes. A removed model goes into the rejection log with the constraint that removed it and the evidence that failed; "removed for not fitting" is not a reason the buyer can argue with.

### A number becomes a blocker only when the buyer confirms that number

Not the criterion — the threshold. Four rules, and the mechanism is not the problem: if he names 3000 mm and three tents go, that is the skill working.

1. **No number removes anything until he confirms it.** The declared type is what the contract says; a number is what acts, so any threshold he never confirmed that nevertheless states a number is refused whatever the type column reads. With `--project`, the contract owns provenance: `score_options.py` reads the `Basis ID` column itself, a payload cannot declare a friendlier basis than the project's, and a constraint the contract never declared at all cannot enforce — which is the only thing that would have caught a rule acting on the census without ever becoming a contract row. An agent hypothesis (`H-###`) never becomes a filter silently. If he defers the threshold — "we will choose it after the census" — the criterion **ranks and removes nothing** until he comes back to it, and the skill reminds him once the census is ready. `score_options.py` refuses to run an `enforce` constraint whose `threshold_basis` is not a buyer decision.
2. **Set the threshold informed.** Before asking for a number, show the conventions of the class and what each assumes: a 1200–1500 mm floor is an American design school that assumes a footprint, 3000–10000 is built to work without one. Neither is a defect. This is the orienting briefing doing its job, and the threshold question comes after it.
3. **When he names a blocker, the blocker blocks.** No softening after the fact, no "compensated" exception, no quiet reinstatement from the agent's own reasoning. Changing it takes a new decision from him.
4. **Show what the filter cost**, and the number is cross-checked rather than taken on trust. The impact table is the agent's own before/after pair; the shortlist's own account of what cut the list is compared with it by number, because a number survives translation. A rule whose threshold appears in both while the impact row claims nothing was lost is refused — that is `H-002 | 480 | 480 | none` standing beside a documented removal of nine tents. Whatever those two checks say removed models must then be named in the rejection log; a removal nobody can inspect is not a removal the buyer can argue with.

   A rule that removed a noticeable share names what it removed — "this rule removed 47 models, three of them over 140 cm and one at 183" — not to overturn the rule, but so he can keep it, change the number, or make a named exception.

## 3. Choose a weighting method

In `standard` and `full`, value functions, user-confirmed weights, and a preserved base ranking are mandatory before iterative narrowing. In `quick`, numerical scoring may be skipped only after the user reviews a profile comparison and records an explicit `D-###` with the reason and location of that comparison.

Name the chosen method to the buyer before the questions start, with the reason, and record it with the number of comparisons it used. The tent pilot elicited by swing weighting and the motorcycle run by pairwise comparison; both are allowed and neither was written down, so nobody could say afterwards why the questions differed. A comparison the agent itself judges uninformative — one option better on every axis, or a pair the buyer's later answers contradict — is discarded explicitly and named, not quietly averaged in: on the motorcycle run three of eight were unusable and the eight weights were presented as if all eight had counted.

- **AHP:** useful for a moderate criterion tree and explicit pairwise trade-offs. Discuss pairwise judgments, calculate weights and consistency, and review material contradictions.
- **Swing weighting:** compare improvements from worst to best; efficient when many criteria make AHP burdensome.
- **BWM:** elicit best/worst criterion comparisons for fewer questions.
- **PAPRIKA-style check:** show a few realistic multi-attribute trade-offs to test whether AHP weights/value functions reflect the user's intuition.
- **Full PAPRIKA:** use when the user accepts more comparisons and the platform can generate feasible undominated pairs systematically.

PAPRIKA pairs must be physically and commercially plausible. If a pair contradicts AHP, do not average the answers. Open `CF-###`, explain the conflicting trade-off, and let the user revise a judgment, value function, criterion structure, or accept a scoped exception.

The coordinator may be one research agent. It conducts the pairwise questions with the user, versions one confirmed `weight_matrix_id`, and computes the base ranking once after evidence reconciliation. Any alternative weights require a `scenario_id` and a separate score column or section; never merge different matrix IDs into one base ranking.

### AHP reciprocal rounding

`ahp_weights.py` accepts ordinary rounded reciprocals. By default:

- symmetric multiplicative deviation below 1% is silently symmetrized in log space;
- deviation from 1% through 5% is symmetrized and reported in `reciprocal_adjustments`;
- deviation above 5% is rejected.

Change these only with `--reciprocal-warning-tolerance` and `--reciprocal-tolerance`, and report the change. Review CR above the agreed threshold (default 0.10) and the strongest inconsistent triads with the user. Do not silently override or repeatedly block on a high CR: explain the strongest contradiction and ask whether to revise judgments or continue. A conscious acceptance is an `accepted_cr` object containing the actual-or-higher threshold, a non-empty reason, and its user decision ID; `ahp_weights.py` then returns `accepted-by-user` and preserves that evidence.

## 4. Eligibility and uncertainty

Keep product eligibility and channel readiness separate. Product eligibility has three groups:

- `eligible`: all hard constraints verified as satisfied;
- `pending-verification`: a hard fact is unknown/conflicting, with provisional `rank_if_eligible` only;
- `excluded`: a hard constraint is verified as failed, with evidence and a return condition.

Classify every hard-constraint field as `product|non-functional|availability|price` in the central fact contract. Before scoring, declare every field once in the decision contract's machine-readable table; chat-only JSON uses the same `fact_contract` array. This is unconditional whenever hard constraints exist. A constraint may repeat `constraint_kind`, but if it does, the value must match the central declaration. The central declaration owns the semantic kind, so omitting `purchase_scope` or changing a single constraint's label cannot turn a new-price fact into a product fact. Project-aware scoring also requires a structured `purchase_scope`, even when no price constraint is active. A non-functional constraint requires its user Activation decision ID. A price field and constraint also declare matching `price_condition: new|used|delivered` and `purchase_scope`; evidence from another condition cannot exclude. An availability constraint is only a signal that channel readiness must be reported: it never evaluates an arbitrary fact field. With `--project`, `score_options.py` reads the project's canonical channel rows and uses the same derivation as `validate_project.py`. It reports `channel_readiness` separately as `ready`, `pending-verification`, or `not-ready-verified`. Unknown channel evidence therefore does not make product eligibility unreachable, and copied `availability_evidence` is neither required nor accepted as the canonical seam.

In chat-only work without `--project`, never use availability, stock, orderability, or purchasability as a hard constraint; report it separately for the user, and determine product eligibility only from product properties.

The default `analogy-penalty` mode keeps a candidate visible without rewarding missing data. For an unknown or conflicting scoring value, provide a finite expected `utility` from an explicit `analogy_basis`. Before scoring, the user—not the agent—approves each affected criterion's `uncertainty_class` as `required` or `important` and records the classification basis as `D-###`. An agent may propose the same classification under `H-###`, but the result stays provisional until the user confirms or replaces it with a decision. Never rename an `H-###` into a `D-###`.

Subtract 5 points on the 0–100 scale for each unknown required criterion and 2.5 for each unknown important criterion. Give related unknowns one `uncertainty_source_id` when they arise from the same underlying missing fact. Apply only the largest applicable penalty once per source; keep all linked criteria visible in `needs_confirmation`. Show `score_before_uncertainty_penalty`, `uncertainty_penalty`, and the specific confirmation list. An unclassified analogy is an input error; it receives neither an agent-chosen class nor a silent score.

The optional `interval` mode remains appropriate for small sets or when a defensible range is more informative. Every utility interval contributes to score uncertainty, regardless of encoding:

- `null`/missing → source `null`;
- explicit `status: unknown|conflicting` → source `status`;
- raw `{low, high}` → source `raw-interval`;
- `{utility_low, utility_high}` → source `utility-interval`.

`unknown_utility: [low, high]` defines the plausible utility range used when a value is missing or supplied only as `{"status":"unknown"}`/`{"status":"conflicting"}`; it defaults to `[0, 100]`. Even a zero-width unknown range remains in the uncertainty register with contribution 0 because the fact still needs verification. Unsupported statuses and conflicting value encodings are input errors.

Current scoring inputs declare `evidence_contract_version: 2`. Every `fact` criterion then declares `evidence_requirements`: `identity_scope` (`exact-sku`, `generation`, or `family`), accepted `source_types`, category-specific `required_conditions`, and whether revision and exact location are required. Exact SKU never falls back to family. Conditions are structured keys, not a free-text match. A cycle-life criterion can require temperature and end-of-life; unrelated criteria declare only their own context.

Each non-null factual value carries `evidence_status`, `evidence_source`, `evidence_source_type`, `evidence_identity`, checked date, and—when required—`evidence_revision`, `evidence_location`, and structured `evidence_conditions`. `evidence_conflicts` is empty or contains competing claims; every conflict must have disposition `resolved`, a reason, and a source before the value resolves. Under `fact`, only `verified-primary` and `corroborated` can resolve, and only after the declared provenance requirements pass. Failures preserve the claim in `evidence_gaps` with closed reason codes: `source-type-not-accepted`, `identity-missing`, `identity-mismatch`, `required-condition-missing`, `revision-missing`, `location-missing`, `unresolved-source-conflict`, or `evidence-status-unresolved`. The claim scores through the ordinary unknown/conflicting path; it never disappears or becomes a certain high number.

Under `experience`, `anecdotal` is resolved because the approved subject is owner/reviewer experience; use that policy only after the buyer approves it in the criteria and weight version. A value carrying evidence metadata without a policy is an input error. A payload without a contract version remains readable for completed projects but reports `legacy_evidence_provenance_unmeasured: true`; it never claims strict provenance. Unsupported versions are input errors.

Hard facts use raw verified values, `null`, a documented string sentinel (`unknown`, `conflicting`, `tbd`, `n/a`, `?`), or `{"status":"unknown|conflicting"}`. The analogy path never applies to a hard constraint: unknown remains `pending-verification`. The same path applies to a user-enabled non-functional field. Only a verified failure may exclude an option. Incomparable types are errors rather than failed constraints.

At model classification, an official source that does not publish a hard fact is `not-published`, not fail. Keep the model in class, create a visible open question, and carry its candidate as `pending-verification` into provisional scoring. Absence of publication never proves absence of the feature.

A hard constraint may declare `cardinality: single|multi`. Declare enabled non-functional fields with one semantic value as `single`. A bare list on `single` is an input error; encode disagreeing sources as `{"status":"conflicting","values":[...]}`, which remains `pending-verification`. Use a separate field for a different concept, such as brand origin versus manufacturing country. For `multi`, use a verified list with `any-in`/`none-in`. Constraints without `cardinality` retain the legacy behavior. An unknown sentinel anywhere inside a legacy or multi-valued fact list makes the hard result pending before comparison.

When sources disagree about one hard fact, encode the scoring input as `{"status":"conflicting","values":[...]}` and open `CF-###`. Preserve the same competing claims in the evidence record. A bare list is only for a genuinely multi-valued verified fact used with `cardinality: multi` and `any-in`/`none-in`.

Use `mode: record-only` for an enabled field that must be recorded and shown but must not determine eligibility. Its result appears in `recorded_constraint_results`; a missing or non-matching value never moves the model to pending or excluded. Use `op: exists` with a boolean boundary when the decision depends on whether a meaningful value exists; do not emulate it with `!= ""`. Use `H-###` exactly for hypotheses and hard-constraint IDs—never `WH-01`, free-form variants, or a renamed `D-###`.

Show each interval's weighted score-width contribution. Do not call a rank robust until decision-relevant unknowns and intervals have been examined.

## 5. Calculation and category reporting

Normalize weights and compute weighted utility on 0–100. If input weights do not sum to 1, show the raw sum and normalization warning so a missing criterion is not hidden. Display user-facing results on 0–10. For each option show:

- actual price, currency, delivered cost, and price utility;
- total low/mid/high score, the pre-penalty score, and any separate uncertainty penalty;
- each top-level category's utility interval;
- each category's weighted contribution interval and maximum contribution;
- eligibility/evidence status and uncertainty-width drivers.

Category contributions must sum to the total within rounding. Deterministic calculations use `score_options.py`; a missing `options` list is an input error, not an empty result.

## 6. Robustness and practical equivalence

At minimum vary one weight at a time by the agreed percentage (default ±20%) and renormalize. In `full`, agree one wider stress level when ±20% leaves the same leader but the decision is consequential; keep it as a separate sensitivity scenario and never replace the base matrix. Report weight-sensitivity ranks, interval-based best/worst ranks, top-1/top-3 membership changes, overlapping score intervals, ties broken only by ID, criteria capable of reversing order, dependence on unknowns, Pareto-dominated options, and anchor saturation.

Every sentence about robustness is built from the fields the script printed — `top_1_changed`, `top_3_membership_changed`, `rank_reversal_scenarios` — and never from memory of what the run seemed to show. The motorcycle run told the buyer that the top three never changed while its own output said `top_3_membership_changed: true`; the numbers were right and the sentence was not.

Unknowns are the other half, and the weaker one. Varying weights cannot find a rank that hangs on a value nobody looked up: one filled reliability field moved a motorcycle from seventh to third, and no weight scenario could have seen it coming. Report which ranks depend on unknowns beside the weight scenarios, not instead of them.

When criteria or weights change after the user has seen results, preserve the prior matrix and ranking. Calculate the revision under a new criteria version and `weight_matrix_id`, then show both rankings side by side with the triggering `D-###`, changed fields, rank movement, and conclusion impact. Never overwrite the previous result in place.

Use a default materiality threshold of 3 points on the 0–100 calculation scale (0.3 on the 0–10 display scale), unless the user approves another threshold during scoring-model confirmation. One predicate supplies both the groups and leader flags. It returns `gap-within-materiality` when midpoint distance is within the threshold, or `overlap-from-unverified` when intervals overlap and at least one side contains unverified criterion data. Build each presentation group relative to its highest-scoring anchor; never merge neighbor chains transitively. Adjacent groups can still contain a practically equal pair, so check the pair that crosses the proposed boundary before cutting a list. Show the reason and, for unverified overlap, the few highest-weight facts that would separate the group fastest. Preserve that human-facing explanation as `interval_equivalence_evidence` for every leader group formed from interval overlap. Ask whether to verify, narrow with current evidence, or revise criteria. Never cut through a group silently.

## 7. Profiles and user-controlled list sizes

After discovery, show the complete inventory and recommend a narrowed-list size/range; the user decides it. Default shortlist size: 8–10. Keep at least one representative of every relevant profile and expand beyond 10 when profile preservation requires it. Every profile records its product class. If a leader group spans product classes, name the conflict and ask which class the user wants before cutting. After scoring, form 3–5 meaningful profiles such as comfort, low weight, durability, compactness, or value—not merely score ranks. Include primary and backup representatives when justified.

**Profiles are a draft, not a verdict.** Show them with where each one came from and let the buyer rename, merge, discard or add before they select anything; record what he did to each in `profile-draft-review` with his decision ID. Profiles he liked but never chose still did the selecting, and that is the failure this replaces.

Show the profile table before asking how many finalists deserve deep research. **How many is his question, asked with its price:** what 5, 10 and 15 each cost in sources per finalist and in hours. Record the options and his choice in `finalist-count-choice`. The user chooses the final-list size/range and composition. If the requested number is smaller than the number of relevant profiles or splits an equivalent group, expose what would be lost and request an explicit decision.

The scoring input carries the finalist count the buyer selected. `rank` remains a provisional comparison; definitive selection uses a separate feasible decision interval. A resolved criterion contributes its ordinary utility interval. An unresolved criterion contributes the full utility range of its value function unless its evidence supplies a narrower justified `feasible_utility: [low, high]`. Temporary imputation and uncertainty penalties never pretend to narrow that future resolved outcome.

For every eligible, compatibility-ready option, report `finalist_membership` as `certain`, `possible`, `outside`, or `choice-required`, plus `finalist_rank_range` and whether order is stable within materiality. Assemble a score-based list from certain membership. Use `finalist_rank` only when both membership and order are stable. A possible member stays visible with the decisive unresolved criteria; research those facts or make a named non-score selection. Unresolved weight remains a useful diagnostic, never a universal blocking threshold. Without `finalist_count`, the scorer asks for that choice and emits no definitive finalist rank.

**Name the rule that assembles the list before the research budget is spent.** Record it in `list-assembly-rule` as `score`, `profile`, `user-request` or `mixed`, with the decision ID and `named before spending: yes`. A list assembled by anything other than `score` is **not numbered consecutively**, because consecutive numbers read as a ranking. Ten models picked by profile and presented as "the ten already checked" is how a tent at real place 14 was replaced by a lower-scoring model without anybody noticing. The same applies to the research budget itself: when a vague instruction becomes a concrete split, show the split before spending it.

**Availability nobody could confirm is written as exactly that.** Every finalist carries a row in `finalist-availability` with the channel readiness the scoring derived — `ready`, `ready-to-order`, `not-ready-verified`, `pending-verification`, `not-assessed` — what was checked, and, where it is unconfirmed, where the buyer can check it himself. Not a verdict either way.

For finalists, add a compact two-column `Premium | What it buys` table with no more than three data rows. Use the cheapest eligible finalist as the base. Premium is delivered-cost difference in the comparison currency; “What it buys” is the weighted utility difference after excluding the price criterion itself. A negative value is valid and visible.

### Multi-component kit compatibility

Score each component normally; compatibility is a separate property of the assembled kit. A kit option carries unique `component_ids`, an exact `component_identities` record for each ID, and a `compatibility_contract`. The contract names its category-specific `required_checks`; every check compares two component fields with one relation: `gte`, `lte`, `eq`, `range-contains`, `range-overlap`, or `set-overlap`. Both sides carry a value, matching non-empty unit, `evidence_status`, and `evidence_source`. Only `verified-primary` and `corroborated` resolve a compatibility value.

The scorer returns `compatible` only when every required check is resolved and true, `incompatible` when any required check is false, and `unknown` when none is false but one is missing or unresolved. Approved-list and same-brand claims may be checks, but never replace the required current/range/protocol or other category-specific comparisons. Incompatible and unknown kits remain in `results` with unchanged component/kit scores; they receive no `finalist_rank`. The buyer may accept a named unknown through `accepted_compatibility_uncertainty_decision: D-###`; that never changes its compatibility status to `compatible` and can never override a false check.

Copy the scorer's check IDs into the shortlist's `kit-compatibility` table. Every final-list row declares `Composition` as `single` or `kit`. A final kit needs either recommendation status `compatible`, or `accepted-uncertainty` with a real decision-log ID. `validate_project.py --gate narrowing-review` refuses a missing row, an incompatible kit, or an unknown kit without that decision. Older final-list tables without `Composition` stay readable with an explicit legacy warning.

## Script contracts

Run AHP from a file or stdin:

```text
python3 scripts/ahp_weights.py model.json
python3 scripts/ahp_weights.py - < model.json
```

Input:

```json
{"criteria": ["comfort", "weight"], "matrix": [[1, 3], [0.33, 1]]}
```

To continue with a CR above the ordinary threshold after user review, add:

```json
{"accepted_cr": {"decision_id": "D-042", "threshold": 0.20, "reason": "User accepts exploratory weights"}}
```

Run scoring from a file or stdin; `--materiality` uses the 0–100 scale:

```text
python3 scripts/score_options.py model.json --weight-variation 0.20 --materiality 3.0
python3 scripts/score_options.py - --materiality 3.0 < model.json
```

Minimal documented shape:

```json
{
  "evidence_contract_version": 2,
  "finalist_count": 5,
  "criteria": [
    {
      "id": "price",
      "category": "cost",
      "weight": 0.4,
      "uncertainty_class": "important",
      "evidence_policy": "fact",
      "evidence_requirements": {
        "identity_scope": "exact-sku",
        "source_types": ["seller-card"],
        "required_conditions": ["offer_condition"],
        "require_revision": false,
        "require_location": true
      },
      "value_points": [[10000, 100], [20000, 50], [30000, 0]],
      "unknown_utility": [0, 100]
    }
  ],
  "uncertainty_handling": {
    "mode": "analogy-penalty",
    "classification_basis_id": "D-017"
  },
  "fact_contract": [
    {"field": "fits_space", "constraint_kind": "product", "price_condition": ""}
  ],
  "hard_constraints": [
    {"id": "H_fits", "field": "fits_space", "op": "==", "value": true, "cardinality": "single", "constraint_kind": "product"}
  ],
  "options": [
    {
      "id": "model-a",
      "identity": {"model": "Model A", "generation": "2026", "sku": "MODEL-A-2026"},
      "facts": {"fits_space": {"status": "unknown"}},
      "values": {"price": {
        "utility": 50,
        "evidence_status": "verified-primary",
        "evidence_source": "current seller offer",
        "evidence_source_type": "seller-card",
        "evidence_checked": "2026-09-02",
        "evidence_identity": {"sku": "MODEL-A-2026"},
        "evidence_location": "offer price block",
        "evidence_conditions": {"offer_condition": "new"},
        "evidence_conflicts": []
      }}
    }
  ]
}
```

Required keys are `criteria`, each criterion's `id`/`weight`/`value_points`, `options`, and each option's `id`. Hard constraints require `id`, `field`, `op`, and `value`. Every hard-constraint field must exist in the central `fact_contract`; project mode reads that table from the decision contract and requires `purchase_scope`, criterion `evidence_policy`, and value evidence metadata. A repeated per-constraint `constraint_kind` is checked against the central declaration. `cardinality` is optional for legacy compatibility but required by the method for enabled single-valued non-functional fields. Outside project-aware scoring, legacy criterion values may be a raw number, `null`, `{low, high}`, `{utility}`, `{utility_low, utility_high}`, or a standalone `{"status":"unknown|conflicting"}`. An analogy-mode unknown utility additionally requires `analogy_basis`, the criterion's `uncertainty_class`, and `classification_basis_id` as `H-###` or `D-###`; an `H-###` makes the calculation provisional. Use exactly one numeric encoding family per value; booleans are not numeric criterion values. Preserve script JSON as calculation evidence but summarize it for the human-facing note.
