#!/usr/bin/env python3
"""The operational skill keeps its north star visible and internal machinery hidden."""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SkillFocusContractAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.workflow = (ROOT / "references" / "workflow.md").read_text(
            encoding="utf-8"
        )

    def test_north_star_says_full_interesting_model_set_before_choice(self) -> None:
        self.assertIn("Find the full set of interesting models", self.skill)
        self.assertIn("do not hide a promising option", self.skill)

    def test_capability_preflight_precedes_mode_and_file_choice(self) -> None:
        preflight = self.skill.index("Capability preflight")
        self.assertLess(preflight, self.skill.index("Ask whether to work in chat"))
        self.assertIn("browser/search", self.skill[preflight:preflight + 700])
        self.assertIn("bundled scripts", self.skill[preflight:preflight + 700])

    def test_each_phase_names_done_user_and_internal_contracts(self) -> None:
        starts = list(re.finditer(r"^## E([0-8])\b", self.workflow, re.MULTILINE))
        self.assertEqual([match.group(1) for match in starts], list("012345678"))
        for index, match in enumerate(starts):
            end = starts[index + 1].start() if index + 1 < len(starts) else len(self.workflow)
            section = self.workflow[match.start():end]
            with self.subTest(phase=match.group(1)):
                self.assertIn("**Done when:**", section)
                self.assertIn("**User sees:**", section)
                self.assertIn("**Internal only:**", section)

    def test_operational_workflow_has_no_pilot_story(self) -> None:
        lowered = self.workflow.casefold()
        for phrase in (
            "third pilot", "motorcycle run", "motorcycle buyer",
            "the buyer's correction", "this sentence used to say",
        ):
            self.assertNotIn(phrase, lowered)

    def test_search_invariants_remain_discoverable(self) -> None:
        modes = (ROOT / "references" / "modes-and-language.md").read_text(
            encoding="utf-8"
        )
        combined = self.skill + "\n" + self.workflow + "\n" + modes
        for token in (
            "true-independent", "sequential-rederivation", "single-pass",
            "catalog", "retail", "experience", "adjacent", "A ∪ B",
            "mentioned_models", "pending-verification",
        ):
            self.assertIn(token, combined)
        self.assertIn("independent parallel research", self.skill)
        self.assertIn("a second fresh pass by the same agent", self.skill)
        self.assertIn("one coordinated pass", self.skill)
        self.assertIn("The buyer never sees a machine identifier", self.skill)


if __name__ == "__main__":
    unittest.main()
