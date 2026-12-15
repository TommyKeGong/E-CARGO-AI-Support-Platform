from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.benchmarks.annotation_import import import_annotations
from evaluation.benchmarks.annotation_template import (
    REVIEW_FIELDS,
    export_review_package,
    export_template,
)
from evaluation.benchmarks.dataset_import import (
    DatasetValidationError,
    normalize_ecargo_candidate_dataset,
    validate_dataset,
)


def candidate(question_id: str = "SYN-1", question: str = "Synthetic test question") -> dict:
    return {
        "question_id": question_id,
        "question": question,
        "category": "definition",
        "difficulty": "introductory",
        "language": "en",
        "split": "development",
        "target_concepts": [],
        "requested_aspects": [],
        "expected_answerability": "pending",
        "required_facts": [],
        "gold_evidence_candidates": [],
        "reference_answer": "Synthetic candidate answer",
        "common_mistakes": [],
        "human_review_status": "candidate",
    }


class DatasetImportTests(unittest.TestCase):
    def test_ecargo_candidate_mapping_preserves_unreviewed_source_records(self) -> None:
        source = {
            "benchmark_version": "1.0-candidate",
            "validation_status": "PENDING_HUMAN_REVIEW",
            "questions": [
                {
                    "question_id": "ECARGO-Q001",
                    "question": "Synthetic source question",
                    "category": "Fundamental Definitions",
                    "difficulty": "Basic",
                    "language": "EN",
                    "dataset_split": "pilot",
                    "target_concepts": ["E-CARGO"],
                    "requested_aspects": ["definition"],
                    "expected_answerability": "ANSWERABLE",
                    "answerability_verified": False,
                    "reference_answer": "Candidate only",
                    "required_facts": [{"fact_id": "F1", "fact": "candidate fact"}],
                    "optional_facts": [],
                    "gold_evidence_candidates": [
                        {
                            "evidence_id": "E-ECARGO-Q001-1",
                            "document_title": "Candidate source title",
                            "physical_pdf_page": 20,
                            "supporting_passage": "Unverified source text",
                        }
                    ],
                    "evidence_verification_status": "SOURCE_VERIFIED",
                    "human_review_status": "PENDING_HUMAN_REVIEW",
                }
            ],
        }
        imported = normalize_ecargo_candidate_dataset(
            source,
            source_hashes={"json": "a" * 64, "markdown": "b" * 64},
        )
        case = imported["cases"][0]
        self.assertEqual(case["question_id"], "ECARGO-Q001")
        self.assertEqual(case["split"], "pilot")
        self.assertEqual(case["source_dataset_split"], "pilot")
        self.assertEqual(case["category"], "definition")
        self.assertEqual(case["source_category"], "Fundamental Definitions")
        self.assertEqual(case["reference_answer"], "Candidate only")
        self.assertEqual(case["reference_answer_status"], "candidate_unverified")
        self.assertEqual(case["evidence_verification_status"], "candidate_unverified")
        self.assertEqual(case["gold_evidence_candidates"][0]["evidence_id"], "E-ECARGO-Q001-1")
        self.assertEqual(
            case["gold_evidence_candidates"][0]["corpus_match_status"],
            "pending_corpus_match",
        )
        self.assertEqual(
            case["source_record"]["gold_evidence_candidates"][0]["supporting_passage"],
            "Unverified source text",
        )
        self.assertEqual(imported["source_hashes"]["json"], "a" * 64)

    def test_ecargo_candidate_mapping_rejects_unknown_source_labels(self) -> None:
        source = {
            "benchmark_version": "1.0-candidate",
            "questions": [
                {
                    "question_id": "ECARGO-Q001",
                    "question": "Question",
                    "category": "Invented category",
                    "difficulty": "Basic",
                    "language": "EN",
                    "dataset_split": "pilot",
                    "expected_answerability": "ANSWERABLE",
                    "reference_answer": "Candidate",
                    "required_facts": [],
                    "gold_evidence_candidates": [],
                    "evidence_verification_status": "SOURCE_VERIFIED",
                    "human_review_status": "PENDING_HUMAN_REVIEW",
                }
            ],
        }
        with self.assertRaisesRegex(DatasetValidationError, "unsupported source category"):
            normalize_ecargo_candidate_dataset(source, source_hashes={})

    def test_import_preserves_unreviewed_reference_answer(self) -> None:
        result = validate_dataset([candidate()])
        case = result["cases"][0]
        self.assertEqual(result["dataset_status"], "candidate_import_unreviewed")
        self.assertEqual(case["human_review_status"], "candidate")
        self.assertEqual(case["reference_answer_status"], "candidate_unverified")

    def test_duplicate_ids_and_questions_are_rejected(self) -> None:
        first = candidate()
        second = candidate("SYN-2", first["question"])
        with self.assertRaises(DatasetValidationError) as caught:
            validate_dataset([first, second])
        self.assertTrue(any("duplicate question text" in item for item in caught.exception.issues))

    def test_invalid_category_and_split_are_rejected(self) -> None:
        record = candidate()
        record["category"] = "invented"
        record["split"] = "production"
        with self.assertRaises(DatasetValidationError):
            validate_dataset([record])

    def test_evidence_reference_and_page_are_checked_against_read_only_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            index = Path(directory) / "corpus.json"
            index.write_text(
                json.dumps(
                    {
                        "documents": [
                            {
                                "document_id": "DOC-REAL",
                                "chunks": [{"chunk_id": "CHUNK-REAL", "pdf_page_number": 7}],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            record = candidate()
            record["gold_evidence_candidates"] = [
                {"document_id": "DOC-REAL", "chunk_id": "CHUNK-REAL", "pdf_page_number": 8}
            ]
            with self.assertRaisesRegex(DatasetValidationError, "source page does not match"):
                validate_dataset([record], corpus_index=index)

    def test_held_out_rejects_historical_question_match(self) -> None:
        record = candidate(question_id="SYN-HOLDOUT", question="What is E-CARGO?")
        record["split"] = "held_out"
        with self.assertRaisesRegex(DatasetValidationError, "historical regression"):
            validate_dataset([record])

    def test_annotation_csv_keeps_all_human_fields_empty(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "dataset.json"
            output = Path(directory) / "review.csv"
            source.write_text(json.dumps(validate_dataset([candidate()])), encoding="utf-8")
            self.assertEqual(export_template(source, output), 1)
            with output.open(encoding="utf-8-sig", newline="") as stream:
                row = next(csv.DictReader(stream))
            self.assertTrue(all(row[field] == "" for field in REVIEW_FIELDS))

    def test_review_package_exports_eleven_private_csv_tables(self) -> None:
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            source = Path(directory) / "dataset.json"
            output = Path(directory) / "review"
            source.write_text(json.dumps(validate_dataset([candidate()])), encoding="utf-8")
            self.assertEqual(export_review_package(source, output), 1)
            expected = {
                "Instructions.csv",
                "Questions.csv",
                "Reference_Answers.csv",
                "Gold_Facts.csv",
                "Source_Resolution.csv",
                "Gold_Evidence.csv",
                "Retrieval_Review.csv",
                "Answer_Review.csv",
                "Citation_Review.csv",
                "Failure_Analysis.csv",
                "Dashboard.csv",
            }
            self.assertTrue(expected.issubset({path.name for path in output.iterdir()}))
            with (output / "Dashboard.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertTrue(rows)
            self.assertTrue(all(row["status"] == "PENDING_HUMAN_REVIEW" for row in rows))
            self.assertEqual(rows[0]["value"], "")

    def test_annotation_import_keeps_candidate_answer_immutable(self) -> None:
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            review_dir = Path(directory)
            original = validate_dataset([candidate()])
            (review_dir / "Questions.csv").write_text(
                "question_id,review_status,verified_answerability,reviewer_comments\n"
                "SYN-1,human_verified,answerable,source checked\n",
                encoding="utf-8",
            )
            imported = import_annotations(original, review_dir)
            row = imported["cases"][0]
            self.assertEqual(row["reference_answer"], "Synthetic candidate answer")
            self.assertEqual(row["reference_answer_status"], "candidate_unverified")
            self.assertEqual(
                row["human_annotations"]["question_review"]["verified_answerability"], "answerable"
            )
            self.assertEqual(imported["human_annotation_import"]["applied_counts"]["questions"], 1)

    def test_fact_import_keeps_candidate_classification_separate(self) -> None:
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            review_dir = Path(directory)
            record = candidate()
            record["required_facts"] = [{"fact_id": "F1", "fact": "Candidate fact"}]
            original = validate_dataset([record])
            (review_dir / "Gold_Facts.csv").write_text(
                "question_id,fact_id,candidate_fact,human_verification_status,"
                "human_required_or_optional,human_essential_or_optional\n"
                "SYN-1,F1,Candidate fact,SUPPORTED,required,essential\n",
                encoding="utf-8",
            )

            imported = import_annotations(original, review_dir)

            fact = imported["cases"][0]["human_annotations"]["facts"][0]
            self.assertEqual(fact["status"], "SUPPORTED")
            self.assertEqual(fact["human_required_or_optional"], "required")
            self.assertEqual(fact["human_essential_or_optional"], "essential")
            self.assertEqual(imported["cases"][0]["required_facts"][0]["fact"], "Candidate fact")

    def test_fact_import_rejects_unknown_human_classification(self) -> None:
        private_root = (
            Path(__file__).resolve().parents[3] / "evaluation" / "results" / "local-private"
        )
        private_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=private_root) as directory:
            review_dir = Path(directory)
            record = candidate()
            record["required_facts"] = [{"fact_id": "F1", "fact": "Candidate fact"}]
            original = validate_dataset([record])
            (review_dir / "Gold_Facts.csv").write_text(
                "question_id,fact_id,candidate_fact,human_verification_status,"
                "human_required_or_optional,human_essential_or_optional\n"
                "SYN-1,F1,Candidate fact,SUPPORTED,maybe,essential\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "human_required_or_optional"):
                import_annotations(original, review_dir)


if __name__ == "__main__":
    unittest.main()
