# Proportional project artifacts

## Approval and location

The user chooses the exact project folder. Do not hard-code an Obsidian vault or create a parent “purchases” project. Chat-only work is valid and a missing folder never blocks intake.

Before the first write and before any later material package, say in plain language which files will be created or changed and ask for one general approval. Routine writes inside an already approved package do not need one-by-one confirmation.

## Profiles

Artifact profiles control documentation, not research depth or factual honesty. They use the same labels as research depth for convenience but remain a separate user choice. Schema-3/4 projects place every managed technical note below `90 — Agent workspace` and buyer-facing views at project root. Fresh projects use schema 4; schema 3 remains readable for older fixtures and explicit migrations.

- `quick`: 7 core notes—state, decision contract, decision log, inventory, facts, robustness/shortlist, purchase plan.
- `standard`: up to 14 notes—quick plus brief, coverage routes, prices, features, preferences, and finalists.
- `full`: up to 19 notes—standard plus issue ledger, route assessments, joint conclusion, and post-purchase learning.

The user layer can add six views in `quick`, seven in `standard`, and eight in `full`, but these are created only when their phase begins. They are maximum project counts, not initialization counts or research-quality targets.

Multi-pass-only artifacts are omitted in `single-pass`; never create an empty/fake route B. Add a normally absent note only when its function becomes active and record the profile change as a user decision when material.

Use:

```text
python3 scripts/init_project.py --path <approved-folder> --name <name> \
  --category <category> --user-language <BCP-47 tag> \
  --profile quick|standard|full \
  --agent-mode true-independent|sequential-rederivation|single-pass
```

Always pass `--user-language`, `--profile`, and `--agent-mode`; the script intentionally has no behavioral defaults. It embeds all three choices as hidden markers in the technical state note so validation cannot silently use a different language or profile.

Use `--merge` to add missing notes after an approved profile or agent-mode change. The merge updates only the two hidden markers in the existing state note and preserves its visible content. It aborts before writing if the state note or either marker is ambiguous.

The script writes only the canonical English technical scaffold below `90 — Agent workspace` and reports deferred buyer-view IDs. When a phase begins, materialize the view with `new_user_note.py --project <folder> --document <id> --filename 'NN — <localized name>.md'`, then write localized prose before closure. The technical records remain canonical; user views are readable projections, not a second factual database.

## Stable identity under localization

Every managed technical note must:

- use exactly `NN — <English name>.md`: two digits, space, em dash U+2014, space;
- contain one hidden `<!-- research-purchase:id=... -->` marker;
- preserve required hidden section markers in the state and decision-log notes.

Visible technical filenames, headings, prose, table labels, stable IDs, evidence statuses, `D-###`/`CF-###`, JSON keys, and script flags remain English. The template `manifest.json` is the canonical ID/profile/path map.

The validator also accepts a legacy root layout for reading and structural comparison: managed notes may remain at project root when their unique hidden IDs are intact. New scaffolds use the nested workspace. Do not silently relocate a live project; relocation is a separate approved, byte-preserving operation.

The manifest declares exactly one audience and the canonical view sources for every document. `agent` notes belong in `90 — Agent workspace`; `user` notes belong at project root and keep only their stable top-level `research-purchase:id` marker. IDs remain unique across both layers. Do not place internal IDs (`WM-###`, `H-###`, `D-###`, `U-###`, `CF-###`, `B-###`, `M-###`, `CAT-###`, `R-##`, `S-##`), scenario keys, modifier codes, or machine evidence statuses in visible user prose, including fenced blocks. Phase-specific hidden projection markers may carry stable keys solely so the validator can compare a readable view with canonical evidence.

## Hidden user-view dictionaries

Hidden markers are an audit bridge, never visible buyer prose.

