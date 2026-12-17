from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

from app.solution_advisor.schemas import Hardness, ProvenanceKind, ReviewStatus, ValueState
from pydantic import ValidationError

from evaluation.solution_advisor.guided_intake_bridge import (
    SyntheticIntakeEnvelope,
    main,
    map_synthetic_intake,
)

_VECTORS = (
    Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/guided-intake-bridge-v1.json"
)


class GuidedIntakeBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures = json.loads(_VECTORS.read_text(encoding="utf-8"))

    def test_shared_wire_fixtures_map_to_domain_validation_and_source_spans(self) -> None:
        for fixture in self.fixtures:
            with self.subTest(fixture=fixture["id"]):
                wire = SyntheticIntakeEnvelope.model_validate(fixture["envelope"])
                result = map_synthetic_intake(wire)
                spec = result.state.specification
                self.assertEqual(result.contract_version, 1)
                self.assertEqual(result.draft_revision, wire.draft_revision)
                self.assertEqual(spec.specification_version, wire.draft_revision + 1)
                self.assertEqual(result.state.revision, spec.specification_version)
                self.assertEqual(result.reported_local_review, wire.local_review)
                self.assertEqual(
                    [issue.code for issue in spec.validation.errors],
                    fixture["expected"]["domain_error_codes"],
                )
                self.assertEqual(len(spec.constraints), fixture["expected"]["constraints"])
                self.assertEqual(len(spec.roles), int(wire.choices.role is not None))
                self.assertEqual(len(spec.objectives), int(wire.choices.goal is not None))
                if spec.roles:
                    role = spec.roles[0]
                    self.assertEqual(role.minimum_staff.value, wire.choices.minimum)
                    self.assertEqual(role.maximum_staff.value, wire.choices.maximum)
                    if wire.choices.maximum is None:
                        self.assertEqual(role.maximum_staff.state, ValueState.UNKNOWN)
                for row in (*spec.roles, *spec.objectives, *spec.constraints):
                    span = row.provenance.source_span
                    self.assertIsNotNone(span)
                    self.assertEqual(spec.original_description[span.start : span.end], span.quote)
                    self.assertTrue(row.provenance.message_id.startswith("synthetic-preset:"))
                    self.assertEqual(row.provenance.kind, ProvenanceKind.SYSTEM_SUGGESTION)
                    self.assertEqual(row.review_status, ReviewStatus.PENDING)
                self.assertFalse(any(record.active for record in spec.constraints))
                self.assertFalse(spec.readiness.mathematical_model_ready)
                self.assertFalse(spec.readiness.solver_ready)
                self.assertEqual(result.state.events, [])
                self.assertIsNone(result.state.inference)
                self.assertIsNone(spec.candidate_model.selected_model)

    def test_zero_and_soft_preference_survive_local_confirmation_without_activation(self) -> None:
        wire = SyntheticIntakeEnvelope.model_validate(self.fixtures[0]["envelope"])
        result = map_synthetic_intake(wire)
        spec = result.state.specification
        self.assertEqual(result.reported_local_review, "LOCAL_SYNTHETIC_CONFIRMED")
        self.assertEqual(spec.roles[0].minimum_staff.state, ValueState.KNOWN)
        self.assertEqual(spec.roles[0].minimum_staff.value, 0)
        self.assertEqual(
            [item.hardness for item in spec.constraints], [Hardness.HARD] * 2 + [Hardness.SOFT]
        )
        self.assertEqual([item.operator for item in spec.constraints[:2]], [">=", "<="])
        self.assertEqual(spec.objectives[0].measure, "role_coverage")
        self.assertFalse(spec.constraints[-1].active)
        self.assertEqual(result.model_dump_json(), map_synthetic_intake(wire).model_dump_json())

    def test_applied_unknown_and_unapplied_are_distinct_without_inference(self) -> None:
        known_partial = map_synthetic_intake(
            SyntheticIntakeEnvelope.model_validate(self.fixtures[2]["envelope"])
        ).state.specification
        unapplied = map_synthetic_intake(
            SyntheticIntakeEnvelope.model_validate(self.fixtures[3]["envelope"])
        ).state.specification
        for spec in (known_partial, unapplied):
            self.assertIsNone(spec.roles[0].maximum_staff.value)
            self.assertEqual(spec.roles[0].maximum_staff.state, ValueState.UNKNOWN)
        self.assertIn("maximum: explicitly unknown.", known_partial.original_description)
        self.assertIn("maximum: not applied.", unapplied.original_description)
        for spec, code in [
            (known_partial, "PRESET_EXPLICITLY_UNKNOWN"),
            (unapplied, "PRESET_NOT_APPLIED"),
        ]:
            item = next(
                item
                for item in spec.missing_information
                if item.field_path == "roles.maximum_staff"
            )
            self.assertEqual(item.code, code)
        no_target = map_synthetic_intake(
            SyntheticIntakeEnvelope.model_validate(self.fixtures[4]["envelope"])
        ).state.specification
        self.assertEqual(no_target.roles, [])
        self.assertTrue(all(not row.affected_entity_ids for row in no_target.constraints))
        self.assertTrue(all(row.unresolved_entity_names for row in no_target.constraints))

    def test_reported_local_confirmation_does_not_clear_domain_conflict(self) -> None:
        envelope = deepcopy(self.fixtures[1]["envelope"])
        envelope["local_review"] = "LOCAL_SYNTHETIC_CONFIRMED"
        result = map_synthetic_intake(SyntheticIntakeEnvelope.model_validate(envelope))
        spec = result.state.specification
        self.assertIn("MINIMUM_EXCEEDS_MAXIMUM", spec.readiness.blocking_issues)
        self.assertFalse(spec.readiness.solver_ready)
        self.assertFalse(any(record.active for record in spec.constraints))
        self.assertEqual(result.state.events, [])

    def test_closed_input_rejects_non_fixture_or_unapplied_values(self) -> None:
        for label in ("foreign-source", "boolean-count", "extra-field", "unapplied", "order"):
            with self.subTest(label=label):
                wire = deepcopy(self.fixtures[0]["envelope"])
                if label == "foreign-source":
                    wire["source"] = "LIVE"
                elif label == "boolean-count":
                    wire["choices"]["minimum"] = False
                elif label == "extra-field":
                    wire["reviewer"] = "synthetic test placeholder"
                elif label == "unapplied":
                    wire["applied"].remove("minimum")
                else:
                    wire["applied"].reverse()
                with self.assertRaises(ValidationError):
                    SyntheticIntakeEnvelope.model_validate(wire)

    def test_cli_renders_only_a_named_fixture(self) -> None:
        capture = io.StringIO()
        with redirect_stdout(capture):
            main(["--fixture", "known-zero-soft"])
        parsed = json.loads(capture.getvalue())
        self.assertEqual(parsed["source_kind"], "SYNTHETIC_PRESET")
        self.assertFalse(parsed["state"]["specification"]["readiness"]["solver_ready"])


if __name__ == "__main__":
    unittest.main()
