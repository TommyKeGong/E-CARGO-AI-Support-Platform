"""Pure admission experiment for hand-labeled synthetic minimum-staffing fixtures only."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256

from app.solution_advisor.schemas import (
    ConstraintCategory,
    ConstraintOrigin,
    Hardness,
    ProblemSpecification,
    ProvenanceKind,
    ReviewStatus,
    ValidationLevel,
    ValueState,
)


class SourceMeaning(StrEnum):
    EXPLICIT_REQUIREMENT = "EXPLICIT_REQUIREMENT"
    PREFERENCE = "PREFERENCE"
    INFERENCE = "INFERENCE"
    UNKNOWN = "UNKNOWN"


class LocalConsistency(StrEnum):
    CLEAR = "CLEAR"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"


class Admission(StrEnum):
    ADMITTED_SYNTHETIC_ONLY = "ADMITTED_SYNTHETIC_ONLY"
    NO_SYNTHETIC_REVIEW = "NO_SYNTHETIC_REVIEW"
    RECORD_NOT_UNIQUE = "RECORD_NOT_UNIQUE"
    REVIEW_SNAPSHOT_MISMATCH = "REVIEW_SNAPSHOT_MISMATCH"
    SOURCE_ANCHOR_MISMATCH = "SOURCE_ANCHOR_MISMATCH"
    NOT_HARD_CANDIDATE = "NOT_HARD_CANDIDATE"
    PREFERENCE_NOT_HARD = "PREFERENCE_NOT_HARD"
    INFERENCE_NOT_HARD = "INFERENCE_NOT_HARD"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"
    NOT_CONFIRMED = "NOT_CONFIRMED"
    UNSUPPORTED_SHAPE = "UNSUPPORTED_SHAPE"
    REVIEW_FACT_MISMATCH = "REVIEW_FACT_MISMATCH"


@dataclass(frozen=True, slots=True)
class SyntheticConstraintReview:
    """An independent test expectation, never a reviewer identity or authorization proof."""

    problem_id: str
    specification_version: int
    source_sha256: str
    constraint_id: str
    anchor: tuple[int, int, str]
    role_id: str
    minimum_staff: int
    meaning: SourceMeaning
    consistency: LocalConsistency


def assess_min_staff_admission(
    specification: ProblemSpecification,
    constraint_id: str,
    review: SyntheticConstraintReview | None,
) -> Admission:
    """Assess a single fixture record, not readiness or a complete constraint set."""
    if review is None:
        return Admission.NO_SYNTHETIC_REVIEW
    if (
        review.problem_id != specification.problem_id
        or review.specification_version != specification.specification_version
        or review.constraint_id != constraint_id
        or review.source_sha256 != sha256(specification.original_description.encode()).hexdigest()
    ):
        return Admission.REVIEW_SNAPSHOT_MISMATCH
    candidates = [item for item in specification.constraints if item.constraint_id == constraint_id]
    if len(candidates) != 1:
        return Admission.RECORD_NOT_UNIQUE
    candidate = candidates[0]
    span = candidate.provenance.source_span
    source = specification.original_description
    if (
        span is None
        or (span.start, span.end, span.quote) != review.anchor
        or not (0 <= span.start < span.end <= len(source))
        or source[span.start : span.end] != span.quote
    ):
        return Admission.SOURCE_ANCHOR_MISMATCH
    if candidate.hardness == Hardness.UNKNOWN or review.meaning == SourceMeaning.UNKNOWN:
        return Admission.UNKNOWN
    if candidate.hardness != Hardness.HARD:
        return Admission.NOT_HARD_CANDIDATE
    if review.meaning == SourceMeaning.PREFERENCE:
        return Admission.PREFERENCE_NOT_HARD
    if (
        review.meaning != SourceMeaning.EXPLICIT_REQUIREMENT
        or candidate.origin != ConstraintOrigin.EXPLICIT
        or candidate.provenance.kind != ProvenanceKind.EXPLICIT_USER_STATEMENT
    ):
        return Admission.INFERENCE_NOT_HARD
    if (
        review.consistency == LocalConsistency.CONFLICT
        or specification.validation.basic_consistency == ValidationLevel.FAIL
    ):
        return Admission.CONFLICT
    if (
        review.consistency != LocalConsistency.CLEAR
        or specification.validation.basic_consistency != ValidationLevel.PASS
    ):
        return Admission.UNKNOWN
    if candidate.review_status != ReviewStatus.CONFIRMED:
        return Admission.NOT_CONFIRMED
    roles = [item for item in specification.roles if item.entity_id == review.role_id]
    if (
        candidate.category != ConstraintCategory.MINIMUM_STAFFING
        or candidate.scope != "role"
        or candidate.operator != ">="
        or candidate.affected_entity_ids != [review.role_id]
        or len(roles) != 1
        or candidate.unresolved_entity_names
        or set(candidate.parameters) != {"minimum_staff"}
    ):
        return Admission.UNSUPPORTED_SHAPE
    count = candidate.parameters["minimum_staff"]
    if count.state != ValueState.KNOWN:
        return Admission.UNKNOWN
    if (
        count.unit != "person"
        or type(count.value) is not int
        or count.value < 0
        or type(review.minimum_staff) is not int
        or count.value != review.minimum_staff
    ):
        return Admission.REVIEW_FACT_MISMATCH
    maximum = roles[0].maximum_staff
    if maximum.state == ValueState.KNOWN:
        if type(maximum.value) is not int or maximum.unit != "person":
            return Admission.UNKNOWN
        if count.value > maximum.value:
            return Admission.CONFLICT
    return Admission.ADMITTED_SYNTHETIC_ONLY
