# Output language and operating modes

## Language policy

The canonical skill package—`SKILL.md`, references, templates, scripts, metadata, identifiers, and JSON keys—is English.

Use the language of the user's first substantive message for dialogue, reports, and buyer-facing project notes unless the user explicitly chooses another language. A greeting alone does not lock the language.

The managed technical folder `90 — Agent workspace` always remains English, including visible filenames, headings, table labels, stable IDs such as `D-001` and `CF-001`, document markers, evidence statuses, JSON keys, and CLI flags. Do not translate it. Localize buyer-facing filenames and prose naturally and keep the exact filename form `NN — <localized name>.md` (two digits, space, em dash U+2014, space) plus the hidden `research-purchase:id=...` marker.

Record one BCP-47-style user-language tag in the technical state note. The manifest declares each document's audience. Agent notes stay in the English workspace; user notes are created only when their phase begins, at project root and immediately in the recorded language. A user note keeps its stable hidden `id` and may use phase-specific projection markers, but its visible prose never exposes internal decision IDs, boundary IDs, modifier codes, scenario keys, or machine evidence statuses. English remains available in the technical workspace; it is not duplicated into the readable layer.

## Research depth: ask, recommend, let the user choose

Never infer depth from price alone; consequences and decision sensitivity matter more.

- `quick` — a lower-stakes replacement kettle: map the market briefly, compare representative options, and verify decisive facts.
- `standard` — a tent used for several family trips: systematic discovery, verified specifications, explicit criteria, robust scoring, and finalists.
- `full` — a motorcycle or safety-critical long-term purchase: broad coverage, multiple routes when available, detailed uncertainty/sensitivity work, and ownership analysis.

Ask: “How much detail do you want: quick, standard, or full? I recommend **X** because …” A later `D-###` may change the depth.

Before asking for the choice, show the proposed numerical work budget for each depth: planned enumeration surfaces, planned brands to triage, interview question groups, and whether E2.1 will run for triaged relevant brands. These counts describe cost and intended coverage, not market completeness. Record all three options and the selected row in the decision contract.

Research depth controls the work. The artifact profile controls documentation and uses the same three labels for convenience. They are separate decisions: default them to the same label, but allow `full` research in chat only or a compact artifact profile when the user prefers it.

## Agent mode: explain with short examples

- `true-independent` — two genuinely isolated agents receive the same versioned brief and search separately. Example: one enumerates manufacturer catalogs while the other starts from retailers, tests, forums, and the used market. Best coverage when the platform supports isolated subagents.
- `sequential-rederivation` — one model performs route A, hides that candidate list, then rebuilds route B from the original brief and independent channels before reconciliation. Useful in an ordinary chat without isolated subagents; do not call it fully independent.
- `single-pass` — one coordinated research pass with no claim of independence. Example: a quick thermos comparison where a second pass would cost more than it is likely to change. Never create route-B or joint-agent artifacts in this mode.

Route ownership is separate from the internal mode. Under `true-independent`, route B may be an isolated agent in the same platform, another AI system (`cross-system-ai`), or a human researcher. Cross-system ownership is stronger isolation, but it still uses the same versioned brief and handoff contract; never merge incomparable scores. Make this choice an explicit first-gate row and pass `validate_project.py --gate intake-review` before discovery.

Recommend the strongest available mode proportional to the decision. State the limitation if the platform cannot provide genuine isolation.

## Approval cadence

- `interactive` — pause at every meaningful choice; appropriate when criteria are evolving or the user wants to co-research.
- `milestone` — work through an approved phase and pause at its gate; appropriate when scope and criteria are stable.

In `quick`, bundle decisions into three gates: scope/criteria/files; candidate set and narrowing; recommendation and final choice. In `standard`/`full`, preserve the additional inventory, scoring-model, finalist, and recommendation gates. Cadence only changes how optional questions are bundled; payment always remains separately authorized.
