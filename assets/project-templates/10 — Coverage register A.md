<!-- research-purchase:id=coverage-a -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — coverage register A

Assigned `lane_id` values: catalog / retail / experience / adjacent. Multi-pass route A records its assigned lanes.

In `single-pass`, this is the only coverage register. Record every channel here, including retailers, catalog sorts, tests, forums, and the used market; finish with an adjacent-model check and one gap search.

Manufacturer enumeration surfaces and each brand's canonical triage status live in `12 — Canonical inventory`. Link surface IDs and brand rows from this route; do not maintain a second brand-status table here.

| Lane | Channel/type | Access | URL | Market | Date | Scope/filters/queries | Reviewed | Found | Gap |
|---|---|---|---|---|---|---|---:|---:|---|

<!-- research-purchase:section=census-search-log -->
## Census and classification passes

| Pass: census / classification | Lane | Query family | Surface | Query/partition | Constraint IDs applied | Rows found |
|---|---|---|---|---|---|---:|

Across all routes cover `category-synonyms`, `use-scenarios`, `buyer-circumstances`, `feature-terms`, `brands-families`, and `market-retail`. Concrete queries should differ between independent routes. For every `census` row, `Constraint IDs applied` is `none`. Classification is a later pass over recorded census rows.

This field is an audit declaration, not proof that the route did not pre-filter. Objective coverage comes from recorded model rows, catalogue claims, pagination/cross-check evidence, and candidate provenance.

<!-- research-purchase:section=execution-metrics -->
## Route execution metrics

| Route | Surfaces | Pages/partitions | Unique models | Duplicates | Elapsed minutes | Token usage | Stop reason |
|---|---:|---:|---:|---:|---:|---|---|

Use `not-available` when the platform does not expose token usage; never estimate it.

## Candidates

| Model | Version/SKU | Family/generation | Discovery lane | Discovery source | Status | Reason |
|---|---|---|---|---|---|---|

## Unresolved coverage gaps

- None recorded.
