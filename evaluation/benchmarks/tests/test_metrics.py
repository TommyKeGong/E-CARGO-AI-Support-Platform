from __future__ import annotations

import unittest

from evaluation.benchmarks.metrics import (
    build_metrics_report,
    calculate_human_metrics,
    calculate_technical_metrics,
)
from evaluation.benchmarks.run_contract import (
    AnnotationStatus,
    Capture,
    Outcome,
    artifact_digest,
    classify_outcome,
    dataset_digest,
    parse_result_artifact,
    sha,
)
from evaluation.benchmarks.tests.test_run_contract import (
    annotation_for,
    baseline_artifact,
    baseline_manifest,
)


def _formal_fixture_report_rows(
    outcomes: list[tuple[str, str]],
) -> tuple[dict, dict, list[dict]]:
    """Build isolated synthetic fixtures, not evidence of actual model execution."""
    manifest = baseline_manifest()
    dataset = {"cases": []}
    rows = []
    manifest["cases"] = []
    for index, (outcome, capture) in enumerate(outcomes):
        case_id = f"cop-{index + 1:02d}"
        question = f"Synthetic question {index + 1}"
        request_digest = sha({"question": question})
        dataset["cases"].append(
            {"question_id": case_id, "question": question, "split": "development"}
        )
        manifest["cases"].append(
            {
                "case_id": case_id,
                "condition_id": "literature-reference",
                "input_sha256": request_digest,
            }
        )
        row = baseline_artifact()
        row["identity"]["case_id"] = case_id
        row["input_sha256"] = request_digest
        row["outcome"] = outcome
        row["capture_status"] = capture
        if outcome == Outcome.DETERMINISTIC_ROUTE:
            row["metrics"]["provider_call_count"] = 0
        if outcome not in {Outcome.ANSWERED, Outcome.DETERMINISTIC_ROUTE}:
            row["actual_generated_answer"] = None
            row["answer_sha256"] = None
        rows.append(row)
    manifest["dataset_sha256"] = dataset_digest(dataset)
    for row in rows:
        row["dataset_sha256"] = manifest["dataset_sha256"]
        row["artifact_sha256"] = artifact_digest(row)
    return dataset, manifest, rows


