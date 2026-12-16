"""Offline, fixture-only encoding of a guided intake draft into existing Advisor domain types.

The local review flag and source coordinates are descriptive. They do not authorize any
human approval, constraint activation, model selection, routing, inference, or solving.
"""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from app.solution_advisor.engine import validate_specification
from app.solution_advisor.schemas import (
    ConstraintCategory,
    ConstraintOrigin,
    ConstraintRecord,
    Hardness,
    MissingInformation,
    ObjectiveRecord,
    ProblemCategory,
    ProblemSpecification,
    ProblemState,
    Provenance,
    ProvenanceKind,
    ReadinessAssessment,
    ReadinessStatus,
    RoleRecord,
    ScalarValue,
    SourceSpan,
    StrictModel,
    ValueState,
)
from pydantic import Field, model_validator

ChoiceKey = Literal["goal", "role", "minimum", "maximum", "preference"]
Count = Annotated[int, Field(strict=True, ge=0, le=3)]
FIELD_ORDER: tuple[ChoiceKey, ...] = ("goal", "role", "minimum", "maximum", "preference")
_FIXTURES = (
    Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/guided-intake-bridge-v1.json"
)

_LABELS = {
    "goal": {
        "coverage": "Cover the selected role.",
        "qualification": "Maximize qualification score.",
    },
    "role": {"qa": "QA", "build": "Build"},
    "preference": {
        "prefer-two": "Prefer two people for the selected role.",
        "none": "No staffing preference was selected.",
    },
}
_FIELD_PATHS = {
    "goal": "objectives",
    "role": "roles",
    "minimum": "roles.minimum_staff",
    "maximum": "roles.maximum_staff",
    "preference": "constraints.preference",
}


class IntakeChoices(StrictModel):
    goal: Literal["coverage", "qualification"] | None
    role: Literal["qa", "build"] | None
    minimum: Count | None
    maximum: Count | None
    preference: Literal["prefer-two", "none"] | None


class SyntheticIntakeEnvelope(StrictModel):
    contract_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    source: Literal["SYNTHETIC_PRESET"]
    draft_revision: Annotated[int, Field(strict=True, ge=0, le=1000)]
    local_review: Literal["DRAFT", "LOCAL_SYNTHETIC_CONFIRMED"]
    applied: list[ChoiceKey] = Field(max_length=5)
    choices: IntakeChoices

    @model_validator(mode="after")
    def validate_applied_choices(self) -> SyntheticIntakeEnvelope:
        if self.applied != [key for key in FIELD_ORDER if key in self.applied]:
            raise ValueError("applied fields must be unique and in contract order")
        if self.draft_revision < len(self.applied):
            raise ValueError("draft revision cannot predate its applied selections")
        if any(
            getattr(self.choices, key) is not None and key not in self.applied
            for key in FIELD_ORDER
        ):
            raise ValueError("a value may be carried only for an applied field")
        return self


class SyntheticDraftResult(StrictModel):
    source_kind: Literal["SYNTHETIC_PRESET"] = "SYNTHETIC_PRESET"
    contract_version: Literal[1] = 1
    draft_revision: int
    envelope_sha256: str
    reported_local_review: Literal["DRAFT", "LOCAL_SYNTHETIC_CONFIRMED"]
    state: ProblemState


def _scalar(value: int | None) -> ScalarValue:
    if value is None:
        return ScalarValue()
    return ScalarValue(state=ValueState.KNOWN, value=value, unit="person")


def _render(envelope: SyntheticIntakeEnvelope) -> tuple[str, dict[ChoiceKey, Provenance]]:
    """Render canonical synthetic preset lines and exact half-open source spans."""
    evidence: dict[ChoiceKey, Provenance] = {}
    text = "Synthetic preset selections, not a human statement.\n"
    for key in FIELD_ORDER:
        value = getattr(envelope.choices, key)
        if key not in envelope.applied:
            line = f"{key}: not applied."
        elif value is None:
            line = f"{key}: explicitly unknown."
        elif key in ("minimum", "maximum"):
            line = f"{key}: {value} people."
        else:
            line = f"{key}: {_LABELS[key][value]}"
        evidence[key] = Provenance(
            kind=ProvenanceKind.SYSTEM_SUGGESTION,
            source_span=SourceSpan(start=len(text), end=len(text) + len(line), quote=line),
            message_id=f"synthetic-preset:{key}",
        )
        text += line + "\n"
    return text, evidence


def _missing(key: ChoiceKey, explicitly_unknown: bool) -> MissingInformation:
    return MissingInformation(
        item_id=f"synthetic-missing:{key}",
        code="PRESET_EXPLICITLY_UNKNOWN" if explicitly_unknown else "PRESET_NOT_APPLIED",
        field_path=_FIELD_PATHS[key],
        reason=f"The synthetic {key} is not known.",
        question=f"Which supported synthetic {key} applies?",
    )


