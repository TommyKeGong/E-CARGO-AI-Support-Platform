from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation.benchmarks.cost_estimator import estimate_cost
from evaluation.benchmarks.experiment_runner import (
    ManifestError,
    _request_details,
    condition_evidence,
    execute_cases,
    make_plan,
)
from evaluation.benchmarks.local_condition_runner import prepare_condition_input
from evaluation.benchmarks.run_contract import (
    Eligibility,
    IdentityStatus,
    copilot_input_digest,
    dataset_digest,
    parse_result_artifact,
    sha,
    validate_manifest_v1,
    validate_result_identity,
)


def manifest() -> dict:
    return {
        "experiment_id": "fixture-exp",
        "experiment_type": "model_comparison",
        "dataset_version": "fixture-1",
        "corpus_fingerprint": "pending",
        "git_commit": "pending",
        "systems": [
            {
                "system_id": "system-a",
                "mode": "literature",
                "model_profile": "local_reference",
                "retrieval_strategy": "dense-v1",
                "prompt_version": "prompt-a",
                "context_budget_characters": 4000,
            }
        ],
        "controls": {
            "max_concurrency": 1,
            "per_case_deadline_seconds": 30,
            "request_budget": 10,
            "max_cost_estimate": None,
            "currency": "USD",
        },
    }


