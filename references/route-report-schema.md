# Route report schema

Use this reference during E1–E2 whenever one or more agents return discovery results. Agents write JSON route reports; they do not write canonical inventory tables.

## Required object

Every report contains exactly:

- `schema_version: 3`
- `route_id`, `brief_id`, and non-empty `lane_ids`
- `census_filters`: objects with `facet`, `visible_on`, and a recorded catalogue `source_id`; facets are limited to `product-category`, `sleeper-count`, `capacity`, or `season`
- `filter_declaration`: `none-applied` or `recorded-with-evidence`, consistent with `census_filters`
- `surfaces`, `brands`, and `models`
- `mentioned_models`: models named in a source the route read but not enumerated; may be empty
- `metrics`, `gaps`, and `conflicts`
- `unnamed_volume_declaration`: `none-found` or `recorded`
- `unnamed_segments`: when recorded, one or more bounded segment rows with market, estimated size, reason, and D/H basis

## Brief binding before merge

Run `sync_agent_brief.py` before dispatch. Every route report carries the exact
`Brief ID` generated from the approved scope, depth, mode, search budget, and
minimum route assignments. Before it writes any inventory row,
`merge_route_reports.py` applies one binding check to the whole report set:

- every report has the project's current `Brief ID`; mixed or stale IDs stop the merge;
- verified multi-route contracts satisfy route A and route B with distinct route IDs;
- each primary route covers all of its minimum lanes in one report;
- supplemental routes C/D and useful additional lanes remain allowed;
- a verified contract refuses a duplicate route ID, because two files from one route are not two independent routes.

`--check-binding-only` runs this exact preflight without writing the inventory.
It cannot prove that isolated agents did not see each other's results; do not
describe Brief ID binding as proof of execution isolation.

A populated legacy brief is migrated narrowly: reports must match the legacy
ID it actually records, such as `BR-001`, but the merge does not invent route
lanes or uniqueness guarantees that the old brief never stated. This preserves
archived multi-stage reports. Once a project has a verified generated contract,
the strict rules apply. A changed scope produces a new `Brief ID`; keep old
reports immutable and dispatch new reports under the new ID rather than editing
old evidence or mixing both IDs in one merge.

Each surface claim is exactly `models: N`, `listings: N`, `products: N`, or `not-published`. Do not add approximators such as `+` to the machine field; explain uncertainty in `access_reason`.

Each model records `brand`, `model`, `generation`, `catalogue_id`, `category_fit`, `category_fit_reason`, `status`, `census_band`, `hard_results`, `boundary_evidence`, `source`, `checked`, and `note`. `category_fit_reason` is required for `outside` and `boundary-unclear`, and is readable prose. `boundary_evidence` is never prose: leave it empty when no hard product boundary applies, or use the canonical `H-###@B-###=<label>` syntax. Free text may contain pipes; the merger escapes Markdown cells.

Each mentioned model records exactly `brand`, `model_text` verbatim as the source wrote it, `source`, `context` (the sentence the name appeared in), and `checked`. **No status, no band, no category fit, no catalogue ID**: the route is recording that a name went past, not making a claim, and a report that ships one of those fields through this channel is refused by name with `route-report-mention-carries-a-claim`. The merge lifts each row into the census as `status: unchecked`, `census_band: unknown`, `category_fit: boundary-unclear`, with a `MEN-<route>` catalogue provenance that distinguishes it from an enumerated model and keeps it out of every per-catalogue count. A mention whose generation-insensitive base identity matches a model some route enumerated is dropped and counted rather than doubled; the name a source writes carries no generation field, so `Pinguin Campus 4 Duralu` is matched against both `Campus 4` and `Campus 4 + Duralu`. The `MEN-` namespace is reserved: no declared surface may use it, and the route a lead names must be a route in the merge set. A promoted mention is a lead, never a finding: it cannot make a brand `relevant-models-found`, it never counts toward a surface's `models: N`, and it is never evidence for an absence claim. Nor may it close a `range` gap: closing one is what releases the brand's claim, so a lead that closed it would make the brand `relevant-models-found` by the back door. Only an enumerated in-class model closes a family's gap, and that is an allowlist, not a list of things to refuse: a catalogue ID outside the `MEN-` namespace, status exactly `in-class-candidate`, and category fit exactly `inside`, compared case-folded and stripped. A row missing either column is refused, because a row that says nothing about its own classification has not been classified. `out-of-class` closes nothing: it means the model was looked at and failed the class boundary, and closing its family's gap would release the very brand claim the gap withholds. `discontinued` closes nothing either. A gap whose only candidates fail those is reported open with the reason and the refused rows named. The merged route metrics report `mentions_recorded` and `mentions_promoted` per route, in the runs table and in the merge output; the route does not declare either number, because the promotion count is only knowable after every route's models are in hand.

