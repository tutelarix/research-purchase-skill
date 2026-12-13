# Decision-focused presentation

Start with consequential risks and gaps, then the buyer's decisive differences.
Put exact model and version first, followed by fields in buyer priority order.
Keep shared attributes and supporting evidence in details. A chart and table use
the same observations; unknown values remain rows with a reason beside the plot.
No unknown is zero. Keep critical warnings visible when columns are hidden.
Display choices never change scores, inclusion, criteria or buyer decisions.

## Reusable offline view

`render_view(packet: dict, question: str) -> str` in `scripts/view.py` returns one
self-contained HTML file with inline assets and one exact structured v1 packet
in `script#packet`. Stable product IDs remain visible; the Download packet action
exports that original packet. Open locally without a server or dependencies.
Use the readable table fallback when JavaScript is unavailable. Python 3 stdlib
and a modern browser are sufficient; no network requests are made by the view.
External links accept HTTP(S) only, with no URL credentials; blocked links retain
their original location in details and the packet.

Input contract for future comparison consumers: normal v1 `products`, `sources`,
`observations`, `attempts`, `decisions`; product `url` is an optional direct page.
Observation `related_version: true` means supporting evidence only. Include exact
`conditions` (for example dry versus curb), units and source IDs on measurements.
The view groups by product ID and field. Any field, including price, can appear;
different currencies must be separate fields or use an explicit target unit,
which leaves incompatible currency evidence unresolved. Never combine offers
with different seller, offer or condition terms into a fabricated single price.

Optional `task.view` is presentation configuration, not a top-level packet key:

```json
{"project_id":"buyer-unique-project-id","fields":[
  {"key":"mass","label":"Маса","unit":"g","critical":true,
   "requirement":{"conditions":"dry"}},
  {"key":"price","label":"Ціна","unit":"UAH"}
],"labels":{"model":"Модель · версія","unknown":"Немає даних"}}
```

Fields appear in supplied priority order. Other observed fields stay in details when a field list is supplied. `requirement`
accepts `conditions`, `variant`, `load_required`, `load` and `load_unit`. Match the measured load to the buyer's load.
Do not place related observations under an exact product without labelling them.
The helper does not extract facts from prose; extract quotations explicitly first.
Resolved display requires consistent comparable verified observations. Unit
conversion is limited to g/kg and mm/cm/m. Other units must match exactly.
Conflicting, incompatible, related or unverified observations stay in details;
a pending optional observation does not invalidate a resolved value.

Use a unique stable `project_id` for repeated views of the same project, so new
products retain manual order, ordered column pins and sorting. Do not reuse it
for another project. Without it, the exact identity set namespaces storage.
Only view state is saved in localStorage, never the packet or decisions. Browser
file storage availability varies; a visible warning reports read/write failure.
Downloading the packet always recovers evidence; display state is local only.

Keyboard: Tab reaches native controls, Enter activates buttons, Space toggles
checkboxes, Shift+Enter/click on a sort header adds another sort key. Arrow buttons
reorder columns; exact identity stays first. Ordered sticky column pins are separate from product sorting.
Filtering, selecting and hiding are reversible simulations; Restore returns
hidden rows. Details use an Escape-closeable native dialog. Both system themes,
manual themes and horizontal scrolling support narrow screens.

Large lists are paginated at 80 rows so only bounded DOM rows render; filtering
and stable sorting operate over the full packet. Numeric bars use the currently
filtered rows and exact displayed values. Mixed units or conditions suppress bars. They indicate
magnitude, not quality or score. All rows including unplottable gaps remain in the
table and critical gaps also appear above it. No inferred recommendation or rank.
