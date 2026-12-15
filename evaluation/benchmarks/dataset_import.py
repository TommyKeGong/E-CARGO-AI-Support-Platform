"""Validate and normalize reviewed benchmark candidates without treating labels as truth."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = "1.0"
CATEGORY_CATALOG = ROOT / "evaluation" / "benchmarks" / "category_catalog.json"
HISTORICAL_CASES = ROOT / "evaluation" / "reliability" / "cross_mode_matrix.jsonl"
SPLITS = {"development", "pilot", "held_out"}
ANSWERABILITY = {"answerable", "partially_answerable", "unanswerable", "pending"}
REVIEW_STATES = {
    "candidate",
    "needs_review",
    "human_verified",
    "domain_expert_approved",
    "unresolved",
}
EVIDENCE_STATES = {
    "pending",
    "candidate_unverified",
    "human_verified",
    "domain_expert_approved",
    "unresolved",
}
LIST_FIELDS = {
    "target_concepts",
    "requested_aspects",
    "required_facts",
    "gold_evidence_candidates",
    "common_mistakes",
}
ALIASES = {"question_id": "test_id", "question": "query"}

SOURCE_CATEGORY_MAP = {
    "Fundamental Definitions": "definition",
    "Goals and Theoretical Objectives": "general",
    "Advantages, Limitations, and Critical Analysis": "comparison_reasoning",
    "Mathematical Formulations and Constraints": "mathematical",
    "Examples and Practical Applications": "literature_research",
    "Conceptual and Cross-Method Comparisons": "comparison",
    "Source-Specific Knowledge": "literature_research",
    "Insufficient-Evidence and Unanswerable Questions": "insufficient_evidence",
}
SOURCE_ANSWERABILITY_MAP = {
    "ANSWERABLE": "answerable",
    "PARTIALLY_ANSWERABLE": "partially_answerable",
    "UNANSWERABLE": "unanswerable",
    "UNCERTAIN": "pending",
}


def normalize_ecargo_candidate_dataset(
    payload: dict[str, Any],
    *,
    source_hashes: dict[str, str],
) -> dict[str, Any]:
    """Map the supplied E-CARGO candidate set onto the existing private import contract.

    Original candidate fields are retained in ``source_record``. This transformation
    never promotes source labels, answers, evidence, or human-review claims to verified.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("questions"), list):
        raise DatasetValidationError(["source dataset must contain a questions array"])
    if not isinstance(payload.get("benchmark_version"), str):
        raise DatasetValidationError(["source dataset is missing benchmark_version"])
    questions = payload["questions"]
    records: list[dict[str, Any]] = []
    issues: list[str] = []
    split_map = {"development": "development", "pilot": "pilot", "heldout_test": "held_out"}
    difficulty_map = {
        "basic": "introductory",
        "intermediate": "intermediate",
        "advanced": "advanced",
    }

    for index, source in enumerate(questions, start=1):
        if not isinstance(source, dict):
            issues.append(f"record {index}: expected an object")
            continue
        required = (
            "question_id",
            "question",
            "category",
            "difficulty",
            "language",
            "dataset_split",
            "expected_answerability",
            "reference_answer",
            "required_facts",
            "gold_evidence_candidates",
            "evidence_verification_status",
            "human_review_status",
        )
        missing = [field for field in required if field not in source]
        if missing:
            issues.append(f"record {index}: missing source fields {','.join(missing)}")
            continue
        category = source.get("category")
        if category not in SOURCE_CATEGORY_MAP:
            issues.append(f"record {index}: unsupported source category")
            continue
        split = source.get("dataset_split")
        if split not in split_map:
            issues.append(f"record {index}: unsupported source dataset_split")
            continue
        difficulty = str(source.get("difficulty", "")).casefold()
        if difficulty not in difficulty_map:
            issues.append(f"record {index}: unsupported source difficulty")
            continue
        language = str(source.get("language", "")).upper()
        if language not in {"EN", "ZH"}:
            issues.append(f"record {index}: unsupported source language")
            continue
        answerability = source.get("expected_answerability")
        if answerability not in SOURCE_ANSWERABILITY_MAP:
            issues.append(f"record {index}: unsupported source expected_answerability")
            continue
        evidence_candidates = source.get("gold_evidence_candidates")
        if not isinstance(evidence_candidates, list):
            issues.append(f"record {index}: gold_evidence_candidates must be an array")
            continue
        normalized = dict(source)
        normalized.update(
            {
                "source_record": json.loads(json.dumps(source, ensure_ascii=False)),
                "source_category": category,
                "source_dataset_split": split,
                "source_expected_answerability": answerability,
                "source_answerability_verified": source.get("answerability_verified"),
                "category": SOURCE_CATEGORY_MAP[category],
                "difficulty": difficulty_map[difficulty],
                "language": language.lower(),
                "split": split_map[split],
                "expected_answerability": SOURCE_ANSWERABILITY_MAP[answerability],
                "human_review_status": "candidate",
                "reference_answer_status": "candidate_unverified",
                "evidence_verification_status": "candidate_unverified",
                "gold_evidence_candidates": [],
            }
        )
        for ref_index, ref in enumerate(evidence_candidates, start=1):
            if not isinstance(ref, dict):
                issues.append(f"record {index}: evidence candidate {ref_index} must be an object")
                continue
            candidate = dict(ref)
            page = candidate.get("physical_pdf_page")
            if page is not None and (
                isinstance(page, bool) or not isinstance(page, int) or page < 1
            ):
                issues.append(
                    f"record {index}: evidence candidate {ref_index} has invalid physical page"
                )
            candidate["pdf_page_number"] = page
            candidate["corpus_match_status"] = "pending_corpus_match"
            normalized["gold_evidence_candidates"].append(candidate)
        records.append(normalized)

    if issues:
        raise DatasetValidationError(issues)
    result = validate_dataset(records)
    result["dataset_version"] = payload["benchmark_version"]
    result["source_validation_status"] = payload.get("validation_status")
    result["source_scope"] = payload.get("source_scope")
    result["source_hashes"] = dict(source_hashes)
    result["dataset_status"] = "candidate_import_unreviewed"
    return result


