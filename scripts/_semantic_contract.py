"""Shared value semantics for route reports, canonical tables, and back-tests."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


SURFACE_CLAIM_RE = re.compile(r"(models|listings|products):\s*(\d+)", re.IGNORECASE)
BLOCKED_CATALOGUE_ACCESS = {"403", "channel-not-enumerable", "blocked-other"}
CATALOGUE_ACCESS = BLOCKED_CATALOGUE_ACCESS | {"accessible", "unchecked"}
CATALOGUE_SURFACE_TYPES = {
    "manufacturer", "distributor", "retailer", "marketplace", "independent-index",
}
CATEGORY_FITS = {"inside", "outside", "boundary-unclear"}
CENSUS_BANDS = {"target", "adjacent-lower", "adjacent-upper", "outside-band", "unknown"}
# A marketplace title that collapses several products into one string --
# `Coleman 4/6/8/10 Person Instant Camping` is four tents -- is *not* a status of
# its own.  R1 gave it one and took the row out of the candidate list; the owner
# reversed that on 2026-08-20: recall beats tidiness, so the row stays a
# candidate, carries a visible flag in its note and raises the enumeration task
# beside it.  Nothing is lost on a regular expression.
MODEL_STATUSES = {"in-class-candidate", "out-of-class", "discontinued", "unchecked"}
# `catalogue-not-enumerated` is the visible state of a brand whose models were
# seen somewhere but whose own catalogue nobody walked.  Before it existed the
# only honest-looking place to put such a brand was `relevant-models-found`,
# which asserts more than anyone checked.
BRAND_STATUSES = {
    "relevant-models-found", "no-models-in-class", "out-of-category-scope",
    "unchecked", "channel-unavailable", "catalogue-not-enumerated",
}

# A promoted mention is a name a route read in a source, not a model anyone
# enumerated on a catalogue surface.  It is carried in the canonical row's
# `Catalogue ID` cell, in a namespace no catalogue surface can occupy, so every
# per-catalogue count skips it without a second flag to keep in sync.
MENTION_PROVENANCE_RE = re.compile(r"MEN-[A-Z0-9-]+")

# A sequence of physical measurements is not one sortable axis. Sources vary
# between ``x`` and the multiplication sign and often leave the axis order
# implicit, so the tuple stays intact until the profile names its parts.
_PHYSICAL_TUPLE = re.compile(
    r"-?\d+(?:[.,]\d+)?\s*(?:[x\u00d7\u2715]\s*-?\d+(?:[.,]\d+)?\s*){1,2}",
    re.IGNORECASE,
)
_LENGTH_UNIT = re.compile(
    r"(?<![A-Za-z\u0400-\u04ff])(?:mm|cm|met(?:er|re)s?|in(?:ch(?:es)?)?|ft|feet|"
    r"\u043c\u043c|\u0441\u043c|\u043c)(?![A-Za-z\u0400-\u04ff])",
    re.IGNORECASE,
)


def physical_measurement_tuple(value: object, unit: object = "") -> bool:
    """Whether a value holds two or three physical measurements in unknown order."""
    text = " ".join(str(value).split())
    units = " ".join((str(unit), text))
    return bool(_PHYSICAL_TUPLE.search(text) and _LENGTH_UNIT.search(units))


def mention_provenance(route_id: object) -> str:
    """Return the canonical provenance value for a mention promoted by a route."""
    return f"MEN-{route_id}"


MENTION_PROVENANCE_PREFIX = "MEN-"


def is_mention_provenance(value: object) -> bool:
    """True when a canonical row's catalogue cell says 'lead, not enumeration'."""
    return bool(MENTION_PROVENANCE_RE.fullmatch(str(value).strip()))


def is_reserved_catalogue_id(value: object) -> bool:
    """True for an id in the reserved lead namespace, whatever its case.

    The whole lead/finding distinction rests on a catalogue cell no catalogue
    surface can occupy.  A route that declares a real surface as `MEN-A` would
    reclassify every model enumerated on it as a lead -- silently, and in its own
    favour -- so the namespace is refused wherever a surface is declared.
    """
    return str(value).strip().upper().startswith(MENTION_PROVENANCE_PREFIX)


def mention_provenance_route(value: object) -> str:
    """Return the route id a lead's provenance names, or an empty string."""
    text = str(value).strip()
    return text[len(MENTION_PROVENANCE_PREFIX):] if is_mention_provenance(text) else ""


def parse_surface_claim(value: object) -> tuple[str, int | None] | None:
    """Return a typed surface claim, or None when its syntax is invalid."""
    raw = str(value).strip()
    if raw == "not-published":
        return ("not-published", None)
    match = SURFACE_CLAIM_RE.fullmatch(raw)
    return (match.group(1).lower(), int(match.group(2))) if match else None


# Suffixes that name a variant of a product rather than a product.  They are
# shared: the back-test matcher drops them before comparing two names, and the
# range-gap closure rule drops them before asking whether a census row carries a
# removed family's distinctive tokens.  One list, so a name that matches for the
# back-test cannot fail to match for the closure rule.
VERSION_SUFFIXES = {
    "pu", "ws", "tc", "si", "lw", "alu", "dural", "duralu", "plus", "pro",
    "v2", "v3", "ii", "iii", "iv",
}
# Words that name the product class or the sleeper count rather than the
# product.  `Instant Camping Tent (4/6/8/10 Person)` is distinctive in exactly
# one word, and a closure rule that treated `tent` or `person` as distinctive
# would close a gap on any row of the same brand that happened to say `tent`.
GENERIC_NAME_TOKENS = {
    "tent", "tents", "shelter", "namiot", "namiote", "zelt", "zelte",
    "stan", "stany", "palatka", "palatky",
    "person", "persons", "people", "man", "men", "pax", "seater",
    "osobowy", "osobowa", "osobowe", "osoba", "osoby", "osob", "osobowych",
    "mestnye", "mistnyi",
}


#: Words that spell a sleeper count out beside the digit that already carries
#: it.  R6-2: manufacturers write one capacity three ways -- `4`, `4P`,
#: `4-Person` -- and the registry and the census picked opposite spellings for
#: `Kelty Rumpus 4` / `Rumpus 4P Tent` and `Marmot Limestone 4P` /
#: `Limestone 4-Person Tent`.  Only the capacity is folded.  The wider version,
#: dropping the class words in `GENERIC_NAME_TOKENS` as well, was measured and
#: refused: it makes `Tatonka Family Camp` match `Tatonka Alaska Family DLX` and
#: `Trimm Camp II` match `Trimm Eagle II`, and neither recovery is true.
CAPACITY_SLEEPER_WORDS = {"person", "persons", "personen", "people", "pax"}
_CAPACITY_SUFFIXED = re.compile(r"(\d+)p")


def fold_capacity_tokens(parts: Iterable[str]) -> list[str]:
    """Fold `4P` to `4` and drop a sleeper word written after a bare digit."""
    folded: list[str] = []
    for part in parts:
        suffixed = _CAPACITY_SUFFIXED.fullmatch(part)
        if suffixed:
            folded.append(suffixed.group(1))
            continue
        if part in CAPACITY_SLEEPER_WORDS and folded and folded[-1].isdigit():
            continue
        folded.append(part)
    return folded


#: Nouns that name the catalogue surface a walk has to reach.  A scope note that
#: says one of these was not obtained is saying the catalogue was not walked.
CATALOGUE_SURFACE_NOUNS = (
    "catalogue page", "catalog page", "category page", "category url",
    "product grid", "model grid", "listing grid", "product listing",
)
#: What a clause says when it reports an absence rather than a finding.
CATALOGUE_ABSENCE_MARKERS = ("not ", "no ", "never ", "without ")
#: What was read *instead of* the catalogue.  A homepage or a navigation shell
#: is not a catalogue, however completely it was read.
CATALOGUE_SUBSTITUTE_PHRASES = (
    "homepage sample only", "navigation only", "shell only",
)


