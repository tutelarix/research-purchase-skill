# Maintaining the purchase skills

Read [AGENTS.md](../AGENTS.md) first. The root is the coordinator. Keep one
canonical copy of shared resources and relative links for the specialist
source directories. Map the canonical regular files to their portable paths in
[tools/package.py](../tools/package.py). A user must be able to move a single
built skill outside this checkout without installing its siblings.

## Checks

Run focused tests for the changed behavior. After shared changes run the suite
and build all six folders from the repository root.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
out=$(mktemp -d)
for name in research-purchase purchase-discovery purchase-specs purchase-prices purchase-reviews purchase-compare
do
    python3 -B tools/package.py "$name" --output "$out" || exit 1
done
```

- Verify an affected skill using its own example or a small supplied fixture.
  Include a counterexample where the result must remain unknown or conditional.
- For shared handoffs, check exact identity, source restrictions, corrections,
  buyer authorization and safe retries. Avoid real buyer data in fixtures.
- For display changes, open the generated file and verify visible values,
  retained evidence and the distinction between view controls and decisions.
- Report what actually ran, including any missing client or tool access.
  A folder build or explicit file read alone cannot prove client registration.

The historical plans under `docs/` describe the retired implementation.
Current acceptance covers new purchases using the modular format.
