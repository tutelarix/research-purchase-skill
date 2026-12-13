---
name: purchase-specs
description: Find and compare exact product specifications with traceable units, conditions and unresolved gaps. Works from a supplied list or evidence alone.
---

# Purchase specifications

Follow [working rules](working-rules.md). Work in the buyer's language and within
supplied-source, named-site and effort limits. A short lookup can finish in chat.
No project, previous stage or local script execution is required.

Identify the exact models and variants first. Ask one material question if their
identity or a buyer-dependent measurement prevents the requested comparison.
Keep independent authorized lookups moving. For a large task, agree its scope
and steps first. Never silently substitute curb mass for loaded or dry mass.

Use independently callable roles as needed: [spec finder](roles/spec-finder.md),
[unit checker](roles/unit-checker.md), [conflict reviewer](roles/conflict-reviewer.md)
and [verifier](roles/verifier.md). Report unavailable search or review capability.
An independently callable role is not automatic permission to delegate.

For each requested field, preserve exact quotations, source access locations,
dates, units, conditions and variant match in v1 observations. Keep missing,
conflicting, unverified and related-version evidence distinct from resolved
values. Extract only the requested fields; never infer numeric measurements from
an ambiguous label. A missing optional field does not undo a resolved threshold.
The helper `scripts/specs.py` resolves one product/field using explicit requirements.
For a loaded limit, supply a finite numeric buyer `load` (including zero);
`load_required` without that value stays unknown. Only observations with the
same numeric `load` and, when requested, the same `load_unit` are comparable.
Quantitative observations must use finite JSON numbers, never numeric strings
or booleans. Conversion and threshold checks use decimal arithmetic; qualitative
text and boolean observations remain supported without numeric requirements.
The helper never adds buyer load to dry or curb measurements. Different supplied
load contexts remain conflicting when no load is selected.

Lead with decision-changing gaps and the buyer's decisive differences, then
supporting material. Apply [presentation guidance](presentation.md) to chat and
portable output. Return every supplied candidate, including unknown values with
the reason. Keep evidence and decisions recoverable. Refresh one current view
after material updates, without creating a project for a small one-off task.

Optional offline table: `python3 -B scripts/view.py packet.json table.html`.
Its display controls cannot approve criteria, alter scores or remove products
from the packet. Hand off the v1 packet with the answer; record any unverified
fields and targeted next checks. Do not claim runtime/live-source verification
from a generated table or passing local tests.
