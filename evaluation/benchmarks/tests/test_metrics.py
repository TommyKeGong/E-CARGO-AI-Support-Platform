from __future__ import annotations

import unittest

from evaluation.benchmarks.metrics import (
    build_metrics_report,
    calculate_human_metrics,
    calculate_technical_metrics,
)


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


if __name__ == "__main__":
    unittest.main()
