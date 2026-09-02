<!-- research-purchase:id=inventory -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — canonical inventory

## Coverage snapshot

- Scope and date:
- Channels checked and access limitations:
- Open gaps:
- Total candidates:
- Eligible / pending verification / excluded:
- Exploration band:

<!-- research-purchase:section=enumeration-surfaces -->
## Manufacturer enumeration surfaces

Use at least three different surface types, at least two markets, and at least one non-local market. Allowed types: `marketplace`, `retailer`, `distributor`, `retailer-brand-facet`, `independent-test-index`, `industry-directory`, `editorial-category-roundup`, `manufacturer-directory`. The four retail channels — `marketplace`, `retailer`, `distributor`, `retailer-brand-facet` — count as one type for the different-type rule, so three shop pages are still one look at the market.
Build the brand list from the buyer's market before any open search, in order: (1) the national aggregator's brand list for the category, (2) the national distributor's brand list, (3) the category pages of the two largest national retailers, (4) international surfaces. Steps 1–3 are mandatory and each is a recorded row here. The E1 gate reads the `Buyer market code` in the decision contract and requires, in that market and accessible, one `marketplace` row (the aggregator), one `distributor` row, and two `retailer` or `retailer-brand-facet` rows (the two largest national retailers). It names the classes it did not find. A project whose contract has no `Buyer market code` row at all was sealed before this rule: the gate warns, names what it could not check, and does not fail.
Write `Brands found` as a leading integer with an optional explanatory text suffix, for example `66 (12 in category)`. The leading integer is the machine-readable lower bound; keep the suffix when it clarifies scope.

| Surface ID | Type | Source | Market | Locality | Date | Access | Brands found |
|---|---|---|---|---|---|---|---:|

<!-- research-purchase:section=census-search-log -->
## Compact census log (`quick`)

Keep these rows empty in `standard`/`full`, where route registers own them.

| Pass: census / classification | Lane | Query family | Surface | Query/partition | Constraint IDs applied | Rows found |
|---|---|---|---|---|---|---:|

<!-- research-purchase:section=execution-metrics -->
## Compact route metrics (`quick`)

| Route | Surfaces | Pages/partitions | Unique models | Duplicates | Elapsed minutes | Token usage | Stop reason |
|---|---:|---:|---:|---:|---:|---|---|

<!-- research-purchase:section=brand-coverage -->
## Brand coverage

- Enumerated total: 0
- Checked total: 0
- Unchecked: 0
- Channel unavailable: 0
- Catalogue not enumerated: 0
- Out of category scope: 0
- In-scope total: 0
- Enumerated coverage fraction: 0/0
- In-scope coverage fraction: 0/0
- Coverage fraction: 0/0
- Freeze gaps basis ID: none

Statuses: `relevant-models-found`, `no-models-in-class`, `out-of-category-scope`, `unchecked`, `channel-unavailable`, `catalogue-not-enumerated`. A brand that makes tarps but no tents is `out-of-category-scope`; a brand that makes tents but no model in the requested class is `no-models-in-class`. Both negative statuses require a named triage source and a short note; otherwise use `unchecked`. Keep both coverage fractions visible so scope triage cannot hide raw enumeration coverage.

A truncated enumeration is internally consistent, so every report it produces looks complete. `Models ours` is how many model rows this census holds for the brand and is checked against the census; `Models catalogue` is the count the maker's own catalogue publishes, with the source and the date it was read. `relevant-models-found` and `no-models-in-class` each require all three — an absence claim is a claim about the maker's catalogue too — and a brand table written before these columns existed satisfies neither. Write `Models catalogue` as `not-published` when the maker's catalogue was walked and publishes no total of its own, record the walk in the catalogue-depth-evidence table, and never fill the count by counting the rows you entered. When the maker's catalogue was not enumerated, the status is `catalogue-not-enumerated` — a visible state, never blank and never silently `relevant-models-found`. The freeze gate reports `models_ours / models_catalogue` per brand and names every brand below the threshold it prints.

