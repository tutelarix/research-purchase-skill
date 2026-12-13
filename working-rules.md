# Small purchase handoffs

Use only the requested scope, allowed sources and agreed effort. A buyer's list
is enough to start; no search history or project is required. Convert ordinary
input explicitly. Keep uncertain identities separate, especially similar trims.
Probe difficult evidence on a small varied sample before scaling. Ask for the
load before calculating loaded weight; propose curb weight separately if useful.
Never replace an approved criterion without the buyer's approval.

Keep exact names, original quotations, units, measurement conditions and dates.
Use `unchecked`, `inaccessible`, `no_result`, `conflicting` and `verified` distinctly.
A gap is never zero or a failed criterion. Explain a gap that could change the
choice; ask one buyer question while independent authorized work continues.

For web research, search snippets are leads only. Positive or negative snippets
alone never count as inspected pages, verified facts or grounds to exclude.
Confirm a specification or availability on an opened
product or catalogue page that identifies the exact variant and states the fact.
Check conflicting claims against another allowed source within the agreed effort.
Keep unresolved conflicts open. If an offer is unavailable, check another permitted
seller when applicable. Record absence at that seller only. Wider availability
stays unknown unless confirmed. Respect single-store and supplied-only limits.

## Packet and updates

`version: 1` is required. The five collections are lists of objects with stable
string `id` fields. Supply only applicable collections. `task`, when supplied,
contains `outcome`, `restrictions`, `effort`, `authorized_exclusions`, and `market`
where relevant. When the buyer agrees to compare offers, record their filters
once in `task.offer_scope`, for example `{"market":"UA","currency":"UAH","condition":"new"}`.
Reuse them in price selection, the table and comparison. A narrower scenario
must respect the saved filters. Keep uncertain prices open.
Product `variant` may explicitly say `unknown`. Offers belong in
separate observations (include `seller`, condition, currency and `offer_id`).
Sources use direct URL or supplied location, original `text` and `date`. Attempts
record `scope`, `outcome`, `date` and optionally location/source reference.
Observations use product ID, field and status; verified values require source ID
and date. Include unit/conditions when applicable. `validate` checks local shape;
`merge` also resolves references against the receiving state. Sources require
nonblank location, original text and date; verified observations require a
nonblank source ID/date and a meaningful value (zero and false remain valid).
Observation corrections must retain the product ID and field. Unsupported
top-level keys are rejected; do not send a top-level `offers` collection.

A concrete supplied list enriched with one verified value and one open field:

```json
{
  "version": 1,
  "products": [
    {"id": "a", "name": "Example 20", "variant": "20 L EU"},
    {"id": "b", "name": "Example 20", "variant": "25 L EU"}
  ],
  "sources": [{"id": "s1", "location": "supplied:manufacturer-sheet", "text": "Net weight 12 kg", "date": "2026-12-12"}],
  "observations": [
    {"id": "o1", "product_id": "a", "field": "weight", "status": "verified", "value": 12, "unit": "kg", "conditions": "net, unloaded", "source_id": "s1", "date": "2026-12-12"},
    {"id": "o2", "product_id": "b", "field": "weight", "status": "unchecked"}
  ]
}
```

To merge this packet, add `transfer_id: "specs-1"` and `base_revision: 0`.
The receiving project becomes revision 1. A correction adds a new observation:

```json
{
  "version": 1, "transfer_id": "specs-2", "base_revision": 1,
  "observations": [{"id": "o3", "product_id": "a", "field": "weight", "status": "conflicting", "value": 13, "unit": "kg", "corrects": "o1", "conditions": "new supplied sheet; unresolved"}]
}
```

Keep both observations. `corrects` identifies a correction, not automatic proof
that the new claim wins. Evidence and decisions are append-only. A changed ID
payload is rejected. Product field edits instead provide `before` covering
exactly changed fields, for example `{ "id": "a", "variant": "20 L UK",
"before": {"variant": "20 L EU"} }`. This preserves other fields and rejects
conflicting stale writes. A stale transfer adding independent evidence is safe.

