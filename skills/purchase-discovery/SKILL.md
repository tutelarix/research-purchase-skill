---
name: purchase-discovery
description: Find or expand a broad set of exact purchase candidates, with scoped source coverage and evidence-backed eligibility checks.
---

# Purchase discovery

Find suitable alternatives or “more models like these” without requiring a
project or earlier skill. Use the buyer's list, links or table as ordinary input.
Read [working rules](working-rules.md) and [presentation](presentation.md).
Keep the buyer's exact versions, decisions, quotations and source dates.

1. Establish outcome, market, allowed candidate origins, hard criteria and effort.
   Ask one material missing question. Distinguish “only these sellers” (candidate
   origins) from evidence restrictions: a manufacturer's specification can still
   support a seller's exact model. Supplied-data-only means zero external calls.
2. Separate planned catalogues and brands from merely allowed sources. Cross-check
   sellers, manufacturers and specialist roundups within scope. Test new brands
   for market, category and hard criteria. Recheck prior source experience.
   Probe difficult criteria and review availability on a varied sample.
   Verify disputed leads early.
   Before deeper exploration of older generations, prioritize promising candidates
   whose unconfirmed availability or conflicting specifications could change the
   shortlist. Preserve broad coverage and older viable leads. Unknown stays open.
3. Search broadly within agreed limits. Inspect every approved page unless a
   recorded limit, interruption or buyer stop applies. Keep agreed independent
   searches isolated until reconciliation. Use roles below directly or delegate
   only when authorized and available; disclose missing independence. Apply the
   working rules for page evidence and seller-specific availability to direct
   work and pass them with delegated assignments.
4. Record the distinct listings on inspected pages before building the shortlist.
   Account for each as included, a verified repeat, a supported exclusion or open.
   Keep uncertain variants separate. Check gaps that could change the finalists
   first. Distinguish candidate origins from supporting evidence.
   A cut requires an active buyer removal or a scoped approved criterion and
   matching exact-version failure evidence. Retain excluded candidates and why.
5. Show consequential gaps first, then new candidates and suspected repeats.
   Report page coverage, listed offers, distinct models and missing brands
   separately. Name inaccessible sources and unknown totals. A new source can
   lower coverage. Never stop at a percentage. Explain whether
   another search may change the choice. Record buyer acceptance of material gaps;
   stopping never rewrites coverage. Refresh one current project table when used.

Roles: [source scout](roles/source-scout.md),
[catalogue researcher](roles/catalogue-researcher.md),
[eligibility checker](roles/eligibility-checker.md),
[omission reviewer](roles/omission-reviewer.md), [verifier](roles/verifier.md).
Finish at the requested discovery deliverable. No purchase is implied.

## Optional offline reconciliation

Python 3.10 stdlib: `scripts/discovery.py` exposes
`reconcile_search(packet: dict, findings: list) -> dict`. It performs no external
calls and does not extract prose or decide source relevance. Findings are
accepted partial v1 packets using the same five collections as the input.
The result's `packet` is v1; other result fields are a report, not packet keys.
Identical findings replay safely. Changed record IDs are rejected; append dated
source/observation corrections and decision successors. Identity edits require a
separate authorized update. Preserve the supplied transfer ID on retries.

```python
from discovery import reconcile_search
packet = {"version": 1, "products": [
    {"id": "a", "name": "Example 20", "variant": "EU", "identity_confirmed": True,
     "origin_source_ids": ["catalogue"]}], "sources": [
    {"id": "catalogue", "location": "supplied:seller-catalogue", "text": "Two pages",
     "date": "2026-12-12", "discovery": {"relevant": True, "in_scope": True,
     "pages": ["supplied:page-1", "supplied:page-2"],
     "inspected_pages": ["supplied:page-1"]}}]}
findings = [{"version": 1, "observations": [
    {"id": "weight-a", "product_id": "a", "field": "weight", "status": "unchecked"}]}]
result = reconcile_search(packet, findings)
assert result["coverage"]["inspected"] == 1
assert result["coverage"]["known_pages"] == 2
assert result["coverage"]["fraction"] == 0.5
assert result["follow_up"][0]["next_check"] == "Resolve weight for this exact variant"
```

For a broad search, list planned `source_ids`, `brands` and `decisive_fields`
in `task.discovery` when known. These lists guide checks and never grant access.
Record failed catalogue attempts with `scope: "catalogue"`, `source_id`, outcome
and date even when no map was obtained. Keep unvisited plans and failed attempts
visible in `unexplored`. Follow the working rules for buyer-approved additions.

For each catalogue, add compact evidence to `source.discovery`, for example
`"listings": {"card-1":"a","card-2":"a","card-3":null}, "listing_count":3, "brands":["Example"]`.
Use stable listing keys, the same product ID for a confirmed repeat and
`null` for an unresolved listing. Retain the source text. Use only a separately
observed in-scope total for `listing_count`. Leave it unknown if unavailable.
Never derive the input list or count from the final products. Report
`catalogue.gaps` separately from page coverage, including any missing roster.
`priority_checks` lists gaps in requested facts, fewest first. Inspect whether
the missing fact could actually change the choice before spending more effort.
Neither the helper nor a page count can detect unrecorded names in free text.

`source.discovery.pages: null` records an unknown denominator separately.
Inspected pages are stable locations, deduplicated across source maps; listing a
page is not inspection. Append a source with `corrects` to extend a known map.
`origin_source_ids` identifies discovery origins, while observations use their
own supporting `source_id`. `identity_confirmed` requires explicit identity
verification. `duplicates` flags possible repeats by normalized name or matching
brand and manufacturer SKU across listings. Check the exact variant, brand,
SKU and market. Conflicting known identifiers keep candidates separate.
Within buyer-removal and source-scope precedence, prefer verified exact identity
over tentative duplicates regardless of input order.
Review matches before counting them in `new_candidates`. Keep both IDs and
sources visible. Reuse the original ID for confirmed repeat offers. Never
transfer a buyer decision to a different ID based on a suspected match.

For a criterion cut, a decision's explicit product IDs, fields, rule and linked
`observation_ids` must match a current verified observation with `value: false`,
`identity: "confirmed"` and the same `rule`. Related or conflicting evidence
blocks that cut. The helper trusts accepted records and cannot detect buyer
permission in prose. Preserve restrictions when preparing findings; the helper
flags questionable origins, but does not fetch, approve, or discard them.
Coverage and `new_candidates` honor allowed origin source families, including
source corrections. Outside-origin and excluded models remain in the packet and
applicable follow-ups/exclusions, rather than the new in-scope candidate list.
Run the helper from its packaged scripts directory (or put that directory on
Python's import path); it uses the bundled exchange and prices helpers.
Decisive price checks honor the buyer's market, condition, currency and quantity
terms; an incompatible or unresolved offer leaves the check open.
Without Python, return the same evidence, counts and open checks in chat or a
portable table. Missing search capabilities leave discovery open; offline
reconciliation proves handling only, not live discovery completeness.