- A narrowing round records one or more `viewing-action` and `user-observation` markers plus exactly one `observation-treatment`. Allowed treatments are `narrative-only`, `criterion-candidate`, and `scoring-criterion`.
- A field's shape lives in the decision contract (`category-fact-parts`, `category-fact-vocabulary`) and its recorded parts in the facts note (`category-fact-part-values`, `category-fact-conversions`). All four are optional: a project with only plain values validates unchanged.
- A phase may take ownership of a section that did not exist when earlier projects closed that phase. Such a section is listed in `OPTIONAL_PHASE_SECTIONS`, and when it is absent it contributes nothing to the phase's document projection. Without that rule, adding a marker to a phase's ownership silently rewrites the sealed digest of every document already closed under it and retires the tamper evidence for every one of those projects. A section that is present is sealed like any other, so removing it afterwards still shows.
- **Every generated page is linked both ways, stamped, and rebuilt with its data.** The note that owns a page names it as `[[<page>.html]]` — **written by the builder itself**, once, idempotently, because that is the half the plan records as done by hand and not always — and the page carries `research-purchase:view-back-link=<note>` and a visible link back. Validation names a page no note points at as an issue and a page pointing at no note as a finding.
- **A page says when it was built and from what.** The payload carries `built_at` — a time, not a date — and `source_digest`, a hash of the canonical notes it was projected from. Validation recomputes that digest and refuses a page whose data has moved on (`generated-view-stale`). A digest rather than a modification time, and the third pilot is why: on its run folder **all eleven** derived pages predate the last write to the canonical layer they project — the page named *current* by 47 minutes against the layer it shows, the oldest by 87 hours — and an mtime could not tell an unsynced file from a page nobody rebuilt. A sync is excluded, because a sync makes a file newer; the browser cache is excluded only as an explanation of the *file times*, never of what the buyer saw, and a page can be stale on disk and served from cache at once. The argument that needs no clock: the same working table sits in that folder twice, rebuilt under a new name with the old copy left beside it and nothing saying which is current. **A data change rebuilds every derived page, not the one the agent remembers**, and there is a command for it: `python3 scripts/build_category_table.py --project <folder> --rebuild-all` regenerates every page this package produced, each under the name it already has, and names the pages it cannot rebuild because a person wrote them by hand. A page with no digest is older than the rule, or was hand-made; it is named as `generated-view-unstamped` rather than refused. A page linking back to no note is named as `generated-view-without-a-link-back`. Both are warnings a reader sees, not fields nobody reads.
- **Column filters hold more than one value.** Every categorical filter is a checkbox list with a per-value count taken within the current slice, plus select-all and clear-all over that slice. A buyer with `in UA` and `in UA, in stock` in one column must be able to hold both.
- **A buyer-facing page is not shipped in a language the buyer did not ask for.** `build_category_table.py` reads `research-purchase:user-language` from the state note. When it is anything but English it looks for `table-labels-<lang>.json` beside the technical notes and uses it without being told to; when there is none it refuses to build. `--labels <path>` still wins, and `--allow-untranslated` overrides the refusal and says so on stderr — every acceptance module in this package takes that flag, because those runs measure what the table does with data and not what it says. A key the project's file does not carry falls back to English and is named on stderr, which is the same fault one word at a time. The rule that "the first table is in the buyer's language" existed before this and was obeyed on the second attempt, after the buyer asked twice.

- **The values filter opens where the buyer can see it.** The per-column value panel is rendered into `#vfhost`, which sits outside `.wrap` and is `position:fixed`, placed from its button's own rectangle — below the button when there is room and above it when there is not, with its height capped by whichever gap it went into. Inside the header cell it was clipped by two ancestors at once — `thead th{overflow:hidden}` and `.tblbox{overflow:auto}` — and the buyer reported a button that opened nothing, in Safari and in Firefox. A probe that finds `data-vfv=` inside `#th` is looking at the defect.

- **One to four options go side by side.** A second checkbox in the sticky first column adds an option to the comparison; the panel lays the visible columns and every category fact down the side, marks the rows where the chosen options agree, and can hide them. Four is the cap. The ranking answers which option is ahead and this answers by how much and in what — the buyer asked for it in those words after his run closed.

- **The video route ships its own launcher.** `write_video_launcher.py --project <folder> --list "<NN — video-routes.txt>"` copies `fetch_video_evidence.sh` into the project and writes a double-clickable `.command` beside it with both paths already filled in, checking its dependencies and naming what to install instead of printing a stack trace. Pass `--labels` to write it in the buyer's language; without it the launcher prints English and says so. `validate_project.py` warns `video-list-without-launcher` when a project holds a video list and no `.command`. The fetch script itself now takes metadata and comments in one call and each caption language in its own, so a rate-limited first language no longer costs the comment thread and the second language; it writes `_retry.txt` holding only what was refused, and `_low-signal.txt` naming videos with no comments, no manual captions and almost no description — a prompt to look, explicitly not a claim that a video is machine-made.

- **The scorer keeps its own run.** `score_options.py --save` writes the report beside its input as `<input>.result.json`. Both real runs kept the input and the note and lost the run, which is why three numbers that disagreed across `table-scores.json`, the robustness note and the finalist cards went unnoticed.
- **A finalist claim carries its decision boundary.** The scoring input records the buyer's `finalist_count`; the shortlist's one selected count must match the size in `list-assembly-rule`. `rank` is provisional. `finalist_membership`, `finalist_rank_range`, and `finalist_order_stable` come from feasible decision intervals, and `finalist_rank` exists only when both membership and order are stable. Unresolved weight is displayed as a diagnostic, never used as a universal cutoff.
- **Kit compatibility has one canonical shortlist table.** `kit-compatibility` stores the required pairwise check IDs and their compatible/incompatible/unknown outcome. Every new final-list row declares `Composition` as `single` or `kit`; a final kit must point to a compatible row or a named `D-###` accepting its unknown checks. Older final-list tables without that column remain readable and are reported as provenance-unmeasured.

