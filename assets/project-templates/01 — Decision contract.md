<!-- research-purchase:id=decision-contract -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — decision contract

## Decision context

- Product and exact unit of comparison:
- Use scenarios:
- Buying market and timing:
- New / used scope:
- Comfortable ceiling — above this the price starts to hurt:
- Absolute maximum — above this we do not look at all:
- Exploration band (agent may propose +30–50%; user confirms):
- Hard-cut decision ID for the absolute maximum:
- Comparison currency; conversion-rate source and date:
- Open items / working hypotheses and required resolution phase:
- Output language:
- Research depth: quick / standard / full
- Agent mode: true-independent / sequential-rederivation / single-pass
- Approval cadence: interactive / milestone
- Artifact profile: {{ARTIFACT_PROFILE}}

After the scope, mode, depth, and search budget are confirmed, run
`scripts/sync_agent_brief.py --project <project>`. Dispatch only the generated
contract with its `Brief ID`; do not hand-copy these fields into route prompts.

<!-- research-purchase:section=research-depth-plan -->
## Research depth choice and visible cost

Show all three rows before selection. Replace the proposed numbers with category-appropriate counts; they are a work budget, not a completeness claim.

| Depth | Selected: yes / no | Planned interview groups | Planned enumeration surfaces | Planned brands to triage | E2.1: triaged-relevant-brands / skip-with-user-decision | Decision ID |
|---|---|---:|---:|---:|---|---|
| quick | no | | | | | |
| standard | no | | | | | |
| full | no | | | | | |

<!-- research-purchase:section=research-budget -->
## Search budget, in sources per object

A number with no unit is two legitimate readings. "10–15 at the top maximum" was heard as a total and meant per item, and both were right. So the budget is stated as **sources per object of research**, together with how many objects there are and the product of the two, and it is shown before the spending starts: *"7 tents × 12–17 sources ≈ 100"*.

Changing it takes its own decision, in **either** direction. A second row for the same stage carries a `D-###` that stage has not used before — widening it, and narrowing it too, because a budget cut short is models nobody enumerated. Rewriting a row in place instead of appending one leaves no trace here; what makes that visible is the seal on this contract, not this table.

| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |
|---|---:|---|---:|---|---|

<!-- research-purchase:section=forgotten-criteria-menu -->
## Commonly forgotten criteria menu

Discuss these as checkboxes, then add category-specific items. Always consider build quality and durability; when the category can disturb the buyer or other people, also consider noise, vibration, or another relevant disturbance. `later-viewing` means the criterion will be revisited after real options are shown.

| Criterion family | Treatment: include / exclude / later-viewing / not-applicable | User wording / boundary | Decision ID |
|---|---|---|---|
| Reliability and recurring failures | | | |
| Product age / model year | | | |
| Service, warranty, and parts | | | |
| Resale and ownership horizon | | | |
| Appearance and emotional fit | | | |
| Physical fit, ergonomics, or installation space | | | |

<!-- research-purchase:section=agent-mode-choice -->
## Agent mode choice

`cross-system-ai` and `human` describe who owns route B; they do not create a fourth internal agent mode.

| Mode | Route B owner: isolated-agent / same-model-rederivation / cross-system-ai / human / none | Independent: true / false | Decision ID |
|---|---|---|---|

## Requirements

Before adding a requirement row, elicit its strength with a neutral question. Offer all four consequence-based choices. `not-considered` records no strength and returns after the broad list. An agent-raised item cannot start as hard; a later hard promotion needs its own confirmation decision.

The table is append-only. When the buyer changes a strength after seeing real options, add a NEW row with the next round number; never edit or delete the earlier row. The `Type` in the requirements table below is validated against the latest round for that criterion; earlier rows are history.

`Round` is the answer index for that criterion, not the narrowing round it happened in. Per criterion the rounds run 1, 2, 3 with no gaps and no repeats, in that order down the table; a criterion first elicited during narrowing round 2 still starts at `1`.

A row that changes a criterion's strength must cite a `Decision ID` that criterion has not cited in any earlier round, and that decision must carry the buyer's own words under the `user-words` marker -- a real sentence, not `-`, `n/a` or `tbd`. The decision in which the buyer asked for the opposite cannot be the authority for reversing it, and an intervening row that repeats the strength does not launder it back. A row that repeats the previous strength may reuse the decision.

**Migration.** This table gained a leading `Round` column, and it is two steps, not one. First, replace the header and separator with the two lines below and prefix every existing row with `| 1 `; existing answers become round 1 and no answer is lost. Second, retire any `hard-constraint-provenance` row whose requirement is no longer `hard` -- a project that stops after step one fails on `hard-constraint-provenance-requirement-not-hard`, because the contract would assert both that the buyer's words make the rule hard and that the rule is soft.

