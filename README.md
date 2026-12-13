# Purchase research for Codex and Claude

Find products that fit your requirements, narrow the list over several rounds,
and see which missing facts could change your choice. Use **research-purchase**
to guide the whole decision, or run any of the five specialist skills on its
own with a list, links, or a table you already have.

[Try the demo](#try-it-offline) · [Choose a skill](#choose-a-skill) · [Install](#install-a-skill)

## What would a bigger budget buy?

> Compare these seven two-person tents using only the supplied data. Which is
> the lightest at or below 11,000 UAH? How much more would I need to
> spend to save weight?

**Tent C weighs 1,850 g and costs 11,000 UAH.** Raising the ceiling to
13,500 UAH changes nothing. At 14,000 UAH, tent E saves 150 g for an extra
3,000 UAH. Tent G costs just 9,000 UAH, but its weight is unknown. Checking
that one measurement could change the recommendation.

![English documentation view: budget at 11,000 UAH, C selected, E the next weight saving, and G missing weight.](docs/images/tent-budget.png)

The [seven tents and their prices](skills/purchase-compare/examples/tents.json) are fictional.
Screenshot labels are translated into English for this documentation. The
distributed offline demo is in Ukrainian. The skills answer in the buyer's language.

<details>
<summary>See the shortlist sorted by weight, including the missing measurement</summary>

In the offline demo, select C, E, and G, check **Лише вибрані** (selected
only), then click **Маса** (weight) to sort ascending. Choose **Темна** (dark)
in the theme menu for this view. G stays below the measured tents. Filtering or
hiding a row leaves the original evidence and buyer decisions intact.

![English documentation view: dark shortlist sorted by weight, with E at 1,700 g, C at 1,850 g, and G missing weight.](docs/images/tent-shortlist.png)

</details>

### Try it offline

Clone this repository and open its root folder in a macOS or Linux terminal.
The examples below use Python 3.10+ and the standard library. You can run the
demo without an AI account, network access, or skill installation.

```sh
out=$(mktemp -d)
python3 -B tools/package.py purchase-compare --output "$out"
python3 -B "$out/purchase-compare/scripts/compare.py" \
  "$out/purchase-compare/examples/tents.json" "$out/tents.html" --budget 11000
printf '%s\n' "$out/tents.html"
```

Open the printed path in a browser. Move the budget slider to see when
the choice changes. JavaScript enables the interactive controls.

## Choose a skill

| Skill | Example request |
| --- | --- |
| [research-purchase](SKILL.md) | Help me pick a tent for two. Start broad, then investigate owner reports for the finalists I select. |
| [purchase-discovery](skills/purchase-discovery/SKILL.md) | Expand my list using only these two stores. Show which catalogue pages you checked and what remains open. |
| [purchase-specs](skills/purchase-specs/SKILL.md) | Check packed weight against the manufacturer's specifications. Keep minimum trail weight separate. |
| [purchase-prices](skills/purchase-prices/SKILL.md) | Find the lowest verified price for the new two-person version in my market. Link to the exact offer. |
| [purchase-reviews](skills/purchase-reviews/SKILL.md) | Which leak reports recur across owners? Separate the current revision from earlier models. |
| [purchase-compare](skills/purchase-compare/SKILL.md) | Compare my shortlist by packed weight within budget. Show what could reverse the result. |

**Why check the exact version?** In the [sample offers](tests/fixtures/offers.json),
the 7,000 UAH offer is for a different market and the 8,000 UAH offer is for
another variant. The lowest qualifying price for A is **11,000 UAH**.
B has a price on request, so its price stays unknown.

## Install a skill

Start with the coordinator or choose a name from the table. Run **one** of
the options below from the repository root. Repeat for other skills as needed.
The [packager](tools/package.py) copies shared files into each skill so you can
move it independently. It refuses to overwrite an existing folder.

### Codex desktop and CLI

```sh
python3 -B tools/package.py research-purchase --output "$HOME/.agents/skills"
```

Start a new chat and ask Codex to use `research-purchase`. In the CLI, type
`$research-purchase` to select it. If you already linked this checkout, check
the skill list first to avoid duplicates. [Codex skill locations](https://developers.openai.com/codex/skills/)

### Claude Code

```sh
python3 -B tools/package.py research-purchase --output "$HOME/.claude/skills"
```

Type `/research-purchase` followed by your question.
[Claude Code skills](https://code.claude.com/docs/en/skills)

### Claude Chat and Cowork

Build a separate ZIP for each skill you want to enable in your Claude account.

```sh
skill=research-purchase
out=$(mktemp -d)
python3 -B tools/package.py "$skill" --output "$out"
python3 -B -m zipfile -c "$out/$skill.zip" "$out/$skill"
printf '%s\n' "$out/$skill.zip"
```

Upload the printed ZIP through **Plugins → Add → Upload plugin**. In the
**Customize** layout, use **Skills → + → Create skill → Upload a skill**.
Enable the skill and make sure code execution is available in your account.
[Claude skill setup](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

_Client instructions checked against the linked documentation on 13 December 2026._

## Evidence and privacy

- You decide which requirements are mandatory and which candidates to remove
  or restore. Coverage describes the sources checked. A high percentage alone
  never ends discovery.
- Ask for a chat answer if you only need a quick check. Live searches and
  independent reviewers depend on the tools and permissions in your client.
- For a longer project, keep one current table and a history of decisions.
  The HTML includes the underlying data, even for hidden rows. Review it before
  sharing. Browser display settings stay local.
- Local project writes require POSIX file locking. The modular format supports
  new projects and does not migrate older phase-based purchases.

## Development

Run the tests from the repository root.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
```

See the [maintenance guide](references/skill-maintenance.md),
[evidence format](working-rules.md), and [table controls](presentation.md).

Licensed under [Apache 2.0](LICENSE).
