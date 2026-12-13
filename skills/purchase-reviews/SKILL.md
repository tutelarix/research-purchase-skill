---
name: purchase-reviews
description: Analyze requested ratings, owner reports, forums or deep finalist evidence for exact products, with conservative comparable scores and sourced limitations.
---

# Purchase reviews

Accept one product, supplied evidence or a finalist list. Confirm exact versions,
requested sources and depth. Ask one material question when unclear. Honor
supplied-data-only, named sites, effort and requested independence. A narrow
request can finish in chat; do not create project files unless asked. Read
[working rules](working-rules.md) and [presentation guidance](presentation.md).
Return buyer-language results, retaining original quotations.

Use the [ratings collector](roles/ratings-collector.md),
[owner researcher](roles/owner-researcher.md),
[forum researcher](roles/forum-researcher.md),
[video reviewer](roles/video-reviewer.md) and
[review analyst](roles/review-analyst.md) as independently callable roles.
A named-role request stops at that role's result. Roles may run internally;
separate agents are optional unless independent review is required. Have the
[verifier](roles/verifier.md) check consequential evidence. Declare missing
capabilities; do not call self-review independent.

Lead with serious failures and gaps that could change the choice, then decisive
benefits and trade-offs. Keep common properties and methodology in details.
Preserve exact model/version first in tables. Two numeric columns are rating
with count and adjusted score; show serious warnings beside them even if other
columns are hidden. Do not infer a ranking from presentation priority.

## Research

Collect only requested sources and depth. Preserve direct source/location,
original text/excerpt, date checked, exact subject/version, ownership context,
usage duration, conditions, original scale, rating and paired count. Verify
that rating and count describe the same population and snapshot. Record shared
review populations and syndicated copies regardless of URL; different domains
do not prove independence. Related revisions stay labelled separately. Keep
unchecked, inaccessible, no-result and conflicting evidence distinct.

For “Only critical owner reports from forums”, inspect only those reports;
return serious single complaints and recurring findings with ownership/context,
sources and limits. Do not add ratings, positives or broad searches. A complaint
is evidence of a report, not a failure rate. Recurrence needs independent owners,
not reposts. Keep counterevidence visible when present in the supplied report.

For a deep finalist review, cover permitted ratings, owners, forums and videos;
compare strengths, serious single failures, recurring positives/negatives,
conditions and conflicting findings. Identify sponsored or short-term tests.
Distinguish inspected video/audio/transcript with timestamps from inaccessible
video or a title/description; never treat an unseen video as tested evidence.
A related-version test does not establish exact-version performance.

## Optional offline calculation

[reviews.py](scripts/reviews.py) exposes
`summarize_reviews(records: list, population_ids: list) -> dict`.
`population_ids` declares the product comparison population, not view filters.
The helper has no network access and cannot establish source truth. Without
Python, apply these rules manually and deliver a sourced chat/table answer.

Each record needs a stable `id`, `product_id`, `subject` equal to that exact
product ID, `identity: "confirmed"`, `scope: "exact-version"`, verified status,
`source_id`, nonblank `location` and original `text`, ISO `date`. Numerical use
also requires `rating`, positive integer `count`, `pair_confirmed: true`,
`population_id`, `independence: "confirmed"` and
`scale: {"minimum": 0, "maximum": 5, "rule": "proportional"}` (substitute the
source's actual bounds). The confirmed rule is `10 * rating / maximum`, not
range shifting. Unknown/incompatible scales or pairings stay empty. Do not
invent minimum, count, independence or a scale rule.

Use the same `population_id` for copies/syndication and `overlaps` lists of
population IDs for partially overlapping samples. Each connected group
contributes once: largest count, then stable ID; equal-count conflicting
ratings exclude that group. Verified exact applicable records can establish
overlap links even when their own rating/count/scale is unusable. Unverified,
related and superseded records cannot establish those links. Unknown independence
blocks numeric merging.
Retain original and normalized values in contributing `samples`, all exclusions
and provenance. Corrections append a same-product record with `corrects`;
superseded evidence stays in provenance and cannot contribute, including when
the correction is unchecked. Related-version evidence stays in `related`.
Qualitative records need no numerical pair: use `polarity`, `finding`, `excerpt`,
`severity`, `kind` and context. The helper preserves observations; an analyst
must establish recurrence from independent owner evidence.

Within a product, count-weight independent samples. Across usable products use
the unweighted mean rating b and median count m. Adjust with
`n/(n+m)*rating + m/(n+m)*b`. Missing pairs stay null; a lone usable product is
labelled as lacking comparative support. `display_rows(summary, visible_ids)`
returns formatted rating/count plus raw numeric `rating_sort`, `count_sort`,
`adjusted_sort` keys; sort nulls last. Filtering must reuse the summary and never
recompute b/m. Preserve buyer sorting/order on project refresh.

`records_from_packet` projects version 1 `observations` with `field: "review"`.
Keep identity, population and pairing metadata on the observation; `value` is an
object containing rating, count, scale and/or qualitative fields. Join
`source_id` to `sources` for location, original text and source date. Both source
and observation dates are required for verified evidence; observation payloads
cannot override source text. Use [exchange.py](scripts/exchange.py) for optional
packet integrity, not research verification or permission. Retain observations,
sources and decisions separately when updating the current project view.

Run the complete synthetic example (illustrative supplied evidence, not real
product claims) from a fresh standalone package:

```sh
python3 -B scripts/reviews.py examples/reviews.json --population A B
```

Expected A: rating 9, count 10, adjusted 8.5; B: 7, 10, 7.5. A mirror contributes
once. Return limitations and a practical next check, without changing scope or
buyer decisions.