- A category comparison is the generated table, not Markdown rows. `scripts/build_category_table.py` writes one self-contained `.html` at project root carrying `<!-- research-purchase:view=category-fact-table -->` and its rows as JSON in `<script id="research-purchase-data">`. A generated view carries no `research-purchase:id` marker, is not a managed note, and is exempt from the `NN — <name>.md` rule; validation lists it under `generated_views`. Legacy projects may still carry `projection=<model-key>|<field-id>|<evidence-status>` immediately before a readable row, and the E3 gate accepts either source with the table preferred.
- What that marker proves, and what it does not. Any file in the project carrying the view marker and a well-formed payload is read as the buyer table, whatever its extension; the gate checks that the payload agrees with canonical evidence, not that a browser ever rendered it or that a person ever looked. This is the same trust model the Markdown projection markers had, and it is a limit of the check rather than a claim about the buyer: the gate can prove the view was complete and truthful, never that it was read. Do not describe a passing gate as proof the buyer saw the options.
- A finalist card uses `finalist-card=<model-key>|<slot-key>`. Every finalist and material reserve needs all **eleven** slot keys: `best-fit`, `advantages`, `tradeoffs`, `cost`, `experience-character`, `risks`, `inspect`, `switch-condition`, and the three evidence blocks `reviews-found`, `owner-reports`, `shown-versus-said`. This said eight until R16 while the gate required eleven — the document an agent reads before writing a card contradicting the one that grades it, which is the drift the register above exists to stop.
- Route independence is a closed boolean: only `true` or `false`. `true` is permitted only in `true-independent` mode. Sequential and single-pass work must use `false`.
- A narrowing decision-log row stores `sha256:<12 hex>` in `Round digest`. After the round is complete, run `python3 scripts/new_narrowing_round.py --path <folder> --digest-only --round N` and paste its output before recording the row. The script canonicalizes only that round block; any later rewrite invalidates the narrowing gate. `all relevant` means the profile universe has not yet been enumerated. Its first replacement by a full explicit list is not a loss: write `enumerated` under lost profiles and link the user's `D-###`. Later subsets must name every lost profile and their user decision.

## One canonical home per fact

- state/next action → `state`;
- normative history/conflicts → `decision-log`;
- candidates/eligibility → `inventory`;
- technical claims/sources → `facts`;
- price/availability/TCO → `prices`;
- differentiating features → `features`;
- criteria/value functions/weights → `preferences`;
- calculations/profiles/list decisions → `shortlist`;
- canonical finalist facts, testimony, route coverage, and bounded deltas → `finalists` in `40 — Finalist research.md`;
- final decision/checklist and canonical R-14 purchase outcome → `purchase-plan`;
- acceptance and real-use observations → `acceptance` in `full`.

In every profile, manufacturer enumeration surfaces and the canonical brand table live in `inventory`; route registers link to that table rather than duplicating brand status. In `quick`, keep the same seven notes and use compact canonical homes: checked discovery channels, seller/delivered price, availability checks, and differentiating features live in `inventory`; simple criterion weights/anchors live in `decision-contract`. In `standard`/`full`, prices/availability checks, features, and preferences use their dedicated notes as listed above. Quick scoring is optional; profile comparison without a fabricated score is valid.

In schema 4, route agents write the JSON contract in `route-report-schema.md`. Only `validate_route_report.py` plus `merge_route_reports.py` may produce canonical catalogue/model tables and their producer seal. Before writing, the merge binds every report to the project's current verified `Brief ID` and minimum route lanes; `--check-binding-only` runs that same preflight without writing. Populated legacy briefs bind only their recorded ID and receive no invented lane guarantees. A buyer-authorized correction to the census goes through the same writer as `--corrections`, never through a hand-edited inventory or a rewritten route report. `backtest_registry.py` compares an explicitly supplied reference list; never infer one from neighboring folders.

The recoverable route handoff lives in `agent-brief` for `standard`/`full`. Because `quick` intentionally has no agent brief, its handoff table lives in `state`. Every multi-route mode must leave at least one complete row before another route or system continues.

Other notes link to canonical facts rather than duplicating raw evidence. Technical workspace links keep their English targets. Buyer-view links are localized as one approved package because filesystem/connector renames may not trigger Obsidian's automatic link update.

