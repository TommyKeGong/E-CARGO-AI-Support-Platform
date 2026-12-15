"""Import reviewer-authored CSV annotations without replacing candidate source data."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_REVIEW_STATES = {
    "candidate",
    "needs_review",
    "human_verified",
    "domain_expert_approved",
    "unresolved",
}
ALLOWED_ANSWERABILITY = {"answerable", "partially_answerable", "unanswerable", "pending"}
ALLOWED_REQUIREDNESS = {"required", "optional", "unresolved"}
ALLOWED_ESSENTIALITY = {"essential", "nonessential", "unresolved"}


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _private_output(path: Path) -> None:
    private_root = (ROOT / "evaluation" / "results" / "local-private").resolve()
    if private_root not in path.resolve().parents:
        raise ValueError(
            "reviewed annotations must stay inside the Git-ignored local-private directory"
        )


def import_annotations(dataset: dict[str, Any], review_dir: Path) -> dict[str, Any]:
    cases = dataset.get("cases") if isinstance(dataset, dict) else None
    if not isinstance(cases, list):
        raise ValueError("normalized dataset must contain a cases array")
    by_id = {case["question_id"]: case for case in cases}
    applied = {
        "questions": 0,
        "reference_answers": 0,
        "facts": 0,
        "evidence": 0,
        "retrieval_reviews": 0,
        "answer_reviews": 0,
        "citation_reviews": 0,
        "failure_reviews": 0,
    }
    source_files = (
        "Questions.csv",
        "Reference_Answers.csv",
        "Gold_Facts.csv",
        "Gold_Evidence.csv",
    )

    for row in _rows(review_dir / "Questions.csv"):
        question_id = row.get("question_id", "")
        if question_id not in by_id:
            raise ValueError("question annotation contains an unknown question_id")
        state = (row.get("review_status") or "").strip().casefold()
        if state and state not in ALLOWED_REVIEW_STATES:
            raise ValueError("question review_status is not an allowed annotation state")
        answerability = (row.get("verified_answerability") or "").strip().casefold()
        if answerability and answerability not in ALLOWED_ANSWERABILITY:
            raise ValueError("verified_answerability is not an allowed label")
        if state or answerability or row.get("reviewer_comments"):
            case = by_id[question_id]
            case.setdefault("human_annotations", {})["question_review"] = {
                "review_status": state or "needs_review",
                "verified_answerability": answerability,
                "reviewer_comments": row.get("reviewer_comments", ""),
            }
            applied["questions"] += 1

    for row in _rows(review_dir / "Reference_Answers.csv"):
        question_id = row.get("question_id", "")
        if question_id not in by_id:
            raise ValueError("answer annotation contains an unknown question_id")
        state = (row.get("verification_status") or "").strip().casefold()
        if state and state not in ALLOWED_REVIEW_STATES:
            raise ValueError(
                "reference answer verification_status is not an allowed annotation state"
            )
        corrected = row.get("human_corrected_reference_answer", "")
        reviewer = row.get("reviewer", "")
        comments = row.get("review_comments", "")
        if state or corrected or reviewer or comments:
            by_id[question_id].setdefault("human_annotations", {})["reference_answer"] = {
                "verification_status": state or "needs_review",
                "corrected_text": corrected,
                "reviewer": reviewer,
                "comments": comments,
            }
            applied["reference_answers"] += 1

    for row in _rows(review_dir / "Gold_Facts.csv"):
        question_id = row.get("question_id", "")
        if question_id not in by_id:
            raise ValueError("fact annotation contains an unknown question_id")
        fact_id = row.get("fact_id", "")
        facts = [
            fact
            for field in ("required_facts", "optional_facts")
            for fact in by_id[question_id].get(field, [])
        ]
        if fact_id:
            matched = [
                fact for fact in facts if isinstance(fact, dict) and fact.get("fact_id") == fact_id
            ]
        else:
            candidate_text = row.get("candidate_fact", "")
            matched = [fact for fact in facts if isinstance(fact, str) and fact == candidate_text]
        if len(matched) != 1:
            raise ValueError("fact annotation does not identify exactly one candidate fact")
        requiredness = (row.get("human_required_or_optional") or "").strip().casefold()
        essentiality = (row.get("human_essential_or_optional") or "").strip().casefold()
        if requiredness and requiredness not in ALLOWED_REQUIREDNESS:
            raise ValueError("human_required_or_optional must be required, optional, or unresolved")
        if essentiality and essentiality not in ALLOWED_ESSENTIALITY:
            raise ValueError(
                "human_essential_or_optional must be essential, nonessential, or unresolved"
            )
        if any(
            row.get(field)
            for field in (
                "human_verification_status",
                "human_required_or_optional",
                "human_essential_or_optional",
                "corrected_fact",
                "reviewer_comments",
            )
        ):
            by_id[question_id].setdefault("human_annotations", {}).setdefault("facts", []).append(
                {
                    "fact_id": fact_id,
                    "candidate_fact_sha256": hashlib.sha256(
                        row.get("candidate_fact", "").encode("utf-8")
                    ).hexdigest(),
                    "status": row.get("human_verification_status", ""),
                    "human_required_or_optional": requiredness,
                    "human_essential_or_optional": essentiality,
                    "corrected_fact": row.get("corrected_fact", ""),
                    "reviewer_comments": row.get("reviewer_comments", ""),
                }
            )
            applied["facts"] += 1

    for row in _rows(review_dir / "Gold_Evidence.csv"):
        question_id = row.get("question_id", "")
        if question_id not in by_id:
            raise ValueError("evidence annotation contains an unknown question_id")
        evidence_id = row.get("evidence_id", "")
        refs = by_id[question_id].get("gold_evidence_candidates", [])
        candidate = next((item for item in refs if item.get("evidence_id") == evidence_id), None)
        if candidate is None:
            raise ValueError("evidence annotation contains an unknown evidence_id")
        if any(
            row.get(field)
            for field in (
                "verified_document_id",
                "verified_chunk_id",
                "verified_source_page",
                "verified_supporting_passage",
                "human_verification_status",
                "reviewer_comments",
            )
        ):
            by_id[question_id].setdefault("human_annotations", {}).setdefault(
                "evidence", []
            ).append(
                {
                    "evidence_id": evidence_id,
                    "document_id": row.get("verified_document_id", ""),
                    "chunk_id": row.get("verified_chunk_id", ""),
                    "pdf_page_number": row.get("verified_source_page", ""),
                    "verified_supporting_passage": row.get("verified_supporting_passage", ""),
                    "human_verification_status": row.get("human_verification_status", ""),
                    "reviewer_comments": row.get("reviewer_comments", ""),
                }
            )
            applied["evidence"] += 1

    table_fields = {
        "Retrieval_Review.csv": ("retrieval_review", "retrieval_reviews"),
        "Answer_Review.csv": ("answer_review", "answer_reviews"),
        "Citation_Review.csv": ("citation_review", "citation_reviews"),
        "Failure_Analysis.csv": ("failure_analysis", "failure_reviews"),
    }
    for filename, (annotation_key, counter_key) in table_fields.items():
        for row in _rows(review_dir / filename):
            question_id = row.get("question_id", "")
            if question_id not in by_id:
                raise ValueError("system review contains an unknown question_id")
            if any(value for key, value in row.items() if key != "question_id"):
                by_id[question_id].setdefault("human_annotations", {}).setdefault(
                    annotation_key, []
                ).append(row)
                applied[counter_key] += 1

    output = json.loads(json.dumps(dataset, ensure_ascii=False))
    output_cases = {case["question_id"]: case for case in output["cases"]}
    for question_id, case in by_id.items():
        if "human_annotations" in case:
            output_cases[question_id]["human_annotations"] = case["human_annotations"]
    output["human_annotation_import"] = {
        "status": "ANNOTATIONS_IMPORTED_SEPARATELY_CANDIDATE_SOURCE_UNCHANGED",
        "applied_counts": applied,
        "source_csv_sha256": {
            name: hashlib.sha256((review_dir / name).read_bytes()).hexdigest()
            for name in source_files
            if (review_dir / name).is_file()
        },
    }
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        _private_output(args.output)
        dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
        result = import_annotations(dataset, args.review_dir)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(str(error), file=__import__("sys").stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result["human_annotation_import"]["applied_counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
