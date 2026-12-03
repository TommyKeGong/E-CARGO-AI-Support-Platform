#!/usr/bin/env python3
"""Validate the RAG reliability matrix and run optional serial, bounded local checks."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
DEFAULT_MATRIX = HERE / "cross_mode_matrix.jsonl"
VALID_MODES = {"ecargo", "literature", "research_agent"}
VALID_SPLITS = {"development", "held_out"}
VALID_LABELS = {
    "HUMAN VERIFIED",
    "AUTOMATICALLY PROPOSED",
    "UNLABELED",
    "UNSUPPORTED BY CORPUS",
    "NEEDS REVIEW",
}
REQUIRED_FIELDS = {
    "test_id",
    "category",
    "query",
    "language",
    "intended_modes",
    "expected_behavior_type",
    "required_source_evidence",
    "expected_answer_elements",
    "known_ambiguity",
    "ground_truth_status",
    "evaluation_status",
    "human_review_required",
    "split",
    "topic_group",
}
SAFE_PROVIDER_ERROR_CODES = {
    "Ollama returned an invalid structured response.": "malformed_structured_json",
    "Ollama returned an invalid answer.": "malformed_answer_schema",
    "Ollama returned an empty answer with citations.": "empty_answer_with_citations",
    "Ollama returned an invalid citation.": "malformed_citation",
    "Ollama cited evidence outside the selected request set.": "evidence_ref_out_of_scope",
    "Ollama returned no citations for a generated answer.": "missing_citation",
    "Ollama returned an invalid agent action.": "malformed_agent_action",
    "Ollama cited a source outside the visible request evidence.": "agent_source_ref_out_of_scope",
    "The local Ollama request timed out.": "provider_timeout",
    "The Ollama agent step timed out.": "agent_step_timeout",
    "The local Ollama service is unavailable.": "ollama_unavailable",
    "The configured Ollama model was not found.": "ollama_model_missing",
}


def safe_provider_error_code(error: BaseException) -> str:
    """Map controlled provider errors to safe codes; never emit provider payloads."""
    return SAFE_PROVIDER_ERROR_CODES.get(str(error), "unclassified_provider_error")


def load_matrix(path: Path) -> list[dict[str, Any]]:
    """Load JSONL cases and reject missing, duplicated, or unsupported labels."""
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    seen_queries: set[str] = set()
    topic_splits: dict[str, str] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            case = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON on line {line_number}") from error
        if not isinstance(case, dict) or not REQUIRED_FIELDS.issubset(case):
            raise ValueError(f"missing required fields on line {line_number}")
        test_id = case["test_id"]
        if not isinstance(test_id, str) or not test_id or test_id in seen:
            raise ValueError(f"invalid or duplicate test_id on line {line_number}")
        seen.add(test_id)
        for field in (
            "category",
            "query",
            "language",
            "expected_behavior_type",
            "known_ambiguity",
            "topic_group",
        ):
            if not isinstance(case[field], str) or not case[field].strip():
                raise ValueError(f"invalid {field} on line {line_number}")
        normalized_query = " ".join(case["query"].casefold().split())
        if normalized_query in seen_queries:
            raise ValueError(f"duplicate normalized query on line {line_number}")
        seen_queries.add(normalized_query)
        for field in (
            "intended_modes",
            "required_source_evidence",
            "expected_answer_elements",
        ):
            value = case[field]
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                raise ValueError(f"invalid {field} on line {line_number}")
        if not isinstance(case["human_review_required"], bool):
            raise ValueError(f"invalid human_review_required on line {line_number}")
        if case["ground_truth_status"] not in VALID_LABELS:
            raise ValueError(f"invalid ground_truth_status on line {line_number}")
        if case["evaluation_status"] not in VALID_LABELS:
            raise ValueError(f"invalid evaluation_status on line {line_number}")
        if case["split"] not in VALID_SPLITS:
            raise ValueError(f"invalid split on line {line_number}")
        topic_group = case["topic_group"]
        previous_split = topic_splits.setdefault(topic_group, case["split"])
        if previous_split != case["split"]:
            raise ValueError(f"topic_group crosses splits on line {line_number}")
        modes = case["intended_modes"]
        if not isinstance(modes, list) or not modes or not set(modes) <= VALID_MODES:
            raise ValueError(f"invalid intended_modes on line {line_number}")
        if not isinstance(case["query"], str) or not case["query"].strip():
            raise ValueError(f"empty query on line {line_number}")
        cases.append(case)
    if not cases:
        raise ValueError("matrix contains no cases")
    return cases


def select_cases(
    cases: list[dict[str, Any]],
    *,
    categories: set[str] | None = None,
    modes: set[str] | None = None,
    split: str = "all",
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Select cases without splitting a case across category or mode filters."""
    selected = [
        case
        for case in cases
        if (categories is None or case["category"] in categories)
        and (modes is None or bool(set(case["intended_modes"]) & modes))
        and (split == "all" or case["split"] == split)
    ]
    return selected[:limit] if limit is not None else selected