The merge also flags a name that collapses several products into one title — `Coleman 4/6/8/10 Person Instant Camping`, `Kari 20/30` — by writing `Line name (<pattern>): looks like a product line — check` into the row's note and raising a `GAP-LINE-###` task to enumerate the line on the manufacturer's catalogue. The row keeps its status, its band and its candidacy: a regular expression may not remove a product from the census. Every row is scanned, whatever surface its name came from — a manufacturer catalogue prints line titles too, and `Coleman Instant Camping Tent (4/6/8/10 Person)` is Coleman's own — and the pattern that fired and the rows scanned per surface type are printed with the merge.

A model row records what its source wrote. Where the source gives a span — `4-5` sleepers, `2.8-3.1 kg`, `3000-5000 mm` — the span is what goes in the field; collapsing it to one number is a reading, and a reading belongs beside the quote and never in place of it. The merge compares the two: a row whose `note` or `hard_results` quotes a span while the value it carries is a single number inside that span is reported in `collection_span_errors`, by brand and model, with both texts. It is a collection error and it is named as one. The check reaches only as far as the quote survived: where the span was thrown away before the row was written there is nothing left to compare, which is why this is a rule about how a field is filled and not only a check the merge runs.

All enumerated values are closed contracts and are checked before merge. Surface access is `accessible`, `unchecked`, `403`, `channel-not-enumerable`, or `blocked-other`; surface type is `manufacturer`, `distributor`, `retailer`, `marketplace`, or `independent-index`. Category fit, census bands, model statuses, and brand statuses use the same shared constants as the canonical freeze validator.

Brand spelling is source evidence, not a route error. The merger automatically reconciles variants that differ only by case, spacing, punctuation, or diacritics and records every observed spelling in `route-brand-alias-review`. Broader token-prefix pairs such as `Nemo` and `NEMO Equipment` remain separate and appear as `needs-review`; name similarity never authorizes an automatic merge.

A sealed report can stop validating when the contract tightens under it, and then the merge refuses the very inputs its own producer seal names. Repair a copy rather than editing evidence in place:

```bash
python scripts/normalize_route_report.py --report ROUTE.json --output repaired/ROUTE.json
```

It repairs only what the report already says, with one exception: a `schema_version: 2` report is upgraded to 3 by inserting an empty `mentioned_models` array, because an absent array and an empty array say exactly the same thing about a schema-2 report — that route had no channel for a name it read in prose, so it recorded none. Both the insert and the version bump are printed as rewrites, and `mentioned_models_arrays_added` reports the shape change. A schema-3 report missing the array is not upgraded; it is malformed, and guessing what a route saw is the one thing this tool exists not to do. Otherwise it repairs only what the report already says: a missing `category_fit_reason` is copied from the row's own note, and a brand status outside the contract is mapped to the most conservative contract value that is still true. It refuses in place of inventing — a row that needs a reason and carries no note stops the repair. It never produces `no-models-in-class`: that is an absence claim needing a named triage source, and a blocked fetch or a failed extraction establishes only that nobody looked successfully. A failure therefore becomes `channel-unavailable` where the report says the channel failed and `unchecked` everywhere else; the tool refuses to run at all if its own table is ever changed to violate that. Every rewrite is printed so the mapping can be read line by line, and `category_fit_reason_key_added` reports the shape change the re-serialisation makes to rows no rewrite line mentions. Prefer re-running the route to repairing its report whenever the route can still be run.