class ExperimentToolsTests(unittest.TestCase):
    def _phase31a_setup(self, case: dict) -> tuple[dict, str]:
        value = manifest()
        value["dataset_split"] = "pilot"
        value["runtime"] = {"api_base_url": "http://127.0.0.1:11434"}
        value["controls"]["total_budget_seconds"] = 10
        run_id = "25a8b29e-449b-4516-90cc-12dccba405fe"
        endpoint, payload = _request_details("literature", case, value["systems"][0])
        dataset_sha = dataset_digest({"cases": [case]})
        value["phase31a"] = {
            "schema_version": 1,
            "lane": "COPILOT",
            "run_id": run_id,
            "intent": "FORMAL",
            "git_commit": "7ed46b81f33b0b0fe85f1e44ced72b4bed57bb31",
            "dataset_sha256": dataset_sha,
            "conditions": [
                {
                    "condition_id": "system-a",
                    "kind": "MODEL",
                    "provider": "ollama",
                    "model_id": "fixture-model",
                    "execution_location": "local",
                    "runtime_build_id": "unit-build-a",
                    "corpus_fingerprint": sha("unit-corpus"),
                    "prompt_sha256": sha("unit-prompt"),
                    "schema_sha256": sha({"answer": "str"}),
                    "controls_sha256": sha({"top_k": 5, "deadline_seconds": 30}),
                }
            ],
            "cases": [
                {
                    "case_id": case["question_id"],
                    "condition_id": "system-a",
                    "input_sha256": copilot_input_digest(endpoint, payload),
                }
            ],
        }
        return value, dataset_sha

    @staticmethod
    def _witness() -> dict:
        return {
            "online_inference_enabled": False,
            "evidence_external_transfer_enabled": False,
            "observed": {
                "source": "LOCAL_RUN_WITNESS",
                "kind": "MODEL",
                "provider": "ollama",
                "model_id": "fixture-model",
                "execution_location": "local",
                "runtime_build_id": "unit-build-a",
                "corpus_fingerprint": sha("unit-corpus"),
                "prompt_sha256": sha("unit-prompt"),
                "schema_sha256": sha({"answer": "str"}),
                "controls_sha256": sha({"top_k": 5, "deadline_seconds": 30}),
            },
        }

    def test_plan_defaults_to_not_run_and_never_calls_models(self) -> None:
        result = make_plan(manifest(), [{"question_id": "case-1"}])
        self.assertEqual(result["execution"], "validation_only_no_model_calls")
        self.assertEqual(result["items"][0]["status"], "NOT_RUN")

    def test_plan_resumes_completed_and_preserves_failed_results(self) -> None:
        first = make_plan(manifest(), [{"question_id": "case-1"}])
        result_key = first["items"][0]["result_key"]
        resumed = make_plan(
            manifest(),
            [{"question_id": "case-1"}],
            [
                {
                    "experiment_fingerprint": first["experiment_fingerprint"],
                    "result_key": result_key,
                    "status": "completed",
                }
            ],
        )
        self.assertEqual(resumed["items"][0]["status"], "PRESERVE_COMPLETED")
        failed = make_plan(
            manifest(),
            [{"question_id": "case-1"}],
            [
                {
                    "experiment_fingerprint": first["experiment_fingerprint"],
                    "result_key": result_key,
                    "status": "provider_timeout",
                }
            ],
        )
        self.assertEqual(failed["items"][0]["status"], "PRESERVE_FAILURE")

    def test_plan_rejects_unimplemented_ecargo_mode(self) -> None:
        value = manifest()
        value["systems"][0]["mode"] = "ecargo"
        with self.assertRaisesRegex(ManifestError, "no E-CARGO mode"):
            make_plan(value, [{"question_id": "case-1"}])

    def test_cost_requires_reported_usage_and_configured_rate(self) -> None:
        pricing = {
            "version": "fixture-price-v1",
            "effective_date": "2026-12-14",
            "currency": "USD",
            "rates": [
                {
                    "provider": "fixture",
                    "model_id": "fixture-model",
                    "input_per_million": 2,
                    "cached_input_per_million": 1,
                    "output_per_million": 4,
                }
            ],
        }
        unavailable = estimate_cost(
            pricing,
            provider="fixture",
            model_id="fixture-model",
            usage={"source": "unavailable"},
        )
        self.assertIsNone(unavailable["estimated_cost"])
        estimate = estimate_cost(
            pricing,
            provider="fixture",
            model_id="fixture-model",
            usage={
                "source": "provider_reported",
                "input_tokens": 100,
                "cached_input_tokens": 20,
                "output_tokens": 10,
            },
        )
        self.assertEqual(estimate["status"], "estimated_not_invoice")
        self.assertEqual(estimate["estimated_cost"], "0.00022")

    def test_condition_contract_does_not_promote_candidate_oracle_evidence(self) -> None:
        self.assertEqual(condition_evidence("closed_book", retrieved=[{"id": "R"}], oracle=[]), [])
        retrieved = [{"chunk_id": "CHUNK-R"}]
        self.assertEqual(
            condition_evidence("retrieved_evidence", retrieved=retrieved, oracle=[]), retrieved
        )
        with self.assertRaisesRegex(ManifestError, "human-verified"):
            condition_evidence(
                "oracle_evidence",
                retrieved=[],
                oracle=[
                    {
                        "human_verification_status": "candidate",
                        "verified_supporting_passage": "text",
                    }
                ],
            )
        verified = [
            {
                "human_verification_status": "human_verified",
                "verified_supporting_passage": "verified text",
            }
        ]
        self.assertEqual(
            condition_evidence("oracle_evidence", retrieved=[], oracle=verified), verified
        )

    def test_condition_input_excludes_reference_answers_and_requires_verified_oracle(self) -> None:
        dataset = {
            "dataset_version": "fixture-v1",
            "cases": [
                {
                    "question_id": "SYN-PILOT",
                    "question": "Synthetic question",
                    "split": "pilot",
                    "reference_answer": "Never send this candidate answer",
                }
            ],
        }
        closed = prepare_condition_input(dataset, condition="closed_book", split="pilot")
        self.assertNotIn("reference_answer", closed["cases"][0])
        with self.assertRaisesRegex(ValueError, "no human-verified oracle evidence"):
            prepare_condition_input(dataset, condition="oracle_evidence", split="pilot")
        dataset["cases"][0]["human_annotations"] = {
            "evidence": [
                {
                    "evidence_id": "E1",
                    "document_id": "DOC1",
                    "chunk_id": "CHUNK1",
                    "pdf_page_number": 1,
                    "verified_supporting_passage": "Verified passage",
                    "human_verification_status": "human_verified",
                }
            ]
        }
        oracle = prepare_condition_input(dataset, condition="oracle_evidence", split="pilot")
        self.assertEqual(
            oracle["cases"][0]["evidence"][0]["human_verification_status"], "human_verified"
        )
        self.assertNotIn("reference_answer", oracle["cases"][0])
        with self.assertRaisesRegex(ValueError, "held-out"):
            prepare_condition_input(dataset, condition="closed_book", split="held_out")

    def test_dataset_digest_verified_before_dispatch(self) -> None:
        case = {
            "question_id": "ECARGO-QTEST",
            "question": "Synthetic question",
            "split": "pilot",
            "reference_answer": "private candidate answer",
        }
        value, _ = self._phase31a_setup(case)
        changed = {**case, "question": "Which role?"}
        actual_digest = dataset_digest({"cases": [changed]})
        requests: list[dict] = []
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            result_path = Path(directory) / "attempts.jsonl"
            with patch(
                "evaluation.benchmarks.experiment_runner.urllib.request.urlopen",
                side_effect=AssertionError("real network access is forbidden"),
            ):
                counts = execute_cases(
                    value,
                    [changed],
                    result_path,
                    observed_dataset_sha256=actual_digest,
                    observe_runtime=self._witness,
                    requester=lambda *args: requests.append(args),
                )
            self.assertEqual(counts.get("blocked"), 1)
            self.assertEqual(requests, [])
            artifact = parse_result_artifact(
                json.loads(result_path.read_text(encoding="utf-8").splitlines()[0])
            )
            manifest_v1 = validate_manifest_v1(value["phase31a"])
            decision = validate_result_identity(manifest_v1, artifact)
            self.assertEqual(decision.identity_status, IdentityStatus.CONFIG_MISMATCH)
            self.assertIn("DATASET_HASH_MISMATCH", decision.reasons)
            self.assertEqual(
                artifact.input_sha256,
                copilot_input_digest(
                    "/api/v1/ask", {"question": "Which role?", "top_k": 5, "debug_retrieval": True}
                ),
            )

    def test_missing_runtime_witness_fails_closed(self) -> None:
        case = {"question_id": "ECARGO-QTEST", "question": "Synthetic question", "split": "pilot"}
        value, dataset_sha = self._phase31a_setup(case)
        requests: list[dict] = []
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            result_path = Path(directory) / "attempts.jsonl"
            with patch(
                "evaluation.benchmarks.experiment_runner.urllib.request.urlopen",
                side_effect=AssertionError("health probe must not run"),
            ):
                counts = execute_cases(
                    value,
                    [case],
                    result_path,
                    observed_dataset_sha256=dataset_sha,
                    observe_runtime=None,
                    requester=lambda *args: requests.append(args),
                )
            self.assertEqual(counts.get("blocked"), 1)
            self.assertEqual(requests, [])
            artifact = parse_result_artifact(
                json.loads(result_path.read_text(encoding="utf-8").splitlines()[0])
            )
            self.assertEqual(artifact.capture_status, "BLOCKED")
            self.assertEqual(artifact.observed.source, "NONE")
            self.assertIn("RUNTIME_METADATA_MISSING", artifact.reasons)

    def test_legacy_execute_is_blocked_without_phase_identity(self) -> None:
        case = {"question_id": "ECARGO-QTEST", "question": "Synthetic question", "split": "pilot"}
        value = manifest()
        value["dataset_split"] = "pilot"
        calls: list[tuple] = []
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            result_path = Path(directory) / "legacy.jsonl"
            with patch(
                "evaluation.benchmarks.experiment_runner.urllib.request.urlopen",
                side_effect=AssertionError("legacy health probe must not run"),
            ):
                result = execute_cases(
                    value, [case], result_path, requester=lambda *args: calls.append(args)
                )
            self.assertEqual(result.get("blocked"), 1)
            self.assertEqual(calls, [])
            record = json.loads(result_path.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["error_category"], "PHASE31A_IDENTITY_REQUIRED")
            self.assertEqual(record["eligibility"], "NONE")

    def test_execute_uses_only_injected_fake_transport_and_preserves_attempts(self) -> None:
        requests: list[dict] = []
        call_args: list[tuple[str, dict, float]] = []
        case = {
            "question_id": "ECARGO-QTEST",
            "question": "Synthetic question",
            "split": "pilot",
            "reference_answer": "Must never be sent to the model",
        }
        value, dataset_sha = self._phase31a_setup(case)

        def fake_request(url: str, payload: dict, timeout: float):
            call_args.append((url, payload, timeout))
            requests.append(payload)
            if len(call_args) == 1:
                return 503, None, "http_error"
            return (
                200,
                {
                    "answer": "Synthetic answer",
                    "status": "answered",
                    "intent": "research",
                    "provider": "ollama",
                    "model_id": "fixture-model",
                    "execution_location": "local",
                    "provider_latency_ms": 7,
                    "usage": {"source": "unavailable"},
                    "evidence": [],
                    "citations": [],
                    "invalid_citation_count": 0,
                    "retrieval": {"retrieved_count": 0, "selected_count": 0},
                },
                None,
            )

        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            result_path = Path(directory) / "attempts.jsonl"
            with patch(
                "evaluation.benchmarks.experiment_runner.urllib.request.urlopen",
                side_effect=AssertionError("no real HTTP requests are permitted"),
            ):
                first = execute_cases(
                    value,
                    [case],
                    result_path,
                    observed_dataset_sha256=dataset_sha,
                    observe_runtime=lambda _: self._witness(),
                    requester=fake_request,
                )
                self.assertEqual(first.get("failed"), 1)
                preserved = execute_cases(
                    value,
                    [case],
                    result_path,
                    observed_dataset_sha256=dataset_sha,
                    observe_runtime=lambda _: self._witness(),
                    requester=fake_request,
                )
                self.assertEqual(preserved.get("preserved_failure"), 1)
                retried = execute_cases(
                    value,
                    [case],
                    result_path,
                    retry_keys={(case["question_id"], "system-a")},
                    observed_dataset_sha256=dataset_sha,
                    observe_runtime=lambda _: self._witness(),
                    requester=fake_request,
                )
            self.assertEqual(retried.get("completed"), 1)
            self.assertEqual(len(requests), 2)
            self.assertNotIn("reference_answer", requests[0])
            self.assertEqual(len(call_args), 2)
            rows = [
                json.loads(line) for line in result_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual([row["capture_status"] for row in rows], ["FAILED", "COMPLETED"])
            self.assertEqual(rows[1]["identity"]["attempt"], 2)
            second = parse_result_artifact(rows[1])
            phase = validate_manifest_v1(value["phase31a"])
            decision = validate_result_identity(phase, second)
            self.assertEqual(decision.identity_status, IdentityStatus.VERIFIED)
            self.assertEqual(decision.eligibility, Eligibility.NONE)
            self.assertIn("NON_PRIMARY_ATTEMPT", decision.reasons)


if __name__ == "__main__":
    unittest.main()
