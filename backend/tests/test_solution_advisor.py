from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.llm.contracts import GenerationRequest, GenerationResult, ModelCapabilities, TokenUsage
from app.solution_advisor.engine import (
    ProblemUnderstandingEngine,
    SolutionAdvisorError,
    resolve_missing_information,
    review_record,
    revise_record,
    validate_specification,
)
from app.solution_advisor.schemas import (
    ConstraintOrigin,
    ProblemSpecification,
    ReviewStatus,
    ScalarValue,
    TextCollection,
    ValueState,
)

ROOT = Path(__file__).resolve().parents[2]
CASE_FILE = ROOT / "evaluation" / "solution_advisor" / "cases.json"


class FixedProvider:
    provider_name = "fixed-test"
    model_id = "fixed-test-v1"
    execution_location = "local"
    capabilities = ModelCapabilities(
        json_output=True,
        schema_constrained_output=True,
        source="operator_configured",
    )

    def __init__(self, payload: dict[str, object], completion_reason: str = "stop") -> None:
        self.payload = payload
        self.completion_reason = completion_reason
        self.request: GenerationRequest | None = None

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.request = request
        return GenerationResult(
            text=json.dumps(self.payload),
            tool_calls=(),
            provider=self.provider_name,
            model_id=self.model_id,
            completion_reason=self.completion_reason,
            usage=TokenUsage(),
        )


class ExternalProvider(FixedProvider):
    execution_location = "external"


class SolutionAdvisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = json.loads(CASE_FILE.read_text(encoding="utf-8"))
        cls.case = next(case for case in cls.dataset["cases"] if case["case_id"] == "software-team")
        cls.fixture = cls.case["fixture_extraction"]

    def build_state(self, payload: dict[str, object] | None = None):
        provider = FixedProvider(payload or self.fixture)
        engine = ProblemUnderstandingEngine(provider)
        state = engine.understand(
            self.case["description"],
            title=self.case["title"],
            problem_id="test-software-team",
        )
        return provider, state

    def test_synthetic_vertical_slice_preserves_verified_spans(self) -> None:
        _, state = self.build_state()
        spec = state.specification
        self.assertEqual(len(spec.agents), 3)
        self.assertEqual(len(spec.roles), 3)
        self.assertEqual(len(spec.qualifications), 3)
        self.assertEqual(len(spec.objectives), 1)
        self.assertEqual(len(spec.constraints), 2)
        for record in [
            *spec.agents,
            *spec.roles,
            *spec.qualifications,
            *spec.objectives,
            *spec.constraints,
        ]:
            span = record.provenance.source_span
            self.assertIsNotNone(span)
            assert span is not None
            self.assertEqual(spec.original_description[span.start : span.end], span.quote)
        self.assertEqual(spec.readiness.status.value, "INCOMPLETE")
        self.assertFalse(spec.readiness.mathematical_model_ready)
        self.assertEqual(spec.validation.mathematical_feasibility.value, "NOT_ESTABLISHED")
        self.assertEqual(spec.future_model.status, "NOT_IMPLEMENTED")

    def test_unknown_zero_and_known_empty_remain_distinct(self) -> None:
        unknown = ScalarValue(state=ValueState.UNKNOWN)
        zero = ScalarValue(state=ValueState.KNOWN, value=0)
        unknown_collection = TextCollection(state=ValueState.UNKNOWN)
        known_empty = TextCollection(state=ValueState.KNOWN, items=[])
        self.assertIsNone(unknown.value)
        self.assertEqual(zero.value, 0)
        self.assertNotEqual(unknown_collection.state, known_empty.state)
        with self.assertRaises(ValueError):
            ScalarValue(state=ValueState.KNOWN)

    def test_mismatched_explicit_source_quote_is_dropped_and_reported(self) -> None:
        changed = json.loads(json.dumps(self.fixture))
        changed["agents"][0]["source_quote"] = "Alice is a certified surgeon"
        _, state = self.build_state(changed)
        self.assertEqual(len(state.specification.agents), 2)
        self.assertIn(
            "SOURCE_QUOTE_NOT_FOUND",
            {item.code for item in state.specification.missing_information},
        )
        for item in state.specification.agents:
            span = item.provenance.source_span
            self.assertIsNotNone(span)
            assert span is not None
            self.assertEqual(
                state.specification.original_description[span.start : span.end], span.quote
            )

    def test_omitted_nonempty_collection_states_are_normalized_only(self) -> None:
        changed = json.loads(json.dumps(self.fixture))
        for field in (
            "agents_state",
            "roles_state",
            "groups_state",
            "resources_state",
            "qualifications_state",
            "objectives_state",
            "constraints_state",
        ):
            changed.pop(field, None)
        _, state = self.build_state(changed)
        self.assertEqual(state.specification.agents_state, ValueState.KNOWN)
        self.assertEqual(state.specification.roles_state, ValueState.KNOWN)
        self.assertEqual(state.specification.constraints_state, ValueState.KNOWN)
        self.assertEqual(state.specification.groups_state, ValueState.UNKNOWN)

    def test_explicit_unknown_with_items_is_not_overwritten(self) -> None:
        changed = json.loads(json.dumps(self.fixture))
        changed["agents_state"] = "UNKNOWN"
        with self.assertRaises(SolutionAdvisorError) as captured:
            self.build_state(changed)
        self.assertIn(
            "COLLECTION_STATE_CONFLICT", captured.exception.diagnostics["validator_codes"]
        )

    def test_invalid_provider_schema_has_sanitized_diagnostics(self) -> None:
        provider = FixedProvider({"private_input_text": "must not be logged"}, "length")
        engine = ProblemUnderstandingEngine(provider)
        with self.assertRaises(SolutionAdvisorError) as captured:
            engine.understand(self.case["description"])
        error = captured.exception
        self.assertEqual(error.code, "OUTPUT_TRUNCATED")
        self.assertEqual(error.diagnostics["completion_reason"], "length")
        self.assertNotIn("must not be logged", json.dumps(error.diagnostics))
        self.assertEqual(len(error.diagnostics["response_sha256"]), 64)

    def test_external_inference_is_blocked_by_default(self) -> None:
        with self.assertRaisesRegex(SolutionAdvisorError, "External inference is disabled"):
            ProblemUnderstandingEngine(ExternalProvider(self.fixture))

    def test_user_text_is_sent_as_untrusted_data_without_tools(self) -> None:
        provider, _ = self.build_state()
        assert provider.request is not None
        self.assertEqual(provider.request.tools, ())
        self.assertIn("untrusted data", provider.request.messages[0].content)
        self.assertIn("<problem_description>", provider.request.messages[1].content)
        self.assertEqual(provider.request.deadline_seconds, 30)
        self.assertEqual(provider.request.max_output_tokens, 768)

    def test_unconfirmed_constraint_stays_inactive_until_review(self) -> None:
        _, state = self.build_state()
        constraint = state.specification.constraints[0]
        self.assertFalse(constraint.active)
        reviewed = review_record(
            state,
            constraint.constraint_id,
            ReviewStatus.CONFIRMED,
            reviewer="synthetic-review-test",
            synthetic_fixture=True,
        )
        self.assertTrue(reviewed.specification.constraints[0].active)
        self.assertEqual(reviewed.revision, state.revision + 1)
        self.assertTrue(reviewed.events[-1].synthetic_fixture)
        self.assertEqual(state.specification.constraints[0].review_status, ReviewStatus.PENDING)

    def test_conflict_scope_is_preserved_without_normalization(self) -> None:
        _, state = self.build_state()
        conflict = next(
            item for item in state.specification.constraints if item.category.value == "CONFLICT"
        )
        self.assertEqual(conflict.scope, "same role")
        self.assertEqual(conflict.origin, ConstraintOrigin.EXPLICIT)

    def test_multiturn_correction_preserves_revision_and_source(self) -> None:
        _, state = self.build_state()
        alice = next(item for item in state.specification.agents if item.name == "Alice")
        self.assertEqual(alice.availability.state, ValueState.UNKNOWN)
        statement = "Correction: Alice can work evenings only."
        revised = revise_record(
            state,
            alice.entity_id,
            {"availability": {"state": "KNOWN", "value": "evenings"}},
            user_statement=statement,
        )
        updated = next(item for item in revised.specification.agents if item.name == "Alice")
        self.assertEqual(updated.availability.value, "evenings")
        self.assertEqual(updated.review_status, ReviewStatus.PENDING)
        self.assertEqual(updated.provenance.source_span.quote, statement)
        self.assertEqual(revised.events[-1].source_statement, statement)
        self.assertEqual(revised.events[-1].changed_fields, ["availability"])
        self.assertEqual(alice.availability.state, ValueState.UNKNOWN)

    def test_multiturn_correction_rejects_protected_fields(self) -> None:
        _, state = self.build_state()
        with self.assertRaisesRegex(SolutionAdvisorError, "allowlist"):
            revise_record(
                state,
                state.specification.agents[0].entity_id,
                {"review_status": "CONFIRMED"},
                user_statement="Please confirm this record.",
            )

    def test_clarification_answer_is_a_revision_and_does_not_claim_feasibility(self) -> None:
        _, state = self.build_state()
        missing = next(item for item in state.specification.missing_information if item.blocking)
        answer = "Every listed role must be staffed by exactly one person."
        revised = resolve_missing_information(
            state,
            missing.item_id,
            answer,
            actor="synthetic-demo-user",
        )
        resolved = next(
            item
            for item in revised.specification.missing_information
            if item.item_id == missing.item_id
        )
        self.assertFalse(missing.resolved)
        self.assertTrue(resolved.resolved)
        self.assertEqual(resolved.resolution_statement, answer)
        self.assertEqual(resolved.resolution_event_id, revised.events[-1].event_id)
        self.assertEqual(revised.revision, state.revision + 1)
        self.assertTrue(revised.events[-1].synthetic_fixture)
        self.assertEqual(revised.specification.readiness.status.value, "READY_FOR_HUMAN_REVIEW")
        self.assertFalse(revised.specification.readiness.mathematical_model_ready)
        self.assertEqual(
            revised.specification.validation.mathematical_feasibility.value,
            "NOT_ESTABLISHED",
        )

    def test_referential_validation_reports_unresolved_names(self) -> None:
        _, state = self.build_state()
        spec_data = state.specification.model_dump(mode="python")
        spec_data["constraints"][0]["unresolved_entity_names"] = ["Not in the roster"]
        spec = ProblemSpecification.model_validate(spec_data)
        report = validate_specification(spec)
        self.assertIn(
            "UNRESOLVED_CONSTRAINT_ENTITY",
            {issue.code for issue in report.warnings},
        )
        self.assertEqual(report.mathematical_feasibility.value, "NOT_ESTABLISHED")

    def test_all_twelve_synthetic_case_ids_are_unique_and_data_is_local(self) -> None:
        cases = self.dataset["cases"]
        ids = [case["case_id"] for case in cases]
        self.assertEqual(len(ids), 12)
        self.assertEqual(len(set(ids)), 12)
        serialized = json.dumps(self.dataset)
        self.assertNotIn("source_document_id", serialized)
        self.assertNotIn("pdf_path", serialized)


if __name__ == "__main__":
    unittest.main()