def scope_denies_catalogue_walk(value: object) -> bool:
    """Whether a surface's own scope note says its catalogue was never walked.

    R6-5.  `CAT-WECHSEL` records `homepage sample only, dedicated /zelte
    catalogue page not walked` and `CAT-ROBENS` records `text only described
    'seven ranges', no individual model grid captured` -- and the same census
    attests, for both, that the catalogue was walked to the end of its list.
    The two statements are about one fact; this is the half that was observed,
    so it is the half that wins.

    Read clause by clause, because `pagination '1 z 2' visible but no explicit
    stated total` reports the absence of a *number*, not of the catalogue, and a
    rule that read the whole note at once would refuse that attestation too.
    """
    note = " ".join(str(value).casefold().split())
    if not note:
        return False
    if any(phrase in note for phrase in CATALOGUE_SUBSTITUTE_PHRASES):
        return True
    for clause in re.split(r"[;,.]", note):
        text = f"{clause.strip()} "
        if not any(noun in text for noun in CATALOGUE_SURFACE_NOUNS):
            continue
        if any(marker in text for marker in CATALOGUE_ABSENCE_MARKERS):
            return True
    return False


#: What a recorded value says when it declares a product simply unavailable.
#: A8: availability is four states and this is not one of them -- "nobody found
#: it in the channels checked" and "it cannot be bought" are different claims,
#: and a bounded search never earns the second.  Twice in the third pilot a page
#: that would not open was written up as the second, and the buyer found the
#: tent in seconds.
ABSOLUTE_UNAVAILABILITY_VERDICTS = {
    "unavailable", "not available", "unobtainable", "cannot be bought",
    "\u043d\u0435\u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0438\u0439", "\u043d\u0435\u0434\u043e\u0441\u0442\u0443\u043f\u043d\u043e", "\u043a\u0443\u043f\u0438\u0442\u0438 \u043d\u0435 \u043c\u043e\u0436\u043d\u0430",
}
_TRAILING_DETAIL = re.compile(r"\s*[(\u2014-].*$", re.DOTALL)


#: A span written the way sources write them: `4-5`, `2,8-3,1`, `3000 - 5000`,
#: `11-12.7`, `from 16700 to 19299`.  A11: wherever a source gave a span and the
#: row carries one number, half the truth was thrown away at collection, before
#: any rule could see it -- `Pinguin Tornado 4 Duralu` is recorded `5 osob`
#: where the maker writes `4-5`, and A10 taught the classifier to read a range
#: that was no longer there.
_SPAN = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:[-\u2010-\u2015\u2212]|\bto\b|\bdo\b|\u0434\u043e)\s*(\d+(?:[.,]\d+)?)(?![\w.,])"
)


def source_span(value: object) -> tuple[float, float] | None:
    """The ascending span a recorded value carries, or `None`.

    A descending pair is not a span -- `2024-2019` is two years written
    backwards, and `4-3 person` is a typo -- and an equal pair is one number
    written twice.
    """
    text = " ".join(str(value).split())
    for match in _SPAN.finditer(text):
        try:
            low = float(match.group(1).replace(",", "."))
            high = float(match.group(2).replace(",", "."))
        except ValueError:
            continue
        if low < high:
            return (low, high)
    return None


def span_collapsed_to_one_number(value: object, recorded: object) -> bool:
    """Whether a span in the source's own wording reached the row as one number.

    A11's third rule, and the fixture the plan asks for: a field whose source
    says `4-5` and whose collected value says `5` is a collection error, not a
    rounding.  Both sides are read the same way, so a row that kept the span is
    never flagged.
    """
    span = source_span(value)
    if span is None:
        return False
    if source_span(recorded) is not None:
        return False
    number = re.search(r"\d+(?:[.,]\d+)?", str(recorded))
    if number is None:
        return False
    return float(number.group(0).replace(",", ".")) in span


def absolute_unavailability_verdict(value: object) -> bool:
    """Whether a recorded value's headline is `unavailable`, full stop.

    Only the headline is read: a value whose detail names a shop or a date is
    still a verdict if it opens with one, and a value that merely mentions the
    word inside a bounded observation -- `in-ua (prom.ua; listing marked
    unavailable)` -- is not.  The narrow form is deliberate.  A wider dictionary
    over the third pilot's corpus fired on `channel-unavailable`, which is a
    brand status this package defines, and on a Ukrainian note about a candidate
    the *buyer* withdrew, and neither is an availability claim at all.
    """
    text = " ".join(str(value).casefold().split())
    if not text:
        return False
    headline = _TRAILING_DETAIL.sub("", text).strip().strip(".;:")
    return headline in ABSOLUTE_UNAVAILABILITY_VERDICTS


#: A bounded absence: something was looked for, in a named scope, and not found.
#: Written as a pattern rather than a list of sentences because the first
#: version was a list of four, and an audit found it matched neither wording
#: the package itself prescribes -- `Not found in the named accessible sources
#: as of DATE`, `not available in the channels checked` -- nor the Ukrainian
#: `\u0443` beside `\u0432`, which alternate freely. It fired on 14 rows of one project and
#: 0 of the 51 496-value corpus, which is what a dictionary fitted to a single
#: run looks like from outside.
_ABSENCE_VERB = r"(?:not\s+(?:found|listed|available|seen)|no\s+(?:listing|offer)s?\s+found)"
_ABSENCE_SCOPE = r"(?:channels?|listings?|sources?|retailers?|shops?|marketplaces?)"
_ABSENCE_UA_VERB = r"(?:\u043d\u0435\s+\u0437\u043d\u0430\u0439\u0434\u0435\u043d\u043e|\u043d\u0435\s+\u0437\u043d\u0430\u0439\u0448\u043e\u0432|\u0432\u0456\u0434\u0441\u0443\u0442\u043d\u0454)"
_ABSENCE_UA_SCOPE = (
    r"(?:\u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445|\u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u044c|\u043a\u0430\u043d\u0430\u043b\u0430\u0445|\u0434\u0436\u0435\u0440\u0435\u043b\u0430\u0445|\u043c\u0430\u0433\u0430\u0437\u0438\u043d\u0430\u0445|\u043c\u0430\u0439\u0434\u0430\u043d\u0447\u0438\u043a\u0430\u0445|\u043f\u0440\u043e\u0434\u0430\u0432\u0446\u0456\u0432)"
)
BOUNDED_ABSENCE = re.compile(
    rf"(?:{_ABSENCE_VERB}\b[^.;]{{0,60}}?\b{_ABSENCE_SCOPE}"
    rf"|{_ABSENCE_UA_VERB}\b[^.;]{{0,60}}?\b{_ABSENCE_UA_SCOPE})",
    re.UNICODE,
)


#: An absence-of-sale claim, in prose rather than in a cell.
#:
#: A buyer-facing note is written in sentences, and the only sentence in the
#: motorcycle run that changed what the buyer did -- "\u0430\u043b\u0435 \u0432 \u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0438\u0445
#: \u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445 \u0457\u0457 \u0437\u0430\u0440\u0430\u0437 \u043d\u0435\u043c\u0430\u0454" -- sat in no table at all.
#:
#: Absence, not availability. The first version of this matched any sale or
#: stock vocabulary, and an audit ran it over the tent pilot's buyer notes: it
#: fired on "\u0426\u0456\u043d\u0438 \u0439 \u043d\u0430\u044f\u0432\u043d\u0456\u0441\u0442\u044c \u0432\u0438\u043d\u0435\u0441\u0435\u043d\u0456 \u0432 \u043e\u043a\u0440\u0435\u043c\u0443 \u0442\u0430\u0431\u043b\u0438\u0446\u044e", a sentence about
#: the record rather than about a product, and on shops that do sell a thing.
#: The claim that needs evidence is the negative one.
#:
#: A dictionary is escapable by rewording and this one is no exception --
#: "\u0457\u0457 \u0437\u0430\u0440\u0430\u0437 \u043d\u0456\u0434\u0435 \u043d\u0435 \u043a\u0443\u043f\u0438\u0442\u0438" is here, a phrase nobody thought of is not. It is
#: written as two halves matched in either order rather than as a list of
#: sentences, because the list version of this package's last dictionary
#: matched neither wording the package itself prescribes.
_GONE_EN = r"(?:not\s+(?:on\s+sale|for\s+sale|available|sold|in\s+stock)|out\s+of\s+stock|sold\s+out|nowhere\s+to\s+buy|cannot\s+be\s+bought|no\s+(?:listing|offer)s?\s+(?:were\s+)?found)"
_GONE_UA = r"(?:\u043d\u0435\u043c\u0430\u0454|\u043d\u0435\u043c\u0430|\u043d\u0435\s+\u0437\u043d\u0430\u0439\u0434\u0435\u043d\u043e|\u043d\u0435\s+\u0437\u043d\u0430\u0439\u0448\u043b\u043e\u0441\u044f|\u043d\u0435\s+\u0437\u043d\u0430\u0439\u0442\u0438|\u0432\u0456\u0434\u0441\u0443\u0442\u043d\u0454|\u0432\u0456\u0434\u0441\u0443\u0442\u043d\u044f|\u0432\u0456\u0434\u0441\u0443\u0442\u043d\u0456\u0439)"
_MARKET_UA = r"(?:\u043f\u0440\u043e\u0434\u0430\u0436\u0443|\u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445|\u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u044c|\u043d\u0430\u044f\u0432\u043d\u043e\u0441\u0442\u0456|\u043c\u0430\u0433\u0430\u0437\u0438\u043d\u0430\u0445|\u043f\u0440\u043e\u0434\u0430\u0432\u0446\u0456\u0432|\u043c\u0430\u0439\u0434\u0430\u043d\u0447\u0438\u043a\u0430\u0445)"
UNAVAILABILITY_PROSE = re.compile(
    rf"(?:{_GONE_EN}"
    rf"|\u043d\u0435\s+\u043f\u0440\u043e\u0434\u0430\u0454\u0442\u044c\u0441\u044f|\u043d\u0456\u0434\u0435\s+\u043d\u0435\s+\u043a\u0443\u043f\u0438\u0442\u0438"
    rf"|{_GONE_UA}\b[^.;!?]{{0,40}}?{_MARKET_UA}"
    rf"|{_MARKET_UA}[^.;!?]{{0,40}}?{_GONE_UA}\b)",
    re.IGNORECASE | re.UNICODE,
)