Prefixes `30` through `38` are reserved for append-only material narrowing rounds. In `standard`/`full`, use `scripts/new_narrowing_round.py` to create the next root note and never edit an earlier round. In `quick`, the same tool appends a new hidden round block to the single `30` note while preserving all prior bytes as an exact prefix. Nine material rounds are the maximum; crystallize the project or make a new decision phase rather than recycling history.

## Human writing and size policy

Lead with the conclusion, decision impact, required user choice, and next action. Prefer compact prose, small tables, and links. Preserve enough reason/evidence for a human reader; do not make notes look like raw database exports.

Count non-empty non-table content lines:

- target: at most 200;
- 201–300: warning—crystallize before the next material update;
- above 300: invalid until split.

Table rows do not count, but this is not permission for unlimited raw tables. Split by stable function rather than arbitrary page length. Measure `SKILL.md` itself by UTF-8 bytes/characters and estimated tokens, not line count; keep detailed examples in references.

## Validation

Validate a folder:

```text
python3 scripts/validate_project.py <folder> --profile standard \
  --agent-mode sequential-rederivation
```

Validate connector content with exactly the same rules:

```text
python3 scripts/validate_project.py --stdin-json --profile standard \
  --agent-mode sequential-rederivation
```

Stdin may be `{filename: content}` or `{"files": {filename: content}}`. Validation uses hidden IDs rather than English filenames, so localized projects are supported.

The validator discovers Markdown recursively and checks only managed notes carrying `research-purchase:id`; it reports other Markdown files as `extra_markdown_files` without invalidating or modifying them. Identity does not depend on directory depth. A duplicate ID across root and `90 — Agent workspace` is invalid. A managed note allowed by the current agent mode but normally belonging to a wider artifact profile is reported as `out_of_profile_document_ids` and does not invalidate the project. A note incompatible with the current agent mode remains invalid and appears in `inapplicable_document_ids`. Run every bundled acceptance module after changing scripts, templates, the manifest, or validation rules. `test_regressions` alone now takes over eighty seconds, because two of its rules re-run every other acceptance module as subprocesses; on a runner with a per-command timeout, run those two by name (`test_every_registered_check_is_measured_when_its_module_runs`, `test_a_check_with_a_real_project_is_not_accepted_by_a_fixture_alone`) and the rest of the class separately. Discover the fixture/unit suite from the filesystem so an older lesson cannot disappear from a hand-written list:

```text
python3 -m unittest discover -s scripts -p 'test_*.py' -q
```

That command is useful during development, but it is not release evidence: real-data measurements may skip when their private inputs are unavailable. The canonical real-data run is `python3 scripts/run_real_acceptance.py` with all five `RESEARCH_PURCHASE_REAL_*` variables below. Its preflight refuses a missing input, a technical workspace passed as the project, a project with no narrowing round, or a machine without `node` before any test starts.

### A check is accepted through the pipeline, not through the function

A green suite is not evidence that a check works. Three rounds in a row shipped a check that could not fire on real data — the `not-published` depth check unreachable in its own flagship fixture, the line-title detector at 0 of 515 real rows, the material pass at 0 of 204 — and each time the acceptance fixture had been reshaped so the check would fire. The rounds that answered them with prose — a citation rule, a zero-reason gate, an open-item ledger — were then walked past in twenty minutes by an acceptance module that builds the real project's table and never calls the guard it claims to test, green, reading better in the report than the honest measurements beside it.

**An acceptance test may not reshape data to satisfy a check's precondition. Every registered check is measured twice through the same shipped entry point, which this module runs: over the input as given, and over a mutated copy of it the test declares to be the input the check exists to refuse. Both counts are read out of the payloads those runs returned, never written down by the test author, and the count the check is accepted by has to move between them. Where a real project of the same kind exists, the input as given is that project. A check without such a pair fails the suite.**

The entry point is what the agent actually runs — `build_category_table.py`, `merge_route_reports.py`, `score_options.py`, `validate_project.py` and its gates — never the function under test. A fixture stands in for a real project only where no real one exists, and then it carries the shape a real project has, including declared field types nobody may rewrite to reach the check.

Record every such measurement with `pipeline_measurement()` in `scripts/_pipeline_acceptance.py`. It takes `given` and `mutated` — the inputs, nothing else. The runner is read out of the closed `MEASUREMENT_RUNNERS` table by the entry point the measurement names, so there is no payload argument, no runner argument, and no way to express a runner at a call site: R3 was defeated by `payload={"rows": 9999, "fired": 4321}`, and R4's `run=`, a callable checked only by `callable()`, took the same two numbers back. Adding a runner is an edit to that table. It refuses a measurement that saw no rows, an entry point this package does not ship or has no runner for, a project that is not the one the run was given, a mutation sentence under four words, a mutated input equal to the input as given, a `rows_seen` path equal to `rows_fired_on`, a run that crashed — and, the clauses with the teeth — a check whose fired count is the same over both inputs, a mutation that already proved another registered check, and a pair of numbers another registered check was already accepted by.

