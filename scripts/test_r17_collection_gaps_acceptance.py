#!/usr/bin/env python3
"""R17 section 2: the two places the motorcycle run stopped searching quietly.

Both are claims that outran their evidence, and both were invisible because the
sentence and the record that should contradict it live in different notes.

* Ten of eleven checked brands carried `relevant-models-found` with an
  independent review index as their catalogue source. The agent wrote
  `manufacturer catalogue not walked in this pass` in its own reason column and
  the brand still read as checked. All twenty-five candidates then came from one
  editorial roundup while a 194-row census produced none.
* Fourteen fact rows said a price was "not found in the channels checked" with
  no channel checked at all -- the availability table has no rows. On that
  record the buyer was told a motorcycle was not on sale in his country. He
  bought it the next day.

Each is measured twice through `validate_project.py`: over the real project as
the agent left it, and over a copy repaired at exactly the point the check is
about. Repair is the mutation, which is the honest direction when the fault is
an omission -- the input that has to move the number is the one without it.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from _pipeline_acceptance import (
    REAL_SECOND_PROJECT_ENV, pipeline_measurement, real_second_project_path,
)

FREEZE = "validate_project.py --gate inventory-freeze"
AVAILABILITY = "validate_project.py --gate availability-review"


def repaired_copy(replacements: dict[str, Any]) -> Path:
    """A copy of the real project with literal substitutions, per note.

    Nothing is reshaped: each replacement is a literal that occurs in the note
    named, and a replacement matching nothing fails here rather than producing a
    quietly identical copy.

    A note takes one `(old, new)` pair or a list of them. The list form arrived
    with the provenance measurement, whose mutation is one substitution per
    brand and would otherwise have to be spelled as one enormous literal.
    """
    source = real_second_project_path()
    assert source is not None
    target = Path(tempfile.mkdtemp()) / source.name
    # Notes and generated views only. The real project carries nineteen
    # megabytes of video subtitles beside its notes, and copying those three
    # times per module is thirty seconds of nothing: no gate reads them.
    shutil.copytree(
        source, target,
        ignore=lambda directory, names: [
            name for name in names
            if not (Path(directory, name).is_dir()
                    or name.lower().endswith((".md", ".html", ".json")))
        ],
    )
    for name, edits in replacements.items():
        pairs = [edits] if edits and isinstance(edits[0], str) else list(edits)
        # `rglob`, not `glob`: the gate is pointed at the project, and the
        # technical notes live one level down in `90 - Agent workspace`.
        path = next(target.rglob(name))
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            if old not in text:
                raise AssertionError(
                    f"{name}: {old!r} occurs nowhere; the copy would be identical"
                )
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    return target


class ACatalogueClaimStandsOnTheMakersSurface(unittest.TestCase):
    """`relevant-models-found` is a claim about the maker's catalogue."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_a_catalogue_claim_stands_on_the_makers_own_surface(self) -> None:
        given = real_second_project_path()
        # Every brand whose only catalogue surface was a review index moved to
        # the status the agent's own reason column already described. This is
        # the repair the run should have made, not a convenient edit: the note
        # beside each row says `manufacturer catalogue not walked in this pass`.
        # The repair is the missing surface, not a changed status. An earlier
        # version moved the ten brands to `catalogue-not-enumerated`, which drove
        # the number to zero by emptying the population the check iterates --
        # eleven triaged brands became one -- and so proved only that the check
        # reads the Status column. What it exists to read is the Surface type.
        rows = "".join(
            f"| CAT-A-{code}-OFF | {brand} | UK | manufacturer | "
            f"https://example.invalid/{code.lower()} | 2026-08-22 | accessible | "
            f"not-published | official range page | none |\n"
            for code, brand in (
                ("APR", "Aprilia"), ("BMW", "BMW"), ("DUC", "Ducati"),
                ("HUS", "Husqvarna"), ("IND", "Indian"), ("KAW", "Kawasaki"),
                ("KTM", "KTM"), ("SUZ", "Suzuki"), ("TRI", "Triumph"),
            )
        )
        repaired = repaired_copy({
            "12 \u2014 Canonical inventory.md": (
                "| CAT-A-MCN-APR |",
                rows + "| CAT-A-MCN-APR |",
            ),
        })
        record = pipeline_measurement(
            "a catalogue claim stands on the maker's own surface",
            entry_point=FREEZE,
            project=str(given),
            real_project=True,
            given=given,
            mutated=repaired,
            mutation=(
                "the nine brands triaged from a review index are given the "
                "maker's own catalogue surface they never had. Their status, "
                "their counts and the population the check iterates all stay "
                "exactly as they are; the single thing that moves is whose list "
                "the claim stands on, which is the whole of what this refuses."
            ),
            rows_seen=("gate_details", "brand_catalogue_completeness"),
            rows_fired_on=("gate_details", "catalogue_claims_without_manufacturer_surface"),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)


