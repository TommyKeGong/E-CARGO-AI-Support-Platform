from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.benchmarks.run_contract import (
    AnnotationStatus,
    ContractError,
    Eligibility,
    IdentityStatus,
    Outcome,
    artifact_digest,
    classify_outcome,
    find_duplicate_keys,
    make_visibility_record,
    match_annotations,
    parse_result_artifact,
    sha,
    validate_manifest_v1,
    validate_result_identity,
)

RUN_ID = "25a8b29e-449b-4516-90cc-12dccba405fe"
INPUT_SHA = sha({"question": "What is the stated role?"})
DATASET_SHA = sha(
    {
        "cases": [
            {
                "question_id": "cop-01",
                "question": "What is the stated role?",
                "split": "development",
            }
        ]
    }
)
CORPUS_SHA = sha("unit-corpus")
PROMPT_SHA = sha("unit-prompt")
SCHEMA_SHA = sha({"answer": "str"})
CONTROLS_SHA = sha({"top_k": 5, "deadline_seconds": 30})
PASSAGE = {
    "document_id": "d01",
    "chunk_id": "k01",
    "ordinal": 1,
    "start": 0,
    "end": 8,
    "text_sha256": sha("QA only."),
}
UI_PASSAGE = {
    **PASSAGE,
    "end": len("QA only. Synthetic appendix."),
    "text_sha256": sha("QA only. Synthetic appendix."),
}


def baseline_manifest() -> dict:
    return {
        "schema_version": 1,
        "lane": "COPILOT",
        "run_id": RUN_ID,
        "intent": "FORMAL",
        "git_commit": "7ed46b81f33b0b0fe85f1e44ced72b4bed57bb31",
        "dataset_sha256": DATASET_SHA,
        "conditions": [
            {
                "condition_id": "literature-reference",
                "kind": "MODEL",
                "provider": "ollama",
                "model_id": "synthetic-reference-model-v1",
                "execution_location": "local",
                "runtime_build_id": "unit-build-a",
                "corpus_fingerprint": CORPUS_SHA,
                "prompt_sha256": PROMPT_SHA,
                "schema_sha256": SCHEMA_SHA,
                "controls_sha256": CONTROLS_SHA,
            }
        ],
        "cases": [
            {"case_id": "cop-01", "condition_id": "literature-reference", "input_sha256": INPUT_SHA}
        ],
    }


def baseline_artifact() -> dict:
    record = {
        "schema_version": 1,
        "identity": {
            "run_id": RUN_ID,
            "case_id": "cop-01",
            "condition_id": "literature-reference",
            "attempt": 1,
        },
        "capture_status": "COMPLETED",
        "input_sha256": INPUT_SHA,
        "dataset_sha256": DATASET_SHA,
        "observed": {
            "source": "LOCAL_RUN_WITNESS",
            "kind": "MODEL",
            "provider": "ollama",
            "model_id": "synthetic-reference-model-v1",
            "execution_location": "local",
            "runtime_build_id": "unit-build-a",
            "corpus_fingerprint": CORPUS_SHA,
            "prompt_sha256": PROMPT_SHA,
            "schema_sha256": SCHEMA_SHA,
            "controls_sha256": CONTROLS_SHA,
        },
        "outcome": "ANSWERED",
        "answer_sha256": sha("The role is QA."),
        "evidence": {
            "status": "VERIFIED",
            "model_visible": [PASSAGE],
            "model_visible_sha256": sha([PASSAGE]),
            "ui_displayed": [UI_PASSAGE],
            "ui_displayed_sha256": sha([UI_PASSAGE]),
        },
        "identity_status": "UNVERIFIED",
        "eligibility": "NONE",
        "reasons": [],
        "actual_generated_answer": "The role is QA.",
        "metrics": {"latency_ms": 20},
    }
    record["artifact_sha256"] = artifact_digest(record)
    return record


def parsed_pair(record: dict | None = None):
    manifest = validate_manifest_v1(baseline_manifest())
    artifact = parse_result_artifact(record or baseline_artifact())
    return manifest, artifact


def annotation_for(artifact, **changes):
    result = {
        "run_id": RUN_ID,
        "case_id": "cop-01",
        "condition_id": "literature-reference",
        "attempt": 1,
        "artifact_sha256": artifact.artifact_sha256,
        "answer_sha256": artifact.answer_sha256,
        "review_kind": "ANSWER",
        "item_key": "answer",
        "reviewer_id": "adjudicated",
        "factual_correctness_0_to_4": "4",
    }
    result.update(changes)
    return result


