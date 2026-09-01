<!-- research-purchase:id=agent-brief -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — agent brief

- `brief_id` / version:
- Agent mode:
- Route:
- `lane_id`: catalog / retail / experience / adjacent
- `weight_matrix_id` (only for same-scale scoring):
- `criteria_value_function_version`:
- Product and market scope:
- Exact unit of comparison:
- Confirmed hard constraints:
- Soft thresholds and preferences:
- Research depth and stopping rule:
- Census question: enumerate every visible model in the broad class; apply no hard constraint, budget, material, construction, or preference filter.
- Classification question: only after census, assign constraint verdicts to every census row.
- Target narrowed-list size: not chosen until the discovery inventory is shown
- Target final-list size: not chosen until scores and profiles are shown

## Evidence rules

- Do not replace unknown facts with assumptions or neighboring-model specifications.
- Preserve exact model, generation, SKU, market, source surface, and date.
- Verify facts in official text, PDFs, diagrams, or labeled images first.
- After primary, independent, and one genuinely new targeted pass, escalate the unresolved fact.

## Required output

- `new_skus` and exact versions;
- `evidence_status` and `eligibility_unknowns`;
- `conflict_ids` (`CF-###`) and `coverage_gaps`;
- channels checked and access limits;
- candidates and exact SKU/version;
- inclusion/exclusion reason;
- unknown or conflicting facts;
- differentiating features;
- remaining coverage gaps.

Without the common scoring IDs, return a facts-only handoff or label an explicitly separate scale. Coordinator is a role and may be one of the research agents.

Never combine census and classification in one search instruction. A census query records `Constraint IDs applied = none`; hard constraints belong only to the later classification pass.

<!-- research-purchase:section=route-handoff -->
## Recoverable route handoff

| Brief version | Route / owner | Completed lanes | Sources and dates | Candidate/model IDs | Facts and statuses | Open gaps | Last stable gate | Next bounded action |
|---|---|---|---|---|---|---|---|---|

Another agent or AI system must be able to continue from this row plus linked canonical notes without receiving hidden chat context.
