---
name: purchase-compare
description: Compare exact purchase candidates, explain trade-offs and reversibly narrow with buyer authorization.
---

# Compare purchase candidates

Read [working rules](working-rules.md) and [presentation](presentation.md). Work
standalone from supplied candidates; ask one material question when preferences
or authorization are missing. Honor source, effort and supplied-data restrictions.
No research is performed by the helper. Buyer-language answers; original quotes.

Use [criteria analyst](roles/criteria-analyst.md) to agree decisive criteria and
units; [comparison analyst](roles/comparison-analyst.md) to explain differences;
[cut reviewer](roles/cut-reviewer.md) before proposing cuts. Use the independently
callable [verifier](roles/verifier.md) on consequential evidence.

`scripts/compare.py`: `compare(packet, scenario)` is read-only. Supply
`minimize` (one field), optional `budget_uah`, `price_field` (default price),
`requirements` (field → exact observation attributes). A gap is not failure.
Use grams for `mass_g` and UAH for budget scenarios. A verified 1.5 kg
measurement compares as 1500 g while retaining its source observation. Other
measurements need an explicit target unit in `requirements` for conversion.
Only kg/g and m/cm/mm within the same family can be converted. Match variant,
load and test conditions first. Never convert a currency here.
Unknown variants and conflicting comparable measurements remain unresolved.

Optional scoring requires `scoring_approved: true`, positive `weights` mapping
fields to weights and `directions` mapping each to `min`/`max`. Use min–max
normalization and a weighted mean over complete, comparable active candidates.
With a hard budget, only those at or below the limit set the measurement context
and scoring range. Keep expensive and incomplete rows visible and unranked.
Recalculate when the budget changes. Output
includes ties, score gap and ±10% single-weight sensitivity. Missing decisive
values remain unranked, never zero. Inspect separate strengths and proposed-cut
near ties with the returned values. Named `alternatives` are full scenario dicts.
Request alternatives or deeper investigation without changing membership.

`apply_choice(packet, decision)` records explicit buyer decisions via exchange.
Provide exact IDs, scope, rule, original buyer words and predecessor. Restoration
appends a revocation; withdrawn criterion rules grant no further authority. Only
confirmed, matching current false findings referenced by an active criterion
can exclude; no evidence or conflicting evidence leaves the candidate open.
Keep a possible repeat visible and unranked until its identity is checked.
Compare brand, manufacturer SKU, variant and market. Use the original ID for
further offers of the same product. Never copy removal decisions to another ID
or treat a simulation or score as authorization to remove.

Reuse the approved `task.offer_scope` when choosing a minimum from multiple
offers. A scenario can add filters with `offer_scope`. It cannot replace a saved
filter. Without either scope, multiple offers remain unresolved. Only verified,
current, exact offers under the agreed market and terms qualify.
The view uses a documented derived projection of those selected observations;
the single embedded packet and Download retain all original evidence and decisions.
Display configuration separately chooses observation IDs, empty cells and exclusions.

Chat: state the next useful threshold and decisive unknown. Standalone/project:
`render_comparison(packet, scenario)` returns portable offline HTML, shared table
controls and budget simulation. Priority field precedes price; price-first uses
`minimize: "price"`. Manual table order/pins survive refresh with a stable unique
`task.view.project_id`. Display changes never write decisions.
Use **Compare selected** for side-by-side evidence. The main recommendation
still covers the full comparison. For explicit buyer choice files follow
[presentation](presentation.md) before recording a decision. Budget threshold
visualization handles a single named objective; weighted scenarios use the table
and reported sensitivity. Browser interaction needs JavaScript; a readable table
is retained without it. Python 3.10+, standard library, no network dependencies.

Reproduce the fictional seven-tent example from the packaged directory:

```sh
python3 -B scripts/compare.py examples/tents.json /tmp/tents.html --budget 11000
```

Open `/tmp/tents.html`. C wins at 11,000 and 13,500 UAH; E at 14,000 adds
3,000 UAH for 150 g. G's missing mass could reverse the choice. These are fictional
supplied observations, not current commercial offers.

A single qualifying offer may be used without `offer_scope`. Cite the chosen
observation. Allowed origin IDs need matching stored source records. Keep
measurements when proof of origin is pending. Incompatible units or conditions
across candidates block ranking. A UAH budget accepts only UAH.
A supplied price observation must match the requested market, quantity and
offer restrictions. Mixed markets need an explicit comparable scope.
An omitted or null budget leaves the comparison unbounded.
Unrequested price columns are omitted from views without a budget or price objective.
