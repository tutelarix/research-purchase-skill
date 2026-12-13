---
name: purchase-prices
description: Find the minimum verified qualifying price for exact products in a target market, or analyze supplied offers only, with sources and explicit gaps.
---

# Purchase prices

Accept one name, direct link, list or supplied table. Establish exact version and
market; ask one material question if either is missing. Start from supplied
products. Honor supplied-data-only, named sites, effort and requested independence.
Delivery is outside the default task. Read [working rules](working-rules.md).

For a one-product request, a sourced sentence may finish the task. For a mixed
list, account for every product. Put consequential gaps and risks first, then
price differences that matter to the buyer, with supporting terms in details.
Return results in the buyer's language; preserve original source quotations.
Do not create project files unless requested. Never infer buyer approval from
filters, calculations or a selected cheapest offer.

Use the [offer finder](roles/offer-finder.md),
[variant checker](roles/variant-checker.md) and
[price analyst](roles/price-analyst.md) as bounded roles, internally if useful.
An explicit request for one role ends after that output. A separate agent is
optional unless independence is required. Have the [verifier](roles/verifier.md)
check high-impact claims; call review independent only if separately performed.
If that required capability is missing, ask before changing the requirement.

## Research and result

Use available search tools only within the buyer's limits. Find direct offer
pages, not catalogue snippets. Check exact variant, market, currency, condition,
seller, quantity, membership/payment terms and approved availability requirements.
Record source text, direct link, date checked, seller and terms. Keep inaccessible,
unverified, conflicting, historical and price-on-request findings visible.
Only direct HTTP(S) offer URLs with a valid hostname and a non-root product
path or specific query qualify for the helper minimum. Explicitly identified
supplied documents remain evidence in provenance; they do not become verified
direct web offers. Blank variants cannot establish an exact identity.
Current means checked current on the recorded date, not a guarantee of future
availability. A conflict cannot become a winning price; resolve or report it.
Foreign currencies and unlike conditions stay separate without an approved basis.
Do not invent a conversion, offer, or verification when tools are unavailable.

Return the qualifying minimum as one number per product and its currency, with
direct offer link and date. Show comparable alternatives and spread only within
like terms. If none qualify, return an explicit gap. Retain provenance and reasons
for rejected offers. State whether availability was checked. The lead checks
all assigned products and decisive sources before accepting the result.

## Optional supplied-data calculation

[prices.py](scripts/prices.py) performs offline selection, not offer discovery.
[exchange.py](scripts/exchange.py) supplies the optional packet integrity API.
Use version 1 products, sources and `observations` with `field: "price"`, never a
top-level offers list. See the [complete fixture](examples/offers.json).

Each offer observation supplies `offer_id`, `value` (number or
`"price-on-request"`), `variant`, `identity: "confirmed"`, `market`, `currency`,
`condition`, `seller`, `kind: "offer"`, `current: true`, `availability`, `terms`,
`source_id`, `date`, and evidence `status`. Only verified exact identities qualify.
Corrections use `corrects`; the superseded observation cannot win even when its
replacement is unverified. Keep original evidence. Sources supply `id`,
`location`, original `text` and `date`. Each output includes all supplied price
provenance for its product, including rejected and inquiry evidence.

For helper execution, `task.market` and `task.restrictions.currency` are required
for a numeric result. `restrictions` is an object: optional `condition` defaults
to `new`, `terms` defaults to `single unit; no membership`; optional `availability`,
`sellers`, `allowed_sites` are allowlists (site hostnames, no URL paths).
An explicitly empty allowlist accepts no matches. The result identifies the
selected observation as well as the offer. A current dispute or different
verified prices for that same dated offer and terms block it until resolved.
Source restrictions are checked against supplied provenance; supplied-data-only
is honored because the helper never accesses the network. This helper compares
one approved currency and terms group at a time; use separate packets for other
groups. Do not silently discard currencies when presenting the research result.

From the standalone package directory, reproduce a single-product calculation:

```sh
python3 -B scripts/prices.py examples/offers.json --product A
```

Expected A: 11000 UAH, comparable alternative 11600, spread 600. Run without
`--product A` for B's price-on-request gap. The helper does not mutate input,
persist decisions or independently verify source truth. If Python is unavailable,
apply the same rules manually and return a sourced chat answer or portable table.

Quantity defaults to one. `task.restrictions.quantity` may specify another finite
positive count; compare total prices for that exact count without dividing into
per-item prices. Each offer needs a matching numeric `quantity`. Only the default
explicit `single unit; no membership` terms allow an omitted count to mean one.
Contradictory numeric pack/unit terms are rejected; other terms must match the
buyer-approved terms exactly and never imply a quantity. Quantity remains in
provenance and quote context.

`select_prices(packet, scope=None, *, requirements=None)` narrows the mandatory
buyer restrictions; neither filter can widen them. Scope `unit` aliases
`currency`; contradictory aliases are invalid. Numeric offers and inquiries use
the same scope and requirement filters. Same-quote disputes are checked before
those filters, so selecting a source cannot conceal a conflicting price.

Availability and seller/site allowlists narrow selection after otherwise valid
current same-quote prices are checked for disputes. An out-of-stock snapshot
with a different price can therefore block the in-stock snapshot of that same
dated quote. Numeric prices and inquiries share these filters and dispute rules;
all rejected evidence remains in provenance.

Save approved filters in `task.offer_scope` for the table and comparison.
`select_prices` accepts extra filters and rejects conflicts with that scope.
An empty object or a description in prose cannot authorize a comparison.