| Brand | Enumeration surface IDs | Status | Triage source | Checked date | Models ours | Models catalogue | Catalogue source | Catalogue checked | Relevant models / note |
|---|---|---|---|---|---:|---:|---|---|---|

This table measures the enumerated universe, not the complete market. Keep every enumerated brand visible through inventory freeze.
With open gaps, use a confirmed user decision `D-###` or an agent working hypothesis `H-###`. An `H-###` makes the gate provisional and must not be presented as user approval.

<!-- research-purchase:section=category-boundary -->
### Category boundary

This defines what one census unit is. It is not a buyer requirement and cannot encode budget, material, feature, or performance preferences.

| Boundary ID | Comparison unit | Included | Excluded | Basis ID |
|---|---|---|---|---|

<!-- research-purchase:section=census-facet-plan -->
### Census facet plan

Only `listing-tile` or `catalogue-facet` fields may direct census effort. Product-page specifications never narrow census.

| Facet | Visible on | Purpose |
|---|---|---|

<!-- research-purchase:section=capacity-bands -->
### Capacity bands

The target band is exhaustive. Adjacent bands are shallow and remain visible as near misses; they are never silently deleted.

| Band | Values | Walk rule | Terminal | Basis ID |
|---|---|---|---|---|

<!-- research-purchase:section=model-catalogue-surfaces -->
## Model catalogue surfaces — E2.1

Run this only for brands marked `relevant-models-found`. Prefer the confirmed buying market; label a global fallback. Type every stated count as `models: N`, `listings: N`, or `products: N`; a bare integer is invalid. Only `models: N` from a manufacturer surface binds coverage. Otherwise write `not-published` and complete the separate depth-evidence table. Never derive a claim by counting the rows entered below.

| Catalogue ID | Brand | Market | Surface type | Source | Date | Access | Claim | Access reason | Alternative scope |
|---|---|---|---|---|---|---|---|---|---|

Surface types: `manufacturer`, `distributor`, `retailer`, `marketplace`, `independent-index`.

<!-- research-purchase:section=catalogue-depth-evidence -->
## Catalogue depth evidence

For an accessible `not-published` catalogue with three or fewer rows, prove one bounded exit: reach the final page, name a second recorded surface, or keep a D/H gap.

| Catalogue ID | Pagination trace | Last page reached | Second surface ID | Gap basis ID | Reason |
|---|---|---|---|---|---|

<!-- research-purchase:section=catalogue-shortfall-waivers -->
## Published-count shortfalls

| Catalogue ID | Recorded | Published | Reason | Basis ID |
|---|---:|---:|---|---|

<!-- research-purchase:section=target-band-coverage -->
## Target-band coverage

Total catalogue volume cannot close a target-band gap. `Terminal=yes` means the target facet or partition was walked to its end.

| Catalogue ID | Target band | Expected | Recorded | Terminal | Basis ID | Reason |
|---|---|---|---:|---|---|---|

<!-- research-purchase:section=canonical-producer -->
### Canonical table producer

Do not hand-author this row. `merge_route_reports.py` writes it together with canonical catalogue and model rows.

| Tool | Run ID | Input digests | Managed digest | Date |
|---|---|---|---|---|

<!-- research-purchase:section=route-report-runs -->
### Merged route runs

| Route | Brief | Lanes | Surfaces | Brands | Models | Pages/partitions | Duplicates | Elapsed minutes | Token usage | Stop reason | Unnamed volume | Input digest | Mentions recorded | Mentions promoted |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|---:|---:|

<!-- research-purchase:section=route-brand-findings -->
### Route brand findings

| Brand | Status | Route IDs | Source IDs |
|---|---|---|---|

<!-- research-purchase:section=route-brand-alias-review -->
### Route brand alias review

