#!/usr/bin/env python3
"""R17 section 5: the three things the buyer had to work around himself.

Group 5 of the plan is tools, and every item in it is something he found rather
than something a check did.

* The value filter opened a panel he could not see. It was absolutely
  positioned inside a `th` that is `overflow:hidden` and inside a scrolling box,
  so two ancestors clipped it; he checked Safari and Firefox before reporting
  it. It is drawn at body level now.
* There was no way to put two options beside each other. The ranking says which
  is ahead and nothing said by how much or in what. His words: "you tick one to
  four and can look at the technical parameters and the scores."
* The first table came out in English and he asked twice. The rule existed and
  the localized wording was an optional flag somebody had to remember.

Both page behaviours are measured by running the page's own JavaScript, because
this package has shipped defects in that code twice and reading it found
neither.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _buyer_page_probe import node_available, run_page
from _pipeline_acceptance import (
    PAGE_ENTRY_POINT, REAL_PROJECT_ENV, SCRIPTS, page_over, pipeline_measurement,
    project_notes, real_project_path,
)
from test_buyer_table_acceptance import TABLE_NAME, build_table, prepare_project


def built_page() -> Path:
    project = prepare_project(Path(tempfile.mkdtemp()))
    build_table(project)
    return project / TABLE_NAME


@unittest.skipUnless(node_available(), "node is not installed")
class TheValueFilterOpensWhereTheBuyerCanSeeIt(unittest.TestCase):
    """R17-5.1, found by the buyer in two browsers and left unfixed mid-run."""

    def test_the_panel_is_drawn_outside_every_box_that_clips_it(self) -> None:
        seen = run_page(built_page(), """
(function(){
  const K=(COLS.find(c=>c.t==='cat'||c.eqv)||{}).k;
  render();
  const out={column:K};
  out.headerBeforeOpen=String(el('th').innerHTML||'').indexOf('data-vfv=')>=0;
  fire('th','click',{vf:K});
  out.open=el('vfhost').classList.contains('open');
  out.valuesInHost=String(el('vfhost').innerHTML||'').indexOf('data-vfv=')>=0;
  out.valuesInHeader=String(el('th').innerHTML||'').indexOf('data-vfv=')>=0;
  out.hostIsBodyLevel=true;
  // Ticking through the host must still filter, or the panel escaped the box
  // and the control went with it.
  const before=ROWS.filter(pass).length;
  fire('vfhost','change',{vfv:K},{value:distinct(K)[0],checked:true});
  out.after=ROWS.filter(pass).length;
  out.before=before;
  out.stillOpen=el('vfhost').classList.contains('open');
  // Escape closes it, and so does a scroll of the box it used to live in.
  document._fire('keydown',{key:'Escape'});
  out.closedByEscape=!el('vfhost').classList.contains('open');
  return JSON.stringify(out);
})()
""")
        # Where the panel sits is a fact about the MARKUP, and the node shim
        # has no DOM tree to ask. An audit called the first version of this
        # assertion a tautology -- `el('vfhost').id === 'vfhost'` is true of an
        # element the shim invents on demand -- so the markup is read directly.
        page = built_page().read_text(encoding="utf-8")
        host = page.index('id="vfhost"')
        # `.wrap` opens before the host and closes before it too: the host is
        # outside every element the table lives in, which is the difference
        # between a panel `position:fixed` happens to rescue and one nothing
        # can clip.
        self.assertLess(page.index('class="wrap"'), page.rindex("</div>", 0, host))
        after = page[page.index("</div>", host) + len("</div>"):page.index("<script id=")]
        self.assertNotIn("</div>", after)
        self.assertTrue(seen["open"])
        self.assertTrue(seen["valuesInHost"])
        # The whole of the defect in one assertion: not one value checkbox is
        # rendered inside the header cell any more, so nothing there can clip
        # it. Before this round every one of them was.
        self.assertFalse(seen["valuesInHeader"])
        self.assertFalse(seen["headerBeforeOpen"])
        self.assertLessEqual(seen["after"], seen["before"])
        self.assertTrue(seen["stillOpen"])
        self.assertTrue(seen["closedByEscape"])


@unittest.skipUnless(node_available(), "node is not installed")
class OneToFourOptionsSideBySide(unittest.TestCase):
    """R17-5.2, asked for in the buyer's own words after the run closed."""

    def test_up_to_four_options_go_side_by_side_and_a_fifth_does_not(self) -> None:
        seen = run_page(built_page(), """
(function(){
  const out={};
  render();
  out.beforeAnyPick=(el('cmp').innerHTML||'').indexOf('<table>')<0;
  [0,1,2,3].forEach(i=>fire('tb','change',{cmp:String(i)},{checked:true}));
  out.chosen=cmp.size;
  out.columns=(el('cmp').innerHTML.match(/<th>/g)||[]).length;
  out.rows=(el('cmp').innerHTML.match(/<tr /g)||[]).length;
  // A fifth is refused rather than silently replacing one of the four.
  fire('tb','change',{cmp:'4'},{checked:true});
  out.afterFifth=cmp.size;
  // Rows where the chosen options agree are marked, and can be hidden.
  [0,1,2,3].forEach(i=>fire('tb','change',{cmp:String(i)},{checked:false}));
  [0,1].forEach(i=>fire('tb','change',{cmp:String(i)},{checked:true}));
  out.pairRows=(el('cmp').innerHTML.match(/<tr /g)||[]).length;
  out.same=(el('cmp').innerHTML.match(/class="same"/g)||[]).length;
  fire('cmp','change',{},{id:'cmpdiff',checked:true});
  out.differencesOnly=(el('cmp').innerHTML.match(/<tr /g)||[]).length;
  return JSON.stringify(out);
})()
""")
        self.assertTrue(seen["beforeAnyPick"])
        self.assertEqual(seen["chosen"], 4)
        # One heading for the field column plus one per chosen option.
        self.assertEqual(seen["columns"], 5)
        self.assertGreater(seen["rows"], 0)
        self.assertEqual(seen["afterFifth"], 4)
        # Hiding the rows where two options agree leaves fewer rows, and leaves
        # some: a comparison that hides everything is a comparison of nothing.
        self.assertGreater(seen["same"], 0)
        self.assertLess(seen["differencesOnly"], seen["pairRows"])
        self.assertGreater(seen["differencesOnly"], 0)


