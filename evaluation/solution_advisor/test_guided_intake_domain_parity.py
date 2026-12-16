"""Cross-check the frontend's bounded synthetic cases against existing domain rules."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.solution_advisor.engine import validate_specification
from app.solution_advisor.schemas import Hardness, ScalarValue, ValueState

from evaluation.solution_advisor.synthetic_constraint_admission import (
    Admission,
    SourceMeaning,
    assess_min_staff_admission,
)
from evaluation.solution_advisor.test_synthetic_constraint_admission import hard_fixture

_ROOT = Path(__file__).resolve().parents[2]
_VECTOR_FILE = _ROOT / "frontend/tests/fixtures/advisor-guided-intake-parity.json"


def people(value: int | None) -> ScalarValue:
    if value is None:
        return ScalarValue()
    return ScalarValue(state=ValueState.KNOWN, value=value, unit="person")


class GuidedIntakeDomainParityTests(unittest.TestCase):
    def test_frontend_vectors_preserve_domain_staffing_values_and_conflict(self) -> None:
        vectors = json.loads(_VECTOR_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(vectors), 4)
        for vector in vectors:
            with self.subTest(case=vector["id"]):
                expected = vector["expected"]
                minimum = expected["minimum"]
                maximum = expected["maximum"]
                count = 0 if minimum is None else minimum
                quote = (
                    "The QA minimum is unknown."
                    if minimum is None
                    else f"QA must have at least {count} people."
                )
                meaning = (
                    SourceMeaning.UNKNOWN if minimum is None else SourceMeaning.EXPLICIT_REQUIREMENT
                )
                spec, review = hard_fixture(quote, count=count, meaning=meaning)
                role = spec.roles[0]
                role.minimum_staff = people(minimum)
                role.maximum_staff = people(maximum)
                spec.constraints[0].parameters = {"minimum_staff": people(minimum)}
                spec.validation = validate_specification(spec)
                error_codes = {issue.code for issue in spec.validation.errors}

                self.assertEqual(role.minimum_staff.value, minimum)
                self.assertEqual(role.maximum_staff.value, maximum)
                self.assertEqual(
                    role.minimum_staff.state,
                    ValueState.UNKNOWN if minimum is None else ValueState.KNOWN,
                )
                self.assertEqual(
                    role.maximum_staff.state,
                    ValueState.UNKNOWN if maximum is None else ValueState.KNOWN,
                )
                self.assertEqual(
                    "MINIMUM_EXCEEDS_MAXIMUM" in error_codes,
                    expected["problem"] == "MINIMUM_EXCEEDS_MAXIMUM",
                )
                self.assertEqual(
                    assess_min_staff_admission(spec, "c-qa", review),
                    Admission(expected["pythonMinimum"]),
                )
                # A single bound can be admitted without making the whole draft confirmable.
                if vector["id"] == "maximum-unknown":
                    self.assertFalse(expected["confirm"])

    def test_explicit_preference_remains_outside_the_hard_set(self) -> None:
        spec, review = hard_fixture(
            "Prefer 2 people for QA.",
            meaning=SourceMeaning.PREFERENCE,
            hardness=Hardness.SOFT,
        )
        self.assertEqual(
            assess_min_staff_admission(spec, "c-qa", review),
            Admission.NOT_HARD_CANDIDATE,
        )


if __name__ == "__main__":
    unittest.main()
