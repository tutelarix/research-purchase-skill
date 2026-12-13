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
Mass_g requires grams; budget scenarios use UAH. Offer observations reuse the
price selector with current/identity/market/currency/condition/terms checks. Convert explicitly in evidence first.
Unknown variants and conflicting comparable measurements remain unresolved.

Optional scoring requires `scoring_approved: true`, positive `weights` mapping
fields to weights and `directions` mapping each to `min`/`max`. Values use
min–max normalization over complete active candidates, weighted mean. This is an
agreed simple model, sensitive to membership; no inferred preferences. Output
includes ties, score gap and ±10% single-weight sensitivity. Missing decisive
values remain unranked, never zero. Inspect separate strengths and proposed-cut
near ties with the returned values. Named `alternatives` are full scenario dicts.
Request alternatives or deeper investigation without changing membership.

`apply_choice(packet, decision)` records explicit buyer decisions via exchange.
Provide exact IDs, scope, rule, original buyer words and predecessor. Restoration
appends a revocation; withdrawn criterion rules grant no further authority. Only
confirmed, matching current false findings referenced by an active criterion
can exclude; no evidence or conflicting evidence leaves the candidate open.
Never treat a simulation or score as authorization to remove.

Multiple price offers remain unresolved by default. To choose a minimum, supply
`offer_scope` with explicit comparable attributes (currency/unit, condition,
market, date as relevant); only verified matching observations participate.
The view uses a documented derived projection of those selected observations;
the single embedded packet and Download retain all original evidence and decisions.
Display configuration separately chooses observation IDs, empty cells and exclusions.

Chat: state the next useful threshold and decisive unknown. Standalone/project:
`render_comparison(packet, scenario)` returns portable offline HTML, shared table
controls and budget simulation. Priority field precedes price; price-first uses
`minimize: "price"`. Manual table order/pins survive refresh with a stable unique
`task.view.project_id`. Display changes never write decisions. Budget threshold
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

A single qualifying offer may be used without `offer_scope`; several remain
unresolved until a nonempty scope is supplied. Cite the selected observation,
not every snapshot of its offer. Allowed origin IDs need matching stored source
records; missing proof remains pending while measurements are retained. Preserve
actual units and conditions for ordinary observations as well as offers. Direct
requirements filter evidence; they never imply conversion. Incompatible units or
conditions across candidates block ranking. A UAH budget accepts only UAH.
A supplied price observation must match the requested market, quantity and
offer restrictions. Mixed markets need an explicit comparable scope.
An omitted or null budget leaves the comparison unbounded.
Unrequested price columns are omitted from views without a budget or price objective.
