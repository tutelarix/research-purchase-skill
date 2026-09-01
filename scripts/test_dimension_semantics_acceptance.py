#!/usr/bin/env python3
"""Acceptance rules for physical dimensions whose axis order is not evidence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _pipeline_acceptance import (
    REAL_PROJECT_ENV,
    notes_with,
    pipeline_measurement,
    project_notes,
    real_project_path,
    table_over,
)
from build_category_table import infer_type
from test_buyer_table_acceptance import category_gate, prepare_project
from test_package9a_acceptance import managed_note


class DimensionSemanticsAcceptance(unittest.TestCase):
    def test_a_physical_tuple_is_text_while_scalar_parts_stay_numeric(self) -> None:
        dimensions = [
            "442 x 420 x 161",
            "520 \u00d7 165 \u00d7 566",
            "600 x 300 x 240",
        ]
        self.assertEqual(infer_type(dimensions, "mm"), "text")
        self.assertEqual(infer_type(["442", "520", "600"], "mm"), "num")

    def test_a_number_part_rejects_an_unlabelled_physical_tuple(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            project = prepare_project(Path(raw), with_parts=True)
            facts = managed_note(project, "facts")
            content = facts.read_text(encoding="utf-8")
            changed = content.replace(
                "| MC-001 | waterproofing | tent | 3000 | mm |",
                "| MC-001 | waterproofing | tent | 3000 x 9000 x 2100 | mm |",
                1,
            )
            self.assertNotEqual(changed, content)
            facts.write_text(changed, encoding="utf-8")

            report = category_gate(project)
            self.assertFalse(report["gate_valid"], report)
            self.assertIn(
                "category-profile-composite-dimension-in-number-part",
                report["gate_issues"],
            )
            self.assertEqual(
                report["gate_details"]["composite_dimension_number_parts"],
                [
                    {
                        "model_key": "MC-001",
                        "field_id": "waterproofing",
                        "part_id": "tent",
                        "value": "3000 x 9000 x 2100",
                        "unit": "mm",
                    }
                ],
            )

    @unittest.skipUnless(
        real_project_path(), f"set {REAL_PROJECT_ENV} to a real project directory"
    )
    def test_a_physical_tuple_never_becomes_one_numeric_axis_on_real_data(self) -> None:
        source = real_project_path()
        assert source is not None
        notes = project_notes(source)
        output = table_over(notes)

        # The completed tent run records sleeping dimensions as raw tuples.
        # They remain visible, but the first number is no longer a sort key.
        self.assertEqual(output["field_types"]["F-04"], "text")
        self.assertIn("F-04", output["composite_dimension_columns"])

        pipeline_measurement(
            "an ordered physical tuple never becomes one numeric axis",
            entry_point="build_category_table.py",
            project=str(source),
            real_project=True,
            given=notes,
            mutated=notes_with(
                notes,
                {
                    "| M-001 | F-10 | 190 | \u0441\u043c | verified-primary |":
                        "| M-001 | F-10 | 190 x 80 x 30 | \u0441\u043c | verified-primary |",
                },
            ),
            mutation=(
                "one scalar physical measurement becomes the unlabeled three-axis "
                "tuple this check exists to keep out of numeric sorting"
            ),
            rows_seen=("rows",),
            rows_fired_on=("composite_dimension_columns",),
        )


if __name__ == "__main__":
    unittest.main()