**A check whose rule matches text also records how often that rule fires over the whole real corpus** — every value of every table in the complete project, not the column its author had in mind. A mutation asks whether a rule fires when it should; it cannot ask whether it fires when it should not, and both times this package was bitten it was the second question: the line-title detector scanning 0 of 515 real rows, and the negation marker firing on 203 values across 8 of the real table's 21 columns while its own measurement reported 2. Name the shipped predicate as `rule="module:name"` in `MEASURED_CHECKS`, with the count it fires on as `corpus_hits=`; `matches_text` is derived from the presence of a rule, and the sweep imports and runs the predicate the register names, so the rule swept cannot drift from the rule shipped. The figure is an **equality**, and a drift fails with both numbers in the message — R4 computed it, printed it nowhere and asserted nothing, so reverting R4-2 moved it 121 → 2242 with the suite still green. The eleven figures — nine distinct predicates — are printed on the documented command and swept over the complete `RESEARCH_PURCHASE_REAL_PROJECT`, currently 51 748 values. The replay of archived route reports is the one deliberate exception: it derives the technical workspace from the `state` and `inventory` document IDs because the shipped merge consumes that workspace, while buyer-facing gates and corpus sweeps consume the complete root.

**Point `rows_fired_on` at what the check refuses, not at what it reports.** A guard is measured by the count of things it turns away. The two numbers usually move together, and when they come apart it is precisely because the guard weakened. R8's brand-completeness measurement watched the list of brands the freeze gate *names* — 25 → 24 under its mutation, green — while in the same round the list of brands it *refused* went 57 → 58 and nothing was pointed at it: auto-filling a catalogue count from any maker page that published a total had made the page's existence the evidence that its catalogue was walked, and one fabricated surface row took a brand off the blocked list carrying `ours 0 against 90`. A weakening gate always shows as fewer refusals; it need not shorten the report at all. Where a check has both a report and a refusal, name the refusal.

**A mutation chosen to be easy rather than representative proves nothing.** That is the failure mode this rule has, it is not checkable by code, and every measurement carries the sentence in which its test says why its mutated input is the one the check exists to refuse and not merely one the check happens to catch. Read those sentences when auditing a round; they are where the argument lives.

A zero on the real input is no longer an open item. Zero as given plus non-zero on the mutation is a proof — "nothing here to refuse" and "the refusal is broken" look identical from one number and different from two. What R4 deleted with the pair: the `cites` machinery and its whole-number matching, the zero-reason prose gate (≥40 characters, ≥8 words, name the entry point), and the `open_item` / `OPEN ITEM` accounting. Five fabricated numbers in five rounds, the last in the one place the citation rule could not reach, are the argument against prose as the unit of proof.

`measurement_report()` prints every measurement the run took — real or fixture, rows seen, rows fired on as given and over the mutation, and the mutation sentence — and ends with `unmeasured_checks()`: every registered check this run recorded nothing for, by name, with the reason. R3's suite was fully green with neither environment variable set, sixteen tests skipped, and no line anywhere naming which of the nineteen registered checks had gone unaccepted.

Registration is not optional. Every check the package claims to measure is listed here and in `MEASURED_CHECKS`, and the tie is asserted in both directions, so a check added to the code without a line here — or a line here without a measurement — fails the suite. Every acceptance module on disk must either predate the rule (`PRE_RULE_MODULES`) or register a check, so a new module cannot ship a check silently.

Checks measured through the pipeline:

