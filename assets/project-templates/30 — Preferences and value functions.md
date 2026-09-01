<!-- research-purchase:id=preferences -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — preferences and value functions

## Linked decisions

- Criteria decision IDs:
- Weighting decision ID:
- `weight_matrix_id` / version:
- `criteria_value_function_version`:
- Resolved conflict IDs:

| Group | Criterion | Type | Uncertainty class: required / important | Weight | Unit | Direction | Worst | Acceptable | Good | Best | Unknown handling |
|---|---|---|---|---:|---|---|---|---|---|---|---|

<!-- research-purchase:section=value-functions -->
## Approved value functions

Name the criterion with its constraint ID (`H-001 - what the buyer called it`), so the break point below and the blocker level on the criterion scale are read as one number and not two.

| Criterion | Direction | Worst | Acceptable | Good | Best | Shape | Break point | Decision |
|---|---|---:|---:|---:|---:|---|---|---|

Shape is one of `threshold-with-saturation`, `linear`, `stepped`, `window`, and it is a fact about this buyer, not about the characteristic. Ask by showing two curves in words for this very product -- "I need it to be enough" against "more is always better" -- and ask which is closer; ask only where the answer changes the order. Break point is required for every shape except `linear`, and where the buyer named a blocker level for the criterion it is that level, copied, never asked again.

- Criterion-classification decision ID:
- Uncertainty mode and penalties:

## Weighting and PAPRIKA

<!-- research-purchase:section=weighting-result -->
| Criteria version | Weight matrix ID | Method | Decision | Status |
|---|---|---|---|---|

- Weight method: AHP / swing / BWM / full PAPRIKA
- Number of comparisons:
- AHP CR and reciprocal adjustments:
- High-CR choice: revise / accepted-by-user
- Accepted CR decision ID, threshold, and reason:
- Raw weight total and normalization warning:
- PAPRIKA mode and feasible comparison pairs:
- Contradictions for user discussion:

## Verbal-priority check

| Top-3 calculated weight | Weight | User's verbatim priority statement | Match / tension | User response |
|---|---:|---|---|---|

- Response: confirm / revise comparisons / keep as sensitivity scenario
- Decision ID:

## Sensitivity scenarios

Every alternative vector has a `scenario_id` and a separate score column or section. Never merge different matrix IDs into one base ranking.

- [ ] Criteria checkpoint complete
- [ ] Feature checkpoint complete
- [ ] Value functions approved
- [ ] Weights approved
- [ ] Materiality threshold approved (default 0.3/10)
- Scoring-model decision ID:
