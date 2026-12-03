#!/usr/bin/env python3
"""Dependency-free checks for the reliability evaluation matrix and selector."""

import json
import tempfile
import unittest
from pathlib import Path

from evaluation.reliability.run_eval import (
    DEFAULT_MATRIX,
    load_matrix,
    safe_provider_error_code,
    select_cases,
)


class ReliabilityMatrixTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
