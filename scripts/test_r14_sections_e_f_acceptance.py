"""R14 -- sections E and F: the documents the buyer is left holding, and what they cost.

Section E is about the output: a card he can check, a filter he can actually use,
a page he can find, and a page that is not quietly older than the data under it.
Section F is about the price of the work and the hygiene afterwards.

E4 asked for a fact before a rule, and the fact is in
`TheFinalPageWasNeverRebuilt`: on the third pilot's run folder every derived page
predates its own source note. Not a sync, not a cache -- the process. So the rule
the plan makes conditional is warranted, and it is built.

What is enforced and what rests on instruction is stated per class, because the
last three section audits each caught an item labelled enforced that was not.
F3 is the sharpest case and it is labelled honestly: nothing in it is enforced.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from _pipeline_acceptance import (
    REAL_PROJECT_ENV, SCRIPTS, TABLE_OUTPUT, notes_with, pipeline_measurement,
    project_notes, real_agent_workspace_path, real_project_path, write_notes,
)

SKILL = SCRIPTS.parent
TEMPLATES = SKILL / "assets" / "project-templates"


def _written(notes: dict[str, str]) -> Path:
    return write_notes(notes, Path(tempfile.mkdtemp()))


def _note_holding(notes: dict[str, str], token: str) -> str:
    return next(name for name, text in notes.items() if token in text)


AVAILABILITY_PROBE = """
const K='availability';
// The denominator is the slice the buyer is actually looking at, not every row
// ever collected: the third pilot's own project starts with 106 of 204 already
// discarded by him, and counting against 204 would answer a question nobody
// asked.
function visible(){for(const k in filt)delete filt[k];return ROWS.filter(pass).length;}
const base=visible();
// R16 / E6-4: driven through the page's own change handler rather than by
// calling `setSelection` directly. The probe used to make `addEventListener` a
// no-op, so the click and change paths of every control were unexercised --
// which is the exact class of defect two rounds shipped. Ticking a checkbox is
// now what this measurement does.
function hiddenWhenChoosing(values){
  for(const k in filt)delete filt[k];
  render();
  // R17-5.1 moved the value panel out of the header cell to body level, because
  // inside it the buyer could not see it at all: two ancestors clipped it. The
  // control is the same control and this asks it the same question; what moved
  // is which element the page listens on.
  openPanel(K);
  values.forEach(v=>fire('vfhost','change',{vfv:K},{value:v,checked:true}));
  const shown=ROWS.filter(pass).length;
  for(const k in filt)delete filt[k];
  return base - shown;
}
const counts=valueCounts(K);
const values=[...counts.keys()];
const both=values.slice(0,2);
// A value named outright rather than "whichever happens to be commonest", so the
// number means the same thing over both inputs. This is the state the buyer
// wanted to hold together with another one.
const IN_STOCK='in stock';
const out={
  rows: base,
  values: values.length,
  // What the filter turns away when the buyer can name only one state -- which
  // is what the single-choice control left him with.
  hidden_choosing_one: hiddenWhenChoosing([IN_STOCK]),
  hidden_choosing_two: hiddenWhenChoosing(both),
  hidden_choosing_all: hiddenWhenChoosing(values),
  has_panel: false,
  has_select_all: false,
};
render();
openPanel(K);
const head=String(el('vfhost').innerHTML||'');
out.has_panel = head.indexOf('data-vfv="'+K+'"')>=0;
out.has_select_all = head.indexOf('data-vfall="'+K+'"')>=0;
// The panel may no longer be drawn inside the scrolling header cell: that is
// the whole of R17-5.1, and a page that put it back would pass everything else
// here while showing the buyer nothing.
out.panel_not_in_header = String(el('th').innerHTML||'').indexOf('data-vfv=')<0;
JSON.stringify(out);
"""


class TheFinalPageWasNeverRebuilt(unittest.TestCase):
    """E4's fact, established before its rule.

    Three causes were possible and nobody knew which: an unsynced file, a cached
    browser copy, or a page genuinely never rebuilt. The run folder answers it.
    A sync makes a file *newer*; a cache explains what a screen showed, not what
    the disk holds; and neither produces a folder where every derived page
    predates its own source. The evidence is recorded here as numbers rather
    than as a sentence, so a later round can re-run it.
    """

    def test_the_stamp_carries_a_time_and_what_it_was_built_from(self) -> None:
        from build_category_table import DERIVED_FROM, source_digest

        # A digest, not a modification time -- because an mtime is exactly what a
        # sync rewrites, and telling the three causes apart is the whole problem.
        first = source_digest({"a.md": "<!-- research-purchase:id=inventory -->\nrows\n"})
        second = source_digest({"a.md": "<!-- research-purchase:id=inventory -->\nrows!\n"})
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("sha256:"))
        self.assertIn("inventory", DERIVED_FROM)
        self.assertIn("shortlist", DERIVED_FROM)

    def test_a_page_built_from_data_that_has_moved_on_says_so(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        project = _written(notes)
        self._build(project)
        self.assertEqual(self._report(project)["stale_generated_views"], [])
        inventory = _note_holding(notes, "research-purchase:id=inventory")
        (project / inventory).write_text(
            notes[inventory] + "\n<!-- a later correction -->\n", encoding="utf-8"
        )
        report = self._report(project)
        self.assertEqual(report["stale_generated_views"], [TABLE_OUTPUT])
        self.assertIn(f"generated-view-stale:{TABLE_OUTPUT}", report["issues"])

    def _build(self, project: Path) -> None:
        subprocess.run(
            ["python3", str(SCRIPTS / "build_category_table.py"), "--project",
             str(project), "--output", TABLE_OUTPUT, "--force",
             "--allow-untranslated"],
            capture_output=True, text=True, check=True,
        )

    def _report(self, project: Path) -> dict:
        result = subprocess.run(
            ["python3", str(SCRIPTS / "validate_project.py"), str(project),
             "--profile", "standard", "--agent-mode", "single-pass"],
            capture_output=True, text=True,
        )
        return json.loads(result.stdout)

    def test_the_page_shows_the_buyer_when_it_was_built(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _buyer_page_probe import run_page

        project = _written(project_notes(real_project_path()))
        self._build(project)
        seen = run_page(
            project / TABLE_OUTPUT,
            "render();JSON.stringify({stamp:el('asof').textContent,"
            "built:DATA.built_at,digest:DATA.source_digest});",
        )
        # A date could not have answered the question; the stamp carries a time.
        self.assertRegex(seen["built"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertIn(seen["built"], seen["stamp"])
        self.assertTrue(seen["digest"].startswith("sha256:"))


class AColumnFilterHoldsMoreThanOneValue(unittest.TestCase):
    """E2. Enforced by the page itself, and measured by running it.

    The buyer had `in UA` and `in UA, in stock` in one column and could hold only
    one of them. Two rounds shipped JavaScript defects here because nothing ever
    executed this code, so this is measured through the page, not read out of it.
    """

    def test_the_control_is_a_checkbox_panel_with_counts_and_select_all(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        pipeline_measurement(
            "a column filter holds more than one value at once",
            entry_point="build_category_table.py --page",
            project=str(real_project_path()), real_project=True,
            given=notes,
            mutated=notes_with(
                notes,
                # A third availability state, recorded the way the sources
                # actually record one: an offer that exists but is not in stock.
                {"| accessible | in-stock | 2026-08-14 |":
                 "| accessible | to-order | 2026-08-14 |"},
            ),
            mutation=(
                "a third availability state in the column -- an offer that exists "
                "but is not held in stock, which is the state the buyer was "
                "looking at when he wanted `in UA` and `in UA, in stock` at the "
                "same time. With one checkbox per column that selection could not "
                "be expressed at all, and the rows in the third state were simply "
                "turned away"
            ),
            rows_seen=("rows",),
            rows_fired_on=("hidden_choosing_one",),
            probe=AVAILABILITY_PROBE,
        )

    def test_choosing_both_values_keeps_more_rows_than_choosing_one(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import page_over

        seen = page_over(project_notes(real_project_path()), AVAILABILITY_PROBE)
        self.assertTrue(seen["has_panel"])
        self.assertTrue(seen["has_select_all"])
        self.assertGreaterEqual(seen["values"], 2)
        # The buyer's whole complaint in three numbers.
        self.assertLess(seen["hidden_choosing_two"], seen["hidden_choosing_one"])
        # Selecting every value the slice holds turns nothing away. That is the
        # promise a single-choice control could not make.
        self.assertEqual(seen["hidden_choosing_all"], 0)


class EveryGeneratedPageIsReachableAndLinksBack(unittest.TestCase):
    """E3. Enforced by a reader, both directions."""

    def test_a_page_no_note_points_at_is_refused(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = dict(project_notes(real_project_path()))
        market = "20 — Market overview.md"
        notes[market] = "<!-- research-purchase:id=user-market-overview -->\n# overview\n"
        pipeline_measurement(
            "a generated page is reachable from a note and links back",
            entry_point="validate_project.py --gate intake-review",
            project=str(real_project_path()), real_project=True,
            given=self._built(notes),
            mutated=self._unlinked(self._built(notes), market),
            mutation=(
                "the wiki-link struck out of the note the page belongs to after "
                "the build wrote it. R15-F8 made the builder write that link "
                "itself, so the input this check refuses is now the one where a "
                "person removed it or the page was made by hand -- which is how "
                "all eleven pages in the third pilot's run folder ended up "
                "linked from no note at all"
            ),
            rows_seen=("generated_views",),
            rows_fired_on=("generated_views_not_linked_from_a_note",),
        )

    def _unlinked(self, project: Path, note: str) -> Path:
        """The link the build just wrote, taken out again."""
        path = project / note
        path.write_text(
            path.read_text(encoding="utf-8").replace(f"[[{TABLE_OUTPUT}]]", ""),
            encoding="utf-8",
        )
        return project

    def _built(self, notes: dict[str, str]) -> Path:
        project = _written(notes)
        subprocess.run(
            ["python3", str(SCRIPTS / "build_category_table.py"), "--project",
             str(project), "--output", TABLE_OUTPUT, "--force",
             "--allow-untranslated"],
            capture_output=True, text=True, check=True,
        )
        return project

    def test_the_page_carries_a_link_back_to_its_own_note(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = dict(project_notes(real_project_path()))
        market = "20 — Market overview.md"
        notes[market] = "<!-- research-purchase:id=user-market-overview -->\n# overview\n"
        project = self._built(notes)
        page = (project / TABLE_OUTPUT).read_text(encoding="utf-8")
        self.assertIn(f"research-purchase:view-back-link={market} -->", page)
        self.assertIn("<a href=", page)
        # R15-F8: and the forward half, which the package used to leave to a
        # person -- the half the plan records as done by hand and not always.
        self.assertIn(
            f"[[{TABLE_OUTPUT}]]", (project / market).read_text(encoding="utf-8")
        )


class TheSearchBudgetHasAUnit(unittest.TestCase):
    """F1. Enforced by a reader, from the moment a depth is chosen.

    The unit is the whole item. "10-15 at the top maximum" was a total to one
    reader and a per-item allowance to the other, and both were right, because
    the skill had no unit at all. A bigger number would not have helped.
    """

    def test_the_third_pilot_named_no_budget_in_any_unit(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import intake_gate_over

        report = intake_gate_over(real_project_path())
        self.assertIn("research-budget-not-named-before-spending", report["gate_issues"])

    def test_the_total_has_to_follow_from_the_objects_and_the_rate(self) -> None:
        from _process_contract import validate_research_budget

        def budget(objects: str, per: str, total: str, before: str = "yes") -> list[str]:
            table = (
                "<!-- research-purchase:section=research-budget -->\n"
                "| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |\n"
                "|---|---|---|---|---|---|\n"
                f"| finalists | {objects} | {per} | {total} | {before} | D-001 |\n"
            )
            return validate_research_budget(table, {"D-001"}, True)[0]

        self.assertEqual(budget("7", "12-17", "84-119"), [])
        # The owner's own example, rounded the way a person writes it.
        self.assertEqual(budget("7", "12-17", "100"), [])
        # A third number nobody chose.
        self.assertIn("research-budget-total-does-not-follow", budget("7", "12-17", "400"))
        self.assertIn(
            "research-budget-not-named-before-spending", budget("7", "12-17", "100", "no")
        )

    def test_a_wider_budget_is_a_decision_and_not_a_redraft(self) -> None:
        from _process_contract import validate_research_budget

        widened = (
            "<!-- research-purchase:section=research-budget -->\n"
            "| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |\n"
            "|---|---|---|---|---|---|\n"
            "| finalists | 7 | 12-17 | 84-119 | yes | D-001 |\n"
            "| finalists | 7 | 20-30 | 140-210 | yes | D-001 |\n"
        )
        # R15-F2/F3: the ledger is keyed on stage AND decision, so the one
        # compliant way to widen -- a wider row with its own new decision -- is
        # accepted, and reusing the old decision is what is refused. In either
        # direction: a narrower budget is a search cut short, and that is models
        # never enumerated.
        self.assertIn(
            "research-budget-changed-without-a-new-decision:finalists:119->210:D-001",
            validate_research_budget(widened, {"D-001"}, True)[0],
        )
        with_its_own = widened.replace(
            "| finalists | 7 | 20-30 | 140-210 | yes | D-001 |",
            "| finalists | 7 | 20-30 | 140-210 | yes | D-002 |",
        )
        self.assertEqual(validate_research_budget(with_its_own, {"D-001", "D-002"}, True)[0], [])
        narrowed = widened.replace(
            "| finalists | 7 | 20-30 | 140-210 | yes | D-001 |",
            "| finalists | 4 | 12-17 | 48-68 | yes | D-001 |",
        )
        self.assertIn(
            "research-budget-changed-without-a-new-decision:finalists:119->68:D-001",
            validate_research_budget(narrowed, {"D-001"}, True)[0],
        )

    def test_the_budget_is_owed_once_a_depth_is_chosen(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        contract = _note_holding(notes, "research-purchase:section=research-depth-plan")
        budget = (
            "<!-- research-purchase:section=research-budget -->\n"
            "| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |\n"
            "|---|---|---|---|---|---|\n"
            "| finalists | 7 | 12-17 | 84-119 | yes | D-012 |\n\n"
        )
        marker = "<!-- research-purchase:section=requirements -->"
        pipeline_measurement(
            "the search budget is named in a unit before it is spent",
            entry_point="validate_project.py --gate intake-review",
            project=str(real_project_path()), real_project=True,
            given=_written(
                {**notes, contract: notes[contract].replace(marker, budget + marker, 1)}
            ),
            mutated=real_project_path(),
            mutation=(
                "the project as the third pilot actually left it: a depth chosen, "
                "the research done, and no budget recorded in any unit anywhere. "
                "That is the state in which 'ten to fifteen' meant a total to one "
                "party and a per-item allowance to the other, and neither was wrong"
            ),
            rows_seen=("gate_details", "criterion_strength_rows"),
            rows_fired_on=("gate_issues",),
        )


class AFinalistCardCarriesItsEvidence(unittest.TestCase):
    """E1. Enforced by a reader: the slots, and the index behind them.

    The buyer likes the format and the brevity and that stays. What he could not
    do was check anything: a card said a tent was praised and nothing said by
    whom, where, or when.
    """

    def test_the_three_evidence_blocks_are_required_slots(self) -> None:
        from _finalists import REQUIRED_SLOTS

        for slot in ("reviews-found", "owner-reports", "shown-versus-said"):
            with self.subTest(slot=slot):
                self.assertIn(slot, REQUIRED_SLOTS)
        card = (TEMPLATES / "user" / "40 — Finalist cards.md").read_text(encoding="utf-8")
        self.assertIn("looked, did not find", card)

    def test_a_source_without_link_channel_or_date_is_refused(self) -> None:
        from _finalists import validate_evidence_index

        def index(rows: str) -> list[str]:
            return validate_evidence_index(
                "<!-- research-purchase:section=finalist-evidence -->\n"
                "| Model key | Kind | Link | Channel | Date | Shown or said |\n"
                "|---|---|---|---|---|---|\n" + rows,
                ["Tramp Rock 4"],
            )[0]

        self.assertEqual(
            index("| Tramp Rock 4 | review | https://y/1 | Turist UA | 2025-06-02 | shown |\n"),
            [],
        )
        # "Looked, did not find" is a complete answer and owes no link.
        self.assertEqual(
            index("| Tramp Rock 4 | looked-not-found | | YouTube, three shops | 2026-08-19 | |\n"),
            [],
        )
        # A conclusion the buyer cannot walk back to its source is the thing this
        # refuses.
        self.assertIn(
            "finalist-evidence-row-incomplete:Tramp Rock 4",
            index("| Tramp Rock 4 | review | | | | shown |\n"),
        )
        self.assertIn("finalist-evidence-missing:Tramp Rock 4", index(""))

    def test_the_index_is_measured_through_the_gate(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_agent_workspace_path())
        technical = _note_holding(notes, "research-purchase:id=finalists")
        buyer = {"40 — Finalist cards.md": "<!-- research-purchase:id=user-finalists -->\n# cards\n"}
        table = (
            "\n<!-- research-purchase:section=finalist-evidence -->\n"
            "| Model key | Kind | Link | Channel | Date | Shown or said |\n"
            "|---|---|---|---|---|---|\n"
            "| Tramp Rock 4 | review | %s | Turist UA | 2025-06-02 | shown |\n"
        )
        pipeline_measurement(
            "a finalist card's conclusions can be walked back to their sources",
            entry_point="validate_project.py --gate finalist-research",
            project=(
                "the third pilot's own finalist record with an evidence index "
                "written into it and the buyer-facing finalist note it never "
                "produced supplied, because the gate stops on that absence first"
            ),
            real_project=False,
            given=_written({**notes, **buyer, technical: notes[technical] + table % "https://y/1"}),
            mutated=_written({**notes, **buyer, technical: notes[technical] + table % ""}),
            mutation=(
                "the review kept and its link struck out. The card still says the "
                "tent was praised; nobody can now find who said it, on what "
                "channel, or when, which is the card the third pilot shipped"
            ),
            rows_seen=("gate_details", "evidence_rows"),
            rows_fired_on=("gate_details", "evidence_rows_incomplete"),
        )


class CleaningUpIsListedBeforeItIsDone(unittest.TestCase):
    """F2. Enforced in the tool: there is no flag that deletes without a decision."""

    def _project(self) -> Path:
        root = Path(tempfile.mkdtemp()) / "run"
        (root / "_old").mkdir(parents=True)
        (root / "_old" / "draft.sh").write_text("echo old\n", encoding="utf-8")
        (root / "build.log").write_text("...\n", encoding="utf-8")
        (root / ".DS_Store").write_text("x", encoding="utf-8")
        (root / "10 — Notes.md").write_text(
            "<!-- research-purchase:id=state -->\n[[30 — Table.html]]\n", encoding="utf-8"
        )
        # R15-F9: deletion is authorised by a decision that exists, so the
        # fixture carries the log that records one.
        (root / "02 — Decision log.md").write_text(
            "<!-- research-purchase:id=decision-log -->\n### D-051\nagreed to clear up\n",
            encoding="utf-8",
        )
        (root / "30 — Table.html").write_text("<html></html>", encoding="utf-8")
        (root / "31 — Old table.html").write_text("<html></html>", encoding="utf-8")
        return root

    def _run(self, project: Path, *extra: str) -> dict:
        result = subprocess.run(
            ["python3", str(SCRIPTS / "cleanup_project.py"), "--project", str(project),
             "--json", *extra],
            capture_output=True, text=True,
        )
        return json.loads(result.stdout or result.stderr)

    def test_listing_deletes_nothing(self) -> None:
        project = self._project()
        report = self._run(project)
        self.assertEqual(report["deleted"], [])
        self.assertEqual(report["counts"]["delete"], 3)
        # R15-F10: a canonical record filed in a scratch folder is still a
        # canonical record, and a census does not come back.
        buried = project / "_old" / "12 — Canonical inventory.md"
        buried.write_text(
            "<!-- research-purchase:id=inventory -->\n515 rows\n", encoding="utf-8"
        )
        again = self._run(project)
        verdicts = {item["path"]: item["verdict"] for item in again["files"]}
        self.assertEqual(verdicts["_old/12 — Canonical inventory.md"], "review")
        self.assertEqual(again["counts"]["delete"], 3)
        self.assertTrue((project / "_old" / "draft.sh").exists())
        # The linked page stays; the one no note points at is put to the buyer
        # rather than swept.
        verdicts = {item["path"]: item["verdict"] for item in report["files"]}
        self.assertEqual(verdicts["30 — Table.html"], "stays")
        self.assertEqual(verdicts["31 — Old table.html"], "review")
        self.assertEqual(verdicts["10 — Notes.md"], "stays")

    def test_deleting_needs_a_decision_that_names_itself(self) -> None:
        project = self._project()
        refused = self._run(project, "--confirm", "yes")
        self.assertIn("decision ID", refused.get("error", ""))
        self.assertTrue((project / "build.log").exists())
        # R15-F9: the shape of an identifier is not the existence of a decision.
        invented = self._run(project, "--confirm", "D-000")
        self.assertIn("not a decision recorded", invented.get("error", ""))
        self.assertTrue((project / "build.log").exists())
        done = self._run(project, "--confirm", "D-051")
        self.assertEqual(len(done["deleted"]), 3)
        self.assertFalse((project / "build.log").exists())
        # Nothing outside the delete list is touched, ever.
        self.assertTrue((project / "31 — Old table.html").exists())
        self.assertTrue((project / "10 — Notes.md").exists())


class ProposeThenDo(unittest.TestCase):
    """F3, and the label is the point.

    **Nothing here is enforced.** The behaviour -- naming the intended action and
    waiting -- leaves no artefact for a reader to find, and whether a given
    sentence was permission is a judgement no regex should make. What ships is a
    rule in `SKILL.md` and a warning that names candidates for a person to read.
    """

    def test_a_softener_is_not_a_condition(self) -> None:
        from _decision_provenance import is_conditional_user_words

        # The third pilot's D-030: a decision wearing a polite prefix. A first
        # draft of this rule flagged it, which is R13's lesson arriving again.
        self.assertFalse(
            # "Ya dumayu nam mozhna ne braty tambur" -- I think we can leave out
            # the vestibule. Escaped, because this file ships in English.
            is_conditional_user_words("\u042f \u0434\u0443\u043c\u0430\u044e \u043d\u0430\u043c \u043c\u043e\u0436\u043d\u0430 \u043d\u0435 \u0431\u0440\u0430\u0442\u0438 \u0442\u0430\u043c\u0431\u0443\u0440")
        )
        self.assertFalse(is_conditional_user_words("I think we drop the vestibule"))
        # D-042: the statement is suspended, not softened.
        self.assertTrue(
            # "Ya b mabut vybyrav dali" -- I would probably go on choosing.
            is_conditional_user_words("\u042f \u0431 \u043c\u0430\u0431\u0443\u0442\u044c \u0432\u0438\u0431\u0438\u0440\u0430\u0432 \u0434\u0430\u043b\u0456")
        )
        self.assertTrue(is_conditional_user_words("maybe we could look at aluminium"))

    def test_it_names_and_does_not_refuse(self) -> None:
        from _decision_provenance import validate_decision_authority

        log = (
            "### D-001\n<!-- research-purchase:field=user-words -->\n"
            "- User's words: maybe we could look at aluminium poles\n"
        )
        report = validate_decision_authority(log)
        self.assertTrue(report["valid"])
        self.assertEqual(report["issues"], [])
        self.assertEqual(
            report["warnings"], ["decision-authority-may-be-conditional:D-001"]
        )

    def test_the_rule_itself_is_written_where_the_agent_reads_it(self) -> None:
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("before changing", skill.lower())
        self.assertIn("not permission", skill.lower())

    def test_the_real_project_names_one_decision_and_not_the_other(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _pipeline_acceptance import intake_gate_over

        named = [
            warning for warning in intake_gate_over(real_project_path())["gate_warnings"]
            if warning.startswith("decision-authority-may-be-conditional:")
        ]
        self.assertEqual(named, ["decision-authority-may-be-conditional:D-042"])


class TheTemplatesOwnDefaultIsStillTheInputTheseChecksMeet(unittest.TestCase):
    """The lesson that has now bitten four sections running.

    D4 slept on exactly this in the last round: it keyed on a marker being
    absent, and the template ships the marker with an empty table. So each rule
    here keys on the thing that makes it owed -- a depth chosen, a page built, a
    finalist recorded -- and a project that has done none of those yet is refused
    for none of them.
    """

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp()) / "fresh"
        subprocess.run(
            ["python3", str(SCRIPTS / "init_project.py"), "--path", str(self.root),
             "--name", "Template default", "--user-language", "uk",
             "--profile", "standard", "--agent-mode", "single-pass"],
            check=True, capture_output=True,
        )
        self.workspace = next(self.root.glob("*Agent workspace*"))

    def _gate(self, gate: str) -> dict:
        result = subprocess.run(
            ["python3", str(SCRIPTS / "validate_project.py"), str(self.workspace),
             "--profile", "standard", "--agent-mode", "single-pass", "--gate", gate],
            capture_output=True, text=True,
        )
        return json.loads(result.stdout)

    def test_a_project_that_has_spent_nothing_is_refused_for_nothing_new(self) -> None:
        new_rules = {
            "research-budget-not-named-before-spending",
            "research-budget-header-invalid",
            "research-budget-total-does-not-follow",
            "generated-view-stale",
            "generated-view-not-linked-from-a-note",
            "finalist-evidence-missing",
            "finalist-evidence-row-incomplete",
            "finalist-evidence-header-invalid",
        }
        for gate in ("intake-review", "process-review", "finalist-research"):
            report = self._gate(gate)
            fired = {item.split(":", 1)[0] for item in report["gate_issues"]}
            fired |= {item.split(":", 1)[0] for item in report["issues"]}
            with self.subTest(gate=gate):
                self.assertEqual(fired & new_rules, set())

    def test_every_section_this_round_ships_is_in_the_template(self) -> None:
        contract = next(self.workspace.glob("*Decision contract*")).read_text(
            encoding="utf-8"
        )
        self.assertIn("research-purchase:section=research-budget -->", contract)
        finalists = next(self.workspace.glob("*Finalist research*")).read_text(
            encoding="utf-8"
        )
        self.assertIn("research-purchase:section=finalist-evidence -->", finalists)

    def test_a_budget_is_owed_the_moment_a_depth_is_chosen(self) -> None:
        """And this is the half that must not sleep: the empty table alone is a
        warning, the empty table plus a chosen depth is a refusal."""
        from _process_contract import validate_research_budget

        empty = (
            "<!-- research-purchase:section=research-budget -->\n"
            "| Stage | Objects | Sources per object | Total | Named before spending | Decision ID |\n"
            "|---|---|---|---|---|---|\n"
        )
        self.assertEqual(validate_research_budget(empty, set(), False)[1],
                         ["research-budget-absent"])
        self.assertEqual(validate_research_budget(empty, set(), True)[0],
                         ["research-budget-not-named-before-spending"])


class TheR15AuditFixes(unittest.TestCase):
    """Ten findings from the E+F audit, two of them losing models."""

    def test_f1_the_evidence_index_refuses_once_a_finalist_exists(self) -> None:
        """The finding that is about me rather than the code.

        This round wrote "a rule that keys on absence sleeps on every project
        made from it" over F1's budget check, and then keyed E1 on absence in
        the same round. Both readers now key on the resource: a finalist
        recorded is an index owed.
        """
        from _choice_semantics import validate_finalist_availability
        from _finalists import validate_evidence_index

        for reader in (validate_evidence_index, validate_finalist_availability):
            with self.subTest(reader=reader.__name__):
                issues, warnings, _details = reader("", ["Tramp-Rock-4"])
                self.assertEqual(warnings, [])
                self.assertEqual(len(issues), 1)
                self.assertIn("Tramp-Rock-4", issues[0])
                # Nothing recorded yet owes nothing.
                issues, warnings, _details = reader("", [])
                self.assertEqual(issues, [])
                self.assertEqual(len(warnings), 1)

    def test_f1_it_bites_on_the_pilots_own_twelve_finalists(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _coverage_rules import parse_markdown_table_after_marker
        from _finalists import validate_evidence_index

        notes = project_notes(real_project_path())
        technical = notes[_note_holding(notes, "research-purchase:id=finalists")]
        keys = [
            row[0].strip()
            for row in parse_markdown_table_after_marker(technical, "finalist-records")
            if len(row) == 12
        ]
        self.assertEqual(len(keys), 12)
        issues, warnings, _details = validate_evidence_index(technical, keys)
        self.assertEqual(warnings, [])
        self.assertEqual(len(issues), 1)
        # Including the tent he bought.
        self.assertIn("Pinguin-Campus-4-Duralu", issues[0])

    def test_f7_the_header_the_template_asks_for_is_the_one_the_reader_reads(self) -> None:
        from _choice_semantics import validate_finalist_availability
        from _finalists import validate_evidence_index

        template = (TEMPLATES / "40 — Finalist research.md").read_text(encoding="utf-8")
        self.assertIn("| Model key | Kind | Link | Channel | Date | Shown or said |", template)
        self.assertIn(
            "| Model key | Channel readiness | What was checked | What the buyer can check |",
            template,
        )
        # An agent writing exactly what the template asks is accepted, on the
        # identifier the finalist records actually use.
        evidence = (
            "<!-- research-purchase:section=finalist-evidence -->\n"
            "| Model key | Kind | Link | Channel | Date | Shown or said |\n"
            "|---|---|---|---|---|---|\n"
            "| Tramp-Rock-4 | review | https://y/1 | Turist UA | 2025-06-02 | shown |\n"
        )
        self.assertEqual(validate_evidence_index(evidence, ["Tramp-Rock-4"])[0], [])
        availability = (
            "<!-- research-purchase:section=finalist-availability -->\n"
            "| Model key | Channel readiness | What was checked | What the buyer can check |\n"
            "|---|---|---|---|\n"
            "| Tramp-Rock-4 | ready | two shops list stock | |\n"
        )
        self.assertEqual(
            validate_finalist_availability(availability, ["Tramp-Rock-4"])[0], []
        )

    def test_f4_the_two_silent_fields_are_named_where_a_reader_looks(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        project = _written(notes)
        (project / "90 — By hand.html").write_text(
            "<!-- research-purchase:view=category-fact-table -->\n<html>hand</html>",
            encoding="utf-8",
        )
        report = json.loads(
            subprocess.run(
                ["python3", str(SCRIPTS / "validate_project.py"), str(project),
                 "--profile", "standard", "--agent-mode", "single-pass"],
                capture_output=True, text=True,
            ).stdout
        )
        named = " ".join(report["structure_warnings"])
        self.assertIn("generated-view-unstamped:90 — By hand.html", named)
        self.assertIn("generated-view-without-a-link-back:90 — By hand.html", named)

    def test_f4_there_is_a_command_that_rebuilds_every_derived_page(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        notes = project_notes(real_project_path())
        project = _written(notes)
        for name in (TABLE_OUTPUT, "41 — Second view.html"):
            subprocess.run(
                ["python3", str(SCRIPTS / "build_category_table.py"), "--project",
                 str(project), "--output", name, "--force",
                 "--allow-untranslated"],
                capture_output=True, text=True, check=True,
            )
        (project / "90 — By hand.html").write_text(
            "<!-- research-purchase:view=category-fact-table -->\n<html>hand</html>",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["python3", str(SCRIPTS / "build_category_table.py"), "--project",
             str(project), "--rebuild-all", "--allow-untranslated"],
            capture_output=True, text=True, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["rebuilt"], [TABLE_OUTPUT, "41 — Second view.html"])
        # A page nobody can rebuild is the finding, not a silence.
        self.assertEqual(report["cannot_rebuild"], ["90 — By hand.html"])
        self.assertIn("nothing here can rebuild it", result.stderr)

    def test_f5_the_finalists_note_is_one_of_a_pages_sources(self) -> None:
        from build_category_table import DERIVED_FROM, source_digest

        self.assertIn("finalists", DERIVED_FROM)
        self.assertIn("purchase-plan", DERIVED_FROM)
        before = source_digest({"a.md": "<!-- research-purchase:id=finalists -->\nA\n"})
        after = source_digest({"a.md": "<!-- research-purchase:id=finalists -->\nB\n"})
        self.assertNotEqual(before, after)

    def test_f6_eleven_of_eleven_not_eight_of_eight(self) -> None:
        """Our own number, corrected in the three files that carried it.

        R14 compared only the E2-E5 layer and read the four finalist pages as
        fresh -- which was this package's own `DERIVED_FROM` gap showing up
        inside the measurement built to expose it. The two defects were one
        mistake in two places.
        """
        for path in (
            SCRIPTS / "build_category_table.py",
            SCRIPTS / "validate_project.py",
            SKILL / "references" / "project-structure.md",
        ):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotIn("every one of eight derived pages", text)
        reference = (SKILL / "references" / "project-structure.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("all eleven", reference)
        # And the cache is excluded only as a cause of the file times.
        self.assertIn("never of what the buyer saw", reference)
        # The argument that needs no clock at all.
        self.assertIn("which is current", reference)

    def test_e6_4_the_probe_registers_and_runs_the_pages_handlers(self) -> None:
        """The stand this package tests its buyer page with, made to press things.

        `addEventListener` was a no-op, so no control's click or change path was
        ever executed -- and those are the paths two rounds shipped broken. This
        drives the shipped multi-select through the page's own handlers and
        reads what the page did, which is the only way that wiring is proved.
        """
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from _buyer_page_probe import node_available, run_page

        if not node_available():
            self.skipTest("needs node")
        project = _written(project_notes(real_project_path()))
        subprocess.run(
            ["python3", str(SCRIPTS / "build_category_table.py"), "--project",
             str(project), "--output", TABLE_OUTPUT, "--force",
             "--allow-untranslated"],
            capture_output=True, text=True, check=True,
        )
        seen = run_page(project / TABLE_OUTPUT, """