Exact normalized variants differ only by case, punctuation, spacing, or diacritics and are merged automatically while preserving their observed spellings. Candidate rows are not merged automatically; review them as possible aliases without treating name similarity as proof.

| Kind | Canonical brand | Observed spellings | Route IDs | Status |
|---|---|---|---|---|

<!-- research-purchase:section=census-corrections -->
### Census corrections

Written by `merge_route_reports.py --corrections` from a buyer-authorised corrections file. This table is the complete ledger of every resolution; every kind except a collapsed duplicate also writes a route gap, because a removal invisible in the gaps table is a removal nobody reviews. Every row names positive evidence for what the census row actually is and the `D-###` that authorised the change. No kind removes a row for not being found: a search that failed produces a route gap or an `unconfirmed` mark, never a deletion. The check proves the source is a reference and the decision exists, never that the source supports the claim — that reading is the buyer's, which is why the evidence is written here next to the row that went.

| Resolution ID | Kind | Brand | Model | Generation | Decision ID | Source | Checked | Observed | Effect |
|---|---|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=route-report-gaps -->
### Route gaps

A correction gap is read back, not only written. A `range` gap closes when the census holds a model row of the same brand carrying every distinctive token of the removed family — capacity numbers, product-class words and version suffixes are not distinctive, and the generation column is part of the name. A brand with an open `range` gap may not be recorded `relevant-models-found`.

| Gap ID | Route | Scope | Reason | Basis ID |
|---|---|---|---|---|

<!-- research-purchase:section=route-report-conflicts -->
### Route conflicts

| Conflict ID | Routes | Identity | Field | Values |
|---|---|---|---|---|

<!-- research-purchase:section=route-reconciliation -->
### Route set difference

| Route | Models found only by this route |
|---|---|

<!-- research-purchase:section=model-coverage -->
## Model coverage

- Triaged relevant brands: 0
- Catalogues enumerated: 0
- Catalogue unavailable: 0
- Catalogue coverage fraction: 0/0
- Catalogues with published claim: 0/0
- Models enumerated total: 0

| Brand | Model | Generation | Catalogue ID | Category fit | Status | Census band | Hard results | Boundary evidence | Source | Checked | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|

Statuses: `in-class-candidate`, `out-of-class`, `discontinued`, `unchecked`. This table is the model census before it is the candidate list: copy every visible model in the broad class first, then classify every copied row. Candidate inventory may not contain an identity absent from this census. Hard constraints, budget, pole material, construction preferences, and desired features never filter what is copied. Record each hard product check as `H-###=pass`, `H-###=fail`, or `H-###=not-published`. Pass/fail require the source label `H-###@B-###=<label>`; a conditional label uses `H-###@B-###=<label>+contrast:<required same-source contrast>`. `not-published` has no boundary-evidence token and the note must contain `Open question: ...`. It keeps the model in class and requires the candidate to be `pending-verification` with review state `needs-spec-check`; it never excludes. Every out-of-class row names at least one verified failed product constraint. Historical rows without the boundary-evidence column remain visibly `unchecked`; preserve any old verdict only in the note as unverified history. Catalogue failure belongs in the catalogue-surface table, never as a fake model row. Visible `unchecked` rows create an open model gap.

A model named in a source a route read is promoted here by the merge as a lead: status `unchecked`, band `unknown`, category fit `boundary-unclear`, and a `Catalogue ID` in the `MEN-<route>` namespace that no catalogue surface can occupy. A lead is never a finding: it cannot make a brand `relevant-models-found`, it never counts toward a surface's `models: N`, and it is never evidence for an absence claim. It is not a special category either: it joins the ordinary data-collection queue as a model whose data nobody has collected, it is an open model gap at the freeze gate like any other `unchecked` row, and the blocker and unknown-value machinery decides its fate. `Pinguin Campus 4` — the tent the third pilot's buyer finally chose — was quoted in a source a route read and never became a candidate, because there was nowhere to put it.

