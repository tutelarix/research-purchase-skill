# User decision and conflict log

Keep a traceable, append-only history of normative user decisions. Do not rewrite an old entry as if the earlier decision never existed.

## What becomes `D-###`

Record an explicit decision about project/file mode, research depth, agent mode, cadence, scope, scenarios, budget/exploration band/hard price cut, requirement type, enabled non-functional fields, criteria, user-approved `required`/`important` uncertainty classes, value functions, weights, the verbal-priority check, AHP/PAPRIKA mode, accepted high CR, candidate eligibility, unresolved-fact treatment, inventory freeze/reopen, narrowed/final-list size and composition, accepted uncertainty/risk, recommendation, or final choice.

Do not record an ordinary question, agent opinion, unconfirmed proposal, or permission to write an already specified package as a normative decision. Keep those under pending decisions.

For every criterion question offer four consequences: `hard` removes models, `soft` ranks strongly, `bonus` cannot decide alone, and `not-considered` returns after the broad list. Do not ask a yes/no criterion question or put the answer into the wording. Record who raised it. An agent-raised criterion starts no higher than soft and needs a separate criterion-specific decision before hard promotion.

The `criterion-strength-elicitation` table in the decision contract is append-only per round, exactly like the narrowing rounds here. A changed strength is recorded as a NEW row carrying the next round number, never by editing the old one; the earlier answer stays readable and the requirement type is checked against the latest round.

Source authority is `user-stated`, `user-approved-document`, or `agent-proposed`. A buyer-owned document may contain agent wording, so quotation fidelity does not make it `user-stated`. Authority reports origin; it never grants permission to eliminate products. Every authority needs a separate criterion-specific confirmation before hard use. When the measured hard filter first exists, show before/after counts and the strongest lost option, then record a new confirmation.

## Working hypotheses: `H-###`

Use `H-###` for an agent-proposed interpretation needed to continue provisionally, including a proposed uncertainty classification. Record its owner, evidence, consequence, and the phase by which the user must confirm, revise, or reject it. A hypothesis is never user approval and must remain visibly provisional in state, scoring output, and handoff.

Confirmation creates a new `D-###` linked to the hypothesis. Never rename, overwrite, or silently promote an `H-###` into a `D-###`; preserve both records so the history remains honest.

Each decision includes date/phase, question, options actually discussed, the user's words only when genuinely stated, normalized decision, reason/evidence, consequences, status (`active`, `superseded`, `revoked`, `exception`), and links.

Also record `Coverage impact: none|reopen` and a short reason when a decision changes scope or criteria. This explains the decision but does not override the structured check: at inventory freeze the validator compares the coverage contract with its snapshot and requires a later reopen record when market-shaping fields differ. Keep verbatim user words under the machine-readable user-words marker; if none were stated, leave it empty rather than reconstructing them.

## Conflict protocol: `CF-###`

1. Identify incompatibility between a new request and an active decision, two decisions, or a decision and a fact.
2. Show the old decision, new interpretation, and decision-relevant consequences; never change the model silently.
3. Classify it as `preference`, `scope/process`, or `fact/evidence`. The user can choose preferences and process, but cannot set a factual value by preference.
4. Obtain an explicit resolution, record a new `D-###`, and link it to the conflict.
5. Mark the old decision superseded/revoked or record a one-time exception without deleting history.
6. Update the state, decision contract, and affected artifacts. Recalculate only if the change can affect results.

Record every material source occurrence of a criterion. If active occurrences assign different strengths, open type `criterion-strength`; no hard rule may proceed until the buyer resolves it with a new `D-###`.

Name the conflict during the dialogue. Separate independent conflicts and request a decision for each. Before applying a confirmed decision, show the user a compact normalized interpretation and the files that will change.

The coordinator is the sole writer of the canonical log. Research routes may propose decisions or flag conflicts but cannot change decision status. In chat-only mode, keep the same IDs in a compact table and show active decisions at each gate.

R-14 is an observed purchase outcome, not a reconstructed decision. Preserve the user's reason in their own words or write `unknown`; never infer it from the ranking. A transferable lesson becomes active in another project only after the user confirms it there as a new `D-###`.

## Declaring the relationship between decisions

A later decision that names a criterion or constraint ID already named by an earlier `active` decision must declare the relationship in `Links / supersedes:`, in one of two forms:

- `D-###` — this decision supersedes that one. The superseded decision's `Status` becomes `superseded` or `revoked`, and if it carried the buyer's own words the superseding one must carry the buyer's own words too: reversing what the buyer said needs the buyer, not an agent.
- `no-supersede: D-###` — this decision touches the same criterion and deliberately leaves the earlier one standing.

Silence is not a third option. A decision that simply says something else about the same criterion, with no link line, used to satisfy every supersession rule while quietly overturning a recorded choice.

The declaration is per earlier decision, not per criterion. A real project has several active decisions naming the same constraint -- the criterion itself, its fresh confirmation, its measured impact -- and a reversal declares each of them: `D-###` for the ones it overturns, `no-supersede: D-###` for the ones it leaves standing. Declaring one is not cover for the rest; otherwise superseding a stale note an agent wrote itself would buy a free pass to contradict the buyer.

What fails: a decision that names the criterion and declares nothing about an earlier active decision; superseding a decision whose `Status` is still `active`; and a superseding decision whose buyer words are absent or a placeholder such as `-`, `n/a` or `tbd`. The report lists the offending `later vs earlier` pairs under `details.undeclared_contradictions`, so a writer who declared most of them can see which one is missing rather than reading one undifferentiated issue.

A criterion an active decision names must still exist as a requirement. Renaming a criterion by deleting its requirement row and its elicitation rows and re-adding the same requirement under a fresh `H-###` drops the elicited strength, its authority and the buyer's words in one move while leaving nothing dangling; that is `intake-criterion-requirement-missing`. A working hypothesis carries its own `### H-###` record and is not a requirement, so it is not counted here.

This is the honest path for a criterion whose strength changes after the market is shown, and the elicitation table requires it: a new round that changes a strength must cite a decision that criterion has not cited before, carrying the buyer's own words.

**What this check cannot do.** It asks whether a reversal is declared as a reversal, never whether it is warranted. The buyer's words are required; their content is not judged. That is the correct limit of a structural check — do not extend it into judging the substance of a decision.

## Authorising a phase reopen

A decision that authorises reopening a closed phase carries one extra field:

```
- Reopens phase: E2
```

The phase is read from that field and nowhere else. It used to be matched anywhere in the block, so a buyer sentence that merely mentioned an earlier phase authorised reopening it.

The `user-words` field must hold an actual quotation. A dash, a full stop, `n/a`, `TBD` or a bracketed "not stated" are rejected: the rule elsewhere in this reference is to leave the field empty rather than reconstruct words, so a placeholder is what an agent writes when the buyer said nothing.

**What this can and cannot prove.** Every field here is written by the agent, so nothing in the project distinguishes a sentence the buyer said from a sentence the agent typed. What the rules buy is a change of cost: an unauthorised reopen is no longer a matter of pointing at any existing decision ID, it requires fabricating a quotation in the buyer's voice — and that quotation is then shown to the buyer (see `workflow.md`), where they can deny it. Do not read these checks as enforcement.
