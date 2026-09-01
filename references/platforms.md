# OpenAI and Claude portability

## Canonical package

Maintain one English source directory containing `SKILL.md`, `agents/`, `references/`, `assets/`, and `scripts/`. Do not fork the methodology by platform. Platform adapters may describe installation or tool limits but must not duplicate decision rules.

## OpenAI / Codex

Install or link the skill directory in the supported Codex skills location, then start a new task and explicitly invoke `$research-purchase` when deterministic activation matters. `agents/openai.yaml` supplies the user-facing listing metadata. Availability and exact installation surfaces can change, so verify against current official OpenAI documentation during installation.

True multi-agent isolation is available only when the current surface exposes subagents. Otherwise choose and label sequential-rederivation or single-pass. Filesystem scripts require a code-capable surface; when unavailable, preserve the same data contract and compute transparently in chat.

## Claude

Upload or register the same canonical directory using the current Claude skill/project mechanism supported by the user's plan and surface. Keep `SKILL.md` at the package root. Confirm that relative references, bundled assets, and scripts are reachable in the target environment.

Claude projects and chats may differ in whether tools, code execution, filesystem access, or independent agents are available. Select the operating mode honestly; do not translate a single model's self-review into “two independent agents.” For connector-only storage, validate exported `{filename: content}` JSON with the same validator when code execution is available.

## Cross-platform audit checklist

Test both platforms with the same compact scenarios:

1. first dialogue asks for depth and shows short mode examples;
2. output language follows the user while canonical IDs stay stable;
3. quick creates only its seven notes;
4. single-pass creates no route-B/joint artifacts;
5. localized notes validate by hidden IDs;
6. rounded AHP reciprocals warn/symmetrize rather than fail within 5%;
7. all uncertainty interval forms contribute to score width;
8. the agent stops after the per-fact search budget and requests targeted user help;
9. narrowed and final list sizes are chosen at their respective user gates.

Record platform/version/date, observed behavior, evidence, severity, and minimal fix in the audit project. Keep platform limitations separate from canonical-method defects.
