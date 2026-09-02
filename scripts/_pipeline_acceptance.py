"""How this package is allowed to prove that one of its own checks works.

**The history, told once.**  Three rounds running shipped a check that could not
fire on real data, each under a green suite, each with an acceptance fixture
reshaped so the check would fire: the `not-published` depth check, unreachable in
its own flagship fixture; the line-title detector, firing on 0 of 515 real rows;
the material pass, firing on 0 of 204.  Three more rounds answered with prose --
a citation rule, a zero-reason gate, an open-item ledger -- and each was walked
past in about twenty minutes by an acceptance module that builds the real
project's table and never calls the guard it claims to test.  Then the number
itself was typed: `rows_seen=204` from a test that ran nothing (R2.1),
`payload={"rows": 9999, "fired": 4321}` (R3), and the same two numbers again
through R4's `run=`, a callable validated by `callable()` and tied to the
declared entry point by nothing at all.  Nothing tied the number to the check.

The rules that answer it, and where each lives:

* **every check is measured twice**, over the input as given and over a mutated
  copy of it the test declares to be *the input this check exists to refuse*,
  and the number it is accepted by has to move between them
  (:func:`pipeline_measurement`).  A hollow check cannot produce such a
  mutation; a broken refusal fails the moment its mutation is written.
* **the entry point is run here**, over `given` and `mutated`, by a runner read
  out of :data:`MEASUREMENT_RUNNERS` and keyed by the entry point the
  measurement names.  A measurement hands over inputs and nothing else: no
  `payload` argument, no `run` argument, no way to express a runner at a call
  site at all.
* **one measurement is one check's acceptance**: a mutation, and a pair of
  numbers, may not prove two registered checks.
* **a text rule is swept over the whole real corpus** and the count is asserted
  against :data:`MEASURED_CHECKS` (:func:`_swept_corpus`).  A mutation asks
  whether a rule fires when it should; both times this package was bitten the
  question was whether it fires when it should not.
* a zero on the real input is not an open item: zero as given plus non-zero on
  the mutation is a proof, and zero alone never was.

Kept because it earns its place: the register in :data:`MEASURED_CHECKS`, tied
both ways to `references/project-structure.md`; the refusal of an entry point
this package does not ship; the requirement that a real project be used where one
exists, checked against the project the run was given; :func:`assert_fixture_shapes`;
and :func:`unmeasured_checks`, which names what a run recorded nothing for.

The trap none of it closes, named so nobody walks into it: a mutation chosen to
be easy rather than representative proves nothing, and neither does a check whose
measurement is real and whose subject is imaginary.  `mutation` is where the test
says why its input is the one the check exists to refuse, and no code reads it.
"""



from __future__ import annotations

import inspect
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


SCRIPTS = Path(__file__).resolve().parent

PIPELINE_ACCEPTANCE_RULE = (
    "An acceptance test may not reshape data to satisfy a check's precondition. "
    "Every registered check is measured twice through the same shipped entry "
    "point, which this module runs: over the input as given, and over a mutated "
    "copy of it the test declares to be the input the check exists to refuse. "
    "Both counts are read out of the payloads those runs returned, never written "
    "down by the test author, and the count the check is accepted by has to move "
    "between them. Where a real project of the same kind exists, the input as "
    "given is that project. A check without such a pair fails the suite."
)

# The environment variable that points the suite at a real project.  A real
# project is never bundled -- it is the buyer's own data -- so the measurements
# that need one are runnable rather than notional, and the package says out loud
# which ones did not run.
REAL_PROJECT_ENV = "RESEARCH_PURCHASE_REAL_PROJECT"

# The real project's archived route reports.  They are not inside the project
# directory -- a route report is evidence, kept beside the project, not a managed
# note -- so pointing the suite at the project does not point it at them, and the
# merge is the only shipped entry point that needs them.
#
# R2.1 and R2.2 called this route blocked because the third pilot's archived
# reports fail schema validation.  They do; the package also ships
# `normalize_route_report.py`, whose docstring names this pilot as the case it
# exists for, and after that repair all six reports validate and the merge runs
# the real 524-model census end to end.  The route was never blocked, it was
# unavailable -- a blocked route excuses a check from real data for ever, an
# unavailable one is something the operator can supply.
REAL_ROUTE_REPORTS_ENV = "RESEARCH_PURCHASE_REAL_ROUTE_REPORTS"

# The buyer's own registry of models to look for.  It is not part of a project
# either -- the third pilot recorded `none-exists` at its freeze and the buyer
# wrote the list afterwards -- so the back-test's input has to be supplied the
# same way the route reports are.
REAL_REGISTRY_ENV = "RESEARCH_PURCHASE_REAL_REGISTRY"

# The scoring payload a real run handed the scorer.  It is not a managed note --
# it is the calculation's input, written beside the workspace -- so pointing the
# suite at a project does not point it at one, and the tent pilot never produced
# one at all: its scoring was done before the payload was a file. The motorcycle
# run wrote two, and they are the only real evidence this package has about what
# a criterion table looks like when a live agent fills it in.
REAL_SCORING_INPUT_ENV = "RESEARCH_PURCHASE_REAL_SCORING_INPUT"

# The motorcycle project itself. Two R17 collection checks are about a project
# whose collection went wrong in a way the tent pilot's did not, and a suite
# pointed at one project cannot measure them on the other. Supplied the same way
# the other real artefacts are.
REAL_SECOND_PROJECT_ENV = "RESEARCH_PURCHASE_REAL_SECOND_PROJECT"

# The completed inverter-and-battery project.  It is the first live run whose
# state declares true-independent under the current code, so mode-sensitive
# acceptance must not silently run it as single-pass.
REAL_THIRD_PROJECT_ENV = "RESEARCH_PURCHASE_REAL_THIRD_PROJECT"

# Every measurement any acceptance module records in this process, in order.  A
# test that wants to assert something about the round's own evidence reads it
# from here rather than re-deriving it.
RECORDED: list[dict[str, Any]] = []


class PipelineMeasurementError(AssertionError):
    """Raised when a measurement is not a measurement of the pipeline."""


class FixtureReshapedError(AssertionError):
    """Raised when an acceptance module hands the shared fixture a shape it does not declare."""


