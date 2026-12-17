"""Run the isolated Solution Advisor prototype from a local terminal."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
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
PRIVATE_RUN_ROOT = REPO_ROOT / "evaluation" / "results" / "local-private" / "phase31a" / "advisor"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,79}\Z", re.ASCII)
_RUN_ID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z",
    re.ASCII,
)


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
    parser.add_argument(
        "--output",
        type=Path,
        help="Legacy local output path (cannot be combined with Phase 3.1A run identity flags)",
    )
    parser.add_argument("--run-id", help="Canonical lowercase UUID v4 for a private Phase 3.1A run")
    parser.add_argument(
        "--condition-id", help="Stable condition identity for a private Phase 3.1A run"
    )
    parser.add_argument(
        "--attempt", type=int, help="Positive attempt number for a private Phase 3.1A run"
    )
    parser.add_argument(
        "--simulate-review",
        action="store_true",
        help="Mark one synthetic-fixture review event; never a real user confirmation",
    )
    return parser


def _canonical_sha(value: object) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _dataset_sha(dataset: dict[str, object]) -> str:
    normalized = json.loads(json.dumps(dataset, ensure_ascii=False, allow_nan=False))
    normalized.pop("human_annotation_import", None)
    cases = normalized.get("cases")
    if isinstance(cases, list):
        for case in cases:
            if isinstance(case, dict):
                case.pop("human_annotations", None)
    return _canonical_sha(normalized)


def _write_exclusive(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    try:
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(rendered)
    except FileExistsError as error:
        raise ValueError(
            "This run identity already has an artifact; use a new run ID or attempt."
        ) from error


def _result_record(
    *,
    run_id: str,
    case: dict[str, object],
    dataset: dict[str, object],
    condition_id: str,
    attempt: int,
    provider: object,
    state: object,
) -> dict[str, object]:
    trace = getattr(state, "inference", None)
    observed_provider = getattr(trace, "provider", None)
    observed_model = getattr(trace, "model_id", None)
    observed_location = getattr(trace, "execution_location", None)
    provider_name = getattr(provider, "provider_name", None)
    provider_model = getattr(provider, "model_id", None)
    kind: str | None = None
    if isinstance(provider, _FixtureProvider):
        if (
            observed_provider == provider_name == "synthetic-fixture"
            and observed_model == provider_model == "synthetic-fixture-v1"
            and observed_location == "local"
        ):
            kind = "FIXTURE"
    elif isinstance(provider, OllamaProvider):
        if (
            observed_provider == provider_name
            and observed_model == provider_model
            and observed_location == "local"
        ):
            kind = "MODEL"
    record: dict[str, object] = {
        "schema_version": 1,
        "identity": {
            "run_id": run_id,
            "case_id": str(case["case_id"]),
            "condition_id": condition_id,
            "attempt": attempt,
        },
        "capture_status": "COMPLETED",
        "input_sha256": _canonical_sha(
            {"description": str(case["description"]).strip(), "title": str(case["title"])}
        ),
        "dataset_sha256": _dataset_sha(dataset),
        "observed": {
            "source": "CLI_RESULT",
            "kind": kind,
            "provider": observed_provider,
            "model_id": observed_model,
            "execution_location": observed_location,
            "runtime_build_id": None,
            "corpus_fingerprint": None,
            "prompt_sha256": None,
            "schema_sha256": None,
            "controls_sha256": None,
        },
        "outcome": "DRAFT_EXTRACTED",
        "answer_sha256": None,
        "evidence": {
            "status": "UNAVAILABLE",
            "model_visible": None,
            "model_visible_sha256": None,
            "ui_displayed": None,
            "ui_displayed_sha256": None,
        },
        "identity_status": "UNVERIFIED",
        "eligibility": "NONE",
        "reasons": ["SCORER_RECALCULATES_ELIGIBILITY"],
        "state": json.loads(state.model_dump_json()),
    }
    record["artifact_sha256"] = _canonical_sha(
        {
            key: value
            for key, value in record.items()
            if key not in {"artifact_sha256", "identity_status", "eligibility", "reasons"}
        }
    )
    return record


def _run_path(run_id: str, case_id: str, condition_id: str, attempt: int) -> Path:
    identity = {
        "run_id": run_id,
        "case_id": case_id,
        "condition_id": condition_id,
        "attempt": attempt,
    }
    key_digest = _canonical_sha(identity)
    root = PRIVATE_RUN_ROOT.resolve()
    target = (root / run_id / f"result-{key_digest}.json").resolve()
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("The private run path is invalid.") from error
    return target


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    arguments = parser.parse_args(argv)
    run_values = (arguments.run_id, arguments.condition_id, arguments.attempt)
    has_run_value = any(value is not None for value in run_values)
    if has_run_value and not all(value is not None for value in run_values):
        parser.error("--run-id, --condition-id, and --attempt must be provided together")
    if all(value is not None for value in run_values):
        if arguments.output is not None:
            parser.error("--output cannot be combined with Phase 3.1A run identity flags")
        if (
            not isinstance(arguments.run_id, str)
            or not _RUN_ID_RE.fullmatch(arguments.run_id)
            or str(uuid.UUID(arguments.run_id)) != arguments.run_id
        ):
            parser.error("--run-id must be a canonical lowercase UUID v4")
        if not isinstance(arguments.condition_id, str) or not _ID_RE.fullmatch(
            arguments.condition_id
        ):
            parser.error("--condition-id must be a stable 1-80 character ASCII identifier")
        if type(arguments.attempt) is not int or arguments.attempt < 1:
            parser.error("--attempt must be a positive integer")
    output_path = (
        arguments.output.resolve() if arguments.output is not None else DEFAULT_OUTPUT.resolve()
    )
    try:
        dataset = json.loads(CASE_FILE.read_text(encoding="utf-8"))
        case = next(item for item in dataset["cases"] if item["case_id"] == arguments.case)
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
        if all(value is not None for value in run_values):
            output_path = _run_path(
                arguments.run_id, str(case["case_id"]), arguments.condition_id, arguments.attempt
            )
            _write_exclusive(
                output_path,
                _result_record(
                    run_id=arguments.run_id,
                    case=case,
                    dataset=dataset,
                    condition_id=arguments.condition_id,
                    attempt=arguments.attempt,
                    provider=provider,
                    state=state,
                ),
            )
        else:
            allowed_root = (REPO_ROOT / "evaluation" / "solution_advisor" / "results").resolve()
            if allowed_root not in output_path.parents:
                raise ValueError("Exports must remain under evaluation/solution_advisor/results/.")
            if output_path.exists():
                raise ValueError(
                    (
                        "The output already exists. Choose a new --output path; existing results "
                        "are never overwritten."
                    )
                )
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with output_path.open("x", encoding="utf-8", newline="\n") as output:
                output.write(state.model_dump_json(indent=2) + "\n")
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
        }
        try:
            summary["output"] = str(output_path.relative_to(REPO_ROOT))
        except ValueError:
            summary["output"] = "private phase31a artifact"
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
