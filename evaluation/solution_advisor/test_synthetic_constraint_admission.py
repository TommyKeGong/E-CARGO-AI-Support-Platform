"""Offline synthetic assertions; no model, service, or reviewer identity."""

from __future__ import annotations

import unittest
from dataclasses import replace
from hashlib import sha256

from app.solution_advisor.engine import (
    active_blockers,
    apply_staffing_reply,
    interpret_staffing_reply,
    open_staffing_clarification,
    record_staffing_reply,
    validate_staffing_binding,
)
from app.solution_advisor.schemas import (
    BindingPhase,
    ConstraintCategory,
    ConstraintOrigin,
    ConstraintRecord,
    Hardness,
    MissingInformation,
    ProblemCategory,
    ProblemSpecification,
    ProblemState,
    Provenance,
    ProvenanceKind,
    ReviewStatus,
    RoleRecord,
    ScalarValue,
    SourceSpan,
    ValueState,
)

from evaluation.solution_advisor.synthetic_constraint_admission import (
    Admission,
    LocalConsistency,
    SourceMeaning,
    SyntheticConstraintReview,
    assess_min_staff_admission,
)


def known_people(count: int) -> ScalarValue:
    return ScalarValue(state=ValueState.KNOWN, value=count, unit="person")


def roles() -> list[RoleRecord]:
    return [
        RoleRecord(entity_id="r-qa", name="QA", provenance=Provenance()),
        RoleRecord(
            entity_id="r-build",
            name="Build",
            provenance=Provenance(),
            minimum_staff=known_people(0),
        ),
    ]


def spec_for(text: str) -> ProblemSpecification:
    return ProblemSpecification(
        problem_id="synthetic-min-staff",
        title="Handwritten fixture",
        original_description=text,
        category=ProblemCategory.ASSIGNMENT,
        roles_state=ValueState.KNOWN,
        roles=roles(),
        constraints_state=ValueState.KNOWN,
        specification_version=7,
    )


def hard_fixture(
    quote: str = "QA must have at least 2 people.",
    *,
    count: int = 2,
    meaning: SourceMeaning = SourceMeaning.EXPLICIT_REQUIREMENT,
    hardness: Hardness = Hardness.HARD,
    origin: ConstraintOrigin = ConstraintOrigin.EXPLICIT,
) -> tuple[ProblemSpecification, SyntheticConstraintReview]:
    prefix = "Synthetic team. "
    spec = spec_for(prefix + quote)
    anchor = (len(prefix), len(spec.original_description), quote)
    span = SourceSpan(start=anchor[0], end=anchor[1], quote=anchor[2])
    if origin == ConstraintOrigin.DERIVED:
        provenance = Provenance(
            kind=ProvenanceKind.DERIVED_FROM_USER_INFORMATION,
            source_span=span,
            parent_record_ids=["r-qa"],
            reasoning_rule="fixture-only staffing estimate",
        )
    else:
        provenance = Provenance(kind=ProvenanceKind.EXPLICIT_USER_STATEMENT, source_span=span)
    spec.constraints = [
        ConstraintRecord(
            constraint_id="c-qa",
            statement=quote,
            origin=origin,
            category=ConstraintCategory.MINIMUM_STAFFING,
            affected_entity_ids=["r-qa"],
            scope="role",
            operator=">=",
            parameters={"minimum_staff": known_people(count)},
            hardness=hardness,
            provenance=provenance,
            review_status=ReviewStatus.CONFIRMED,
        )
    ]
    review = SyntheticConstraintReview(
        problem_id=spec.problem_id,
        specification_version=7,
        source_sha256=sha256((prefix + quote).encode()).hexdigest(),
        constraint_id="c-qa",
        anchor=anchor,
        role_id="r-qa",
        minimum_staff=count,
        meaning=meaning,
        consistency=LocalConsistency.CLEAR,
    )
    return spec, review