def real_project_path() -> Path | None:
    """The complete real project this run was given, or `None`.

    A technical workspace is deliberately not a project root: buyer-facing
    notes live beside it and checks that read the buyer's words cannot run over
    half a project.  Root and flat layouts are both accepted; identity comes
    from document IDs, never a directory name.
    """
    raw = os.environ.get(REAL_PROJECT_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    if not candidate.is_dir():
        return None
    notes = project_notes(candidate)
    has_agent_state = any(
        "research-purchase:id=state" in text for text in notes.values()
    )
    has_user_state = any(
        "research-purchase:id=user-state" in text for text in notes.values()
    )
    return candidate if has_agent_state and has_user_state else None


def real_agent_workspace_path() -> Path | None:
    """The technical workspace inside the complete real project.

    The name and depth are intentionally irrelevant.  The replay pipeline was
    written over the technical notes, while buyer-facing gates need the full
    root, so the two subjects must not share one ambiguous environment value.
    """
    root = real_project_path()
    if root is None:
        return None
    state = []
    inventory = []
    for item in sorted(root.rglob("*.md")):
        text = item.read_text(encoding="utf-8")
        if "research-purchase:id=state" in text:
            state.append(item)
        if "research-purchase:id=inventory" in text:
            inventory.append(item)
    if len(state) != 1 or len(inventory) != 1:
        return None
    if state[0].parent != inventory[0].parent:
        return None
    return state[0].parent


def real_route_reports_path() -> Path | None:
    """The directory of archived route reports this run was given, or `None`."""
    raw = os.environ.get(REAL_ROUTE_REPORTS_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_dir() else None


def real_registry_path() -> Path | None:
    """The reference registry file this run was given, or `None`."""
    raw = os.environ.get(REAL_REGISTRY_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_file() else None


def real_second_project_path() -> Path | None:
    """A second real project this run was given, or `None`."""
    raw = os.environ.get(REAL_SECOND_PROJECT_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_dir() else None


def real_third_project_path() -> Path | None:
    """The completed third purchase project, or `None` when not supplied."""
    raw = os.environ.get(REAL_THIRD_PROJECT_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_dir() else None


def real_scoring_input_path() -> Path | None:
    """The scoring payload from a real run this suite was given, or `None`."""
    raw = os.environ.get(REAL_SCORING_INPUT_ENV, "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_file() else None


def project_notes(source: Path) -> dict[str, str]:
    """Every managed note of a project, by filename.

    The unit a mutation is expressed in.  A real project is the buyer's own
    vault and is never written to by a test, so the input a measurement runs
    over is this dictionary, and the mutated input is a copy of it with an edit.
    """
    root = Path(source)
    return {
        str(item.relative_to(root)): item.read_text(encoding="utf-8")
        for item in sorted(root.rglob("*.md"))
    }


def notes_with(
    notes: Mapping[str, str], replacements: Mapping[str, str]
) -> dict[str, str]:
    """The same notes with these literal substitutions applied.

    A substitution that matches nothing is refused here rather than downstream:
    a mutation that did not happen produces an input identical to the one it was
    supposed to mutate, and the only symptom would be a count that failed to
    move for a reason nobody could see.
    """
    mutated = dict(notes)
    for before, after in replacements.items():
        if not any(before in text for text in mutated.values()):
            raise PipelineMeasurementError(
                f"the mutation replaces {before!r}, which no note of this "
                "project contains; a mutation that does not apply is not a "
                "mutation"
            )
        mutated = {
            name: text.replace(before, after) for name, text in mutated.items()
        }
    return mutated


def write_notes(notes: Mapping[str, str], root: Path) -> Path:
    """Write notes into a scratch directory and return it.

    The only way a shipped entry point may write its generated view: never into
    the project it was given.
    """
    project = Path(root) / "project"
    for name, text in notes.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return project


def copy_project(source: Path, root: Path) -> Path:
    """A scratch copy of a real project's notes."""
    return write_notes(project_notes(source), root)


# --------------------------------------------------------------------------
# The corpus sweep: how often a check's rule fires over *every* cell of every
# table in the real project, rather than the column its author had in mind.
# The negation marker fired on 203 values across 8 of the real table's 21
# columns while its own measurement reported 2, taken on the one column where
# the rule happens to be right.  See :func:`_swept_corpus` for the assertion.
# --------------------------------------------------------------------------
_CORPUS: dict[str, tuple[str, ...]] = {}


def real_corpus_values() -> tuple[str, ...]:
    """Every value of every Markdown table in the real project, header rows apart."""
    source = real_project_path()
    if source is None:
        return ()
    key = str(source.resolve())
    if key in _CORPUS:
        return _CORPUS[key]
    from _semantic_contract import parse_markdown_cells

    values: list[str] = []
    for text in project_notes(source).values():
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not line.strip().startswith("|"):
                continue
            following = lines[index + 1] if index + 1 < len(lines) else ""
            cells = parse_markdown_cells(line)
            if set("".join(cells)) <= set("- :"):
                continue
            # The line above a separator row is the header, and a rule that
            # fires on a column title is measuring the schema, not the data.
            if set(following.replace("|", "").strip()) <= set("- :") and following.strip():
                continue
            values.extend(cell.strip() for cell in cells if cell.strip())
    _CORPUS[key] = tuple(values)
    return _CORPUS[key]


def corpus_hits(rule: "Callable[[str], Any]") -> int:
    """How many values of the real corpus this text rule fires on."""
    return sum(1 for value in real_corpus_values() if rule(value))


# --------------------------------------------------------------------------
# The shipped entry points, as runners.  `pipeline_measurement` runs one twice --
# over the input as given and over the mutated copy -- so the payload it
# measures cannot be written by the test author.
# --------------------------------------------------------------------------
#: Where the buyer's generated page is written inside a scratch project.
TABLE_OUTPUT = "30 — Working table.html"


def _built(notes: Mapping[str, str], then: "Callable[[Path, dict[str, Any]], Any]") -> Any:
    """Run the shipped builder over these notes and hand `then` what it made."""
    import json
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        project = write_notes(notes, Path(raw))
        result = _run_script(
            "build_category_table.py", "--project", str(project),
            "--output", TABLE_OUTPUT, "--force",
            # R17-4.3 made an untranslated buyer page a refusal. These runs are
            # about what the table does with data, not about its wording, and
            # the fixtures they build declare Ukrainian without carrying a
            # wording file. The escape is taken here, once, in the open.
            "--allow-untranslated",
        )
        if result.returncode != 0:
            raise PipelineMeasurementError(
                "build_category_table.py refused this input: "
                f"{result.stderr or result.stdout}"
            )
        return then(project, json.loads(result.stdout))


def table_over(notes: Mapping[str, str]) -> dict[str, Any]:
    """Run `build_category_table.py` over these notes and return its payload."""
    return _built(notes, lambda _project, payload: payload)


def page_over(notes: Mapping[str, str], probe: str) -> dict[str, Any]:
    """Build the buyer's page over these notes and execute `probe` inside it.

    Buyer-facing behaviour is executed, not read: the filter, the search and the
    coverage line are JavaScript, and two rounds shipped defects in them because
    nothing in this package ever ran that code.
    """
    from _buyer_page_probe import run_page

    return _built(
        notes,
        lambda project, _payload: run_page(project / TABLE_OUTPUT, probe),
    )


@dataclass(frozen=True)
class MergeInputs:
    """A prepared project, its route reports and its corrections.

    The fixture half of the merge route.  Preparing an input is an acceptance
    module's job; running the entry point over it is this module's.  Nothing an
    acceptance module puts in here can carry a payload back out.
    """

    project: str
    reports: tuple[str, ...]
    corrections: str = ""


def merge_over(inputs: Any = None) -> dict[str, Any]:
    """Run `merge_route_reports.py` and return its own payload.

    `None`, or a mutation callable, is the real project: the shipped repair tool
    over its archived reports, then the shipped merge, over a scratch copy one
    edit away from it.  A :class:`MergeInputs` is a project some acceptance
    module prepared, merged the same way.
    """
    import tempfile

    if isinstance(inputs, MergeInputs):
        return _merged(
            inputs.project, inputs.reports, corrections=inputs.corrections
        )
    with tempfile.TemporaryDirectory() as raw:
        return real_project_merge(Path(raw), inputs)


def merge_binding_over(inputs: Any = None) -> dict[str, Any]:
    """Run the merge's non-writing Brief ID and route-obligation preflight."""
    import tempfile

    if isinstance(inputs, MergeInputs):
        return _merged(
            inputs.project, inputs.reports, corrections=inputs.corrections,
            binding_only=True,
        )
    with tempfile.TemporaryDirectory() as raw:
        return real_project_merge(
            Path(raw), inputs, corrections=False, binding_only=True
        )


def _merged(
    project: Any, reports: Iterable[Any], *, corrections: str = "",
    accept_dropped_rows: str = "", binding_only: bool = False,
) -> dict[str, Any]:
    """The shipped merge, run as the agent runs it, with its payload read back."""
    import json

    arguments = ["--project", str(project)]
    for path in reports:
        arguments += ["--report", str(path)]
    if binding_only:
        arguments += ["--check-binding-only"]
    if corrections:
        arguments += ["--corrections", str(corrections)]
    if accept_dropped_rows:
        arguments += ["--accept-dropped-rows", accept_dropped_rows]
    result = _run_script("merge_route_reports.py", *arguments)
    if binding_only:
        if result.returncode not in (0, 1):
            raise PipelineMeasurementError(
                f"the merge binding preflight crashed on {str(project)!r}: "
                f"{result.stderr or result.stdout}"
            )
        return json.loads(result.stdout)
    if result.returncode != 0:
        raise PipelineMeasurementError(
            f"the merge refused {str(project)!r}: {result.stderr or result.stdout}"
        )
    payload = json.loads(result.stdout)
    if not payload.get("valid"):
        raise PipelineMeasurementError(f"the merge reported {payload!r}")
    return payload


def replace_literal(
    replacements: Mapping[str, str]
) -> "Callable[[Path, list[str]], None]":
    """A merge mutation: rewrite these literals in the project's managed notes.

    A replacement that matches nothing is refused, so a mutation that silently
    did not happen cannot be mistaken for a check that failed to move.
    """

    def mutate(project: Path, _reports: list[str]) -> None:
        targets = sorted(Path(project).rglob("*.md"))
        for before, after in replacements.items():
            if not any(
                before in path.read_text(encoding="utf-8") for path in targets
            ):
                raise PipelineMeasurementError(
                    f"the mutation replaces {before!r}, which no note of this "
                    "project contains; a mutation that does not apply is not a "
                    "mutation"
                )
            for path in targets:
                path.write_text(
                    path.read_text(encoding="utf-8").replace(before, after),
                    encoding="utf-8",
                )

    return mutate


def rewrite_report_models(
    match: Mapping[str, str], changes: Mapping[str, str]
) -> "Callable[[Path, list[str]], None]":
    """A merge mutation: change fields of every repaired route-report model that matches.

    Expressed against the model's own record rather than against the file's
    text, so a mutation says which row it edits and what about it changes, and
    cannot be defeated by the repair tool's formatting.  A match that finds no
    row is refused.
    """
    import json

    def mutate(_project: Path, reports: list[str]) -> None:
        edited = 0
        for item in reports:
            path = Path(item)
            payload = json.loads(path.read_text(encoding="utf-8"))
            for model in payload.get("models") or ():
                if any(str(model.get(key, "")) != value for key, value in match.items()):
                    continue
                model.update(changes)
                edited += 1
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        if not edited:
            raise PipelineMeasurementError(
                f"the mutation edits every model matching {dict(match)!r} and no "
                "repaired route report holds one; a mutation that does not apply "
                "is not a mutation"
            )

    return mutate


def _gate_over(project: Path, gate: str) -> dict[str, Any]:
    """Run one `validate_project.py --gate` over a project and read its report.

    A non-zero exit is the gate refusing, which is what these checks measure;
    only a crash is refused. R8 turned the phase walk's own crash into a named
    issue, which is why a single gate answers over a real project at all.
    """
    import json

    notes = project_notes(Path(project))
    states = [
        content for content in notes.values()
        if "research-purchase:id=state" in content
    ]
    if len(states) != 1:
        raise PipelineMeasurementError(
            f"{str(project)!r} must carry exactly one research-purchase:id=state "
            f"note; found {len(states)}"
        )
    profile_match = re.findall(r"research-purchase:profile=([a-z]+)", states[0])
    mode_match = re.findall(r"research-purchase:agent-mode=([a-z-]+)", states[0])
    if len(profile_match) != 1 or profile_match[0] not in {"quick", "standard", "full"}:
        raise PipelineMeasurementError(
            f"{str(project)!r} has no single valid embedded artifact profile"
        )
    if len(mode_match) != 1 or mode_match[0] not in {
        "true-independent", "sequential-rederivation", "single-pass",
    }:
        raise PipelineMeasurementError(
            f"{str(project)!r} has no single valid embedded agent mode"
        )
    profile = profile_match[0]
    agent_mode = mode_match[0]

    result = _run_script(
        "validate_project.py", str(project),
        "--profile", profile, "--agent-mode", agent_mode, "--gate", gate,
    )
    if result.returncode not in (0, 1):
        raise PipelineMeasurementError(
            f"validate_project.py crashed on {str(project)!r}: "
            f"{result.stderr or result.stdout}"
        )
    return json.loads(result.stdout)


def intake_gate_over(project: Path) -> dict[str, Any]:
    """Run the E0 intake gate -- what the buyer was asked and how it was recorded."""
    return _gate_over(Path(project), "intake-review")


def brand_gate_over(project: Path) -> dict[str, Any]:
    """Run the E1 brand-enumeration gate -- where looking for models begins."""
    return _gate_over(Path(project), "brand-enumeration")


def process_gate_over(project: Path) -> dict[str, Any]:
    """Run the E4 process-review gate -- what a score means, section C.

    R12: this gate ran the process review alone until this round, while the
    phase walk's own `process-review` also ran scoring readiness. Section C is
    reachable here because the two now answer the same question.
    """
    return _gate_over(Path(project), "process-review")


def narrowing_gate_over(project: Path) -> dict[str, Any]:
    """Run the E5 narrowing-review gate -- what happens to the list, section D."""
    return _gate_over(Path(project), "narrowing-review")


def finalist_gate_over(project: Path) -> dict[str, Any]:
    """Run the finalist-research gate -- the card the buyer actually reads."""
    return _gate_over(Path(project), "finalist-research")


def rewrite_report_surfaces(
    match: Mapping[str, str], changes: Mapping[str, str]
) -> "Callable[[Path, list[str]], None]":
    """A merge mutation: change fields of every repaired route-report surface that matches.

    The sibling of :func:`rewrite_report_models` for the collection-depth
    checks, whose subject is the surface row -- what a catalogue published, what
    its walk admitted, whether it belongs to a maker or a shop -- rather than a
    model.  A match that finds no surface is refused.
    """
    import json

    def mutate(_project: Path, reports: list[str]) -> None:
        edited = 0
        for item in reports:
            path = Path(item)
            payload = json.loads(path.read_text(encoding="utf-8"))
            for surface in payload.get("surfaces") or ():
                if any(str(surface.get(key, "")) != value for key, value in match.items()):
                    continue
                surface.update(changes)
                edited += 1
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        if not edited:
            raise PipelineMeasurementError(
                f"the mutation edits every surface matching {dict(match)!r} and "
                "no repaired route report holds one; a mutation that does not "
                "apply is not a mutation"
            )

    return mutate


def availability_gate_over(project: Path) -> dict[str, Any]:
    """Run `validate_project.py --gate availability-review` over a project.

    The gate that reads what was checked, beside the sentences claiming a check
    happened. Non-zero exit is the gate blocking, which is the thing measured;
    only a crash is refused.
    """
    import json

    result = _run_script(
        "validate_project.py", str(project),
        "--profile", "quick", "--agent-mode", "single-pass",
        "--gate", "availability-review",
    )
    if result.returncode not in (0, 1):
        raise PipelineMeasurementError(
            f"validate_project.py crashed on {str(project)!r}: "
            f"{result.stderr or result.stdout}"
        )
    return json.loads(result.stdout)


def project_report_over(project: Path) -> dict[str, Any]:
    """Run `validate_project.py` over a project and return the whole report.

    No `--gate`: the phase ledger is not a gate, it is the record saying which
    gates were ever asked for. The two checks that read it need the report the
    buyer's agent gets when it validates the project at all. A non-zero exit is
    the project being invalid, which is what these measure; only a crash is
    refused.
    """
    import json

    result = _run_script(
        "validate_project.py", str(project),
        "--profile", "quick", "--agent-mode", "single-pass",
    )
    if result.returncode not in (0, 1):
        raise PipelineMeasurementError(
            f"validate_project.py crashed on {str(project)!r}: "
            f"{result.stderr or result.stdout}"
        )
    return json.loads(result.stdout)


def freeze_gate_over(project: Path) -> dict[str, Any]:
    """Run `validate_project.py --gate inventory-freeze` over a project.

    R4-3: both freeze-gate checks named this script and took their payload from a
    direct library call, while ten other tests in this package ran the same
    script as a subprocess.  `entry_point` is now the command that produced the
    numbers.  A non-zero exit is the gate blocking, which is what these checks
    measure; only a crash is refused.
    """
    import json

    result = _run_script(
        "validate_project.py", str(project),
        "--profile", "quick", "--agent-mode", "single-pass",
        "--gate", "inventory-freeze",
    )
    if result.returncode not in (0, 1):
        raise PipelineMeasurementError(
            f"validate_project.py crashed on {str(project)!r}: "
            f"{result.stderr or result.stdout}"
        )
    return json.loads(result.stdout)


#: The census views this process has already loaded, by real project and view,
#: so repeated back-test measurements do not rebuild the same replay.
_BACKTEST_CENSUS: dict[str, str] = {}


def backtest_over(registry: Any = None) -> dict[str, Any]:
    """Run `backtest_registry.py` over the real project's corrected census.

    `registry` is the list of model names to look for.  The census they are
    looked for in is the saved canonical inventory delivered to the buyer,
    including all accepted corrections.  The archived route reports are also
    repaired and merged without corrections under `raw_replay`; that diagnostic
    describes the pipeline input but is not the measure of the final census.

    R6-3: this script produces the figure the project calls the measure of its
    own goal, and until this round nothing in the suite ran it.
    """
    import json
    import tempfile

    if not isinstance(registry, (list, tuple)) or not registry:
        raise PipelineMeasurementError(
            "a back-test measurement's input is the registry of model names to "
            f"look for; got {type(registry).__name__}"
        )
    source = real_project_path()
    reports = real_route_reports_path()
    if source is None or reports is None:
        raise PipelineMeasurementError(
            f"a real back-test needs {REAL_PROJECT_ENV} and {REAL_ROUTE_REPORTS_ENV}"
        )
    key = f"{source.resolve()}::{reports.resolve()}"

    def final_census() -> str:
        cache_key = f"{key}::final"
        if cache_key not in _BACKTEST_CENSUS:
            workspace = real_agent_workspace_path()
            census = ""
            for note in sorted(workspace.glob("*.md")) if workspace else ():
                text = note.read_text(encoding="utf-8")
                if "research-purchase:section=model-coverage" in text:
                    census = text
                    break
            if not census:
                raise PipelineMeasurementError(
                    "the final project carries no model-coverage census to back-test"
                )
            _BACKTEST_CENSUS[cache_key] = census
        return _BACKTEST_CENSUS[cache_key]

    def raw_replay_census() -> str:
        cache_key = f"{key}::raw-replay"
        if cache_key not in _BACKTEST_CENSUS:
            with tempfile.TemporaryDirectory() as raw:
                payload = real_project_merge(Path(raw), corrections=False)
                project = Path(str(payload["_project"]))
                census = ""
                for note in sorted(project.glob("*.md")):
                    text = note.read_text(encoding="utf-8")
                    if "research-purchase:section=model-coverage" in text:
                        census = text
                        break
                if not census:
                    raise PipelineMeasurementError(
                        "the raw replay carries no model-coverage census to back-test"
                    )
                _BACKTEST_CENSUS[cache_key] = census
        return _BACKTEST_CENSUS[cache_key]

    def run(census: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            inventory = root / "12 - Canonical inventory.md"
            inventory.write_text(census, encoding="utf-8")
            wanted = root / "registry.json"
            wanted.write_text(
                json.dumps(list(registry), ensure_ascii=False), encoding="utf-8"
            )
            result = _run_script(
                "backtest_registry.py",
                "--inventory", str(inventory), "--registry", str(wanted),
            )
            if result.returncode != 0:
                raise PipelineMeasurementError(
                    "the back-test refused this registry: "
                    f"{result.stderr or result.stdout}"
                )
            return json.loads(result.stdout)

    payload = run(final_census())
    payload["census_view"] = "final-corrected"
    raw_replay = run(raw_replay_census())
    raw_replay["census_view"] = "raw-replay"
    raw_replay["diagnostic_only"] = True
    payload["raw_replay"] = raw_replay
    return payload


# --------------------------------------------------------------------------
# Which runner a measurement gets, decided by the entry point it names.  There
# is no runner argument: the three ways this rule was defeated all came through
# one (see the module docstring).  The table is closed, so adding a runner is a
# reviewable edit to this module and a call site cannot express one at all.
# --------------------------------------------------------------------------
#: The entry-point spelling whose runner takes the page probe as well as the
#: input.  `build_category_table.py` builds the page; this runs its JavaScript.
PAGE_ENTRY_POINT = "build_category_table.py --page"
MERGE_BINDING_ENTRY_POINT = "merge_route_reports.py --check-binding-only"

#: `entry point -> (runner, what `given` and `mutated` are for it)`.
def score_over(payload: Any = None) -> dict[str, Any]:
    """Run the shipped scorer over a criterion table and return what it printed.

    The input is the scoring payload itself -- the file a live agent writes and
    hands to `score_options.py` -- because that is the unit these three checks
    are about. The tent pilot produced none; the motorcycle run produced two,
    and they are what `RESEARCH_PURCHASE_REAL_SCORING_INPUT` points at.

    Nothing here reshapes the payload. It is written to a temporary file and the
    shipped script is run over it exactly as the agent runs it, so a number this
    measurement reports is a number the buyer's own run would have printed.
    """
    import json
    import subprocess
    import tempfile

    if payload is None:
        source = real_scoring_input_path()
        if source is None:
            raise PipelineMeasurementError(
                f"a real scoring measurement needs {REAL_SCORING_INPUT_ENV}"
            )
        payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise PipelineMeasurementError(
            "a scoring measurement's input is the scorer's payload; got "
            f"{type(payload).__name__}"
        )
    with tempfile.TemporaryDirectory() as raw:
        path = Path(raw) / "scoring-input.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        finished = subprocess.run(
            [sys.executable, str(SCRIPTS / "score_options.py"), str(path)],
            capture_output=True, text=True,
        )
    if finished.returncode != 0:
        raise PipelineMeasurementError(
            f"score_options.py refused this payload: {finished.stderr.strip()[:400]}"
        )
    return json.loads(finished.stdout)


MEASUREMENT_RUNNERS: "dict[str, tuple[Callable[..., Any], str]]" = {
    "score_options.py": (score_over, "the scorer's payload, or None for the real one"),
    "build_category_table.py": (table_over, "a project's notes, {filename: text}"),
    PAGE_ENTRY_POINT: (page_over, "a project's notes, {filename: text}"),
    "merge_route_reports.py": (
        merge_over,
        "None or a mutation callable for the real project, or a MergeInputs",
    ),
    MERGE_BINDING_ENTRY_POINT: (
        merge_binding_over,
        "None or a mutation callable for the real project's repaired route reports",
    ),
    "validate_project.py --gate inventory-freeze": (
        freeze_gate_over, "a project directory"
    ),
    "validate_project.py --gate availability-review": (
        availability_gate_over, "a project directory"
    ),
    "backtest_registry.py": (
        backtest_over, "a list of registry model names to look for"
    ),
    "validate_project.py --gate intake-review": (
        intake_gate_over, "a project directory"
    ),
    "validate_project.py --gate brand-enumeration": (
        brand_gate_over, "a project directory"
    ),
    "validate_project.py --gate process-review": (
        process_gate_over, "a project directory"
    ),
    "validate_project.py --gate narrowing-review": (
        narrowing_gate_over, "a project directory"
    ),
    "validate_project.py --gate finalist-research": (
        finalist_gate_over, "a project directory"
    ),
    "validate_project.py": (project_report_over, "a project directory"),
}


# --------------------------------------------------------------------------
# What the buyer's agent actually runs.  A measurement may only name one of
# these: `entry_point="x"` was accepted by the R2.1 version of this function.
# --------------------------------------------------------------------------
def shipped_entry_points() -> frozenset[str]:
    """Every executable script in this package, by filename."""
    return frozenset(
        path.name
        for path in SCRIPTS.iterdir()
        if path.is_file()
        and path.suffix in {".py", ".sh"}
        and not path.name.startswith("_")
        and not path.name.startswith("test_")
    )


#: The module that owns `prepare_project()` and the declared shapes below.
SHARED_FIXTURE_MODULE = "test_buyer_table_acceptance"


def _caller_module() -> str:
    """Which module is making this call, read from the stack rather than declared."""
    for frame in inspect.stack()[1:]:
        name = frame.frame.f_globals.get("__name__", "")
        if name and name not in {__name__, "_pipeline_acceptance"}:
            return name
    return ""


def _fixture_caller_module() -> str:
    """Which acceptance module is handing the shared fixture its data.

    Read from the stack, so a reshaping performed in a helper module -- the hole
    R2.1's `test_*.py` glob left open -- is still attributed to the acceptance
    module that asked for it.  The fixture's own tests attribute to the fixture.
    """
    seen_fixture = False
    for frame in inspect.stack()[1:]:
        name = frame.frame.f_globals.get("__name__", "")
        if not name or name in {__name__, "_pipeline_acceptance"}:
            continue
        if name == SHARED_FIXTURE_MODULE:
            seen_fixture = True
            continue
        if name.startswith("test_"):
            return name
    return SHARED_FIXTURE_MODULE if seen_fixture else ""


def _derive(
    payload: Mapping[str, Any], path: Sequence[str], label: str, check: str,
    *, absent: int | None = None,
) -> int:
    """Read one count out of the entry point's own payload.

    The count is *found*, never supplied: the test names a path into the payload
    the shipped entry point returned and this walks it.  A wrong path raises,
    and a payload that does not carry the number cannot be measured at all.
    """
    if isinstance(path, (str, bytes)) or not isinstance(path, Sequence) or not path:
        raise PipelineMeasurementError(
            f"{check}: {label} must be a path into the entry point's payload, "
            f"such as ('rows',); got {path!r}"
        )
    node: Any = payload
    walked: list[str] = []
    for key in path:
        walked.append(str(key))
        try:
            node = node[key]
        except (KeyError, IndexError, TypeError) as error:
            if absent is not None:
                return absent
            raise PipelineMeasurementError(
                f"{check}: the payload of this run carries nothing at "
                f"{'.'.join(walked)} ({error.__class__.__name__}); "
                f"{label} cannot be derived from a run that did not produce it"
            ) from error
    if isinstance(node, bool):
        if absent is not None:
            return absent
        raise PipelineMeasurementError(
            f"{check}: {'.'.join(walked)} is a flag, not a count of rows"
        )
    if isinstance(node, int):
        return node
    if isinstance(node, (list, tuple, set, frozenset, dict)):
        return len(node)
    if absent is not None:
        return absent
    raise PipelineMeasurementError(
        f"{check}: {'.'.join(walked)} is {type(node).__name__}, which is not a count"
    )


def registered_check(check: str) -> "MeasuredCheck | None":
    """The register's entry for this check, or `None` when nobody registered it."""
    for item in MEASURED_CHECKS:
        if item.check == check:
            return item
    return None


def _swept_corpus(check: str) -> int | None:
    """Sweep this check's shipped rule over the real corpus, against the register.

    R4 computed this figure, printed it nowhere and asserted nothing about it:
    reverting R4-2 to R3's rule moved it 121 to 2242 with the suite still green.
    It is an equality now, and the drift is in the message.
    """
    item = registered_check(check)
    if item is None or not item.rule:
        return None
    if real_project_path() is None:
        # No corpus to sweep, and no figure to compare: 0 here would mean
        # "never fires", which is the opposite of what it says.
        return None
    values = real_corpus_values()
    if not values:
        raise PipelineMeasurementError(
            f"{check}: the real project holds no table value to sweep "
            f"{item.rule} over; a rule swept over nothing fires on 0 of 0, and "
            "that is not the same statement as 0 of 51 496"
        )
    hits = corpus_hits(item.predicate())
    if item.corpus_hits < 0:
        raise PipelineMeasurementError(
            f"{check}: the register names {item.rule} and no figure for it. A "
            "swept number nobody asserts is not a check; put the count in "
            "MEASURED_CHECKS"
        )
    if hits != item.corpus_hits:
        raise PipelineMeasurementError(
            f"{check}: {item.rule} fires on {hits} of the real project's "
            f"{len(values)} recorded values and the register says "
            f"{item.corpus_hits} -- a drift of {hits - item.corpus_hits}. Either "
            "the rule changed on purpose, and the register says so, or it "
            "changed where nobody was looking"
        )
    return hits


class MutationError(PipelineMeasurementError):
    """Raised when a check's number does not move between its two inputs."""


def pipeline_measurement(
    check: str,
    *,
    entry_point: str,
    project: str,
    real_project: bool,
    given: Any,
    mutated: Any,
    mutation: str,
    rows_seen: Sequence[str],
    rows_fired_on: Sequence[str],
    probe: str = "",
) -> dict[str, Any]:
    """Measure a shipped check twice, and refuse a check whose number cannot move.

    `entry_point` names the command the buyer's agent runs and decides which
    runner this module invokes, through :data:`MEASUREMENT_RUNNERS`; `given` is
    the input as it is, and `mutated` is a copy of it that `mutation` declares to
    be *the input this check exists to refuse*.  Both runs happen here, over a
    runner the caller cannot choose, so a payload cannot be written by the test
    author -- the three ways that was done anyway are in the module docstring.

    The rule with teeth: `rows_fired_on` has to differ between the two runs, and
    the pair may not be a pair some other check was already accepted by.  A
    check that cannot tell its own two inputs apart is not measured by running
    it.  A zero on the real input is half a proof, the other half being a
    non-zero on the mutation.

    The trap this does not close on its own: a mutation chosen to be easy rather
    than representative proves nothing.  `mutation` is where the test says why
    its mutated input is the one the check exists to refuse and not merely one
    the check happens to catch, and no code can check that sentence.
    """
    module = _caller_module()
    named = entry_point.strip()
    name = named.split()[0] if named else ""
    if name not in shipped_entry_points():
        raise PipelineMeasurementError(
            f"{check}: {entry_point!r} is not a script this package ships; a "
            f"pipeline measurement names the command the agent runs, one of "
            f"{', '.join(sorted(shipped_entry_points()))}"
        )
    if named not in MEASUREMENT_RUNNERS:
        raise PipelineMeasurementError(
            f"{check}: this module runs no entry point spelled {entry_point!r}. "
            f"It runs {', '.join(sorted(MEASUREMENT_RUNNERS))}. Adding one is an "
            "edit to MEASUREMENT_RUNNERS in scripts/_pipeline_acceptance.py, "
            "which is where a reader looks to see what a measurement ran"
        )
    runner, takes = MEASUREMENT_RUNNERS[named]
    if not isinstance(project, str) or not project.strip():
        raise PipelineMeasurementError(f"{check}: a measurement names its project")
    if real_project:
        # A real measurement points at the project this run was given, not at
        # any directory that happens to exist.  R3 accepted `real_project=True`
        # with the variable unset, so `/tmp` was a real project.
        supplied = real_project_path()
        if supplied is None:
            raise PipelineMeasurementError(
                f"{check}: this measurement declares a real project and this run "
                f"was given none; set {REAL_PROJECT_ENV}"
            )
        declared = Path(project).expanduser()
        # A real measurement may name the project directory, or one of the real
        # artefacts this run was separately given. R17 added the second case:
        # its subject is the criterion table a live agent wrote, the tent pilot
        # produced none, and the only real one belongs to a different project.
        # Forcing that measurement to call itself a fixture would have been the
        # lie this guard exists to prevent, one level up.
        supplied_artefacts = {
            path.resolve()
            for path in (real_route_reports_path(), real_registry_path(),
                         real_scoring_input_path(), real_second_project_path(),
                         real_third_project_path())
            if path is not None
        }
        names_the_project = declared.is_dir() and declared.resolve() == supplied.resolve()
        names_an_artefact = (
            declared.exists() and declared.resolve() in supplied_artefacts
        )
        if not names_the_project and not names_an_artefact:
            raise PipelineMeasurementError(
                f"{check}: this run was given {str(supplied)!r} as its real "
                f"project and the measurement names {project!r}; a real "
                "measurement names that project or a real artefact this run was "
                "given by environment variable"
            )
    elif len(project.split()) < 4:
        # `project="y"` passed R2.1's version.  A fixture has to be described,
        # because the description is the only thing that says what it stands in
        # for and what it therefore does not prove.
        raise PipelineMeasurementError(
            f"{check}: {project!r} does not describe the fixture that stood in "
            f"for a real project; say what it is"
        )
    if len(mutation.split()) < 4:
        # R4 put a four-word floor on `project`, which only names a fixture, and
        # none on `mutation`, which its own docstring calls the sentence the
        # whole rule rests on. `mutation="x"` passed.
        raise PipelineMeasurementError(
            f"{check}: {mutation!r} does not say what the mutated input is -- the "
            "input this check exists to refuse, and why it is that input rather "
            "than one the check happens to catch"
        )
    if bool(probe.strip()) is not (named == PAGE_ENTRY_POINT):
        raise PipelineMeasurementError(
            f"{check}: `probe` is the JavaScript run inside the generated page "
            f"and belongs to {PAGE_ENTRY_POINT!r} alone"
        )
    if given is mutated or given == mutated:
        # R4's rule was "the number has to move". Over one input run twice that
        # measures the runner's determinism and nothing about the check.
        raise PipelineMeasurementError(
            f"{check}: the mutated input is the input as given ({takes}); two "
            "runs over one input measure whether the entry point is "
            "deterministic, not whether this check refuses anything"
        )
    if tuple(rows_seen) == tuple(rows_fired_on):
        raise PipelineMeasurementError(
            f"{check}: rows_seen and rows_fired_on name the same path "
            f"{tuple(rows_seen)!r}, so the check is measured against itself and "
            "the pair can never move apart"
        )

    def _once(label: str, inputs: Any) -> Any:
        """One run of the entry point, with a crash refused rather than raised on."""
        try:
            return runner(inputs, probe) if probe else runner(inputs)
        except Exception as error:  # noqa: BLE001 -- any crash is a refused measurement
            raise PipelineMeasurementError(
                f"{check}: the {label} run of {entry_point} raised "
                f"{error.__class__.__name__}: {error}. A measurement is taken "
                "from a run that finished"
            ) from error

    payload = _once("given", given)
    mutated_payload = _once("mutated", mutated)
    for label, item in (("given", payload), ("mutated", mutated_payload)):
        if not isinstance(item, Mapping):
            raise PipelineMeasurementError(
                f"{check}: the {label} run returned {type(item).__name__}, not "
                "the payload the entry point produces"
            )
    seen = _derive(payload, rows_seen, "rows_seen", check)
    fired = _derive(payload, rows_fired_on, "rows_fired_on", check)
    if seen <= 0:
        raise PipelineMeasurementError(
            f"{check}: the pipeline saw {seen} rows through {entry_point}; "
            "a check nothing reaches is not measured by running it"
        )
    # An absent path is a legitimate outcome of a mutation: a column the
    # mutation made unreadable stops appearing in the payload at all, and
    # "the entry point reported nothing here" is a move worth as much as a
    # smaller number.  The count as *given* may never be absent.
    mutated_fired = _derive(
        mutated_payload, rows_fired_on, "rows_fired_on", check, absent=0
    )
    if mutated_fired == fired:
        raise MutationError(
            f"{check}: {entry_point} fired on {fired} of {seen} rows as given "
            f"and on {mutated_fired} over the mutated input, so the number this "
            "check is accepted by does not move between the input it accepts "
            "and the input it exists to refuse. Either the mutation is not that "
            f"input -- {mutation} -- or the check does not refuse it"
        )
    # `glass` respelled proved four different checks in R4, two of them recording
    # identical numbers. A mutation is the input *one* check exists to refuse,
    # and a pair of numbers that already proved another check proves nothing
    # about this one -- which is how a check named for a guard nobody calls gets
    # its acceptance: by borrowing a measurement that moves.
    swept = _swept_corpus(check)
    numbers = (entry_point, tuple(rows_fired_on), seen, fired, mutated_fired)
    for earlier in RECORDED:
        if earlier["check"] == check:
            continue
        if earlier["mutation"] == mutation.strip():
            raise PipelineMeasurementError(
                f"{check}: this mutation already proved {earlier['check']!r}. A "
                "mutation is the input one check exists to refuse; say what this "
                "check refuses that the other one does not"
            )
        if earlier["numbers"] == numbers:
            raise PipelineMeasurementError(
                f"{check}: {earlier['check']!r} was accepted by this same pair of "
                f"numbers -- {entry_point} on {'.'.join(map(str, rows_fired_on))}, "
                f"{fired} of {seen} as given and {mutated_fired} over the "
                "mutation. One measurement is one check's acceptance; a check "
                "accepted by another check's numbers has not been measured"
            )
    record = {
        "check": check,
        "module": module,
        "entry_point": entry_point,
        "project": project,
        "real_project": bool(real_project),
        "rows_seen": seen,
        "rows_fired_on": fired,
        "rows_fired_on_mutated": mutated_fired,
        "mutation": mutation.strip(),
        # `None` when the register gives this check no rule; see `corpus_hits`.
        "corpus_hits": swept,
        "rows_seen_path": tuple(rows_seen),
        "rows_fired_on_path": tuple(rows_fired_on),
        "numbers": numbers,
    }
    RECORDED.append(record)
    return record


def unmeasured_checks(
    records: Iterable[Mapping[str, Any]] | None = None
) -> list[tuple[str, str]]:
    """Every registered check this run recorded nothing for, and why not.

    R3's suite was green with neither environment variable set, sixteen tests
    skipped and no line naming which of nineteen registered checks had gone
    unaccepted.  A skip that names nothing is a green tick over nothing.
    """
    measured = {item["check"] for item in (RECORDED if records is None else records)}
    missing: list[tuple[str, str]] = []
    for item in MEASURED_CHECKS:
        if item.check in measured:
            continue
        if item.requires and not measurement_tool_available(item.requires):
            reason = f"needs {item.requires}: {MEASUREMENT_TOOLS[item.requires]}"
        elif item.real_project_required and real_project_path() is None:
            reason = f"needs a real project of this kind; set {REAL_PROJECT_ENV}"
        else:
            reason = "its module ran and recorded nothing"
        missing.append((item.check, reason))
    return missing


def measurement_report(records: Iterable[Mapping[str, Any]] | None = None) -> str:
    """Every measurement this process recorded, and every check it did not.

    One line per measurement -- `real` or `fixture`, rows seen, rows fired on as
    given and over the mutation, the corpus figure where there is one -- then the
    mutation the pair was proved by, then what nothing measured, by name.
    """
    rows = list(RECORDED if records is None else records)
    lines = [f"{len(rows)} measurements"]
    for item in sorted(rows, key=lambda entry: entry["check"]):
        lines.append(
            f"{'real   ' if item['real_project'] else 'fixture'} "
            f"seen={item['rows_seen']:<6d} fired={item['rows_fired_on']:<6d} "
            f"mutated={item['rows_fired_on_mutated']:<6d} "
            + (f"corpus={item['corpus_hits']:<6d} " if item["corpus_hits"] is not None else "")
            + f"{item['check']}  [{item['entry_point']}]"
        )
        lines.append(f"{' ' * 10} mutation: {item['mutation']}")
    for check, reason in unmeasured_checks(rows):
        lines.append(f"NOT MEASURED  {check}  -- {reason}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# The register of checks.  `references/project-structure.md` carries the same
# names; the tie is asserted both ways, so a check added to the code without a
# line in the document, or to the document without a measurement, fails.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class MeasuredCheck:
    """One shipped check and the module that must measure it through the pipeline."""

    check: str
    module: str
    #: `True` when a real project of this kind exists and the shipped entry point
    #: can be run over it.  Then a fixture-only acceptance is not acceptance.
    real_project_required: bool
    #: Why no shipped entry point reaches this check on the real project.  Only
    #: for `real_project_required=False`, and a fault somebody can go and read.
    real_project_blocked_because: str = ""
    #: The shipped predicate this check's rule *is*, as `module:name`, empty
    #: when the check is not a text rule.  Named here, not at the call site, so
    #: the rule swept cannot drift from the rule shipped: R4 let a test choose
    #: the predicate, and a hollow module chose none at all.
    rule: str = ""
    #: How many values of the whole real corpus that rule fires on; `-1` when
    #: there is no rule.  Asserted, with the drift printed.
    corpus_hits: int = -1
    #: An external tool the measurement needs, or empty.  Only `node`: the
    #: buyer table's behaviour is JavaScript, and two rounds shipped defects in
    #: it because nothing here ever executed that code.
    requires: str = ""

    @property
    def matches_text(self) -> bool:
        """Derived, never declared: a check matches text when it names a rule."""
        return bool(self.rule)

    def predicate(self) -> "Callable[[str], Any] | None":
        """The shipped predicate `rule` names, imported."""
        import importlib

        if not self.rule:
            return None
        module_name, _, name = self.rule.partition(":")
        return getattr(importlib.import_module(module_name), name)


#: The shipped entry points that cannot be run over the real project, and the
#: open fault that stops each one.  A check may declare `real_project_required=
#: False` only when every measurement it records goes through one of these; the
#: alternative is a free-text excuse.  `build_category_table.py` is deliberately
#: absent -- this suite runs it over the real project itself.
BLOCKED_ENTRY_POINTS = {
    # `merge_route_reports.py` was here for two rounds on a reason that was true
    # about the reports as sealed and false about the route, and nothing in this
    # rule made anybody check. See `REAL_ROUTE_REPORTS_ENV`.
    "validate_project.py": (
        "validate_project.py runs the whole phase walk before it answers any "
        "single gate, and the third pilot's project crashes that walk at "
        "_narrowing.py:212. R8 turned the crash into a named issue rather than "
        "an uncaught raise, so one `--gate` now answers over the real project "
        "and two R8 checks are measured through it; a check that needs the walk "
        "itself is still blocked, and the underlying fault is open and older "
        "than this round."
    ),
}

#: What a measurement may depend on besides the project itself, and why. Each is
#: something the operator either has or does not; a check that needs one is
#: skipped when it is absent, and says so, rather than being excused from real
#: data by a sentence.
MEASUREMENT_TOOLS = {
    "route-reports": (
        "the merge takes route reports, which live beside the real project "
        "rather than inside it; point "
        "RESEARCH_PURCHASE_REAL_ROUTE_REPORTS at the project's archived reports "
        "and the measurement runs the shipped repair and the shipped merge over "
        "them"
    ),
    "reference-registry": (
        "the back-test looks for the models the buyer named, and that list is "
        "not part of the project -- the third pilot recorded `none-exists` at "
        "its freeze and the buyer wrote the registry afterwards. Point "
        "RESEARCH_PURCHASE_REAL_REGISTRY at the file and the measurement runs "
        "the shipped back-test over the census the shipped merge produces"
    ),
    "motorcycle-project": (
        "six checks are about a run that went wrong in ways the tent pilot did "
        "not: brand triage on somebody else's list, an empty availability "
        "table, a candidate list off one roundup, an unavailability sentence "
        "in the buyer's own note, and a phase ledger abandoned after E0. "
        "Point RESEARCH_PURCHASE_REAL_SECOND_PROJECT at the motorcycle "
        "project root -- not at its `90 - Agent workspace`, where the buyer "
        "notes two of them read are not -- and all six run over it"
    ),
    "third-project": (
        "the completed inverter-and-battery run is the first live project under "
        "the current code whose state declares true-independent. Point "
        "RESEARCH_PURCHASE_REAL_THIRD_PROJECT at its project root so mode-sensitive "
        "checks run in the mode the project actually used"
    ),
    "scoring-input": (
        "these three checks read the criterion table a live agent wrote, and "
        "that table is the scorer's input rather than a managed note, so it is "
        "supplied the same way route reports are. Point "
        "RESEARCH_PURCHASE_REAL_SCORING_INPUT at the payload; the motorcycle run "
        "is the only real one that exists, and all three checks fire on it"
    ),
    "narrowing-round": (
        "section D's rule about what the buyer asked for reads narrowing-round "
        "notes, and those are buyer-facing, so they live at project root while "
        "this suite is pointed at `90 \u2014 Agent workspace` -- the technical "
        "half. R16 diagnosed that: the note is not missing and the log is not "
        "wrong, the root is half a project. Point RESEARCH_PURCHASE_REAL_PROJECT "
        "at the project itself and this measurement runs. The default stays the "
        "workspace because seven older measurements are tuned to literals that "
        "occur once there and twice in the whole project; re-tuning them is real "
        "work and has not been done"
    ),
    "node": (
        "the buyer's table is an HTML page and its filter, search, sort and "
        "coverage line are JavaScript; a check on what the buyer sees is measured "
        "by running that code over a generated page, not by reading it"
    ),
}


MEASURED_CHECKS: tuple[MeasuredCheck, ...] = (
    MeasuredCheck(
        check="a real gate runs in the project's declared agent mode",
        module="test_p0_agent_brief_contract_acceptance",
        real_project_required=True,
        requires="third-project",
    ),
    MeasuredCheck(
        check="the scope the buyer approved is the scope every route receives",
        module="test_p0_agent_brief_contract_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="an ordered physical tuple never becomes one numeric axis",
        module="test_dimension_semantics_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a kit recommendation requires resolved pairwise compatibility",
        module="test_component_compatibility_acceptance",
        real_project_required=True,
        requires="third-project",
    ),
    MeasuredCheck(
        check="a factual score is bound to exact evidence provenance",
        module="test_source_strength_scoring_acceptance",
        real_project_required=True,
        requires="third-project",
    ),
    MeasuredCheck(
        check="a finalist rank rests only on sufficiently resolved criteria",
        module="test_finalist_readiness_scoring_acceptance",
        real_project_required=True,
        requires="third-project",
    ),
    MeasuredCheck(
        check="a catalogue claim stands on the maker's own surface",
        module="test_r17_collection_gaps_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="an absence names a channel somebody opened",
        rule="_semantic_contract:bounded_absence_claim", corpus_hits=7,
        module="test_r17_collection_gaps_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="two options can be read side by side",
        module="test_r17_tools_acceptance",
        real_project_required=True,
        requires="node",
    ),
    MeasuredCheck(
        check="a phase the notes have done may not read not-reached",
        module="test_r17_working_order_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="the scoring model waits for the list to stop moving",
        module="test_r17_working_order_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="a candidate list may not come from one surface",
        module="test_r17_provenance_prose_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="a sentence the buyer reads names a search somebody ran",
        rule="_semantic_contract:unavailability_prose_claim", corpus_hits=55,
        module="test_r17_provenance_prose_acceptance",
        real_project_required=True,
        requires="motorcycle-project",
    ),
    MeasuredCheck(
        check="a value nobody found costs what its class says",
        module="test_r17_scoring_gaps_acceptance",
        real_project_required=True,
        requires="scoring-input",
    ),
    MeasuredCheck(
        check="a criterion that never declared its curve is named",
        module="test_r17_scoring_gaps_acceptance",
        real_project_required=True,
        requires="scoring-input",
    ),
    MeasuredCheck(
        check="a break point with no recorded basis is named",
        module="test_r17_scoring_gaps_acceptance",
        real_project_required=True,
        requires="scoring-input",
    ),
    MeasuredCheck(
        check="material pass reaches a text-shaped material column",
        rule="_semantic_contract:material_read_from_value", corpus_hits=415,
        module="test_r21_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="coverage counts recorded-but-unreadable values separately",
        rule="_semantic_contract:material_read_from_value", corpus_hits=415,
        module="test_r21_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a lead may not close a range gap",
        module="test_r21_audit_fixes_acceptance",
        # Was `False`, excused by "the merge cannot be run over the real
        # project". R3 ran it. See BLOCKED_ENTRY_POINTS.
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="the freeze gate names a refused closer",
        module="test_r21_audit_fixes_acceptance",
        real_project_required=False,
        real_project_blocked_because=(
            "validate_project.py crashes at _narrowing.py:212 on the real project "
            "in every version of this package, so the freeze gate has no runnable "
            "route over it. The fault predates this round and is open."
        ),
    ),
    MeasuredCheck(
        check="only an enumerated in-class model closes a range gap",
        module="test_r22_audit_fixes_acceptance",
        # Was `False` on the same excuse. The real merge refuses one real row --
        # `Hilleberg Keron 4`, status `unchecked` -- and closes three gaps.
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="a material column carries an equality control",
        module="test_r22_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a column the dictionary mostly cannot read is still reported",
        module="test_r22_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="the page prints the material column's three numbers",
        module="test_r22_audit_fixes_acceptance",
        real_project_required=True,
        requires="node",
    ),
    MeasuredCheck(
        check="a filter and a search find the word printed in the cell",
        module="test_r22_audit_fixes_acceptance",
        real_project_required=True,
        requires="node",
    ),
    # -- R3 --------------------------------------------------------------
    MeasuredCheck(
        check="a value naming two materials is a conflict, not a reading",
        rule="_semantic_contract:material_value_conflict", corpus_hits=51,
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a material column is decided by what the dictionary can read",
        rule="_semantic_contract:material_read_from_value", corpus_hits=415,
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a negated or compared value is dropped before the column is scored",
        rule="_semantic_contract:material_value_marker", corpus_hits=123,
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="the page shows a buyer the rows no material filter can reach",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
        requires="node",
    ),
    MeasuredCheck(
        check="a one-row column says why it cannot be a material column",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a dash chain or a second range refuses a capacity range",
        rule="_semantic_contract:capacity_range_refusals", corpus_hits=55,
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        # R4-6 renamed this. R3's name said closure *follows* the census's brand
        # aliases; it followed candidate ones, which the census itself marks
        # `needs-review`, and consumed them as confirmed.
        check="an unaccepted brand alias leaves a range gap open",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="an undecidable range gap is reported as undecidable",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="gap closure reports rows scanned and rows examined",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        # The one check of this round with no real route, and the only one left
        # in the register with an excuse. The freeze gate lives behind
        # validate_project.py, which crashes on this project before it reaches
        # any gate at all; R3 re-ran it to confirm rather than inheriting the
        # sentence.
        check="a missing capacity range marker warns instead of blocking the gate",
        module="test_r3_audit_fixes_acceptance",
        real_project_required=False,
        real_project_blocked_because=(
            "validate_project.py crashes at _narrowing.py:212 on the real "
            "project before it reaches any gate, so the freeze gate -- the only "
            "place this check runs -- has no runnable route over it. Re-run and "
            "re-confirmed in R3; the fault predates this round and is open."
        ),
    ),
    # -- R6 --------------------------------------------------------------
    MeasuredCheck(
        # The script that produces the number this project calls the measure of
        # its own goal, unmeasured until this round -- so every recall figure
        # six rounds of reports quoted was four low.
        check="only a registry name the census holds is recovered, whatever its spelling",
        module="test_r6_ruler_depth_acceptance",
        real_project_required=True,
        requires="reference-registry",
    ),
    MeasuredCheck(
        check="a published catalogue count is compared with the rows collected",
        module="test_r6_ruler_depth_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="a depth attestation is refused where the surface says it did not walk",
        rule="_semantic_contract:scope_denies_catalogue_walk", corpus_hits=14,
        module="test_r6_ruler_depth_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    MeasuredCheck(
        check="a brand reached only through shops is named, not counted as walked",
        module="test_r6_ruler_depth_acceptance",
        real_project_required=True,
        requires="route-reports",
    ),
    # -- R7 --------------------------------------------------------------
    MeasuredCheck(
        # R6's three findings reached the merge's JSON and stopped there. These
        # two measure the page the buyer actually opens.
        check="the buyer's page names what the list does not contain",
        module="test_r7_collection_gap_acceptance",
        real_project_required=True,
        requires="node",
    ),
    MeasuredCheck(
        check="a brand's own line says how its catalogue was collected",
        module="test_r7_collection_gap_acceptance",
        real_project_required=True,
        requires="node",
    ),
    # -- R8: section A of the plan, finished ------------------------------
    MeasuredCheck(
        check="brand catalogue completeness is measured, not waited for",
        module="test_r8_section_a_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a value ranked by one end of a span says so",
        rule="_semantic_contract:source_span", corpus_hits=365,
        module="test_r8_section_a_acceptance",
        real_project_required=True,
        requires="node",
    ),
    # -- R10: section B, the questionnaire -------------------------------
    MeasuredCheck(
        check="the options a question offered are the four this package ships",
        module="test_r10_section_b_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="enumeration is refused while the intake is open",
        module="test_r10_section_b_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a recorded value may not declare a product unavailable outright",
        rule="_semantic_contract:absolute_unavailability_verdict", corpus_hits=8,
        module="test_r8_section_a_acceptance",
        real_project_required=True,
        requires="node",
    ),
    # -- R12: sections C and D, what a score means and what happens to the list
    MeasuredCheck(
        check="a value function's shape is one of the four the buyer can be asked for",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a threshold the buyer never confirmed may not remove models",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a filter that removed a share of the census names what it removed",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a removed model names the rule that removed it",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=False,
        real_project_blocked_because=(
            "the third pilot removed models and logged none of them: its "
            "Excluded table is empty, which is the finding rather than a gap in "
            "the measurement. The given input is the project's own notes with "
            "two of those removals written in."
        ),
    ),
    MeasuredCheck(
        check="how many finalists was a question with a price, not the agent's pick",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a profile that selected models carries what the buyer did to it",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a list the research was spent on says what rule assembled it",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
    ),
    # -- R14: sections E and F, the output documents and what they cost -----
    MeasuredCheck(
        check="a column filter holds more than one value at once",
        module="test_r14_sections_e_f_acceptance",
        real_project_required=True,
        requires="node",
    ),
    MeasuredCheck(
        check="a generated page is reachable from a note and links back",
        module="test_r14_sections_e_f_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="the search budget is named in a unit before it is spent",
        module="test_r14_sections_e_f_acceptance",
        real_project_required=True,
    ),
    MeasuredCheck(
        check="a finalist card's conclusions can be walked back to their sources",
        module="test_r14_sections_e_f_acceptance",
        real_project_required=False,
        real_project_blocked_because=(
            "the third pilot never produced a buyer-facing finalist note, so "
            "`--gate finalist-research` answers `finalist-documents-ambiguous` "
            "over it and stops before this reader. The fixture is the project's "
            "own finalist record with that note supplied."
        ),
    ),
    MeasuredCheck(
        check="a finalist card owns the availability nobody could confirm",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=False,
        real_project_blocked_because=(
            "the third pilot never produced a buyer-facing finalist note, so "
            "`--gate finalist-research` answers `finalist-documents-ambiguous` "
            "over it and stops before this reader runs. The fixture is the "
            "project's own finalist record with that note supplied."
        ),
    ),
    MeasuredCheck(
        check="a discard for a feeling keeps the buyer's own words",
        module="test_r12_sections_c_d_acceptance",
        real_project_required=True,
        requires="narrowing-round",
    ),
)


# The acceptance modules that were already in the package when this rule was
# written.  Everything else must register a check: a round that adds an
# acceptance module and measures nothing is the failure this rule exists for, and
# adding a new file to *this* list is a visible claim that it predates the rule.
PRE_RULE_MODULES: frozenset[str] = frozenset({
    "test_buyer_table_acceptance",
    "test_c033_class_contract_acceptance",
    "test_census_corrections_acceptance",
    "test_p3_elicitation_rounds_acceptance",
    "test_p3_phase_section_acceptance",
    "test_p3_reopen_visibility_acceptance",
    "test_p3_seal_chain_acceptance",
    "test_p3_seal_family_acceptance",
    "test_p3_seal_totality_acceptance",
    "test_package6_acceptance",
    "test_package7_acceptance",
    "test_package8_acceptance",
    "test_package8b_acceptance",
    "test_package9a3_acceptance",
    "test_package9a4_acceptance",
    "test_package9a5_acceptance",
    "test_package9a_acceptance",
    "test_package9b1_acceptance",
    "test_package9b1_delta_acceptance",
    "test_package9b2_acceptance",
    "test_package9b3_acceptance",
    "test_package9b4_acceptance",
    "test_package9b5_acceptance",
    "test_package9c_acceptance",
    "test_pilot3_semantic_boundaries_acceptance",
    "test_pilot_recovery_acceptance",
    "test_r11_audit_fixes_acceptance",
    "test_r1_enumeration_completeness_acceptance",
    "test_r2_range_gaps_materials_capacity_acceptance",
    "test_second_pilot_k033_acceptance",
    "test_second_pilot_package_a_acceptance",
    "test_second_pilot_package_b_acceptance",
    "test_second_pilot_package_c_acceptance",
})


def registered_modules() -> frozenset[str]:
    return frozenset(item.module for item in MEASURED_CHECKS)


def acceptance_modules() -> tuple[str, ...]:
    """Every acceptance module on disk, by module name."""
    return tuple(
        sorted(path.stem for path in SCRIPTS.glob("test_*_acceptance.py"))
    )


# --------------------------------------------------------------------------
# The shared fixture's declared shapes, and the only differences any acceptance
# module may hand `prepare_project()`.  R2.1 scanned the source of `test_*.py`
# for a literal and was defeated four ways; this reads no source at all -- the
# tuples that reach the fixture are compared with what it declares, at the call.
# --------------------------------------------------------------------------
#: `field_id -> (label, unit, shape)`, transcribed from the shared fixture.  It is
#: transcribed rather than imported so that editing the fixture's own declaration
#: is itself a difference this module notices.
SHARED_FIXTURE_FIELDS: dict[str, tuple[str, str, str]] = {
    "displacement": ("Engine displacement", "cc", "num"),
    "seat-height": ("Seat height", "mm", "num"),
    "kerb-weight": ("Kerb weight", "kg", "num"),
    "tank": ("Fuel tank", "l", "num"),
    "service-interval": ("Service interval", "km", "num"),
    "power": ("Rated power", "kW", "num"),
    "list-price": ("Price as advertised", "money", "num"),
    "transmission": ("Transmission", "type", "cat"),
    "brakes": ("Anti-lock brakes", "fitment", "cat"),
    "frame": ("Frame description", "text", "text"),
    # The two fields the fixture itself converts to parts in `parted_fields()`.
    "waterproofing": ("Water resistance", "spec", "parts"),
    "street-price": ("Street price", "money", "parts"),
}


@dataclass(frozen=True)
class FixtureVariation:
    """One field an acceptance module is allowed to hand the shared fixture.

    The shape is pinned here, so rewriting it in the test -- which is what R2 did
    -- changes the tuple the fixture receives and no longer matches this entry.
    """

    module: str
    field_id: str
    label: str
    unit: str
    shape: str
    #: Which declared field of the shared fixture this one stands in for.
    stands_in_for: str
    #: Why this shape is the shape a real field of this kind has.  Read by a
    #: human; required to be a sentence.
    reason: str
    #: The checks in `MEASURED_CHECKS` this variation exists to measure.
    measured_by: tuple[str, ...] = field(default_factory=tuple)


FIXTURE_VARIATIONS: tuple[FixtureVariation, ...] = (
    FixtureVariation(
        module="test_r2_range_gaps_materials_capacity_acceptance",
        field_id="pole-material", label="Pole material", unit="material", shape="text",
        stands_in_for="brakes",
        reason=(
            "A pole-material field is free wording: the third pilot records 81 "
            "distinct spellings over 185 values and declares the part `text`. "
            "`text` is therefore the shape a real field of this kind has, and the "
            "shape R2 rewrote away from when it declared the same part `cat`."
        ),
    ),
    FixtureVariation(
        module="test_r21_audit_fixes_acceptance",
        field_id="pole-material", label="Pole material", unit="as recorded", shape="text",
        stands_in_for="brakes",
        reason=(
            "The same real shape, with a unit that says nothing about materials, "
            "so the column can only be decided by what its values say."
        ),
        measured_by=(
            "material pass reaches a text-shaped material column",
            "coverage counts recorded-but-unreadable values separately",
        ),
    ),
    FixtureVariation(
        module="test_r3_audit_fixes_acceptance",
        field_id="pole-material", label="Pole material", unit="as recorded", shape="text",
        stands_in_for="brakes",
        reason=(
            "R3 measures the same real column: the conflicts leaving its "
            "material buckets, the share moving to what the dictionary can "
            "read, and the one-row case a real 204-row table cannot produce. It "
            "needs the same real `text` shape the R2.1 and R2.2 modules use."
        ),
        measured_by=(
            "a value naming two materials is a conflict, not a reading",
            "a material column is decided by what the dictionary can read",
            "a negated or compared value is dropped before the column is scored",
            "a one-row column says why it cannot be a material column",
            "the page shows a buyer the rows no material filter can reach",
        ),
    ),
    FixtureVariation(
        module="test_buyer_table_acceptance",
        field_id="waterproofing::tent", label="Colliding field", unit="mm", shape="num",
        stands_in_for="seat-height",
        reason=(
            "The fixture's own negative test that a field ID may not collide with "
            "a part column key. The shape is deliberately the same as the field it "
            "displaces, so nothing about the column's type is at issue -- only its "
            "identifier -- and the project it builds is expected to be refused."
        ),
    ),
    FixtureVariation(
        module="test_r22_audit_fixes_acceptance",
        field_id="pole-material", label="Pole material", unit="as recorded", shape="text",
        stands_in_for="brakes",
        reason=(
            "R2.2 measures the buyer-facing half of the same column -- the "
            "equality control, the three numbers on the page, and the filter and "
            "the search finding the word printed in the cell -- so it needs the "
            "same real `text` shape the R2.1 module uses."
        ),
        measured_by=(
            "a material column carries an equality control",
            "a filter and a search find the word printed in the cell",
            "the page prints the material column's three numbers",
        ),
    ),
)


def fixture_variation(module: str, field_id: str) -> FixtureVariation | None:
    for item in FIXTURE_VARIATIONS:
        if item.module == module and item.field_id == field_id:
            return item
    return None


def assert_fixture_shapes(
    fields: Iterable[Sequence[str]], *, module: str = "", declared: Mapping[str, tuple[str, str, str]] | None = None
) -> list[FixtureVariation]:
    """Refuse a field tuple the shared fixture does not declare and nobody explained.

    Called by the shared fixture itself, on every call, with whatever the caller
    passed.  There is no spelling of a reshaping this misses, because it is not
    reading a spelling: it is reading the four values that reach the fixture.
    """
    declared = SHARED_FIXTURE_FIELDS if declared is None else declared
    caller = module or _fixture_caller_module()
    used: list[FixtureVariation] = []
    for item in fields or ():
        row = tuple(str(part) for part in item)
        if len(row) != 4:
            raise FixtureReshapedError(
                f"{caller}: a field is (field_id, label, unit, shape); got {item!r}"
            )
        field_id, label, unit, shape = row
        if declared.get(field_id) == (label, unit, shape):
            continue
        allowed = fixture_variation(caller, field_id)
        if allowed is None:
            was = declared.get(field_id)
            raise FixtureReshapedError(
                f"{caller} hands the shared fixture "
                f"{(field_id, label, unit, shape)!r}, which it does not declare"
                + (f" -- the fixture declares {(field_id, *was)!r}" if was else "")
                + ". "
                + PIPELINE_ACCEPTANCE_RULE
                + " Add an entry to FIXTURE_VARIATIONS in "
                "scripts/_pipeline_acceptance.py, with the reason this shape is "
                "the shape a real field of this kind has."
            )
        if (allowed.label, allowed.unit, allowed.shape) != (label, unit, shape):
            raise FixtureReshapedError(
                f"{caller} hands the shared fixture {(field_id, label, unit, shape)!r} "
                f"while FIXTURE_VARIATIONS allows only "
                f"{(field_id, allowed.label, allowed.unit, allowed.shape)!r}. "
                + PIPELINE_ACCEPTANCE_RULE
            )
        used.append(allowed)
    return used


def measurement_tool_available(tool: str) -> bool:
    """Whether what a measurement needs, besides the project, is on this machine."""
    import shutil

    if not tool:
        return True
    if tool == "route-reports":
        return real_route_reports_path() is not None
    if tool == "reference-registry":
        return real_registry_path() is not None
    if tool == "scoring-input":
        return real_scoring_input_path() is not None
    if tool == "motorcycle-project":
        return real_second_project_path() is not None
    if tool == "third-project":
        return real_third_project_path() is not None
    if tool == "narrowing-round":
        source = real_project_path()
        if source is None:
            return False
        return any(
            "research-purchase:id=user-narrowing-r" in text
            for text in project_notes(source).values()
        )
    return shutil.which(tool) is not None


# --------------------------------------------------------------------------
# Running the real project through the merge.  Everything is read out of the
# real project or the reports the operator pointed this run at; nothing is
# transcribed by a test author.  The corrections are the project's own
# `census-corrections` table, re-serialised, and the decision authorising the
# dropped rows is the one those correction rows name.
# --------------------------------------------------------------------------
def _run_script(name: str, *args: str) -> "subprocess.CompletedProcess[str]":
    import subprocess
    import sys

    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True, text=True, check=False,
    )


def _correction_rows(inventory: str) -> list[list[str]]:
    from _semantic_contract import parse_markdown_cells

    marker = "<!-- research-purchase:section=census-corrections -->"
    if marker not in inventory:
        return []
    block = inventory.split(marker, 1)[1].split("<!-- research-purchase:section=", 1)[0]
    rows: list[list[str]] = []
    for line in block.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = parse_markdown_cells(line)
        if len(cells) != 10 or cells[0] == "Resolution ID":
            continue
        if set("".join(cells)) <= set("- :"):
            continue
        rows.append(cells)
    return rows


def real_project_merge(
    root: Path, mutate: "Callable[[Path, list[str]], None] | None" = None,
    *, corrections: bool = True, binding_only: bool = False,
) -> dict[str, Any]:
    """Repair the real project's route reports and merge them over a copy of it.

    Returns the merge's own payload.  Raises when either shipped script refuses,
    because a measurement of a run that did not happen is the fault this module
    exists for.

    `corrections=False` is the ordinary recovery path the route-report reference
    calls "repair the reports, merge again, no corrections", and it is the run
    the back-test measurement replays.  The two differ by one model on this
    project and the difference is recorded where it is used.
    """
    import json

    source = real_agent_workspace_path()
    reports = real_route_reports_path()
    if source is None or reports is None:
        raise PipelineMeasurementError(
            f"a real merge needs a complete {REAL_PROJECT_ENV} with one agent "
            f"workspace and {REAL_ROUTE_REPORTS_ENV}"
        )
    root = Path(root)
    project = copy_project(source, root)
    repaired_dir = root / "repaired"
    repaired_dir.mkdir(parents=True, exist_ok=True)
    repaired: list[str] = []
    for report in sorted(reports.glob("*.json")):
        target = repaired_dir / report.name
        result = _run_script(
            "normalize_route_report.py", "--report", str(report), "--output", str(target)
        )
        if result.returncode != 0:
            # A report the repair tool refuses is one it would have to invent
            # evidence for; it is left out and the merge runs on the rest.
            continue
        repaired.append(str(target))
    if not repaired:
        raise PipelineMeasurementError(
            f"no report under {str(reports)!r} could be repaired to the contract"
        )
    if mutate is not None:
        # The mutated half of a measurement.  The edit is made after the repair
        # and before the merge, on the scratch copy only, so the mutated input
        # goes through exactly the same shipped route as the input as given.
        mutate(project, repaired)
    if binding_only:
        payload = _merged(project, repaired, binding_only=True)
        payload["_project"] = str(project)
        return payload
    inventory = ""
    for note in sorted(project.glob("*.md")):
        text = note.read_text(encoding="utf-8")
        if "research-purchase:section=model-coverage" in text:
            inventory = text
            break
    rows = _correction_rows(inventory) if corrections else []
    resolutions = [
        {
            "resolution_id": cells[0], "kind": cells[1], "brand": cells[2],
            "model": cells[3], "generation": cells[4], "decision_id": cells[5],
            "evidence": {"source": cells[6], "checked": cells[7], "observed": cells[8]},
        }
        for cells in rows
        # `range` only: a `duplicate-of` resolution needs its target, and the
        # census records that as prose in the Effect column. Reading a target out
        # of prose would be this module inventing evidence.
        if cells[1] == "range"
    ]
    corrections = root / "corrections.json"
    corrections.write_text(
        json.dumps(
            {"schema_version": 1, "corrections_id": "COR-1", "resolutions": resolutions},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    decisions = [item["decision_id"] for item in resolutions if item["decision_id"]]
    payload = _merged(
        project, repaired,
        corrections=str(corrections) if resolutions else "",
        # The rows the removed families held are dropped by this merge's inputs;
        # the decision that authorises the removal is the one the census's own
        # correction rows name.
        accept_dropped_rows=(
            max(set(decisions), key=decisions.count) if decisions else ""
        ),
    )
    payload["_project"] = str(project)
    return payload
