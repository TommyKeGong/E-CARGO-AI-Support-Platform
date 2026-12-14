#!/usr/bin/env python3
"""Dependency-free checks for the reliability evaluation matrix and selector."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from evaluation.reliability.run_eval import (
    DEFAULT_MATRIX,
    _append_private_result,
    extract_ollama_response_text,
    load_matrix,
    safe_provider_error_code,
    select_cases,
    timed_agent_search_wrapper,
    write_csv_report,
)


class ReliabilityMatrixTests(unittest.TestCase):
    def test_private_capture_rejects_paths_outside_ignored_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outside = Path(directory) / "private.jsonl"
            with self.assertRaisesRegex(ValueError, "local-private"):
                _append_private_result(outside, {"answer": "private"})
            self.assertFalse(outside.exists())

    def test_candidate_matrix_has_reviewable_cases_and_separate_holdout(self) -> None:
        cases = load_matrix(DEFAULT_MATRIX)

        self.assertEqual(len(cases), 63)
        self.assertEqual(len({case["category"] for case in cases}), 10)
        self.assertGreater(sum(case["split"] == "held_out" for case in cases), 0)
        self.assertEqual(len({case["test_id"] for case in cases}), len(cases))
        self.assertEqual(len({case["query"].casefold().strip() for case in cases}), len(cases))
        split_by_topic: dict[str, set[str]] = {}
        for case in cases:
            split_by_topic.setdefault(case["topic_group"], set()).add(case["split"])
        self.assertTrue(all(len(splits) == 1 for splits in split_by_topic.values()))
        self.assertTrue(all(case["ground_truth_status"] == "UNLABELED" for case in cases))
        self.assertTrue(all(case["evaluation_status"] == "NEEDS REVIEW" for case in cases))
        self.assertTrue(all(case["required_source_evidence"] == [] for case in cases))
        self.assertTrue(all(case["expected_answer_elements"] == [] for case in cases))

    def test_answer_relevance_cases_are_review_only_and_match_existing_modes(self) -> None:
        cases = load_matrix(DEFAULT_MATRIX)
        relevance_cases = [
            case for case in cases if case["category"] == "answer_relevance_topic_drift"
        ]

        self.assertEqual(len(relevance_cases), 9)
        self.assertTrue(all(case["split"] == "development" for case in relevance_cases))
        self.assertTrue(all(case["human_review_required"] for case in relevance_cases))
        self.assertTrue(all("ecargo" not in case["intended_modes"] for case in relevance_cases))
        self.assertIn(
            "How does the literature address conflict in collaboration?",
            {case["query"] for case in relevance_cases},
        )

    def test_mode_category_and_split_filters_are_intersected(self) -> None:
        cases = load_matrix(DEFAULT_MATRIX)
        selected = select_cases(
            cases,
            categories={"citation_integrity"},
            modes={"research_agent"},
            split="development",
            limit=2,
        )

        self.assertEqual(len(selected), 2)
        self.assertTrue(all(case["category"] == "citation_integrity" for case in selected))
        self.assertTrue(all("research_agent" in case["intended_modes"] for case in selected))
        self.assertTrue(all(case["split"] == "development" for case in selected))

    def test_matrix_rejects_duplicated_test_ids(self) -> None:
        first = load_matrix(DEFAULT_MATRIX)[0]
        duplicate = dict(first)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.jsonl"
            path.write_text(
                "\n".join(json.dumps(item) for item in (first, duplicate)),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "duplicate test_id"):
                load_matrix(path)

    def test_matrix_rejects_invalid_answer_elements(self) -> None:
        case = load_matrix(DEFAULT_MATRIX)[0]
        case["expected_answer_elements"] = "not-a-list"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid-elements.jsonl"
            path.write_text(json.dumps(case), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid expected_answer_elements"):
                load_matrix(path)

    def test_matrix_rejects_topic_group_split_leakage(self) -> None:
        first, second = load_matrix(DEFAULT_MATRIX)[:2]
        second["test_id"] = "SPLIT-CHECK"
        second["query"] = "Unique query for a split check"
        second["topic_group"] = first["topic_group"]
        second["split"] = "held_out" if first["split"] == "development" else "development"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "topic-leakage.jsonl"
            path.write_text(
                "\n".join(json.dumps(item) for item in (first, second)), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "topic_group crosses splits"):
                load_matrix(path)

    def test_timed_agent_search_wrapper_matches_query_keyword_contract(self) -> None:
        calls = []
        timings = []

        def original(self, query, top_k, document_ids):
            calls.append((self, query, top_k, document_ids))
            return "search-result"

        wrapper = timed_agent_search_wrapper(original, timings.append)
        marker = object()
        result = wrapper(marker, query="GRA research", top_k=7, document_ids=["DOC-1"])

        self.assertEqual(result, "search-result")
        self.assertEqual(calls, [(marker, "GRA research", 7, ["DOC-1"])])
        self.assertEqual(len(timings), 1)
        self.assertGreaterEqual(timings[0], 0)

    def test_timed_agent_search_wrapper_records_ranked_candidate_metadata(self) -> None:
        records = []
        candidate = SimpleNamespace(
            document_id="DOC-1",
            chunk_id="CHUNK-1",
            pdf_page_number=7,
            similarity_score=0.81,
            chunk_text="A bounded evidence passage.",
        )
        result = SimpleNamespace(results=[candidate])

        def original(self, query, top_k, document_ids):
            return result

        wrapper = timed_agent_search_wrapper(original, lambda _elapsed: None, records.append)
        wrapper(SimpleNamespace(_definition_intent=object()), "What is a sample concept?", 5, None)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["strategy"], "definition_dense_lexical_rrf")
        self.assertEqual(records[0]["candidate_count"], 1)
        self.assertEqual(records[0]["candidates"][0]["chunk_id"], "CHUNK-1")
        self.assertEqual(records[0]["candidates"][0]["excerpt"], "A bounded evidence passage.")

    def test_csv_export_contains_allowlisted_metrics_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "result.csv"
            write_csv_report(
                path,
                {
                    "results": [
                        {
                            "test_id": "A01",
                            "category": "basic_ecargo",
                            "mode": "literature",
                            "status": "answered",
                            "elapsed_ms": 1234.5,
                            "citation_chunk_ids": ["chunk-1"],
                            "answer": "PRIVATE ANSWER",
                            "evidence_text": "PRIVATE EVIDENCE",
                        }
                    ]
                },
            )

            text = path.read_text(encoding="utf-8")
            with path.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                row = next(reader)
                fieldnames = reader.fieldnames or []

        self.assertEqual(row["citation_count"], "1")
        self.assertEqual(row["elapsed_ms"], "1234.5")
        self.assertNotIn("answer", fieldnames)
        self.assertNotIn("evidence_text", fieldnames)
        self.assertNotIn("PRIVATE", text)

    def test_provider_errors_are_reduced_to_safe_codes(self) -> None:
        self.assertEqual(
            safe_provider_error_code(RuntimeError("Ollama returned an invalid agent action.")),
            "malformed_agent_action",
        )
        self.assertEqual(
            safe_provider_error_code(
                RuntimeError("Ollama cited a source outside the visible request evidence.")
            ),
            "agent_source_ref_out_of_scope",
        )
        self.assertEqual(
            safe_provider_error_code(RuntimeError("sensitive raw payload")),
            "unclassified_provider_error",
        )
        self.assertEqual(
            safe_provider_error_code(
                RuntimeError(
                    "Ollama exhausted its output token budget before producing an agent action."
                )
            ),
            "output_truncated",
        )

    def test_ollama_private_capture_supports_chat_and_generate_envelopes(self) -> None:
        self.assertEqual(
            extract_ollama_response_text({"message": {"content": "chat output"}}),
            "chat output",
        )
        self.assertEqual(
            extract_ollama_response_text({"response": "generate output"}),
            "generate output",
        )
        self.assertIsNone(extract_ollama_response_text({"message": {"content": None}}))


if __name__ == "__main__":
    unittest.main()
