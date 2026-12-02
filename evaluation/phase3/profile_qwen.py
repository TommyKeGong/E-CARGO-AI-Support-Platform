"""Run three bounded, sequential Qwen profiles without persisting answer/document text."""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any

sys.path.insert(0, "/app")

from run_retrieval_benchmark import _dense_search
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.embeddings.local import (
    LOCAL_MODEL_ID,
    LOCAL_MODEL_REVISION,
    get_local_encoder,
    validate_embedding,
)
from app.rag.citations import CitationValidator
from app.rag.evidence import EvidenceSelector
from app.rag.providers import OllamaProvider, ProviderError, _post_json

QUESTION = "What is the E-CARGO model?"
HERE = Path(__file__).resolve().parent
TELEMETRY_FIELDS = (
    "total_duration",
    "load_duration",
    "prompt_eval_count",
    "prompt_eval_duration",
    "eval_count",
    "eval_duration",
)


def _safe_number(value: Any) -> int | float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def main() -> int:
    provider = OllamaProvider.from_environment()
    encoder = get_local_encoder()
    engine = create_database_engine()
    session = Session(bind=engine)
    session.execute(text("SET TRANSACTION READ ONLY"))

    started = monotonic()
    vector = validate_embedding(
        encoder.encode([QUESTION], normalize_embeddings=True, show_progress_bar=False)[0]
    )
    embedding_ms = (monotonic() - started) * 1000
    started = monotonic()
    retrieved = _dense_search(session, vector)
    retrieval_ms = (monotonic() - started) * 1000

    reports: list[dict[str, Any]] = []
    profiles = (
        {"name": "current", "selector": EvidenceSelector(), "think": None},
        {"name": "think_disabled", "selector": EvidenceSelector(), "think": False},
        {
            "name": "reduced_evidence",
            "selector": EvidenceSelector(max_evidence=2, max_total_characters=1800),
            "think": None,
        },
    )

    for profile in profiles:
        request_id = str(uuid.uuid4())
        selection_started = monotonic()
        evidence = profile["selector"].select(retrieved)
        selection_ms = (monotonic() - selection_started) * 1000
        prompt_started = monotonic()
        prompt_characters = len(provider._build_prompt(QUESTION, evidence))
        prompt_build_ms = (monotonic() - prompt_started) * 1000
        telemetry: dict[str, int | float | None] = {}
        request_measurements: dict[str, Any] = {}

        def measured_requester(url: str, body: bytes, timeout_seconds: float) -> tuple[int, bytes]:
            payload = json.loads(body.decode("utf-8"))
            if profile["think"] is not None:
                payload["think"] = profile["think"]
            request_measurements["options"] = payload.get("options", {})
            request_measurements["think_configured"] = "think" in payload
            request_measurements["prompt_characters"] = len(payload.get("prompt", ""))
            request_measurements["timeout_seconds"] = timeout_seconds
            call_started = monotonic()
            status_code, response_bytes = _post_json(
                url,
                json.dumps(payload, separators=(",", ":")).encode("utf-8"),
                timeout_seconds,
            )
            request_measurements["request_wall_ms"] = (monotonic() - call_started) * 1000
            try:
                envelope = json.loads(response_bytes.decode("utf-8"))
                telemetry.update(
                    {name: _safe_number(envelope.get(name)) for name in TELEMETRY_FIELDS}
                )
                request_measurements["response_characters"] = len(envelope.get("response", ""))
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
                request_measurements["telemetry_parse_error"] = True
            return status_code, response_bytes

        provider.requester = measured_requester
        generation_started = monotonic()
        try:
            output = provider.generate(QUESTION, evidence)
            provider_error = None
        except ProviderError as error:
            output = None
            provider_error = type(error).__name__
        provider_total_ms = (monotonic() - generation_started) * 1000

        validation_started = monotonic()
        if output is not None:
            validation = CitationValidator().validate(session, evidence, output.citations)
            valid_citations = len(validation.citations)
            invalid_citations = validation.invalid_count
        else:
            valid_citations = 0
            invalid_citations = 0
        validation_ms = (monotonic() - validation_started) * 1000
        eval_duration = telemetry.get("eval_duration")
        eval_count = telemetry.get("eval_count")
        tokens_per_second = (
            float(eval_count) / (float(eval_duration) / 1_000_000_000)
            if eval_count is not None and eval_duration and eval_duration > 0
            else None
        )
        reports.append(
            {
                "request_id": request_id,
                "profile": profile["name"],
                "question_id": "ecargo-definition-01",
                "status": output.status if output else "provider_error",
                "provider_error_type": provider_error,
                "retrieved_count": len(retrieved),
                "selected_count": len(evidence),
                "selected_characters": sum(len(item.chunk_text) for item in evidence),
                "answer_characters": len(output.answer or "") if output else None,
                "valid_structural_citation_count": valid_citations,
                "invalid_citation_count": invalid_citations,
                "semantic_support_review": (
                    "not_human_reviewed; not inferred from structural validity"
                ),
                "timings_ms": {
                    "embedding": round(embedding_ms, 2),
                    "dense_retrieval": round(retrieval_ms, 2),
                    "evidence_selection": round(selection_ms, 2),
                    "prompt_construction": round(prompt_build_ms, 2),
                    "ollama_http_request": round(
                        float(request_measurements.get("request_wall_ms", 0.0)), 2
                    ),
                    "provider_total_including_parse": round(provider_total_ms, 2),
                    "provider_parse_and_overhead_estimate": round(
                        max(
                            0.0,
                            provider_total_ms
                            - float(request_measurements.get("request_wall_ms", 0.0)),
                        ),
                        2,
                    ),
                    "citation_validation": round(validation_ms, 2),
                },
                "ollama_telemetry": {
                    **telemetry,
                    "generation_tokens_per_second": round(tokens_per_second, 3)
                    if tokens_per_second
                    else None,
                },
                "request_settings": {
                    "think_configured": request_measurements.get("think_configured"),
                    "options": request_measurements.get("options"),
                    "prompt_characters": prompt_characters,
                    "request_prompt_characters": request_measurements.get("prompt_characters"),
                    "timeout_seconds": request_measurements.get("timeout_seconds"),
                },
            }
        )
        print(
            json.dumps(
                {
                    "profile": profile["name"],
                    "status": reports[-1]["status"],
                    "total_ms": round(provider_total_ms, 1),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )

    session.rollback()
    session.close()
    engine.dispose()
    output = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "model": os.environ.get("OLLAMA_MODEL", ""),
        "embedding_model": f"{LOCAL_MODEL_ID}@{LOCAL_MODEL_REVISION}",
        "question_id": "ecargo-definition-01",
        "question": QUESTION,
        "bounded_sequential_requests": len(reports),
        "reports": reports,
        "summary": {
            "successful_profiles": sum(item["status"] == "answered" for item in reports),
            "structurally_valid_citations": sum(
                item["valid_structural_citation_count"] for item in reports
            ),
            "invalid_citations": sum(item["invalid_citation_count"] for item in reports),
            "semantic_support_status": "requires human review of cited evidence and answer claims",
            "private_document_text_persisted": False,
        },
    }
    path = HERE / "inference_profiles.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    review_items = [
        {
            "review_item_id": item["request_id"],
            "profile": item["profile"],
            "question_id": item["question_id"],
            "provider_status": item["status"],
            "structurally_valid_citation_count": item["valid_structural_citation_count"],
            "invalid_citation_count": item["invalid_citation_count"],
            "answer_text_persisted": False,
            "citation_record_ids_persisted": False,
            "semantic_support": None,
            "unsupported_claims": None,
            "overstated_claims": None,
            "numerical_claim_check": None,
            "concept_confusion_check": None,
            "review_status": "pending_replay_required",
        }
        for item in reports
    ]
    (HERE / "citation_review_queue.jsonl").write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in review_items),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {"output": str(path), "summary": output["summary"], "reports": reports},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