- `a real gate runs in the project's declared agent mode` — `test_p0_agent_brief_contract_acceptance` (real project; needs `third-project`)
- `the scope the buyer approved is the scope every route receives` — `test_p0_agent_brief_contract_acceptance` (real project; needs `route-reports`)
- `an ordered physical tuple never becomes one numeric axis` — `test_dimension_semantics_acceptance` (real project)
- `a kit recommendation requires resolved pairwise compatibility` — `test_component_compatibility_acceptance` (real third project)
- `a factual score is bound to exact evidence provenance` — `test_source_strength_scoring_acceptance` (two real third-project defects)
- `a finalist rank rests only on sufficiently resolved criteria` — `test_finalist_readiness_scoring_acceptance` (real third project)
- `a catalogue claim stands on the maker's own surface` — `test_r17_collection_gaps_acceptance` (real project; needs `motorcycle-project`)
- `an absence names a channel somebody opened` — `test_r17_collection_gaps_acceptance` (real project; needs `motorcycle-project`)
- `two options can be read side by side` — `test_r17_tools_acceptance` (real project; needs `node`)
- `a phase the notes have done may not read not-reached` — `test_r17_working_order_acceptance` (real project; needs `motorcycle-project`)
- `the scoring model waits for the list to stop moving` — `test_r17_working_order_acceptance` (real project; needs `motorcycle-project`)
- `a candidate list may not come from one surface` — `test_r17_provenance_prose_acceptance` (real project; needs `motorcycle-project`)
- `a sentence the buyer reads names a search somebody ran` — `test_r17_provenance_prose_acceptance` (real project; needs `motorcycle-project`)
- `a value nobody found costs what its class says` — `test_r17_scoring_gaps_acceptance` (real project; needs `scoring-input`)
- `a criterion that never declared its curve is named` — `test_r17_scoring_gaps_acceptance` (real project; needs `scoring-input`)
- `a break point with no recorded basis is named` — `test_r17_scoring_gaps_acceptance` (real project; needs `scoring-input`)
- `material pass reaches a text-shaped material column` — `test_r21_audit_fixes_acceptance` (real project)
- `coverage counts recorded-but-unreadable values separately` — `test_r21_audit_fixes_acceptance` (real project)
- `a lead may not close a range gap` — `test_r21_audit_fixes_acceptance` (real project; needs `route-reports`)
- `the freeze gate names a refused closer` — `test_r21_audit_fixes_acceptance` (fixture only, real route blocked)
- `only an enumerated in-class model closes a range gap` — `test_r22_audit_fixes_acceptance` (real project; needs `route-reports`)
- `a material column carries an equality control` — `test_r22_audit_fixes_acceptance` (real project)
- `a column the dictionary mostly cannot read is still reported` — `test_r22_audit_fixes_acceptance` (real project)
- `the page prints the material column's three numbers` — `test_r22_audit_fixes_acceptance` (real project; needs `node`)
- `a filter and a search find the word printed in the cell` — `test_r22_audit_fixes_acceptance` (real project; needs `node`)
- `a value naming two materials is a conflict, not a reading` — `test_r3_audit_fixes_acceptance` (real project)
- `a material column is decided by what the dictionary can read` — `test_r3_audit_fixes_acceptance` (real project)
- `a negated or compared value is dropped before the column is scored` — `test_r3_audit_fixes_acceptance` (real project)
- `the page shows a buyer the rows no material filter can reach` — `test_r3_audit_fixes_acceptance` (real project; needs `node`)
- `a one-row column says why it cannot be a material column` — `test_r3_audit_fixes_acceptance` (real project)
- `a dash chain or a second range refuses a capacity range` — `test_r3_audit_fixes_acceptance` (real project; needs `route-reports`)
- `an unaccepted brand alias leaves a range gap open` — `test_r3_audit_fixes_acceptance` (real project; needs `route-reports`)
- `an undecidable range gap is reported as undecidable` — `test_r3_audit_fixes_acceptance` (real project; needs `route-reports`)
- `gap closure reports rows scanned and rows examined` — `test_r3_audit_fixes_acceptance` (real project; needs `route-reports`)
- `a missing capacity range marker warns instead of blocking the gate` — `test_r3_audit_fixes_acceptance` (fixture only, real route blocked)
- `only a registry name the census holds is recovered, whatever its spelling` — `test_r6_ruler_depth_acceptance` (real project; needs `reference-registry`)
- `a published catalogue count is compared with the rows collected` — `test_r6_ruler_depth_acceptance` (real project; needs `route-reports`)
- `a depth attestation is refused where the surface says it did not walk` — `test_r6_ruler_depth_acceptance` (real project; needs `route-reports`)
- `a brand reached only through shops is named, not counted as walked` — `test_r6_ruler_depth_acceptance` (real project; needs `route-reports`)
- `the buyer's page names what the list does not contain` — `test_r7_collection_gap_acceptance` (real project; needs `node`)
- `a brand's own line says how its catalogue was collected` — `test_r7_collection_gap_acceptance` (real project; needs `node`)
- `brand catalogue completeness is measured, not waited for` — `test_r8_section_a_acceptance` (real project)
- `a value ranked by one end of a span says so` — `test_r8_section_a_acceptance` (real project; needs `node`)
- `a recorded value may not declare a product unavailable outright` — `test_r8_section_a_acceptance` (real project; needs `node`)
- `the options a question offered are the four this package ships` — `test_r10_section_b_acceptance` (real project)
- `enumeration is refused while the intake is open` — `test_r10_section_b_acceptance` (real project)
- `a value function's shape is one of the four the buyer can be asked for` — `test_r12_sections_c_d_acceptance` (real project)
- `a threshold the buyer never confirmed may not remove models` — `test_r12_sections_c_d_acceptance` (real project)
- `a filter that removed a share of the census names what it removed` — `test_r12_sections_c_d_acceptance` (real project)
- `a removed model names the rule that removed it` — `test_r12_sections_c_d_acceptance` (fixture only, the pilot logged no rejections at all)
- `how many finalists was a question with a price, not the agent's pick` — `test_r12_sections_c_d_acceptance` (real project)
- `a profile that selected models carries what the buyer did to it` — `test_r12_sections_c_d_acceptance` (real project)
- `a list the research was spent on says what rule assembled it` — `test_r12_sections_c_d_acceptance` (real project)
- `a discard for a feeling keeps the buyer's own words` — `test_r12_sections_c_d_acceptance` (real project; needs `narrowing-round`)
- `a finalist card owns the availability nobody could confirm` — `test_r12_sections_c_d_acceptance` (fixture only, the pilot has no buyer-facing finalist note)
- `a column filter holds more than one value at once` — `test_r14_sections_e_f_acceptance` (real project; needs `node`)
- `a generated page is reachable from a note and links back` — `test_r14_sections_e_f_acceptance` (real project)
- `the search budget is named in a unit before it is spent` — `test_r14_sections_e_f_acceptance` (real project)
- `a finalist card's conclusions can be walked back to their sources` — `test_r14_sections_e_f_acceptance` (fixture only, the pilot has no buyer-facing finalist note)