Run `validate_route_report.py REPORT.json` before merge. Run:

```bash
python scripts/merge_route_reports.py --project PROJECT --report A.json --report B.json
```

The merge is the only supported writer for canonical catalogue/model rows. It deduplicates normalized identities, preserves route-only models, exposes conflicting records, writes route metrics and gaps, and seals the managed rows with their input digests.

## Census corrections

When the buyer authorizes a correction to the census — a row that names a range rather than a product, two rows that are one product in two colours — write a corrections file next to the route reports and pass it to the same merge:

```bash
python scripts/merge_route_reports.py --project PROJECT --report A.json --report B.json --corrections corrections.json
```

Never hand-edit the inventory to do this: it breaks the producer seal. Never rewrite a route report to do this: it falsifies evidence an agent actually collected. The merge applies the resolutions while it rebuilds, so the canonical layer is produced again rather than patched.

The file contains exactly `schema_version: 1`, a `corrections_id`, and a non-empty `resolutions` list. Every resolution contains exactly `resolution_id` (`RES-…`), `kind`, `brand`, `model`, `generation`, `evidence`, and `decision_id`, plus `duplicate_of` for `duplicate-of` and nothing else. `brand`, `model`, and `generation` name the candidate exactly as the census holds it; `evidence` contains exactly `source`, `checked`, and `observed`; `decision_id` is the `D-###` in the decision log that authorizes the change.

| Kind | Meaning | Effect | Gap |
|---|---|---|---|
| `range` | the name denotes a family, not one product | row removed | `GAP-COR-###`: the members were never enumerated |
| `duplicate-of` | this row and the named row are the same product | row collapsed into the survivor, whose note records that the variant existed | none: the product is still in the census |
| `not-this-category` | the row is a real product outside the category boundary | row removed | `GAP-COR-###`: recoverable if the boundary is revisited |
| `unconfirmed` | the row could not be confirmed as a distinct product | row kept, status `unchecked`, note marked | `GAP-COR-###`: confirming it is open work |

A `range` gap is read back, not merely written. Every merge and every freeze gate parses the `GAP-COR-###` rows out of the census, joins each to the correction row whose `Effect` names it, and asks whether the family has since been enumerated. A `range` gap is **closed** when the census holds at least one model row of the same brand whose name — model and generation together, because `Kaitum 4 / GT` writes half the name in the generation column — carries every distinctive token of the removed family. Capacity numbers, product-class words (`tent`, `person`, `osobowy`) and version suffixes are not distinctive; the removed row can never close its own gap; and a family whose name has no distinctive token left is reported rather than closed by a vacuous match. Both report `range_gaps_closed` and `range_gaps_open`, and each open one names the brand, the family and the decision ID that authorised the removal. A brand carrying an open `range` gap may not be recorded `relevant-models-found`: the freeze gate refuses with `relevant-models-found-with-open-range-gap`, because a family removed and never re-enumerated is open enumeration work against that brand, whatever else the census holds. A `GAP-COR-###` row whose correction row is missing is refused with `correction-gap-without-correction-row`.

Every kind that takes a product out of the census, or leaves it in unresolved, writes a gap. Only `duplicate-of` writes none, and only because the product is still there under the surviving row. `census-corrections` remains the complete ledger of every resolution, but it is not where the buyer looks: a removal invisible in the gaps table is a removal nobody reviews, and the boundary judgment behind `not-this-category` can be wrong — that is why `boundary-unclear` exists.

The merge recomputes what the correction invalidated: model coverage, the recorded target-band counts, and route reconciliation. A brand with no confirmed model row left — every row removed, or every survivor marked `unconfirmed` — stops reporting `relevant-models-found` in `route-brand-findings` and becomes `unchecked`; leaving the old status would let the census say both that a brand's models were found and that its only model could not be confirmed. The E1 `brand-coverage` triage row is not touched: it belongs to a sealed phase, and restating it needs `reopen_phase.py --phase E1`. The corrections table is inside the managed digest, and the corrections file's own digest joins the input digests in the producer seal.

