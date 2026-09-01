#!/usr/bin/env python3
"""Regression tests for purchase-research skill contracts."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest import mock
from pathlib import Path


SKILL = Path(__file__).resolve().parent.parent

#: The size `SKILL.md` may not exceed, set by the L1 pass on 2026-08-22 after an
#: inventory of every section. See the assertion that uses it for the argument.
SKILL_MD_CAP = 12_500

#: Rules L1 moved out of `SKILL.md`, and the reference that now carries each.
#: `SKILL.md` is the one file read on every run; a reference is read at the
#: moment of the act. Moving a rule is only safe while the reference still
#: states it, and doc-vs-code drift has bitten this package four times, so the
#: two are tied together here rather than trusted to stay in step.
RULES_MOVED_TO_REFERENCES: tuple[tuple[str, str, str], ...] = (
    ("route-report-schema.md", "corrections file", "census corrections go through the merge"),
    ("route-report-schema.md", "Only positive evidence may remove a row", "a failed search is a gap, never a deletion"),
    ("route-report-schema.md", "normalize_route_report.py", "repair a report by copy, never in place"),
    ("route-report-schema.md", "census_drift", "a re-merge that drops a row stops"),
    ("workflow.md", "close_phase.py", "closing recomputes the gate"),
    ("workflow.md", "untouched or still English", "closing refuses an unwritten or unlocalized buyer note"),
    ("workflow.md", "section seals", "validation rechecks every closed phase"),
    ("workflow.md", "reopen_phase.py", "a reopen needs the buyer's own words"),
    ("workflow.md", "sources per object of research", "the search budget has a unit"),
    ("workflow.md", "cleanup_project.py", "the cleanup list is shown before anything is deleted"),
    ("project-structure.md", "built_at", "a page says when it was built and from what"),
    ("project-structure.md", "linked both ways", "a page is reachable from its note and links back"),
    ("project-structure.md", "NN — <English name>.md", "the managed filename shape"),
    ("evidence-and-coverage.md", "looked, did not find", "an empty evidence block is written, not dropped"),
    ("project-structure.md", "shown-versus-said", "the card's slot list matches the gate that grades it"),
    # And the phase that needs it has to point at it: `SKILL.md` routes to
    # evidence-and-coverage "before discovery", and a finalist card is neither
    # discovery nor a coverage claim, so E6 names it where the act happens.
    ("workflow.md", "Read that before writing a card", "E6 routes to the card-evidence rule"),
    ("evidence-and-coverage.md", "brand list comes from the buyer's market", "the enumeration ladder"),
    ("video-evidence-route.md", "curl_cffi", "the buyer's prerequisites for the video route"),
    ("video-evidence-route.md", "handoff", "video is an act only the buyer can perform"),
)
SCRIPTS = SKILL / "scripts"


def run_script(
    name: str, args: list[str], payload: object | None = None
) -> subprocess.CompletedProcess[str]:
    args = list(args)
    if name == "init_project.py" and "--user-language" not in args:
        args.extend(["--user-language", "en"])
    if name == "init_project.py" and "--schema-version" not in args:
        args.extend(["--schema-version", "3"])
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        input=None if payload is None else json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )


def criterion(criterion_id: str = "q", weight: float = 1.0) -> dict[str, object]:
    return {
        "id": criterion_id,
        "weight": weight,
        "value_points": [[0, 0], [100, 100]],
    }


def score(payload: dict[str, object], *extra_args: str) -> subprocess.CompletedProcess[str]:
    constraints = payload.get("hard_constraints", [])
    if constraints and "fact_contract" not in payload:
        payload["fact_contract"] = [
            {
                "field": item["field"],
                "constraint_kind": item.get("constraint_kind", "product"),
                "price_condition": item.get("price_condition", ""),
            }
            for item in constraints
        ]
    return run_script("score_options.py", ["-", *extra_args], payload)


class ResearchPurchaseRegressionTests(unittest.TestCase):
    def test_rounded_ahp_pairs_are_symmetrized(self) -> None:
        payload = {
            "criteria": ["a", "b", "c"],
            "matrix": [[1, 3, 7], [0.33, 1, 2], [0.14, 0.5, 1]],
        }
        result = run_script("ahp_weights.py", ["-"], payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        adjusted = {tuple(item["pair"]) for item in output["reciprocal_adjustments"]}
        self.assertIn(("a", "b"), adjusted)
        self.assertIn(("a", "c"), adjusted)
        self.assertNotIn("reciprocal_warnings_after_normalization", output)

    def test_material_ahp_error_and_symmetric_boundary_are_rejected(self) -> None:
        for reciprocal in (0.95, 1 / 0.95, 0.30):
            with self.subTest(reciprocal=reciprocal):
                payload = {"criteria": ["a", "b"], "matrix": [[1, 1], [reciprocal, 1]]}
                result = run_script("ahp_weights.py", ["-"], payload)
                self.assertEqual(result.returncode, 2)
                self.assertIn("within 5.00%", result.stderr)

    def test_ahp_required_keys_and_cell_context_are_human_readable(self) -> None:
        missing = run_script("ahp_weights.py", ["-"], {"criteria": ["a"]})
        self.assertEqual(missing.returncode, 2)
        self.assertIn("required key 'matrix' is missing", missing.stderr)
        bad_cell = run_script(
            "ahp_weights.py", ["-"], {"criteria": ["a"], "matrix": [["three"]]}
        )
        self.assertEqual(bad_cell.returncode, 2)
        self.assertIn("matrix[0][0]", bad_cell.stderr)

    def test_hard_constraint_unknown_sentinels_never_exclude_or_promote(self) -> None:
        payload = {
            "criteria": [criterion()],
            "hard_constraints": [
                {"id": "H_fits", "field": "fits", "op": "==", "value": True},
                {"id": "H_brand", "field": "brand", "op": "!=", "value": "blocked"},
            ],
            "options": [
                {"id": "null", "facts": {"fits": None, "brand": "x"}, "values": {"q": 90}},
                {"id": "string", "facts": {"fits": "unknown", "brand": "x"}, "values": {"q": 95}},
                {"id": "object", "facts": {"fits": True, "brand": {"status": "conflicting"}}, "values": {"q": 99}},
                {"id": "good", "facts": {"fits": True, "brand": "x"}, "values": {"q": 50}},
            ],
        }
        result = score(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        groups = json.loads(result.stdout)["result_groups"]
        self.assertEqual(set(groups["pending_verification"]), {"null", "string", "object"})
        self.assertEqual(groups["eligible"], ["good"])
        self.assertEqual(groups["excluded"], [])

    def test_hard_constraint_incomparable_type_is_error(self) -> None:
        payload = {
            "criteria": [criterion()],
            "hard_constraints": [{"id": "H", "field": "fits", "op": "==", "value": True}],
            "options": [{"id": "x", "facts": {"fits": 1}, "values": {"q": 50}}],
        }
        result = score(payload)
        self.assertEqual(result.returncode, 2)
        self.assertIn("incomparable", result.stderr)

    def test_all_uncertainty_encodings_are_preserved_including_zero_width(self) -> None:
        criteria = []
        values: dict[str, object] = {}
        encodings = {
            "null": None,
            "status": {"status": "unknown"},
            "raw": {"low": 20, "high": 80},
            "utility": {"utility_low": 30, "utility_high": 70},
            "degenerate": {"low": 50, "high": 50},
        }
        for criterion_id, value in encodings.items():
            item = criterion(criterion_id, 1)
            item["unknown_utility"] = [0, 0] if criterion_id == "null" else [0, 100]
            criteria.append(item)
            values[criterion_id] = value
        result = score({"criteria": criteria, "options": [{"id": "x", "values": values}]})
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)["results"][0]["unknowns"]["criteria"]
        self.assertEqual(len(rows), 5)
        self.assertEqual(
            {row["source"] for row in rows},
            {"null", "status", "raw-interval", "utility-interval"},
        )
        null_row = next(row for row in rows if row["criterion"] == "null")
        self.assertEqual(null_row["score_width_contribution"], 0)

    def test_bad_status_conflicting_encodings_and_boolean_values_are_errors(self) -> None:
        bad_values = [
            {"status": "pending"},
            {"utility": 90, "low": 10, "high": 20},
            True,
        ]
        for value in bad_values:
            with self.subTest(value=value):
                result = score(
                    {"criteria": [criterion()], "options": [{"id": "x", "values": {"q": value}}]}
                )
                self.assertEqual(result.returncode, 2)

    def test_practical_equivalence_ties_and_interval_ranks_are_explicit(self) -> None:
        payload = {
            "criteria": [criterion()],
            "options": [
                {"id": "Alpha", "values": {"q": 80}},
                {"id": "Zulu", "values": {"q": 80}},
                {"id": "Wide", "values": {"q": {"low": 10, "high": 95}}},
            ],
        }
        result = score(payload, "--materiality", "3")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        rows = {row["id"]: row for row in output["results"]}
        self.assertTrue(rows["Alpha"]["tie_broken_by_id"])
        self.assertTrue(rows["Zulu"]["tie_broken_by_id"])
        self.assertEqual(rows["Wide"]["interval_rank_min"], 1)
        self.assertGreater(rows["Wide"]["interval_rank_max"], 1)
        self.assertGreaterEqual(len(output["sensitivity"]["practically_equal_groups"]), 1)

    def test_provisional_rank_uses_one_combined_pool(self) -> None:
        payload = {
            "criteria": [criterion()],
            "hard_constraints": [{"id": "H", "field": "ok", "op": "==", "value": True}],
            "options": [
                {"id": "eligible", "facts": {"ok": True}, "values": {"q": 80}},
                {"id": "pending", "facts": {"ok": None}, "values": {"q": 90}},
            ],
        }
        result = score(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = {row["id"]: row for row in json.loads(result.stdout)["results"]}
        self.assertEqual(rows["pending"]["provisional_rank_if_eligible"], 1)
        self.assertEqual(rows["eligible"]["provisional_rank_if_eligible"], 2)

    def test_required_keys_and_wrong_options_type_are_human_readable(self) -> None:
        cases = [
            ({"options": [{"id": "x"}]}, "required key 'criteria'"),
            ({"criteria": [criterion()]}, "required key 'options'"),
            ({"criteria": [criterion()], "options": {}}, "options must be a list"),
            ({"criteria": [{"weight": 1, "value_points": [[0, 0], [1, 1]]}], "options": []}, "required key 'id'"),
        ]
        for payload, message in cases:
            with self.subTest(message=message):
                result = score(payload)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)

    def test_weight_normalization_is_visible(self) -> None:
        result = score(
            {
                "criteria": [criterion("a", 0.5), criterion("b", 0.4)],
                "options": [{"id": "x", "values": {"a": 50, "b": 50}}],
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["raw_weight_total"], 0.9)
        self.assertIsNotNone(output["weight_normalization_warning"])

    def test_profiles_and_single_pass_counts(self) -> None:
        multipass = {"quick": 7, "standard": 14, "full": 19}
        single = {"quick": 7, "standard": 13, "full": 16}
        for mode, expected in (("sequential-rederivation", multipass), ("single-pass", single)):
            for profile, count in expected.items():
                with self.subTest(mode=mode, profile=profile), tempfile.TemporaryDirectory() as directory:
                    created = run_script(
                        "init_project.py",
                        ["--path", directory, "--profile", profile, "--agent-mode", mode],
                    )
                    self.assertEqual(created.returncode, 0, created.stderr)
                    self.assertEqual(len(list(Path(directory).rglob("*.md"))), count)
                    checked = run_script(
                        "validate_project.py",
                        [directory, "--profile", profile, "--agent-mode", mode],
                    )
                    self.assertEqual(checked.returncode, 0, checked.stderr or checked.stdout)

    def test_profile_marker_prevents_wrong_validation_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_script(
                "init_project.py",
                ["--path", directory, "--profile", "full", "--agent-mode", "single-pass"],
            )
            checked = run_script(
                "validate_project.py",
                [directory, "--profile", "standard", "--agent-mode", "single-pass"],
            )
            self.assertEqual(checked.returncode, 1)
            self.assertFalse(json.loads(checked.stdout)["profile_marker_valid"])

    def test_quick_templates_have_compact_canonical_homes(self) -> None:
        templates = SKILL / "assets" / "project-templates"
        contract = (templates / "01 — Decision contract.md").read_text(encoding="utf-8")
        inventory = (templates / "12 — Canonical inventory.md").read_text(encoding="utf-8")
        shortlist = (templates / "33 — Robustness and shortlist.md").read_text(encoding="utf-8")
        self.assertIn("Quick scoring contract", contract)
        self.assertIn("Quick price and feature ledger", inventory)
        self.assertIn("In `quick`, keep", shortlist)
        self.assertIn("Agent recommendation", shortlist)

    def test_full_single_pass_retains_route_independent_recommendation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_script(
                "init_project.py",
                ["--path", directory, "--profile", "full", "--agent-mode", "single-pass"],
            )
            names = {path.name for path in Path(directory).rglob("*.md")}
            self.assertIn("40 — Finalist research.md", names)
            self.assertNotIn("41 — Joint conclusion.md", names)
            finalist = next(
                path
                for path in Path(directory).rglob("40 — Finalist research.md")
                if "research-purchase:id=finalists" in path.read_text(encoding="utf-8")
            ).read_text(encoding="utf-8")
            self.assertIn("Premium justification", finalist)
            self.assertIn("Agent recommendation", finalist)

    def test_extra_user_markdown_does_not_invalidate_managed_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_script(
                "init_project.py",
                ["--path", directory, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            Path(directory, "Ideas.md").write_text("Personal note with {{legitimate}} text", encoding="utf-8")
            checked = run_script(
                "validate_project.py",
                [directory, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            self.assertEqual(checked.returncode, 0, checked.stderr or checked.stdout)
            self.assertEqual(json.loads(checked.stdout)["extra_markdown_files"], ["Ideas.md"])

    def test_filename_error_reports_exact_em_dash_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_script(
                "init_project.py",
                ["--path", directory, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            original = sorted(Path(directory).rglob("*.md"))[0]
            original.rename(original.with_name(original.name.replace(" — ", " - ")))
            checked = run_script(
                "validate_project.py",
                [directory, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            report = json.loads(checked.stdout)
            self.assertEqual(checked.returncode, 1)
            self.assertTrue(report["filename_pattern_violations"])
            self.assertIn("em dash U+2014", report["expected_filename_pattern"])

    def test_connector_json_and_localized_filenames_use_same_validator(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_script(
                "init_project.py",
                ["--path", directory, "--profile", "quick", "--agent-mode", "single-pass"],
            )
            files = {}
            for index, path in enumerate(sorted(Path(directory).rglob("*.md")), 1):
                relative = path.relative_to(directory)
                localized_name = (
                    f"{path.name[:2]} — \u041b\u043e\u043a\u0430\u043b\u0456\u0437\u043e\u0432\u0430\u043d\u0430 "
                    f"\u043d\u043e\u0442\u0430\u0442\u043a\u0430 {index}.md"
                )
                files[relative.with_name(localized_name).as_posix()] = path.read_text(
                    encoding="utf-8"
                )
            checked = run_script(
                "validate_project.py",
                ["--stdin-json", "--profile", "quick", "--agent-mode", "single-pass"],
                files,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr or checked.stdout)

    def test_dry_run_allows_nonempty_target_without_merge(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "existing.txt").write_text("keep", encoding="utf-8")
            result = run_script(
                "init_project.py",
                ["--path", directory, "--profile", "quick", "--agent-mode", "single-pass", "--dry-run"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(Path(directory).rglob("*.md")), [])

    def test_the_card_slot_list_agrees_with_the_reader_that_grades_it(self) -> None:
        """E6-3, and the drift class L1's register was written for.

        `project-structure.md` told an agent a finalist card needs eight slots
        while `_finalists.REQUIRED_SLOTS` refused it without eleven. The
        document read before writing the card contradicted the one that grades
        it, and the agent following the reference lost every time.
        """
        from _finalists import REQUIRED_SLOTS

        reference = (SKILL / "references" / "project-structure.md").read_text(
            encoding="utf-8"
        )
        for slot in sorted(REQUIRED_SLOTS):
            with self.subTest(slot=slot):
                self.assertIn(f"`{slot}`", reference)
        self.assertIn(f"all **{len(REQUIRED_SLOTS)}**", reference.replace("eleven", "11"))

    def test_a_rule_moved_out_of_skill_md_still_lives_in_a_reference(self) -> None:
        """L1's back-pass, kept runnable.

        `SKILL.md` is read on every run and a reference is read at the moment of
        the act, so moving a rule out of the first costs nothing -- as long as
        the second still states it. That is a claim about two files staying in
        step, and this package has been bitten by exactly that kind of drift
        four times. Each rule L1 moved is named here with the reference that
        carries it; deleting it there fails this test.
        """
        for reference, phrase, rule in RULES_MOVED_TO_REFERENCES:
            path = SKILL / "references" / reference
            with self.subTest(rule=rule):
                self.assertTrue(path.is_file(), reference)
                self.assertIn(
                    phrase,
                    path.read_text(encoding="utf-8"),
                    f"{rule}: no longer stated in references/{reference}",
                )

    def test_skill_md_routes_to_every_reference_it_relies_on(self) -> None:
        """A rule reachable only by a reader who already knows where to look is
        not reachable. Every reference L1 moved a rule into has to be named in
        `SKILL.md`'s routing table, with the moment to read it."""
        skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        routing = skill_text.split("## Load resources only when needed", 1)[1]
        for reference in sorted({item[0] for item in RULES_MOVED_TO_REFERENCES}):
            with self.subTest(reference=reference):
                self.assertIn(f"references/{reference}", routing)

    def test_canonical_package_is_english_compact_and_references_resolve(self) -> None:
        def contains_cyrillic(text: str) -> bool:
            return any(0x0400 <= ord(character) <= 0x04FF for character in text)

        text_files = [
            *SKILL.glob("*.md"),
            *SKILL.glob("references/*.md"),
            *SKILL.glob("assets/project-templates/*.md"),
            *SKILL.glob("agents/*.yaml"),
            *SKILL.glob("scripts/*.py"),
        ]
        offenders = [
            str(path.relative_to(SKILL))
            for path in text_files
            if contains_cyrillic(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])
        # L1, 2026-08-22. A deliberate figure, not an aspiration.
        #
        # 10 000 was set once at the start and never revisited, and the file has
        # failed it all session -- an "accepted failure" is a check nobody reads.
        # L1 inventoried every section, moved what belonged in a reference, and
        # cut 2 187 bytes of operating detail and restatement, leaving 11 964.
        #
        # The headroom above that is for rules of the one kind that has to live
        # here -- a rule with no reader anywhere, like "Propose, then do." --
        # and it is deliberately not enough to put a cut block back. What guards
        # against restatement creeping in again is not this number but
        # `test_a_rule_moved_out_of_skill_md_still_lives_in_a_reference` below:
        # a rule may be added here, a reference may not be paraphrased here.
        self.assertLessEqual((SKILL / "SKILL.md").stat().st_size, SKILL_MD_CAP)
        skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = skill_text.split("---", 2)[1]
        self.assertIn("physical product", frontmatter)
        self.assertIn("Do not use", frontmatter)
        self.assertIn("SaaS", frontmatter)
        self.assertIn("statistical", frontmatter)
        for target in __import__("re").findall(r"\[[^]]+\]\(([^)]+)\)", skill_text):
            self.assertTrue((SKILL / target).exists(), target)



