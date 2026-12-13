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
Only view state and row identities are saved in localStorage, never the packet or decisions.
Older marks without verifiable row identities are cleared with a warning. Browser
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

## Narrowing and handing off a choice

- The recommendation covers the complete agreed comparison. To inspect two or
  more checked variants side by side, use **Compare selected**. It includes
  checked rows outside the filter and shows their evidence without rescoring.
- The header checkbox spans all pages of the filtered list. Clearing the last
  check exits selected-only mode. Local Hide clears marks on hidden rows.
  Restore returns all hidden rows and leaves filters in place.
- Each displayed field has a range or text filter. Bounds are inclusive.
  Explicitly apply ranges and choose whether to include, exclude or show only
  unknown values. Conflicts and incompatible measurement contexts stay
  unresolved for that range. Fully confirmed requires every configured column.
  With a stable project ID, new variants outside filters have a separate preview.
- A displayed `review` field becomes two numeric columns. The rating shows a
  normalized score and count. The adjusted score uses the full review population
  before filtering. Read source text and version caveats in Details.

**Send choice to agent** previews the exact models. The buyer chooses selection
or explicit removal and downloads `purchase-choice.json` to share in chat.
Nothing is sent automatically. A selection leaves other candidates unchanged.
After the lead records a choice and refreshes the table, use the same control
to revoke the entire recorded decision. To cancel an unsent file, discard it.

On receipt, use `read_table_choice(current, handoff)` in `scripts/exchange.py`
before considering an update. Each row binds ID, name, variant, brand, SKU and market. Match the buyer's actual instruction and exact
scope. Check any mismatch with the buyer. The helper validates a single
decision against current project and variant identities and returns a copy.
It does not authenticate a sender or modify a project. Only the authorized
lead may append that decision through the normal merge. An identical retry
needs no second write. Never infer a removal from unmarked rows, saved filters,
a selection, or a full packet download.