class RunContractTests(unittest.TestCase):
    def test_manifest_and_artifact_are_strict_json_and_scalars(self) -> None:
        from evaluation.benchmarks.run_contract import (
            ContractError,
            strict_count,
            strict_json_loads,
        )

        with self.assertRaisesRegex(ContractError, "DUPLICATE_JSON_KEY"):
            strict_json_loads('{"a":1,"a":2}')
        with self.assertRaisesRegex(ContractError, "NONFINITE_JSON_NUMBER"):
            strict_json_loads('{"a":NaN}')
        with self.assertRaisesRegex(ContractError, "INVALID_COUNT"):
            strict_count(True, "count")
        manifest, artifact = parsed_pair()
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.VERIFIED)
        self.assertEqual(decision.eligibility, Eligibility.FORMAL)

    def test_optional_answer_digest_does_not_gate_formal_capture(self) -> None:
        record = baseline_artifact()
        record["answer_sha256"] = None
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.eligibility, Eligibility.FORMAL)

    def test_answer_digest_must_match_captured_answer(self) -> None:
        from evaluation.benchmarks.run_contract import ContractError

        record = baseline_artifact()
        record["answer_sha256"] = sha("different answer")
        record["artifact_sha256"] = artifact_digest(record)
        with self.assertRaisesRegex(ContractError, "ANSWER_DIGEST_MISMATCH"):
            parse_result_artifact(record)

    def test_jsonl_empty_record_is_rejected(self) -> None:
        from evaluation.benchmarks.run_contract import ContractError, load_result_artifacts

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact_path = root / "records.jsonl"
            artifact_path.write_text(json.dumps(baseline_artifact()) + "\n\n", encoding="utf-8")
            with self.assertRaisesRegex(ContractError, "LINE_2_EMPTY_JSONL_LINE"):
                load_result_artifacts([artifact_path], root)

    def test_completed_advisor_artifact_requires_state(self) -> None:
        manifest_raw = baseline_manifest()
        manifest_raw["lane"] = "ADVISOR"
        manifest_raw["intent"] = "DIAGNOSTIC"
        manifest_raw["conditions"][0].update(
            kind="FIXTURE",
            provider="synthetic-fixture",
            model_id="synthetic-fixture",
            runtime_build_id=None,
            corpus_fingerprint=None,
            prompt_sha256=None,
            schema_sha256=None,
            controls_sha256=None,
        )
        record = baseline_artifact()
        record["observed"].update(
            kind="FIXTURE", provider="synthetic-fixture", model_id="synthetic-fixture"
        )
        record["outcome"] = "DRAFT_EXTRACTED"
        record["artifact_sha256"] = artifact_digest(record)
        manifest = validate_manifest_v1(manifest_raw)
        artifact = parse_result_artifact(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.UNVERIFIED)
        self.assertIn("ADVISOR_STATE_MISSING", decision.reasons)

    def test_formal_plan_requires_model_run_kind(self) -> None:
        for kind in ("FIXTURE", "REPLAY"):
            with self.subTest(kind=kind):
                value = baseline_manifest()
                value["conditions"][0]["kind"] = kind
                with self.assertRaisesRegex(ContractError, "^FORMAL_REQUIRES_MODEL$"):
                    validate_manifest_v1(value)

    def test_observed_provider_must_match(self) -> None:
        record = baseline_artifact()
        record["observed"]["provider"] = "unit-other-provider"
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(
            (decision.identity_status, decision.eligibility),
            (IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE),
        )
        self.assertIn("PROVIDER_MISMATCH", decision.reasons)

    def test_observed_model_must_match(self) -> None:
        record = baseline_artifact()
        record["observed"]["model_id"] = "synthetic-reference-model-v2"
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.CONFIG_MISMATCH)
        self.assertEqual(decision.eligibility, Eligibility.NONE)
        self.assertIn("MODEL_MISMATCH", decision.reasons)

    def test_result_input_digest_must_match(self) -> None:
        record = baseline_artifact()
        record["input_sha256"] = sha({"question": "different"})
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.CONFIG_MISMATCH)
        self.assertEqual(decision.eligibility, Eligibility.NONE)
        self.assertIn("INPUT_HASH_MISMATCH", decision.reasons)

    def test_runtime_build_mismatch_is_not_comparable(self) -> None:
        record = baseline_artifact()
        record["observed"]["runtime_build_id"] = "unit-build-b"
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.CONFIG_MISMATCH)
        self.assertEqual(decision.eligibility, Eligibility.NONE)
        self.assertIn("RUNTIME_BUILD_MISMATCH", decision.reasons)

    def test_duplicate_run_key_invalidates_entire_group(self) -> None:
        manifest = validate_manifest_v1(baseline_manifest())
        first = parse_result_artifact(baseline_artifact())
        second = parse_result_artifact(baseline_artifact())
        attempt2_record = baseline_artifact()
        attempt2_record["identity"]["attempt"] = 2
        attempt2_record["artifact_sha256"] = artifact_digest(attempt2_record)
        attempt2 = parse_result_artifact(attempt2_record)
        duplicates = find_duplicate_keys([first, second, attempt2])
        self.assertEqual(duplicates, {first.identity.key})
        self.assertEqual(
            validate_result_identity(manifest, first, duplicates).identity_status,
            IdentityStatus.DUPLICATE_RESULT,
        )
        self.assertEqual(
            validate_result_identity(manifest, second, duplicates).eligibility, Eligibility.NONE
        )
        self.assertEqual(
            validate_result_identity(manifest, attempt2, duplicates).eligibility, Eligibility.NONE
        )

    def test_missing_runtime_witness_fails_closed(self) -> None:
        record = baseline_artifact()
        record["observed"]["runtime_build_id"] = None
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(
            (decision.identity_status, decision.eligibility),
            (IdentityStatus.UNVERIFIED, Eligibility.NONE),
        )
        self.assertIn("RUNTIME_METADATA_MISSING", decision.reasons)

    def test_annotation_digest_mismatch_is_stale(self) -> None:
        manifest, artifact = parsed_pair()
        report = match_annotations(
            [annotation_for(artifact, answer_sha256=sha("the prior answer"))],
            {artifact.identity.key: artifact},
        )
        self.assertEqual(report.rows[0].status, AnnotationStatus.STALE_ANNOTATION)
        self.assertEqual(report.matched_final_rows, ())

    def test_annotation_without_run_is_orphan(self) -> None:
        _, artifact = parsed_pair()
        report = match_annotations(
            [annotation_for(artifact, attempt=99)], {artifact.identity.key: artifact}
        )
        self.assertEqual(report.rows[0].status, AnnotationStatus.ORPHAN_ANNOTATION)

    def test_ui_passage_never_becomes_model_visible(self) -> None:
        visibility = make_visibility_record([PASSAGE], [UI_PASSAGE])
        self.assertNotEqual(visibility.model_visible_sha256, visibility.ui_displayed_sha256)
        self.assertEqual(visibility.ui_displayed[0].end, len("QA only. Synthetic appendix."))
        unavailable = make_visibility_record(None, [UI_PASSAGE])
        self.assertEqual(unavailable.status, "UNAVAILABLE")
        self.assertIsNone(unavailable.model_visible)
        self.assertIsNotNone(unavailable.ui_displayed)

    def test_citation_failure_is_not_abstention(self) -> None:
        citation = classify_outcome(
            {"status": "insufficient_evidence", "error_category": "CITATION_VALIDATION_ERROR"},
            capture="COMPLETED",
        )
        abstention = classify_outcome(
            {"status": "insufficient_evidence"},
            capture="COMPLETED",
            observed_stage="MODEL_ABSTAINED",
        )
        unknown = classify_outcome({"status": "insufficient_evidence"}, capture="COMPLETED")
        self.assertEqual(citation, Outcome.CITATION_VALIDATION_FAILED)
        self.assertEqual(abstention, Outcome.MODEL_ABSTAINED)
        self.assertEqual(unknown, Outcome.INSUFFICIENT_EVIDENCE_UNATTRIBUTED)

    def test_duplicate_or_unjudged_review_never_counts(self) -> None:
        _, artifact = parsed_pair()
        duplicate = annotation_for(artifact)
        reviewer = annotation_for(artifact, reviewer_id="reviewer-b")
        missing = annotation_for(
            artifact, review_kind="CITATION", reviewer_id="reviewer-c", model_visible_sha256=None
        )
        report = match_annotations(
            [duplicate, copy.deepcopy(duplicate), reviewer, missing],
            {artifact.identity.key: artifact},
        )
        self.assertEqual(
            [item.status for item in report.rows],
            [
                AnnotationStatus.DUPLICATE_ANNOTATION,
                AnnotationStatus.DUPLICATE_ANNOTATION,
                AnnotationStatus.MATCHED,
                AnnotationStatus.UNVERIFIED_ANNOTATION,
            ],
        )
        self.assertEqual(report.matched_final_rows, ())

    def test_artifact_digest_detects_record_change(self) -> None:
        record = baseline_artifact()
        original_digest = record["artifact_sha256"]
        record["metrics"]["latency_ms"] = 21
        self.assertEqual(record["artifact_sha256"], original_digest)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.CONFIG_MISMATCH)
        self.assertIn("ARTIFACT_HASH_MISMATCH", decision.reasons)

    def test_missing_model_visibility_is_unverified_formal(self) -> None:
        record = baseline_artifact()
        record["evidence"] = {
            "status": "UNAVAILABLE",
            "model_visible": None,
            "model_visible_sha256": None,
            "ui_displayed": [UI_PASSAGE],
            "ui_displayed_sha256": sha([UI_PASSAGE]),
        }
        record["artifact_sha256"] = artifact_digest(record)
        manifest, artifact = parsed_pair(record)
        decision = validate_result_identity(manifest, artifact)
        self.assertEqual(decision.identity_status, IdentityStatus.VERIFIED)
        self.assertEqual(decision.eligibility, Eligibility.NONE)
        self.assertIn("MODEL_EVIDENCE_UNAVAILABLE", decision.reasons)

    def test_deterministic_route_and_provider_errors_are_not_model_answers(self) -> None:
        self.assertEqual(
            classify_outcome({"response_mode": "help", "status": "answered"}, capture="COMPLETED"),
            Outcome.DETERMINISTIC_ROUTE,
        )
        self.assertEqual(
            classify_outcome({"status": "provider_error"}, capture="COMPLETED"),
            Outcome.RUNTIME_ERROR,
        )


if __name__ == "__main__":
    unittest.main()
