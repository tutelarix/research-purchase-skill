<!-- research-purchase:id=facts -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — canonical facts and sources

| Model | Generation | Exact SKU | Field | Value | Unit | Evidence status | Source type | Source | Checked | Revision | Exact location | Conditions: key=value | Conflicts and dispositions | Short evidence | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Statuses: `verified-primary`, `corroborated`, `anecdotal`, `conflicting`, `unknown`.
Source types: `manufacturer-datasheet`, `manufacturer-manual`, `manufacturer-page`, `independent-test`, `seller-card`, `owner-report`, `bounded-search`.
A competing claim closes only with disposition `resolved`, plus its reason and source. Otherwise the scored fact remains `conflicting`.

<!-- research-purchase:section=category-facts -->
## Category profile facts for target candidates

Use the 10–15 fields agreed in the decision contract. A missing value is a row with status `unknown`, a named bounded search result under Source, and a checked date; never omit the row.

This table is what the buyer's working table is generated from, cell for cell. Value, Unit, Evidence status, Source and Checked are copied into it verbatim, and the gate fails if the two disagree, so correct a fact here and regenerate rather than editing the table.

Record a field that declares parts in the parts table below instead of here; a field either has a plain value or has parts.

| Model key | Field ID | Value | Unit | Evidence status | Source | Checked |
|---|---|---|---|---|---|---|

## Scoped absence claims

For availability, tests, spare parts, failure reports, features, or models, write `Not found in the named accessible sources as of DATE`. Name checked and inaccessible sources and the next bounded check. A finite search does not prove universal absence.

## Critical unknowns and search budget

| Model/SKU | Field | Why it matters | Passes already used | Expected value by analogy | Analogy basis | Uncertainty class | Penalty | Targeted user help / next action | Decision impact | User decision |
|---|---|---|---|---|---|---|---:|---|---|---|

Use `pending-verification`, not analogy, for every unknown hard-constraint fact.

The same rule applies to each enabled `non-functional-constraint`: missing or conflicting → pending-verification. Open `CF-###` for conflicting evidence. Unselected incidental facts remain context.

<!-- research-purchase:section=category-fact-part-values -->
## Category facts recorded as parts

A `number` part holds one scalar measurement. A tuple such as `442 × 420 × 161 mm` belongs in the plain raw field unless the source labels the axes; without labels, record width/height/depth parts as `unknown` instead of guessing their order.

One row per model, field and declared part. Each part carries its own evidence status, source and checked date: a part collected from a different page, or still missing while its neighbours are known, has to be able to say so, and a shared row would hide it.

A part nobody could establish is recorded, not omitted: the unresolved value, status `unknown`, the bounded search under Source, and a checked date. That counts as covered. A `money` part recorded this way leaves `Unit` empty — there is no currency for a price that does not exist — but it may not carry a figure, because an amount and its currency are recorded together or not at all.

| Model key | Field ID | Part ID | Value | Unit | Evidence status | Source | Checked |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=category-fact-conversions -->
## Recorded conversions

The part row holds what the source said — `499` and `PLN` stay `499` and `PLN`. A converted figure is arithmetic performed on that fact, so it lives here, beside the rate it was produced with and the source of that rate. Only a `money` part whose recorded currency is not the comparison currency needs a row. Without one a foreign amount stays foreign: it is shown as listed, is not ranked against amounts in another currency, and no rate is invented for it.

`Converted unit` must be the comparison currency and must differ from the currency the part row records; `Rate` and `Rate source` are required. The buyer sees both numbers, with the converted one marked as derived and naming its rate.

**Migration.** A project written against the earlier direction holds the *converted* amount in the part row and the *original* in this table. Swap them: move the recorded amount and its currency into the part row, and the converted amount and the comparison currency into `Converted value` / `Converted unit`. `Rate`, `Rate source` and `Checked` are unchanged. Until that is done the gate fails with `category-profile-conversion-row-invalid`, because `Converted unit` holds a currency that is not the comparison currency.

| Model key | Field ID | Part ID | Converted value | Converted unit | Rate | Rate source | Checked |
|---|---|---|---|---|---|---|---|

<!-- research-purchase:section=reliability-evidence -->
## Reliability evidence ladder

Recurring forum reports are narrative evidence, not a defect rate. Promotion into scoring requires a recorded user decision and a new criteria/weight version.

| Model/SKU | Topic | Evidence tier | Exact scope | Finding | Counter-evidence | Treatment | Approval decision | Checked |
|---|---|---|---|---|---|---|---|---|

Evidence tiers: `recall-regulator`, `owner-survey`, `recurring-failure-thread`, `service-bulletin`, `parts-service-evidence`. Treatment: `narrative-only`, `record-only`, or `scoring-criterion`.