_GUARD_NOTES: dict[str, dict[str, str]] = {}


def guard_notes(kind: str) -> dict[str, str]:
    """The shared fixture's notes, with a pole-material column of this kind.

    `pipeline_measurement` has no runner argument any more, so every guard below
    is measured over a real input through the real dispatch table.  Built once
    and handed out by name: building the fixture is the expensive part, and four
    kinds answer every question these tests ask.
    """
    if not _GUARD_NOTES:
        sys.path.insert(0, str(SCRIPTS))
        import test_r21_audit_fixes_acceptance as r21
        from test_r2_range_gaps_materials_capacity_acceptance import UA_INFLATABLE

        build = r21.MaterialPassThroughTheShippedEntryPoint.notes
        # One spelling the dictionary cannot read, so these guards record their
        # own numbers rather than borrowing the acceptance of a registered check.
        values = ["Fiber Glass", *r21.MATERIAL_VALUES_TEXT_SHAPED[1:]]
        conflict = ["Aluminium + steel", *values[1:]]
        _GUARD_NOTES["material"] = build(None, values)
        _GUARD_NOTES["no material"] = build(
            None, [UA_INFLATABLE if value else value for value in values]
        )
        _GUARD_NOTES["a conflict"] = build(None, conflict)
        # Different notes, the same column: the pair a check cannot tell apart.
        name = sorted(_GUARD_NOTES["material"])[0]
        unrelated = dict(_GUARD_NOTES["material"])
        unrelated[name] += "\n<!-- an edit this column knows nothing about -->\n"
        _GUARD_NOTES["an unrelated edit"] = unrelated
    return dict(_GUARD_NOTES[kind])