<!-- research-purchase:section=criterion-strength-elicitation -->
| Round | Criterion ID | Raised by | Neutral question | Choices offered | Selected strength | Consequence shown | Decision ID | Hard confirmation ID |
|---:|---|---|---|---|---|---|---|---|

Use exact tokens:

- round: the answer index for this criterion -- its first recorded answer is `1`, the next `2`, and so on, contiguous and increasing. It is not the narrowing round number;
- choices: the four level names in the buyer's own language, never a machine identifier — `blocker; hard limit; soft limit; not important` in English, and the shipped wording for other languages is in `CRITERION_LEVELS` in `scripts/_process_contract.py`. The identifier belongs in `Selected strength`, which the buyer does not read;
- consequences: `removes-before-ranking`, `ranks-only`, `revisit-after-broad-list`. `bonus-only` is retired: a bonus was always a soft limit and is recorded as one;
- raised by: `user` or `agent`;
- elicitation-table hard confirmation: `not-required` for a user-raised selection, otherwise a distinct `D-###`. The separate provenance table below still requires a fresh confirmation for every eliminating rule.

<!-- research-purchase:section=criterion-level-scale -->
## One scale per criterion, with the point below which we do not go

The question is not "how important is rain protection". It is "which level is the line below which we do not look" — one question, one answer. Everything above that point is automatically a soft limit: pleasant, it ranks, it never removes.

Levels run weakest to strongest, separated by ` · `. The blocker level must be one of them. Example: `dew and drizzle · ordinary summer and spring rain · heavy thunderstorm with wind · multi-day storm`, blocker `ordinary summer and spring rain`.

| Criterion ID | Levels weakest to strongest | Blocker level | Decision ID |
|---|---|---|---|

<!-- research-purchase:section=requirements -->
| Constraint ID | Requirement | Type: hard / soft-threshold / preference / context / residual-bonus / non-functional-constraint | Constraint kind: product / non-functional / availability / price | Field cardinality: single / multi / n/a | Boundary | Why | Activation / decision ID |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=hard-constraint-provenance -->
## Hard-constraint user provenance

Every hard row above maps one-to-one to a source item with explicit authority. A document quotation proves wording, not authority. Every authority, including `user-stated`, needs a separate criterion-specific confirmation in this project before it may exclude; authority describes where the proposal came from, not permission to eliminate products.

| Constraint ID | User source item ID | Authority: user-stated / user-approved-document / agent-proposed | Hard decision ID | Fresh confirmation ID |
|---|---|---|---|---|

<!-- research-purchase:section=hard-constraint-impact-confirmations -->
## Measured hard-constraint impact confirmations

When E2 first measures a hard product rule, show the before/after counts and strongest option lost. Record `none` when no option was lost. Use `confirmed` after the buyer approves a measured elimination. Use `deferred` only while before and after counts are equal and strongest lost is `none`; before the rule first removes any model, show the new impact and replace it with a buyer-confirmed row.

| Constraint ID | Before count | After count | Strongest lost option / none | Decision ID | Status |
|---|---:|---:|---|---|---|

<!-- research-purchase:section=hard-constraint-boundaries -->
## Hard product constraint boundaries

For each categorical hard product constraint, agree one reusable taxonomy before classifying models. Use labels stated by an official product/category page or a named verified source; agent memory is not evidence. If a label is accepted only when the same source contrasts it with an excluded class, record `label=>required contrast` under conditional rules and evidence it as `label+contrast:required contrast`. An `H-###` basis keeps the boundary provisional until the user confirms it as `D-###`.

| Constraint ID | Boundary ID | Evidence policy | Accepted source labels | Excluded source labels | Edge labels | Conditional acceptance rules | Basis ID |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=fact-contract -->
## Machine-readable fact contract

Declare the meaning of every field used by a hard constraint once. Scoring rejects a missing field or conflicting per-constraint label. Price fields also declare which observed price they represent. Project-aware scoring additionally requires structured `purchase_scope` input.

| Field | Constraint kind | Price condition: new / used / delivered / blank |
|---|---|---|

## Non-functional fields at E0

Choose `Enable / disable / undecided` for each relevant field: brand/manufacturing origin; sanctions/reputation; warranty/service region; ethical/environmental. An enabled field needs an Activation decision ID and must be verified for every candidate. Unselected incidental facts remain context.

| Field | Enable / disable / undecided | Cardinality: single / multi | Activation decision ID | Boundary / treatment |
|---|---|---|---|---|

An enabled single-valued field rejects a bare list. Source disagreement is `{"status":"conflicting","values":[...]}` and remains pending verification; different concepts use separate fields.

<!-- research-purchase:section=category-fact-profile -->
## Agreed category fact profile

Before a material narrowing cut, agree 10–15 category-specific fields that make target candidates understandable. Define them during the catalogue/fact pass already required for target candidates; do not expand deep evidence collection to every enumerated brand. Every target receives a value or an explicit `unknown`/`conflicting` fact row.