class DatasetValidationError(ValueError):
    def __init__(self, issues: list[str]) -> None:
        self.issues = issues
        super().__init__("; ".join(issues))


def normalize_question(value: str) -> str:
    return " ".join(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE))


def _load_json_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        records = []
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                raise DatasetValidationError([f"line {number}: invalid JSON record"]) from error
            records.append(item)
        return records
    if isinstance(payload, dict):
        payload = payload.get("cases", payload.get("questions"))
    if not isinstance(payload, list):
        raise DatasetValidationError(["JSON input must be an array or contain a cases array"])
    return payload


def _parse_csv_value(field: str, value: str) -> Any:
    if field in LIST_FIELDS or field == "source_metadata":
        if not value.strip():
            return [] if field in LIST_FIELDS else {}
        try:
            return json.loads(value)
        except json.JSONDecodeError as error:
            raise DatasetValidationError([f"CSV field {field} must contain valid JSON"]) from error
    if field == "expected_answerability" and not value.strip():
        return "pending"
    return value


def load_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.casefold() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return [
                {key: _parse_csv_value(key, value or "") for key, value in row.items()}
                for row in csv.DictReader(stream)
            ]
    if path.suffix.casefold() in {".json", ".jsonl"}:
        return _load_json_records(path)
    raise DatasetValidationError(["input must be .json, .jsonl, or .csv"])