class AnAbsenceNamesAChannelSomebodyOpened(unittest.TestCase):
    """A phrase that names a search asserts the search happened."""

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_an_absence_names_a_channel_somebody_opened(self) -> None:
        given = real_second_project_path()
        # The claim withdrawn rather than the evidence invented: `unknown` says
        # nothing about a search and is what the row was entitled to say. Adding
        # channel rows instead would be writing the search the run never ran.
        repaired = repaired_copy({
            "20 \u2014 Canonical facts and sources.md": (
                # The package is English-only; these are the two Ukrainian
                # cells the real note carries.
                "| \u043d\u0435 \u0437\u043d\u0430\u0439\u0434\u0435\u043d\u043e \u0432 \u043f\u0435\u0440\u0435\u0432\u0456\u0440\u0435\u043d\u0438\u0445 \u043e\u0433\u043e\u043b\u043e\u0448\u0435\u043d\u043d\u044f\u0445 |",
                "| \u043d\u0435\u0432\u0456\u0434\u043e\u043c\u043e |",
            ),
        })
        record = pipeline_measurement(
            "an absence names a channel somebody opened",
            entry_point=AVAILABILITY,
            project=str(given),
            real_project=True,
            given=given,
            mutated=repaired,
            mutation=(
                "the fourteen rows claiming a completed search say `unknown` "
                "instead. The availability table stays empty in both runs, "
                "which is the point: what moves is the claim, not the evidence."
            ),
            rows_seen=("gate_details", "fact_rows_read"),
            rows_fired_on=("gate_details", "absence_claimed_without_check"),
        )
        self.assertGreater(record["rows_fired_on"], 0)
        self.assertEqual(record["rows_fired_on_mutated"], 0)

    @unittest.skipIf(real_second_project_path() is None, f"set {REAL_SECOND_PROJECT_ENV}")
    def test_the_other_repair_is_the_search_itself(self) -> None:
        """The control the measurement above cannot be: check the channels.

        Withdrawing the claim drives the number to zero, and so would a check
        that only read the sentence -- which is what the first version of this
        did, joining `M-001` against a column every real project fills with the
        model's name. So the second repair is the opposite one: leave all
        fourteen sentences exactly as written and record the search they claim.
        A check blind to the table cannot tell these two apart.
        """
        from _pipeline_acceptance import availability_gate_over

        rows = "".join(
            f"| M-{index:03d} | CH-{index:03d} | manufacturer-shop | "
            f"https://example.invalid/{index} | yes | accessible | out-of-stock | "
            f"2026-08-22 | none | none |\n"
            for index in (9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24)
        )
        searched = repaired_copy({
            "21 \u2014 Prices and availability.md": (
                "| Model/SKU | Channel ID | Channel type | URL/source | Relevant | "
                "Access status | Offer status | Checked | User help | Relevance evidence |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n",
                "| Model/SKU | Channel ID | Channel type | URL/source | Relevant | "
                "Access status | Offer status | Checked | User help | Relevance evidence |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n" + rows,
            ),
        })
        given = availability_gate_over(real_second_project_path())
        after = availability_gate_over(searched)
        self.assertEqual(
            len(given["gate_details"]["absence_claimed_without_check"]), 14
        )
        self.assertEqual(after["gate_details"]["absence_claimed_without_check"], [])
        self.assertEqual(after["gate_details"]["check_count"], 14)


if __name__ == "__main__":
    unittest.main()
