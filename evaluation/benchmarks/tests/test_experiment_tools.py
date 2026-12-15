from __future__ import annotations

import json
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from evaluation.benchmarks.cost_estimator import estimate_cost
from evaluation.benchmarks.experiment_runner import (
    ManifestError,
    _canonical_hash,
    condition_evidence,
    execute_cases,
    make_plan,
)
from evaluation.benchmarks.local_condition_runner import prepare_condition_input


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

    def test_execute_is_local_bounded_and_resume_preserves_failure(self) -> None:
        requests: list[dict] = []

        class Handler(BaseHTTPRequestHandler):
            post_count = 0

            def do_GET(self) -> None:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"healthy"}')

            def do_POST(self) -> None:
                Handler.post_count += 1
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                if Handler.post_count == 1:
                    self.send_response(503)
                    self.end_headers()
                    return
                payload = {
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
                }
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_args: object) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=private_root) as directory:
                result_path = Path(directory) / "attempts.jsonl"
                value = manifest()
                value["dataset_split"] = "pilot"
                value["runtime"] = {"api_base_url": f"http://127.0.0.1:{server.server_port}"}
                value["controls"]["total_budget_seconds"] = 10
                case = {
                    "question_id": "ECARGO-QTEST",
                    "question": "Synthetic question",
                    "split": "pilot",
                    "reference_answer": "Must never be sent to the model",
                }
                first = execute_cases(value, [case], result_path)
                self.assertEqual(first.get("http_error"), 1)
                first_record = json.loads(result_path.read_text(encoding="utf-8").splitlines()[0])
                self.assertEqual(first_record["status"], "http_error")
                self.assertEqual(first_record["case_id"], case["question_id"])
                self.assertEqual(first_record["experiment_fingerprint"], _canonical_hash(value))
                preserved = execute_cases(value, [case], result_path)
                self.assertEqual(preserved.get("preserved_failure"), 1, str(preserved))
                retried = execute_cases(
                    value,
                    [case],
                    result_path,
                    retry_keys={(case["question_id"], "system-a")},
                )
                self.assertEqual(retried.get("completed"), 1)
                self.assertEqual(len(requests), 2)
                self.assertNotIn("reference_answer", requests[0])
                records = [
                    json.loads(line)
                    for line in result_path.read_text(encoding="utf-8").splitlines()
                ]
                self.assertEqual([item["status"] for item in records], ["http_error", "completed"])
                self.assertEqual(records[1]["attempt"], 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
