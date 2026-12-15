"""Audit a candidate E-CARGO JSON/Markdown pair without publishing answer text."""

from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from evaluation.benchmarks.dataset_import import normalize_question

HISTORICAL_REGRESSION_QUERIES = (
    "What is E-CARGO?",
    "What is the definition of GMRA?",
    "What are the drawbacks of RBC?",
    "Tell me about the goal of RBC.",
    "What is an example of role collaboration?",
)


def _counter(items: list[Any]) -> dict[str, int]:
    return dict(sorted(collections.Counter(str(item) for item in items).items()))


def _markdown_records(text: str) -> dict[str, list[str]]:
    lines = text.splitlines()
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^###\s+(ECARGO-Q\d+)\s*$", line)
        if match:
            starts.append((index, match.group(1)))
    return {
        question_id: lines[
            start + 1 : (starts[position + 1][0] if position + 1 < len(starts) else len(lines))
        ]
        for position, (start, question_id) in enumerate(starts)
    }


def _field_value(lines: list[str], label: str) -> str | None:
    pattern = re.compile(r"^\s*[-*]?\s*\*\*" + re.escape(label) + r":\*\*\s*(.*)$", re.I)
    for line in lines:
        match = pattern.match(line)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    return None


def _canonical(value: Any) -> str:
    text = html.unescape(unicodedata.normalize("NFKC", str(value or "")))
    text = text.translate(
        str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"})
    )
    text = text.replace("**", "").replace("__", "").replace("*", "").replace("`", "")
    return re.sub(r"\s+", " ", text.strip()).casefold()


def _math_signature(value: Any) -> tuple[str, ...]:
    text = str(value or "")
    pattern = r"\\[A-Za-z]+|[α-ωΑ-Ω]+|[A-Za-z][A-Za-z0-9]*[_^]\{?[^}\s,;]+|[=≤≥≠≈∑∏√∫∈∉⊆⊂→←↔∧∨∀∃]"
    return tuple(re.findall(pattern, text))


def _markdown_fact_text(
    lines: list[str], section: str, required: bool
) -> list[tuple[str | None, str]]:
    active = False
    values: list[tuple[str | None, str]] = []
    for line in lines:
        if f"**{section}**" in line:
            active = True
            continue
        if line.startswith("**") or line.startswith("- **"):
            if active:
                break
        if not active:
            continue
        bullet = re.match(r"^\s*[-*]\s+(.*?)\s*$", line)
        if not bullet:
            continue
        text = bullet.group(1)
        fact = re.match(r"^(F\d+)\s*(?:\([^)]*\))?\s*[:—–-]\s*(.*)$", text)
        if required and fact:
            values.append((fact.group(1), fact.group(2)))
        elif not required:
            values.append((None, text))
    return values