def load_corpus_index(path: Path | None) -> tuple[set[str], dict[str, tuple[str, int]]]:
    if path is None:
        return set(), {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    documents = payload.get("documents") if isinstance(payload, dict) else None
    if not isinstance(documents, list):
        raise DatasetValidationError(["corpus index must contain a documents array"])
    document_ids: set[str] = set()
    chunks: dict[str, tuple[str, int]] = {}
    for document in documents:
        if not isinstance(document, dict) or not isinstance(document.get("document_id"), str):
            raise DatasetValidationError(["corpus index contains an invalid document record"])
        document_id = document["document_id"]
        document_ids.add(document_id)
        raw_chunks = document.get("chunks", [])
        if not isinstance(raw_chunks, list):
            raise DatasetValidationError([f"corpus index chunks are invalid for {document_id}"])
        for chunk in raw_chunks:
            if (
                isinstance(chunk, dict)
                and isinstance(chunk.get("chunk_id"), str)
                and isinstance(chunk.get("pdf_page_number"), int)
                and not isinstance(chunk.get("pdf_page_number"), bool)
            ):
                chunks[chunk["chunk_id"]] = (document_id, chunk["pdf_page_number"])
    return document_ids, chunks


def _evidence_reference(value: Any) -> tuple[str | None, str | None, int | None]:
    if isinstance(value, str) and value.strip():
        return None, value.strip(), None
    if isinstance(value, dict):
        document_id = value.get("document_id")
        chunk_id = value.get("chunk_id")
        page = value.get("pdf_page_number")
        if page is not None and (isinstance(page, bool) or not isinstance(page, int) or page < 1):
            return None, None, None
        if document_id is not None and not isinstance(document_id, str):
            return None, None, None
        if chunk_id is not None and not isinstance(chunk_id, str):
            return None, None, None
        candidate_id = value.get("evidence_id")
        has_candidate_source = (
            isinstance(candidate_id, str)
            and bool(candidate_id.strip())
            and (isinstance(value.get("document_title"), str) or page is not None)
        )
        if not chunk_id and not document_id and not has_candidate_source:
            return None, None, None
        return document_id, chunk_id, page
    return None, None, None


def _near_duplicate(left: str, right: str) -> bool:
    left_terms = set(normalize_question(left).split())
    right_terms = set(normalize_question(right).split())
    if not left_terms or not right_terms:
        return False
    return len(left_terms & right_terms) / len(left_terms | right_terms) >= 0.82


def _historical_questions(path: Path) -> list[str]:
    questions = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = json.loads(line)
            if isinstance(item.get("query"), str):
                questions.append(item["query"])
    return questions


def validate_dataset(
    records: list[dict[str, Any]],
    *,
    corpus_index: Path | None = None,
    historical_cases: Path = HISTORICAL_CASES,
    category_catalog: Path = CATEGORY_CATALOG,
) -> dict[str, Any]:
    catalog = json.loads(category_catalog.read_text(encoding="utf-8"))
    allowed_categories = set(catalog["categories"])
    document_ids, chunks = load_corpus_index(corpus_index)
    historical = _historical_questions(historical_cases)
    issues: list[str] = []
    output: list[dict[str, Any]] = []
    ids: set[str] = set()
    questions: dict[str, tuple[str, str]] = {}
    topic_splits: dict[str, str] = {}

    for index, raw in enumerate(records, start=1):
        if not isinstance(raw, dict):
            issues.append(f"record {index}: expected an object")
            continue
        record = dict(raw)
        for canonical, legacy in ALIASES.items():
            if canonical not in record and legacy in record:
                record[canonical] = record[legacy]
        required = ("question_id", "question", "category", "difficulty", "language", "split")
        missing = [key for key in required if record.get(key) in (None, "")]
        if missing:
            issues.append(f"record {index}: missing required fields {','.join(missing)}")
            continue
        question_id, question = record["question_id"], record["question"]
        if not isinstance(question_id, str) or not question_id.strip():
            issues.append(f"record {index}: invalid question_id")
            continue
        if not isinstance(question, str) or not question.strip():
            issues.append(f"record {index}: invalid question")
            continue
        if question_id in ids:
            issues.append(f"record {index}: duplicate question_id {question_id}")
        ids.add(question_id)
        normalized = normalize_question(question)
        if normalized in questions:
            issues.append(f"record {index}: duplicate question text")
        else:
            questions[normalized] = (record["split"], question_id)
        category = str(record["category"]).strip()
        if category not in allowed_categories:
            issues.append(f"record {index}: invalid category {category}")
        split = str(record["split"]).strip()
        if split not in SPLITS:
            issues.append(f"record {index}: invalid split {split}")
        answerability = record.get("expected_answerability", "pending")
        if answerability not in ANSWERABILITY:
            issues.append(f"record {index}: invalid expected_answerability")
        review_status = record.get("human_review_status", "candidate")
        if review_status not in REVIEW_STATES:
            issues.append(f"record {index}: invalid human_review_status")
        for field in LIST_FIELDS:
            value = record.get(field, [])
            if not isinstance(value, list):
                issues.append(f"record {index}: {field} must be an array")
                record[field] = []
        metadata = record.get("source_metadata", {})
        if not isinstance(metadata, dict):
            issues.append(f"record {index}: source_metadata must be an object")
            metadata = {}
        for page_key in ("pdf_page_number", "source_pdf_page"):
            page_value = metadata.get(page_key)
            if page_value is not None and (
                isinstance(page_value, bool) or not isinstance(page_value, int) or page_value < 1
            ):
                issues.append(f"record {index}: invalid {page_key} in source_metadata")
        evidence_status = record.get("evidence_verification_status", "pending")
        if evidence_status not in EVIDENCE_STATES:
            issues.append(f"record {index}: invalid evidence_verification_status")
        if evidence_status in {"human_verified", "domain_expert_approved"} and corpus_index is None:
            issues.append(f"record {index}: verified evidence requires a corpus index")
        topic_group = record.get("topic_group")
        if isinstance(topic_group, str) and topic_group.strip():
            prior_split = topic_splits.setdefault(topic_group, split)
            if prior_split != split:
                issues.append(f"record {index}: topic group crosses dataset splits")
        refs = record.get("gold_evidence_candidates", [])
        if isinstance(refs, list):
            normalized_refs = []
            for ref in refs:
                document_id, chunk_id, page = _evidence_reference(ref)
                is_candidate_source_ref = (
                    isinstance(ref, dict)
                    and isinstance(ref.get("evidence_id"), str)
                    and bool(ref.get("evidence_id", "").strip())
                )
                if document_id is None and chunk_id is None and not is_candidate_source_ref:
                    issues.append(f"record {index}: invalid gold evidence reference")
                    continue
                normalized_ref: dict[str, Any] = (
                    dict(ref)
                    if isinstance(ref, dict) and isinstance(ref.get("evidence_id"), str)
                    else {}
                )
                if document_id:
                    normalized_ref["document_id"] = document_id
                if chunk_id:
                    normalized_ref["chunk_id"] = chunk_id
                if page is not None:
                    normalized_ref["pdf_page_number"] = page
                if corpus_index is not None:
                    if document_id and document_id not in document_ids:
                        issues.append(f"record {index}: unresolved document reference")
                    if chunk_id:
                        resolved = chunks.get(chunk_id)
                        if resolved is None:
                            issues.append(f"record {index}: unresolved chunk reference")
                        elif document_id and document_id != resolved[0]:
                            issues.append(f"record {index}: chunk does not belong to document")
                        elif page is not None and page != resolved[1]:
                            issues.append(f"record {index}: source page does not match corpus")
                        else:
                            normalized_ref.setdefault("document_id", resolved[0])
                            normalized_ref.setdefault("pdf_page_number", resolved[1])
                            normalized_ref["corpus_match_status"] = "matched_candidate"
                else:
                    normalized_ref["corpus_match_status"] = "pending_corpus_match"
                normalized_refs.append(normalized_ref)
            record["gold_evidence_candidates"] = normalized_refs
        if split == "held_out":
            if any(normalize_question(old) == normalized for old in historical):
                issues.append(
                    f"record {index}: held-out question matches a historical regression case"
                )
            if any(_near_duplicate(question, old) for old in historical):
                issues.append(
                    f"record {index}: possible held-out overlap with historical questions"
                )
        for other_split, other_id in questions.values():
            if other_split != split and other_id != question_id:
                other_question = next(
                    (item["question"] for item in output if item["question_id"] == other_id), None
                )
                if other_question and _near_duplicate(question, other_question):
                    issues.append(f"record {index}: possible near-duplicate leakage across splits")
                    break
        reference_answer = record.get("reference_answer")
        answer_status = record.get("reference_answer_status", "candidate_unverified")
        if answer_status not in {
            "candidate_unverified",
            "human_verified",
            "domain_expert_approved",
        }:
            issues.append(f"record {index}: invalid reference_answer_status")
        if answer_status == "human_verified" and review_status not in {
            "human_verified",
            "domain_expert_approved",
        }:
            issues.append(f"record {index}: verified answer conflicts with human review status")
        if answer_status == "domain_expert_approved" and review_status != "domain_expert_approved":
            issues.append(f"record {index}: expert-approved answer lacks matching review status")
        record["reference_answer_status"] = answer_status
        record["evidence_verification_status"] = evidence_status
        record["source_metadata"] = metadata
        record["human_review_status"] = review_status
        record["expected_answerability"] = answerability
        record["question_id"] = question_id.strip()
        record["question"] = question.strip()
        record["category"] = category
        record["split"] = split
        if reference_answer and answer_status == "candidate_unverified":
            record["reference_answer_status"] = "candidate_unverified"
        output.append(record)

    if issues:
        raise DatasetValidationError(issues)
    return {
        "schema_version": SCHEMA_VERSION,
        "dataset_status": "candidate_import_unreviewed",
        "cases": output,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--corpus-index", type=Path)
    parser.add_argument("--reference-markdown", type=Path)
    args = parser.parse_args()
    try:
        raw_text = args.input.read_text(encoding="utf-8-sig")
        raw_payload = json.loads(raw_text)
        if isinstance(raw_payload, dict) and "benchmark_version" in raw_payload:
            if args.reference_markdown is None:
                raise DatasetValidationError(
                    ["external candidate import requires --reference-markdown for provenance"]
                )
            private_root = (ROOT / "evaluation" / "results" / "local-private").resolve()
            output_path = args.output.resolve()
            if private_root not in output_path.parents:
                raise DatasetValidationError(
                    [
                        "candidate benchmark output must be inside the "
                        "Git-ignored local-private directory"
                    ]
                )
            if not args.reference_markdown.is_file():
                raise DatasetValidationError(["reference Markdown file does not exist"])
            hashes = {
                "json_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
                "markdown_sha256": hashlib.sha256(args.reference_markdown.read_bytes()).hexdigest(),
            }
            result = normalize_ecargo_candidate_dataset(raw_payload, source_hashes=hashes)
        else:
            result = validate_dataset(load_records(args.input), corpus_index=args.corpus_index)
    except (DatasetValidationError, OSError, json.JSONDecodeError, KeyError) as error:
        issues = error.issues if isinstance(error, DatasetValidationError) else [str(error)]
        for issue in issues:
            print(issue, file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"validated {len(result['cases'])} candidate records; review status preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