A measurement declares `real_project` explicitly. Where a real project of that kind exists, a fixture measurement alone is not acceptance: the module has to record one over the real data as well. Where no shipped entry point can reach the check on the real project, `MEASURED_CHECKS` records why, and every measurement of that check must go through an entry point named in `BLOCKED_ENTRY_POINTS` — the short, reviewable list of shipped scripts that genuinely cannot be run over the real project. `build_category_table.py` is not on it and may never be, because this suite runs it over the real project itself. Point `RESEARCH_PURCHASE_REAL_PROJECT` at the complete project root, set all five companion inputs described below, and use the canonical runner:

```text
RESEARCH_PURCHASE_REAL_PROJECT='<path to a real project folder>' \
  python3 scripts/run_real_acceptance.py
```

The runner refuses to start when any required real input is missing. A direct `unittest` run may still skip those measurements and therefore must not be reported as complete real-data acceptance.

**Point it at the project, not at `90 — Agent workspace`.** The workspace holds the technical half; the buyer-facing notes — market overview, narrowing rounds, finalist cards — live at project root, and a gate that needs one of them over a workspace-only root reports `gate-documents-absent`, which is the truth rather than the `…-documents-ambiguous` it used to report. Two of this package's long-standing breakages were that one message: nothing was ever ambiguous, a document was absent because half the project was not in the folder the gate was given.

Nine measurements also need the project's archived **route reports**, which live beside a project rather than inside it. Point `RESEARCH_PURCHASE_REAL_ROUTE_REPORTS` at that folder and the measurement runs `normalize_route_report.py` over each report and then `merge_route_reports.py` over a copy of the project, with the project's own `census-corrections` rows as the corrections file:

```text
RESEARCH_PURCHASE_REAL_PROJECT='<path to a real project folder>' \
RESEARCH_PURCHASE_REAL_ROUTE_REPORTS='<path to its archived route reports>' \
  python3 scripts/run_real_acceptance.py
```

One measurement needs the buyer's own **reference registry** — the list of models the census is back-tested against. It is not part of a project either: the third pilot recorded `none-exists` at its freeze and the buyer wrote the list afterwards. Point `RESEARCH_PURCHASE_REAL_REGISTRY` at that file and the measurement runs the shipped repair and merge, then `backtest_registry.py` over the census they produce. Where it is absent the measurement is skipped and the check is not accepted by the run. The number that back-test prints is what this package calls the measure of its own goal, and until R6 nothing in the suite ran it: a mark-preserving normaliser and two spellings of one sleeper count hid four models the pipeline had already delivered, so every recall figure six rounds of reports quoted was four low.

Six measurements need a **second real project**. Their subject is a run that went wrong in ways the tent pilot's did not: brand triage standing on somebody else's catalogue, an absence claimed with no channel opened, a candidate list drawn entirely off one editorial roundup, a sentence in the buyer's own note saying a motorcycle was not on sale where nothing had been looked at, a phase ledger abandoned after E0 while six hundred rows of research went in under it, and a scoring model built before the list had stopped moving. Point `RESEARCH_PURCHASE_REAL_SECOND_PROJECT` at the motorcycle **project root**, not at its `90 — Agent workspace`: the fourth measurement reads the buyer-facing notes, which live at project root, and on a workspace-only root it reports `buyer_sentences_read: 0` — a gate that saw nothing rather than a project with nothing to see. Without the variable all six are skipped and named.

