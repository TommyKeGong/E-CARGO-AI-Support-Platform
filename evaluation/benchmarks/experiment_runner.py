"""Plan and execute bounded, resumable local benchmark requests against the API."""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from evaluation.benchmarks.run_contract import (
    Capture,
    Eligibility,
    IdentityStatus,
    ObservedRuntime,
    Outcome,
    artifact_digest,
    classify_outcome,
    compare_runtime,
    copilot_input_digest,
    make_visibility_record,
    parse_observed_runtime,
    validate_manifest_v1,
)

SUPPORTED_MODES = {"literature", "research_agent"}
SUPPORTED_PROFILES = {"local_reference", "online_candidate", "mock"}
SUPPORTED_CONDITIONS = {"closed_book", "retrieved_evidence", "oracle_evidence"}
RESULT_STATUSES = {
    "completed",
    "http_error",
    "timeout",
    "connection_error",
    "invalid_response",
    "blocked",
}


class ManifestError(ValueError):
    pass


def _canonical_hash(value: object) -> str:
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise ManifestError(f"{path}:{number}: invalid JSON") from error
        if not isinstance(value, dict):
            raise ManifestError(f"{path}:{number}: expected a JSON object")
        rows.append(value)
    return rows


def validate_manifest(manifest: dict[str, Any]) -> None:
    required = {
        "experiment_id",
        "experiment_type",
        "dataset_version",
        "corpus_fingerprint",
        "git_commit",
        "systems",
        "controls",
    }
    missing = sorted(required - manifest.keys())
    if missing:
        raise ManifestError(f"missing fields: {', '.join(missing)}")
    if manifest["experiment_type"] not in {"architecture_comparison", "model_comparison"}:
        raise ManifestError("experiment_type must separate architecture and model comparisons")
    if "dataset_split" in manifest and manifest["dataset_split"] not in {
        "pilot",
        "development",
        "held_out",
        "heldout_test",
    }:
        raise ManifestError("dataset_split must be pilot, development, or held-out")
    systems = manifest["systems"]
    if not isinstance(systems, list) or not systems:
        raise ManifestError("systems must be a non-empty array")
    ids: set[str] = set()
    for system in systems:
        if not isinstance(system, dict):
            raise ManifestError("each system must be an object")
        system_id = system.get("system_id")
        if not isinstance(system_id, str) or not system_id.strip() or system_id in ids:
            raise ManifestError("system_id must be present and unique")
        ids.add(system_id)
        if system.get("mode") not in SUPPORTED_MODES:
            raise ManifestError(
                "mode must be literature or research_agent; no E-CARGO mode is separately routed"
            )
        if system.get("model_profile") not in SUPPORTED_PROFILES:
            raise ManifestError("model_profile is not a server-authorized profile name")
        if system.get("condition", "retrieved_evidence") not in SUPPORTED_CONDITIONS:
            raise ManifestError(
                "condition must be closed_book, retrieved_evidence, or oracle_evidence"
            )
        for field in ("retrieval_strategy", "prompt_version"):
            if not isinstance(system.get(field), str) or not system[field].strip():
                raise ManifestError(f"{field} must be a non-empty version identifier")
        budget = system.get("context_budget_characters")
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 1:
            raise ManifestError("context_budget_characters must be a positive integer")
    controls = manifest["controls"]
    if not isinstance(controls, dict):
        raise ManifestError("controls must be an object")
    concurrency = controls.get("max_concurrency", 1)
    deadline = controls.get("per_case_deadline_seconds")
    request_budget = controls.get("request_budget")
    if (
        isinstance(concurrency, bool)
        or not isinstance(concurrency, int)
        or not 1 <= concurrency <= 8
    ):
        raise ManifestError("max_concurrency must be an integer from 1 to 8")
    if (
        not isinstance(deadline, (int, float))
        or isinstance(deadline, bool)
        or not 0 < deadline <= 300
    ):
        raise ManifestError("per_case_deadline_seconds must be greater than 0 and at most 300")
    if (
        isinstance(request_budget, bool)
        or not isinstance(request_budget, int)
        or request_budget < 1
    ):
        raise ManifestError("request_budget must be a positive integer")
    cost_limit = controls.get("max_cost_estimate")
    if cost_limit is not None and (
        not isinstance(cost_limit, (int, float)) or isinstance(cost_limit, bool) or cost_limit < 0
    ):
        raise ManifestError("max_cost_estimate must be non-negative or null")
    for key in ("dataset_version", "experiment_id"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise ManifestError(f"{key} must be a non-empty string")
    if not re.fullmatch(r"[0-9a-fA-F]{64}|pending", str(manifest["corpus_fingerprint"])):
        raise ManifestError("corpus_fingerprint must be a SHA-256 value or pending")


def make_plan(
    manifest: dict[str, Any],
    cases: list[dict[str, Any]],
    prior_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    validate_manifest(manifest)
    if not cases:
        raise ManifestError("dataset contains no cases")
    case_ids = [item.get("question_id", item.get("test_id")) for item in cases]
    if any(not isinstance(item, str) or not item for item in case_ids):
        raise ManifestError("every dataset case needs a stable question_id or test_id")
    if len(case_ids) != len(set(case_ids)):
        raise ManifestError("dataset has duplicate question identifiers")
    fingerprint = _canonical_hash(manifest)
    prior_by_key: dict[str, dict[str, Any]] = {}
    for item in prior_results or []:
        if item.get("experiment_fingerprint") == fingerprint and isinstance(
            item.get("result_key"), str
        ):
            prior_by_key[item["result_key"]] = item
    planned = []
    for case_id in case_ids:
        for system in manifest["systems"]:
            key = _canonical_hash([manifest["experiment_id"], case_id, system["system_id"]])
            prior = prior_by_key.get(key)
            status = (
                "PRESERVE_COMPLETED"
                if prior and prior.get("status") == "completed"
                else "PRESERVE_FAILURE"
                if prior
                else "NOT_RUN"
            )
            planned.append(
                {
                    "result_key": key,
                    "case_id": case_id,
                    "system_id": system["system_id"],
                    "mode": system["mode"],
                    "model_profile": system["model_profile"],
                    "condition": system.get("condition", "retrieved_evidence"),
                    "status": status,
                    "prior_status": prior.get("status") if prior else None,
                }
            )
    return {
        "plan_version": 1,
        "experiment_id": manifest["experiment_id"],
        "experiment_fingerprint": fingerprint,
        "experiment_type": manifest["experiment_type"],
        "dataset_version": manifest["dataset_version"],
        "corpus_fingerprint": manifest["corpus_fingerprint"],
        "execution": "validation_only_no_model_calls",
        "max_concurrency": manifest["controls"].get("max_concurrency", 1),
        "planned_requests": len(planned),
        "items": planned,
    }


def condition_evidence(
    condition: str,
    *,
    retrieved: list[dict[str, Any]],
    oracle: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return evidence for a diagnostic condition without promoting candidate gold."""
    if condition == "closed_book":
        return []
    if condition == "retrieved_evidence":
        return retrieved
    if condition == "oracle_evidence":
        if not oracle or any(
            item.get("human_verification_status")
            not in {"human_verified", "domain_expert_approved"}
            or not isinstance(item.get("verified_supporting_passage"), str)
            or not item.get("verified_supporting_passage", "").strip()
            for item in oracle
        ):
            raise ManifestError("oracle evidence is blocked until every passage is human-verified")
        return oracle
    raise ManifestError("unknown experiment evidence condition")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return _load_jsonl(path) if path.exists() else []


def _result_key(experiment_id: str, case_id: str, system_id: str) -> str:
    return _canonical_hash([experiment_id, case_id, system_id])


def _ensure_private_output(path: Path) -> None:
    repository_root = Path(__file__).resolve().parents[2]
    private_root = (repository_root / "evaluation" / "results" / "local-private").resolve()
    if private_root not in path.resolve().parents:
        raise ManifestError(
            "experiment manifests and raw results must stay inside the "
            "Git-ignored local-private directory"
        )


def _local_api_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ManifestError("real local execution only permits an HTTP loopback API URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ManifestError("API URL must not contain credentials, query, or fragment components")
    return value.rstrip("/")


def _api_call(
    url: str, payload: dict[str, Any], timeout: float
) -> tuple[int | None, dict[str, Any] | None, str | None]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content = response.read(2_000_000)
            parsed = json.loads(content.decode("utf-8"))
            return response.status, parsed if isinstance(parsed, dict) else None, None
    except urllib.error.HTTPError as error:
        # Keep only a short category/status; response bodies can contain provider diagnostics.
        return error.code, None, "http_error"
    except (TimeoutError, socket.timeout):
        return None, None, "timeout"
    except urllib.error.URLError:
        return None, None, "connection_error"
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, None, "invalid_response"


def _selected_cases(
    dataset: dict[str, Any],
    split: str,
    question_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    cases = dataset.get("cases") if isinstance(dataset, dict) else None
    if not isinstance(cases, list):
        raise ManifestError("imported dataset must contain a cases array")
    selected = [
        item
        for item in cases
        if item.get("split") == split
        and (question_ids is None or item.get("question_id") in question_ids)
    ]
    if question_ids and {item.get("question_id") for item in selected} != question_ids:
        raise ManifestError(
            "one or more requested question IDs are missing or outside the selected split"
        )
    return selected


def _response_record(
    response: dict[str, Any],
    *,
    mode: str,
    case: dict[str, Any],
    system: dict[str, Any],
    elapsed_ms: int,
) -> dict[str, Any]:
    evidence = response.get("evidence") if isinstance(response.get("evidence"), list) else []
    debug = (
        response.get("debug_retrieval") if isinstance(response.get("debug_retrieval"), list) else []
    )
    trace = response.get("debug_trace") if isinstance(response.get("debug_trace"), list) else []
    citations = response.get("citations") if isinstance(response.get("citations"), list) else []
    retrieval = response.get("retrieval") if isinstance(response.get("retrieval"), dict) else {}
    usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
    return {
        "question_id": case["question_id"],
        "question": case["question"],
        "detected_intent": response.get("intent"),
        "requested_aspects": case.get("requested_aspects", []),
        "system_id": system["system_id"],
        "mode": mode,
        "condition": system.get("condition", "retrieved_evidence"),
        "retrieved_candidates": debug,
        "candidate_rankings": [
            {
                "rank": item.get("rank"),
                "chunk_id": item.get("chunk_id"),
                "document_id": item.get("document_id"),
                "pdf_page_number": item.get("pdf_page_number"),
                "similarity_score": item.get("similarity_score"),
                "selected": item.get("selected"),
                "selection_reason": item.get("selection_reason"),
            }
            for item in debug
        ],
        "selected_evidence": evidence,
        "final_evidence_supplied": evidence,
        "actual_generated_answer": response.get("answer"),
        "citations": citations,
        "structural_citation_validation": {
            "valid_count": len(citations),
            "invalid_count": response.get("invalid_citation_count", 0),
            "status": response.get("citation_validation_status"),
        },
        "tool_call_sequence": trace,
        "tool_call_count": response.get("tool_call_count", 0),
        "provider_call_count": response.get(
            "provider_call_count", 1 if response.get("provider_latency_ms") else 0
        ),
        "provider": response.get("provider"),
        "model_id": response.get("model_id"),
        "execution_location": response.get("execution_location"),
        "usage": usage,
        "retrieval_metadata": retrieval,
        "stage_timings_ms": response.get("stage_timings_ms", {}),
        "provider_latency_ms": response.get("provider_latency_ms"),
        "total_latency_ms": elapsed_ms,
        "final_outcome": response.get("status"),
        "error_category": response.get("error_category"),
    }


def _request_details(
    mode: str, case: dict[str, Any], system: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    if mode == "research_agent":
        return "/api/v1/agent/ask", {
            "question": case["question"],
            "max_tool_calls": min(5, int(system.get("max_tool_calls", 5))),
            "debug_trace": True,
        }
    return "/api/v1/ask", {
        "question": case["question"],
        "top_k": int(system.get("top_k", 5)),
        "debug_retrieval": True,
    }


def _visibility_json(visibility: Any) -> dict[str, Any]:
    def serialize(rows: Any) -> list[dict[str, Any]] | None:
        if rows is None:
            return None
        return [
            {
                "document_id": item.document_id,
                "chunk_id": item.chunk_id,
                "ordinal": item.ordinal,
                "start": item.start,
                "end": item.end,
                "text_sha256": item.text_sha256,
            }
            for item in rows
        ]

    return {
        "status": visibility.status,
        "model_visible": serialize(visibility.model_visible),
        "model_visible_sha256": visibility.model_visible_sha256,
        "ui_displayed": serialize(visibility.ui_displayed),
        "ui_displayed_sha256": visibility.ui_displayed_sha256,
    }


def _ui_passages(response: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    if response is None or "evidence" not in response:
        return None
    evidence = response.get("evidence")
    if not isinstance(evidence, list):
        return None
    passages: list[dict[str, Any]] = []
    for ordinal, item in enumerate(evidence, start=1):
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            return None
        document_id = item.get("document_id")
        chunk_id = item.get("chunk_id")
        if not isinstance(document_id, str) or not isinstance(chunk_id, str):
            return None
        text = item["text"]
        passages.append(
            {
                "document_id": document_id,
                "chunk_id": chunk_id,
                "ordinal": ordinal,
                "start": 0,
                "end": len(text),
                "text_sha256": _canonical_hash(text),
            }
        )
    return passages


def _witness_observation(value: Any) -> tuple[ObservedRuntime | None, str | None]:
    if not isinstance(value, dict):
        return None, "RUNTIME_WITNESS_UNAVAILABLE"
    if (
        value.get("online_inference_enabled") is not False
        or value.get("evidence_external_transfer_enabled") is not False
    ):
        return None, "EGRESS_LOCK_NOT_CONFIRMED"
    raw_observed = value.get("observed")
    if not isinstance(raw_observed, dict) or raw_observed.get("source") != "LOCAL_RUN_WITNESS":
        return None, "RUNTIME_WITNESS_UNAVAILABLE"
    try:
        observation = parse_observed_runtime(raw_observed)
    except (TypeError, ValueError):
        return None, "RUNTIME_WITNESS_INVALID"
    return observation, None


def _phase_artifact(
    *,
    phase: Any,
    case_id: str,
    condition_id: str,
    attempt: int,
    capture_status: str,
    input_sha256: str | None,
    dataset_sha256: str | None,
    observed: ObservedRuntime,
    outcome: str,
    response: dict[str, Any] | None,
    elapsed_ms: int | None,
    reason: str | None,
    mode: str = "literature",
    case: dict[str, Any] | None = None,
    system: dict[str, Any] | None = None,
) -> dict[str, Any]:
    answer = (
        response.get("answer") if response and isinstance(response.get("answer"), str) else None
    )
    visibility = make_visibility_record(None, _ui_passages(response))
    metric_payload: dict[str, Any] = {
        "status": capture_status.lower(),
        "final_outcome": str(response.get("status")) if response else outcome.lower(),
        "total_latency_ms": elapsed_ms,
        "provider_latency_ms": response.get("provider_latency_ms") if response else None,
        "tool_call_count": response.get("tool_call_count", 0) if response else 0,
        "provider_call_count": response.get(
            "provider_call_count", 1 if response.get("provider_latency_ms") else 0
        )
        if response
        else 0,
        "usage": response.get("usage", {}) if response else {},
        "structural_citation_validation": {
            "valid_count": len(response.get("citations", []))
            if response and isinstance(response.get("citations"), list)
            else 0,
            "invalid_count": response.get("invalid_citation_count", 0) if response else 0,
            "status": response.get("citation_validation_status") if response else None,
        },
        "error_category": response.get("error_category") if response else reason,
        "legacy_record": _response_record(
            response,
            mode=mode,
            case=case or {"question_id": case_id, "question": "", "requested_aspects": []},
            system=system or {"system_id": condition_id},
            elapsed_ms=elapsed_ms or 0,
        )
        if response
        else None,
    }
    record: dict[str, Any] = {
        "schema_version": 1,
        "identity": {
            "run_id": phase.run_id,
            "case_id": case_id,
            "condition_id": condition_id,
            "attempt": attempt,
        },
        "capture_status": capture_status,
        "input_sha256": input_sha256,
        "dataset_sha256": dataset_sha256,
        "observed": {
            "source": observed.source,
            "kind": observed.kind,
            "provider": observed.provider,
            "model_id": observed.model_id,
            "execution_location": observed.execution_location,
            "runtime_build_id": observed.runtime_build_id,
            "corpus_fingerprint": observed.corpus_fingerprint,
            "prompt_sha256": observed.prompt_sha256,
            "schema_sha256": observed.schema_sha256,
            "controls_sha256": observed.controls_sha256,
        },
        "outcome": outcome,
        "answer_sha256": _canonical_hash(answer) if answer is not None else None,
        "evidence": _visibility_json(visibility),
        "identity_status": IdentityStatus.UNVERIFIED,
        "eligibility": Eligibility.NONE,
        "reasons": [reason] if reason else ["SCORER_RECALCULATES_IDENTITY"],
        "actual_generated_answer": answer,
        "metrics": metric_payload,
    }
    record["artifact_sha256"] = artifact_digest(record)
    return record


def _write_phase_record(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8", newline="") as stream:
        stream.write(
            json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        )


def _blocked_observation() -> ObservedRuntime:
    return ObservedRuntime(source="NONE")


def _run_phase31a(
    manifest: dict[str, Any],
    cases: list[dict[str, Any]],
    results_path: Path,
    *,
    api_url: str | None,
    selected_system_ids: set[str] | None,
    observed_dataset_sha256: str | None,
    observe_runtime: Any,
    requester: Any,
    retry_keys: set[tuple[str, str]] | None,
) -> dict[str, int]:
    phase_raw = manifest.get("phase31a")
    try:
        phase = validate_manifest_v1(phase_raw)
    except (TypeError, ValueError) as error:
        return _record_phase_block(
            manifest,
            None,
            cases,
            results_path,
            f"INVALID_PHASE31A_MANIFEST:{getattr(error, 'code', 'INVALID')}",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    if phase.lane != "COPILOT":
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "WRONG_PHASE31A_LANE",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    system_map = {item.get("system_id"): item for item in manifest["systems"]}
    if set(system_map) != {item.condition_id for item in phase.conditions}:
        return _record_phase_block(
            manifest,
            None,
            cases,
            results_path,
            "CONDITION_SYSTEM_SET_MISMATCH",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    selected_system_map = {
        key: value
        for key, value in system_map.items()
        if selected_system_ids is None or key in selected_system_ids
    }
    if selected_system_ids is not None and set(selected_system_ids) - set(system_map):
        return _record_phase_block(
            manifest,
            None,
            cases,
            results_path,
            "UNKNOWN_SELECTED_SYSTEM",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    if any(
        system.get("model_profile") != "local_reference" for system in selected_system_map.values()
    ):
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "NON_LOCAL_PROFILE_BLOCKED",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    if any(
        system.get("condition", "retrieved_evidence") != "retrieved_evidence"
        for system in selected_system_map.values()
    ):
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "CONDITION_NOT_SUPPORTED_BY_LIVE_API",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    if not isinstance(observed_dataset_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", observed_dataset_sha256
    ):
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "DATASET_HASH_UNAVAILABLE",
            None,
            selected_system_ids=selected_system_ids,
        )
    case_map = {str(case.get("question_id")): case for case in cases}
    plan_map = {(item.case_id, item.condition_id): item for item in phase.cases}
    selected_plan_map = {
        pair: plan
        for pair, plan in plan_map.items()
        if selected_system_ids is None or pair[1] in selected_system_ids
    }
    input_by_pair: dict[tuple[str, str], tuple[str, str, dict[str, Any]]] = {}
    observed_inputs: dict[tuple[str, str], str] = {}
    for case_id, case in case_map.items():
        for condition_id, system in selected_system_map.items():
            endpoint, payload = _request_details(system["mode"], case, system)
            digest = copilot_input_digest(endpoint, payload)
            observed_inputs[(case_id, condition_id)] = digest
            pair = (case_id, condition_id)
            plan = selected_plan_map.get(pair)
            if plan is None:
                return _record_phase_block(
                    manifest,
                    phase,
                    cases,
                    results_path,
                    "UNPLANNED_CASE_CONDITION",
                    observed_dataset_sha256,
                    observed_inputs=observed_inputs,
                    selected_system_ids=selected_system_ids,
                )
            input_by_pair[(case_id, condition_id)] = (endpoint, digest, payload)
    if observed_dataset_sha256 != phase.dataset_sha256:
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "DATASET_HASH_MISMATCH",
            observed_dataset_sha256,
            observed_inputs=observed_inputs,
            selected_system_ids=selected_system_ids,
        )
    if any(
        plan_map[pair].input_sha256 != digest
        for pair, digest in observed_inputs.items()
        if pair in plan_map
    ):
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "INPUT_HASH_MISMATCH",
            observed_dataset_sha256,
            observed_inputs=observed_inputs,
            selected_system_ids=selected_system_ids,
        )
    if set(selected_plan_map) != set(input_by_pair):
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "PLANNED_CASE_MATRIX_MISMATCH",
            observed_dataset_sha256,
            observed_inputs=observed_inputs,
            selected_system_ids=selected_system_ids,
        )
    if observe_runtime is None:
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "RUNTIME_METADATA_MISSING",
            observed_dataset_sha256,
            observed_inputs=observed_inputs,
            selected_system_ids=selected_system_ids,
        )
    observations: dict[str, ObservedRuntime] = {}
    for condition in phase.conditions:
        if condition.condition_id not in selected_system_map:
            continue
        try:
            raw_witness = observe_runtime(system_map[condition.condition_id])
        except Exception:
            raw_witness = None
        observation, reason = _witness_observation(raw_witness)
        if observation is None:
            return _record_phase_block(
                manifest,
                phase,
                cases,
                results_path,
                reason or "RUNTIME_WITNESS_UNAVAILABLE",
                observed_dataset_sha256,
                observed_inputs=observed_inputs,
                selected_system_ids=selected_system_ids,
            )
        observations[condition.condition_id] = observation
        status, reasons = compare_runtime(condition, observation, formal=phase.intent == "FORMAL")
        if status != IdentityStatus.VERIFIED:
            return _record_phase_block(
                manifest,
                phase,
                cases,
                results_path,
                reasons[0] if reasons else "RUNTIME_METADATA_MISMATCH",
                observed_dataset_sha256,
                observations=observations,
                observed_inputs=observed_inputs,
                selected_system_ids=selected_system_ids,
            )
    if requester is None:
        return _record_phase_block(
            manifest,
            phase,
            cases,
            results_path,
            "TRANSPORT_DISABLED_IN_THIS_RUN",
            observed_dataset_sha256,
            observations=observations,
            observed_inputs=observed_inputs,
            selected_system_ids=selected_system_ids,
        )
    base_url = _local_api_url(api_url or manifest.get("runtime", {}).get("api_base_url", ""))
    timeout = min(float(manifest["controls"]["per_case_deadline_seconds"]), 300.0)
    existing: list[dict[str, Any]] = []
    if results_path.exists():
        existing = _read_jsonl(results_path)
    attempt_counts = collections.Counter(
        (item["identity"].get("case_id"), item["identity"].get("condition_id"))
        for item in existing
        if isinstance(item.get("identity"), dict) and item["identity"].get("run_id") == phase.run_id
    )
    completed_keys = {
        (item.get("identity", {}).get("case_id"), item.get("identity", {}).get("condition_id"))
        for item in existing
        if isinstance(item.get("identity"), dict)
        and item["identity"].get("run_id") == phase.run_id
        and item.get("capture_status") == Capture.COMPLETED
    }
    failed_keys = {
        (item.get("identity", {}).get("case_id"), item.get("identity", {}).get("condition_id"))
        for item in existing
        if isinstance(item.get("identity"), dict)
        and item["identity"].get("run_id") == phase.run_id
        and item.get("capture_status") != Capture.COMPLETED
    }
    counts = collections.Counter()
    results_path.parent.mkdir(parents=True, exist_ok=True)
    run_started = time.monotonic()
    total_budget = float(
        manifest["controls"].get(
            "total_budget_seconds", timeout * len(cases) * len(selected_system_map)
        )
    )
    issued_count = sum(
        1
        for item in existing
        if isinstance(item.get("identity"), dict) and item["identity"].get("run_id") == phase.run_id
    )
    for case in cases:
        case_id = str(case["question_id"])
        for condition_id, system in selected_system_map.items():
            key_pair = (case_id, condition_id)
            if key_pair in completed_keys and not (retry_keys and key_pair in retry_keys):
                counts["skipped_completed"] += 1
                continue
            if key_pair in failed_keys and not (retry_keys and key_pair in retry_keys):
                counts["preserved_failure"] += 1
                continue
            endpoint, input_sha, payload = input_by_pair[(case_id, condition_id)]
            over_time = time.monotonic() - run_started >= total_budget
            over_request_budget = issued_count >= manifest["controls"]["request_budget"]
            if over_time or over_request_budget:
                reason = "TOTAL_BUDGET_EXHAUSTED" if over_time else "REQUEST_BUDGET_EXHAUSTED"
                record = _phase_artifact(
                    phase=phase,
                    case_id=case_id,
                    condition_id=condition_id,
                    attempt=attempt_counts[(case_id, condition_id)] + 1,
                    capture_status=Capture.NOT_RUN,
                    input_sha256=input_sha,
                    dataset_sha256=observed_dataset_sha256,
                    observed=observations[condition_id],
                    outcome=Outcome.NOT_APPLICABLE,
                    response=None,
                    elapsed_ms=None,
                    reason=reason,
                    mode=system["mode"],
                    case=case,
                    system=system,
                )
                _write_phase_record(results_path, record)
                counts["not_run_budget_exhausted"] += 1
                attempt_counts[(case_id, condition_id)] += 1
                continue
            started = time.monotonic()
            try:
                http_status, response, error_kind = requester(
                    f"{base_url}{endpoint}", payload, timeout
                )
            except Exception:
                http_status, response, error_kind = None, None, "requester_error"
            elapsed = round((time.monotonic() - started) * 1000)
            success = http_status == 200 and isinstance(response, dict)
            capture_status = Capture.COMPLETED if success else Capture.FAILED
            observed = observations[condition_id]
            if success:
                observed = ObservedRuntime(
                    source="LOCAL_RUN_WITNESS",
                    kind="MODEL"
                    if response.get("provider")
                    and response.get("model_id")
                    and response.get("execution_location") == "local"
                    else None,
                    provider=response.get("provider"),
                    model_id=response.get("model_id"),
                    execution_location=response.get("execution_location"),
                    runtime_build_id=observed.runtime_build_id,
                    corpus_fingerprint=observed.corpus_fingerprint,
                    prompt_sha256=observed.prompt_sha256,
                    schema_sha256=observed.schema_sha256,
                    controls_sha256=observed.controls_sha256,
                )
            outcome = classify_outcome(response or {}, capture=capture_status, observed_stage=None)
            record = _phase_artifact(
                phase=phase,
                case_id=case_id,
                condition_id=condition_id,
                attempt=attempt_counts[(case_id, condition_id)] + 1,
                capture_status=capture_status,
                input_sha256=input_sha,
                dataset_sha256=observed_dataset_sha256,
                observed=observed,
                outcome=outcome,
                response=response,
                elapsed_ms=elapsed,
                reason=None if success else (error_kind or f"HTTP_{http_status}"),
                mode=system["mode"],
                case=case,
                system=system,
            )
            _write_phase_record(results_path, record)
            counts[str(capture_status).lower()] += 1
            attempt_counts[(case_id, condition_id)] += 1
            issued_count += 1
    return dict(counts)


def _record_phase_block(
    manifest: dict[str, Any],
    phase: Any,
    cases: list[dict[str, Any]],
    results_path: Path,
    reason: str,
    dataset_sha256: str | None,
    *,
    observations: dict[str, ObservedRuntime] | None = None,
    observed_inputs: dict[tuple[str, str], str] | None = None,
    selected_system_ids: set[str] | None = None,
) -> dict[str, int]:
    results_path.parent.mkdir(parents=True, exist_ok=True)
    counts = collections.Counter()
    system_map = {
        item.get("system_id"): item
        for item in manifest.get("systems", [])
        if isinstance(item, dict)
    }
    run_id = (
        phase.run_id if phase is not None else str(manifest.get("experiment_id", "legacy"))[:80]
    )
    if phase is not None:
        phase_case_ids = {
            (item.case_id, item.condition_id): item.input_sha256 for item in phase.cases
        }
        condition_ids = [
            item.condition_id
            for item in phase.conditions
            if selected_system_ids is None or item.condition_id in selected_system_ids
        ]
    else:
        phase_case_ids = {}
        condition_ids = [
            key for key in system_map if selected_system_ids is None or key in selected_system_ids
        ]
    existing: list[dict[str, Any]] = []
    if phase is not None and results_path.exists():
        existing = _read_jsonl(results_path)
    attempt_counts = collections.Counter(
        (item.get("identity", {}).get("case_id"), item.get("identity", {}).get("condition_id"))
        for item in existing
        if isinstance(item.get("identity"), dict)
        and item.get("identity", {}).get("run_id") == run_id
    )
    for case in cases:
        case_id = str(case.get("question_id", case.get("test_id", "unplanned")))
        for condition_id in condition_ids:
            pair = (case_id, condition_id)
            plan_input = phase_case_ids.get(pair)
            if phase is not None and plan_input is None:
                continue
            observation = (observations or {}).get(condition_id, _blocked_observation())
            if phase is None:
                # Historical rows remain recognizable, but have no comparable identity.
                record = {
                    "status": "blocked",
                    "error_category": "PHASE31A_IDENTITY_REQUIRED",
                    "phase31a_capture_status": Capture.BLOCKED,
                    "identity_status": IdentityStatus.UNVERIFIED,
                    "eligibility": Eligibility.NONE,
                    "case_id": case_id,
                    "system_id": condition_id,
                    "reason": "STRICT_RUN_CONTRACT_REQUIRED",
                }
            else:
                record = _phase_artifact(
                    phase=phase,
                    case_id=case_id,
                    condition_id=condition_id,
                    attempt=1,
                    capture_status=Capture.BLOCKED,
                    input_sha256=(observed_inputs or {}).get(pair),
                    dataset_sha256=dataset_sha256,
                    observed=observation,
                    outcome=Outcome.NOT_APPLICABLE,
                    response=None,
                    elapsed_ms=None,
                    reason=reason,
                    mode=system_map[condition_id]["mode"],
                    case=case,
                    system=system_map[condition_id],
                )
                record["identity"]["attempt"] = attempt_counts[pair] + 1
                record["artifact_sha256"] = artifact_digest(record)
            _write_phase_record(results_path, record)
            counts["blocked"] += 1
            if phase is not None:
                attempt_counts[pair] += 1
    return dict(counts)


def execute_cases(
    manifest: dict[str, Any],
    cases: list[dict[str, Any]],
    results_path: Path,
    *,
    api_url: str | None = None,
    retry_keys: set[tuple[str, str]] | None = None,
    selected_system_ids: set[str] | None = None,
    allow_heldout: bool = False,
    observe_runtime: Any = None,
    observed_dataset_sha256: str | None = None,
    requester: Any = None,
) -> dict[str, int]:
    """Execute local retrieved-evidence cases and append every attempt to JSONL."""
    validate_manifest(manifest)
    _ensure_private_output(results_path)
    if manifest.get("dataset_split") in {"held_out", "heldout_test"} and not allow_heldout:
        raise ManifestError(
            "held-out execution is disabled; do not use held-out cases for development"
        )
    controls = manifest["controls"]
    if controls.get("max_concurrency") != 1:
        raise ManifestError("local pilot execution is serial only; max_concurrency must be 1")
    if controls.get("request_budget", 0) < len(cases) * len(manifest["systems"]):
        raise ManifestError("request budget is smaller than the selected case/system matrix")
    if "phase31a" not in manifest:
        return _record_phase_block(
            manifest,
            None,
            cases,
            results_path,
            "PHASE31A_IDENTITY_REQUIRED",
            observed_dataset_sha256,
            selected_system_ids=selected_system_ids,
        )
    return _run_phase31a(
        manifest,
        cases,
        results_path,
        api_url=api_url,
        observed_dataset_sha256=observed_dataset_sha256,
        observe_runtime=observe_runtime,
        requester=requester,
        retry_keys=retry_keys,
        selected_system_ids=selected_system_ids,
    )

def summarize_results(records: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [item for item in records if item.get("status") == "completed"]
    outcomes = collections.Counter(item.get("final_outcome", "NOT_REPORTED") for item in completed)
    latencies = [
        item.get("total_latency_ms")
        for item in completed
        if isinstance(item.get("total_latency_ms"), int)
    ]
    valid = sum(
        int((item.get("structural_citation_validation") or {}).get("valid_count", 0))
        for item in completed
    )
    invalid = sum(
        int((item.get("structural_citation_validation") or {}).get("invalid_count", 0))
        for item in completed
    )
    return {
        "attempt_records": len(records),
        "completed_http_responses": len(completed),
        "technical_failures": dict(
            collections.Counter(
                item.get("status") for item in records if item.get("status") != "completed"
            )
        ),
        "application_outcomes": dict(outcomes),
        "answered_rate": {
            "numerator": outcomes.get("answered", 0),
            "denominator": len(completed),
            "value": outcomes.get("answered", 0) / len(completed) if completed else None,
        },
        "structural_citations": {"valid": valid, "invalid": invalid},
        "latency_ms": {
            "count": len(latencies),
            "mean": round(sum(latencies) / len(latencies), 1) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
        "token_usage": {
            "input_tokens": sum(
                (item.get("usage") or {}).get("input_tokens") or 0 for item in completed
            ),
            "output_tokens": sum(
                (item.get("usage") or {}).get("output_tokens") or 0 for item in completed
            ),
            "reported_case_count": sum(
                (item.get("usage") or {}).get("source") == "provider_reported" for item in completed
            ),
        },
        "estimated_provider_cost": {
            "value": None,
            "status": "NOT_APPLICABLE_LOCAL_MODEL_NO_PROVIDER_RATE",
        },
        "academic_metrics": "PENDING_HUMAN_ANNOTATION",
        "legacy_unverified": True,
        "warning": (
            "This historical summary is not revalidated against a Phase 3.1A manifest. "
            "Structural citation validity and answered rate are not academic accuracy or "
            "semantic citation support."
        ),
    }


def _load_manifest_dataset(
    manifest_path: Path, dataset_path: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(dataset, dict):
        raise ManifestError("manifest and imported dataset must be JSON objects")
    validate_manifest(manifest)
    return manifest, dataset


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "plan", "execute", "resume", "retry", "export", "summarize"):
        sub = subparsers.add_parser(command)
        sub.add_argument("--manifest", type=Path, required=command not in {"export", "summarize"})
        sub.add_argument("--dataset", type=Path, required=command not in {"export", "summarize"})
        sub.add_argument(
            "--results",
            type=Path,
            required=command in {"execute", "resume", "retry", "export", "summarize"},
        )
        if command == "plan":
            sub.add_argument("--prior-results", type=Path)
            sub.add_argument("--output", type=Path, required=True)
        if command in {"execute", "resume", "retry"}:
            sub.add_argument("--api-url")
            sub.add_argument("--question-id", action="append")
            sub.add_argument("--allow-heldout", action="store_true")
        if command == "retry":
            sub.add_argument("--system-id", required=True)
        if command == "export":
            sub.add_argument("--output", type=Path, required=True)
        if command == "summarize":
            sub.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        if args.command == "summarize":
            summary = summarize_results(_read_jsonl(args.results))
            rendered = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
            if args.output:
                _ensure_private_output(args.output)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(rendered, encoding="utf-8")
            else:
                print(rendered, end="")
            return 0
        if args.command == "export":
            _ensure_private_output(args.output)
            rows = _read_jsonl(args.results)
            fields = [
                "question_id",
                "question",
                "system_id",
                "mode",
                "condition",
                "attempt",
                "status",
                "final_outcome",
                "actual_generated_answer",
                "selected_evidence",
                "citations",
                "provider",
                "model_id",
                "execution_location",
                "usage",
                "total_latency_ms",
                "error_category",
                "git_commit",
                "runtime_build_id",
                "corpus_fingerprint",
            ]
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow(
                        {
                            **row,
                            "selected_evidence": json.dumps(
                                row.get("selected_evidence", []), ensure_ascii=False
                            ),
                            "citations": json.dumps(row.get("citations", []), ensure_ascii=False),
                            "usage": json.dumps(row.get("usage", {}), ensure_ascii=False),
                        }
                    )
            print(f"exported {len(rows)} private attempt records")
            return 0

        manifest, dataset = _load_manifest_dataset(args.manifest, args.dataset)
        if args.command == "validate":
            split = manifest.get("dataset_split", "pilot")
            cases = _selected_cases(dataset, split)
            print(
                f"manifest valid; {len(cases)} cases selected from split {split}; "
                "no model requests sent"
            )
            return 0
        if args.command == "plan":
            _ensure_private_output(args.output)
            split = manifest.get("dataset_split", "pilot")
            cases = _selected_cases(dataset, split)
            previous = _read_jsonl(args.prior_results) if args.prior_results else []
            plan = make_plan(manifest, cases, previous)
            plan["dataset_split"] = split
            plan["dataset_hash"] = manifest.get("dataset_hash")
            plan["runtime_build_id"] = manifest.get("runtime_build_id")
            plan["working_tree_dirty"] = manifest.get("working_tree_dirty")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(f"validated {plan['planned_requests']} planned requests; no model requests sent")
            return 0

        _ensure_private_output(args.results)
        split = manifest.get("dataset_split", "pilot")
        selected_ids = set(args.question_id or []) or None
        cases = _selected_cases(dataset, split, selected_ids)
        retry_keys = None
        if args.command == "retry":
            ids = selected_ids or set()
            if len(ids) != 1:
                raise ManifestError("retry requires exactly one --question-id and one --system-id")
            case_id = next(iter(ids))
            key_pair = (case_id, args.system_id)
            existing = [
                item
                for item in _read_jsonl(args.results)
                if item.get("experiment_fingerprint") == _canonical_hash(manifest)
            ]
            matching = [
                item
                for item in existing
                if (item.get("case_id"), item.get("system_id")) == key_pair
            ]
            if not matching or matching[-1].get("status") == "completed":
                raise ManifestError(
                    "explicit retry is allowed only for a previously failed selected case"
                )
            retry_keys = {key_pair}
            if not any(item["system_id"] == args.system_id for item in manifest["systems"]):
                raise ManifestError("retry system_id does not exist in the manifest")
        counts = execute_cases(
            manifest,
            cases,
            args.results,
            api_url=args.api_url,
            retry_keys=retry_keys,
            selected_system_ids={args.system_id} if args.command == "retry" else None,
            allow_heldout=args.allow_heldout,
        )
        print(json.dumps(counts, sort_keys=True))
        return 0
    except (ManifestError, OSError, json.JSONDecodeError, KeyError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
