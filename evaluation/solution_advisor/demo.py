"""Build a complete, offline synthetic Solution Advisor state transition demo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.llm.contracts import (
    GenerationRequest,
    GenerationResult,
    ModelCapabilities,
    TokenUsage,
)
from app.solution_advisor.engine import (
    ProblemUnderstandingEngine,
    resolve_missing_information,
    review_record,
    revise_record,
)
from app.solution_advisor.schemas import ReviewStatus, ScalarValue, ValueState

ROOT = Path(__file__).resolve().parents[2]
CASES_PATH = ROOT / "evaluation" / "solution_advisor" / "cases.json"
DEFAULT_OUTPUT = (
    ROOT / "evaluation" / "solution_advisor" / "results" / "software-team-complete-demo.json"
)


class _FixtureProvider:
    provider_name = "synthetic-demo-fixture"
    model_id = "software-team-fixture-v1"
    execution_location = "local"
    capabilities = ModelCapabilities(
        json_output=True,
        schema_constrained_output=True,
        system_instructions=True,
        source="operator_configured",
    )

    def __init__(self, extraction: dict[str, Any]) -> None:
        self.extraction = extraction

    def generate(self, request: GenerationRequest) -> GenerationResult:
        del request
        return GenerationResult(
            text=json.dumps(self.extraction, ensure_ascii=False),
            tool_calls=(),
            provider=self.provider_name,
            model_id=self.model_id,
            completion_reason="stop",
            usage=TokenUsage(),
            metadata={"synthetic_fixture": True},
        )


def build_demo() -> dict[str, Any]:
    dataset = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    case = next(item for item in dataset["cases"] if item["case_id"] == "software-team")
    provider = _FixtureProvider(case["fixture_extraction"])
    state = ProblemUnderstandingEngine(provider).understand(
        str(case["description"]),
        title=str(case["title"]),
        problem_id="synthetic-complete-software-team-demo",
    )
    state.events[0] = state.events[0].model_copy(update={"synthetic_fixture": True})

    answer = "Each of the three listed roles must be staffed by exactly one person."
    for role in state.specification.roles:
        state = revise_record(
            state,
            role.entity_id,
            {
                "minimum_staff": ScalarValue(state=ValueState.KNOWN, value=1),
                "maximum_staff": ScalarValue(state=ValueState.KNOWN, value=1),
            },
            user_statement=answer,
            actor="synthetic-demo-user",
        )
    blocking_item = next(
        item
        for item in state.specification.missing_information
        if item.blocking and not item.resolved
    )
    state = resolve_missing_information(
        state,
        blocking_item.item_id,
        answer,
        actor="synthetic-demo-user",
    )

    candidates = [
        *state.specification.agents,
        *state.specification.roles,
        *state.specification.qualifications,
        *state.specification.objectives,
        *state.specification.constraints,
    ]
    for record in candidates:
        record_id = next(
            value
            for value in (
                getattr(record, "entity_id", None),
                getattr(record, "qualification_id", None),
                getattr(record, "objective_id", None),
                getattr(record, "constraint_id", None),
            )
            if value is not None
        )
        state = review_record(
            state,
            record_id,
            ReviewStatus.CONFIRMED,
            reviewer="synthetic-demo-reviewer",
            synthetic_fixture=True,
        )

    specification = state.specification
    records = [
        *specification.agents,
        *specification.roles,
        *specification.groups,
        *specification.resources,
        *specification.qualifications,
        *specification.objectives,
        *specification.constraints,
    ]
    exact_spans = sum(
        record.provenance.source_span is not None
        and specification.original_description[
            record.provenance.source_span.start : record.provenance.source_span.end
        ]
        == record.provenance.source_span.quote
        for record in records
    )
    correction_events = [
        event
        for event in state.events
        if event.source_statement is not None and event.provenance is not None
    ]
    exact_correction_spans = sum(
        event.provenance.source_span is not None
        and event.provenance.source_span.quote == event.source_statement
        and event.provenance.source_span.start == 0
        and event.provenance.source_span.end == len(event.source_statement)
        for event in correction_events
    )
    return {
        "demo_kind": "SYNTHETIC_FIXTURE_ONLY",
        "case_id": case["case_id"],
        "provider": provider.provider_name,
        "synthetic_responses": [
            {
                "answer": answer,
                "actor": "synthetic-demo-user",
                "applied_to": "minimum_staff and maximum_staff for each candidate role",
            }
        ],
        "summary": {
            "revision": state.revision,
            "agent_count": len(specification.agents),
            "role_count": len(specification.roles),
            "qualification_count": len(specification.qualifications),
            "constraint_count": len(specification.constraints),
            "resolved_blocking_clarifications": sum(
                item.resolved and item.blocking for item in specification.missing_information
            ),
            "unresolved_blocking_clarifications": sum(
                not item.resolved and item.blocking for item in specification.missing_information
            ),
            "explicit_source_spans_exact": exact_spans,
            "correction_source_spans_exact": exact_correction_spans,
            "validation_error_count": len(specification.validation.errors),
            "readiness": specification.readiness.status.value,
            "mathematical_feasibility": specification.validation.mathematical_feasibility.value,
            "mathematical_model_ready": specification.readiness.mathematical_model_ready,
            "solver_ready": specification.readiness.solver_ready,
            "events_all_synthetic": all(event.synthetic_fixture for event in state.events),
        },
        "state": state.model_dump(mode="json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    try:
        payload = build_demo()
    except (OSError, KeyError, StopIteration, json.JSONDecodeError) as error:
        parser.error(f"synthetic case could not be loaded: {error}")
    output = arguments.output.resolve()
    allowed_root = (ROOT / "evaluation" / "solution_advisor" / "results").resolve()
    if allowed_root not in output.parents:
        parser.error("export must remain under evaluation/solution_advisor/results/")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"status": "COMPLETED", "output": str(output.relative_to(ROOT)), **payload["summary"]},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