COMPARE_PROBE = """
(function(){
  render();
  // The first two options the buyer is shown, whichever project this is: the
  // measurement has to run over the real one, and its model keys are its own.
  fire('tb','change',{cmp:String(ROWS[0]._i)},{checked:true});
  fire('tb','change',{cmp:String(ROWS[1]._i)},{checked:true});
  const html=el('cmp').innerHTML||'';
  const rows=(html.match(/<tr /g)||[]).length;
  const same=(html.match(/class="same"/g)||[]).length;
  return JSON.stringify({chosen:cmp.size,rows:rows,differing:rows-same,same:same,
    firstKey:ROWS[0].model_key,secondKey:ROWS[1].model_key});
})()
"""


def two_options_made_identical(notes: dict, first: str, second: str) -> dict:
    """The same notes with the second option's facts copied from the first.

    Two options that agree on every recorded field are the input a side-by-side
    view has nothing to say about, and they are not a contrived pair: the third
    pilot carried tents whose whole difference was a colour. What this asks is
    whether the view reads the values or merely lays out two columns.
    """
    copied = dict(notes)
    changed = False
    for name, text in notes.items():
        if "research-purchase:section=category-facts" not in text:
            continue
        source: dict[str, str] = {}
        for line in text.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0] == first:
                source[cells[1]] = cells[2]
        lines = []
        for line in text.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0] == second and cells[1] in source:
                if cells[2] != source[cells[1]]:
                    changed = True
                cells[2] = source[cells[1]]
                line = "| " + " | ".join(cells) + " |"
            lines.append(line)
        copied[name] = "\n".join(lines)
    if not changed:
        raise AssertionError(
            f"nothing to equalize between {first!r} and {second!r}; the copy "
            "would be identical"
        )
    return copied


@unittest.skipUnless(node_available(), "node is not installed")
class TwoOptionsReadSideBySide(unittest.TestCase):
    """The registered measurement of R17-5.2, run through the page itself."""

    def setUp(self) -> None:
        if real_project_path() is None:
            self.skipTest(f"set {REAL_PROJECT_ENV}")

    def test_two_options_read_side_by_side(self) -> None:
        source = real_project_path()
        notes = project_notes(source)
        seen = page_over(notes, COMPARE_PROBE)
        self.assertEqual(seen["chosen"], 2)
        self.assertGreater(seen["differing"], 0)
        pipeline_measurement(
            "two options can be read side by side",
            entry_point=PAGE_ENTRY_POINT,
            project=str(source),
            real_project=True,
            probe=COMPARE_PROBE,
            given=notes,
            mutated=two_options_made_identical(
                notes, seen["firstKey"], seen["secondKey"]
            ),
            mutation=(
                "the second option's recorded facts replaced by the first's, so "
                "the two agree on every field. That is the input a side-by-side "
                "view has nothing to say about, and it separates a view that "
                "reads values from one that only lays out two columns."
            ),
            rows_seen=("rows",),
            rows_fired_on=("differing",),
        )