Decisions require `kind` (`buyer_removal`, `criterion`, `selection`, `scope`),
`buyer_words`, explicit `product_ids`, `fields`, `rule`, `status` (`active` or
`revoked`) and `predecessor` (null initially). Include a `proposal` when needed.
An empty ID/field list grants no implicit global authority. A buyer removal and
an evidence-backed failed criterion are different reasons; link criterion
evidence explicitly in `observation_ids` (a list of nonblank IDs). Use the same
nonblank text rule on the criterion and the finding. Never infer permission from free text.
To revoke a decision, append a new ID with status `revoked`, the original exact
scope/rule and predecessor ID. Retain the original. A revoked decision must point to an active, not-yet-superseded predecessor
with identical kind, product IDs, fields and rule. Cycles and branching from an
already superseded predecessor are rejected. A predecessor superseded by a
later scoped decision no longer grants authority; a revoked leaf grants none.
Restore or revise only the buyer-approved scope, with their original words.

For a restricted `task.restrictions.origin_source_ids`, retain the immutable
original task and append a buyer-approved source addition as a decision:
`{"id":"scope-1","kind":"scope","buyer_words":"Also use s2", "product_ids":[],
"fields":["origin_source_ids"],"rule":{"add_origin_source_ids":["s2"]},
"status":"active","predecessor":null}`. The named sources must already be
retained (or included in the same transfer). Example: original `["s1"]` permits
only s1; this decision permits s1 and s2. Free text or a generic scope decision
never expands sources. Revoke this exact decision normally to remove just its
grants; retain all source evidence and decision history. Corrections still need
the same source location, and seller/site restrictions still apply.

For `purchase-choice.json` from a table, use `read_table_choice(current, handoff)`
before accepting a single buyer instruction. Verify the sender and intent.
A selection names candidates for further attention. It never excludes the rest.
Only explicit removal applies a cut. Revoke by referencing the original choice.
Active table choices bind the exact identity, including brand, SKU and effective
market (product market, falling back to task market). Revoke the choice before
changing bound metadata, or use a new product ID.

Only the authorized lead writes. Pass accepted scoped patches to
`save_project(path, patch, expected_revision)`. Retry the identical transfer ID
and payload after an uncertain outcome; never invent a new ID for that retry.
A retry returns current state unchanged; its original accepted revision remains
in `transfers`. Receipts retain the SHA-256 digest of the canonical patch and its accepted revision.
Evidence and decisions remain in their collections. `product_history` retains
transfer ID, revision, original `before` and changed `after` fields for recovery.
The API is an integrity helper, not a user-permission detector.

Persistence uses a POSIX advisory lock and same-directory atomic replacement.
All writers must use this helper. Parent directories must exist. A failed
replacement preserves the prior file. No network filesystem or power-loss
survival guarantee is made. Chat-only users can transfer the same packet as an
attachment or portable table without executing Python.

### Portable packets and stored projects

A portable packet contains `version`, optional `task`, and the five evidence and
decision collections. A stored project also carries `revision`, transfer
receipts and optional `product_history`; these are write bookkeeping, not packet
fields. Analysis readers use `exchange.as_packet()` to copy the materialized
snapshot into a portable packet before loading it at revision zero, including
when a self-contained snapshot carries a positive original `base_revision`.
Discovery reconciliation retains the saved revision and receipts while applying
findings to an internal copy. A fresh finding without transfer metadata uses
the current revision. Keep an explicit base revision for earlier work.
The original project, receipts and history remain untouched. Incremental
writes still use the original strict `validate`/`merge` path and revision rules.
Changing a product name or variant once evidence or decisions depend on it
requires a new product ID. Evidence or decisions prepared before an identity
change cannot be appended against the changed identity; refresh the handoff.
Unknown origin source IDs remain visible as follow-up work and cannot authorize
restricted discovery.

Source corrections inherit candidate-origin permission and supersede catalogue
coverage only when their retained `location` matches exactly at every hop.
A citation-only correction retains the map until an explicit replacement.
Changed locations remain evidence and need direct approval as candidate origins.
For an explicitly linked, identified price offer (same exact variant, seller,
offer ID and market), correcting misstated quantity, terms, currency or unit retires the
old price even if the replacement is unchecked. A genuinely separate pack needs
a separate offer identity or must not claim to correct the earlier offer.
