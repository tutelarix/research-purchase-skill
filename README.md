# Purchase research

Choose one skill for a focused question, or start with the coordinator for an
open-ended choice. Each works independently from a list, links or supplied
evidence. Keep buyer decisions, uncertain variants and evidence gaps visible
throughout discovery, narrowing and deeper checks.

| Task | Entry point |
| --- | --- |
| Guide the choice and revisit trade-offs | [research-purchase](SKILL.md) |
| Find candidates or expand a list | [purchase-discovery](skills/purchase-discovery/SKILL.md) |
| Verify measurements and conditions | [purchase-specs](skills/purchase-specs/SKILL.md) |
| Check comparable offers | [purchase-prices](skills/purchase-prices/SKILL.md) |
| Evaluate ratings and owner experience | [purchase-reviews](skills/purchase-reviews/SKILL.md) |
| Compare options and narrow the list | [purchase-compare](skills/purchase-compare/SKILL.md) |

## Use a skill

An existing link to the repository root opens the coordinator. Each specialist
has its own entry point. Register a skill separately in a client that supports
local skills, or explicitly supply the relevant folder and ask the client to
read its `SKILL.md`. Available search, execution and delegation tools depend on
the client. A manual answer in chat needs no installation or project files.

The source checkout uses relative links for shared files. For a portable copy,
build the desired folder from the repository root with Python 3.10+ and the
standard library. This example also runs a fictional comparison offline.

```sh
out=$(mktemp -d)
python3 -B tools/package.py purchase-compare --output "$out"
python3 -B "$out/purchase-compare/scripts/compare.py" \
  "$out/purchase-compare/examples/tents.json" "$out/tents.html" --budget 11000
```

Open `tents.html` or transfer the complete `purchase-compare` folder. Repeat the
build command with another skill name as needed. Each built folder has local
files only. Builds never install skills or overwrite an existing package.

## Data

Use the [v1 exchange rules](working-rules.md) to reuse evidence and decisions
when useful. A project uses one authoritative state and one current table.
Local persistence requires POSIX file locking. Existing phase-based projects
are outside the supported format. No automatic migration runs.

See [maintenance and checks](references/skill-maintenance.md) for development.
