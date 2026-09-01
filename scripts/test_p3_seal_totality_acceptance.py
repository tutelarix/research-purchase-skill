#!/usr/bin/env python3
"""Acceptance invariants for P3-12, P3-13 and P3-14 (delta audit C-036).

P3-13 is the systemic one: every validator in this package is written as
"for each row, check X", and an empty table scores such a check perfect.  The
tests here state the rule -- a phase must require the rows it exists to
produce, and a reference must point at something that exists -- rather than the
single table that happened to expose it.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from _decision_provenance import validate_hard_constraint_provenance
from _phase_contract import (
    APPEND_ONLY_SEALS,
    PHASE_SECTION_OWNERS,
    PHASES,
    SECTIONS_SEALED_BY_NO_PHASE,
    phase_artifact_digest,
    phase_owned_sections,
)
from _process_contract import validate_intake_review
from _project_manifest import TEMPLATE_DIRECTORY, load_manifest
from test_package9a_acceptance import json_output, managed_note, run_script
from test_pilot_recovery_acceptance import complete_e0, init_standard, plain_validate
from test_p3_phase_section_acceptance import append_to_section


def close_e0(project: Path):
    return run_script(
        "close_phase.py", "--path", str(project), "--phase", "E0",
        "--profile", "standard", "--agent-mode", "true-independent",
    )


def blank_section_table(content: str, marker: str) -> str:
    """Restore one section's table to headers only, leaving the rest alone."""
    token = f"<!-- research-purchase:section={marker} -->"
    start = content.index(token) + len(token)
    following = content.find("<!-- research-purchase:section=", start)
    end = len(content) if following < 0 else following
    kept, dropped = [], 0
    for line in content[start:end].splitlines():
        if line.lstrip().startswith("|"):
            dropped += 1
            if dropped > 2:
                continue
        kept.append(line)
    return content[:start] + "\n".join(kept) + content[end:]