A marketplace title may name a product line rather than a product — `Coleman 4/6/8/10 Person Instant Camping` is four tents, `Nordisk Kari 20/30 Mesh` is two. The merge scans every row, whatever surface its name came from — makers print line titles too — and marks a suspect name in its Note as `Line name (<pattern>): looks like a product line — check`, then raises a `GAP-LINE-###` enumeration task against the maker's own catalogue. The row keeps its status, its band and its candidacy: nothing is removed on the strength of a regular expression. A marketplace title is still never a canonical model name — canonical names come from the manufacturer's catalogue, and marketplace rows carry price and availability only.

Schema 4 census bands are `target`, `adjacent-lower`, `adjacent-upper`, `outside-band`, and `unknown`. A band controls search effort, never eligibility.
A capacity written as a range bands by the range: its lower bound, or the nearer band its span reaches, never its upper bound. The row carries `Capacity range (<low>–<high>)` in its Note so the reband is visible. `Pinguin Tornado 4 Duralu` is the case: the maker writes 4–5, the census recorded five-person, and it was narrowed out of a four-person search.
Category fit is `inside`, `outside`, or `boundary-unclear`. An outside-boundary row remains accounted for but cannot be an in-class candidate. Its route report carries a readable `category_fit_reason`, which the canonical merger preserves in Note. Boundary evidence remains machine-readable hard-constraint evidence and never carries prose.

<!-- research-purchase:section=unnamed-segments -->
## Accounted unnamed segments

Use one segment row for unstable marketplace volume with no durable brand/model identity. Do not inflate it into invented models or hide it.

| Segment ID | Route IDs | Market | Estimated size | Why not enumerated | Basis ID |
|---|---|---|---:|---|---|

Every route report explicitly declares `none-found` or `recorded`; `recorded` must produce at least one row here. The route IDs make an omitted or conflicting declaration visible.

<!-- research-purchase:section=reference-regression-choice -->
## Reference-regression choice

Ask once before E2 freeze whether the buyer has a prior registry or comparison list. Record either `supplied` with its registry ID, or `none-exists`. This is a user decision, never an agent assumption.

| Choice | Registry ID / none | Decision ID | Note |
|---|---|---|---|

<!-- research-purchase:section=reference-regression-source -->
## Supplied reference regression

Create a source row only when the recorded choice is `supplied`. Never discover an adjacent project automatically.

| Registry ID | Source | Declared by | Date |
|---|---|---|---|

<!-- research-purchase:section=reference-regression-results -->
`Recovered enumerated` is the recall number: registry models the census holds as enumerated rows. `Recovered as lead` counts registry models present only as promoted mentions — names nobody has checked yet. The two are never summed; every expected model is in exactly one of the three columns.

| Registry ID | Expected | Recovered enumerated | Recovered as lead | Missing | Basis ID |
|---|---:|---:|---:|---:|---|

<!-- research-purchase:section=reference-regression-misses -->
| Registry ID | Model | Reason | Basis ID |
|---|---|---|---|

Gate metrics use `model_metric_semantics: boundary-evidence-v1`. Read `model_rows_total`, `models_class_evidenced_total`, `models_without_class_evidence_total`, and `new_class_evidenced_candidate_count`; do not compare them with pre-boundary raw counters of similar names.

<!-- research-purchase:section=candidate-inventory -->
## Candidate inventory

| ID | Brand | Model | Version/SKU | Generation | New/used | Discovery lane | Budget status | Eligibility | Review state | Research priority | Failed constraint IDs | Exclusion/reserve reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|