def unavailability_prose_claim(value: object) -> bool:
    """Whether a sentence says the thing cannot be bought.

    The mirror of :func:`bounded_absence_claim` one layer out: that one reads a
    recorded cell, this one reads the prose a buyer actually reads. It answers
    only "does this sentence say it is not on sale"; whether anybody looked is
    the caller's question, and the two together are the finding.
    """
    text = str(value)
    if not text.strip():
        return False
    return bool(UNAVAILABILITY_PROSE.search(text))


def bounded_absence_claim(value: object) -> bool:
    """Whether a value says a search of named places happened and found nothing.

    Deliberately the mirror of the absolute-verdict dictionary beside it. That
    one refuses a claim no evidence could support; this one recognises a claim
    that *names its own evidence*, so a gate can go and see whether the evidence
    is there. A value that merely lacks a number -- `unknown`, an empty cell --
    makes no claim and is not this.

    The scope word is required, and it is the sales-channel family rather than
    anything searchable. `not found in the specification catalogues checked` is
    a real bounded claim and a true one; it is not a claim about where a thing
    can be bought, and the gate that reads this compares against a table of
    shops.
    """
    text = " ".join(str(value).casefold().split())
    return bool(text) and bool(BOUNDED_ABSENCE.search(text))


def normalized_tokens(value: object) -> list[str]:
    """Return Unicode-aware NFKC/casefolded alphanumeric tokens."""
    normalized = unicodedata.normalize("NFKC", str(value)).casefold()
    return re.findall(r"[\w]+", normalized, re.UNICODE)


def brand_tokens(value: object) -> list[str]:
    """Fold case and diacritics while preserving token boundaries."""
    normalized = unicodedata.normalize("NFKD", str(value)).casefold()
    without_marks = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.findall(r"[\w]+", without_marks, re.UNICODE)


def brand_identity(value: object) -> str:
    return "".join(brand_tokens(value))


def compact_identity(value: object) -> str:
    return "".join(normalized_tokens(value))


def model_identity(brand: object, model: object, generation: object = "") -> str:
    return "::".join((brand_identity(brand), compact_identity(model), compact_identity(generation)))


def brand_alias_candidates(values: Iterable[object]) -> list[tuple[str, str]]:
    """Return conservative token-prefix candidates after exact aliases collapse."""
    representatives: dict[str, str] = {}
    for value in values:
        raw = str(value).strip()
        key = brand_identity(raw)
        if raw and key and key != "multi":
            representatives.setdefault(key, raw)
    ordered = sorted(representatives.values(), key=lambda value: (brand_identity(value), value))
    candidates: list[tuple[str, str]] = []
    for index, left in enumerate(ordered):
        left_tokens = brand_tokens(left)
        for right in ordered[index + 1 :]:
            right_tokens = brand_tokens(right)
            shorter, longer = (
                (left_tokens, right_tokens)
                if len(left_tokens) < len(right_tokens)
                else (right_tokens, left_tokens)
            )
            if shorter and len(shorter) < len(longer) and longer[: len(shorter)] == shorter:
                candidates.append((left, right))
    return candidates


def merged_model_identity(brand: object, model: object, generation: object = "") -> str:
    """Preserve the canonical producer's field-concatenated identity semantics."""
    return compact_identity(f"{brand} {model} {generation}")


def model_sort_key(row: Mapping[str, Any]) -> str:
    def field(*names: str) -> object:
        for name in names:
            if name in row:
                return row[name]
        return ""

    return merged_model_identity(
        field("brand", "Brand"),
        field("model", "Model"),
        field("generation", "Generation"),
    )


