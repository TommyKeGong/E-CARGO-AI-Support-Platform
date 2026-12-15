"""Read-only mapping of candidate source references to the local academic corpus."""

from __future__ import annotations

import argparse
import json
import os
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any


def _norm(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.findall(r"[\w]+", value, flags=re.UNICODE))


def _source_core(value: str) -> str:
    return _norm(re.split(r"[:：]", value, maxsplit=1)[0])


def _page_text_match(candidate_passage: str, chunk_texts: list[str]) -> str:
    expected = _norm(candidate_passage)
    if not expected:
        return "NO_CANDIDATE_PASSAGE"
    indexed = _norm(" ".join(chunk_texts))
    if expected in indexed:
        return "EXACT_NORMALIZED_TEXT_MATCH"
    return "PASSAGE_NOT_FOUND"


def resolve_sources(dataset: dict[str, Any], database_url: str | None = None) -> dict[str, Any]:
    """Use one read-only transaction; output contains metadata and IDs, never passages."""
    from sqlalchemy import create_engine, text

    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must be configured")
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN TRANSACTION READ ONLY")
            documents = connection.execute(
                text(
                    "SELECT document_id, coalesce(title, ''), source_filename, "
                    "coalesce(publication_year, 0), page_count, coalesce(authors::text, '') "
                    "FROM papers ORDER BY document_id"
                )
            ).all()
            chunks = connection.execute(
                text(
                    "SELECT chunk_id, document_id, chunk_index, pdf_page_number, "
                    "coalesce(printed_page_label, ''), chunk_text "
                    "FROM paper_chunks ORDER BY document_id, pdf_page_number, chunk_index"
                )
            ).all()
            connection.rollback()
        chunks_by_doc_page: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for chunk_id, document_id, chunk_index, page, printed, content in chunks:
            chunks_by_doc_page[(document_id, page)].append(
                {
                    "chunk_id": chunk_id,
                    "chunk_index": chunk_index,
                    "printed_page_label": printed or None,
                    "text": content,
                }
            )

        result_rows: list[dict[str, Any]] = []
        for case in dataset.get("questions", []):
            for candidate in case.get("gold_evidence_candidates", []):
                title = str(candidate.get("document_title") or "")
                core = _source_core(title)
                matches = []
                for row in documents:
                    document_id, actual_title, filename, year, page_count, authors = row
                    filename_core = _source_core(Path(filename).stem.split(" - ")[0])
                    if core and (
                        core == filename_core
                        or core.startswith(filename_core)
                        or filename_core.startswith(core)
                    ):
                        matches.append(
                            {
                                "document_id": document_id,
                                "document_title": actual_title or None,
                                "source_filename": filename,
                                "publication_year": year or None,
                                "page_count": page_count,
                                "authors": authors or None,
                            }
                        )
                page = candidate.get("physical_pdf_page")
                matched_doc = matches[0] if len(matches) == 1 else None
                page_chunks = (
                    chunks_by_doc_page.get((matched_doc["document_id"], page), [])
                    if matched_doc and isinstance(page, int) and not isinstance(page, bool)
                    else []
                )
                passage_match = _page_text_match(
                    str(candidate.get("supporting_passage") or ""),
                    [item["text"] for item in page_chunks],
                )
                if len(matches) == 0:
                    source_status = "DOCUMENT_NOT_FOUND"
                elif len(matches) > 1:
                    source_status = "AMBIGUOUS_SOURCE"
                else:
                    # The database has only a source filename for this book; title, author,
                    # and edition/year fields are not populated, so identity remains a candidate.
                    source_status = "CANDIDATE_SOURCE_MATCH"
                page_status = "PAGE_VERIFIED_IN_INDEX" if page_chunks else "PAGE_NOT_VERIFIED"
                if matched_doc and isinstance(page, int) and page > matched_doc["page_count"]:
                    page_status = "INVALID_PHYSICAL_PAGE_CANDIDATE"
                result_rows.append(
                    {
                        "question_id": case.get("question_id"),
                        "evidence_id": candidate.get("evidence_id"),
                        "candidate_source_title": title,
                        "candidate_authors": candidate.get("authors"),
                        "candidate_publication_year": candidate.get("publication_year"),
                        "document_matches": matches,
                        "resolution_status": source_status,
                        "matching_method": "normalized_title_core_to_persisted_filename",
                        "candidate_physical_pdf_page": page,
                        "candidate_printed_page": candidate.get("printed_page"),
                        "matched_chunk_ids": [item["chunk_id"] for item in page_chunks],
                        "matched_printed_page_labels": sorted(
                            {
                                item["printed_page_label"]
                                for item in page_chunks
                                if item["printed_page_label"]
                            }
                        ),
                        "page_resolution_status": page_status,
                        "candidate_passage_match": passage_match,
                        "human_review_status": "HUMAN_REVIEW_REQUIRED",
                        "passage_is_gold_evidence": False,
                    }
                )
        return {
            "resolution_version": 1,
            "database_read_only": True,
            "reference_count": len(result_rows),
            "references": result_rows,
        }
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    result = resolve_sources(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"resolved {result['reference_count']} candidate references read-only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