class BenchmarkMetricsTests(unittest.TestCase):
    def test_technical_rates_have_explicit_denominators(self) -> None:
        report = calculate_technical_metrics(
            [
                {
                    "status": "completed",
                    "final_outcome": "answered",
                    "total_latency_ms": 100,
                    "structural_citation_validation": {"valid_count": 1, "invalid_count": 0},
                    "usage": {
                        "input_tokens": 20,
                        "output_tokens": 10,
                        "source": "provider_reported",
                    },
                },
                {
                    "status": "timeout",
                    "error_category": "PROVIDER_TIMEOUT",
                    "total_latency_ms": 500,
                },
            ]
        )

        self.assertEqual(
            report["technical_completion_rate"],
            {"numerator": 1, "denominator": 2, "value": 0.5, "status": "AVAILABLE"},
        )
        self.assertEqual(report["answered_rate"]["value"], 1.0)
        self.assertEqual(report["timeout_rate"]["value"], 0.5)
        self.assertEqual(report["structural_citation_validity"]["denominator"], 1)
        self.assertEqual(report["token_usage"]["input_tokens"], 20)
        self.assertEqual(report["latency_ms"]["max"], 500)
        self.assertEqual(report["academic_accuracy"], "NOT_ESTIMATED_FROM_TECHNICAL_OUTCOMES")

    def test_missing_human_labels_are_pending_not_zero(self) -> None:
        report = calculate_human_metrics(
            {"cases": [{"question_id": "Q1"}]},
            [{"question_id": "Q1", "system_id": "system-a", "status": "completed", "attempt": 1}],
        )
        system = report["systems"]["system-a"]

        self.assertEqual(system["annotation_status"], "PENDING_HUMAN_ANNOTATION")
        self.assertIsNone(system["ratings"]["answer_relevance"]["value"])
        self.assertEqual(system["ratings"]["answer_relevance"]["denominator"], 0)
        self.assertIsNone(system["retrieval"]["precision_at_5"]["value"])

    def test_reviewed_metrics_use_only_verified_facts_and_fully_judged_top_k(self) -> None:
        dataset = {
            "cases": [
                {
                    "question_id": "Q1",
                    "required_facts": [{"fact_id": "F1"}, {"fact_id": "F2"}],
                    "human_annotations": {
                        "question_review": {
                            "review_status": "human_verified",
                            "verified_answerability": "answerable",
                        },
                        "facts": [
                            {
                                "fact_id": "F1",
                                "status": "SUPPORTED",
                                "human_required_or_optional": "required",
                                "human_essential_or_optional": "essential",
                            },
                            {
                                "fact_id": "F2",
                                "status": "UNSUPPORTED",
                                "human_required_or_optional": "required",
                                "human_essential_or_optional": "nonessential",
                            },
                        ],
                        "evidence": [
                            {
                                "document_id": "DOC1",
                                "chunk_id": "C1",
                                "pdf_page_number": "7",
                                "verified_supporting_passage": "Verified passage.",
                                "human_verification_status": "human_verified",
                            }
                        ],
                        "answer_review": [
                            {
                                "question_id": "Q1",
                                "anonymous_system_id": "SYSTEM-A",
                                "attempt": "1",
                                "answer_relevance_0_to_4": "4",
                                "factual_correctness_0_to_4": "3",
                                "completeness_0_to_4": "",
                                "evidence_faithfulness_0_to_4": "4",
                                "appropriate_abstention": "no",
                                "reviewed_required_fact_ids": "F1;F2",
                                "covered_required_fact_ids": "F1",
                                "reviewed_essential_fact_ids": "F1",
                                "covered_essential_fact_ids": "F1",
                            }
                        ],
                        "retrieval_review": [
                            {
                                "question_id": "Q1",
                                "anonymous_system_id": "SYSTEM-A",
                                "attempt": "1",
                                "candidate_rank": "1",
                                "chunk_id": "C1",
                                "relevance_0_to_3": "3",
                            },
                            {
                                "question_id": "Q1",
                                "anonymous_system_id": "SYSTEM-A",
                                "attempt": "1",
                                "candidate_rank": "2",
                                "chunk_id": "C2",
                                "relevance_0_to_3": "0",
                            },
                        ],
                        "citation_review": [
                            {
                                "question_id": "Q1",
                                "anonymous_system_id": "SYSTEM-A",
                                "claim_support_label": "SUPPORTED",
                            },
                            {
                                "question_id": "Q1",
                                "anonymous_system_id": "SYSTEM-A",
                                "claim_support_label": "UNSUPPORTED",
                            },
                        ],
                    },
                }
            ]
        }
        records = [
            {
                "question_id": "Q1",
                "system_id": "literature",
                "attempt": 1,
                "status": "completed",
                "final_outcome": "answered",
                "candidate_rankings": [
                    {"rank": 1, "chunk_id": "C1"},
                    {"rank": 2, "chunk_id": "C2"},
                ],
            }
        ]

        report = build_metrics_report(
            dataset, records, system_aliases={"SYSTEM-A": "literature"}, k=2
        )["human_evaluation"]["systems"]["literature"]

        self.assertEqual(report["ratings"]["answer_relevance"]["mean_score"], 4.0)
        self.assertEqual(report["ratings"]["answer_completeness"]["denominator"], 0)
        self.assertEqual(report["required_fact_coverage"]["numerator"], 1)
        self.assertEqual(report["required_fact_coverage"]["denominator"], 1)
        self.assertEqual(report["retrieval"]["precision_at_2"]["value"], 0.5)
        self.assertEqual(report["retrieval"]["mrr_at_2"]["value"], 1.0)
        self.assertEqual(report["retrieval"]["ndcg_at_2"]["value"], 1.0)
        self.assertEqual(report["retrieval"]["recall_at_2_verified_evidence_pool"]["value"], 1.0)
        self.assertEqual(report["citation_support_rate"]["value"], 0.5)
        self.assertEqual(report["unsupported_or_contradicted_claim_rate"]["value"], 0.5)
        self.assertEqual(report["false_abstention_rate"]["value"], 0.0)

    def test_annotation_identity_gate_excludes_stale_orphan_duplicate_and_unjudged_rows(
        self,
    ) -> None:
        artifact = baseline_artifact()
        parsed_artifact = parse_result_artifact(artifact)
        stale = annotation_for(
            parsed_artifact, answer_sha256=sha("the prior answer"), reviewer_id="reviewer-stale"
        )
        orphan = annotation_for(parsed_artifact, attempt=99, reviewer_id="reviewer-orphan")
        duplicate = annotation_for(parsed_artifact)
        second_reviewer = annotation_for(parsed_artifact, reviewer_id="reviewer-b")
        missing_evidence_digest = annotation_for(
            parsed_artifact,
            review_kind="CITATION",
            item_key="claim-1",
            reviewer_id="reviewer-c",
            model_visible_sha256=None,
        )
        dataset = {
            "cases": [
                {
                    "question_id": "cop-01",
                    "question": "What is the stated role?",
                    "split": "development",
                }
            ],
            "human_annotation_import": [
                stale,
                orphan,
                duplicate,
                dict(duplicate),
                second_reviewer,
                missing_evidence_digest,
            ],
        }
        report = build_metrics_report(dataset, [artifact], manifest=baseline_manifest())
        human = report["human_evaluation"]
        self.assertFalse(report["legacy_unverified"])
        self.assertEqual(
            human["annotation_identity_status_counts"][AnnotationStatus.STALE_ANNOTATION], 1
        )
        self.assertEqual(
            human["annotation_identity_status_counts"][AnnotationStatus.ORPHAN_ANNOTATION], 1
        )
        self.assertEqual(
            human["annotation_identity_status_counts"][AnnotationStatus.DUPLICATE_ANNOTATION], 2
        )
        self.assertEqual(
            human["annotation_identity_status_counts"][AnnotationStatus.UNVERIFIED_ANNOTATION], 1
        )
        system = human["systems"]["literature-reference"]
        self.assertEqual(system["answer_review_coverage"]["numerator"], 0)
        self.assertEqual(system["answer_review_coverage"]["denominator"], 1)
        self.assertEqual(system["ratings"]["factual_correctness"]["denominator"], 0)
        self.assertEqual(report["technical"]["phase31a"]["eligibility_counts"]["FORMAL"], 1)
        self.assertEqual(report["technical"]["legacy_unverified_record_count"], 0)

    def test_rule_route_no_model_no_answer_quality(self) -> None:
        provider_calls = 0
        response = {"response_mode": "conversation", "status": "answered"}
        outcome = classify_outcome(response, capture="COMPLETED")
        report = calculate_technical_metrics(
            [
                {
                    "status": "completed",
                    "final_outcome": outcome.lower(),
                    "provider_call_count": provider_calls,
                }
            ]
        )
        self.assertEqual(outcome, Outcome.DETERMINISTIC_ROUTE)
        self.assertEqual(report["application_outcomes"], {"deterministic_route": 1})
        self.assertEqual(report["tool_calls"]["provider_calls"], 0)
        self.assertEqual(report["answered_rate"]["value"], 0.0)

    def test_formal_model_abstention_uses_only_attributed_decisions(self) -> None:
        citation = {
            "status": "insufficient_evidence",
            "error_category": "CITATION_VALIDATION_ERROR",
        }
        insufficient = {"status": "insufficient_evidence"}
        dataset, manifest, rows = _formal_fixture_report_rows(
            [
                (Outcome.ANSWERED, Capture.COMPLETED),
                (
                    classify_outcome(
                        insufficient, capture=Capture.COMPLETED, observed_stage="MODEL_ABSTAINED"
                    ),
                    Capture.COMPLETED,
                ),
                (classify_outcome(citation, capture=Capture.COMPLETED), Capture.COMPLETED),
                (classify_outcome(insufficient, capture=Capture.COMPLETED), Capture.COMPLETED),
                (classify_outcome({}, capture=Capture.FAILED), Capture.FAILED),
            ]
        )
        # A legacy label is not a formally verified answerability decision.
        dataset["cases"][1]["human_annotations"] = {
            "question_review": {
                "review_status": "human_verified",
                "verified_answerability": "answerable",
            }
        }
        report = build_metrics_report(dataset, rows, manifest=manifest)
        technical = report["technical"]
        counts = technical["phase31a"]["attempt_outcome_counts"]
        self.assertEqual(
            counts,
            {
                Outcome.ANSWERED: 1,
                Outcome.MODEL_ABSTAINED: 1,
                Outcome.INSUFFICIENT_EVIDENCE_UNATTRIBUTED: 1,
                Outcome.CITATION_VALIDATION_FAILED: 1,
                Outcome.RUNTIME_ERROR: 1,
            },
        )
        self.assertEqual(technical["attempt_count"], 5)
        self.assertEqual(technical["completed_http_response_count"], 4)
        expected = {"numerator": 1, "denominator": 2, "value": 0.5, "status": "AVAILABLE"}
        self.assertEqual(technical["abstention_rate"], expected)
        system = report["human_evaluation"]["systems"]["literature-reference"]
        self.assertEqual(system["model_abstention_rate"], expected)
        self.assertEqual(system["formal_outcome_counts"][Outcome.CITATION_VALIDATION_FAILED], 1)
        self.assertEqual(
            system["formal_outcome_counts"][Outcome.INSUFFICIENT_EVIDENCE_UNATTRIBUTED], 1
        )
        self.assertEqual(system["answer_review_coverage"]["denominator"], 1)
        self.assertEqual(
            system["false_abstention_rate"],
            {
                "numerator": 0,
                "denominator": 0,
                "value": None,
                "status": "PENDING_VERIFIED_ANSWERABILITY",
            },
        )

    def test_formal_deterministic_route_is_technical_only(self) -> None:
        route = classify_outcome(
            {"response_mode": "conversation", "status": "answered"}, capture=Capture.COMPLETED
        )
        dataset, manifest, rows = _formal_fixture_report_rows(
            [(Outcome.ANSWERED, Capture.COMPLETED), (route, Capture.COMPLETED)]
        )
        dataset["human_annotation_import"] = [
            annotation_for(parse_result_artifact(row), case_id=row["identity"]["case_id"])
            for row in rows
        ]
        report = build_metrics_report(dataset, rows, manifest=manifest)
        technical = report["technical"]
        self.assertEqual(technical["application_outcomes"]["deterministic_route"], 1)
        self.assertEqual(technical["application_outcomes"]["answered"], 1)
        self.assertEqual(technical["phase31a"]["eligibility_counts"], {"FORMAL": 1, "NONE": 1})
        human = report["human_evaluation"]
        self.assertEqual(human["eligible_primary_formal_run_count"], 1)
        system = human["systems"]["literature-reference"]
        self.assertEqual(system["answer_review_coverage"]["denominator"], 1)
        self.assertEqual(system["answer_review_coverage"]["numerator"], 1)
        self.assertEqual(system["ratings"]["factual_correctness"]["denominator"], 1)
        self.assertEqual(system["model_abstention_rate"]["numerator"], 0)
        self.assertEqual(system["model_abstention_rate"]["denominator"], 1)

        route_only = build_metrics_report(dataset, rows[1:], manifest=manifest)
        route_rate = route_only["technical"]["abstention_rate"]
        self.assertEqual(route_rate["denominator"], 0)
        self.assertIsNone(route_rate["value"])
        self.assertEqual(route_rate["status"], "PENDING_NO_ATTRIBUTED_MODEL_DECISIONS")


if __name__ == "__main__":
    unittest.main()