def escape_markdown_cell(value: object) -> str:
    """Encode a scalar so it occupies exactly one Markdown table cell."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")


def markdown_row(values: Iterable[object]) -> str:
    return "| " + " | ".join(escape_markdown_cell(value) for value in values) + " |"


def parse_markdown_cells(line: str) -> list[str]:
    """Parse one pipe table row, honoring backslash-escaped pipes and slashes."""
    raw = line.strip()
    if raw.startswith("|"):
        raw = raw[1:]
    if raw.endswith("|") and not raw.endswith("\\|"):
        raw = raw[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for character in raw:
        if escaped:
            current.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(character)
    if escaped:
        current.append("\\")
    cells.append("".join(current).strip())
    return cells


# ---------------------------------------------------------------------------
# Capacity written as a range
#
# `Pinguin Tornado 4 Duralu` left the third pilot's census as "five-person".
# The maker writes 4-5; whoever classified it took the upper bound, banded the
# row `adjacent-upper`, and the narrowing removed it.  A range is not one
# number, and reading it as its upper bound is the reading that loses products.
#
# The shipped rule: a range bands by its lower bound, and where the span reaches
# a band nearer the target than the lower bound's own, it takes that nearer band
# instead.  Both readings are reported -- `band` is what the row gets,
# `lower_bound_band` is the strict lower-bound reading -- because the two differ
# and the difference is a decision, not an implementation detail.  Pure
# lower-bound banding would put `3-4` in `adjacent-lower` and so fail the second
# half of the requirement, that a target band of 4 must see a model written
# `3-4`; on the third pilot's own census it would also have moved
# `Pinguin Gemini 210` (3-4) and `KingCamp Anizo S 320` (2-4) out of the target
# band, which is the loss this rule exists to prevent.
# ---------------------------------------------------------------------------

# A range only counts as a capacity when a capacity word stands beside it.  A
# census note routinely glosses the band it assigned -- a Ukrainian gloss that
# reads "band adjacent-upper (at 5-6)" -- and a bare number pair would read that
# gloss as the product's capacity and reband every adjacent row to itself.
# The Cyrillic alternatives are written as escapes: this package is ASCII, and
# the words a Ukrainian source prints -- osib, mists, mistsya, mists- -- are
# exactly the words the census records.
CAPACITY_WORDS = (
    r"person|persons|people|man|men|pax|osoby|osob|osobowy|osobowa"
    "|\u043e\u0441\u0456\u0431|\u043c\u0456\u0441\u0446\u044c|\u043c\u0456\u0441\u0446\u044f|\u043c\u0456\u0441\u0446"
)
CAPACITY_RANGE_PATTERNS = (
    re.compile(
        r"(?:capacity|sleeper capacity|\u043c\u0456\u0441\u0442\u043a\u0456\u0441\u0442\u044c)"
        r"(?:\s+range)?\s*:?\s*(\d+)\s*[-–—]\s*(\d+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(\d+)\s*[-–—]\s*(\d+)\s*-?\s*(?:" + CAPACITY_WORDS + r")\b",
        re.IGNORECASE,
    ),
)
# Preference between the bands a range spans: the nearer the target, the more of
# the buyer's attention the row deserves.  A range that reaches the target band
# is a target-band product with an upper bound, not an out-of-band one.
CAPACITY_BAND_PREFERENCE = ("target", "adjacent-lower", "adjacent-upper", "outside-band")
CAPACITY_RANGE_BAND_RULE = "lower-bound-or-nearer-band-spanned"
CAPACITY_RANGE_FLAG = "capacity is a range, banded by its lower bound"
CAPACITY_RANGE_NOTE_RE = re.compile(r"Capacity range \((\d+)–(\d+)\)")


#: Why a number pair that looked like a capacity range was not read as one.
CAPACITY_RANGE_REFUSED_DASH_CHAIN = "dash-chain-continues"
CAPACITY_RANGE_REFUSED_TWO_RANGES = "two-ranges-in-one-note"
CAPACITY_RANGE_REFUSED_DESCENDING = "descending-pair"
CAPACITY_RANGE_REFUSALS = (
    CAPACITY_RANGE_REFUSED_DASH_CHAIN,
    CAPACITY_RANGE_REFUSED_TWO_RANGES,
    CAPACITY_RANGE_REFUSED_DESCENDING,
)
# A dash chain: the pair is one link of a longer list written with dashes.
# `4-6-8 person` is the dash spelling of `4/6/8 person`, which the line-name
# detector already refuses to treat as a model; before R3 the range parser read
# its *last* pair, (6, 8), and rebanded the row to `adjacent-upper`.
_CAPACITY_DASH = r"[-\u2013\u2014]"
_CAPACITY_CHAIN_BEFORE = re.compile(r"\d+\s*" + _CAPACITY_DASH + r"\s*$")
_CAPACITY_CHAIN_AFTER = re.compile(r"^\s*" + _CAPACITY_DASH + r"\s*\d")


def parse_capacity_range_detail(value: object) -> dict[str, Any]:
    """Read the capacity range a text states, and say why it read none.

    Three refusals, each reported rather than resolved in silence:

    * `dash-chain-continues` -- the pair is a link in a longer dash list, which
      is a product *line* title and not a capacity (`4-6-8 person`);
    * `two-ranges-in-one-note` -- a note stating two different ranges does not
      state one, and taking the first pair is a coin toss.  Both patterns are
      run to completion and their pairs unioned before this is decided: R3 broke
      out of the loop after the first pattern that matched anything, so two
      ranges were refused only when the *same* pattern found both, and
      `stated capacity range 4-6 person; also sold as 6-8 person` -- one spelling
      for each pattern -- was silently read as `(4, 6)`;
    * `descending-pair` -- `4-2 person` is a line title written backwards, and
      R2's silent swap turned it into the target band.

    R2 took the first match and swapped the bounds when they descended, so all
    three faults produced a confident number.  `parse_capacity_range` keeps its
    signature and answers `None` for every refusal.
    """
    text = str(value)
    found: list[tuple[int, int]] = []
    refusals: list[str] = []
    for pattern in CAPACITY_RANGE_PATTERNS:
        for match in pattern.finditer(text):
            low, high = int(match.group(1)), int(match.group(2))
            before = text[: match.start()]
            after = text[match.end():]
            # The chain may continue on either side of the pair the pattern took.
            inner = match.group(0)
            tail = inner[inner.rfind(str(high)) + len(str(high)):]
            if _CAPACITY_CHAIN_BEFORE.search(before) or _CAPACITY_CHAIN_AFTER.match(tail + after):
                if CAPACITY_RANGE_REFUSED_DASH_CHAIN not in refusals:
                    refusals.append(CAPACITY_RANGE_REFUSED_DASH_CHAIN)
                continue
            if low > high:
                if CAPACITY_RANGE_REFUSED_DESCENDING not in refusals:
                    refusals.append(CAPACITY_RANGE_REFUSED_DESCENDING)
                continue
            if low == high:
                continue
            if (low, high) not in found:
                found.append((low, high))
    if len(found) > 1:
        refusals.append(CAPACITY_RANGE_REFUSED_TWO_RANGES)
        return {"range": None, "refusals": refusals, "candidates": found}
    if refusals:
        # A refusal wins over a pair read elsewhere in the same note: the note
        # has already shown it writes capacities in a shape this rule cannot
        # read, and a reader has to look at it either way.
        return {"range": None, "refusals": refusals, "candidates": found}
    return {
        "range": found[0] if found else None,
        "refusals": refusals,
        "candidates": found,
    }


def capacity_range_refusals(value: object) -> list[str]:
    """Why this text states no capacity range this package will read; empty if it does."""
    return parse_capacity_range_detail(value)["refusals"]


def parse_capacity_range(value: object) -> tuple[int, int] | None:
    """Return the capacity range a text states, or None.

    Only a number pair a capacity word introduces or follows is read, the pair
    must ascend, the note must state exactly one, and a pair that is a link in a
    longer dash chain is refused -- see :func:`parse_capacity_range_detail`,
    which says which of those it was.
    """
    return parse_capacity_range_detail(value)["range"]


def parse_band_values(value: object) -> set[int]:
    """Read one `capacity-bands` Values cell: `4`, `5-6`, `3, 5` all parse."""
    values: set[int] = set()
    text = str(value)
    for part in re.split(r"[,;]", text):
        span = re.fullmatch(r"\s*(\d+)\s*[-–—]\s*(\d+)\s*", part)
        if span:
            low, high = sorted((int(span.group(1)), int(span.group(2))))
            values.update(range(low, high + 1))
            continue
        single = re.fullmatch(r"\s*(\d+)\s*", part)
        if single:
            values.add(int(single.group(1)))
    return values


def band_for_capacity(capacity: int, band_values: Mapping[str, set[int]]) -> str:
    """The band one capacity number falls in; `outside-band` when no band holds it."""
    for band in CAPACITY_BAND_PREFERENCE:
        if capacity in band_values.get(band, set()):
            return band
    return "outside-band"


def band_for_capacity_range(
    low: int, high: int, band_values: Mapping[str, set[int]]
) -> dict[str, Any]:
    """Band a capacity range, reporting the strict lower-bound reading beside it."""
    spanned = set(range(low, high + 1))
    lower_band = band_for_capacity(low, band_values)
    band = lower_band
    for candidate in CAPACITY_BAND_PREFERENCE:
        if candidate == lower_band:
            break
        if spanned & band_values.get(candidate, set()):
            band = candidate
            break
    return {
        "band": band,
        "lower_bound_band": lower_band,
        "rule": CAPACITY_RANGE_BAND_RULE,
        "low": low,
        "high": high,
    }


def capacity_range_note(low: int, high: int, band: str) -> str:
    """The visible marker a row with a range capacity carries, in one fixed shape."""
    return f"Capacity range ({low}–{high}): {CAPACITY_RANGE_FLAG}; band {band}"


def capacity_range_note_bounds(note: object) -> tuple[int, int] | None:
    """Return the range a row's marker records, or None when it carries none."""
    match = CAPACITY_RANGE_NOTE_RE.search(str(note))
    return (int(match.group(1)), int(match.group(2))) if match else None


# ---------------------------------------------------------------------------
# Material names, and what an empty field is not
#
# The third pilot's census recorded a pole material for about one row in ten:
# 46 rows aluminium, 4 aluminium (DAC), 109 fibreglass, 10 steel, 12 `other`
# -- and 330 with nothing at all.  Every Pinguin with `Duralu` in the
# model name -- an aluminium alloy, printed in the product's own name -- was
# recorded as `other` or left blank, and the tent the buyer eventually bought
# fell out of an "aluminium only" filter that was running on a tenth of the
# census while looking like an answer about all of it.
#
# Three rules follow, and they are one contract:
#   1. a name is normalised from the material field *and* from the model name,
#      and a value read from a name is marked as read from a name;
#   2. an empty field is not the value `other` -- `other` says someone
#      established it is something else, and the unknown-value penalty depends
#      on the difference;
#   3. a filter over the field says how many rows it cannot see.
# ---------------------------------------------------------------------------

MATERIAL_ALUMINIUM = "aluminium"
MATERIAL_FIBREGLASS = "fibreglass"
MATERIAL_STEEL = "steel"
MATERIAL_OTHER = "other"
MATERIAL_VALUES = (MATERIAL_ALUMINIUM, MATERIAL_FIBREGLASS, MATERIAL_STEEL, MATERIAL_OTHER)