These rows drive the buyer's working table. `User label` and `Unit` become the column heading; when a field declares no parts below, its behaviour — numeric range filter, category dropdown, or text search — is derived from the recorded values. A physical tuple such as `442 × 420 × 161 mm` stays text: its first number is never treated as one axis.

| Field ID | User label | Unit | Relevance | Approval basis |
|---|---|---|---|---|

<!-- research-purchase:section=category-fact-parts -->
### Field parts

A field that measures more than one thing declares its parts here, and the canonical facts then record each part separately. `flysheet 3000 / groundsheet 9000 / taped seams` is three facts inside one sentence: written as three parts it becomes three sortable, filterable columns instead of one string nobody can compare.

Use separate `number` parts for each decision-relevant physical axis, with an explicit label such as width, height, or depth. If the source does not label the axes, keep the raw tuple in the plain field or record the affected parts as `unknown`; never assign axis meaning from number order.

A field with no row here keeps a single plain value and behaves exactly as before, so a project adopts parts one field at a time. A field that appears here records parts *instead of* a plain value, never both.

| Field ID | Part ID | User label | Unit | Type |
|---|---|---|---|---|

Types: `number` (sorts and range-filters), `money` (an amount whose Unit is its currency code, which is required), `flag` (`yes`/`no`/`unknown`), `enum` (a closed set, label it in the vocabulary below), `text` (free wording, substring filter only).

A field ID and a part ID are joined into one column key, so neither may contain `::`.

<!-- research-purchase:section=category-fact-vocabulary -->
### Value vocabulary

For an `enum` field or part, declare every value the sources use and the wording the buyer should read. This is the only place a recorded value is given other words, and it is agreed in advance for a closed set — a free-text fact is never translated, because inventing a rendering of what a source said would misreport the source.

Leave `Part ID` empty when the vocabulary belongs to a whole field rather than one of its parts.

| Field ID | Part ID | Value | User label |
|---|---|---|---|

## Quick scoring contract

In `quick`, this is the canonical home for simple weights and anchors; delete this table if profile comparison is sufficient. In `standard`/`full`, use the `preferences` note and keep only a link here.

| Criterion | Weight | Uncertainty class: required / important | Unit | Direction | Worst | Best | Unknown handling |
|---|---:|---|---|---|---:|---:|---|

- Uncertainty mode: analogy-penalty / interval
- Criterion-classification basis ID (`H-###` provisional or `D-###` confirmed):
- Penalties on 0–100: required 5 / important 2.5 / user-approved alternative

<!-- research-purchase:section=evidence-contract -->
## Scoring evidence contract

- Evidence contract version: 2

Declare requirements per factual criterion. Conditions are category-specific keys: for example, cycle-life may need temperature and end-of-life, while a price criterion needs its own market/condition fields. Experience criteria use `experience` and do not borrow factual provenance requirements.

| Criterion ID | Evidence policy: fact / experience | Identity scope: exact-sku / generation / family | Accepted source types | Required condition keys | Require revision: yes / no | Require exact location: yes / no |
|---|---|---|---|---|---|---|

## Evidence and coverage rules

- Coverage scope:
- Above-budget candidates remain visible during coverage.
- A hard budget cut requires a user decision ID after the removal impact is shown.
- Primary-source expectations:
- Accepted uncertainty:
- Model/fact search budget:
- User-provided evidence:

<!-- research-purchase:section=coverage-contract -->
## Machine-readable coverage contract

Copy only confirmed scope fields here. The inventory freeze stores the same fields as a snapshot; a later structural difference reopens coverage even if an agent labels it otherwise.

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
| Search language | |
| Comparison currency | |
| International market set | US, UK, DE, IT, PL |

`Buyer market code`, `Search language` and `Comparison currency` are the buyer's locale, asked together at the first gate and recorded machine-readably: the market code the enumeration surfaces use (`UA`), the BCP-47 tag search queries are written in (`uk`), and the ISO-4217 code every price is compared in (`UAH`). Search queries are formed in the search language on that market's own sites, never transliterated: a buyer whose language is not written in Latin letters gets a different market from a transliterated query than from one written the way his own shops write it, and the third pilot's five wholly missing brands are what that costs. `Buyer market code` is the machine-readable code the enumeration surfaces use for the buyer's own market, such as `UA`. The E1 gate reads this row and nothing else: the prose line in the decision context is written for a human and a gate that guessed a code out of a sentence would be guessing. A new project must fill it; a contract sealed before this row existed keeps passing E1 with a warning that names what could not be checked. `International market set` is the owner-approved country set for the international enumeration step, confirmed once at intake; the buyer may add or remove a country, and the gate reads this row and reports whether it used it or the default constant.

## Delegation and gates

| Stage | Agent work | User decision | Gate complete |
|---|---|---|---|
