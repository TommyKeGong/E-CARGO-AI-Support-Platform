"""Prepare and run bounded closed-book or verified-oracle local diagnostics.

The host controller uses Docker only to run the harness inside the E-CARGO API
container, where the server-selected local model and read-only database are available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ROOT = (ROOT / "evaluation" / "results" / "local-private").resolve()


def _require_private(path: Path) -> None:
    if PRIVATE_ROOT not in path.resolve().parents:
        raise ValueError(
            "condition inputs and results must stay inside the Git-ignored local-private directory"
        )


def prepare_condition_input(
    dataset: dict[str, Any],
    *,
    condition: str,
    split: str,
    question_ids: set[str] | None = None,
    request_deadline_seconds: float = 60,
    total_budget_seconds: float = 300,
    output_token_budget: int = 256,
) -> dict[str, Any]:
    if condition not in {"closed_book", "oracle_evidence"}:
        raise ValueError("condition must be closed_book or oracle_evidence")
    if split == "held_out" or split == "heldout_test":
        raise ValueError("held-out execution is disabled for this development workflow")
    cases = dataset.get("cases") if isinstance(dataset, dict) else None
    if not isinstance(cases, list):
        raise ValueError("dataset must contain normalized cases")
    selected = [
        case
        for case in cases
        if case.get("split") == split
        and (question_ids is None or case.get("question_id") in question_ids)
    ]
    if question_ids and {case.get("question_id") for case in selected} != question_ids:
        raise ValueError("a selected question is missing or outside the requested split")
    if not selected:
        raise ValueError("no cases selected")
    prepared = []
    for case in selected:
        evidence: list[dict[str, Any]] = []
        if condition == "oracle_evidence":
            annotations = case.get("human_annotations", {}).get("evidence", [])
            verified = [
                item
                for item in annotations
                if item.get("human_verification_status")
                in {"human_verified", "domain_expert_approved"}
                and item.get("document_id")
                and item.get("chunk_id")
                and item.get("verified_supporting_passage", "").strip()
            ]
            if not verified:
                raise ValueError(f"{case.get('question_id')} has no human-verified oracle evidence")
            evidence = [
                {
                    "evidence_id": item.get("evidence_id"),
                    "document_id": item["document_id"],
                    "chunk_id": item["chunk_id"],
                    "pdf_page_number": int(
                        item.get("pdf_page_number") or item.get("source_page") or 0
                    ),
                    "verified_supporting_passage": item["verified_supporting_passage"],
                    "human_verification_status": item["human_verification_status"],
                }
                for item in verified
            ]
            if any(item["pdf_page_number"] < 1 for item in evidence):
                raise ValueError(
                    f"{case.get('question_id')} oracle evidence is missing a verified physical page"
                )
        prepared.append(
            {
                "question_id": case["question_id"],
                "question": case["question"],
                "dataset_split": split,
                "condition": condition,
                "evidence": evidence,
            }
        )
    return {
        "condition_runner_version": 1,
        "experiment_id": f"{condition}-{int(time.time())}",
        "dataset_version": dataset.get("dataset_version", "unknown"),
        "dataset_split": split,
        "provider_profile": "local_reference",
        "output_token_budget": output_token_budget,
        "request_deadline_seconds": request_deadline_seconds,
        "total_budget_seconds": total_budget_seconds,
        "max_concurrency": 1,
        "cases": prepared,
    }


def _worker_execute(input_path: Path, output_path: Path) -> int:
    sys.path.insert(0, "/app")
    from app.db import create_database_engine, session_factory
    from app.rag.providers import get_default_provider

    truth = {"1", "true", "yes"}
    if os.getenv("ONLINE_INFERENCE_ENABLED", "false").strip().casefold() in truth:
        raise RuntimeError("online inference gate must be disabled")
    if os.getenv("EXTERNAL_EVIDENCE_TRANSFER_ENABLED", "false").strip().casefold() in truth:
        raise RuntimeError("external evidence transfer gate must be disabled")
    provider = get_default_provider()
    if (
        provider.provider_name != "ollama"
        or getattr(provider, "execution_location", None) != "local"
    ):
        raise RuntimeError("condition runner requires the local Ollama profile")
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    if payload.get("max_concurrency") != 1:
        raise RuntimeError("condition execution must remain serial")
    if output_path.exists():
        raise RuntimeError("condition result path already exists")
    engine = create_database_engine()
    session = session_factory(engine)()
    try:
        session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        counts: dict[str, int] = {}
        with output_path.open("w", encoding="utf-8", newline="") as stream:
            for case in payload.get("cases", []):
                if time.monotonic() - started >= float(payload["total_budget_seconds"]):
                    record = {
                        "question_id": case.get("question_id"),
                        "status": "not_run_total_budget",
                    }
                else:
                    record = _run_condition_case(provider, session, case, payload)
                record.update(
                    {
                        "experiment_id": payload.get("experiment_id"),
                        "dataset_version": payload.get("dataset_version"),
                        "dataset_split": payload.get("dataset_split"),
                        "provider_profile": "local_reference",
                        "provider": provider.provider_name,
                        "model_id": provider.model_id,
                    }
                )
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                counts[record["status"]] = counts.get(record["status"], 0) + 1
        session.rollback()
        print(json.dumps({"records": sum(counts.values()), "statuses": counts}, sort_keys=True))
        return 0
    finally:
        session.close()
        engine.dispose()


def _run_condition_case(
    provider: Any, session: Any, case: dict[str, Any], manifest: dict[str, Any]
) -> dict[str, Any]:
    from app.llm.contracts import GenerationRequest, LLMMessage
    from app.models import AcademicDocument, DocumentChunk
    from app.rag.citations import CitationValidator
    from app.rag.evidence import Evidence
    from app.rag.generation import build_grounded_request, parse_grounded_result

    question = case.get("question")
    condition = case.get("condition")
    if not isinstance(question, str) or not question.strip():
        return {
            "question_id": case.get("question_id"),
            "status": "blocked",
            "error_category": "MISSING_QUESTION",
        }
    evidence: list[Evidence] = []
    if condition == "oracle_evidence":
        for item in case.get("evidence", []):
            if item.get("human_verification_status") not in {
                "human_verified",
                "domain_expert_approved",
            }:
                return {
                    "question_id": case.get("question_id"),
                    "status": "blocked",
                    "error_category": "ORACLE_NOT_HUMAN_VERIFIED",
                }
            chunk = session.get(DocumentChunk, item.get("chunk_id"))
            if (
                chunk is None
                or chunk.document_id != item.get("document_id")
                or chunk.pdf_page_number != item.get("pdf_page_number")
            ):
                return {
                    "question_id": case.get("question_id"),
                    "status": "blocked",
                    "error_category": "ORACLE_SOURCE_ID_OR_PAGE_MISMATCH",
                }
            document = session.get(AcademicDocument, chunk.document_id)
            passage = item.get("verified_supporting_passage", "")
            normalized_chunk = " ".join(chunk.chunk_text.casefold().split())
            normalized_passage = " ".join(passage.casefold().split())
            if (
                document is None
                or not normalized_passage
                or normalized_passage not in normalized_chunk
            ):
                return {
                    "question_id": case.get("question_id"),
                    "status": "blocked",
                    "error_category": "ORACLE_PASSAGE_NOT_VERIFIED_IN_CHUNK",
                }
            evidence.append(
                Evidence(
                    document_id=chunk.document_id,
                    source_filename=document.source_filename,
                    chunk_id=chunk.chunk_id,
                    pdf_page_number=chunk.pdf_page_number,
                    chunk_text=passage,
                    similarity_score=1.0,
                    content_type=chunk.content_type,
                    rights_status=document.rights_status,
                )
            )
    elif condition != "closed_book":
        return {
            "question_id": case.get("question_id"),
            "status": "blocked",
            "error_category": "UNSUPPORTED_CONDITION",
        }

    started = time.monotonic()
    deadline = min(
        float(manifest["request_deadline_seconds"]),
        float(getattr(provider, "timeout_seconds", 300)),
    )
    output_limit = min(
        int(manifest["output_token_budget"]),
        int(
            provider.capabilities.max_output_tokens or getattr(provider, "max_output_tokens", 1024)
        ),
    )
    if condition == "closed_book":
        request = GenerationRequest(
            messages=(
                LLMMessage(
                    role="system",
                    content=(
                        "This is a CLOSED-BOOK diagnostic: no papers or sources are supplied. "
                        "Answer the user's question only from the model's existing knowledge. "
                        "State uncertainty when appropriate. Do not invent citations, paper "
                        "details, or evidence. This result is not a production research answer. "
                        'Return JSON only with exactly {"answer":"string"}.'
                    ),
                ),
                LLMMessage(role="user", content=f"Original user question: {question}"),
            ),
            response_schema={
                "type": "object",
                "properties": {"answer": {"type": "string"}},
                "required": ["answer"],
                "additionalProperties": False,
            },
            json_output=True,
            max_output_tokens=output_limit,
            temperature=0,
            deadline_seconds=deadline,
            task="research",
            max_prompt_characters=provider.capabilities.max_prompt_characters,
        )
        try:
            generated = provider.generate(request)
        except Exception as error:
            return {
                "question_id": case.get("question_id"),
                "question": question,
                "condition": condition,
                "status": "provider_error",
                "error_category": getattr(error, "error_category", type(error).__name__),
                "total_latency_ms": round((time.monotonic() - started) * 1000),
            }
        try:
            output = json.loads(generated.text or "")
        except json.JSONDecodeError:
            output = None
        answer = output.get("answer") if isinstance(output, dict) else None
        return {
            "question_id": case.get("question_id"),
            "question": question,
            "condition": condition,
            "status": "completed"
            if isinstance(answer, str) and answer.strip()
            else "invalid_output",
            "answer": answer if isinstance(answer, str) else None,
            "citations": [],
            "structural_citation_validation": "not_applicable_closed_book",
            "provider_latency_ms": generated.latency_ms,
            "total_latency_ms": round((time.monotonic() - started) * 1000),
            "usage": generated.usage.__dict__,
            "output_token_budget": output_limit,
        }

    request = build_grounded_request(
        question,
        evidence,
        request_id=f"{manifest.get('experiment_id')}:{case.get('question_id')}",
        deadline_seconds=deadline,
        max_output_tokens=output_limit,
        schema_constrained_output=provider.capabilities.schema_constrained_output,
    )
    request = request.__class__(
        **{**request.__dict__, "max_prompt_characters": provider.capabilities.max_prompt_characters}
    )
    try:
        generated = provider.generate(request)
        parsed = parse_grounded_result(generated, evidence)
    except Exception as error:
        return {
            "question_id": case.get("question_id"),
            "question": question,
            "condition": condition,
            "status": "provider_or_output_error",
            "error_category": getattr(error, "error_category", type(error).__name__),
            "total_latency_ms": round((time.monotonic() - started) * 1000),
        }
    validation = CitationValidator().validate(session, evidence, parsed.citations)
    if validation.invalid_count or not validation.citations:
        return {
            "question_id": case.get("question_id"),
            "question": question,
            "condition": condition,
            "status": "citation_rejected",
            "answer": None,
            "citation_count": len(validation.citations),
            "invalid_citation_count": validation.invalid_count,
            "total_latency_ms": round((time.monotonic() - started) * 1000),
        }
    return {
        "question_id": case.get("question_id"),
        "question": question,
        "condition": condition,
        "status": "completed",
        "answer": parsed.answer,
        "evidence": [
            {
                "document_id": item.document_id,
                "chunk_id": item.chunk_id,
                "pdf_page_number": item.pdf_page_number,
                "text": item.chunk_text,
            }
            for item in evidence
        ],
        "citations": [citation.__dict__ for citation in validation.citations],
        "invalid_citation_count": validation.invalid_count,
        "provider_latency_ms": generated.latency_ms,
        "total_latency_ms": round((time.monotonic() - started) * 1000),
        "usage": generated.usage.__dict__,
        "output_token_budget": output_limit,
    }


def _run_in_container(container: str, input_path: Path, output_path: Path) -> int:
    _require_private(input_path)
    _require_private(output_path)
    if not container.startswith("e-cargorag-api-"):
        raise ValueError("container must be the E-CARGO development API container")
    if output_path.exists():
        raise ValueError(
            "result output already exists; use a new path to preserve earlier attempts"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    state = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Status}}", container],
        capture_output=True,
        text=True,
        check=False,
    )
    if state.returncode != 0 or state.stdout.strip() != "running":
        raise ValueError("the selected E-CARGO development API container is not running")
    script_container = "/tmp/ecargo_local_condition_runner.py"
    input_container = "/tmp/ecargo_local_condition_input.json"
    output_container = "/tmp/ecargo_local_condition_output.jsonl"
    try:
        for command in (
            ["docker", "cp", str(Path(__file__).resolve()), f"{container}:{script_container}"],
            ["docker", "cp", str(input_path.resolve()), f"{container}:{input_container}"],
        ):
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode != 0:
                raise ValueError("failed to stage private input in the local API container")
        result = subprocess.run(
            [
                "docker",
                "exec",
                container,
                "python",
                script_container,
                "worker",
                "--worker-input",
                input_container,
                "--worker-output",
                output_container,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("container-side local condition execution failed")
        copy = subprocess.run(
            ["docker", "cp", f"{container}:{output_container}", str(output_path.resolve())],
            capture_output=True,
            text=True,
            check=False,
        )
        if copy.returncode != 0:
            raise ValueError(
                "condition results were generated but could not be copied to the "
                "private result folder"
            )
        print(result.stdout.strip())
        return 0
    finally:
        subprocess.run(
            [
                "docker",
                "exec",
                container,
                "rm",
                "-f",
                script_container,
                input_container,
                output_container,
            ],
            capture_output=True,
            text=True,
            check=False,
        )


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--dataset", type=Path, required=True)
    prepare.add_argument("--condition", choices=("closed_book", "oracle_evidence"), required=True)
    prepare.add_argument("--split", choices=("pilot", "development"), required=True)
    prepare.add_argument("--question-id", action="append")
    prepare.add_argument("--request-deadline-seconds", type=float, default=60)
    prepare.add_argument("--total-budget-seconds", type=float, default=300)
    prepare.add_argument("--output-token-budget", type=int, default=256)
    prepare.add_argument("--output", type=Path, required=True)
    run = sub.add_parser("run")
    run.add_argument("--input", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--container", default="e-cargorag-api-1")
    worker = sub.add_parser("worker", help=argparse.SUPPRESS)
    worker.add_argument("--worker-input", type=Path, required=True)
    worker.add_argument("--worker-output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            _require_private(args.dataset)
            _require_private(args.output)
            if args.output.exists():
                raise ValueError("prepared input already exists; choose a new output path")
            payload = json.loads(args.dataset.read_text(encoding="utf-8"))
            prepared = prepare_condition_input(
                payload,
                condition=args.condition,
                split=args.split,
                question_ids=set(args.question_id or []) or None,
                request_deadline_seconds=args.request_deadline_seconds,
                total_budget_seconds=args.total_budget_seconds,
                output_token_budget=args.output_token_budget,
            )
            prepared["source_dataset_sha256"] = hashlib.sha256(
                args.dataset.read_bytes()
            ).hexdigest()
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(
                f"prepared {len(prepared['cases'])} local {args.condition} cases; no inference sent"
            )
            return 0
        if args.command == "run":
            return _run_in_container(args.container, args.input, args.output)
        if args.command == "worker":
            return _worker_execute(args.worker_input, args.worker_output)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(_main())
