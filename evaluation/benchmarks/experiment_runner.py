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


def execute_cases(
    manifest: dict[str, Any],
    cases: list[dict[str, Any]],
    results_path: Path,
    *,
    api_url: str | None = None,
    retry_keys: set[tuple[str, str]] | None = None,
    selected_system_ids: set[str] | None = None,
    allow_heldout: bool = False,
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
    base_url = _local_api_url(api_url or manifest.get("runtime", {}).get("api_base_url", ""))
    timeout = min(float(controls["per_case_deadline_seconds"]), 300.0)
    total_budget = float(
        controls.get("total_budget_seconds", timeout * len(cases) * len(manifest["systems"]))
    )
    existing = _read_jsonl(results_path)
    fingerprint = _canonical_hash(manifest)
    completed_keys = {
        (item.get("case_id"), item.get("system_id"))
        for item in existing
        if item.get("experiment_fingerprint") == fingerprint and item.get("status") == "completed"
    }
    failed_keys = {
        (item.get("case_id"), item.get("system_id"))
        for item in existing
        if item.get("experiment_fingerprint") == fingerprint and item.get("status") != "completed"
    }
    results_path.parent.mkdir(parents=True, exist_ok=True)
    counts = collections.Counter()
    started = time.monotonic()
    attempt_by_key = collections.Counter(
        (item.get("case_id"), item.get("system_id"))
        for item in existing
        if item.get("experiment_fingerprint") == fingerprint
    )
    issued_count = sum(1 for item in existing if item.get("experiment_fingerprint") == fingerprint)
    health_request = urllib.request.Request(f"{base_url}/health", method="GET")
    try:
        with urllib.request.urlopen(health_request, timeout=min(timeout, 5.0)) as health_response:
            if health_response.status != 200:
                raise ManifestError("local FastAPI health preflight did not return HTTP 200")
    except (urllib.error.URLError, TimeoutError, socket.timeout) as error:
        raise ManifestError(
            "local FastAPI health preflight failed; no benchmark requests were sent"
        ) from error
    systems = [
        system
        for system in manifest["systems"]
        if selected_system_ids is None or system["system_id"] in selected_system_ids
    ]
    for case in cases:
        for system in systems:
            key_pair = (case["question_id"], system["system_id"])
            if key_pair in completed_keys and not (retry_keys and key_pair in retry_keys):
                counts["skipped_completed"] += 1
                continue
            if key_pair in failed_keys and not (retry_keys and key_pair in retry_keys):
                counts["preserved_failure"] += 1
                continue
            if time.monotonic() - started >= total_budget:
                counts["not_run_budget_exhausted"] += 1
                continue
            if issued_count >= controls["request_budget"]:
                counts["not_run_request_budget_exhausted"] += 1
                continue
            if system.get("model_profile") != "local_reference":
                record = {"status": "blocked", "error_category": "NON_LOCAL_PROFILE_BLOCKED"}
                record.update({"case_id": case["question_id"], "system_id": system["system_id"]})
            elif system.get("condition", "retrieved_evidence") != "retrieved_evidence":
                record = {
                    "status": "blocked",
                    "error_category": "CONDITION_NOT_SUPPORTED_BY_LIVE_API",
                    "case_id": case["question_id"],
                    "system_id": system["system_id"],
                    "condition": system.get("condition"),
                }
            else:
                endpoint = (
                    "/api/v1/agent/ask" if system["mode"] == "research_agent" else "/api/v1/ask"
                )
                request_payload = (
                    {
                        "question": case["question"],
                        "max_tool_calls": min(5, int(system.get("max_tool_calls", 5))),
                        "debug_trace": True,
                    }
                    if system["mode"] == "research_agent"
                    else {
                        "question": case["question"],
                        "top_k": int(system.get("top_k", 5)),
                        "debug_retrieval": True,
                    }
                )
                request_started = time.monotonic()
                http_status, response, error_kind = _api_call(
                    f"{base_url}{endpoint}", request_payload, timeout
                )
                elapsed_ms = round((time.monotonic() - request_started) * 1000)
                if response is not None and http_status == 200:
                    record = _response_record(
                        response,
                        mode=system["mode"],
                        case=case,
                        system=system,
                        elapsed_ms=elapsed_ms,
                    )
                    record["status"] = "completed"
                else:
                    record = {
                        "status": error_kind or "http_error",
                        "error_category": error_kind or "http_error",
                        "http_status": http_status,
                        "total_latency_ms": elapsed_ms,
                        "question_id": case["question_id"],
                        "question": case["question"],
                        "system_id": system["system_id"],
                        "mode": system["mode"],
                        "condition": system.get("condition", "retrieved_evidence"),
                    }
            record.update(
                {
                    "experiment_id": manifest["experiment_id"],
                    "experiment_fingerprint": fingerprint,
                    "result_key": _result_key(
                        manifest["experiment_id"], case["question_id"], system["system_id"]
                    ),
                    "case_id": case["question_id"],
                    "system_id": system["system_id"],
                    "attempt": attempt_by_key[key_pair] + 1,
                    "dataset_version": manifest["dataset_version"],
                    "dataset_hash": manifest.get("dataset_hash"),
                    "dataset_split": manifest.get("dataset_split"),
                    "git_commit": manifest.get("git_commit"),
                    "working_tree_dirty": manifest.get("working_tree_dirty"),
                    "runtime_build_id": manifest.get("runtime_build_id"),
                    "corpus_fingerprint": manifest.get("corpus_fingerprint"),
                    "provider_config": system.get("provider_config", {}),
                }
            )
            with results_path.open("a", encoding="utf-8", newline="") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            counts[record["status"]] += 1
            attempt_by_key[key_pair] += 1
            issued_count += 1
    return dict(counts)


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
        "warning": (
            "Structural citation validity and answered rate are not academic accuracy "
            "or semantic citation support."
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