# Tokens that name a material wherever they stand.  Alloy designations are here
# because a maker writes `7001` or `Duralu` and never writes "aluminium".
MATERIAL_TOKENS: dict[str, str] = {
    "duralu": MATERIAL_ALUMINIUM, "dural": MATERIAL_ALUMINIUM,
    "duraluminium": MATERIAL_ALUMINIUM, "alu": MATERIAL_ALUMINIUM,
    "aluminium": MATERIAL_ALUMINIUM, "aluminum": MATERIAL_ALUMINIUM,
    "aluminij": MATERIAL_ALUMINIUM,
    "7001": MATERIAL_ALUMINIUM, "7075": MATERIAL_ALUMINIUM, "6061": MATERIAL_ALUMINIUM,
    "dac": MATERIAL_ALUMINIUM,
    "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439": MATERIAL_ALUMINIUM, "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0454\u0432\u0456": MATERIAL_ALUMINIUM,
    "\u0430\u043b\u044e\u043c\u0438\u043d\u0438\u0439": MATERIAL_ALUMINIUM, "\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u044e": MATERIAL_ALUMINIUM,
    "fiberglass": MATERIAL_FIBREGLASS, "fibreglass": MATERIAL_FIBREGLASS,
    "fiberglas": MATERIAL_FIBREGLASS, "durapol": MATERIAL_FIBREGLASS,
    "powerflex": MATERIAL_FIBREGLASS, "durawrap": MATERIAL_FIBREGLASS,
    "\u0442\u0435\u043a\u0441\u0442\u043e\u043b\u0456\u0442": MATERIAL_FIBREGLASS, "\u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e": MATERIAL_FIBREGLASS,
    "\u0441\u043a\u043b\u043e\u043f\u043b\u0430\u0441\u0442\u0438\u043a": MATERIAL_FIBREGLASS, "\u0441\u0442\u0435\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e": MATERIAL_FIBREGLASS,
    "steel": MATERIAL_STEEL, "\u0441\u0442\u0430\u043b\u044c": MATERIAL_STEEL, "\u0441\u0442\u0430\u043b\u0435\u0432\u0456": MATERIAL_STEEL,
    # `stal` is the Czech and Polish spelling; `stahl` the German one, and R4
    # added it because the marker now has to find the material a value denies
    # before it may call the value a denial -- `ohne Stahl` denies nothing this
    # dictionary can read until the dictionary can read `Stahl`.
    "stal": MATERIAL_STEEL, "stahl": MATERIAL_STEEL,
}
# Only these may be read out of a model name.  A model called `Steel` is telling
# you what its poles are; a model whose *spec field* says `other` is telling you
# somebody looked.  The alloy designations are the whole point of the rule.
MATERIAL_NAME_TOKENS = frozenset({
    "duralu", "dural", "duraluminium", "alu", "aluminium", "aluminum",
    "7001", "7075", "6061", "dac",
    "fiberglass", "fibreglass", "fiberglas", "durapol", "powerflex", "durawrap",
    "steel",
})
# Values that say "established as something else".  They are a recorded finding,
# not a missing one, and they are the only recorded value a name may overrule.
MATERIAL_OTHER_TOKENS = frozenset({"other", "\u0456\u043d\u0448\u0435", "\u0438\u043d\u043e\u0435", "jine", "inne", "andere"})

# R3-1: a frame construction that is not a pole material.  Four of the third
# pilot's tents record `TPU inflatable air beams (+ aluminium living-room bar)`
# and were counted among its sixty aluminium rows; they have no poles at all,
# and the aluminium is a bar in the living area.  These tokens do not name a
# material and never become a filter value -- they exist so that a value naming
# an inflatable frame *and* a material is recognised as saying two things, which
# is the same fault as a value naming two materials.
MATERIAL_AIR_FRAME_KIND = "air-frame"
MATERIAL_AIR_FRAME_RE = re.compile(
    r"\b(?:airbeam|airbeams|airpole|airpoles|inflatable"
    r"|air\s*[-\u2013]?\s*(?:beam|beams|tube|tubes|frame|frames|pole|poles))\b",
    re.IGNORECASE,
)

# R3-3: a value that denies a material, or compares one with another, is not a
# record of that material.  The third pilot's own column holds `TPU inflatable
# air tubes (no rigid poles)`; the auditor reproduced `\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` ("not aluminium")
# and a twenty-row column of `\u0434\u043e\u0440\u043e\u0436\u0447\u0435 \u0437\u0430 \u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e` ("more expensive than
# fibreglass"), and both normalised to the material they were talking *about*.
# The marker is read before anything else: such a value is dropped before the
# column is scored and is never normalised.
MATERIAL_MARKER_NEGATION = "negation"
MATERIAL_MARKER_COMPARISON = "comparison"
# R4-10: a value that names an inflatable frame and nothing else is not a
# spelling the dictionary is missing -- `air-frame` is a kind this package
# knows.  It gets its own marker so the two rows saying `Air beams (Easy Air
# inflatable frame)` stop being reported as a hole somebody should fill.
MATERIAL_MARKER_AIR_FRAME = MATERIAL_AIR_FRAME_KIND
# Only words that carry the marker on their own.  A preposition such as the
# Ukrainian `\u0437\u0430` is deliberately absent: it appears in ordinary spec prose and
# refusing on it would delete readings the buyer needs.
MATERIAL_NEGATION_TOKENS = frozenset({
    "no", "not", "non", "without", "none", "kein", "keine", "ohne", "bez", "nie",
    # R5. The R4 audit read `nicht Aluminium`, `sans aluminium` and `geen
    # aluminium` as records of aluminium: the relation was right and the
    # dictionary of negations was three languages short.
    "nicht", "sans", "geen",
    "\u043d\u0435", "\u043d\u0456", "\u0431\u0435\u0437", "\u043d\u0435\u043c\u0430\u0454", "\u043d\u0435\u043c\u0430",
})
# R5. Negations that stand *after* the thing they deny: `aluminium free`,
# `\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u044e \u043d\u0435\u043c\u0430\u0454`, `\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 \u2014 \u043d\u0456`. Ukrainian puts the negation after the
# noun routinely and this is the project's own language, so R4's forward-only
# relation read all four as records of the material they deny.
#
# Only predicative negations are here. `\u043d\u0435` is deliberately absent: it stands
# before the word it negates, so `\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439 \u043d\u0435 \u0444\u0430\u0440\u0431\u043e\u0432\u0430\u043d\u0438\u0439` says the aluminium
# is unpainted, not that there is no aluminium.
MATERIAL_NEGATION_AFTER_TOKENS = frozenset({
    "free", "\u043d\u0456", "\u043d\u0435\u043c\u0430\u0454", "\u043d\u0435\u043c\u0430",
})
# R5. The idiom stop-list R4's work order asked for and R4 left out, on the
# ground that "one relation replaces it". It does not: this project writes the
# material *after* the idiom as often as before it, and
# `\u043d\u0435 \u043e\u043f\u0443\u0431\u043b\u0456\u043a\u043e\u0432\u0430\u043d\u043e: \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` is its single most repeated free-text value,
# 1032 occurrences. What a negation followed by one of these denies is the
# record, whatever material stands after it.
MATERIAL_PROVENANCE_TOKENS = frozenset({
    "published", "publish", "publishes", "stated", "state", "states", "listed",
    "list", "lists", "given", "disclosed", "declared", "specified", "known",
})
#: The same words in a language that inflects them, matched by prefix.
MATERIAL_PROVENANCE_PREFIXES = (
    "\u043e\u043f\u0443\u0431\u043b\u0456\u043a", "\u043e\u043f\u0443\u0431\u043b\u0438\u043a", "\u0432\u043a\u0430\u0437", "\u0437\u0430\u0437\u043d\u0430\u0447", "\u043d\u0430\u0432\u0435\u0434\u0435\u043d", "\u043f\u043e\u0432\u0456\u0434\u043e\u043c",
)
MATERIAL_COMPARISON_TOKENS = frozenset({
    "than", "versus", "vs", "cheaper", "dearer", "pricier", "lighter", "heavier",
    "stronger", "weaker", "better", "worse", "thinner", "thicker",
})
# Ukrainian comparatives inflect, so they are matched by prefix.
MATERIAL_COMPARISON_PREFIXES = (
    "\u0434\u043e\u0440\u043e\u0436\u0447", "\u0434\u0435\u0448\u0435\u0432\u0448", "\u043b\u0435\u0433\u0448", "\u0432\u0430\u0436\u0447", "\u043c\u0456\u0446\u043d\u0456\u0448", "\u0442\u043e\u043d\u0448", "\u0442\u043e\u0432\u0449",
)
# R4-2.  How far after the marker word the material it is about may stand.
#
# R3 matched a standalone `no` / `not` / `\u043d\u0435` / `\u0431\u0435\u0437` anywhere in the value,
# and this project's house style for provenance is `grade not published`, `no
# denier published`, `does not state`.  `Aluminium (grade not published)` was
# therefore refused, and a twenty-row column written that way stopped being a
# material column at all -- every row described to the buyer as "denies or
# compares a material", which is false about all twenty.  Live in volume on the
# neighbouring columns of this project's own table: 65 of 191 availability
# values, 43 of 45 pitch times, 35 of 189 fabrics, 32 of 172 price notes.
#
# A denial is about a material only when the material stands *after* it: `no
# aluminium poles`, `\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439`, `cheaper than fibreglass`, `\u0434\u043e\u0440\u043e\u0436\u0447\u0435 \u0437\u0430
# \u0441\u043a\u043b\u043e\u0432\u043e\u043b\u043e\u043a\u043d\u043e` -- or, for a predicative negation, immediately before it.
#
# R4 wrote that no list of idioms was needed because one relation replaced it.
# It did not. The idiom `\u043d\u0435 \u043e\u043f\u0443\u0431\u043b\u0456\u043a\u043e\u0432\u0430\u043d\u043e: \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` puts the material after
# the negation and was refused all the same; see MATERIAL_PROVENANCE_TOKENS,
# which is read first and settles the value whatever follows it.
#
# Three tokens rather than two, because `not made of aluminium` stands at three.
MATERIAL_MARKER_REACH = 3