class SealTotalityAcceptance(unittest.TestCase):
    # ---- P3-13 -------------------------------------------------------
    def test_p3_13_e0_cannot_close_with_an_empty_requirements_table(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            contract = managed_note(project, "decision-contract")
            contract.write_text(
                blank_section_table(contract.read_text(encoding="utf-8"), "requirements"),
                encoding="utf-8",
            )
            result = close_e0(project)
            report = json_output(result)
            self.assertNotEqual(result.returncode, 0, report)
            self.assertFalse(report["closed"])
            self.assertIn("intake-requirements-missing", report["gate_result"]["issues"])

    def test_p3_13_an_empty_table_no_longer_makes_provenance_pass_unread(self) -> None:
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-002 | US-002 | user-stated | D-002 | D-003 |
"""
        report = validate_hard_constraint_provenance(contract, "### D-002\n### D-003\n")
        self.assertFalse(report["valid"], report)
        self.assertIn("hard-constraint-provenance-requirement-unknown", report["issues"])

    def test_p3_13_a_reference_must_point_at_a_requirement_that_exists(self) -> None:
        contract = """<!-- research-purchase:section=requirements -->
| ID | Requirement | Type | Kind | Cardinality | Boundary | Why | Decision |
|---|---|---|---|---|---|---|---|
| H-001 | weight | soft-threshold | product | single | 6 kg | carried | D-001 |
<!-- research-purchase:section=hard-constraint-provenance -->
| Constraint | Source item | Authority | Hard decision | Fresh confirmation |
|---|---|---|---|---|
| H-404 | US-002 | user-stated | D-001 | D-001 |
"""
        report = validate_intake_review(contract, "", "### D-001\nok", "single-pass")
        self.assertIn("intake-provenance-requirement-unknown", report["issues"])

    def test_p3_13_guard_a_real_intake_still_closes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            result = close_e0(project)
            self.assertEqual(result.returncode, 0, result.stdout)

    # ---- P3-12 -------------------------------------------------------
    def test_p3_12_rewriting_a_sealed_decision_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            self.assertEqual(close_e0(project).returncode, 0)
            self.assertEqual(plain_validate(project)["issues"], [])
            log = managed_note(project, "decision-log")
            text = log.read_text(encoding="utf-8")
            tampered = text.replace("### D-001", "### D-001 rewritten after the seal", 1)
            self.assertNotEqual(tampered, text, "fixture: no D-001 block to tamper with")
            log.write_text(tampered, encoding="utf-8")
            self.assertIn(
                "phase-e0-section-seal-mismatch", plain_validate(project)["issues"]
            )

    def test_p3_12_a_later_decision_is_a_legal_append(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            self.assertEqual(close_e0(project).returncode, 0)
            log = managed_note(project, "decision-log")
            log.write_text(
                append_to_section(
                    log.read_text(encoding="utf-8"), "decision-log",
                    "### D-050 -- buyer widened the market during E2",
                ),
                encoding="utf-8",
            )
            self.assertEqual(plain_validate(project)["issues"], [])

    def test_p3_12_a_project_without_the_seal_table_warns_instead_of_passing(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = init_standard(Path(raw), language="uk")
            complete_e0(project)
            self.assertEqual(close_e0(project).returncode, 0)
            state = managed_note(project, "state")
            text = state.read_text(encoding="utf-8")
            start = text.index("<!-- research-purchase:section=phase-section-seals -->")
            end = text.index("<!-- research-purchase:section=route-handoff -->")
            state.write_text(text[:start] + text[end:], encoding="utf-8")
            report = plain_validate(project)
            self.assertTrue(
                any(w.startswith("phase-section-seal-unrecorded:E0/decision-log")
                    for w in report["phase_warnings"]), report["phase_warnings"]
            )

    # ---- P3-14 -------------------------------------------------------
    def test_p3_14_e5_appending_a_ranking_run_does_not_break_the_e4_seal(self) -> None:
        files = {
            "p": "<!-- research-purchase:id=preferences -->\nvalue functions\n",
            "u": "<!-- research-purchase:id=user-shortlist -->\nprofiles for the buyer\n",
            "s": (
                "<!-- research-purchase:id=shortlist -->\n"
                "<!-- research-purchase:section=scoring-skip -->\n"
                "| Decision | Reason | Location | Status |\n|---|---|---|---|\n"
                "<!-- research-purchase:section=ranking-history -->\n"
                "| Run | Role |\n|---|---|\n| RUN-1 | base |\n"
            ),
        }
        stage = PHASES[4][0]
        before = phase_artifact_digest(files, PHASES[4][2], stage=stage)
        files["s"] += "| RUN-2 | narrowing |\n"
        self.assertEqual(before, phase_artifact_digest(files, PHASES[4][2], stage=stage))
        files["s"] = files["s"].replace("| RUN-1 | base |", "| RUN-1 | rewritten |")
        self.assertEqual(before, phase_artifact_digest(files, PHASES[4][2], stage=stage))
        self.assertIn("ranking-history", APPEND_ONLY_SEALS["E4"]["shortlist"])

    # ---- the contract that keeps ownership total ----------------------
    def test_every_section_is_sealed_by_a_phase_or_excused_by_name(self) -> None:
        """A new section marker in a template must be assigned, not forgotten."""
        sealed_by: dict[str, list[str]] = {}
        for stage, _gate, document_ids in PHASES:
            for document_id in document_ids:
                sealed_by.setdefault(document_id, []).append(stage.split()[0])
        orphans: list[str] = []
        for document in load_manifest()["documents"]:
            template = document.get("template")
            if not template or not (TEMPLATE_DIRECTORY / template).is_file():
                continue
            document_id = str(document["id"])
            text = (TEMPLATE_DIRECTORY / template).read_text(encoding="utf-8")
            for marker in dict.fromkeys(
                re.findall(r"research-purchase:section=([a-z0-9-]+)", text)
            ):
                covered = any(
                    phase_owned_sections(phase, document_id) is None
                    or marker in phase_owned_sections(phase, document_id)
                    for phase in sealed_by.get(document_id, [])
                )
                append_only = any(
                    marker in APPEND_ONLY_SEALS.get(phase, {}).get(document_id, ())
                    for phase in APPEND_ONLY_SEALS
                )
                excused = (document_id, marker) in SECTIONS_SEALED_BY_NO_PHASE
                if not (covered or append_only or excused):
                    orphans.append(f"{document_id}/{marker}")
        self.assertEqual(orphans, [], "sections sealed by nothing and excused by nothing")

    def test_no_optional_section_moves_a_sealed_digest_wherever_it_lives(self) -> None:
        """C4-2. R11-F3's class, closed where it belongs instead of narrowed.

        R11-F3: a section added to a phase's ownership and not to the optional
        set silently re-stamps the sealed digest of every project that closed
        that phase before the section existed -- a tamper alarm our own upgrade
        trips. It was found by an auditor, not by the suite.

        The test that would have caught it lives in the buyer-table module and
        reads the decision contract only. R12 put four optional sections on the
        shortlist and R14 two more elsewhere; rather than move that test, R13
        made it skip markers it could not find, so the newer sections went
        uncovered and the class was auditor-only again.

        This walks **every** optional section, in whatever document owns it,
        against **every** phase that owns it. Adding a section to a phase and
        forgetting the optional set fails here.
        """
        from _phase_contract import (
            OPTIONAL_PHASE_SECTIONS,
            PHASE_SECTION_OWNERS,
            _section_for_digest,
            phase_document_projection,
            phase_owned_sections,
        )

        manifest = load_manifest()
        template_of = {
            str(item["id"]): TEMPLATE_DIRECTORY / str(item["template"])
            for item in manifest["documents"]
            if item.get("template")
        }
        checked = 0
        for phase, owners in PHASE_SECTION_OWNERS.items():
            for document_id, markers in owners.items():
                optional = [m for m in markers if m in OPTIONAL_PHASE_SECTIONS]
                if not optional:
                    continue
                path = template_of.get(document_id)
                if path is None or not path.is_file():
                    continue
                legacy = path.read_text(encoding="utf-8")
                for marker in optional:
                    token = f"<!-- research-purchase:section={marker} -->"
                    if token not in legacy:
                        continue
                    start = legacy.index(token)
                    following = legacy.find(
                        "<!-- research-purchase:section=", start + len(token)
                    )
                    legacy = (
                        legacy[:start] + (legacy[following:] if following >= 0 else "")
                    )
                required = tuple(
                    m for m in (phase_owned_sections(phase, document_id) or ())
                    if m not in OPTIONAL_PHASE_SECTIONS
                )
                expected = "\n".join(
                    _section_for_digest(legacy, marker) for marker in required
                )
                checked += 1
                with self.subTest(phase=phase, document=document_id):
                    self.assertEqual(
                        phase_document_projection(legacy, phase, document_id),
                        expected,
                        f"an absent optional section still contributes to {phase}"
                        f"/{document_id}, so adding it re-stamps every sealed digest",
                    )
        # The walk has to have found something, or it proves nothing.
        self.assertGreaterEqual(checked, 3)

    def test_every_optional_section_is_owned_by_some_phase(self) -> None:
        """The other half: a marker in the optional set that no phase owns is a
        line nobody reads, and the E6 queue records one such."""
        from _phase_contract import OPTIONAL_PHASE_SECTIONS, PHASE_SECTION_OWNERS

        owned = {
            marker
            for owners in PHASE_SECTION_OWNERS.values()
            for markers in owners.values()
            for marker in markers
        }
        self.assertEqual(sorted(OPTIONAL_PHASE_SECTIONS - owned), [])

    def test_every_excused_section_carries_a_reason(self) -> None:
        for key, reason in SECTIONS_SEALED_BY_NO_PHASE.items():
            with self.subTest(section=key):
                self.assertTrue(reason.strip(), key)
                self.assertGreater(len(reason.split()), 4, key)


if __name__ == "__main__":
    unittest.main()
