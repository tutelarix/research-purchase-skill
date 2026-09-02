#!/usr/bin/env python3
"""A reopen never exempts existing downstream work from validation."""

from __future__ import annotations

import unittest

from _pipeline_acceptance import (
    REAL_SECOND_PROJECT_ENV,
    project_report_over,
    real_second_project_path,
)
from test_r17_collection_gaps_acceptance import repaired_copy


STATE = "00 \u2014 State and next action.md"
EMPTY_REOPEN_TABLE = (
    "| Phase | Reopened | Decision ID | Document | Section | Entries | Digest | Reason |\n"
    "|---|---|---|---|---|---|---:|---|\n"
)
VALID_E0_REOPEN = (
    EMPTY_REOPEN_TABLE
    + "| E0 | 2026-08-22 | D-070 | decision-log | decision-log | 0 | "
      "sha256:000000000000 | buyer changed an intake decision |\n"
)


@unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
class ReopenReachabilityAcceptance(unittest.TestCase):
    def _report_with_e0_reopen(self) -> dict[str, object]:
        project = repaired_copy({STATE: (EMPTY_REOPEN_TABLE, VALID_E0_REOPEN)})
        return project_report_over(project)

    def test_reopen_does_not_hide_downstream_work_recorded_as_not_reached(self) -> None:
        report = self._report_with_e0_reopen()
        rows = report["phase_details"]["phase_worked_while_recorded_not_reached"]
        self.assertEqual(
            rows,
            [
                "E2 model census and inventory: 338 rows written",
                "E3 criteria and category facts: 55 rows written",
                "E4 scoring and base ranking: 8 rows written",
            ],
        )
        self.assertIn("phase-worked-while-recorded-not-reached", report["phase_issues"])

    def test_reopen_does_not_hide_scoring_built_before_inventory_freeze(self) -> None:
        report = self._report_with_e0_reopen()
        self.assertEqual(
            report["phase_details"][
                "scoring_model_rows_written_before_inventory_freeze"
            ],
            8,
        )
        self.assertIn("scoring-model-started-before-inventory-freeze", report["phase_issues"])


if __name__ == "__main__":
    unittest.main()