def _choice_records(
    choices: IntakeChoices, provenance: dict[ChoiceKey, Provenance]
) -> tuple[list[RoleRecord], list[ObjectiveRecord], list[ConstraintRecord]]:
    role_id = f"preset-role:{choices.role}" if choices.role is not None else None
    roles = []
    if role_id is not None and choices.role is not None:
        roles.append(
            RoleRecord(
                entity_id=role_id,
                name=_LABELS["role"][choices.role],
                minimum_staff=_scalar(choices.minimum),
                maximum_staff=_scalar(choices.maximum),
                provenance=provenance["role"],
            )
        )
    objectives = []
    if choices.goal is not None:
        objectives.append(
            ObjectiveRecord(
                objective_id="preset-objective",
                statement=_LABELS["goal"][choices.goal],
                origin=ConstraintOrigin.SUGGESTED,
                direction="MAXIMIZE",
                measure="role_coverage" if choices.goal == "coverage" else "qualification_score",
                provenance=provenance["goal"],
            )
        )

    def rule(
        key: ChoiceKey, category: ConstraintCategory, operator: str, hardness: Hardness
    ) -> ConstraintRecord:
        value = 2 if key == "preference" else getattr(choices, key)
        source_span = provenance[key].source_span
        assert source_span is not None
        return ConstraintRecord(
            constraint_id=f"preset-rule:{key}",
            statement=source_span.quote,
            origin=ConstraintOrigin.SUGGESTED,
            category=category,
            affected_entity_ids=[role_id] if role_id is not None else [],
            unresolved_entity_names=[] if role_id is not None else ["Unspecified synthetic role"],
            scope="role",
            parameters={key: _scalar(value)},
            operator=operator,
            hardness=hardness,
            provenance=provenance[key],
        )

    constraints = []
    if choices.minimum is not None:
        constraints.append(
            rule("minimum", ConstraintCategory.MINIMUM_STAFFING, ">=", Hardness.HARD)
        )
    if choices.maximum is not None:
        constraints.append(
            rule("maximum", ConstraintCategory.MAXIMUM_STAFFING, "<=", Hardness.HARD)
        )
    if choices.preference == "prefer-two":
        constraints.append(rule("preference", ConstraintCategory.PREFERENCE, "=", Hardness.SOFT))
    return roles, objectives, constraints


def map_synthetic_intake(envelope: SyntheticIntakeEnvelope) -> SyntheticDraftResult:
    """Map applied enum choices; existing domain validation decides structural consistency."""
    # Recheck a fresh snapshot because StrictModel does not freeze nested lists.
    envelope = SyntheticIntakeEnvelope.model_validate_json(envelope.model_dump_json())
    choices = envelope.choices
    description, provenance = _render(envelope)
    roles, objectives, constraints = _choice_records(choices, provenance)
    missing = [
        _missing(key, key in envelope.applied)
        for key in FIELD_ORDER
        if getattr(choices, key) is None
    ]
    missing.append(
        MissingInformation(
            item_id="synthetic-missing:eligible-people",
            code="SYNTHETIC_SCOPE_NO_ELIGIBLE_PEOPLE",
            field_path="agents/qualifications",
            reason="People and qualifications are intentionally outside the synthetic intake.",
            question="What reviewed people and qualification data may be used later?",
        )
    )
    raw = json.dumps(envelope.model_dump(), sort_keys=True, separators=(",", ":")).encode()
    digest = sha256(raw).hexdigest()
    version = envelope.draft_revision + 1
    spec = ProblemSpecification(
        problem_id=f"synthetic-guided-intake-{digest[:16]}",
        title="Synthetic guided staffing draft",
        original_description=description,
        category=ProblemCategory.ASSIGNMENT,
        roles_state=ValueState.KNOWN if roles else ValueState.UNKNOWN,
        roles=roles,
        objectives_state=ValueState.KNOWN if objectives else ValueState.UNKNOWN,
        objectives=objectives,
        constraints_state=ValueState.KNOWN if constraints else ValueState.UNKNOWN,
        constraints=constraints,
        missing_information=missing,
        specification_version=version,
    )
    spec.validation = validate_specification(spec)
    spec.readiness = ReadinessAssessment(
        status=ReadinessStatus.INCOMPLETE,
        blocking_issues=[issue.code for issue in spec.validation.errors],
        missing_parameters=[item.field_path for item in missing],
        unconfirmed_information=["No trusted human review is available in this experiment."],
        recommended_next_action="Review the synthetic draft. Modeling and solving remain disabled.",
    )
    return SyntheticDraftResult(
        draft_revision=envelope.draft_revision,
        envelope_sha256=digest,
        reported_local_review=envelope.local_review,
        state=ProblemState(specification=spec, revision=version),
    )


def main(argv: list[str] | None = None) -> None:
    """Render one bundled synthetic fixture; there is no arbitrary input or output path."""
    fixtures = {case["id"]: case for case in json.loads(_FIXTURES.read_text(encoding="utf-8"))}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", required=True, choices=tuple(fixtures))
    selected = fixtures[parser.parse_args(argv).fixture]
    envelope = SyntheticIntakeEnvelope.model_validate(selected["envelope"])
    print(map_synthetic_intake(envelope).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
