"""Technical and explicitly human-judged metrics for local benchmark artifacts."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from evaluation.benchmarks.run_contract import (
    Eligibility,
    IdentityStatus,
    Outcome,
    ResultArtifactV1,
    dataset_digest,
    find_duplicate_keys,
    match_annotations,
    parse_result_artifact,
    validate_manifest_v1,
    validate_result_identity,
)

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ROOT = (ROOT / "evaluation" / "results" / "local-private").resolve()
VERIFIED_EVIDENCE_STATES = {"human_verified", "domain_expert_approved"}
SUPPORTED_FACT_STATES = {"supported", "human_verified", "domain_expert_approved"}
EVALUABLE_CITATION_LABELS = {"supported", "partially_supported", "unsupported", "contradicted"}


def _metric(numerator: float | int, denominator: float | int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": numerator / denominator if denominator else None,
        "status": "AVAILABLE" if denominator else "PENDING_NO_ELIGIBLE_LABELS",
    }


def _model_abstention_rate(outcomes: Counter[str]) -> dict[str, Any]:
    """Report observed model decisions, not whether abstention was correct."""
    abstained = outcomes[Outcome.MODEL_ABSTAINED]
    report = _metric(abstained, outcomes[Outcome.ANSWERED] + abstained)
    if not report["denominator"]:
        report["status"] = "PENDING_NO_ATTRIBUTED_MODEL_DECISIONS"
    return report


def _latencies(values: list[int]) -> dict[str, Any]:
    ordered = sorted(values)
    if not ordered:
        return {"count": 0, "mean": None, "p50": None, "p95": None, "max": None}
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "count": len(ordered),
        "mean": round(statistics.mean(ordered), 1),
        "p50": ordered[(len(ordered) - 1) // 2],
        "p95": ordered[p95_index],
        "max": ordered[-1],
    }


def _phase_records(
    manifest: Any,
    records: list[dict[str, Any]],
) -> tuple[Any, list[ResultArtifactV1], list[Any], int]:
    phase = manifest if hasattr(manifest, "conditions") else validate_manifest_v1(manifest)
    artifacts: list[ResultArtifactV1] = []
    unverified_legacy = 0
    for record in records:
        if not isinstance(record, dict) or "schema_version" not in record:
            unverified_legacy += 1
            continue
        try:
            artifacts.append(parse_result_artifact(record))
        except ValueError:
            unverified_legacy += 1
    duplicate_keys = find_duplicate_keys(artifacts)
    decisions = [
        validate_result_identity(phase, artifact, duplicate_keys) for artifact in artifacts
    ]
    return phase, artifacts, decisions, unverified_legacy


def _technical_projection(artifact: ResultArtifactV1, decision: Any) -> dict[str, Any]:
    data = dict(artifact.metrics or {})
    status = {
        "COMPLETED": "completed",
        "FAILED": "failed",
        "BLOCKED": "blocked",
        "NOT_RUN": "not_run",
    }[artifact.capture_status]
    outcome = {
        "ANSWERED": "answered",
        "DRAFT_EXTRACTED": "draft_extracted",
        "DETERMINISTIC_ROUTE": "deterministic_route",
        "RETRIEVAL_ONLY": "retrieval_only",
        "RETRIEVAL_INSUFFICIENT": "retrieval_insufficient",
        "MODEL_ABSTAINED": "model_abstained",
        "INSUFFICIENT_EVIDENCE_UNATTRIBUTED": "insufficient_evidence_unattributed",
        "CITATION_VALIDATION_FAILED": "citation_validation_failed",
        "PROVIDER_REFUSAL": "provider_refusal",
        "RUNTIME_ERROR": "runtime_error",
        "NOT_APPLICABLE": "not_applicable",
    }[artifact.outcome]
    data.update(
        {
            "status": status,
            "final_outcome": outcome,
            "identity_status": decision.identity_status,
            "eligibility": decision.eligibility,
            "identity_reasons": list(decision.reasons),
            "run_identity": {
                "run_id": artifact.identity.run_id,
                "case_id": artifact.identity.case_id,
                "condition_id": artifact.identity.condition_id,
                "attempt": artifact.identity.attempt,
            },
        }
    )
    return data


def calculate_technical_metrics(
    records: list[dict[str, Any]],
    *,
    manifest: Any | None = None,
) -> dict[str, Any]:
    """Aggregate runtime outcomes without treating them as academic accuracy."""
    if manifest is not None:
        phase, artifacts, decisions, legacy_count = _phase_records(manifest, records)
        projected = [
            _technical_projection(row, decision) for row, decision in zip(artifacts, decisions)
        ]
        report = calculate_technical_metrics(projected)
        formal_outcomes = Counter(
            row.outcome
            for row, decision in zip(artifacts, decisions)
            if decision.eligibility == Eligibility.FORMAL
        )
        report["abstention_rate"] = _model_abstention_rate(formal_outcomes)
        report["abstention_rate_scope"] = "FORMAL_PRIMARY_ATTRIBUTED_MODEL_DECISIONS"
        report["legacy_unverified"] = False
        report["legacy_unverified_record_count"] = legacy_count
        report["phase31a"] = {
            "run_id": phase.run_id,
            "intent": phase.intent,
            "identity_status_counts": dict(Counter(row.identity_status for row in decisions)),
            "eligibility_counts": dict(Counter(row.eligibility for row in decisions)),
            "attempt_outcome_counts": dict(Counter(row.outcome for row in artifacts)),
            "attempt_count_includes_all_capture_statuses": len(artifacts),
            "academic_quality_claim": "NOT_ESTABLISHED",
        }
        return report
    completed = [row for row in records if row.get("status") == "completed"]
    outcomes = Counter(str(row.get("final_outcome") or "NOT_REPORTED") for row in completed)
    timeout_categories = {"PROVIDER_TIMEOUT", "AGENT_DEADLINE_EXCEEDED"}
    provider_categories = {
        "PROVIDER_UNAVAILABLE",
        "PROVIDER_AUTHENTICATION_ERROR",
        "PROVIDER_RATE_LIMITED",
        "PROVIDER_TIMEOUT",
        "CONTEXT_LIMIT_EXCEEDED",
        "UNSUPPORTED_CAPABILITY",
        "INVALID_PROVIDER_REQUEST",
        "UNKNOWN_PROVIDER_ERROR",
        "PROVIDER_OUTPUT_ERROR",
    }
    timeouts = sum(
        row.get("status") == "timeout" or row.get("error_category") in timeout_categories
        for row in records
    )
    provider_failures = sum(
        row.get("final_outcome") == "provider_error"
        or row.get("error_category") in provider_categories
        for row in records
    )
    valid_citations = sum(
        int((row.get("structural_citation_validation") or {}).get("valid_count", 0))
        for row in completed
    )
    invalid_citations = sum(
        int((row.get("structural_citation_validation") or {}).get("invalid_count", 0))
        for row in completed
    )
    latencies = [
        int(row["total_latency_ms"])
        for row in records
        if isinstance(row.get("total_latency_ms"), (int, float))
        and not isinstance(row.get("total_latency_ms"), bool)
    ]
    usages = [row.get("usage") or {} for row in completed]
    reported_usage = [item for item in usages if item.get("source") == "provider_reported"]
    costs = [
        float(row["estimated_cost"])
        for row in completed
        if isinstance(row.get("estimated_cost"), (int, float))
        and not isinstance(row.get("estimated_cost"), bool)
    ]
    return {
        "attempt_count": len(records),
        "completed_http_response_count": len(completed),
        "application_outcomes": dict(outcomes),
        "technical_completion_rate": _metric(len(completed), len(records)),
        "answered_rate": _metric(outcomes.get("answered", 0), len(completed)),
        "abstention_rate": _metric(
            outcomes.get("insufficient_evidence", 0) + outcomes.get("abstained", 0), len(completed)
        ),
        "timeout_rate": _metric(timeouts, len(records)),
        "provider_failure_rate": _metric(provider_failures, len(records)),
        "structural_citation_validity": {
            **_metric(valid_citations, valid_citations + invalid_citations),
            "valid": valid_citations,
            "invalid": invalid_citations,
            "warning": "Structural provenance validation is not semantic citation support.",
        },
        "tool_calls": {
            "total": sum(int(row.get("tool_call_count", 0) or 0) for row in completed),
            "provider_calls": sum(int(row.get("provider_call_count", 0) or 0) for row in completed),
        },
        "token_usage": {
            "input_tokens": sum(int(item.get("input_tokens", 0) or 0) for item in usages),
            "output_tokens": sum(int(item.get("output_tokens", 0) or 0) for item in usages),
            "provider_reported_cases": len(reported_usage),
            "completed_cases": len(completed),
        },
        "latency_ms": _latencies(latencies),
        "estimated_cost": {
            "value": sum(costs) if costs else None,
            "currency": next(
                (row.get("cost_currency") for row in completed if row.get("cost_currency")), None
            ),
            "status": "AVAILABLE" if costs else "NOT_REPORTED_OR_LOCAL_MODEL_NOT_APPLICABLE",
            "denominator": len(costs),
        },
        "academic_accuracy": "NOT_ESTIMATED_FROM_TECHNICAL_OUTCOMES",
        "legacy_unverified": True,
    }


def _as_int(value: Any, *, minimum: int, maximum: int) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if minimum <= number <= maximum else None


def _tokens(value: Any) -> set[str]:
    if isinstance(value, list):
        return {str(item).strip() for item in value if str(item).strip()}
    if not isinstance(value, str) or not value.strip():
        return set()
    text = value.strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return {str(item).strip() for item in parsed if str(item).strip()}
    return {item.strip() for item in text.replace(";", ",").split(",") if item.strip()}


def _system_key(row: dict[str, Any], aliases: dict[str, str]) -> str:
    raw = row.get("system_id") or row.get("anonymous_system_id") or row.get("system") or ""
    key = str(raw).strip()
    return aliases.get(key.casefold(), key)


def _groups(rows: list[dict[str, Any]], aliases: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[_system_key(row, aliases)].append(row)
    return grouped


def _mean_score(rows: list[dict[str, Any]], field: str) -> dict[str, Any]:
    scores = [
        score
        for row in rows
        if (score := _as_int(row.get(field), minimum=0, maximum=4)) is not None
    ]
    return {
        **_metric(sum(scores), len(scores)),
        "mean_score": round(statistics.mean(scores), 3) if scores else None,
        "scale": "0-4",
    }


def _verified_gold_evidence(case: dict[str, Any]) -> set[str]:
    annotations = case.get("human_annotations") or {}
    return {
        str(item.get("chunk_id"))
        for item in annotations.get("evidence", [])
        if item.get("human_verification_status", "").strip().casefold() in VERIFIED_EVIDENCE_STATES
        and item.get("chunk_id")
        and item.get("document_id")
        and str(item.get("pdf_page_number") or "").isdigit()
        and int(item.get("pdf_page_number") or 0) > 0
        and item.get("verified_supporting_passage", "").strip()
    }


def _ranked_chunks(result: dict[str, Any]) -> list[str]:
    candidates = result.get("candidate_rankings") or []
    if candidates:
        ordered = sorted(candidates, key=lambda item: item.get("rank") or 10**9)
    else:
        ordered = result.get("selected_evidence") or []
    return [str(item.get("chunk_id")) for item in ordered if item.get("chunk_id")]


def _review_attempt(row: dict[str, Any]) -> int:
    return _as_int(row.get("attempt"), minimum=1, maximum=10**9) or 1


def _retrieval_metrics(
    result_rows: list[dict[str, Any]],
    review_rows: list[dict[str, Any]],
    cases_by_id: dict[str, dict[str, Any]],
    *,
    k: int,
) -> dict[str, Any]:
    reviews_by_query: dict[tuple[str, int], dict[str, int]] = defaultdict(dict)
    for row in review_rows:
        chunk_id = str(row.get("chunk_id") or "").strip()
        grade = _as_int(row.get("relevance_0_to_3"), minimum=0, maximum=3)
        if chunk_id and grade is not None:
            key = (str(row.get("question_id")), _review_attempt(row))
            reviews_by_query[key][chunk_id] = grade

    precision_hits = 0
    precision_denominator = 0
    reciprocal_sum = 0.0
    judged_queries = 0
    dcg_sum = 0.0
    ideal_dcg_sum = 0.0
    ndcg_queries = 0
    recall_hits = 0
    recall_gold = 0
    recall_queries = 0
    ranked_items = 0
    judged_items = 0

    for result in result_rows:
        question_id = str(result.get("question_id") or result.get("case_id") or "")
        attempt = _review_attempt(result)
        chunks = _ranked_chunks(result)[:k]
        if not question_id:
            continue
        gold = _verified_gold_evidence(cases_by_id.get(question_id, {}))
        if gold:
            recall_queries += 1
            recall_gold += len(gold)
            recall_hits += len(set(chunks) & gold)

        grades_by_chunk = reviews_by_query.get((question_id, attempt), {})
        grades = [grades_by_chunk.get(chunk) for chunk in chunks]
        ranked_items += len(chunks)
        judged_items += sum(grade is not None for grade in grades)
        if not chunks or any(grade is None for grade in grades):
            continue
        numeric_grades = [int(grade) for grade in grades if grade is not None]
        judged_queries += 1
        relevant_ranks = [rank for rank, grade in enumerate(numeric_grades, start=1) if grade > 0]
        if relevant_ranks:
            reciprocal_sum += 1.0 / relevant_ranks[0]
        precision_hits += sum(grade > 0 for grade in numeric_grades)
        precision_denominator += k
        dcg = sum(
            (2**grade - 1) / math.log2(rank + 1)
            for rank, grade in enumerate(numeric_grades, start=1)
        )
        ideal = sorted(numeric_grades, reverse=True)
        idcg = sum(
            (2**grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(ideal, start=1)
        )
        if idcg > 0:
            dcg_sum += dcg
            ideal_dcg_sum += idcg
            ndcg_queries += 1

    return {
        f"precision_at_{k}": _metric(precision_hits, precision_denominator),
        f"mrr_at_{k}": _metric(reciprocal_sum, judged_queries),
        f"ndcg_at_{k}": _metric(dcg_sum, ideal_dcg_sum),
        f"recall_at_{k}_verified_evidence_pool": {
            **_metric(recall_hits, recall_gold),
            "eligible_questions": recall_queries,
            "note": (
                "Exact chunk-ID recall against the human-verified evidence pool; "
                "pool completeness is a reviewer decision."
            ),
        },
        "relevance_judgment_coverage": _metric(judged_items, ranked_items),
        "fully_judged_query_count": judged_queries,
        "ndcg_eligible_query_count": ndcg_queries,
        "unjudged_results_policy": (
            "A query contributes to Precision/MRR/nDCG only when every returned "
            "top-K item is judged."
        ),
    }


def _fact_coverage(
    answer_rows: list[dict[str, Any]],
    case: dict[str, Any],
    *,
    prefix: str,
) -> dict[str, Any]:
    annotations = case.get("human_annotations") or {}
    classification_field = (
        "human_required_or_optional" if prefix == "required" else "human_essential_or_optional"
    )
    accepted_classification = "required" if prefix == "required" else "essential"
    verified = {
        str(item.get("fact_id"))
        for item in annotations.get("facts", [])
        if str(item.get("status", "")).strip().casefold() in SUPPORTED_FACT_STATES
        and str(item.get(classification_field, "")).strip().casefold() == accepted_classification
        and item.get("fact_id")
    }
    facts = {
        str(fact.get("fact_id"))
        for field in ("required_facts", "optional_facts")
        for fact in case.get(field, [])
        if isinstance(fact, dict) and fact.get("fact_id")
    }
    verified &= facts
    covered = 0
    denominator = 0
    for row in answer_rows:
        reviewed = _tokens(row.get(f"reviewed_{prefix}_fact_ids")) & verified
        covered_ids = _tokens(row.get(f"covered_{prefix}_fact_ids")) & reviewed
        covered += len(covered_ids)
        denominator += len(reviewed)
    return _metric(covered, denominator)


def _imported_annotation_rows(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if any(key in value for key in ("run_id", "review_kind", "question_id")):
                rows.append(value)
            else:
                for item in value.values():
                    visit(item)

    visit(dataset.get("human_annotation_import"))
    for case in dataset.get("cases", []):
        if isinstance(case, dict):
            visit(case.get("human_annotations"))
    return rows


def _rating_summary(values: list[int]) -> dict[str, Any]:
    return {
        "mean_score": round(statistics.mean(values), 3) if values else None,
        "denominator": len(values),
        "scores": values,
    }


def _strict_human_metrics(
    dataset: dict[str, Any], records: list[dict[str, Any]], manifest: Any, *, k: int
) -> dict[str, Any]:
    phase_only = manifest if hasattr(manifest, "conditions") else validate_manifest_v1(manifest)
    if dataset_digest(dataset) != phase_only.dataset_sha256:
        return {
            "k": k,
            "systems": {},
            "status": "CONFIG_MISMATCH",
            "reason": "DATASET_HASH_MISMATCH",
            "legacy_unverified": False,
            "eligible_primary_formal_run_count": 0,
            "annotation_identity_status_counts": {},
        }
    phase, artifacts, decisions, legacy_count = _phase_records(manifest, records)
    eligible_artifacts = {
        artifact.identity.key: artifact
        for artifact, decision in zip(artifacts, decisions)
        if decision.eligibility == Eligibility.FORMAL
        and decision.identity_status == IdentityStatus.VERIFIED
        and artifact.identity.attempt == 1
    }
    match_report = match_annotations(_imported_annotation_rows(dataset), eligible_artifacts)
    status_counts = Counter(row.status for row in match_report.rows)
    matched = match_report.matched_final_rows
    output: dict[str, Any] = {}
    condition_ids = sorted(condition.condition_id for condition in phase.conditions)
    for condition_id in condition_ids:
        condition_matches = [
            row for row in matched if row.row.identity.condition_id == condition_id
        ]
        eligible_runs = [
            artifact
            for artifact in eligible_artifacts.values()
            if artifact.identity.condition_id == condition_id
        ]
        answered_keys = {
            artifact.identity.key
            for artifact in eligible_runs
            if artifact.outcome == Outcome.ANSWERED
        }
        answer_rows = [
            row
            for row in condition_matches
            if row.row.identity.review_kind == "ANSWER" and row.row.identity.key in answered_keys
        ]
        citation_rows = [
            row for row in condition_matches if row.row.identity.review_kind == "CITATION"
        ]
        retrieval_rows = [
            row for row in condition_matches if row.row.identity.review_kind == "RETRIEVAL"
        ]

        def scores(rows: list[Any], field_name: str) -> list[int]:
            return [
                score
                for row in rows
                if (score := _as_int(row.row.values.get(field_name), minimum=0, maximum=4))
                is not None
            ]

        citation_labels = [
            str(row.row.values.get("claim_support_label") or "")
            .strip()
            .casefold()
            .replace(" ", "_")
            for row in citation_rows
        ]
        evaluable = [label for label in citation_labels if label in EVALUABLE_CITATION_LABELS]
        supported = sum(label == "supported" for label in evaluable)
        unsupported = sum(label in {"unsupported", "contradicted"} for label in evaluable)
        retrieval_scores = [
            score
            for row in retrieval_rows
            if (score := _as_int(row.row.values.get("relevance_0_to_3"), minimum=0, maximum=3))
            is not None
        ]
        formal_outcomes = Counter(artifact.outcome for artifact in eligible_runs)
        answer_keys = {
            row.row.identity.key for row in answer_rows if row.row.identity.item_key == "answer"
        }
        output[condition_id] = {
            "run_count": len(eligible_runs),
            "formal_outcome_counts": dict(formal_outcomes),
            "answer_review_coverage": _metric(len(answer_keys), len(answered_keys)),
            "model_abstention_rate": _model_abstention_rate(formal_outcomes),
            "false_abstention_rate": {
                **_metric(0, 0),
                "status": "PENDING_VERIFIED_ANSWERABILITY",
            },
            "ratings": {
                "answer_relevance": _rating_summary(scores(answer_rows, "answer_relevance_0_to_4")),
                "factual_correctness": _rating_summary(
                    scores(answer_rows, "factual_correctness_0_to_4")
                ),
                "answer_completeness": _rating_summary(scores(answer_rows, "completeness_0_to_4")),
                "evidence_faithfulness": _rating_summary(
                    scores(answer_rows, "evidence_faithfulness_0_to_4")
                ),
            },
            "citation_support_rate": _metric(supported, len(evaluable)),
            "unsupported_or_contradicted_claim_rate": _metric(unsupported, len(evaluable)),
            "citation_review_coverage": {
                "judged_claim_count": len(citation_labels),
                "missing_citation_count": sum(
                    label == "missing_citation" for label in citation_labels
                ),
                "unverifiable_count": sum(label == "unverifiable" for label in citation_labels),
                "evaluable_claim_count": len(evaluable),
            },
            "retrieval": {
                "judged_item_count": len(retrieval_rows),
                "relevance_mean_0_to_3": _rating_summary(retrieval_scores),
                "note": "Full-key annotations only; legacy rank-only review rows are excluded.",
            },
            "annotation_status": "AVAILABLE"
            if answer_rows or retrieval_rows or citation_rows
            else "PENDING_HUMAN_ANNOTATION",
            "unjudged_labels_policy": (
                "Only unique adjudicated rows matching the primary RunKey and required "
                "artifact/answer/evidence digests enter the score."
            ),
        }
    return {
        "k": k,
        "systems": output,
        "annotation_identity_status_counts": dict(status_counts),
        "eligible_primary_formal_run_count": len(eligible_artifacts),
        "legacy_unverified_record_count": legacy_count,
        "legacy_unverified": False,
        "verified_question_answerability_count": 0,
        "verified_gold_evidence_count": 0,
        "warning": (
            "No benchmark-quality conclusion is inferred; failed, missing, stale, duplicate, and "
            "non-adjudicated reviews do not enter denominators."
        ),
    }


def calculate_human_metrics(
    dataset: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    system_aliases: dict[str, str] | None = None,
    k: int = 5,
    manifest: Any | None = None,
) -> dict[str, Any]:
    """Calculate only explicitly annotated metrics; blank labels stay out of denominators."""
    if manifest is not None:
        return _strict_human_metrics(dataset, records, manifest, k=k)
    aliases = {str(key).casefold(): str(value) for key, value in (system_aliases or {}).items()}
    cases = dataset.get("cases", [])
    cases_by_id = {str(case.get("question_id")): case for case in cases if case.get("question_id")}
    results_by_system = _groups(records, aliases)
    output: dict[str, Any] = {}
    system_ids = set(results_by_system)

    for case in cases:
        annotations = case.get("human_annotations") or {}
        for key in ("answer_review", "retrieval_review", "citation_review"):
            system_ids.update(_system_key(row, aliases) for row in annotations.get(key, []))

    for system_id in sorted(system_ids):
        system_records = results_by_system.get(system_id, [])
        answer_rows: list[dict[str, Any]] = []
        retrieval_rows: list[dict[str, Any]] = []
        citation_rows: list[dict[str, Any]] = []
        case_runs: list[dict[str, Any]] = []
        for case in cases:
            question_id = str(case.get("question_id") or "")
            matching_runs = [
                row
                for row in system_records
                if str(row.get("question_id") or row.get("case_id") or "") == question_id
            ]
            case_runs.extend(matching_runs)
            annotations = case.get("human_annotations") or {}
            answer_rows.extend(
                row
                for row in annotations.get("answer_review", [])
                if _system_key(row, aliases) == system_id
            )
            retrieval_rows.extend(
                row
                for row in annotations.get("retrieval_review", [])
                if _system_key(row, aliases) == system_id
            )
            citation_rows.extend(
                row
                for row in annotations.get("citation_review", [])
                if _system_key(row, aliases) == system_id
            )

        ratings = {
            "answer_relevance": _mean_score(answer_rows, "answer_relevance_0_to_4"),
            "factual_correctness": _mean_score(answer_rows, "factual_correctness_0_to_4"),
            "answer_completeness": _mean_score(answer_rows, "completeness_0_to_4"),
            "evidence_faithfulness": _mean_score(answer_rows, "evidence_faithfulness_0_to_4"),
        }
        labels = [
            str(row.get("claim_support_label") or "").strip().casefold().replace(" ", "_")
            for row in citation_rows
        ]
        evaluable_labels = [label for label in labels if label in EVALUABLE_CITATION_LABELS]
        supported = sum(label == "supported" for label in evaluable_labels)
        unsupported = sum(label in {"unsupported", "contradicted"} for label in evaluable_labels)
        missing_citations = sum(label == "missing_citation" for label in labels)
        unverifiable = sum(label == "unverifiable" for label in labels)

        false_abstention_numerator = 0
        false_abstention_denominator = 0
        for case in cases:
            question_review = (case.get("human_annotations") or {}).get("question_review") or {}
            if (
                question_review.get("review_status", "").casefold() not in VERIFIED_EVIDENCE_STATES
                or question_review.get("verified_answerability", "").casefold() != "answerable"
            ):
                continue
            question_id = str(case.get("question_id") or "")
            runs = [
                row
                for row in system_records
                if str(row.get("question_id") or row.get("case_id") or "") == question_id
                and row.get("status") == "completed"
                and row.get("final_outcome") in {"answered", "insufficient_evidence", "abstained"}
            ]
            for run in runs:
                false_abstention_denominator += 1
                false_abstention_numerator += run.get("final_outcome") in {
                    "insufficient_evidence",
                    "abstained",
                }

        abstention_labels = [
            str(row.get("appropriate_abstention") or "").strip().casefold()
            for row in answer_rows
            if str(row.get("appropriate_abstention") or "").strip()
        ]
        appropriate_labels = {"true", "yes", "appropriate", "appropriate_abstention"}
        explicit_false = {"false", "no", "inappropriate", "inappropriate_abstention"}
        abstention_valid = [
            label for label in abstention_labels if label in appropriate_labels | explicit_false
        ]

        required_coverage = {"numerator": 0, "denominator": 0}
        essential_coverage = {"numerator": 0, "denominator": 0}
        for case in cases:
            qid = str(case.get("question_id") or "")
            case_answers = [row for row in answer_rows if str(row.get("question_id") or "") == qid]
            required_result = _fact_coverage(case_answers, case, prefix="required")
            essential_result = _fact_coverage(case_answers, case, prefix="essential")
            for field in ("numerator", "denominator"):
                required_coverage[field] += required_result[field]
                essential_coverage[field] += essential_result[field]

        run_keys = {
            (
                str(row.get("question_id") or row.get("case_id") or ""),
                _review_attempt(row),
            )
            for row in system_records
        }
        reviewed_run_keys = {
            (str(row.get("question_id") or ""), _review_attempt(row)) for row in answer_rows
        } & run_keys

        output[system_id] = {
            "run_count": len(system_records),
            "answer_review_coverage": _metric(len(reviewed_run_keys), len(run_keys)),
            "ratings": ratings,
            "required_fact_coverage": {
                "note": (
                    "Counts only explicitly reviewed fact IDs whose candidate fact "
                    "was human-marked SUPPORTED or approved."
                ),
                **_metric(required_coverage["numerator"], required_coverage["denominator"]),
            },
            "essential_fact_coverage": {
                "note": (
                    "Uses the same explicitly reviewed fact IDs; essential facts must "
                    "be established in the reviewed dataset before scoring."
                ),
                **_metric(essential_coverage["numerator"], essential_coverage["denominator"]),
            },
            "false_abstention_rate": _metric(
                false_abstention_numerator, false_abstention_denominator
            ),
            "appropriate_abstention_rate": _metric(
                sum(label in appropriate_labels for label in abstention_valid),
                len(abstention_valid),
            ),
            "citation_support_rate": _metric(supported, len(evaluable_labels)),
            "unsupported_or_contradicted_claim_rate": _metric(unsupported, len(evaluable_labels)),
            "citation_review_coverage": {
                "judged_claim_count": len(labels),
                "missing_citation_count": missing_citations,
                "unverifiable_count": unverifiable,
                "evaluable_claim_count": len(evaluable_labels),
            },
            "retrieval": _retrieval_metrics(case_runs, retrieval_rows, cases_by_id, k=k),
            "annotation_status": "AVAILABLE"
            if answer_rows or retrieval_rows or citation_rows
            else "PENDING_HUMAN_ANNOTATION",
            "unjudged_labels_policy": (
                "Blank or unjudged answers, facts, evidence, and citations are "
                "excluded from metric denominators."
            ),
        }
    return {
        "k": k,
        "systems": output,
        "verified_question_answerability_count": sum(
            (case.get("human_annotations") or {})
            .get("question_review", {})
            .get("review_status", "")
            .casefold()
            in VERIFIED_EVIDENCE_STATES
            and bool(
                (case.get("human_annotations") or {})
                .get("question_review", {})
                .get("verified_answerability")
            )
            for case in cases
        ),
        "verified_gold_evidence_count": sum(len(_verified_gold_evidence(case)) for case in cases),
        "warning": (
            "Human-dependent values require independent annotations; candidate GPT "
            "answers and source matches do not count as gold labels."
        ),
        "legacy_unverified": True,
    }


def build_metrics_report(
    dataset: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    system_aliases: dict[str, str] | None = None,
    k: int = 5,
    manifest: Any | None = None,
) -> dict[str, Any]:
    return {
        "report_version": 1,
        "legacy_unverified": manifest is None,
        "technical": calculate_technical_metrics(records, manifest=manifest),
        "human_evaluation": calculate_human_metrics(
            dataset, records, system_aliases=system_aliases, k=k, manifest=manifest
        ),
        "interpretation_guardrails": [
            "Answered rate is not academic accuracy.",
            "Structural citation validity is not semantic claim support.",
            "Unjudged retrieval results are not scored as irrelevant.",
            "Missing human labels are not scored as zero.",
        ],
    }


def _private(path: Path) -> None:
    if PRIVATE_ROOT not in path.resolve().parents:
        raise ValueError(
            "metric inputs and output must remain inside the Git-ignored local-private directory"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--system-map", type=Path)
    parser.add_argument("--phase31a-manifest", type=Path)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    try:
        for path in (args.dataset, args.results, args.output):
            _private(path)
        if args.system_map:
            _private(args.system_map)
        if args.phase31a_manifest:
            _private(args.phase31a_manifest)
        if not 1 <= args.k <= 20:
            raise ValueError("K must be between 1 and 20")
        dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
        records = [
            json.loads(line)
            for line in args.results.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        aliases = json.loads(args.system_map.read_text(encoding="utf-8")) if args.system_map else {}
        phase_manifest = (
            json.loads(args.phase31a_manifest.read_text(encoding="utf-8"))
            if args.phase31a_manifest
            else None
        )
        report = build_metrics_report(
            dataset, records, system_aliases=aliases, k=args.k, manifest=phase_manifest
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "attempts": report["technical"]["attempt_count"],
                    "systems": len(report["human_evaluation"]["systems"]),
                    "output": "private",
                },
                ensure_ascii=False,
            )
        )
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=__import__("sys").stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
