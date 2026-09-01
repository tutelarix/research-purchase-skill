"""Validation and normalization for sanctioned route reports (schema 3)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from _coverage_rules import _constraint_evidence
    from _semantic_contract import (
        BRAND_STATUSES, CATALOGUE_ACCESS, CATALOGUE_SURFACE_TYPES, CATEGORY_FITS,
        CENSUS_BANDS, MODEL_STATUSES, is_reserved_catalogue_id, model_identity,
        parse_surface_claim,
    )
except ModuleNotFoundError:
    from ._coverage_rules import _constraint_evidence
    from ._semantic_contract import (
        BRAND_STATUSES, CATALOGUE_ACCESS, CATALOGUE_SURFACE_TYPES, CATEGORY_FITS,
        CENSUS_BANDS, MODEL_STATUSES, is_reserved_catalogue_id, model_identity,
        parse_surface_claim,
    )


REQUIRED = {
    "schema_version", "route_id", "brief_id", "lane_ids", "census_filters",
    "filter_declaration", "surfaces", "brands", "models", "mentioned_models",
    "metrics", "gaps", "conflicts", "unnamed_volume_declaration", "unnamed_segments",
}
ALLOWED_FILTERS = {"product-category", "sleeper-count", "capacity", "season"}
LANES = {"catalog", "retail", "experience", "adjacent"}
SCHEMA_VERSION = 3

# A mention is a name that went past in a source the route read.  The route
# records that it went past and nothing else: the four claim fields a model row
# carries are refused by name here, because a channel built for leads is the
# easiest place to smuggle in an unevidenced finding.
MENTION_REQUIRED = {"brand", "model_text", "source", "context", "checked"}
MENTION_CLAIM_FIELDS = {
    "status", "census_band", "category_fit", "category_fit_reason",
    "hard_results", "boundary_evidence", "catalogue_id",
}
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
BRIEF_ID_RE = re.compile(r"[A-Z][A-Z0-9-]{2,}")


def identity(brand: str, model: str, generation: str = "") -> str:
    return model_identity(brand, model, generation)


def validate_route_payload(payload: object) -> dict[str, Any]:
    issues: list[str] = []
    if not isinstance(payload, dict):
        return {"valid": False, "issues": ["route-report-not-object"], "details": {}}
    if set(payload) != REQUIRED:
        issues.append("route-report-fields-invalid")
    if payload.get("schema_version") != SCHEMA_VERSION:
        # A schema-2 report is not hand-edited into shape: `normalize_route_report.py`
        # writes a copy with the empty `mentioned_models` array an absent one means.
        issues.append("route-report-schema-invalid")
    if not re.fullmatch(r"[A-Z0-9-]+", str(payload.get("route_id", ""))):
        issues.append("route-report-route-id-invalid")
    if not BRIEF_ID_RE.fullmatch(str(payload.get("brief_id", ""))):
        issues.append("route-report-brief-id-invalid")
    lane_ids = payload.get("lane_ids")
    if not isinstance(lane_ids, list) or not lane_ids or not set(map(str, lane_ids)) <= LANES:
        issues.append("route-report-lanes-invalid")
    filters = payload.get("census_filters")
    if not isinstance(filters, list):
        issues.append("route-report-census-filter-invalid")
        filters = []

    surfaces = payload.get("surfaces")
    surface_ids: set[str] = set()
    if not isinstance(surfaces, list):
        issues.append("route-report-surfaces-invalid")
        surfaces = []
    for item in surfaces:
        if not isinstance(item, dict):
            issues.append("route-report-surface-invalid")
            continue
        catalogue_id = str(item.get("catalogue_id", ""))
        required = {
            "catalogue_id", "brand", "market", "surface_type", "source", "date",
            "access", "claim", "access_reason", "alternative_scope",
        }
        if set(item) != required or not catalogue_id or catalogue_id in surface_ids:
            issues.append("route-report-surface-invalid")
        if is_reserved_catalogue_id(catalogue_id):
            # `MEN-` is the lead namespace and no declared surface may occupy it:
            # a surface called `MEN-A` would silently reclassify every model
            # enumerated on it as a lead, dropping it out of `models_ours` and
            # out of every per-catalogue count.
            issues.append("route-report-surface-catalogue-id-reserved")
        if parse_surface_claim(item.get("claim")) is None:
            issues.append("route-report-surface-claim-invalid")
        if item.get("access") not in CATALOGUE_ACCESS:
            issues.append("route-report-surface-access-invalid")
        if item.get("surface_type") not in CATALOGUE_SURFACE_TYPES:
            issues.append("route-report-surface-type-invalid")
        surface_ids.add(catalogue_id)

    filter_declaration = payload.get("filter_declaration")
    if filter_declaration not in {"none-applied", "recorded-with-evidence"}:
        issues.append("route-report-filter-declaration-invalid")
    elif (filter_declaration == "none-applied") != (len(filters) == 0):
        issues.append("route-report-filter-declaration-invalid")
    for item in filters:
        if not isinstance(item, dict) or item.get("facet") not in ALLOWED_FILTERS:
            issues.append("route-report-census-filter-invalid")
        if (
            not isinstance(item, dict)
            or set(item) != {"facet", "visible_on", "source_id"}
            or item.get("facet") not in ALLOWED_FILTERS
            or item.get("visible_on") not in {"listing-tile", "catalogue-facet"}
            or item.get("source_id") not in surface_ids
        ):
            issues.append("route-report-census-filter-evidence-invalid")

    models = payload.get("models")
    seen_models: set[str] = set()
    if not isinstance(models, list):
        issues.append("route-report-models-invalid")
        models = []
    for item in models:
        if not isinstance(item, dict):
            issues.append("route-report-model-invalid")
            continue
        legacy_required = {
            "brand", "model", "generation", "catalogue_id", "category_fit", "status",
            "census_band", "hard_results", "boundary_evidence", "source", "checked", "note",
        }
        required = legacy_required | {"category_fit_reason"}
        key = identity(str(item.get("brand", "")), str(item.get("model", "")), str(item.get("generation", "")))
        category_fit = str(item.get("category_fit", ""))
        if frozenset(item) not in {frozenset(legacy_required), frozenset(required)} or not key or key in seen_models or item.get("catalogue_id") not in surface_ids:
            issues.append("route-report-model-invalid")
        if category_fit not in CATEGORY_FITS:
            issues.append("route-report-category-fit-invalid")
        if category_fit in {"outside", "boundary-unclear"} and not str(item.get("category_fit_reason", "")).strip():
            issues.append("route-report-category-fit-reason-missing")
        if _constraint_evidence(str(item.get("boundary_evidence", ""))) is None:
            issues.append("route-report-boundary-evidence-invalid")
        if item.get("census_band") not in CENSUS_BANDS:
            issues.append("route-report-census-band-invalid")
        if item.get("status") not in MODEL_STATUSES:
            issues.append("route-report-model-status-invalid")
        seen_models.add(key)
    mentions = payload.get("mentioned_models")
    if not isinstance(mentions, list):
        issues.append("route-report-mentioned-models-invalid")
        mentions = []
    for item in mentions:
        if not isinstance(item, dict):
            issues.append("route-report-mention-invalid")
            continue
        claimed = sorted(set(item) & MENTION_CLAIM_FIELDS)
        if claimed:
            # Named rather than folded into the shape error: a route that ships a
            # status, a band or a category fit through the mention channel is
            # making a claim, and the refusal has to say so.
            issues.append("route-report-mention-carries-a-claim")
        if set(item) != MENTION_REQUIRED:
            issues.append("route-report-mention-invalid")
        if not str(item.get("brand", "")).strip() or not str(item.get("model_text", "")).strip():
            issues.append("route-report-mention-name-missing")
        if not str(item.get("source", "")).strip() or not str(item.get("context", "")).strip():
            issues.append("route-report-mention-evidence-missing")
        if not DATE_RE.fullmatch(str(item.get("checked", "")).strip()):
            issues.append("route-report-mention-date-invalid")

    metrics = payload.get("metrics")
    if not isinstance(metrics, dict) or set(metrics) != {
        "surfaces", "pages_partitions", "unique_models", "duplicates", "elapsed_minutes",
        "token_usage", "stop_reason",
    }:
        issues.append("route-report-metrics-invalid")
    elif metrics.get("unique_models") != len(models):
        issues.append("route-report-metric-model-count-mismatch")
    for name in ("brands", "gaps", "conflicts"):
        if not isinstance(payload.get(name), list):
            issues.append(f"route-report-{name}-invalid")
    for item in payload.get("brands", []) if isinstance(payload.get("brands"), list) else []:
        if (
            not isinstance(item, dict)
            or set(item) != {"brand", "status", "source_ids"}
            or not item.get("brand")
            or not isinstance(item.get("source_ids"), list)
            or not set(map(str, item.get("source_ids", []))) <= surface_ids
        ):
            issues.append("route-report-brand-invalid")
        if isinstance(item, dict) and item.get("status") not in BRAND_STATUSES:
            issues.append("route-report-brand-status-invalid")
    for item in payload.get("gaps", []) if isinstance(payload.get("gaps"), list) else []:
        if not isinstance(item, dict) or set(item) != {"gap_id", "scope", "reason", "basis_id"}:
            issues.append("route-report-gap-invalid")
    for item in payload.get("conflicts", []) if isinstance(payload.get("conflicts"), list) else []:
        if not isinstance(item, dict) or set(item) != {"conflict_id", "identity", "field", "values"}:
            issues.append("route-report-conflict-invalid")
    segments = payload.get("unnamed_segments")
    declaration = payload.get("unnamed_volume_declaration")
    if not isinstance(segments, list):
        issues.append("route-report-unnamed-segments-invalid")
        segments = []
    if declaration not in {"none-found", "recorded"} or (
        declaration == "none-found" and segments
    ) or (declaration == "recorded" and not segments):
        issues.append("route-report-unnamed-volume-declaration-invalid")
    segment_ids: set[str] = set()
    for item in segments:
        if (
            not isinstance(item, dict)
            or set(item) != {"segment_id", "market", "estimated_size", "reason", "basis_id"}
            or not re.fullmatch(r"SEG-[A-Z0-9-]+", str(item.get("segment_id", "")))
            or str(item.get("segment_id", "")) in segment_ids
            or not str(item.get("market", "")).strip()
            or not re.fullmatch(r"\d+(?:\s*[-–]\s*\d+)?", str(item.get("estimated_size", "")))
            or not str(item.get("reason", "")).strip()
            or not re.fullmatch(r"[DH]-\d{3,}", str(item.get("basis_id", "")))
        ):
            issues.append("route-report-unnamed-segment-invalid")
        segment_ids.add(str(item.get("segment_id", "")))
    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "surface_count": len(surfaces), "model_count": len(models),
            "mentioned_model_count": len(mentions),
        },
    }


def validate_route_set_binding(
    payloads: list[dict[str, Any]], binding: dict[str, Any]
) -> dict[str, Any]:
    """Bind a merge set to one approved brief and distinct minimum routes."""
    issues: list[str] = []
    expected_brief_id = str(binding.get("brief_id", ""))
    required = [
        set(map(str, lanes))
        for lanes in binding.get("required_route_lanes", [])
        if isinstance(lanes, list)
    ]
    route_ids = [str(payload.get("route_id", "")) for payload in payloads]
    brief_ids = [str(payload.get("brief_id", "")) for payload in payloads]
    refused_indexes: set[int] = set()

    if not expected_brief_id or not BRIEF_ID_RE.fullmatch(expected_brief_id):
        issues.append("route-report-expected-brief-id-invalid")
    if len(set(brief_ids)) > 1:
        issues.append("route-report-brief-id-mixed")
    for index, brief_id in enumerate(brief_ids):
        if brief_id != expected_brief_id:
            issues.append("route-report-brief-id-mismatch")
            refused_indexes.add(index)
    seen_route_ids: dict[str, int] = {}
    for index, route_id in enumerate(route_ids):
        if route_id in seen_route_ids:
            if binding.get("migration") == "verified-contract":
                issues.append("route-report-route-id-duplicate")
                refused_indexes.add(index)
        else:
            seen_route_ids[route_id] = index

    route_lanes = [set(map(str, payload.get("lane_ids", []))) for payload in payloads]
    route_to_requirement: dict[int, int] = {}

    def assign(requirement_index: int, visited: set[int]) -> bool:
        for route_index, lanes in enumerate(route_lanes):
            if route_index in visited or not required[requirement_index] <= lanes:
                continue
            visited.add(route_index)
            previous = route_to_requirement.get(route_index)
            if previous is None or assign(previous, visited):
                route_to_requirement[route_index] = requirement_index
                return True
        return False

    satisfied = sum(assign(index, set()) for index in range(len(required)))
    if satisfied != len(required):
        issues.append("route-report-route-obligations-unmet")

    return {
        "valid": not issues,
        "issues": sorted(set(issues)),
        "details": {
            "expected_brief_id": expected_brief_id,
            "brief_ids_seen": sorted(set(brief_ids)),
            "route_reports_seen": len(payloads),
            "route_reports_refused": len(refused_indexes),
            "required_routes": len(required),
            "required_routes_satisfied": satisfied,
            "required_route_lanes": [sorted(lanes) for lanes in required],
            "supplemental_routes_allowed": True,
            "migration": binding.get("migration", ""),
            "legacy_duplicate_route_ids": (
                sorted({route_id for route_id in route_ids if route_ids.count(route_id) > 1})
                if binding.get("migration") == "legacy-populated"
                else []
            ),
        },
    }


def load_route_report(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    payload = json.loads(raw)
    report = validate_route_payload(payload)
    if not report["valid"]:
        raise ValueError(",".join(report["issues"]))
    return payload, hashlib.sha256(raw).hexdigest()