def timed_agent_search_wrapper(
    original_search: Callable[..., Any], record_elapsed_ms: Callable[[float], None]
) -> Callable[..., Any]:
    """Wrap the ResearchTools query-named contract while recording retrieval time."""

    def timed_agent_search(
        self: Any, query: str, top_k: int = 5, document_ids: Any = None
    ) -> Any:
        started = monotonic()
        try:
            return original_search(self, query, top_k, document_ids)
        finally:
            record_elapsed_ms((monotonic() - started) * 1000)

    return timed_agent_search


CSV_RESULT_FIELDS = (
    "test_id",
    "category",
    "mode",
    "status",
    "elapsed_ms",
    "intent_ms",
    "retrieval_ms",
    "selection_ms",
    "provider_ms",
    "citation_validation_ms",
    "retrieved_count",
    "selected_count",
    "citation_count",
    "invalid_citation_count",
    "tool_call_count",
    "provider_error_type",
    "provider_error_code",
)


def write_csv_report(path: Path, report: dict[str, Any]) -> None:
    """Write allowlisted metrics only; answer and evidence text are never exported."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_RESULT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for result in report.get("results", []):
            row = {field: result.get(field, "") for field in CSV_RESULT_FIELDS}
            row["citation_count"] = len(result.get("citation_chunk_ids", []))
            writer.writerow(row)


def _worker_result(
    mode: str, query: str, timeout_seconds: float, output_tokens: int
) -> dict[str, Any]:
    """Run one local pipeline case; only sanitized metrics and source IDs are emitted."""
    from sqlalchemy.orm import Session

    from app.db import create_database_engine
    from app.embeddings.local import get_local_encoder, semantic_search
    from app.rag.agent import (
        AgentLimits,
        BoundedResearchAgent,
        OllamaResearchAgentProvider,
    )
    from app.rag.citations import CitationValidator
    from app.rag.evidence import EvidenceSelector
    from app.rag.intent import route_query
    from app.rag.orchestrator import GroundedRAGOrchestrator
    from app.rag.providers import OllamaProvider
    from app.research_tools import ResearchTools

    started = monotonic()
    decision_started = monotonic()
    decision = route_query(query)
    intent_ms = round((monotonic() - decision_started) * 1000, 2)
    if decision.response_mode != "research":
        return {
            "status": "non_research_route",
            "intent": decision.intent,
            "response_mode": decision.response_mode,
            "intent_ms": intent_ms,
            "elapsed_ms": round((monotonic() - started) * 1000, 2),
        }

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        return {"status": "blocked", "error_type": "DATABASE_URL_missing"}
    provider = OllamaProvider(
        model=os.environ.get("OLLAMA_MODEL", ""),
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        timeout_seconds=timeout_seconds,
        max_output_tokens=output_tokens,
    )
    engine = create_database_engine(database_url)
    provider_ms = 0.0
    provider_error_type: str | None = None
    provider_error_code: str | None = None
    retrieval_ms = 0.0
    selection_ms = 0.0
    citation_validation_ms = 0.0

    class TimedProvider:
        provider_name = "ollama"

        def generate(self, question: str, evidence: list[Any]):
            nonlocal provider_ms, provider_error_type, provider_error_code
            t0 = monotonic()
            try:
                return provider.generate(question, evidence)
            except Exception as error:
                provider_error_type = type(error).__name__
                provider_error_code = safe_provider_error_code(error)
                raise
            finally:
                provider_ms += (monotonic() - t0) * 1000

    class TimedAgentProvider(OllamaResearchAgentProvider):
        def next_step(
            self,
            question: str,
            tool_results: list[dict[str, object]],
            *,
            timeout_seconds: float | None = None,
            retrieval_context: str | None = None,
        ):
            nonlocal provider_ms, provider_error_type, provider_error_code
            t0 = monotonic()
            try:
                return super().next_step(
                    question,
                    tool_results,
                    timeout_seconds=timeout_seconds,
                    retrieval_context=retrieval_context,
                )
            except Exception as error:
                provider_error_type = type(error).__name__
                provider_error_code = safe_provider_error_code(error)
                raise
            finally:
                provider_ms += (monotonic() - t0) * 1000

    class TimedSelector(EvidenceSelector):
        def evaluate(self, results: list[Any]):
            nonlocal selection_ms
            t0 = monotonic()
            try:
                return super().evaluate(results)
            finally:
                selection_ms += (monotonic() - t0) * 1000

    class TimedValidator(CitationValidator):
        def validate(self, session: Any, evidence: list[Any], citations: list[Any]):
            nonlocal citation_validation_ms
            t0 = monotonic()
            try:
                return super().validate(session, evidence, citations)
            finally:
                citation_validation_ms += (monotonic() - t0) * 1000

    def timed_retriever(
        session: Any, search_query: str, encoder: Any, *, top_k: int, **kwargs: Any
    ):
        nonlocal retrieval_ms
        t0 = monotonic()
        try:
            return semantic_search(session, search_query, encoder, top_k=top_k, **kwargs)
        finally:
            retrieval_ms += (monotonic() - t0) * 1000

    original_agent_search = ResearchTools.search_papers

    def record_agent_retrieval(elapsed_ms: float) -> None:
        nonlocal retrieval_ms
        retrieval_ms += elapsed_ms

    ResearchTools.search_papers = timed_agent_search_wrapper(
        original_agent_search, record_agent_retrieval
    )
    try:
        with Session(engine) as session:
            encoder = get_local_encoder()
            if mode == "literature":
                result = GroundedRAGOrchestrator(
                    provider=TimedProvider(),
                    selector=TimedSelector(),
                    citation_validator=TimedValidator(),
                    retriever=timed_retriever,
                ).answer(
                    session,
                    query,
                    encoder,
                    top_k=5,
                    debug_retrieval=True,
                )
                candidates = [
                    {
                        "document_id": item.result.document_id,
                        "chunk_id": item.result.chunk_id,
                        "score": round(item.result.similarity_score, 6),
                        "chunk_characters": len(item.result.chunk_text),
                        "selected": item.selected,
                        "selection_reason": item.selection_reason,
                    }
                    for item in result.debug_retrieval
                ]
                return {
                    "status": result.status,
                    "intent": decision.intent,
                    "response_mode": decision.response_mode,
                    "intent_ms": intent_ms,
                    "retrieval_ms": round(retrieval_ms, 2),
                    "selection_ms": round(selection_ms, 2),
                    "provider_ms": round(provider_ms, 2),
                    "citation_validation_ms": round(citation_validation_ms, 2),
                    "provider_error_type": provider_error_type,
                    "provider_error_code": provider_error_code,
                    "retrieved_count": result.retrieval.retrieved_count,
                    "selected_count": result.retrieval.selected_count,
                    "selected_context_characters": sum(
                        len(item.chunk_text) for item in result.selected_evidence
                    ),
                    "truncated_evidence_count": sum(
                        len(item.chunk_text) < len(item.original_chunk_text)
                        for item in result.selected_evidence
                    ),
                    "candidates": candidates,
                    "citation_chunk_ids": [citation.chunk_id for citation in result.citations],
                    "invalid_citation_count": result.invalid_citation_count,
                    "elapsed_ms": round((monotonic() - started) * 1000, 2),
                }

            if mode != "research_agent":
                return {"status": "skipped", "reason": "mode_not_implemented"}
            agent_provider = TimedAgentProvider(provider)
            agent = BoundedResearchAgent(
                provider=agent_provider, citation_validator=TimedValidator()
            )
            result = agent.answer(
                session,
                query,
                encoder,
                AgentLimits(
                    max_tool_calls=2,
                    max_steps=3,
                    max_evidence_items=8,
                    max_tool_result_characters=12_000,
                    timeout_seconds=timeout_seconds,
                ),
                retrieval_context=(
                    decision.retrieval_question
                    if decision.intent == "follow_up" and decision.retrieval_question != query
                    else None
                ),
            )
            return {
                "status": result.status,
                "intent": decision.intent,
                "response_mode": decision.response_mode,
                "intent_ms": intent_ms,
                "retrieval_ms": round(retrieval_ms, 2),
                "provider_ms": round(provider_ms, 2),
                "citation_validation_ms": round(citation_validation_ms, 2),
                "provider_error_type": provider_error_type,
                "provider_error_code": provider_error_code,
                "retrieved_count": len(result.evidence),
                "selected_count": len(result.evidence),
                "evidence_ids": [
                    {
                        "document_id": item.document_id,
                        "chunk_id": item.chunk_id,
                        "pdf_page_number": item.pdf_page_number,
                        "score": round(item.similarity_score, 6),
                    }
                    for item in result.evidence
                ],
                "tool_call_count": result.tool_call_count,
                "citation_chunk_ids": [citation.chunk_id for citation in result.citations],
                "invalid_citation_count": result.invalid_citation_count,
                "elapsed_ms": round((monotonic() - started) * 1000, 2),
            }
    finally:
        ResearchTools.search_papers = original_agent_search
        engine.dispose()


def _run_live_case(
    case: dict[str, Any], mode: str, timeout_seconds: float, output_tokens: int
) -> dict[str, Any]:
    """Isolate a single live check so the parent can terminate a hung local worker."""
    environment = os.environ.copy()
    environment["RAG_PROVIDER"] = "ollama"
    environment["OLLAMA_TIMEOUT_SECONDS"] = str(timeout_seconds)
    environment["OLLAMA_MAX_OUTPUT_TOKENS"] = str(output_tokens)
    environment["AGENT_TIMEOUT_SECONDS"] = str(timeout_seconds)
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--worker-mode",
        mode,
        "--query",
        case["query"],
        "--timeout-seconds",
        str(timeout_seconds),
        "--max-output-tokens",
        str(output_tokens),
    ]
    started = monotonic()
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            check=False,
            env=environment,
            text=True,
            timeout=timeout_seconds + 3,
        )
    except subprocess.TimeoutExpired:
        return {
            "test_id": case["test_id"],
            "category": case["category"],
            "mode": mode,
            "status": "timed_out",
            "elapsed_ms": round((monotonic() - started) * 1000, 2),
            "deadline_seconds": timeout_seconds + 3,
            "server_cancellation_confirmed": False,
        }
    result: dict[str, Any]
    try:
        result = json.loads(process.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        result = {"status": "worker_error", "error_type": "no_sanitized_result"}
    result.update(test_id=case["test_id"], category=case["category"], mode=mode)
    if process.returncode != 0 and result.get("status") not in {
        "provider_error",
        "blocked",
    }:
        result["worker_exit_code"] = process.returncode
    return result


def _parse_csv(value: str, allowed: set[str], name: str) -> set[str] | None:
    if value.strip().casefold() == "all":
        return None
    items = {part.strip() for part in value.split(",") if part.strip()}
    if not items or not items <= allowed:
        raise ValueError(f"invalid {name}: {', '.join(sorted(items - allowed))}")
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--categories", default="all", help="comma-separated category names or all")
    parser.add_argument("--modes", default="ecargo,literature,research_agent")
    parser.add_argument(
        "--split", choices=("all", "development", "held_out"), default="development"
    )
    parser.add_argument("--limit-cases", type=int, default=5)
    parser.add_argument("--max-requests", type=int, default=5)
    parser.add_argument("--timeout-seconds", type=float, default=30)
    parser.add_argument("--max-output-tokens", type=int, default=1024)
    parser.add_argument(
        "--live", action="store_true", help="run actual local database/Ollama checks"
    )
    parser.add_argument("--output", type=Path, help="write the sanitized JSON report to this path")
    parser.add_argument(
        "--output-csv", type=Path, help="write allowlisted metrics to a CSV file"
    )
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--worker-mode",
        choices=("literature", "research_agent"),
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--query", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.worker:
        if args.worker_mode is None or args.query is None:
            print(json.dumps({"status": "blocked", "error_type": "worker_arguments_missing"}))
            return 2
        try:
            result = _worker_result(
                args.worker_mode,
                args.query,
                args.timeout_seconds,
                args.max_output_tokens,
            )
        except Exception as error:  # noqa: BLE001 - worker boundary must keep output sanitized
            result = {"status": "worker_error", "error_type": type(error).__name__}
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0

    try:
        cases = load_matrix(args.matrix)
        categories = _parse_csv(args.categories, {case["category"] for case in cases}, "categories")
        modes = _parse_csv(args.modes, VALID_MODES, "modes")
        if not 1 <= args.limit_cases <= 80:
            raise ValueError("--limit-cases must be between 1 and 80")
        if not 1 <= args.max_requests <= 5:
            raise ValueError("--max-requests must be between 1 and 5")
        if not 1 <= args.timeout_seconds <= 120:
            raise ValueError("--timeout-seconds must be between 1 and 120")
        if not 32 <= args.max_output_tokens <= 4096:
            raise ValueError("--max-output-tokens must be between 32 and 4096")
        selected = select_cases(
            cases,
            categories=categories,
            modes=modes,
            split=args.split,
            limit=args.limit_cases,
        )
        if not selected:
            raise ValueError("no cases matched the selected filters")
        pairings = [
            (case, mode)
            for case in selected
            for mode in sorted(set(case["intended_modes"]) & (modes or VALID_MODES))
        ]
        report: dict[str, Any] = {
            "schema_version": "1.0",
            "created_at_utc": datetime.now(UTC).isoformat(),
            "run_kind": "bounded_live" if args.live else "matrix_validation_only",
            "matrix_path": args.matrix.name,
            "matrix_case_count": len(cases),
            "selected_case_count": len(selected),
            "split": args.split,
            "labels": {
                label: sum(case["evaluation_status"] == label for case in selected)
                for label in sorted(VALID_LABELS)
            },
            "max_requests": args.max_requests,
            "timeout_seconds": args.timeout_seconds,
            "max_output_tokens": args.max_output_tokens,
            "parallel_requests": False,
            "raw_answers_or_evidence_saved": False,
            "results": [],
        }
        stopped_after_timeout = False
        request_count = 0
        for case, mode in pairings:
            if mode == "ecargo":
                report["results"].append(
                    {
                        "test_id": case["test_id"],
                        "category": case["category"],
                        "mode": mode,
                        "status": "skipped",
                        "reason": "no_distinct_ecargo_mode_in_current_source",
                    }
                )
            elif not args.live:
                report["results"].append(
                    {
                        "test_id": case["test_id"],
                        "category": case["category"],
                        "mode": mode,
                        "status": "NOT_RUN",
                    }
                )
            elif stopped_after_timeout:
                report["results"].append(
                    {
                        "test_id": case["test_id"],
                        "category": case["category"],
                        "mode": mode,
                        "status": "NOT_RUN_AFTER_TIMEOUT",
                    }
                )
            elif request_count >= args.max_requests:
                report["results"].append(
                    {
                        "test_id": case["test_id"],
                        "category": case["category"],
                        "mode": mode,
                        "status": "NOT_RUN_REQUEST_CAP",
                    }
                )
            else:
                result = _run_live_case(case, mode, args.timeout_seconds, args.max_output_tokens)
                report["results"].append(result)
                request_count += 1
                stopped_after_timeout = result["status"] == "timed_out"
        report["request_count"] = request_count
        report["summary"] = {
            status: sum(result.get("status") == status for result in report["results"])
            for status in sorted({result.get("status", "unknown") for result in report["results"]})
        }
    except (OSError, ValueError) as error:
        parser.error(str(error))

    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    if args.output_csv:
        write_csv_report(args.output_csv, report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
