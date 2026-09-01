<!-- research-purchase:id=decision-log -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — user decision log

Append-only: add a new entry when a decision changes; never rewrite history.

<!-- research-purchase:section=decision-log -->
## Decision log

### D-001 — Project setup

- Date / phase: {{CREATED_DATE}} / setup
- Question:
- Options discussed:
<!-- research-purchase:field=user-words -->
- User's words, only if actually stated:
- Normalized decision:
- Reason and evidence:
- Consequences:
- Coverage impact: none / reopen
- Coverage-impact reason:
- Status: active
- Links / supersedes:

<!-- research-purchase:section=user-source-items -->
## Confirmed source items

Split source material into atomic items and preserve the wording. Authority describes who supplied the criterion, not who owns the document. A quotation from an agent-assisted document is `user-approved-document`; an agent suggestion remains `agent-proposed`. One source item may map to only one hard constraint.

| Source item ID | Wording / exact approved-document item | Authority: user-stated / user-approved-document / agent-proposed | Source decision ID | Status: confirmed |
|---|---|---|---|---|

<!-- research-purchase:section=criterion-source-strengths -->
## Criterion strengths found in source material

Record every material occurrence, including repeated occurrences in the same document. Different active strengths for one criterion require a `CF-###` resolution before the criterion can be hard.

| Criterion ID | Source item ID | Strength: hard / soft / bonus / not-considered | Source location | Status: active / superseded |
|---|---|---|---|---|

<!-- research-purchase:section=conflict-log -->
## Conflict log

Use type `criterion-strength` when one criterion appears at different strengths. Resolution requires a new `D-###` and status `resolved`.

| ID | Type | Active decision / fact | New request or evidence | Decision impact | Resolution ID | Status |
|---|---|---|---|---|---|---|

## Pending decisions

| Question | Options | Agent recommendation | Required before |
|---|---|---|---|

<!-- research-purchase:section=narrowing-rounds -->
## Narrowing rounds

This is the canonical structured history behind the localized round views. Never rewrite an earlier row.

| Round | Impact kind | Reopened phases | Criteria version before | Criteria version after | Weight version before | Weight version after | Approval ID | Retained/restored/reserve | Profiles represented | Lost profiles | Loss decision ID | Broader reopen reason | Round digest |
|---:|---|---|---:|---:|---:|---:|---|---|---|---|---|---|---|