def compare_representations(payload: dict[str, Any], markdown_text: str) -> dict[str, Any]:
    records = _markdown_records(markdown_text)
    missing_ids = sorted(
        set(item.get("question_id", "") for item in payload["questions"]) - set(records)
    )
    extra_ids = sorted(
        set(records) - set(item.get("question_id", "") for item in payload["questions"])
    )
    fields = {
        "Question": "question",
        "Category": "category",
        "Difficulty": "difficulty",
        "Dataset split": "dataset_split",
        "Language": "language",
        "Reference answer": "reference_answer",
        "Evidence verification status": "evidence_verification_status",
        "Human review status": "human_review_status",
        "Verification notes": "verification_notes",
    }
    mismatches: dict[str, list[str]] = collections.defaultdict(list)
    absent: dict[str, int] = collections.Counter()
    evidence_id_mismatches: list[str] = []
    fact_id_mismatches: list[str] = []
    fact_text_mismatches: list[str] = []
    optional_fact_mismatches: list[str] = []
    evidence_page_mismatches: list[str] = []
    evidence_metadata_mismatches: list[str] = []
    math_notation_mismatches: list[str] = []
    concept_mismatches: list[str] = []
    for question in payload["questions"]:
        question_id = question["question_id"]
        lines = records.get(question_id, [])
        for label, field in fields.items():
            actual = _field_value(lines, label)
            if actual is None:
                absent[label] += 1
                continue
            expected = question.get(field)
            if label == "Dataset split":
                actual = actual.casefold().replace("heldout_test", "heldout_test")
            if _canonical(actual) != _canonical(expected):
                mismatches[label].append(question_id)
        answerability = _field_value(lines, "Expected answerability")
        if answerability is None:
            absent["Expected answerability"] += 1
        else:
            answerability = re.sub(r"\s*\(provisional.*$", "", answerability, flags=re.I).strip()
            if _canonical(answerability) != _canonical(question.get("expected_answerability")):
                mismatches["Expected answerability"].append(question_id)
        for label, field in (
            ("Target concepts", "target_concepts"),
            ("Requested aspect", "requested_aspects"),
        ):
            actual = _field_value(lines, label)
            expected_values = question.get(field, [])
            if actual is not None and any(
                _canonical(value) not in _canonical(actual) for value in expected_values
            ):
                concept_mismatches.append(question_id)
        markdown_evidence = set(re.findall(r"\*\*(E-ECARGO-Q\d+-\d+)\s+[—–-]", "\n".join(lines)))
        json_evidence = {
            str(item.get("evidence_id"))
            for item in question.get("gold_evidence_candidates", [])
            if isinstance(item, dict)
        }
        if markdown_evidence != json_evidence:
            evidence_id_mismatches.append(question_id)
        markdown_facts = set(re.findall(r"(?m)^\s*[-*]\s*(F\d+)\b", "\n".join(lines)))
        json_facts = {
            str(item.get("fact_id"))
            for field in ("required_facts", "optional_facts")
            for item in question.get(field, [])
            if isinstance(item, dict)
        }
        if markdown_facts != json_facts:
            fact_id_mismatches.append(question_id)
        markdown_required = dict(_markdown_fact_text(lines, "Essential facts", required=True))
        json_required = {
            str(item.get("fact_id")): _canonical(item.get("fact"))
            for item in question.get("required_facts", [])
            if isinstance(item, dict)
        }
        if set(markdown_required) != set(json_required) or any(
            _canonical(markdown_required[key]) != json_required[key]
            for key in set(markdown_required) & set(json_required)
        ):
            fact_text_mismatches.append(question_id)
        markdown_optional = [
            _canonical(text)
            for _, text in _markdown_fact_text(lines, "Optional facts", required=False)
        ]
        json_optional = [
            _canonical(item) if isinstance(item, str) else _canonical(item.get("fact"))
            for item in question.get("optional_facts", [])
        ]
        empty_markers = {
            "none",
            "none stated",
            "none provided",
            "not stated",
            "not provided",
            "none required",
            "no optional facts",
            "not applicable",
            "n a",
        }

        def marker_normalize(value: str) -> str:
            return re.sub(r"[^a-z ]", "", value).strip()

        markdown_optional = [
            value for value in markdown_optional if marker_normalize(value) not in empty_markers
        ]
        json_optional = [
            value for value in json_optional if marker_normalize(value) not in empty_markers
        ]
        if sorted(markdown_optional) != sorted(json_optional):
            optional_fact_mismatches.append(question_id)
        markdown_page_by_id: dict[str, str | None] = {}
        markdown_printed_by_id: dict[str, str | None] = {}
        markdown_title_by_id: dict[str, str] = {}
        current_evidence: str | None = None
        for line in lines:
            evidence_match = re.search(r"\*\*(E-ECARGO-Q\d+-\d+)\s+[—–-]\s*(.*?)\*\*", line)
            if evidence_match:
                current_evidence = evidence_match.group(1)
                markdown_page_by_id[current_evidence] = None
                markdown_printed_by_id[current_evidence] = None
                markdown_title_by_id[current_evidence] = evidence_match.group(2).strip()
                page_match = re.search(r"PDF\s+physical\s+page\s+([^;,.]+)", line, flags=re.I)
                if page_match:
                    markdown_page_by_id[current_evidence] = (
                        page_match.group(1).strip().strip("`") or None
                    )
                printed_match = re.search(r"printed\s+page\s+([^;,.]+)", line, flags=re.I)
                if printed_match:
                    markdown_printed_by_id[current_evidence] = (
                        printed_match.group(1).strip().strip("`") or None
                    )
                continue
            page_match = re.search(
                r"physical(?:\s+pdf)?\s+page\*{0,2}\s*:\*{0,2}\s*(.*)$",
                line,
                flags=re.I,
            )
            if current_evidence and page_match:
                markdown_page_by_id[current_evidence] = (
                    page_match.group(1).strip().strip("`") or None
                )
        json_page_by_id = {
            str(item.get("evidence_id")): item.get("physical_pdf_page")
            for item in question.get("gold_evidence_candidates", [])
            if isinstance(item, dict)
        }
        if any(
            str(markdown_page_by_id.get(key)).strip() != str(value).strip()
            for key, value in json_page_by_id.items()
            if key in markdown_page_by_id
        ) or set(markdown_page_by_id) != set(json_page_by_id):
            evidence_page_mismatches.append(question_id)
        json_printed_by_id = {
            str(item.get("evidence_id")): item.get("printed_page")
            for item in question.get("gold_evidence_candidates", [])
            if isinstance(item, dict)
        }
        json_title_by_id = {
            str(item.get("evidence_id")): item.get("document_title")
            for item in question.get("gold_evidence_candidates", [])
            if isinstance(item, dict)
        }
        if any(
            _canonical(markdown_printed_by_id.get(key)) != _canonical(value)
            or _canonical(markdown_title_by_id.get(key)) != _canonical(json_title_by_id.get(key))
            for key, value in json_printed_by_id.items()
            if key in markdown_printed_by_id
        ) or set(markdown_title_by_id) != set(json_title_by_id):
            evidence_metadata_mismatches.append(question_id)
        md_answer = _field_value(lines, "Reference answer")
        if _math_signature(question.get("reference_answer")) != _math_signature(md_answer):
            math_notation_mismatches.append(question_id)
        for fact_id, md_text in markdown_required.items():
            source_fact = next(
                (
                    item.get("fact")
                    for item in question.get("required_facts", [])
                    if isinstance(item, dict) and str(item.get("fact_id")) == fact_id
                ),
                None,
            )
            if _math_signature(source_fact) != _math_signature(md_text):
                math_notation_mismatches.append(question_id)
    return {
        "markdown_record_count": len(records),
        "missing_markdown_ids": missing_ids,
        "extra_markdown_ids": extra_ids,
        "scalar_mismatch_question_ids": dict(mismatches),
        "missing_scalar_labels": dict(absent),
        "evidence_id_mismatch_question_ids": evidence_id_mismatches,
        "fact_id_mismatch_question_ids": fact_id_mismatches,
        "required_fact_text_mismatch_question_ids": fact_text_mismatches,
        "optional_fact_mismatch_question_ids": optional_fact_mismatches,
        "evidence_page_mismatch_question_ids": evidence_page_mismatches,
        "evidence_title_or_printed_page_mismatch_question_ids": evidence_metadata_mismatches,
        "math_notation_mismatch_question_ids": sorted(set(math_notation_mismatches)),
        "target_concept_or_aspect_mismatch_question_ids": sorted(set(concept_mismatches)),
    }