Eligibility: `eligible`, `pending-verification`, or `excluded`. Review state describes workflow progress such as `discovered`, `facts-partial`, or `ready-to-score`.
`Research priority` is `target`, `watchlist`, or `not-prioritized`. It controls E3 effort, not eligibility: soft budget, power, comfort, or beginner fit never become an out-of-class verdict. It also never decides what the buyer sees: the generated table opens a candidate as discarded only when `Exclusion/reserve reason` names the `D-###` decision in which the buyer set it aside.
`Excluded` requires one or more `H-###` IDs from the decision contract whose verified kind is `product` or `non-functional`; free text alone never excludes a candidate.
Above-budget candidates remain visible during coverage. A hard budget cut requires a user decision ID after the number removed and the strongest lost utility-for-premium pair are shown.

<!-- research-purchase:section=category-profile-completion -->
## Category fact profile completion

Do not hand-author a completion claim. Use `validate_project.py --gate category-profile-review`; its report derives agreed-field count, target count, required fact rows, recorded rows, and unresolved facts from the canonical tables. It reads what the buyer was shown from the generated working table (`scripts/build_category_table.py`), so regenerate the table after changing facts and before claiming the gate.

<!-- research-purchase:section=candidate-provenance -->
## Candidate provenance

Keep the original candidate ID when an official catalogue confirms an existing identity. A genuinely new catalogue discovery starts at `E2.1`.
Identity uses normalized brand, model, and generation. If a legacy model row has no generation, it may match only one candidate with that brand/model; multiple generations make the row ambiguous.

| Candidate ID | First seen step | First seen source ID | Source catalogue IDs | Identity key |
|---|---|---|---|---|

<!-- research-purchase:section=triage-yield -->
## Last triage batch

| Batch ID | Brand IDs | Candidate IDs added | Unchecked remaining |
|---|---|---|---:|

<!-- research-purchase:section=coverage-contract-snapshot -->
## Coverage contract snapshot at freeze

- Freeze basis ID:
- Freeze date:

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

## Quick price and feature ledger

In `quick`, this is the canonical home for delivered price and differentiating features. In `standard`/`full`, link to the `prices` and `features` notes instead of duplicating rows.

<!-- research-purchase:section=current-prices -->
| Model/SKU | Offer ID | Seller | Delivered cost | Currency | Checked | Differentiating feature | Evidence | Decision impact |
|---|---|---|---:|---|---|---|---|---|

<!-- research-purchase:section=delivered-cost-gaps -->
### Quick delivered-cost gaps

| Model/SKU | Known components | Missing components | Current subtotal | Currency | Estimate allowed: yes / no | Decision impact | Checked |
|---|---|---|---:|---|---|---|---|

<!-- research-purchase:section=offer-lifecycle -->
### Quick offer lifecycle

| Offer ID | Model/SKU | Seller/source | State: active / sold / withdrawn / expired / unknown | First seen | Last checked | Supersedes / replaced by | Revalidate when |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=availability-checks -->
## Quick availability checks

In `quick`, record channel facts here. In `standard`/`full`, keep this table empty and use the canonical table in `21 — Prices and availability`.

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help | Relevance evidence |
|---|---|---|---|---|---|---|---|---|---|

Channel types: `manufacturer-shop`, `authorized-dealer`, `retailer`, `marketplace`, `price-comparison`, `used-market`, `other`. Access: `accessible`, `403`, `channel-not-enumerable`, `blocked-other`. Offer: `in-stock`, `to-order`, `out-of-stock`, `discontinued`, `not-found`, `unknown`. `Relevant=no` requires official evidence. Availability is derived with `validate_project.py --gate availability-review`; do not author an absolute `unavailable` verdict.

## Reconciliation and freeze

- A only / B only and explanations:
- Adjacent-model and final gap search:
- [ ] User reviewed the coverage report
- [ ] Inventory frozen
- Decision ID:

## Narrowed-list decision after discovery

- Agent recommendation and reason:
- User's desired size or range:
- Actual size:
- Profiles/classes that must remain:
- Narrowing decision ID:

| Model/SKU | Preliminary profile/class | Why it continues | Critical unknown | User decision |
|---|---|---|---|---|
