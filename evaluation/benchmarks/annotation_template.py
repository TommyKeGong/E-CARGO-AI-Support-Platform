"""Export an Excel-compatible CSV with empty human-review fields."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

REVIEW_FIELDS = (
    "reviewer_id",
    "reviewer_role",
    "answerability_review",
    "evidence_relevance_review",
    "verified_document_ids",
    "verified_chunk_ids",
    "verified_pdf_pages",
    "required_facts_review",
    "answer_correctness",
    "answer_completeness",
    "claim_citation_support",
    "abstention_appropriateness",
    "disagreement_status",
    "adjudication_status",
    "review_notes",
)

REVIEW_PACKAGE_SHEETS: dict[str, list[str]] = {
    "Questions": [
        "question_id",
        "question",
        "source_category",
        "difficulty",
        "language",
        "original_split",
        "proposed_split",
        "candidate_answerability",
        "answerability_verified_in_source",
        "verified_answerability",
        "review_status",
        "reviewer_comments",
    ],
    "Reference Answers": [
        "question_id",
        "candidate_reference_answer",
        "candidate_verification_status",
        "verification_status",
        "human_corrected_reference_answer",
        "reviewer",
        "review_comments",
    ],
    "Gold Facts": [
        "question_id",
        "fact_id",
        "candidate_fact",
        "candidate_essential_or_optional",
        "human_required_or_optional",
        "human_essential_or_optional",
        "supporting_evidence_ids",
        "human_verification_status",
        "corrected_fact",
        "reviewer_comments",
    ],
    "Source Resolution": [
        "question_id",
        "evidence_id",
        "candidate_source_title",
        "matched_source_filename",
        "document_id",
        "candidate_physical_pdf_page",
        "printed_page_where_verified",
        "candidate_chunk_ids",
        "matching_method",
        "resolution_status",
        "candidate_passage_match",
        "human_review_status",
    ],
    "Gold Evidence": [
        "question_id",
        "evidence_id",
        "candidate_document_id",
        "candidate_chunk_ids",
        "candidate_source_page",
        "verified_document_id",
        "verified_chunk_id",
        "verified_source_page",
        "verified_supporting_passage",
        "candidate_passage_unverified",
        "facts_supported",
        "human_verification_status",
        "reviewer_comments",
    ],
    "Retrieval Review": [
        "question_id",
        "anonymous_system_id",
        "attempt",
        "candidate_rank",
        "retrieved_document",
        "chunk_id",
        "pdf_page",
        "retrieved_passage",
        "relevance_0_to_3",
        "evidence_completeness",
        "reviewer_comments",
    ],
    "Answer Review": [
        "question_id",
        "anonymous_system_id",
        "attempt",
        "actual_generated_answer",
        "answer_relevance_0_to_4",
        "factual_correctness_0_to_4",
        "completeness_0_to_4",
        "evidence_faithfulness_0_to_4",
        "appropriate_abstention",
        "reviewed_required_fact_ids",
        "covered_required_fact_ids",
        "reviewed_essential_fact_ids",
        "covered_essential_fact_ids",
        "reviewer_comments",
    ],
    "Citation Review": [
        "question_id",
        "anonymous_system_id",
        "attempt",
        "original_question",
        "actual_generated_answer",
        "generated_claim",
        "citation_identifier",
        "referenced_source",
        "referenced_passage",
        "claim_support_label",
        "reviewer_comments",
    ],
    "Failure Analysis": [
        "question_id",
        "anonymous_system_id",
        "attempt",
        "observed_failure",
        "suspected_stage",
        "confirmed_failure_category",
        "supporting_diagnostic_evidence",
        "recommended_investigation",
    ],
    "Dashboard": ["metric", "numerator", "denominator", "value", "status", "notes"],
}


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_review_package(
    dataset_path: Path,
    output_dir: Path,
    *,
    source_resolution_path: Path | None = None,
    proposed_splits_path: Path | None = None,
) -> int:
    """Write an 11-table CSV equivalent without a new Excel dependency."""
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    cases = payload.get("cases") if isinstance(payload, dict) else None
    if not isinstance(cases, list):
        raise ValueError("validated dataset must contain a cases array")
    private_root = (ROOT / "evaluation" / "results" / "local-private").resolve()
    if private_root not in output_dir.resolve().parents:
        raise ValueError(
            "populated review materials must stay inside the Git-ignored local-private directory"
        )
    source_map: dict[str, dict[str, Any]] = {}
    if source_resolution_path and source_resolution_path.is_file():
        source_data = json.loads(source_resolution_path.read_text(encoding="utf-8-sig"))
        source_map = {item["evidence_id"]: item for item in source_data.get("references", [])}
    proposed_map: dict[str, str] = {}
    if proposed_splits_path and proposed_splits_path.is_file():
        proposal = json.loads(proposed_splits_path.read_text(encoding="utf-8-sig"))
        proposed_map = {item["question_id"]: item["proposed_split"] for item in proposal}
    output_dir.mkdir(parents=True, exist_ok=True)

    instructions = [
        {
            "section": "Workflow",
            "instruction": (
                "First read Questions.csv only. Inspect the original PDF independently and "
                "record your own facts and passages before opening Gold_Facts.csv or "
                "Reference_Answers.csv."
            ),
        },
        {
            "section": "Evidence review",
            "instruction": (
                "After the independent source pass, compare candidate IDs/pages in "
                "Source_Resolution.csv, fill verified IDs/page/passage in Gold_Evidence.csv, "
                "and label claim support."
            ),
        },
        {
            "section": "Answer review",
            "instruction": (
                "Only after evidence and required facts are reviewed, open "
                "Reference_Answers.csv and compare the candidate answer against your "
                "independent source record."
            ),
        },
        {
            "section": "Candidate data",
            "instruction": (
                "Candidate reference answers and evidence labels are unverified proposals, "
                "not gold."
            ),
        },
        {
            "section": "Evidence",
            "instruction": (
                "Verify against the original source PDF. Record physical PDF page separately "
                "from printed page."
            ),
        },
        {
            "section": "Uncertainty",
            "instruction": (
                "Use UNVERIFIABLE or PENDING_REVIEW when a page, passage, formula, or claim "
                "cannot be confirmed."
            ),
        },
        {
            "section": "Scoring",
            "instruction": (
                "Use only the scale named in each column. Leave unreviewed scores blank; "
                "never encode missing labels as zero."
            ),
        },
        {
            "section": "Disagreement",
            "instruction": (
                "Keep reviewer annotations; disagreements require a second reviewer or "
                "documented adjudication."
            ),
        },
        {
            "section": "Privacy",
            "instruction": (
                "Keep this package and all source excerpts inside the Git-ignored "
                "local-private directory."
            ),
        },
        {
            "section": "Blinding",
            "instruction": (
                "Do not open the separate pilot answer package until independent gold facts "
                "and evidence are reviewed."
            ),
        },
    ]
    _write_csv(output_dir / "Instructions.csv", ["section", "instruction"], instructions)

    question_rows = []
    answer_rows = []
    fact_rows = []
    evidence_rows = []
    gold_rows = []
    for case in cases:
        question_id = case["question_id"]
        source = case.get("source_record", {})
        question_rows.append(
            {
                "question_id": question_id,
                "question": case.get("question"),
                "source_category": case.get("source_category"),
                "difficulty": source.get("difficulty"),
                "language": source.get("language"),
                "original_split": case.get("source_dataset_split"),
                "proposed_split": proposed_map.get(question_id, case.get("source_dataset_split")),
                "candidate_answerability": case.get("source_expected_answerability"),
                "answerability_verified_in_source": source.get("answerability_verified"),
                "verified_answerability": "",
                "review_status": "",
                "reviewer_comments": "",
            }
        )
        answer_rows.append(
            {
                "question_id": question_id,
                "candidate_reference_answer": case.get("reference_answer"),
                "candidate_verification_status": "CANDIDATE_UNVERIFIED",
                "verification_status": "",
                "human_corrected_reference_answer": "",
                "reviewer": "",
                "review_comments": "",
            }
        )
        for field, essentiality in (
            ("required_facts", "essential"),
            ("optional_facts", "optional"),
        ):
            for fact in case.get(field, []) or []:
                fact_rows.append(
                    {
                        "question_id": question_id,
                        "fact_id": fact.get("fact_id") if isinstance(fact, dict) else "",
                        "candidate_fact": fact.get("fact") if isinstance(fact, dict) else str(fact),
                        "candidate_essential_or_optional": essentiality,
                        "human_required_or_optional": "",
                        "human_essential_or_optional": "",
                        "supporting_evidence_ids": json.dumps(
                            fact.get("supported_by_evidence_ids", []), ensure_ascii=False
                        )
                        if isinstance(fact, dict)
                        else "[]",
                        "human_verification_status": "",
                        "corrected_fact": "",
                        "reviewer_comments": "",
                    }
                )
        for candidate in case.get("gold_evidence_candidates", []) or []:
            resolution = source_map.get(candidate.get("evidence_id"), {})
            documents = resolution.get("document_matches", [])
            matched = documents[0] if len(documents) == 1 else {}
            evidence_rows.append(
                {
                    "question_id": question_id,
                    "evidence_id": candidate.get("evidence_id"),
                    "candidate_source_title": candidate.get("document_title"),
                    "matched_source_filename": matched.get("source_filename"),
                    "document_id": matched.get("document_id"),
                    "candidate_physical_pdf_page": candidate.get("physical_pdf_page"),
                    "printed_page_where_verified": "; ".join(
                        resolution.get("matched_printed_page_labels", [])
                    ),
                    "candidate_chunk_ids": json.dumps(
                        resolution.get("matched_chunk_ids", []), ensure_ascii=False
                    ),
                    "matching_method": resolution.get("matching_method"),
                    "resolution_status": resolution.get("resolution_status", "PENDING"),
                    "candidate_passage_match": resolution.get("candidate_passage_match"),
                    "human_review_status": "HUMAN_REVIEW_REQUIRED",
                }
            )
            gold_rows.append(
                {
                    "question_id": question_id,
                    "evidence_id": candidate.get("evidence_id"),
                    "candidate_document_id": matched.get("document_id"),
                    "candidate_chunk_ids": json.dumps(
                        resolution.get("matched_chunk_ids", []), ensure_ascii=False
                    ),
                    "candidate_source_page": candidate.get("physical_pdf_page"),
                    "verified_document_id": "",
                    "verified_chunk_id": "",
                    "verified_source_page": "",
                    "verified_supporting_passage": "",
                    "candidate_passage_unverified": candidate.get("supporting_passage") or "",
                    "facts_supported": json.dumps(
                        candidate.get("supports_fact_ids", []), ensure_ascii=False
                    ),
                    "human_verification_status": "",
                    "reviewer_comments": "",
                }
            )

    _write_csv(output_dir / "Questions.csv", REVIEW_PACKAGE_SHEETS["Questions"], question_rows)
    _write_csv(
        output_dir / "Reference_Answers.csv",
        REVIEW_PACKAGE_SHEETS["Reference Answers"],
        answer_rows,
    )
    _write_csv(output_dir / "Gold_Facts.csv", REVIEW_PACKAGE_SHEETS["Gold Facts"], fact_rows)
    _write_csv(
        output_dir / "Source_Resolution.csv",
        REVIEW_PACKAGE_SHEETS["Source Resolution"],
        evidence_rows,
    )
    _write_csv(output_dir / "Gold_Evidence.csv", REVIEW_PACKAGE_SHEETS["Gold Evidence"], gold_rows)
    for name in ("Retrieval Review", "Answer Review", "Citation Review", "Failure Analysis"):
        _write_csv(output_dir / (name.replace(" ", "_") + ".csv"), REVIEW_PACKAGE_SHEETS[name], [])
    dashboard = [
        {
            "metric": name,
            "numerator": "",
            "denominator": "",
            "value": "",
            "status": "PENDING_HUMAN_REVIEW",
            "notes": note,
        }
        for name, note in (
            ("reviewed_question_count", "Count reviewed rows; blank is not zero."),
            ("answer_relevance", "Human 0–4 scores; report reviewed denominator."),
            ("factual_correctness", "Human 0–4 scores; report reviewed denominator."),
            (
                "evidence_faithfulness",
                "Human 0–4 scores; structural citation validity is separate.",
            ),
            (
                "precision_at_k",
                "Computed only for queries with relevance labels for every returned top-K item.",
            ),
            ("mrr_at_k", "Computed only for fully judged returned top-K lists."),
            ("ndcg_at_k", "Requires graded relevance labels for every returned top-K item."),
            ("recall_at_k", "Exact chunk-ID match against the human-verified evidence pool."),
            (
                "required_fact_coverage",
                "Only explicit covered/reviewed fact IDs with human-supported facts count.",
            ),
            (
                "essential_fact_coverage",
                "Requires reviewers to mark essential facts and assess them per answer.",
            ),
            (
                "citation_support_rate",
                "Requires claim-level human citation labels; structural validation is separate.",
            ),
            (
                "unsupported_claim_rate",
                "Counts unsupported and contradicted claims among evaluable labels.",
            ),
            (
                "false_abstention_rate",
                "Requires verified answerability and an executed answer record.",
            ),
            ("appropriate_abstention_rate", "Uses only explicit human labels in Answer Review."),
        )
    ]
    _write_csv(output_dir / "Dashboard.csv", REVIEW_PACKAGE_SHEETS["Dashboard"], dashboard)
    readme = "\n".join(
        [
            "# Local benchmark review package",
            "",
            "This is an 11-table CSV equivalent because openpyxl is not installed. No new "
            "dependency was added. The CSVs can be opened in Excel. Begin with Questions.csv; "
            "independently "
            "inspect the original PDF and record facts/passages before opening Gold_Facts.csv, "
            "Source_Resolution.csv, or Reference_Answers.csv.",
            "",
            "Candidate answers and evidence remain unverified. Review these materials before "
            "opening the separate blinded pilot output package. Keep this folder private and "
            "Git-ignored.",
            "",
            "In Gold_Facts.csv, record support status, human_required_or_optional (required, "
            "optional, or unresolved), and human_essential_or_optional (essential, nonessential, "
            "or unresolved) "
            "separately from the candidate classification.",
            "",
            "For each answer, put semicolon-separated fact IDs in the reviewed and covered "
            "columns; "
            "only facts with human SUPPORTED status and the corresponding human classification are "
            "scored. Keep covered IDs a subset of reviewed IDs.",
            "",
            "Citation rows must include the anonymous system ID and attempt number. Blank or "
            "unjudged retrieval items are excluded from rank metrics; Precision/MRR/nDCG require "
            "every returned "
            "top-K item to be judged.",
            "",
            "Import annotations with: python -X utf8 -m evaluation.benchmarks.annotation_import "
            "<review-dir> --dataset <normalized-dataset.json> --output <reviewed-dataset.json>.",
            "",
            "Calculate metrics with: python -X utf8 -m evaluation.benchmarks.metrics --dataset "
            "<reviewed-dataset.json> --results <pilot/results.jsonl> --system-map "
            "<pilot/system_id_map.json> --output <pilot/metrics_after_review.json>.",
            "",
        ]
    )
    (output_dir / "README.md").write_text(readme, encoding="utf-8")
    return len(cases)


def export_template(source: Path, destination: Path) -> int:
    payload = json.loads(source.read_text(encoding="utf-8"))
    cases = payload.get("cases") if isinstance(payload, dict) else None
    if not isinstance(cases, list):
        raise ValueError("validated dataset must contain a cases array")
    fields = ["question_id", "question", "category", "difficulty", "language", "split"]
    fields += ["candidate_evidence_ids", *REVIEW_FIELDS]
    with destination.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for case in cases:
            references = case.get("gold_evidence_candidates", [])
            candidate_ids = [
                item.get("chunk_id") or item.get("document_id")
                for item in references
                if isinstance(item, dict)
            ]
            row = {key: case.get(key, "") for key in fields[:6]}
            row["candidate_evidence_ids"] = json.dumps(candidate_ids, ensure_ascii=False)
            row.update({key: "" for key in REVIEW_FIELDS})
            writer.writerow(row)
    return len(cases)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--package-dir", type=Path)
    parser.add_argument("--source-resolution", type=Path)
    parser.add_argument("--proposed-splits", type=Path)
    args = parser.parse_args()
    if args.package_dir:
        count = export_review_package(
            args.dataset,
            args.package_dir,
            source_resolution_path=args.source_resolution,
            proposed_splits_path=args.proposed_splits,
        )
        print(f"wrote {count} questions to the private CSV review package")
    elif args.output:
        count = export_template(args.dataset, args.output)
        print(f"wrote {count} rows with blank human-review fields")
    else:
        parser.error("provide --output or --package-dir")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
