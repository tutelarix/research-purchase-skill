"""What a census records about how far its own collection went.

R6 built these three comparisons inside the merge and printed them in its JSON,
where no buyer ever looks.  R7 moves them to the page the buyer reads, and the
rule lives here so that both readers run the same one: the merge, over the route
reports it is merging, and the buyer's table, over the census as it stands.

The three statements, all of them the census's own words about itself:

R6-4 a *manufacturer* surface that publishes its own total, against the rows
    collected from it.  A shop's `listings: 2615` counts a market, not a
    catalogue, and is not compared.
R6-5 an attestation that the walk reached the last page, against the same
    surface's admission that the catalogue page was never opened.  The
    admission is the observation, so the admission wins.
R6-6 a brand every one of whose surfaces is a shop.

Each number is returned beside the population it came out of, so a run that
finds nothing says so instead of reading as a clean result.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

try:
    from _coverage_rules import parse_markdown_table_with_header_after_marker
    from _semantic_contract import (
        brand_identity, is_mention_provenance, parse_surface_claim,
        scope_denies_catalogue_walk,
    )
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    from ._coverage_rules import parse_markdown_table_with_header_after_marker
    from ._semantic_contract import (
        brand_identity, is_mention_provenance, parse_surface_claim,
        scope_denies_catalogue_walk,
    )


#: A shop is not a maker.  A brand reached only through these has had its own
#: catalogue left unopened, whatever the shops between them managed to list.
RETAIL_SURFACE_TYPES = frozenset({"retailer", "marketplace"})

#: The three states a brand's own line can carry, worst first.  A brand in more
#: than one carries the first: "nobody opened the maker's catalogue" is a larger
#: statement than "the maker's catalogue published more than we collected".
BRAND_STATE_NOT_OPENED = "manufacturer-catalogue-not-opened"
BRAND_STATE_ATTESTED_NOT_WALKED = "completeness-attested-but-not-walked"
BRAND_STATE_SHORT_OF_PUBLISHED = "fewer-collected-than-published"
BRAND_STATE_ORDER = (
    BRAND_STATE_NOT_OPENED,
    BRAND_STATE_ATTESTED_NOT_WALKED,
    BRAND_STATE_SHORT_OF_PUBLISHED,
)


def collection_depth_report(
    surfaces: Iterable[Mapping[str, Any]],
    model_catalogue_ids: Iterable[str],
    brands: Iterable[Mapping[str, Any]],
    attestations: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """The three comparisons, over records either reader can build cheaply.

    `surfaces` carry `catalogue_id`, `brand`, `surface_type`, `access`, `claim`
    and `alternative_scope`; `brands` carry `display` and `sources`;
    `attestations` carry `catalogue_id`, `attested` and `trace`.
    """
    recorded: Counter[str] = Counter()
    for catalogue_id in model_catalogue_ids:
        if not is_mention_provenance(catalogue_id):
            recorded[str(catalogue_id)] += 1

    by_id = {str(item["catalogue_id"]): item for item in surfaces}

    compared = 0
    shortfalls: list[dict[str, Any]] = []
    met: list[dict[str, Any]] = []
    for catalogue_id, surface in sorted(by_id.items()):
        if str(surface.get("surface_type")) != "manufacturer":
            continue
        if str(surface.get("access")) != "accessible":
            continue
        claim = parse_surface_claim(surface.get("claim", ""))
        if not claim or claim[1] is None:
            continue
        compared += 1
        published = int(claim[1])
        held = recorded[catalogue_id]
        record = {
            "catalogue_id": catalogue_id,
            "brand": str(surface.get("brand", "")),
            "published": published,
            "recorded": held,
            "claim": str(surface.get("claim", "")),
            # The surface row is the evidence for its own published total, and
            # it already carries where it was read and when. R8-4 stops asking
            # a second table to repeat them.
            "catalogue_source": str(surface.get("source", "")),
            "catalogue_checked": str(surface.get("date", "")),
        }
        # Both halves are reported. R8-4 needs the pair for every measured
        # brand, not only the short ones: "ours 7 against 7" is the sentence
        # that says a catalogue *was* walked to its end, and a gate that only
        # ever saw the failures could not tell a complete brand from an
        # unmeasured one.
        (shortfalls if held < published else met).append(record)

    scanned = 0
    refused: list[dict[str, Any]] = []
    for row in attestations:
        if not row.get("attested"):
            continue
        scanned += 1
        surface = by_id.get(str(row["catalogue_id"]))
        if surface is None:
            continue
        scope = str(surface.get("alternative_scope", "")).strip()
        if not scope_denies_catalogue_walk(scope):
            continue
        refused.append({
            "catalogue_id": str(row["catalogue_id"]),
            "brand": str(surface.get("brand", "")),
            "attested": str(row.get("trace", "")),
            "scope": scope,
        })

    retail_only: list[dict[str, Any]] = []
    brand_rows = list(brands)
    for finding in brand_rows:
        known = [
            by_id[source_id] for source_id in sorted(finding["sources"])
            if source_id in by_id
        ]
        if not known:
            continue
        if any(str(item.get("surface_type")) == "manufacturer" for item in known):
            continue
        display = str(finding["display"])
        shops = sorted(
            str(item["catalogue_id"]) for item in known
            if str(item.get("surface_type")) in RETAIL_SURFACE_TYPES
        )
        retail_only.append({
            "brand": display,
            "state": BRAND_STATE_NOT_OPENED,
            "surfaces": shops,
            # The one case the census can decide by itself: the shop and the
            # brand are one name, so there is no separate maker catalogue that
            # anybody failed to open.  Everything else is undecidable from here
            # and is deliberately not guessed -- see `house_brand` below.
            "named_after_its_shop": house_brand(display, known),
        })

    return {
        "published_count_surfaces_compared": compared,
        "published_count_shortfalls": shortfalls,
        "catalogues_meeting_their_published_count": met,
        "depth_attestations_scanned": scanned,
        "depth_attestations_refused": refused,
        "brands_scanned_for_manufacturer_surface": len(brand_rows),
        "brands_without_manufacturer_surface": retail_only,
    }


def house_brand(display: str, surfaces: Iterable[Mapping[str, Any]]) -> bool:
    """Whether a brand is the name of one of the shops that carries it.

    `Obelink` sold on `CAT-OBELINK` at `obelink.nl` has no maker catalogue
    behind it, and calling that brand "never opened at the maker" would be an
    accusation about a shop's own label.

    **What this cannot do.** It catches the case where the shop and the brand
    are spelled the same and no other: `Quechua` is Decathlon's label and
    `GreenCamp` is a marketplace label, and nothing in a census says so.  The
    caller reports this as a lower bound on shop labels, never as the split.
    """
    key = brand_identity(display)
    if not key:
        return False
    for surface in surfaces:
        if key in brand_identity(surface.get("catalogue_id", "")):
            return True
        if key == brand_identity(surface.get("brand", "")):
            return True
        host = str(surface.get("source", "")).split("/", 1)[0]
        if key in brand_identity(host):
            return True
    return False


def brand_states(report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """One state per brand, worst first, keyed by folded brand identity.

    A brand can be in two of the three at once -- Pinguin's catalogue publishes
    fifty and gave seventeen, and had it also been reached only through shops it
    would be in that set too.  The buyer's line carries one sentence, so the
    larger statement wins and the rest stay in the summary above the list.
    """
    states: dict[str, dict[str, Any]] = {}

    def record(brand: str, state: str, **detail: Any) -> None:
        key = brand_identity(brand)
        if not key:
            return
        held = states.get(key)
        if held is not None and (
            BRAND_STATE_ORDER.index(held["state"]) <= BRAND_STATE_ORDER.index(state)
        ):
            return
        states[key] = {"brand": brand, "state": state, **detail}

    for item in report["published_count_shortfalls"]:
        record(
            item["brand"], BRAND_STATE_SHORT_OF_PUBLISHED,
            published=item["published"], recorded=item["recorded"],
        )
    for item in report["depth_attestations_refused"]:
        record(item["brand"], BRAND_STATE_ATTESTED_NOT_WALKED, scope=item["scope"])
    for item in report["brands_without_manufacturer_surface"]:
        record(
            item["brand"], BRAND_STATE_NOT_OPENED, surfaces=item["surfaces"],
            named_after_its_shop=item["named_after_its_shop"],
        )
    return states


#: The four managed census tables these comparisons are read out of.
CENSUS_SURFACE_COLUMNS = (
    ("catalogue id", "catalogue_id"), ("brand", "brand"), ("market", "market"),
    ("surface type", "surface_type"), ("source", "source"), ("date", "date"),
    ("access", "access"), ("claim", "claim"),
    ("alternative scope", "alternative_scope"),
)


def _rows(inventory: str, marker: str) -> tuple[dict[str, int], list[list[str]]]:
    header, rows = parse_markdown_table_with_header_after_marker(inventory, marker)
    index = {name: position for position, name in enumerate(header)}
    return index, [row for row in rows if len(row) == len(header)]


#: One census parsed once.  R8 made the freeze gate measure every brand's
#: catalogue pair, and the gate is called many times over one project inside a
#: single run; re-parsing a 300 KB census each time turned a 40-second suite
#: into one that did not finish.  Keyed by the note's own text, so a changed
#: census is a different key and nothing stale is ever returned.
_CENSUS_CACHE: dict[int, dict[str, Any] | None] = {}


def census_collection_depth(inventory: str) -> dict[str, Any] | None:
    """Run the same rule over a census note, or `None` when it carries none.

    The buyer's table is generated from the project as it stands, so it reads
    the census rather than any earlier run's output: a page that reproduced a
    number the merge printed last week would say nothing about the list beside
    it.
    """
    key = hash(inventory)
    if key in _CENSUS_CACHE:
        return _CENSUS_CACHE[key]
    computed = _census_collection_depth(inventory)
    if len(_CENSUS_CACHE) > 8:
        _CENSUS_CACHE.clear()
    _CENSUS_CACHE[key] = computed
    return computed


def _census_collection_depth(inventory: str) -> dict[str, Any] | None:
    surface_index, surface_rows = _rows(inventory, "model-catalogue-surfaces")
    if not surface_rows or "catalogue id" not in surface_index:
        return None
    surfaces = [
        {
            key: row[surface_index[column]]
            for column, key in CENSUS_SURFACE_COLUMNS
            if column in surface_index
        }
        for row in surface_rows
    ]
    model_index, model_rows = _rows(inventory, "model-coverage")
    catalogue_ids = [
        row[model_index["catalogue id"]] for row in model_rows
        if "catalogue id" in model_index
    ]
    brand_index, brand_rows = _rows(inventory, "route-brand-findings")
    brands = [
        {
            "display": row[brand_index["brand"]],
            "sources": [
                part.strip()
                for part in row[brand_index["source ids"]].split(",")
                if part.strip()
            ],
        }
        for row in brand_rows
        if "brand" in brand_index and "source ids" in brand_index
    ]
    depth_index, depth_rows = _rows(inventory, "catalogue-depth-evidence")
    attestations = [
        {
            "catalogue_id": row[depth_index["catalogue id"]],
            "attested": row[depth_index["last page reached"]].strip().lower() == "yes",
            "trace": row[depth_index["pagination trace"]],
        }
        for row in depth_rows
        if "last page reached" in depth_index and "pagination trace" in depth_index
    ]
    return collection_depth_report(surfaces, catalogue_ids, brands, attestations)
