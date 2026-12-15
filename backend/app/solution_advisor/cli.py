"""Run the isolated Solution Advisor prototype from a local terminal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.llm.contracts import (
    GenerationRequest,
    GenerationResult,
    LLMProviderError,
    ModelCapabilities,
    TokenUsage,
)
from app.rag.providers import OllamaProvider
from app.solution_advisor.engine import (
    ProblemUnderstandingEngine,
    SolutionAdvisorError,
    review_record,
)
from app.solution_advisor.schemas import ReviewStatus

REPO_ROOT = Path(__file__).resolve().parents[3]
CASE_FILE = REPO_ROOT / "evaluation" / "solution_advisor" / "cases.json"
DEFAULT_OUTPUT = REPO_ROOT / "evaluation" / "solution_advisor" / "results" / "software-team.json"


class _FixtureProvider:
    provider_name = "synthetic-fixture"
    model_id = "synthetic-fixture-v1"
    execution_location = "local"
    capabilities = ModelCapabilities(
        json_output=True,
        schema_constrained_output=True,
        system_instructions=True,
        source="operator_configured",
    )

    def __init__(self, extraction: dict[str, object]) -> None:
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
            metadata={"fixture_only": True},
        )


def _case(case_id: str) -> dict[str, object]:
    try:
        payload = json.loads(CASE_FILE.read_text(encoding="utf-8"))
        case = next(item for item in payload["cases"] if item["case_id"] == case_id)
    except (OSError, json.JSONDecodeError, KeyError, StopIteration) as error:
        raise ValueError("The requested synthetic case is unavailable.") from error
    return case


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="software-team", help="Synthetic case ID")
    parser.add_argument(
        "--provider",
        choices=("fixture", "ollama"),
        default="fixture",
        help="Use the deterministic synthetic fixture or local Ollama only",
    )
    parser.add_argument("--model", default="qwen3:4b", help="Local Ollama model name")
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:11434", help="Loopback Ollama endpoint"
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--simulate-review",
        action="store_true",
        help="Mark one synthetic-fixture review event; never a real user confirmation",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        case = _case(arguments.case)
        description = str(case["description"])
        if arguments.provider == "fixture":
            extraction = case.get("fixture_extraction")
            if not isinstance(extraction, dict):
                raise ValueError("This case has no deterministic fixture extraction.")
            provider = _FixtureProvider(extraction)
        else:
            if arguments.simulate_review:
                raise ValueError("Synthetic review simulation is allowed only for fixture mode.")
            provider = OllamaProvider(
                model=arguments.model,
                base_url=arguments.base_url,
                timeout_seconds=30,
                max_output_tokens=768,
            )
        engine = ProblemUnderstandingEngine(provider)
        state = engine.understand(
            description,
            title=str(case["title"]),
            problem_id=f"synthetic-{case['case_id']}",
        )
        if arguments.simulate_review:
            constraints = state.specification.constraints
            if not constraints:
                raise ValueError("The fixture produced no constraint to review.")
            state = review_record(
                state,
                constraints[0].constraint_id,
                ReviewStatus.CONFIRMED,
                reviewer="synthetic-fixture-review",
                synthetic_fixture=True,
            )
        output_path = arguments.output.resolve()
        allowed_root = (REPO_ROOT / "evaluation" / "solution_advisor" / "results").resolve()
        if allowed_root not in output_path.parents:
            raise ValueError("Exports must remain under evaluation/solution_advisor/results/.")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(state.model_dump_json(indent=2), encoding="utf-8", newline="\n")
        records = [
            item
            for field in (
                "agents",
                "roles",
                "groups",
                "resources",
                "qualifications",
                "objectives",
                "constraints",
            )
            for item in getattr(state.specification, field)
        ]
        spans = [
            item.provenance.source_span
            for item in records
            if item.provenance.source_span is not None
        ]
        exact_spans = sum(
            state.specification.original_description[span.start : span.end] == span.quote
            for span in spans
        )
        summary = {
            "status": "COMPLETED",
            "case_id": case["case_id"],
            "provider": provider.provider_name,
            "model_id": provider.model_id,
            "agent_count": len(state.specification.agents),
            "role_count": len(state.specification.roles),
            "qualification_count": len(state.specification.qualifications),
            "constraint_count": len(state.specification.constraints),
            "clarification_count": len(state.specification.missing_information),
            "source_spans_exact": exact_spans,
            "source_spans_total": len(spans),
            "unanchored_candidates": sum(
                item.code == "SOURCE_QUOTE_NOT_FOUND"
                for item in state.specification.missing_information
            ),
            "readiness": state.specification.readiness.status.value
            if state.specification.readiness
            else "NOT_ASSESSED",
            "inference_latency_ms": state.inference.latency_ms if state.inference else None,
            "completion_reason": state.inference.completion_reason if state.inference else None,
            "synthetic_review_event": bool(state.events and state.events[-1].synthetic_fixture),
            "output": str(output_path.relative_to(REPO_ROOT)),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except SolutionAdvisorError as error:
        failure = {
            "status": "FAILED",
            "code": error.code,
            "message": str(error),
            "diagnostics": error.diagnostics,
        }
        print(json.dumps(failure, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    except LLMProviderError as error:
        failure = {
            "status": "FAILED",
            "code": error.code,
            "message": str(error),
        }
        print(json.dumps(failure, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    except (ValueError, OSError) as error:
        print(f"Solution Advisor failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
