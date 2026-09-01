<!-- research-purchase:id=state -->
<!-- research-purchase:audience=agent -->
<!-- research-purchase:schema={{SCHEMA_VERSION}} -->
<!-- research-purchase:profile={{ARTIFACT_PROFILE}} -->
<!-- research-purchase:agent-mode={{AGENT_MODE}} -->
<!-- research-purchase:user-language={{USER_LANGUAGE}} -->
<!-- research-purchase:dispatch-contract-required=1 -->
# {{PROJECT_NAME}} — state and next action

- Product category: {{PRODUCT_CATEGORY}}
- Created: {{CREATED_DATE}}
- Artifact profile: {{ARTIFACT_PROFILE}}
- Current phase:
- Current conclusion:
- What the user needs to decide now:
- Coverage gate: open / closed / automatically reopened by new eligible candidate

In `quick`, `sync_agent_brief.py` inserts the compact verified dispatch contract
at the anchor below. In `standard` and `full`, the contract lives only in the
agent brief.

<!-- research-purchase:dispatch-contract-anchor -->

<!-- research-purchase:section=next-action -->
## Next action

- User:
- Coordinator:
- Agent/pass A:
- Agent/pass B, if active:

<!-- research-purchase:section=active-decisions -->
## Active decisions

| ID | Decision | Consequence |
|---|---|---|

## Pending decisions and conflicts

- None recorded.

## Open hypotheses

| ID | Agent proposal | Evidence | Decision impact | Confirm / revise / reject by phase |
|---|---|---|---|---|

Hypotheses are provisional. User confirmation creates a linked `D-###`; do not rename an `H-###` into a decision.

## Artifact status

| Artifact ID | Status | Last material change |
|---|---|---|

<!-- research-purchase:section=write-checkpoints -->
## Gate and storage checkpoints

Do not hand-author a closure. Use `close_phase.py`; ordinary project validation recomputes every prerequisite of every closed phase. A closed row requires current storage, an ISO gate date, and the digest written by the helper.

| Stage | Status: open / closed / not-reached | Storage: current / pending / not-applicable | Required gate | Gate passed | Artifact digest |
|---|---|---|---|---|---|
| E0 intake | open | pending | intake-review | | none |
| E1 brand enumeration | not-reached | pending | brand-enumeration | | none |
| E2 model census and inventory | not-reached | pending | inventory-freeze | | none |
| E3 criteria and category facts | not-reached | pending | category-profile-review | | none |
| E4 scoring and base ranking | not-reached | pending | process-review | | none |
| E5 iterative narrowing | not-reached | pending | narrowing-review | | none |
| E6 finalist research | not-reached | pending | finalist-research | | none |
| E7 decision | not-reached | pending | decision-review | | none |
| E8 learning | not-reached | pending | learning-review | | none |

<!-- research-purchase:section=artifact-baselines -->
## Initial technical-artifact baselines

These hashes are written by `init_project.py`. They distinguish real phase work from an untouched technical scaffold.

| Document ID | Initial digest |
|---|---|

<!-- research-purchase:section=phase-artifact-history -->
## Phase artifact history

Written by `close_phase.py`. A reused phase-owned document must change before its next phase can close.

| Phase | Document ID | Digest |
|---|---|---|

<!-- research-purchase:section=phase-section-seals -->
## Phase section seals

Written by `close_phase.py`. Some sections keep growing after the phase that produced them closes, so a whole-section digest would break on the next legitimate append. The seal covers the entries that existed at closure; later entries are ignored, and a rewrite of anything already recorded is not.

| Phase | Document ID | Section | Entries | Digest |
|---|---|---|---|---|

<!-- research-purchase:section=phase-reopen-log -->
## Phase reopen log

Written by `reopen_phase.py`. Reopening a closed phase is a recorded act with a user decision behind it, not a silent edit of the checkpoint table. Seals that a reopen retires are copied here rather than deleted, so a reseal can be compared with what it replaced.

| Phase | Reopened | Decision ID | Document | Section | Entries | Digest | Reason |
|---|---|---|---|---|---|---:|---|

<!-- research-purchase:section=route-handoff -->
## Compact route handoff (`quick` only)

In `quick`, use this table when the selected agent mode has more than one route. In wider profiles, use the agent brief instead.

| Brief version | Route / owner | Completed lanes | Sources and dates | Candidate/model IDs | Facts and statuses | Open gaps | Last stable gate | Next bounded action |
|---|---|---|---|---|---|---|---|---|