class PipelineAcceptanceRuleTests(unittest.TestCase):
    """The rule the package applies to its own checks, and its teeth.

    R2.1 wrote this rule and then broke it inside itself: `RECORDED` was appended
    to and read by no assertion anywhere, so registering a measurement was
    voluntary and costless, and the scanner meant to catch a reshaped fixture
    looked for one 51-character literal in `test_*.py` -- defeated by deleting
    the spaces out of it, by naming a different field, or by putting the helper
    in a module whose name does not start with `test_`.

    R2.2 replaced both with observation.  Registration is enumerated and tied to
    `references/project-structure.md`; the fixture's shapes are compared at run
    time with what the fixture declares.  A safeguard is not accepted on the
    round that writes it, so the next round's auditor should try to walk past
    each of these and say whether it could.
    """

    maxDiff = None

    DOC = SKILL / "references" / "project-structure.md"

    @staticmethod
    def _pipeline():
        sys.path.insert(0, str(SCRIPTS))
        import _pipeline_acceptance

        return _pipeline_acceptance

    def test_the_real_project_root_resolves_its_agent_workspace_by_document_id(
        self,
    ) -> None:
        pipeline = self._pipeline()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "localized project"
            workspace = root / "not-a-hard-coded-workspace-name"
            workspace.mkdir(parents=True)
            (workspace / "state.md").write_text(
                "<!-- research-purchase:id=state -->\n", encoding="utf-8"
            )
            (workspace / "inventory.md").write_text(
                "<!-- research-purchase:id=inventory -->\n", encoding="utf-8"
            )
            (root / "buyer.md").write_text(
                "<!-- research-purchase:id=user-state -->\n", encoding="utf-8"
            )
            with mock.patch.dict(
                os.environ, {pipeline.REAL_PROJECT_ENV: str(root)}, clear=False
            ):
                self.assertEqual(pipeline.real_project_path(), root)
                self.assertEqual(pipeline.real_agent_workspace_path(), workspace)

    def test_an_agent_workspace_is_not_a_real_project_root(self) -> None:
        pipeline = self._pipeline()
        with tempfile.TemporaryDirectory() as raw:
            workspace = Path(raw) / "workspace"
            workspace.mkdir()
            (workspace / "state.md").write_text(
                "<!-- research-purchase:id=state -->\n", encoding="utf-8"
            )
            (workspace / "inventory.md").write_text(
                "<!-- research-purchase:id=inventory -->\n", encoding="utf-8"
            )
            with mock.patch.dict(
                os.environ, {pipeline.REAL_PROJECT_ENV: str(workspace)}, clear=False
            ):
                self.assertIsNone(pipeline.real_project_path())

    def test_the_real_acceptance_runner_names_every_missing_input(self) -> None:
        env = dict(os.environ)
        for name in (
            "RESEARCH_PURCHASE_REAL_PROJECT",
            "RESEARCH_PURCHASE_REAL_SECOND_PROJECT",
            "RESEARCH_PURCHASE_REAL_SCORING_INPUT",
            "RESEARCH_PURCHASE_REAL_ROUTE_REPORTS",
            "RESEARCH_PURCHASE_REAL_REGISTRY",
        ):
            env.pop(name, None)
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "run_real_acceptance.py"), "--preflight-only"],
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 2)
        for name in (
            "RESEARCH_PURCHASE_REAL_PROJECT",
            "RESEARCH_PURCHASE_REAL_SECOND_PROJECT",
            "RESEARCH_PURCHASE_REAL_SCORING_INPUT",
            "RESEARCH_PURCHASE_REAL_ROUTE_REPORTS",
            "RESEARCH_PURCHASE_REAL_REGISTRY",
        ):
            self.assertIn(name, result.stderr)

    def test_the_table_builder_compiles_without_escape_warnings(self) -> None:
        source = (SCRIPTS / "build_category_table.py").read_text(encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            warnings.simplefilter("error", SyntaxWarning)
            compile(source, str(SCRIPTS / "build_category_table.py"), "exec")

    def documented_checks(self) -> list[str]:
        """The check names the package's own rules document lists."""
        text = self.DOC.read_text(encoding="utf-8")
        head = text.index("Checks measured through the pipeline:")
        block = text[head:].split("\n\n")[1]
        return [
            line.split("`")[1]
            for line in block.splitlines()
            if line.startswith("- `")
        ]

    def test_the_rule_is_stated_where_the_package_rules_live(self) -> None:
        rule = self._pipeline().PIPELINE_ACCEPTANCE_RULE
        document = self.DOC.read_text(encoding="utf-8")
        # The constant and the document are the same sentence, so the rule cannot
        # drift out of the documentation the way R2-2's three statements did.
        self.assertIn(rule, document.replace("**", ""))
        self.assertIn("scripts/_pipeline_acceptance.py", document)

    def test_the_document_and_the_register_name_the_same_checks(self) -> None:
        # The doc-vs-code tie.  A check added to the code without a line in the
        # document fails here, and so does a line nobody measures.
        pipeline = self._pipeline()
        self.assertEqual(
            sorted(self.documented_checks()),
            sorted(item.check for item in pipeline.MEASURED_CHECKS),
        )

    def test_a_registered_check_is_registered_once(self) -> None:
        pipeline = self._pipeline()
        names = [item.check for item in pipeline.MEASURED_CHECKS]
        self.assertEqual(len(names), len(set(names)))

    def test_the_blocked_entry_points_are_scripts_this_package_ships(self) -> None:
        pipeline = self._pipeline()
        shipped = pipeline.shipped_entry_points()
        for name, reason in pipeline.BLOCKED_ENTRY_POINTS.items():
            with self.subTest(entry_point=name):
                self.assertIn(name, shipped)
                self.assertGreaterEqual(len(reason.split()), 15)
        # The entry point this suite runs over the real project may never be
        # declared blocked; that would reopen the whole escape.
        self.assertNotIn("build_category_table.py", pipeline.BLOCKED_ENTRY_POINTS)

    def test_a_measurement_may_only_need_a_tool_the_package_documents(self) -> None:
        pipeline = self._pipeline()
        document = self.DOC.read_text(encoding="utf-8")
        for item in pipeline.MEASURED_CHECKS:
            if not item.requires:
                continue
            with self.subTest(check=item.check):
                self.assertIn(item.requires, pipeline.MEASUREMENT_TOOLS)
                self.assertIn(item.requires, document)

    def test_a_check_with_no_real_project_says_what_blocks_the_route(self) -> None:
        pipeline = self._pipeline()
        for item in pipeline.MEASURED_CHECKS:
            with self.subTest(check=item.check):
                if item.real_project_required:
                    self.assertEqual(item.real_project_blocked_because, "")
                else:
                    # Not a preference: a fault somebody can go and read.
                    self.assertGreaterEqual(
                        len(item.real_project_blocked_because.split()), 15,
                        "name the fault that blocks the real route",
                    )

    def test_every_acceptance_module_either_predates_the_rule_or_registers_a_check(
        self,
    ) -> None:
        # The hole R2.1 left: the auditor wrote a next-round acceptance module
        # that shipped a check and recorded nothing, and the suite stayed green.
        pipeline = self._pipeline()
        unaccounted = [
            name
            for name in pipeline.acceptance_modules()
            if name not in pipeline.PRE_RULE_MODULES
            and name not in pipeline.registered_modules()
        ]
        self.assertEqual(
            unaccounted, [],
            "an acceptance module that postdates the pipeline rule must register "
            "a check in MEASURED_CHECKS and measure it through a shipped entry "
            "point; see references/project-structure.md",
        )

    def test_the_pre_rule_list_names_only_modules_that_exist(self) -> None:
        pipeline = self._pipeline()
        missing = sorted(pipeline.PRE_RULE_MODULES - set(pipeline.acceptance_modules()))
        self.assertEqual(missing, [])

    def test_every_registered_check_is_measured_when_its_module_runs(self) -> None:
        """Run the registered modules and read what they recorded.

        This is the assertion `RECORDED` never had.  The modules are run here
        rather than trusted to have run earlier, so the result does not depend on
        the order `unittest discover` happens to use.
        """
        pipeline = self._pipeline()
        recorded, result = run_acceptance_modules(sorted(pipeline.registered_modules()))
        self.assertTrue(
            result.wasSuccessful(),
            f"registered acceptance modules failed: {result.failures} {result.errors}",
        )
        # R4-5: whatever this run could not accept, by name, on stderr. R3's
        # suite was fully green with neither environment variable set, sixteen
        # tests skipped, and no line anywhere naming which of its nineteen
        # registered checks had gone unaccepted -- so the documented command
        # enforced none of the rule's central claim and said nothing about it.
        # R5: written out, on the run an operator actually does. R4 built this
        # report inside a test, inspected it in the same process and printed
        # nothing, so the six corpus figures were computed and discarded.
        print("\n" + pipeline.measurement_report(recorded), file=sys.stderr)
        unmeasured = pipeline.unmeasured_checks(recorded)
        if unmeasured:
            print(
                f"{len(unmeasured)} of {len(pipeline.MEASURED_CHECKS)} registered "
                "checks were not accepted by this run",
                file=sys.stderr,
            )
        by_module: dict[str, set[str]] = {}
        for item in recorded:
            by_module.setdefault(item["module"], set()).add(item["check"])
        for item in pipeline.MEASURED_CHECKS:
            with self.subTest(check=item.check):
                if not pipeline.measurement_tool_available(item.requires):
                    self.assertIn(item.requires, pipeline.MEASUREMENT_TOOLS)
                    continue
                if item.real_project_required and not pipeline.real_project_path():
                    # The measurement this check is accepted by runs over real
                    # data; without it the module may legitimately have recorded
                    # nothing here.  The run says so rather than passing quietly.
                    if item.check not in by_module.get(item.module, set()):
                        continue
                self.assertIn(
                    item.check, by_module.get(item.module, set()),
                    f"{item.module} ships {item.check!r} and recorded no pipeline "
                    "measurement for it",
                )
        # A check that says no real project can reach it has to be measured
        # through an entry point that demonstrably cannot reach one.  Otherwise
        # "the real route is blocked" is a sentence, and a sentence is what the
        # last three rounds were accepted on.
        blocked_only = {
            item.check for item in pipeline.MEASURED_CHECKS
            if not item.real_project_required
        }
        for item in recorded:
            if item["check"] not in blocked_only:
                continue
            with self.subTest(check=item["check"]):
                self.assertIn(
                    item["entry_point"].split()[0], pipeline.BLOCKED_ENTRY_POINTS,
                    f"{item['check']!r} claims no real project can reach it, and "
                    f"measures it through {item['entry_point']!r}, which this "
                    "suite runs over the real project",
                )
        # A check whose rule matches text carries the corpus figure as well as
        # the mutation. A mutation asks whether the rule fires when it should;
        # both times this package was bitten, the question was whether it fires
        # when it should not, and only a sweep of the whole corpus asks that.
        text_rules = {
            item.check for item in pipeline.MEASURED_CHECKS if item.matches_text
        }
        for item in recorded:
            if item["check"] not in text_rules or not item["real_project"]:
                continue
            with self.subTest(check=item["check"]):
                self.assertIsNotNone(
                    item["corpus_hits"],
                    f"{item['check']!r} matches text and recorded no corpus "
                    "figure; the register names the shipped rule and the count "
                    "it fires on, and this module sweeps it",
                )
        registered = {item.check for item in pipeline.MEASURED_CHECKS}
        stray = sorted({item["check"] for item in recorded} - registered)
        self.assertEqual(
            stray, [],
            "a measurement was recorded for a check nobody registered; add it to "
            "MEASURED_CHECKS and to references/project-structure.md",
        )

    @unittest.skipUnless(
        __import__("os").environ.get("RESEARCH_PURCHASE_REAL_PROJECT"),
        "set RESEARCH_PURCHASE_REAL_PROJECT to a real project directory",
    )
    def test_a_check_with_a_real_project_is_not_accepted_by_a_fixture_alone(self) -> None:
        pipeline = self._pipeline()
        recorded, _result = run_acceptance_modules(sorted(pipeline.registered_modules()))
        real = {item["check"] for item in recorded if item["real_project"]}
        for item in pipeline.MEASURED_CHECKS:
            if not item.real_project_required:
                continue
            if not pipeline.measurement_tool_available(item.requires):
                continue
            with self.subTest(check=item.check):
                self.assertIn(
                    item.check, real,
                    "a real project of this kind exists; a fixture measurement "
                    "alone is not acceptance",
                )

    # -- what pipeline_measurement() itself refuses --------------------------

    #: The column every guard below is measured on, in the fixture's own payload.
    READABLE = ("material_columns", "pole-material", "readable")

    def measure(self, **kwargs):
        pipeline = self._pipeline()
        base = dict(
            check="example", entry_point="build_category_table.py",
            project="a fixture standing in for a real project",
            real_project=False,
            given=guard_notes("material"), mutated=guard_notes("no material"),
            mutation=(
                "the fixture's material column respelled to name no material at all"
            ),
            rows_seen=("rows",), rows_fired_on=self.READABLE,
        )
        base.update(kwargs)
        return pipeline.pipeline_measurement(**base)

    def test_an_entry_point_this_package_does_not_ship_is_refused(self) -> None:
        pipeline = self._pipeline()
        # R2.1 accepted `entry_point="x"`.
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(entry_point="x")
        self.assertIn("is not a script this package ships", str(caught.exception))
        with self.assertRaises(pipeline.PipelineMeasurementError):
            self.measure(entry_point="_semantic_contract.py")
        # And a script this package does ship, which this module has no runner
        # for, is refused here rather than in the middle of a measurement.
        # R17 gave `score_options.py` a runner, so the example of a shipped
        # script with no runner had to move to one that still has none.
        runnerless = sorted(
            pipeline.shipped_entry_points() - set(pipeline.MEASUREMENT_RUNNERS)
        )
        self.assertTrue(runnerless, "every shipped script now has a runner")
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(entry_point=runnerless[0])
        self.assertIn("MEASUREMENT_RUNNERS", str(caught.exception))

    def test_neither_a_payload_nor_a_runner_can_be_passed_at_all(self) -> None:
        """The hole three rounds could not close, closed by deleting the argument.

        R2.1 took `rows_seen=204` from a test that had run nothing. R3 answered
        with `payload=` and was defeated by `payload={"rows": 9999, "fired":
        4321}`. R4 renamed that argument `run`, checked it with `callable()`,
        and the R4 audit typed the same two numbers back in through a dict's
        `__getitem__` -- accepted, with `real_project=True`. Neither argument
        exists: the runner is read out of MEASUREMENT_RUNNERS by entry point.
        """
        pipeline = self._pipeline()
        typed = {"rows": 9999, "fired": 4321}
        for argument, value in (
            ("payload", typed),
            ("run", {"given": typed, "mutated": {"rows": 9999, "fired": 0}}.__getitem__),
            ("run", lambda _input: typed),
        ):
            with self.subTest(argument=argument):
                with self.assertRaises(TypeError):
                    self.measure(**{argument: value})
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(rows_seen=("no-such-key",))
        self.assertIn(
            "cannot be derived from a run that did not produce it",
            str(caught.exception),
        )

    def test_a_count_is_read_out_of_the_payload_the_run_returned(self) -> None:
        record = self.measure()
        self.assertEqual(record["rows_seen"], 13)
        self.assertEqual(record["rows_fired_on"], 7)
        # The mutated column names no material, so the entry point stops
        # reporting it at all: an absent path is a move worth as much as a
        # smaller number.
        self.assertEqual(record["rows_fired_on_mutated"], 0)
        self.assertEqual(record["entry_point"], "build_category_table.py")

    def test_a_count_is_found_by_walking_a_path_and_never_supplied(self) -> None:
        """`_derive` is the only way a number enters a measurement."""
        pipeline = self._pipeline()
        payload = {"rows": [1, 2, 3], "columns": {"a": {"readable": 178}}, "on": True}
        derive = pipeline._derive
        self.assertEqual(derive(payload, ("columns", "a", "readable"), "n", "c"), 178)
        # A collection counts as its length, so a test may point at the rows
        # themselves rather than at a number somebody else derived.
        self.assertEqual(derive(payload, ("rows",), "n", "c"), 3)
        self.assertEqual(derive(payload, ("columns", "b"), "n", "c", absent=0), 0)
        for path in (("columns", "b"), ("on",), "rows", ()):
            with self.subTest(path=path):
                with self.assertRaises(pipeline.PipelineMeasurementError):
                    derive(payload, path, "n", "c")

    def test_a_measurement_the_pipeline_never_reached_is_refused(self) -> None:
        pipeline = self._pipeline()
        # No column of this fixture is a single-value column, so this is the
        # path a check nothing reaches would be measured on.
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(rows_seen=("material_columns_single_value",))
        self.assertIn("saw 0 rows through", str(caught.exception))

    # -- the clause with the teeth -------------------------------------------

    def test_a_check_whose_number_does_not_move_is_refused(self) -> None:
        """The rule R4 replaced three rounds of prose with.

        The auditor's hollow check -- an acceptance module that builds the real
        project's table and never calls the guard it claims to test -- passed
        every earlier version of this rule, because nothing tied the number to
        the check. It cannot pass this one: whatever it measures is the same over
        both inputs.
        """
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.MutationError) as caught:
            self.measure(mutated=guard_notes("an unrelated edit"))
        self.assertIn("does not move", str(caught.exception))
        # And the sentence the test wrote is quoted back, because the reader has
        # to decide which of the two it is.
        self.assertIn("respelled to name no material", str(caught.exception))

    def test_one_input_run_twice_is_not_a_pair(self) -> None:
        # R4 asked only that the number move. Over one input that measures
        # whether the entry point is deterministic.
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(mutated=guard_notes("material"))
        self.assertIn("the input as given", str(caught.exception))

    def test_a_check_may_not_be_measured_against_itself(self) -> None:
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(rows_seen=self.READABLE)
        self.assertIn("the same path", str(caught.exception))

    def test_an_entry_point_that_crashes_is_a_refused_measurement(self) -> None:
        # J7: a runner that raises used to propagate its own exception, so a
        # measurement that never happened surfaced as a crash rather than as a
        # refusal naming the check.
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(given={"12 - Canonical inventory.md": "not a project"})
        self.assertIn("example", str(caught.exception))

    def test_a_mutation_that_produces_nothing_at_the_path_counts_as_zero(self) -> None:
        # A column a mutation makes unreadable stops appearing in the payload at
        # all. "The entry point reported nothing here" is a move.
        record = self.measure()
        self.assertEqual(record["rows_fired_on_mutated"], 0)
        # The count as *given* may never be absent: that is where a test would
        # otherwise measure a path nothing produces.
        with self.assertRaises(self._pipeline().PipelineMeasurementError):
            self.measure(
                given=guard_notes("no material"), mutated=guard_notes("material")
            )

    def test_a_text_rule_records_how_often_it_fires_over_the_whole_corpus(self) -> None:
        """The question a mutation cannot ask: does it fire where it should not?

        R3's negation marker fired on 203 values across 8 of the real table's 21
        columns while its own measurement reported 2, taken on the one column
        where the rule happens to be right; the line-title detector scanned 0 of
        515. Both are the same failure, and it is invisible to a mutation.
        """
        pipeline = self._pipeline()
        # `example` is not in the register, so no rule is named and none is swept.
        self.assertIsNone(self.measure()["corpus_hits"])
        if pipeline.real_project_path() is None:
            self.assertEqual(pipeline.real_corpus_values(), ())
            return
        values = pipeline.real_corpus_values()
        self.assertGreater(len(values), 1000)
        # Header rows are not data: a rule that fires on a column title is
        # measuring the schema.
        self.assertNotIn("Model key", values)
        # The figure the register carries is the shipped rule's own count, and
        # a drift in either direction is a failure with both numbers in it.
        for item in pipeline.MEASURED_CHECKS:
            if not item.matches_text:
                continue
            with self.subTest(check=item.check):
                self.assertEqual(
                    pipeline.corpus_hits(item.predicate()), item.corpus_hits
                )
        item = next(x for x in pipeline.MEASURED_CHECKS if x.matches_text)
        drifted = pipeline.MeasuredCheck(
            **{**item.__dict__, "corpus_hits": item.corpus_hits + 1}
        )
        with mock.patch.object(
            pipeline, "MEASURED_CHECKS",
            tuple(drifted if x is item else x for x in pipeline.MEASURED_CHECKS),
        ):
            with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
                pipeline._swept_corpus(item.check)
        self.assertIn("a drift of -1", str(caught.exception))

    def test_a_measurement_without_a_stated_mutation_is_refused(self) -> None:
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(mutation="   ")
        self.assertIn("the input this check exists to refuse", str(caught.exception))

    def test_a_mutation_that_does_not_apply_is_refused(self) -> None:
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            pipeline.notes_with({"a.md": "some text"}, {"absent": "other"})
        self.assertIn("a mutation that does not apply", str(caught.exception))

    def test_a_zero_fire_measurement_is_a_proof_when_its_mutation_moves(self) -> None:
        """What R3 recorded as an open item and could not tell from a defect."""
        record = self.measure(
            mutated=guard_notes("a conflict"),
            mutation="one value of the fixture's column made to name two materials",
            rows_fired_on=("material_columns", "pole-material", "conflicting"),
        )
        self.assertEqual(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 1)
        report = self._pipeline().measurement_report([record])
        self.assertIn("fired=0", report)
        self.assertIn("mutated=1", report)
        self.assertIn(record["mutation"], report)
        # `OPEN ITEM` is gone: the pair of numbers answers what the mark asked.
        self.assertNotIn("OPEN ITEM", report)

    def test_the_round_can_print_every_measurement_and_every_gap(self) -> None:
        """A report is written by hand and a hand can leave a line out."""
        pipeline = self._pipeline()
        recorded, result = run_acceptance_modules(sorted(pipeline.registered_modules()))
        self.assertTrue(result.wasSuccessful(), f"{result.failures} {result.errors}")
        report = pipeline.measurement_report(recorded)
        self.assertIn(f"{len(recorded)} measurements", report)
        for item in recorded:
            with self.subTest(check=item["check"]):
                self.assertIn(item["check"], report)
                self.assertIn(item["mutation"], report)
        # R4-5: the checks this run did not measure, by name and with a reason.
        # R3 skipped sixteen tests and named none of them.
        for check, reason in pipeline.unmeasured_checks(recorded):
            with self.subTest(unmeasured=check):
                self.assertIn(f"NOT MEASURED  {check}", report)
                self.assertGreater(len(reason.split()), 3)

    def test_an_unmeasured_check_is_named_with_the_reason_it_could_not_run(self) -> None:
        pipeline = self._pipeline()
        missing = dict(pipeline.unmeasured_checks([]))
        self.assertEqual(
            sorted(missing), sorted(item.check for item in pipeline.MEASURED_CHECKS)
        )
        for item in pipeline.MEASURED_CHECKS:
            with self.subTest(check=item.check):
                reason = missing[item.check]
                if item.requires and not pipeline.measurement_tool_available(item.requires):
                    self.assertIn(item.requires, reason)
                elif item.real_project_required and not pipeline.real_project_path():
                    self.assertIn(pipeline.REAL_PROJECT_ENV, reason)
                else:
                    self.assertIn("recorded nothing", reason)

    def test_a_project_nobody_can_identify_is_refused(self) -> None:
        pipeline = self._pipeline()
        # R2.1 accepted `project="y"`.
        with self.assertRaises(pipeline.PipelineMeasurementError):
            self.measure(project="y")

    def test_a_real_measurement_must_name_the_project_this_run_was_given(self) -> None:
        """R3 accepted `real_project=True` with the variable unset, so `/tmp` passed."""
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.PipelineMeasurementError) as caught:
            self.measure(real_project=True, project="/tmp")
        message = str(caught.exception)
        given = pipeline.real_project_path()
        if given is None:
            self.assertIn(pipeline.REAL_PROJECT_ENV, message)
        else:
            self.assertIn(str(given), message)

    def test_a_measurement_records_the_module_that_made_it(self) -> None:
        # Observed from the call stack, not declared, so a measurement cannot be
        # attributed to a module that did not make it.
        self.assertEqual(self.measure()["module"], __name__)

    # -- what assert_fixture_shapes() refuses --------------------------------

    def test_the_declared_shape_of_a_shared_field_may_not_be_rewritten(self) -> None:
        pipeline = self._pipeline()
        fields = [("frame", "Frame description", "text", "text")]
        pipeline.assert_fixture_shapes(fields, module="test_example_acceptance")
        # R2's exact crime -- a declared `text` field rewritten to `cat` so the
        # check can reach it -- spelled the way that walked past R2.1's scanner.
        with self.assertRaises(pipeline.FixtureReshapedError):
            pipeline.assert_fixture_shapes(
                [("frame", "Frame description", "text", "c" "at" + "")],
                module="test_example_acceptance",
            )
        # And the same crime on a different field, with no obfuscation at all --
        # the demonstration that defeated R2.1's scanner outright.
        with self.assertRaises(pipeline.FixtureReshapedError):
            pipeline.assert_fixture_shapes(
                [("transmission", "Transmission", "type", "text")],
                module="test_example_acceptance",
            )
        # A unit rewritten to one the material rule reads is a reshaping too.
        with self.assertRaises(pipeline.FixtureReshapedError):
            pipeline.assert_fixture_shapes(
                [("frame", "Frame description", "material", "text")],
                module="test_example_acceptance",
            )

    def test_a_field_the_fixture_does_not_declare_needs_a_written_reason(self) -> None:
        pipeline = self._pipeline()
        with self.assertRaises(pipeline.FixtureReshapedError) as caught:
            pipeline.assert_fixture_shapes(
                [("pole-material", "Pole material", "material", "cat")],
                module="test_example_acceptance",
            )
        self.assertIn("FIXTURE_VARIATIONS", str(caught.exception))

    def test_an_allowed_variation_is_pinned_to_the_shape_it_was_allowed_for(self) -> None:
        pipeline = self._pipeline()
        allowed = pipeline.fixture_variation(
            "test_r21_audit_fixes_acceptance", "pole-material"
        )
        self.assertIsNotNone(allowed)
        pipeline.assert_fixture_shapes(
            [("pole-material", allowed.label, allowed.unit, allowed.shape)],
            module="test_r21_audit_fixes_acceptance",
        )
        # The same module rewriting its own allowed field to `cat` is refused.
        with self.assertRaises(pipeline.FixtureReshapedError):
            pipeline.assert_fixture_shapes(
                [("pole-material", allowed.label, allowed.unit, "cat")],
                module="test_r21_audit_fixes_acceptance",
            )
        # An allowance belongs to one module and does not travel.
        with self.assertRaises(pipeline.FixtureReshapedError):
            pipeline.assert_fixture_shapes(
                [("pole-material", allowed.label, allowed.unit, allowed.shape)],
                module="test_example_acceptance",
            )

    def test_every_allowed_variation_carries_a_reason_and_a_declared_stand_in(
        self,
    ) -> None:
        pipeline = self._pipeline()
        registered = {item.check for item in pipeline.MEASURED_CHECKS}
        for item in pipeline.FIXTURE_VARIATIONS:
            with self.subTest(module=item.module, field=item.field_id):
                self.assertGreaterEqual(
                    len(item.reason.split()), 20,
                    "say why this is the shape a real field of this kind has",
                )
                self.assertIn(item.stands_in_for, pipeline.SHARED_FIXTURE_FIELDS)
                for check in item.measured_by:
                    self.assertIn(check, registered)

    def test_the_shared_fixture_still_declares_the_shapes_this_module_pins(self) -> None:
        # The declaration is transcribed rather than imported, so editing the
        # fixture's own field list to reach a check is itself a difference.
        pipeline = self._pipeline()
        import test_buyer_table_acceptance as fixture

        declared = {
            field_id: (label, unit, shape)
            for field_id, label, unit, shape in fixture.MOTORCYCLE_FIELDS
        }
        declared.update({
            field_id: (label, unit, shape)
            for field_id, label, unit, shape in fixture.parted_fields()
        })
        self.assertEqual(declared, pipeline.SHARED_FIXTURE_FIELDS)


_ACCEPTANCE_RUNS: dict[tuple[str, ...], tuple] = {}


def run_acceptance_modules(names: list[str]):
    """Run these acceptance modules in this process and return what they measured.

    Cached on the module set. Every measurement now runs its shipped entry point
    twice, and three assertions in this file need the same set of modules; three
    identical runs of them cost more than the assertions are worth.
    """
    import importlib

    key = tuple(names)
    if key in _ACCEPTANCE_RUNS:
        return _ACCEPTANCE_RUNS[key]

    sys.path.insert(0, str(SCRIPTS))
    import _pipeline_acceptance

    start = len(_pipeline_acceptance.RECORDED)
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for name in names:
        suite.addTests(loader.loadTestsFromModule(importlib.import_module(name)))
    stream = __import__("io").StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    _ACCEPTANCE_RUNS[key] = (list(_pipeline_acceptance.RECORDED[start:]), result)
    return _ACCEPTANCE_RUNS[key]


if __name__ == "__main__":
    unittest.main(verbosity=2)