Every merge, corrected or not, recounts `target-band-coverage` and opens a row for any accessible catalogue that has target-band models and no row — the ordinary recovery path is repair the reports and merge again, and that run needs the repair as much as a corrected one does. A catalogue whose target band a correction emptied keeps a row too, recorded at zero: without it the catalogue drops out of the set the gate requires rows for, and removing the last target row from a catalogue would clear the gate's complaint instead of answering it. The walk is the census agent's observation, not something the merged rows contain, so `Expected`, `Terminal`, `Basis ID` and `Reason` are left blank and the freeze gate reports the row as incomplete, naming the catalogue in `target_band_rows_incomplete`.

A capacity written as a range is banded by the range, not by one end of it. The merge reads a capacity range out of a row's note — a number pair a capacity word introduces or follows, so a band gloss such as `(at 5-6)` is never mistaken for the product's capacity — bands the row by its lower bound, or by the nearer band its span reaches, and writes `Capacity range (<low>–<high>): capacity is a range, banded by its lower bound; band <band>` into the note. The merge reports `capacity_range_rows` and `capacity_range_rows_rebanded`, every reband named: a census that quietly changes bands is a census nobody can audit. The freeze gate re-derives the same thing and refuses `census-band-ignores-capacity-range` when a recorded band disagrees with the range, and `capacity-range-marker-missing` when a range row carries no marker. `Pinguin Tornado 4 Duralu` is why: the maker writes 4–5, the third pilot read the upper bound, banded it `adjacent-upper` and narrowed it out.

Every merge also reports `census_drift`: the rows this rewrite adds, the rows it removes with and without a correction behind them, and every model or brand status it re-labels, measured against the census it replaces. A re-merge is a full rewrite of the canonical layer, so without this a row can appear or vanish in silence — which is how the third pilot's census lost two real rows.

**A row the previous census held and this merge's inputs do not stops the merge.** Dropping a route report from a re-merge would otherwise delete its rows by omission: no correction, no evidence, no trace. The merge refuses with `census-rows-dropped-without-declaration` and names every row. A drop the buyer has recorded is allowed with `--accept-dropped-rows D-###`, checked against the decision log, and each dropped row becomes a `GAP-DROP-###` row in the gaps table — unenumerated rather than resolved, and visible where the buyer reads.

**Only positive evidence may remove a row.** Every removing kind must name a source that shows what the row actually is — a manufacturer page listing the family's capacities, two product pages with one specification sheet. A resolution with no evidence, or with evidence that is not a source reference (a URL, or a recorded `CAT-…` surface), is refused with a named issue rather than applied, as is a resolution naming a candidate the census does not hold. There is no kind that removes a row for not being found, and there must never be one: an agent that searched and failed produces a gap or an `unconfirmed` mark, never a deletion. Two "does not exist" verdicts were produced against the third pilot and both were wrong — `Browning Camping — Spartan 4` has a live manufacturer page, and `Husky — Baren 4 Classic` is sold by Sportisimo across CZ and SK. A rule that deleted on failure to find would have removed two real tents and nobody would have seen them go.

**What this check cannot do.** It checks that the evidence is a reference and that the decision exists; it never checks that the source supports the claim. A `range` resolution against a genuine single product, citing an unrelated but real page, is accepted and the row is removed. What the rule buys is a change of cost and of visibility: a removal can no longer be a shrug, it has to name a source, a date, an observation and a `D-###`, and all four are written into the census where the buyer sees them next to the row that went. Do not read the check as verification. The reviewer of a corrections file is the buyer, and the corrections table exists so there is something to review.

When the user explicitly supplies a reference registry, run:

```bash
python scripts/backtest_registry.py --inventory INVENTORY.md --registry REGISTRY.json
```

Record every miss and its treatment in the managed reference-regression tables. Never search neighboring project folders for a registry automatically.