#: What a value refused for naming two things is reported as.
MATERIAL_CONFLICT_KIND = "names-more-than-one"

#: What each marker says about a value, in the words a buyer reads.  R3 printed
#: one sentence -- "deny or compare a material" -- over every refused value, and
#: it became a false statement about a row the moment `air-frame` got a marker
#: of its own.  One clause per marker instead.
MATERIAL_MARKER_SENTENCE = {
    MATERIAL_MARKER_NEGATION: "deny a material rather than record one",
    MATERIAL_MARKER_COMPARISON: "compare materials rather than record one",
    MATERIAL_MARKER_AIR_FRAME: "name an inflatable frame rather than a material",
}


def refused_by_marker(values: Iterable[object]) -> dict[str, dict[str, Any]]:
    """`marker -> {rows, values}` for every value a marker refused."""
    grouped: dict[str, list[str]] = {}
    for value in values:
        marker = material_value_marker(value)
        if marker:
            grouped.setdefault(marker, []).append(str(value))
    return {
        marker: {"rows": len(items), "values": sorted(set(items))}
        for marker, items in sorted(grouped.items())
    }


def refusal_clauses(grouped: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """One readable clause per marker present, in the marker's own words."""
    return [
        f"{item['rows']} {MATERIAL_MARKER_SENTENCE.get(marker, marker)}"
        + (f" ({', '.join(item['values'])})" if item["values"] else "")
        for marker, item in grouped.items()
    ]


def _governs_a_material(
    tokens: Sequence[str], words: frozenset[str], prefixes: tuple[str, ...] = (),
    *, after: frozenset[str] = frozenset(),
) -> bool:
    """Whether one of `words` stands within reach of a material token it governs.

    Forward first: `no aluminium poles` denies the aluminium.  A provenance word
    reached before any material settles the value the other way -- `grade not
    published: aluminium` and `\u043d\u0435 \u043e\u043f\u0443\u0431\u043b\u0456\u043a\u043e\u0432\u0430\u043d\u043e: \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` deny the record,
    not the metal, and this project writes that 1032 times.

    Then backward by one, for the predicative negations in `after`:
    `\u0430\u043b\u044e\u043c\u0456\u043d\u0456\u044e \u043d\u0435\u043c\u0430\u0454` and `aluminium free` deny what stands in front of them.
    """
    for position, token in enumerate(tokens):
        forward = token in words or bool(prefixes and token.startswith(prefixes))
        backward = token in after
        if not forward and not backward:
            continue
        if forward:
            idiom = False
            for word in tokens[position + 1: position + 1 + MATERIAL_MARKER_REACH]:
                if word in MATERIAL_PROVENANCE_TOKENS or word.startswith(
                    MATERIAL_PROVENANCE_PREFIXES
                ):
                    idiom = True
                    break
                if word in MATERIAL_TOKENS:
                    return True
            if idiom:
                continue
        # `free` reaches backward and never forward: this project records
        # `DuraAir PVC-free air tubes + aluminium poles`, where what is free of
        # PVC is the tube and the aluminium is the pole beside it.
        if backward and position and tokens[position - 1] in MATERIAL_TOKENS:
            return True
    return False


def material_value_marker(value: object) -> str:
    """`negation`, `comparison`, `air-frame`, or empty: why this is not a record.

    R2.1 and R2.2 both read `\u043d\u0435 \u0430\u043b\u044e\u043c\u0456\u043d\u0456\u0439` and `no aluminium poles` as aluminium.
    A value that denies or compares is about a material without holding one, and
    the two cases are named apart because they mean different things to a reader.
    R3 then matched the marker word anywhere in the value and refused this
    project's own provenance idiom with it; see `MATERIAL_MARKER_REACH`.

    A value naming an inflatable frame and no material is not a denial and not a
    missing spelling: it is a frame kind this package knows, and it is named as
    one.
    """
    tokens = normalized_tokens(value)
    if _governs_a_material(
        tokens, MATERIAL_NEGATION_TOKENS, after=MATERIAL_NEGATION_AFTER_TOKENS
    ):
        return MATERIAL_MARKER_NEGATION
    if _governs_a_material(
        tokens, MATERIAL_COMPARISON_TOKENS, MATERIAL_COMPARISON_PREFIXES
    ):
        return MATERIAL_MARKER_COMPARISON
    if materials_named(value) == [MATERIAL_AIR_FRAME_KIND]:
        return MATERIAL_MARKER_AIR_FRAME
    return ""


# R4-7: parts of a tent that are not its frame.  A second material written
# against one of these is hardware on a frame of the first material, not a
# second frame material: `Fibreglass (steel pegs)`, `shock-corded fibreglass
# with aluminium ferrules` and `laminated fibreglass + steel (canopy supports)`
# are all fibreglass frames, and R3 refused all three as conflicts -- 3 of the
# 13 fibreglass rows it moved out of the buyer's filter.
#
# `poles`, `beams`, `tubes`, `arches` and `bar` are deliberately absent.  A
# second material *in a pole* is a second frame material, which is the conflict
# this rule exists to report: `Fibreglass (plus four 16 mm steel upright poles)`
# and `TPU inflatable air beams (+ aluminium living-room bar)` stay refused.
#
# R5 removed `canopy`, `awning`, `support` and `supports` for the same reason
# those five were never in it.  A canopy frame is frame; a support is a support
# *of* the frame; `Aluminium frame with steel canopy poles` lost its steel and
# `aluminium main poles, fibreglass supports` lost its fibreglass, each read as
# one material where the value names two.  What is left is hardware: things
# bolted to a frame, never the frame.
MATERIAL_SECONDARY_PARTS = frozenset({
    "peg", "pegs", "stake", "stakes", "ferrule", "ferrules",
    "guy", "guyline", "guylines", "pin", "pins", "eyelet", "eyelets",
    "clip", "clips", "buckle", "buckles",
})
#: How far after a material token the part it belongs to may stand.  Scanning
#: stops at the next material token, so the part word beside the *second*
#: material never reaches back over the first.
MATERIAL_SECONDARY_REACH = 2


def materials_in_order(value: object) -> list[tuple[str, str]]:
    """`(token, material)` for every material token, hardware ones set aside.

    A material token that governs a peg, a ferrule or a canopy names hardware on
    somebody else's frame.  It is dropped when the value names a material
    somewhere else, and kept when it is all the value says -- `steel pegs` on its
    own is still a record of steel and nothing else is on offer.
    """
    tokens = normalized_tokens(value)
    primary: list[tuple[str, str]] = []
    secondary: list[tuple[str, str]] = []
    for position, token in enumerate(tokens):
        material = MATERIAL_TOKENS.get(token)
        if not material:
            continue
        part = False
        for word in tokens[position + 1: position + 1 + MATERIAL_SECONDARY_REACH]:
            if word in MATERIAL_TOKENS:
                break
            if word in MATERIAL_SECONDARY_PARTS:
                part = True
                break
        (secondary if part else primary).append((token, material))
    return primary or secondary


def materials_named(value: object) -> list[str]:
    """Every distinct frame kind one value names, in the order it names them.

    A frame kind is a material the dictionary knows, or `air-frame`.  One kind is
    a reading; two are a conflict.  `other` is a kind like any other here: a
    value that says both `other` and `steel` says two things.  A material that
    belongs to a part rather than to the frame is not one of the kinds; see
    `MATERIAL_SECONDARY_PARTS`.
    """
    kinds: list[str] = []
    for _token, material in materials_in_order(value):
        if material not in kinds:
            kinds.append(material)
    if MATERIAL_AIR_FRAME_RE.search(str(value)) and MATERIAL_AIR_FRAME_KIND not in kinds:
        kinds.append(MATERIAL_AIR_FRAME_KIND)
    return kinds


def material_value_conflict(value: object) -> list[str]:
    """The kinds a value names when it names more than one; empty otherwise.

    R2.2 left the first token winning in silence: `Fibreglass (plus four 16 mm
    steel upright poles)` filed under fibreglass, `TPU inflatable air beams (+
    aluminium living-room bar)` under aluminium.  A coin toss recorded as a fact
    is worse than an unread value, because the buyer cannot see it happened.
    """
    kinds = materials_named(value)
    return kinds if len(kinds) > 1 else []


MATERIAL_SOURCE_FIELD = "field"
MATERIAL_SOURCE_NAME = "model-name"
MATERIAL_DERIVED_MARKER = "read from the model name, not from a spec"

# What makes a column a material column is what its values say, not what shape a
# type inference gave it.  R2 gated the whole material pass on the column being
# inferred `cat`; the third pilot declares its pole-material part `text` and
# would be inferred `text` anyway -- 81 distinct spellings over 185 recorded
# values against a 15-value category ceiling -- so the pass never reached the one
# project it was written for.  The decision is now made from content.
#
# A value *names* a material when the dictionary reads one out of it and the
# value is short enough that the material is what the value is about.  That is
# the whole difference between `Pressfit Al 7001` and `aluminium twin-spar, cast
# swingarm`: the second is a sentence about a frame that happens to contain a
# material word, and reading it as a material field attaches one filter value to
# a dozen different sentences.
MATERIAL_VALUE_MAX_TOKENS = 3
# A majority, not a single sighting.  On pilot 3 the pole-material part scores
# 0.795 and the next column scores 0.059, so the threshold is nowhere near a
# boundary; it is set at a half because "most of what is written here is a
# material" is the honest statement of what a material column is.
MATERIAL_COLUMN_SHARE = 0.5
# Two naming values, so a column holding one recorded row cannot become a
# material column on a single word.
MATERIAL_COLUMN_MIN_NAMING = 2
MATERIAL_COLUMN_REASON_CONTENT = "most recorded values name a material"
MATERIAL_COLUMN_REASON_SHORT = (
    "and most of what the dictionary read is short enough to be a material value"
)
# The declared-unit branch is gone, and this is why.
#
# R2.1 added it as "the cheap explicit hook": a column whose own unit cell names
# a material is a material column without any inference over values.  Its
# acceptance was three empty strings and a unit, and on the only real project
# available it fired on **0 of 21** columns -- the third pilot writes the unit
# `\u043c\u0430\u0442\u0435\u0440\u0456\u0430\u043b, \u043c\u043c` on the *field* and leaves every one of its three
# parts blank -- so it was the fifth instance of exactly the fault the round was
# written to stop.
#
# The obvious repair was to let a part inherit its parent field's unit when its
# own is blank.  Measured on the real project, that repair takes `F-02::material`
# (which the content rule already takes, at 0.795) and *also* takes
# `F-02::note`, a free-prose column with 2 naming values out of 34, share 0.059
# -- a column of sentences about poles turned into a material column with a
# filter and a coverage line, because a sibling part's parent said `material`.
# It adds one right answer that was not missing and one wrong answer that was.
#
# So the branch is deleted rather than repaired.  A column is a material column
# when most of what is recorded in it names a material, and nothing else.  Where
# the dictionary is too weak to reach that bar, the column is reported as
# unread rather than silently taken or silently dropped -- see
# `MATERIAL_COLUMN_MIN_NAMING` and the below-threshold notice.


def value_names_material(value: object) -> str:
    """Return the material a short value *is*, as opposed to merely mentions.

    A value long enough to be a sentence is not a material field's value, however
    many material words it carries.  This is the one guard between a pole-material
    column and a frame-description column, and it is measured in tokens because
    every language in scope writes `7001 T6 Aluminium` in three of them.
    """
    tokens = normalized_tokens(value)
    if not tokens or len(tokens) > MATERIAL_VALUE_MAX_TOKENS:
        return ""
    # R3-3 and R3-1: a denial, a comparison and a value naming two kinds are all
    # values that are *about* a material without holding one.
    if material_value_marker(value) or material_value_conflict(value):
        return ""
    material, _token = material_from_tokens(value)
    return material if material and material != MATERIAL_OTHER else ""


def material_read_from_value(value: object) -> str:
    """The material this value records, whatever its length; empty when none.

    Length is not part of this question.  R2.2 used one number for two jobs: the
    \u22643-token guard gated the *column* decision while the values themselves were
    normalised regardless, so the third pilot's share was computed over 147
    values while 178 of them were being read.  Reading and being-about-material
    are now two measurements, and this is the first.
    """
    if material_value_marker(value) or material_value_conflict(value):
        return ""
    material, _token = material_from_tokens(value)
    if material:
        return material
    if any(token in MATERIAL_OTHER_TOKENS for token in normalized_tokens(value)):
        return MATERIAL_OTHER
    return ""


def material_column_evidence(values: Iterable[object]) -> dict[str, Any]:
    """Decide from content whether a column holds materials.

    Returns the measurement as well as the verdict, so a report can say how many
    values the decision was made on rather than only that it was made -- and so
    that a column the dictionary *nearly* reads can be reported as such instead
    of disappearing.  `unread` and `unread_values` are the values this column
    holds that the dictionary could not read as a material; where the column does
    not qualify, they are the whole point of the report.

    Three separate questions, after R3-2 and R3-3:

    * **Is it about materials at all?**  `refused` -- the values carrying a
      negation or a comparison marker -- are dropped before anything is scored.
      A twenty-row column of "more expensive than fibreglass" scored 1.00 as a
      material column under R2.2; here it scores nothing, because none of its
      values is a record of a material.  Dropping is not deleting: a column whose
      values are *mostly* refused was never read, and `scored_share` keeps it
      from becoming a material column on the handful that survive.
    * **How much of it can the dictionary read?**  `share` = `readable` over
      `scored`.  That is the number the verdict is made on, and it is the number
      the report prints.  Under R2.2 the verdict was made on `naming`, so a
      project whose spellings are merely more verbose failed a threshold while
      being perfectly readable -- 0.795 against 0.962 on the third pilot.
    * **Are the values about the material, or sentences that mention one?**  The
      \u22643-token limit, used as the tiebreaker its own comment always said it was:
      most of what the dictionary reads here has to be short enough that the
      material is what the value is *about*.  A frame-description column reads
      high and names short in almost none of its values, so it still fails.

    Both fractions are a majority -- `MATERIAL_COLUMN_SHARE` -- so no new number
    is introduced by any of this.
    """
    recorded = [str(value).strip() for value in values]
    non_empty = [value for value in recorded if value]
    refused = [value for value in non_empty if material_value_marker(value)]
    scored = [value for value in non_empty if not material_value_marker(value)]
    conflicting = [value for value in scored if material_value_conflict(value)]
    readable = [value for value in scored if material_read_from_value(value)]
    unread = [
        value for value in scored
        if not material_read_from_value(value) and not material_value_conflict(value)
    ]
    naming = [value for value in scored if value_names_material(value)]
    share = (len(readable) / len(scored)) if scored else 0.0
    # What survived the marker drop, as a fraction of everything recorded.
    scored_share = (len(scored) / len(non_empty)) if non_empty else 0.0
    # The tiebreaker: of what the dictionary read, how much is short enough to be
    # a material value rather than a sentence mentioning one.
    naming_share = (len(naming) / len(readable)) if readable else 0.0
    by_content = (
        len(naming) >= MATERIAL_COLUMN_MIN_NAMING
        and share >= MATERIAL_COLUMN_SHARE
        and naming_share >= MATERIAL_COLUMN_SHARE
        and scored_share >= MATERIAL_COLUMN_SHARE
    )
    reasons: list[str] = [MATERIAL_COLUMN_REASON_CONTENT] if by_content else []
    if by_content:
        reasons.append(MATERIAL_COLUMN_REASON_SHORT)
    return {
        "total": len(recorded),
        "non_empty": len(non_empty),
        "naming": len(naming),
        "unread": len(unread),
        "unread_values": sorted(set(unread)),
        # R3-1: a value naming two kinds is refused, and refused visibly.  It is
        # not "unread": somebody wrote it down and it says two things.
        "conflicting": len(conflicting),
        "conflicting_values": sorted(set(conflicting)),
        # R3-3: dropped before scoring, and named so the drop is auditable.
        "refused": len(refused),
        "refused_values": sorted(set(refused)),
        # R4-10: which marker refused which value.  A single count under a single
        # sentence could not say that two of these are denials and two name an
        # inflatable frame.
        "refused_by_marker": refused_by_marker(refused),
        "scored": len(scored),
        "readable": len(readable),
        "share": round(share, 3),
        "naming_share": round(naming_share, 3),
        "scored_share": round(scored_share, 3),
        "by_content": by_content,
        "material": bool(by_content),
        "reasons": reasons,
        # A column nobody could read at all is not the same as a column with a
        # couple of material words in it, and only the second one tells the
        # dictionary where to grow.  This is the flag the report is keyed on.
        "readable_but_below_threshold": bool(
            not by_content and (len(naming) >= MATERIAL_COLUMN_MIN_NAMING or len(readable) >= MATERIAL_COLUMN_MIN_NAMING)
        ),
        # R3-8: a column holding exactly one recorded value can never be a
        # material column, whatever that value says.  Silently, until now.
        #
        # R4-8 deleted the `and len(readable) == 1` this line used to carry,
        # which contradicted the sentence above it: a one-row column was
        # reported only when its single value happened to be one the dictionary
        # reads, so three of the four shapes -- unreadable, refused, conflicting
        # -- stayed as silent as before, and the acceptance fixture used the one
        # shape that worked.
        "single_recorded_value": len(non_empty) == 1,
    }


def material_from_tokens(value: object, allowed: object = None) -> tuple[str, str]:
    """Return the material a text names and the token that named it.

    Hardware on somebody else's frame is set aside first, so
    `Fibreglass (steel pegs)` reads fibreglass wherever this is called.
    """
    for token, material in materials_in_order(value):
        if allowed is not None and token not in allowed:
            continue
        return material, token
    return "", ""


def normalize_material(field_value: object = "", model_name: object = "") -> dict[str, Any]:
    """Normalise one row's material from its field and, failing that, its name.

    An empty field returns an empty value with `recorded: False`.  It never
    returns `other`: `other` is a finding and an empty field is the absence of
    one, and a filter that cannot tell them apart reports coverage as though it
    were evidence.
    """
    raw = str(field_value).strip()
    recorded = bool(raw)
    field_material, field_token = material_from_tokens(raw)
    is_other = any(token in MATERIAL_OTHER_TOKENS for token in normalized_tokens(raw))
    name_material, name_token = material_from_tokens(model_name, MATERIAL_NAME_TOKENS)
    result: dict[str, Any] = {
        "value": "", "source": "", "token": "", "raw": raw, "recorded": recorded,
        "normalized": False, "derived_from_name": False, "conflict": False,
        # Why this recorded value was not read, when it was not: `names-more-than-one`,
        # `negation`, `comparison`, or empty.
        "refused": "", "names": [],
    }
    marker = material_value_marker(raw) if recorded else ""
    if marker:
        # R3-3.  A denial and a comparison are statements *about* a material.
        # The model name may not rescue them either: a row whose field says "not
        # aluminium" is not a row nobody recorded anything for, and reading the
        # alloy out of its name would produce exactly the value the field denies.
        result["refused"] = marker
        return result
    conflict_kinds = material_value_conflict(raw) if recorded else []
    if conflict_kinds:
        # R3-1.  Leave it as recorded: the row lands in the bucket for values the
        # dictionary would not read, reported apart from the ones nobody could
        # read at all, and the buyer sees what the source actually wrote.
        result["refused"] = MATERIAL_CONFLICT_KIND
        result["names"] = conflict_kinds
        return result
    if field_material:
        result.update({
            "value": field_material, "source": MATERIAL_SOURCE_FIELD,
            "token": field_token, "normalized": True,
        })
        if name_material and name_material != field_material:
            # The spec wins -- somebody read it off the product -- but the
            # disagreement is reported rather than resolved in silence.
            result["conflict"] = True
            result["name_value"] = name_material
        return result
    if is_other:
        result.update({
            "value": MATERIAL_OTHER, "source": MATERIAL_SOURCE_FIELD,
            "token": "other", "normalized": True,
        })
    if name_material and (not recorded or result["value"] == MATERIAL_OTHER):
        # `other` and a blank field are both "nobody read a spec that says
        # aluminium"; the alloy in the product's own name is better evidence
        # than either, and it is marked as coming from the name.
        result.update({
            "value": name_material, "source": MATERIAL_SOURCE_NAME,
            "token": name_token, "normalized": True, "derived_from_name": True,
        })
    return result


def material_derived_note(value: str, token: str) -> str:
    """The visible marker a value read from a model name carries."""
    return f"{value} ({MATERIAL_DERIVED_MARKER}: {token})"


def value_filter_report(records: Iterable[Mapping[str, Any]], wanted: object) -> dict[str, Any]:
    """Say what a value filter matched and, louder, what it could not see.

    Three numbers, not two.  R2 counted a row as seen whenever its raw string was
    non-empty, without asking whether the dictionary had read anything out of it,
    so a row recording `Fiber Glass` matched no filter *and* was not among the
    rows with no record: invisible from both sides, and the coverage line said so
    about neither.  "Seen" now means a normalised value is present, and the rows
    whose recorded value nobody can read are counted and named separately, so the
    dictionary has somewhere to grow from.
    """
    total = matched = readable = missing = derived = 0
    unreadable_values: list[str] = []
    conflicting_values: list[str] = []
    refused_values: list[str] = []
    for record in records:
        total += 1
        raw = str(record.get("raw", "")).strip()
        normalized = bool(record.get("normalized")) or bool(record.get("derived_from_name"))
        refusal = str(record.get("refused", ""))
        if record.get("derived_from_name"):
            derived += 1
        if normalized:
            readable += 1
        elif refusal == MATERIAL_CONFLICT_KIND:
            # R3-1: recorded, legible, and saying two things.  A reader who is
            # told only "the dictionary could not read this" would go and add a
            # spelling; what this row needs is somebody to decide which material
            # the product has.
            conflicting_values.append(raw)
        elif refusal:
            # R3-3: a denial or a comparison. Not a record of a material at all.
            refused_values.append(raw)
        elif raw:
            unreadable_values.append(raw)
        else:
            missing += 1
        if wanted and str(record.get("value", "")) == str(wanted):
            matched += 1
    unreadable = len(unreadable_values)
    spellings = sorted(set(unreadable_values))
    conflicting = len(conflicting_values)
    conflict_spellings = sorted(set(conflicting_values))
    refused = len(refused_values)
    refused_spellings = sorted(set(refused_values))
    return {
        "value": str(wanted),
        "total": total,
        "matched": matched,
        # `recorded` and `unrecorded` keep their names and lose their old lie:
        # recorded is now what the dictionary could read, unrecorded is now only
        # the rows that record nothing at all.
        "recorded": readable,
        "readable": readable,
        "unreadable": unreadable,
        "unreadable_values": spellings,
        "conflicting": conflicting,
        "conflicting_values": conflict_spellings,
        "refused": refused,
        "refused_values": refused_spellings,
        "refused_by_marker": refused_by_marker(refused_values),
        "unrecorded": missing,
        "derived_from_name": derived,
        "sentence": (
            f"{matched} of {total} records {wanted}; "
            + (
                f"{conflicting} name more than one material and are left as recorded"
                + (f" ({', '.join(conflict_spellings)})" if conflict_spellings else "")
                + "; "
                if conflicting else ""
            )
            + "".join(
                clause + "; "
                for clause in refusal_clauses(refused_by_marker(refused_values))
            )
            + f"{unreadable} record something the dictionary cannot read"
            # Every spelling, not the first five.  This list is what a reader
            # takes to the dictionary, and a truncated list quietly asks them to
            # fix a subset. It is bounded in practice: a material column is one
            # where most values *are* read, so the unread set is the small half.
            + (f" ({', '.join(spellings)})" if spellings else "")
            + f"; {missing} have no record at all \u2014 show them separately?"
        ),
    }