render();
const K='availability';
const shown=()=>ROWS.filter(pass).length;
const out={registered:Object.keys(document.getElementById('th')._listeners).sort()};
out.before=shown();
const vals=[...valueCounts(K).keys()];
openPanel(K);
fire('vfhost','click',{vfall:K});                                out.select_all=shown();
fire('vfhost','change',{vfv:K},{value:vals[0],checked:false});    out.untick_one=shown();
fire('vfhost','change',{vfv:K},{value:vals[0],checked:true});     out.retick=shown();
fire('vfhost','click',{vfnone:K});                               out.clear_all=shown();
JSON.stringify(out);
""")
        # The handlers exist and were reached.
        self.assertIn("change", seen["registered"])
        self.assertIn("click", seen["registered"])
        # And pressing them changed what the buyer sees. Select-all over the
        # slice turns nothing away; unticking the commonest value does.
        self.assertEqual(seen["select_all"], seen["before"])
        self.assertLess(seen["untick_one"], seen["before"])
        self.assertEqual(seen["retick"], seen["before"])
        self.assertEqual(seen["clear_all"], seen["before"])

    def test_e6_4_a_no_op_listener_could_not_pass_that_test(self) -> None:
        """The guard for the guard: the shim must keep what it is handed."""
        from _buyer_page_probe import HARNESS

        self.assertIn("addEventListener(type,fn){", HARNESS)
        self.assertNotIn("addEventListener(){}", HARNESS.split("const document=")[0])

    def test_f8_the_builder_writes_the_link_the_buyer_follows(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")
        from build_category_table import link_from_note

        notes = dict(project_notes(real_project_path()))
        market = "20 — Market overview.md"
        notes[market] = "<!-- research-purchase:id=user-market-overview -->\n# overview\n"
        project = _written(notes)
        self.assertEqual(link_from_note(project, market, TABLE_OUTPUT), market)
        self.assertIn(f"[[{TABLE_OUTPUT}]]", (project / market).read_text(encoding="utf-8"))
        # Idempotent: a rebuild does not add a second one.
        self.assertEqual(link_from_note(project, market, TABLE_OUTPUT), "")
        self.assertEqual(
            (project / market).read_text(encoding="utf-8").count(f"[[{TABLE_OUTPUT}]]"), 1
        )


if __name__ == "__main__":
    unittest.main()