class SyntheticConstraintAdmissionTests(unittest.TestCase):
    def check_gate(
        self,
        expected: Admission,
        spec: ProblemSpecification,
        review: SyntheticConstraintReview | None,
    ) -> None:
        before = spec.model_dump(mode="python")
        self.assertEqual(assess_min_staff_admission(spec, "c-qa", review), expected)
        self.assertEqual(spec.model_dump(mode="python"), before)

    def test_a1_explicit_hard_minimum_is_admitted_in_fixture(self) -> None:
        spec, review = hard_fixture()
        self.check_gate(Admission.ADMITTED_SYNTHETIC_ONLY, spec, review)
        self.assertFalse(spec.constraints[0].active)
        self.assertIsNone(spec.readiness)

    def test_a2_located_preference_mislabeled_hard_is_refused(self) -> None:
        spec, review = hard_fixture(
            "Prefer at least 2 people for QA.",
            meaning=SourceMeaning.PREFERENCE,
        )
        self.check_gate(Admission.PREFERENCE_NOT_HARD, spec, review)

    def test_a3_located_soft_constraint_is_not_admitted_to_hard_set(self) -> None:
        spec, review = hard_fixture(
            "Prefer at least 2 people for QA.",
            meaning=SourceMeaning.PREFERENCE,
            hardness=Hardness.SOFT,
        )
        self.check_gate(Admission.NOT_HARD_CANDIDATE, spec, review)

    def test_a4_located_role_does_not_turn_inference_into_requirement(self) -> None:
        spec, review = hard_fixture(
            "QA is a role.",
            meaning=SourceMeaning.INFERENCE,
            origin=ConstraintOrigin.DERIVED,
        )
        self.check_gate(Admission.INFERENCE_NOT_HARD, spec, review)

    def test_explicit_zero_is_known_but_unknown_bound_is_not_zero(self) -> None:
        spec, review = hard_fixture("QA must have at least 0 people.", count=0)
        self.check_gate(Admission.ADMITTED_SYNTHETIC_ONLY, spec, review)
        spec.constraints[0].parameters = {"minimum_staff": ScalarValue()}
        self.check_gate(Admission.UNKNOWN, spec, review)

    def test_unknown_or_conflicting_context_is_not_admitted(self) -> None:
        spec, review = hard_fixture()
        for consistency, reason in (
            (LocalConsistency.UNKNOWN, Admission.UNKNOWN),
            (LocalConsistency.CONFLICT, Admission.CONFLICT),
        ):
            with self.subTest(consistency=consistency):
                self.check_gate(reason, spec, replace(review, consistency=consistency))
        spec.roles[0].maximum_staff = known_people(1)
        self.check_gate(Admission.CONFLICT, spec, review)

    def test_missing_review_and_stale_snapshot_are_not_admitted(self) -> None:
        spec, review = hard_fixture()
        self.check_gate(Admission.NO_SYNTHETIC_REVIEW, spec, None)
        self.check_gate(
            Admission.REVIEW_SNAPSHOT_MISMATCH, spec, replace(review, specification_version=6)
        )
        spec.original_description = "Revised " + spec.original_description
        self.check_gate(Admission.REVIEW_SNAPSHOT_MISMATCH, spec, review)

    def test_scope_anchor_and_review_value_must_agree(self) -> None:
        spec, review = hard_fixture()
        self.check_gate(Admission.UNSUPPORTED_SHAPE, spec, replace(review, role_id="r-build"))
        start, end, quote = review.anchor
        self.check_gate(
            Admission.SOURCE_ANCHOR_MISMATCH, spec, replace(review, anchor=(start - 1, end, quote))
        )
        self.check_gate(Admission.REVIEW_FACT_MISMATCH, spec, replace(review, minimum_staff=1))
        spec.constraints[0].review_status = ReviewStatus.PENDING
        self.check_gate(Admission.NOT_CONFIRMED, spec, review)

    def test_b3_valid_qa_workflow_preserves_build_state_and_blocker(self) -> None:
        spec = spec_for("QA and Build are roles.")
        build_pending = MissingInformation(
            item_id="fixture-build-range",
            code="MISSING_STAFFING_BOUND",
            field_path="roles.maximum_staff",
            reason="The Build maximum is not known.",
            question="What is the Build maximum?",
        )
        spec.missing_information = [build_pending]
        state = ProblemState(specification=spec)
        before = state.model_dump(mode="python")
        build_before = spec.roles[1].model_dump(mode="python")

        opened = open_staffing_clarification(state, role_id="r-qa", expected_revision=1)
        replied = record_staffing_reply(
            opened, answer="2", actor="synthetic-qa-fixture", expected_revision=opened.revision
        )
        interpreted = interpret_staffing_reply(replied, expected_revision=replied.revision)
        applied = apply_staffing_reply(interpreted, expected_revision=interpreted.revision)
        validated = validate_staffing_binding(applied, expected_revision=applied.revision)

        for current in (opened, replied, interpreted, applied, validated):
            with self.subTest(phase=current.specification.staffing_bindings[0].phase):
                self.assertEqual(current.specification.roles[1].model_dump(), build_before)
                matching = [
                    item
                    for item in active_blockers(current.specification, current.events)
                    if item.item_id == build_pending.item_id
                ]
                self.assertEqual(matching, [build_pending])
                self.assertTrue(all(event.target_record_id == "r-qa" for event in current.events))
                self.assertNotIn("STAFFING_CONFIRMED", [event.kind for event in current.events])

        binding = validated.specification.staffing_bindings[0]
        self.assertEqual(binding.role_id, "r-qa")
        self.assertEqual(binding.phase, BindingPhase.VALIDATED_PENDING)
        self.assertIsNone(binding.confirmation_event_id)
        self.assertEqual(validated.specification.roles[0].minimum_staff.value, 2)
        self.assertEqual(validated.specification.roles[0].maximum_staff.value, 2)
        self.assertIn(
            binding.missing_item_id,
            {item.item_id for item in active_blockers(validated.specification, validated.events)},
        )
        self.assertEqual(state.model_dump(mode="python"), before)


if __name__ == "__main__":
    unittest.main()
