"""Typed implementation records for the separate Solution Advisor prototype.

These records do not claim formal E-CARGO or GRA/GMRA mathematical equivalence.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ValueState(StrEnum):
    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ProvenanceKind(StrEnum):
    EXPLICIT_USER_STATEMENT = "EXPLICIT_USER_STATEMENT"
    DERIVED_FROM_USER_INFORMATION = "DERIVED_FROM_USER_INFORMATION"
    DOCUMENTED_ACADEMIC_REQUIREMENT = "DOCUMENTED_ACADEMIC_REQUIREMENT"
    SYSTEM_SUGGESTION = "SYSTEM_SUGGESTION"
    UNCONFIRMED_ASSUMPTION = "UNCONFIRMED_ASSUMPTION"
    UNKNOWN = "UNKNOWN"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"


class BindingPhase(StrEnum):
    OPEN = "OPEN"
    REPLY_RECEIVED = "REPLY_RECEIVED"
    INTERPRETED = "INTERPRETED"
    APPLIED = "APPLIED"
    VALIDATED_PENDING = "VALIDATED_PENDING"
    CONFIRMED = "CONFIRMED"
    INVALIDATED = "INVALIDATED"


class ConfirmationSource(StrEnum):
    HUMAN = "HUMAN"
    SYNTHETIC = "SYNTHETIC"


class ProblemReviewStatus(StrEnum):
    DRAFT = "DRAFT"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    PARTIALLY_CONFIRMED = "PARTIALLY_CONFIRMED"
    SPECIFICATION_CONFIRMED = "SPECIFICATION_CONFIRMED"
    INVALIDATED = "INVALIDATED"


class ProblemCategory(StrEnum):
    ASSIGNMENT = "ASSIGNMENT"
    COLLABORATION = "COLLABORATION"
    SCHEDULING = "SCHEDULING"
    RESOURCE_ALLOCATION = "RESOURCE_ALLOCATION"
    OTHER = "OTHER"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    UNCERTAIN = "UNCERTAIN"


class ConstraintOrigin(StrEnum):
    EXPLICIT = "EXPLICIT"
    DERIVED = "DERIVED"
    SUGGESTED = "SUGGESTED"


class ConstraintCategory(StrEnum):
    ASSIGNMENT_ELIGIBILITY = "ASSIGNMENT_ELIGIBILITY"
    AGENT_CAPACITY = "AGENT_CAPACITY"
    ROLE_CAPACITY = "ROLE_CAPACITY"
    MINIMUM_STAFFING = "MINIMUM_STAFFING"
    MAXIMUM_STAFFING = "MAXIMUM_STAFFING"
    AVAILABILITY = "AVAILABILITY"
    TIME_COMPATIBILITY = "TIME_COMPATIBILITY"
    QUALIFICATION_REQUIREMENT = "QUALIFICATION_REQUIREMENT"
    RESOURCE_LIMIT = "RESOURCE_LIMIT"
    COOPERATION = "COOPERATION"
    CONFLICT = "CONFLICT"
    ASSIGNMENT_DEPENDENCY = "ASSIGNMENT_DEPENDENCY"
    ASSIGNMENT_PRECEDENCE = "ASSIGNMENT_PRECEDENCE"
    MUTUAL_EXCLUSION = "MUTUAL_EXCLUSION"
    REQUIRED_COASSIGNMENT = "REQUIRED_COASSIGNMENT"
    ORGANIZATIONAL = "ORGANIZATIONAL"
    BUDGET = "BUDGET"
    PREFERENCE = "PREFERENCE"
    UNSUPPORTED = "UNSUPPORTED"


class Hardness(StrEnum):
    HARD = "HARD"
    SOFT = "SOFT"
    UNKNOWN = "UNKNOWN"


class CandidateModelKind(StrEnum):
    UNDETERMINED = "UNDETERMINED"
    GENERIC_ASSIGNMENT = "GENERIC_ASSIGNMENT"
    GRA = "GRA"
    GMRA = "GMRA"
    GENERAL_OPTIMIZATION = "GENERAL_OPTIMIZATION"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"


class CandidateModelStatus(StrEnum):
    NOT_ASSESSED = "NOT_ASSESSED"
    PROVISIONAL = "PROVISIONAL"
    NEEDS_INFORMATION = "NEEDS_INFORMATION"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ACADEMIC_REVIEW_REQUIRED = "ACADEMIC_REVIEW_REQUIRED"


class ReadinessStatus(StrEnum):
    INCOMPLETE = "INCOMPLETE"
    READY_FOR_HUMAN_REVIEW = "READY_FOR_HUMAN_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ValidationLevel(StrEnum):
    PASS = "PASS"
    INCOMPLETE = "INCOMPLETE"
    FAIL = "FAIL"
    NOT_ESTABLISHED = "NOT_ESTABLISHED"


class ScalarValue(StrictModel):
    """A scalar that keeps unknown separate from a known value of zero."""

    state: ValueState = ValueState.UNKNOWN
    value: str | int | float | bool | None = None
    unit: str | None = None
    scale: str | None = None
    original_representation: str | None = None

    @model_validator(mode="after")
    def check_state_value(self) -> ScalarValue:
        if self.state == ValueState.KNOWN and self.value is None:
            raise ValueError("KNOWN scalar values require an explicit value")
        if self.state != ValueState.KNOWN and self.value is not None:
            raise ValueError("UNKNOWN and NOT_APPLICABLE values cannot carry a scalar")
        if isinstance(self.value, float) and self.value != self.value:
            raise ValueError("NaN is not a valid scalar value")
        return self


class TextCollection(StrictModel):
    """A known empty list differs from an unknown or unasked-about collection."""

    state: ValueState = ValueState.UNKNOWN
    items: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_items(self) -> TextCollection:
        if self.state != ValueState.KNOWN and self.items:
            raise ValueError("non-KNOWN collections cannot contain items")
        if any(not item.strip() for item in self.items):
            raise ValueError("collection items cannot be blank")
        return self


class SourceSpan(StrictModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_range(self) -> SourceSpan:
        if self.end <= self.start:
            raise ValueError("source span end must follow start")
        if self.end - self.start != len(self.quote):
            raise ValueError("source span range must match quoted text length")
        return self


class Provenance(StrictModel):
    kind: ProvenanceKind = ProvenanceKind.UNKNOWN
    source_span: SourceSpan | None = None
    message_id: str | None = None
    parent_record_ids: list[str] = Field(default_factory=list)
    reasoning_rule: str | None = None
    source_document_id: str | None = None
    evidence_id: str | None = None
    review_status: ReviewStatus = ReviewStatus.PENDING

    @model_validator(mode="after")
    def check_kind_requirements(self) -> Provenance:
        if self.kind == ProvenanceKind.EXPLICIT_USER_STATEMENT and self.source_span is None:
            raise ValueError("explicit user statements require a source span")
        if self.kind == ProvenanceKind.DERIVED_FROM_USER_INFORMATION:
            if not self.parent_record_ids or not self.reasoning_rule:
                raise ValueError("derived records require parent IDs and a reasoning rule")
        if self.kind == ProvenanceKind.DOCUMENTED_ACADEMIC_REQUIREMENT:
            if not self.source_document_id or not self.evidence_id:
                raise ValueError("academic requirements require document and evidence IDs")
        if self.kind == ProvenanceKind.UNKNOWN and self.source_span is not None:
            raise ValueError("unknown provenance cannot carry a source span")
        return self


class CandidateEntity(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    source_quote: str = Field(min_length=1, max_length=1000)
    aggregate_count: int | None = Field(default=None, ge=0)
    skills: TextCollection = Field(default_factory=TextCollection)
    availability: ScalarValue = Field(default_factory=ScalarValue)
    capacity: ScalarValue = Field(default_factory=ScalarValue)
    qualification_requirements: TextCollection = Field(default_factory=TextCollection)
    minimum_staff: ScalarValue = Field(default_factory=ScalarValue)
    maximum_staff: ScalarValue = Field(default_factory=ScalarValue)


class CandidateQualification(StrictModel):
    agent_name: str = Field(min_length=1, max_length=160)
    role_name: str | None = Field(default=None, max_length=160)
    label: str = Field(min_length=1, max_length=160)
    representation: str = Field(default="qualitative", max_length=40)
    value: ScalarValue = Field(default_factory=ScalarValue)
    source_quote: str = Field(min_length=1, max_length=1000)


class CandidateObjective(StrictModel):
    statement: str = Field(min_length=1, max_length=1000)
    origin: ConstraintOrigin = ConstraintOrigin.EXPLICIT
    source_quote: str | None = Field(default=None, max_length=1000)
    direction: str | None = Field(default=None, max_length=40)
    measure: str | None = Field(default=None, max_length=240)
    unit: str | None = Field(default=None, max_length=80)
    priority: ScalarValue = Field(default_factory=ScalarValue)
    parent_record_ids: list[str] = Field(default_factory=list)
    reasoning_rule: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_origin(self) -> CandidateObjective:
        if self.origin == ConstraintOrigin.EXPLICIT and not self.source_quote:
            raise ValueError("explicit objectives require an exact source quote")
        if self.origin == ConstraintOrigin.DERIVED:
            if not self.parent_record_ids or not self.reasoning_rule:
                raise ValueError("derived objectives require source records and a reasoning rule")
        if self.origin == ConstraintOrigin.SUGGESTED and self.source_quote is not None:
            raise ValueError("suggested objectives cannot claim a user source quote")
        return self


class CandidateConstraint(StrictModel):
    statement: str = Field(min_length=1, max_length=1200)
    origin: ConstraintOrigin
    category: ConstraintCategory
    source_quote: str | None = Field(default=None, max_length=1200)
    affected_entities: list[str] = Field(default_factory=list, max_length=30)
    scope: str | None = Field(default=None, max_length=500)
    parameters: dict[str, ScalarValue] = Field(default_factory=dict)
    operator: str | None = Field(default=None, max_length=40)
    hardness: Hardness = Hardness.UNKNOWN
    parent_record_ids: list[str] = Field(default_factory=list)
    reasoning_rule: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_origin(self) -> CandidateConstraint:
        if self.origin == ConstraintOrigin.EXPLICIT and not self.source_quote:
            raise ValueError("explicit constraints require an exact source quote")
        if self.origin == ConstraintOrigin.DERIVED:
            if not self.parent_record_ids or not self.reasoning_rule:
                raise ValueError("derived constraints require source records and a reasoning rule")
        if self.origin == ConstraintOrigin.SUGGESTED and self.source_quote is not None:
            raise ValueError("suggested constraints cannot claim a user source quote")
        return self


class CandidateExtraction(StrictModel):
    problem_summary: str = Field(min_length=1, max_length=2000)
    category: ProblemCategory
    decision_to_be_made: str | None = Field(default=None, max_length=1000)
    agents_state: ValueState = ValueState.UNKNOWN
    agents: list[CandidateEntity] = Field(default_factory=list, max_length=100)
    roles_state: ValueState = ValueState.UNKNOWN
    roles: list[CandidateEntity] = Field(default_factory=list, max_length=100)
    groups_state: ValueState = ValueState.UNKNOWN
    groups: list[CandidateEntity] = Field(default_factory=list, max_length=100)
    resources_state: ValueState = ValueState.UNKNOWN
    resources: list[CandidateEntity] = Field(default_factory=list, max_length=100)
    qualifications_state: ValueState = ValueState.UNKNOWN
    qualifications: list[CandidateQualification] = Field(default_factory=list, max_length=300)
    objectives_state: ValueState = ValueState.UNKNOWN
    objectives: list[CandidateObjective] = Field(default_factory=list, max_length=30)
    constraints_state: ValueState = ValueState.UNKNOWN
    constraints: list[CandidateConstraint] = Field(default_factory=list, max_length=300)
    assumptions: list[str] = Field(default_factory=list, max_length=50)
    suggested_questions: list[str] = Field(default_factory=list, max_length=30)
    missing_information: list[str] = Field(default_factory=list, max_length=50)
    candidate_model: CandidateModelKind = CandidateModelKind.UNDETERMINED

    @model_validator(mode="after")
    def check_collection_states(self) -> CandidateExtraction:
        collections = (
            (self.agents_state, self.agents),
            (self.roles_state, self.roles),
            (self.groups_state, self.groups),
            (self.resources_state, self.resources),
            (self.qualifications_state, self.qualifications),
            (self.objectives_state, self.objectives),
            (self.constraints_state, self.constraints),
        )
        for state, items in collections:
            if state != ValueState.KNOWN and items:
                raise ValueError("candidate items require a KNOWN collection state")
        return self


class AgentRecord(StrictModel):
    entity_id: str
    name: str
    description: str | None = None
    aggregate_count: ScalarValue = Field(default_factory=ScalarValue)
    skills: TextCollection = Field(default_factory=TextCollection)
    availability: ScalarValue = Field(default_factory=ScalarValue)
    capacity: ScalarValue = Field(default_factory=ScalarValue)
    existing_assignments: TextCollection = Field(default_factory=TextCollection)
    restrictions: TextCollection = Field(default_factory=TextCollection)
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING


class RoleRecord(StrictModel):
    entity_id: str
    name: str
    description: str | None = None
    qualification_requirements: TextCollection = Field(default_factory=TextCollection)
    minimum_staff: ScalarValue = Field(default_factory=ScalarValue)
    maximum_staff: ScalarValue = Field(default_factory=ScalarValue)
    time_requirements: TextCollection = Field(default_factory=TextCollection)
    resource_requirements: TextCollection = Field(default_factory=TextCollection)
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING


class NamedEntityRecord(StrictModel):
    entity_id: str
    name: str
    description: str | None = None
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING


class QualificationRecord(StrictModel):
    qualification_id: str
    agent_id: str
    role_id: str | None = None
    label: str
    representation: str
    value: ScalarValue
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING


class ConstraintRecord(StrictModel):
    constraint_id: str
    statement: str
    origin: ConstraintOrigin
    category: ConstraintCategory
    affected_entity_ids: list[str] = Field(default_factory=list)
    unresolved_entity_names: list[str] = Field(default_factory=list)
    scope: str | None = None
    parameters: dict[str, ScalarValue] = Field(default_factory=dict)
    operator: str | None = None
    hardness: Hardness = Hardness.UNKNOWN
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING
    active: bool = False
    normalized_representation: dict[str, Any] | None = None

    @model_validator(mode="after")
    def enforce_activation_gate(self) -> ConstraintRecord:
        if self.active and self.review_status != ReviewStatus.CONFIRMED:
            raise ValueError("only a human-confirmed constraint may be active")
        if self.review_status == ReviewStatus.REJECTED and self.active:
            raise ValueError("rejected constraints cannot be active")
        return self


class ObjectiveRecord(StrictModel):
    objective_id: str
    statement: str
    origin: ConstraintOrigin
    direction: str | None = None
    measure: str | None = None
    unit: str | None = None
    priority: ScalarValue = Field(default_factory=ScalarValue)
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING


class AssumptionRecord(StrictModel):
    assumption_id: str
    statement: str
    provenance: Provenance
    review_status: ReviewStatus = ReviewStatus.PENDING
    active: bool = False

    @model_validator(mode="after")
    def keep_suggestions_inactive(self) -> AssumptionRecord:
        if (
            self.provenance.kind
            in {
                ProvenanceKind.SYSTEM_SUGGESTION,
                ProvenanceKind.UNCONFIRMED_ASSUMPTION,
            }
            and self.active
            and self.review_status != ReviewStatus.CONFIRMED
        ):
            raise ValueError("unconfirmed suggestions and assumptions must remain inactive")
        return self


class MissingInformation(StrictModel):
    item_id: str
    code: str
    field_path: str
    reason: str
    question: str
    priority: str = "IMPORTANT"
    blocking: bool = True
    resolved: bool = False
    resolution_statement: str | None = Field(default=None, max_length=2000)
    resolution_event_id: str | None = None

    @model_validator(mode="after")
    def validate_resolution(self) -> MissingInformation:
        if self.resolved and (not self.resolution_statement or not self.resolution_event_id):
            raise ValueError("resolved information requires its answer and event reference")
        if not self.resolved and (self.resolution_statement or self.resolution_event_id):
            raise ValueError("unresolved information cannot carry a resolution")
        return self


class StaffingBinding(StrictModel):
    """Typed local binding for the exact staffing count of one role."""

    binding_id: str
    missing_item_id: str
    role_id: str
    field_key: Literal["roles.exact_staff"] = "roles.exact_staff"
    phase: BindingPhase = BindingPhase.OPEN
    opened_spec_version: int = Field(ge=1, strict=True)
    reply_event_id: str | None = None
    value: int | None = Field(default=None, ge=0, le=100, strict=True)
    applied_spec_version: int | None = Field(default=None, ge=1, strict=True)
    confirmed_spec_version: int | None = Field(default=None, ge=1, strict=True)
    confirmation_event_id: str | None = None
    confirmation_source: ConfirmationSource | None = None
    invalidation_event_id: str | None = None

    @model_validator(mode="after")
    def validate_binding_shape(self) -> StaffingBinding:
        expected_id = f"staff-exact:{self.role_id}"
        if self.binding_id != expected_id or self.missing_item_id != expected_id:
            raise ValueError("staffing binding identifiers must match the exact role")
        if self.phase == BindingPhase.OPEN and any(
            value is not None
            for value in (
                self.reply_event_id,
                self.value,
                self.applied_spec_version,
                self.confirmed_spec_version,
                self.confirmation_event_id,
                self.confirmation_source,
                self.invalidation_event_id,
            )
        ):
            raise ValueError("open staffing bindings cannot contain later-phase stamps")
        if (
            self.phase
            in {
                BindingPhase.REPLY_RECEIVED,
                BindingPhase.INTERPRETED,
                BindingPhase.APPLIED,
                BindingPhase.VALIDATED_PENDING,
                BindingPhase.CONFIRMED,
            }
            and not self.reply_event_id
        ):
            raise ValueError("staffing reply phases require a reply event")
        if self.phase == BindingPhase.REPLY_RECEIVED and any(
            value is not None
            for value in (
                self.value,
                self.applied_spec_version,
                self.confirmed_spec_version,
                self.confirmation_event_id,
                self.confirmation_source,
                self.invalidation_event_id,
            )
        ):
            raise ValueError("received replies cannot contain interpreted values or later stamps")
        if self.phase == BindingPhase.INTERPRETED and self.value is None:
            raise ValueError("interpreted staffing phases require a typed value")
        if self.phase == BindingPhase.INTERPRETED and any(
            value is not None
            for value in (
                self.applied_spec_version,
                self.confirmed_spec_version,
                self.confirmation_event_id,
                self.confirmation_source,
                self.invalidation_event_id,
            )
        ):
            raise ValueError("interpreted replies cannot contain applied or confirmation stamps")
        if self.phase in {
            BindingPhase.APPLIED,
            BindingPhase.VALIDATED_PENDING,
            BindingPhase.CONFIRMED,
        } and (self.value is None or self.applied_spec_version is None):
            raise ValueError("applied staffing phases require a value and applied version")
        if self.phase in {BindingPhase.APPLIED, BindingPhase.VALIDATED_PENDING} and any(
            value is not None
            for value in (
                self.confirmed_spec_version,
                self.confirmation_event_id,
                self.confirmation_source,
                self.invalidation_event_id,
            )
        ):
            raise ValueError("unconfirmed staffing phases cannot contain confirmation stamps")
        if self.phase == BindingPhase.CONFIRMED and (
            self.confirmed_spec_version is None
            or not self.confirmation_event_id
            or self.confirmation_source is None
        ):
            raise ValueError("confirmed staffing bindings require confirmation stamps")
        if self.phase == BindingPhase.INVALIDATED and not self.invalidation_event_id:
            raise ValueError("invalidated staffing bindings require an invalidation event")
        if (self.confirmation_event_id is None) != (self.confirmation_source is None):
            raise ValueError("confirmation event and source must be stored together")
        return self


class AcademicReference(StrictModel):
    source_document_id: str
    evidence_id: str
    citation_text: str | None = None
    verification_status: ReviewStatus = ReviewStatus.PENDING


class ModelRecommendation(StrictModel):
    status: CandidateModelStatus = CandidateModelStatus.NOT_ASSESSED
    candidate_models: list[CandidateModelKind] = Field(default_factory=list)
    selected_model: CandidateModelKind | None = None
    reasons: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    academic_references: list[AcademicReference] = Field(default_factory=list)
    academic_review_required: bool = True

    @model_validator(mode="after")
    def prevent_unreviewed_model_selection(self) -> ModelRecommendation:
        if self.selected_model is not None and self.status not in {
            CandidateModelStatus.PROVISIONAL,
            CandidateModelStatus.ACADEMIC_REVIEW_REQUIRED,
        }:
            raise ValueError("a candidate model selection must remain explicitly provisional")
        if self.selected_model is not None and self.academic_review_required:
            raise ValueError("an academically unverified candidate cannot be presented as selected")
        return self


class ValidationIssue(StrictModel):
    code: str
    message: str
    severity: str = "WARNING"
    record_ids: list[str] = Field(default_factory=list)
    field_path: str | None = None


class ValidationReport(StrictModel):
    schema_validity: ValidationLevel = ValidationLevel.PASS
    referential_integrity: ValidationLevel = ValidationLevel.PASS
    information_completeness: ValidationLevel = ValidationLevel.INCOMPLETE
    basic_consistency: ValidationLevel = ValidationLevel.PASS
    mathematical_feasibility: ValidationLevel = ValidationLevel.NOT_ESTABLISHED
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)


class ReadinessAssessment(StrictModel):
    status: ReadinessStatus
    blocking_issues: list[str] = Field(default_factory=list)
    missing_parameters: list[str] = Field(default_factory=list)
    unconfirmed_information: list[str] = Field(default_factory=list)
    unsupported_constraint_types: list[str] = Field(default_factory=list)
    academic_verification_requirements: list[str] = Field(default_factory=list)
    recommended_next_action: str
    readiness_score: None = None
    mathematical_model_ready: bool = False
    solver_ready: bool = False


class FutureModelSet(StrictModel):
    name: str
    description: str
    members_from: str | None = None


class FutureModelParameter(StrictModel):
    name: str
    data_type: str
    source_field: str | None = None
    unit: str | None = None
    confirmed: bool = False


class FutureDecisionVariable(StrictModel):
    name: str
    data_type: str
    domain: str
    description: str


class FutureObjective(StrictModel):
    direction: str
    expression: str
    source_objective_id: str


class FutureConstraint(StrictModel):
    name: str
    expression: str
    source_constraint_id: str
    verification_status: str = "NOT_ESTABLISHED"


class SolverBoundary(StrictModel):
    adapter: str | None = None
    solver_name: str | None = None
    solver_version: str | None = None
    status: str = "NOT_IMPLEMENTED"


class VerificationBoundary(StrictModel):
    status: str = "NOT_IMPLEMENTED"
    checks: list[str] = Field(default_factory=list)
    artifact_hash: str | None = None


class FutureModelInterface(StrictModel):
    """Typed boundary only; no formulation builder or solver is implemented."""

    status: str = "NOT_IMPLEMENTED"
    sets: list[FutureModelSet] = Field(default_factory=list)
    parameters: list[FutureModelParameter] = Field(default_factory=list)
    decision_variables: list[FutureDecisionVariable] = Field(default_factory=list)
    objective: FutureObjective | None = None
    constraints: list[FutureConstraint] = Field(default_factory=list)
    solver: SolverBoundary = Field(default_factory=SolverBoundary)
    verification: VerificationBoundary = Field(default_factory=VerificationBoundary)


class ProblemSpecification(StrictModel):
    problem_id: str
    title: str
    original_description: str
    domain: str | None = None
    modeling_scope: str | None = None
    category: ProblemCategory
    decision_to_be_made: str | None = None
    interpretation_provenance: Provenance = Field(
        default_factory=lambda: Provenance(
            kind=ProvenanceKind.UNKNOWN,
            review_status=ReviewStatus.PENDING,
        )
    )
    agents_state: ValueState = ValueState.UNKNOWN
    agents: list[AgentRecord] = Field(default_factory=list)
    roles_state: ValueState = ValueState.UNKNOWN
    roles: list[RoleRecord] = Field(default_factory=list)
    groups_state: ValueState = ValueState.UNKNOWN
    groups: list[NamedEntityRecord] = Field(default_factory=list)
    resources_state: ValueState = ValueState.UNKNOWN
    resources: list[NamedEntityRecord] = Field(default_factory=list)
    qualifications_state: ValueState = ValueState.UNKNOWN
    qualifications: list[QualificationRecord] = Field(default_factory=list)
    assignment_requirements_state: ValueState = ValueState.UNKNOWN
    objectives_state: ValueState = ValueState.UNKNOWN
    objectives: list[ObjectiveRecord] = Field(default_factory=list)
    constraints_state: ValueState = ValueState.UNKNOWN
    constraints: list[ConstraintRecord] = Field(default_factory=list)
    assumptions: list[AssumptionRecord] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    staffing_bindings: list[StaffingBinding] = Field(default_factory=list, max_length=1)
    academic_references: list[AcademicReference] = Field(default_factory=list)
    candidate_model: ModelRecommendation = Field(default_factory=ModelRecommendation)
    review_status: ProblemReviewStatus = ProblemReviewStatus.DRAFT
    specification_version: int = Field(default=1, ge=1)
    validation: ValidationReport = Field(default_factory=ValidationReport)
    readiness: ReadinessAssessment | None = None
    future_model: FutureModelInterface = Field(default_factory=FutureModelInterface)

    @model_validator(mode="after")
    def validate_collection_states(self) -> ProblemSpecification:
        collections = (
            (self.agents_state, self.agents),
            (self.roles_state, self.roles),
            (self.groups_state, self.groups),
            (self.resources_state, self.resources),
            (self.qualifications_state, self.qualifications),
            (self.objectives_state, self.objectives),
            (self.constraints_state, self.constraints),
        )
        for state, items in collections:
            if state != ValueState.KNOWN and items:
                raise ValueError("records require a KNOWN collection state")
        for binding in self.staffing_bindings:
            missing = next(
                (
                    item
                    for item in self.missing_information
                    if item.item_id == binding.missing_item_id
                ),
                None,
            )
            if (
                missing is None
                or missing.code != "STAFFING_EXACT_REQUIRED"
                or missing.field_path != "roles.exact_staff"
            ):
                raise ValueError("staffing bindings require their managed missing-information item")
        return self


class StateEvent(StrictModel):
    event_id: str
    revision: int = Field(ge=1)
    kind: str
    actor: str
    target_record_id: str | None = None
    field_path: str | None = None
    source_statement: str | None = Field(default=None, max_length=2000)
    changed_fields: list[str] = Field(default_factory=list)
    provenance: Provenance | None = None
    occurred_at: str
    synthetic_fixture: bool = False


class InferenceTrace(StrictModel):
    provider: str
    model_id: str
    execution_location: str
    latency_ms: int = Field(ge=0)
    completion_reason: str
    output_tokens: int | None = Field(default=None, ge=0)
    request_id: str | None = None
    response_sha256: str | None = None


class ProblemState(StrictModel):
    specification: ProblemSpecification
    events: list[StateEvent] = Field(default_factory=list)
    revision: int = Field(default=1, ge=1)
    inference: InferenceTrace | None = None