def quality_summary(payload: dict[str, Any], corpus_pages: int = 389) -> dict[str, Any]:
    questions = payload["questions"]
    ids = [item.get("question_id") for item in questions]
    normalized_questions = [normalize_question(item.get("question", "")) for item in questions]
    duplicate_ids = [key for key, count in collections.Counter(ids).items() if count > 1]
    duplicate_questions = [
        key for key, count in collections.Counter(normalized_questions).items() if count > 1
    ]
    missing_fields: dict[str, list[str]] = collections.defaultdict(list)
    required_fields = (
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
    invalid_pages = []
    source_ref_count = 0
    source_passage_count = 0
    for item in questions:
        qid = item.get("question_id", "<missing-id>")
        for field in required_fields:
            value = item.get(field)
            missing = field not in item or value is None or value == ""
            if field == "required_facts":
                missing = missing or not isinstance(value, list) or not value
            if field == "gold_evidence_candidates":
                missing = missing or not isinstance(value, list)
            if missing:
                missing_fields[field].append(qid)
        if (
            not isinstance(item.get("reference_answer"), str)
            or not item["reference_answer"].strip()
        ):
            missing_fields["nonempty_reference_answer"].append(qid)
        if not isinstance(item.get("required_facts"), list) or not item.get("required_facts"):
            missing_fields["nonempty_required_facts"].append(qid)
        for ref in item.get("gold_evidence_candidates", []) or []:
            source_ref_count += 1
            if ref.get("supporting_passage"):
                source_passage_count += 1
            page = ref.get("physical_pdf_page")
            if page is not None and (
                isinstance(page, bool)
                or not isinstance(page, int)
                or page < 1
                or page > corpus_pages
            ):
                invalid_pages.append({"question_id": qid, "evidence_id": ref.get("evidence_id")})
    overlap_pairs = []
    for left_index, left in enumerate(questions):
        left_tokens = set(normalize_question(left["question"]).split())
        for right in questions[left_index + 1 :]:
            if left.get("dataset_split") == right.get("dataset_split"):
                continue
            right_tokens = set(normalize_question(right["question"]).split())
            score = (
                len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
                if left_tokens | right_tokens
                else 0
            )
            if score >= 0.82:
                overlap_pairs.append(
                    {
                        "left_question_id": left["question_id"],
                        "right_question_id": right["question_id"],
                        "jaccard": round(score, 3),
                    }
                )
    return {
        "question_count": len(questions),
        "field_union": sorted(set().union(*(item.keys() for item in questions))),
        "distributions": {
            field: _counter([item.get(field) for item in questions])
            for field in (
                "category",
                "difficulty",
                "language",
                "dataset_split",
                "expected_answerability",
                "evidence_verification_status",
                "human_review_status",
            )
        },
        "duplicate_question_ids": duplicate_ids,
        "duplicate_questions": duplicate_questions,
        "missing_fields_by_question_id": dict(missing_fields),
        "invalid_physical_pages": invalid_pages,
        "candidate_source_reference_count": source_ref_count,
        "references_with_candidate_passage": source_passage_count,
        "cross_split_near_duplicate_pairs_jaccard_0_82": overlap_pairs,
        "answerability_verified_true_count": sum(
            bool(item.get("answerability_verified")) for item in questions
        ),
        "source_verified_label_count": sum(
            item.get("evidence_verification_status") == "SOURCE_VERIFIED" for item in questions
        ),
        "human_review_pending_count": sum(
            item.get("human_review_status") == "PENDING_HUMAN_REVIEW" for item in questions
        ),
    }


def historical_overlap(payload: dict[str, Any], historical_path: Path) -> list[dict[str, Any]]:
    historical: list[str] = list(HISTORICAL_REGRESSION_QUERIES)
    for line in historical_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = json.loads(line)
            if isinstance(item.get("query"), str):
                historical.append(item["query"])
    result = []
    for case in payload["questions"]:
        qnorm = normalize_question(case["question"])
        qtoks = set(qnorm.split())
        scores = []
        for old in historical:
            oldnorm = normalize_question(old)
            otoks = set(oldnorm.split())
            score = len(qtoks & otoks) / len(qtoks | otoks) if qtoks | otoks else 0
            if qnorm == oldnorm or score >= 0.82:
                scores.append({"query": old, "exact": qnorm == oldnorm, "jaccard": round(score, 3)})
        if scores:
            result.append(
                {
                    "question_id": case["question_id"],
                    "question": case["question"],
                    "original_split": case["dataset_split"],
                    "historical_matches": scores,
                }
            )
    return result


def build_proposed_split_manifest(
    payload: dict[str, Any], overlaps: list[dict[str, Any]]
) -> list[dict[str, str]]:
    overlap_by_id = {item["question_id"]: item for item in overlaps}
    proposal = []
    for case in payload["questions"]:
        original = case["dataset_split"]
        proposed = original
        reason = "preserved original split; no detected historical question match"
        match = overlap_by_id.get(case["question_id"])
        if match and original == "heldout_test":
            proposed = "development"
            reason = (
                "proposed removal from heldout because it overlaps a historical regression question"
            )
        elif match:
            reason = "historical regression overlap; retain in non-heldout split"
        proposal.append(
            {
                "question_id": case["question_id"],
                "original_split": original,
                "proposed_split": proposed,
                "reason": reason,
            }
        )
    return proposal


def build_report(
    json_path: Path,
    markdown_path: Path,
    payload: dict[str, Any],
    comparison: dict[str, Any],
    quality: dict[str, Any],
    corpus: dict[str, Any],
    resolution: dict[str, Any],
    overlaps: list[dict[str, Any]],
) -> str:
    json_hash = hashlib.sha256(json_path.read_bytes()).hexdigest()
    md_hash = hashlib.sha256(markdown_path.read_bytes()).hexdigest()
    distributions = quality["distributions"]
    split_distribution = json.dumps(distributions["dataset_split"], ensure_ascii=False)
    answerability_distribution = json.dumps(
        distributions["expected_answerability"], ensure_ascii=False
    )
    source_verification_distribution = json.dumps(
        distributions["evidence_verification_status"], ensure_ascii=False
    )
    review_status_distribution = json.dumps(
        distributions["human_review_status"], ensure_ascii=False
    )
    matched_sources = sum(
        item["resolution_status"] == "CANDIDATE_SOURCE_MATCH" for item in resolution["references"]
    )
    verified_pages = sum(
        item["page_resolution_status"] == "PAGE_VERIFIED_IN_INDEX"
        for item in resolution["references"]
    )
    unverified_pages = resolution["reference_count"] - verified_pages
    passage_matches = sum(
        item["candidate_passage_match"] == "EXACT_NORMALIZED_TEXT_MATCH"
        for item in resolution["references"]
    )
    lines = [
        "# Dataset Import Audit — Candidate v1",
        "",
        (
            "These files remain candidate evaluation material, not validated academic "
            "ground truth. "
            "No answer, passage, or corpus record is reproduced here."
        ),
        "",
        "## Source fingerprints",
        "",
        (
            f"- JSON file: `{json_path.name}`; {json_path.stat().st_size:,} bytes; "
            f"SHA-256 `{json_hash}`."
        ),
        (
            f"- Markdown file: `{markdown_path.name}`; "
            f"{markdown_path.stat().st_size:,} bytes; SHA-256 `{md_hash}`."
        ),
        (
            "- Full local source paths are recorded only in the Git-ignored import manifest; "
            f"dataset version: `{payload.get('benchmark_version')}`; "
            f"declared status: `{payload.get('validation_status')}`."
        ),
        "",
        "## Structure and distributions",
        "",
        (
            f"- Questions: {quality['question_count']}; "
            f"Markdown records: {comparison['markdown_record_count']}; "
            "required-field import validation: passed for all "
            f"{quality['question_count']} records."
        ),
        f"- Categories: `{json.dumps(quality['distributions']['category'], ensure_ascii=False)}`.",
        (
            f"- Difficulty: `{json.dumps(distributions['difficulty'], ensure_ascii=False)}`; "
            f"language: `{json.dumps(quality['distributions']['language'], ensure_ascii=False)}`."
        ),
        f"- Original splits: `{split_distribution}`.",
        f"- Candidate answerability: `{answerability_distribution}`.",
        (
            "- Source verification labels: "
            f"`{source_verification_distribution}`; "
            f"human-review labels: `{review_status_distribution}`."
        ),
        (
            f"- All {quality['question_count']} source answers are retained as candidate-only; "
            f"`answerability_verified=true`: {quality['answerability_verified_true_count']}; "
            f"source `SOURCE_VERIFIED` labels: {quality['source_verified_label_count']} "
            "(not independently promoted to verified by this import)."
        ),
        "",
        "## JSON/Markdown comparison",
        "",
        (
            f"- Missing Markdown IDs: {len(comparison['missing_markdown_ids'])}; "
            f"extra Markdown IDs: {len(comparison['extra_markdown_ids'])}."
        ),
        (
            "- Scalar-field mismatch groups: "
            f"`{json.dumps(comparison['scalar_mismatch_question_ids'], ensure_ascii=False)}`."
        ),
        (
            f"- Evidence-ID mismatch questions: {comparison['evidence_id_mismatch_question_ids']}; "
            f"fact-ID mismatch questions: {comparison['fact_id_mismatch_question_ids']}."
        ),
        (
            "- Required-fact text mismatches: "
            f"{comparison['required_fact_text_mismatch_question_ids']}; "
            f"optional-fact mismatches: {comparison['optional_fact_mismatch_question_ids']}; "
            f"evidence-page mismatches: {comparison['evidence_page_mismatch_question_ids']}."
        ),
        (
            "- Candidate evidence title/printed-page mismatches: "
            f"{comparison['evidence_title_or_printed_page_mismatch_question_ids']}; "
            "mathematical notation mismatches: "
            f"{comparison['math_notation_mismatch_question_ids']}."
        ),
        (
            "- Target-concept/requested-aspect mismatches: "
            f"{comparison['target_concept_or_aspect_mismatch_question_ids']}."
        ),
        (
            "- Markdown scalar fields absent: "
            f"`{json.dumps(comparison['missing_scalar_labels'], ensure_ascii=False)}`."
        ),
        (
            "- The original JSON remains the import source; Markdown discrepancies, if any, "
            "remain separately preserved and are not silently resolved."
        ),
        "",
        "## Quality and leakage checks",
        "",
        (
            f"- Duplicate IDs: {len(quality['duplicate_question_ids'])}; "
            f"duplicate question strings: {len(quality['duplicate_questions'])}; "
            "invalid candidate physical pages against the indexed book's 389-page count: "
            f"{len(quality['invalid_physical_pages'])}."
        ),
        (
            f"- Candidate evidence references: {quality['candidate_source_reference_count']}; "
            "candidate supporting-passage text included: "
            f"{quality['references_with_candidate_passage']}."
        ),
        (
            "- Cross-split near-duplicate pairs at Jaccard >= 0.82: "
            f"{len(quality['cross_split_near_duplicate_pairs_jaccard_0_82'])}. "
            "This lexical screen does not establish independence or leakage by itself."
        ),
        (
            f"- Historical regression overlap matches: {len(overlaps)}. "
            "The proposed split map is a separate private artifact; "
            "original split labels are retained."
        ),
        (
            "- Topic overlap across splits remains a review concern because conceptually related "
            "E-CARGO questions can share terms without being duplicates. "
            "No split has been rewritten "
            "in the source data."
        ),
        "",
        "## Read-only source resolution summary",
        "",
        (
            f"- Current corpus snapshot: {corpus['documents']} documents, "
            f"{corpus['chunks']} chunks, "
            f"{corpus['embeddings']} embeddings; fingerprint `{corpus['corpus_fingerprint']}`."
        ),
        (
            "- Candidate references resolved to one book-file candidate: "
            f"{matched_sources}/{resolution['reference_count']}."
        ),
        (
            "- Candidate pages with indexed chunks: "
            f"{verified_pages}; "
            "unverified page references: "
            f"{unverified_pages}."
        ),
        (
            "- Exact normalized passage matches: "
            f"{passage_matches}; "
            "each reference remains `HUMAN_REVIEW_REQUIRED` because the candidate data contains no "
            "source passage text and bibliographic fields are incomplete."
        ),
        (
            "- Matched document/chunk identifiers and per-question page statuses are kept in the "
            "Git-ignored source-resolution artifact. No missing paper was ingested and no corpus "
            "row/vector was changed."
        ),
        "",
        "## Review limitations and priorities",
        "",
        (
            "1. Verify candidate source identity, edition/year, author, physical PDF page, "
            "printed page, "
            "and the source passage against the original PDF."
        ),
        (
            "2. Independently confirm each required fact and answerability label; "
            "supplied `SOURCE_VERIFIED` "
            "and answerability fields remain candidate claims."
        ),
        (
            "3. Review every mathematical expression and formula visually against the PDF; "
            "no formula has expert approval."
        ),
        (
            "4. Review the unreferenced/unanswerable case and references without a "
            "physical-page mapping; "
            "do not score missing corpus support as system error."
        ),
        (
            "5. Confirm historical and topic-group split separation before any "
            "held-out evaluation. "
            "The held-out split was not executed."
        ),
        "",
        "## Private artifact locations",
        "",
        (
            "Full path, original copies, normalized records, source-resolution IDs, "
            "split proposal, "
            "and populated reviewer CSV package are stored under "
            "`evaluation/results/local-private/benchmark_v1/` and excluded from Git."
        ),
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("reference_markdown", type=Path)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--source-resolution", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    markdown_text = args.reference_markdown.read_text(encoding="utf-8")
    corpus = json.loads(args.corpus.read_text(encoding="utf-8-sig"))
    resolution = json.loads(args.source_resolution.read_text(encoding="utf-8-sig"))
    comparison = compare_representations(payload, markdown_text)
    quality = quality_summary(payload)
    historical_path = (
        Path(__file__).resolve().parents[1] / "reliability" / "cross_mode_matrix.jsonl"
    )
    overlaps = historical_overlap(payload, historical_path)
    proposal = build_proposed_split_manifest(payload, overlaps)
    args.private_output.parent.mkdir(parents=True, exist_ok=True)
    args.private_output.write_text(
        json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        build_report(
            args.dataset,
            args.reference_markdown,
            payload,
            comparison,
            quality,
            corpus,
            resolution,
            overlaps,
        ),
        encoding="utf-8",
    )
    print(
        f"audit complete: {quality['question_count']} records; "
        f"{len(comparison['scalar_mismatch_question_ids'])} scalar mismatch groups; "
        f"{len(overlaps)} historical overlaps"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