Two more were added with the working-order measurements, and both read the checkpoint table in the state note against the notes underneath it. `phase-worked-while-recorded-not-reached` fires when a phase whose owned sections carry rows beyond the shipped template is recorded `not-reached`. `scoring-model-started-before-inventory-freeze` fires when any E4-owned table — the value functions, the weighting result, the scoring-skip and rejection registers, or the buyer's shortlist view — carries rows beyond the template while E2 is not closed. It is named for the scoring model rather than for the weights because on the motorcycle run `weighting-result` was empty and `value-functions` held the eight rows it fires on, and a value function is a scale drawn against a range of models, so it goes stale with the list exactly as a weight does. Three conditions narrow both checks, and each is a decision rather than an accident. They apply only once some phase has been closed, because a project that has closed nothing has not started keeping this ledger — half the acceptance fixtures in this package are one gate's tables over an untouched template state note. They exempt the phases *after* a reopened one, and only those, because rewinding the ledger over artefacts that stay put is exactly what an authorised reopen does; a reopen row counts only in the shape `validate_reopen_disclosure` reads, since the first version of this counted a row of eight blank cells and an audit silenced both checks with one. And rows are counted net of the template, because `coverage-contract-snapshot` ships eleven field rows with blank values and counting those made a freshly initialised project look like a finished census.

Two checks were added with those two measurements. `candidates-concentrated-in-one-enumeration-surface` fires at the inventory freeze when one surface supplied more than four fifths of the candidates, counted over at least five of them; below that floor a single source is a small category rather than a narrow search, and the share is stated here rather than tuned because a frozen list cannot get its spread back later. `availability-stated-in-buyer-prose-without-check` fires at the availability review when a buyer-facing sentence talks about being on sale and nothing was looked at: if the sentence names a candidate, that candidate must have been checked; if it names none — the real one said "it" — the project must have checked something. What this does not close: a sentence naming a model only by nickname falls through to the weaker second rule.

Three measurements need a **scoring payload from a real run** — the criterion table an agent filled in and handed to `score_options.py`. It is the calculation's input rather than a managed note, so pointing the suite at a project does not point it at one, and the tent pilot produced none at all: its scoring predates the payload being a file. Point `RESEARCH_PURCHASE_REAL_SCORING_INPUT` at the file and the three R17 checks run over it; without it they are skipped and named. The motorcycle run is the only real payload that exists, and all three fire on it — three criteria carrying thirty-four percent of the weight declare no curve, three declare a break point with no basis, and eighteen of twenty-four models were paying nothing for a value nobody found.

A measurement may name that file as its `project` while `RESEARCH_PURCHASE_REAL_PROJECT` points elsewhere: a real artefact this run was given is a real subject, and forcing such a measurement to call itself a fixture would be the lie the guard exists to prevent, one level up. What the guard still does not check is that the runner actually read the artefact the measurement named — a caller may hand `given` a payload of its own. That gap is open and written down here rather than left to be discovered.

`merge_route_reports.py` was on `BLOCKED_ENTRY_POINTS` for two rounds, on the ground that a real project's archived reports fail schema validation. They do, and the repair tool this package ships for exactly that case turns them into reports the merge accepts, so the route was never blocked — only unavailable. Nothing in the rule made anybody check. A reason in `BLOCKED_ENTRY_POINTS` is a claim about a run somebody should reproduce, not a fact.

One measurement needs the project's own **narrowing-round notes**. Section D's rule about what the buyer asked for reads those buyer-facing notes at project root. The canonical runner therefore refuses `90 — Agent workspace` and refuses a root carrying no narrowing-round note; this check can no longer disappear behind an otherwise green release run.

Nine measurements need a tool outside Python: `node`. The buyer's table is an HTML page and its filter, search, sort and coverage line are JavaScript; a check on what the buyer sees is measured by running that code over a generated page, not by reading it — two rounds shipped defects there that reading did not find. Where `node` is absent those measurements are skipped and their checks are not accepted by the run.

A fixture may not be reshaped to reach a check, and that is enforced by observation rather than by reading source: `assert_fixture_shapes()` compares the field tuples an acceptance module hands `prepare_project()` with the shapes the shared fixture declares, at the moment of the call, and refuses any difference that is not in `FIXTURE_VARIATIONS` with a written reason. R2.1's version searched `test_*.py` for one 51-character literal and was defeated by deleting the spaces out of it.

Script exit convention: `0` means success; `validate_project.py` uses `1` for a structurally invalid project and prints the report to stdout; `2` means invalid input or execution failure and prints a JSON error to stderr. `init_project.py`, `ahp_weights.py`, and `score_options.py` use `0`/`2` only.
