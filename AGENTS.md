# Repository Guide

## Purpose

This repository contains the `research-purchase` coordinator and five independent skills for evidence-based physical product research and selection in Codex and Claude.

The skill helps users discover relevant products within agreed boundaries, understand meaningful differences, narrow their choices, and identify the options that best fit their needs. It addresses fragmented information, missed candidates, inconsistent specifications, and the effort required to compare products.

The aim is broad, defensible discovery within the user's scope—not collecting every product that exists. Apply confirmed blockers early, investigate uncertain eligibility, preserve source evidence, and make gaps visible. Coverage metrics describe what was checked; they neither prove exhaustive market knowledge nor justify stopping at an arbitrary percentage.

The user controls scope, exclusions, important trade-offs, and final decisions. Agents should guide the process without requiring the user to manage every operational step.

## Repository Map

- `SKILL.md` is the coordinator entry point. Its standalone workflow is in `references/standalone.md`.
- `skills/` contains five independent specialists with their own instructions, roles and helpers.
- `working-rules.md`, `presentation.md`, `roles/` and `scripts/` hold shared conventions, scripts and table assets.
- `tools/package.py` builds individual portable skills. `tests/` contains supported checks and fixtures.
- `agents/` provides integration metadata. `docs/` contains historical development plans.

These instructions govern **maintenance of the skill**. They do not authorize product research or changes to existing purchase projects. Read `references/skill-maintenance.md` when changing the implementation or its checks.

## Starting a New Session

1. Read the task, this file, and any explicitly referenced approved plan.
2. Inspect the relevant implementation and existing evidence before proposing changes.
3. Establish the current step, permitted changes, acceptance criteria, and necessary checks.
4. Preserve accepted work. Do not restart completed stages or infer completion from an old plan.
5. If essential scope or state is missing, ask one focused question.

Keep permanent rules here. Do not automatically create status files, new plans, or copies of historical conversations.

## Scope and Approval

- Describe proposed changes and their purpose before editing; obtain approval.
- An approved plan authorizes its stated scope and sequence. Do not request approval again for routine actions already covered.
- Split substantial work into bounded steps. Complete and audit the current step before continuing.
- A finding is not automatic permission to fix it. Classify it as a regression, pre-existing issue, test/environment issue, or out-of-scope request.
- Explain deviations and obtain approval before expanding scope.
- Do not modify live purchase projects, dependencies, installation settings, or repository history unless authorized.

## Agent Roles and Context

- The lead owns architecture, scope, progress, and acceptance.
- Use Sol 6.1 as the initial implementation model when available. Use lighter models only after their quality is demonstrated for the specific work.
- When delegating, provide a bounded English assignment with inputs, output format, permitted files, acceptance criteria, and checks.
- Give agents only the context they need. Prefer concise findings and evidence references over copied histories and raw output.
- Keep implementation and review independent. Do not describe self-review as independent verification.
- Use additional agents only when the expected benefit outweighs coordination and verification costs.

## Preventing Repeated Repair Cycles

- Before execution, inspect the complete agreed scenario: prerequisites, identities, formats, transitions, and expected outcomes.
- Distinguish invalid test setup from a product defect before changing working code.
- Allow one fix-and-retest cycle per step. If two test rounds do not advance the plan, stop, explain the likely cause and options, and request a decision.
- After partial execution, inspect actual state before retrying. Preserve completed actions and avoid duplicate writes.
- The lead must examine causes across the workflow, not repeatedly approve isolated patches.

## Verification and Quality

- Select checks by changed dependencies and supported behavior, not test age or habit.
- Do not rerun successful checks without a concrete reason.
- Support new modular purchases. Do not migrate historical projects or restore legacy phase checks.
- Never weaken evidence, identity, authorization, or data-preservation checks to obtain a passing result.
- Negative tests must reach and verify the intended rejection condition.
- Before transferring a prototype into the working interface, identify agreed behavior and verify it remains available afterward.
- Distinguish edited files, passing tests, simulated behavior, real application behavior, and installed availability.

## Efficiency and Delivery

- Reuse existing formats, tools, and authoritative records.
- Avoid unnecessary HTML versions, full project copies, duplicated logs, and overlapping documentation.
- Preserve useful evidence, original text, and decision history. Do not delete them merely to reduce file count.
- Measure efficiency across collection, coordination, verification, and rework. Do not claim token savings without evidence.
- Check the existing installation and repository-link workflow before proposing another distribution method.
- Keep personal paths and user-specific configuration out of reusable skill instructions.
- Finish with a concise report: changes, verification, limitations, and the next action. Do not claim broader completion than the evidence supports.

## Communication

Use Ukrainian for this user's discussion and English for agent assignments and repository instructions. Explain disputed decisions one at a time, with a concrete example when useful. Keep updates short and distinguish facts, conclusions, and assumptions.