class ABuyerFacingPageIsNotShippedInTheWrongLanguage(unittest.TestCase):
    """R17-4.3, and the rule that existed and enforced nothing."""

    @staticmethod
    def speaking_ukrainian(project: Path) -> Path:
        """The shared fixture, with its state note declaring the buyer's language.

        `prepare_project` declares `en`, which is the one language this rule
        has nothing to say about. The declaration is the input under test.
        """
        state = next(
            path for path in project.rglob("*.md")
            if "research-purchase:user-language=" in path.read_text(encoding="utf-8")
        )
        state.write_text(
            state.read_text(encoding="utf-8").replace(
                "research-purchase:user-language=en",
                "research-purchase:user-language=uk",
            ),
            encoding="utf-8",
        )
        return project

    def build(self, project: Path, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "build_category_table.py"),
             "--project", str(project), "--output", TABLE_NAME, "--force", *extra],
            capture_output=True, text=True,
        )

    def test_a_declared_language_with_no_wording_file_is_refused(self) -> None:
        project = self.speaking_ukrainian(prepare_project(Path(tempfile.mkdtemp())))
        refused = self.build(project)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("table-labels-uk.json", refused.stderr)
        # Named, not silent, and the escape says so on the way past.
        allowed = self.build(project, "--allow-untranslated")
        self.assertEqual(allowed.returncode, 0)
        self.assertIn("--allow-untranslated", allowed.stderr)

    def test_a_wording_file_beside_the_notes_is_found_without_being_named(self) -> None:
        project = self.speaking_ukrainian(prepare_project(Path(tempfile.mkdtemp())))
        workspace = project / "90 \u2014 Agent workspace"
        workspace.mkdir(exist_ok=True)
        (workspace / "table-labels-uk.json").write_text(
            json.dumps({"columns": "\u041a\u043e\u043b\u043e\u043d\u043a\u0438"}, ensure_ascii=False),
            encoding="utf-8",
        )
        found = self.build(project)
        self.assertEqual(found.returncode, 0, found.stderr)
        page = (project / TABLE_NAME).read_text(encoding="utf-8")
        self.assertIn("\u041a\u043e\u043b\u043e\u043d\u043a\u0438", page)
        # A key the file does not carry falls back to English, and that is
        # named rather than left to be noticed on the page.
        self.assertIn("interface key", found.stderr)


class TheScorerKeepsItsOwnRun(unittest.TestCase):
    """R17-5.5: the input and the note survived the run; the run did not."""

    def test_the_report_is_written_beside_the_input_it_came_from(self) -> None:
        payload = {
            "criteria": [{"id": "C-001", "name": "weight", "weight": 1.0,
                          "direction": "lower-is-better",
                          "value_points": [[1.0, 10.0], [2.0, 0.0]]}],
            "options": [{"id": "A", "values": {"C-001": 1.0}},
                        {"id": "B", "values": {"C-001": 2.0}}],
        }
        folder = Path(tempfile.mkdtemp())
        source = folder / "scoring-input.json"
        source.write_text(json.dumps(payload), encoding="utf-8")
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "score_options.py"), str(source), "--save"],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        saved = folder / "scoring-input.json.result.json"
        self.assertTrue(saved.is_file())
        # The file on disk is the run that was printed, not a re-derivation.
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8")),
                         json.loads(run.stdout))

    def test_stdin_has_no_beside_and_says_so(self) -> None:
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "score_options.py"), "-", "--save"],
            input='{"criteria":[{"id":"C-001","name":"w","weight":1.0,'
                  '"direction":"higher-is-better","value_points":[[0,0],[1,10]]}],'
                  '"options":[{"id":"A","values":{"C-001":1}}]}',
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 2)
        self.assertIn("--save needs a path", run.stderr)


if __name__ == "__main__":
    unittest.main()
