"""Read-only PDF-to-corpus coverage audit; emits aggregate metrics and page numbers only."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf as fitz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.embeddings.local import LOCAL_MODEL_ID, LOCAL_MODEL_REVISION
from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk, DocumentSection

DEFINITION_OR_CONCEPT_CUE = re.compile(
    r"\b(?:definition|defined|means?|refers?\s+to|E[\W_]*CARGO|GMRA|GRA|"
    r"role[\W_]+based\s+collaboration)\b",
    re.IGNORECASE,
)
TOKEN = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def _hash_json(hasher: "hashlib._Hash", value: object) -> None:
    hasher.update(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode())
    hasher.update(b"\n")


def _corpus_fingerprint(session: Session) -> dict[str, object]:
    hasher = hashlib.sha256()
    documents = session.scalars(select(AcademicDocument).order_by(AcademicDocument.document_id))
    document_count = 0
    for item in documents:
        document_count += 1
        _hash_json(
            hasher,
            [
                item.document_id,
                item.title,
                item.authors,
                item.publication_year,
                item.publication_venue,
                item.doi,
                item.source_filename,
                item.content_hash,
                item.rights_status,
                item.retrieval_weight,
                item.page_count,
            ],
        )
    section_count = 0
    for item in session.scalars(select(DocumentSection).order_by(DocumentSection.section_id)):
        section_count += 1
        _hash_json(
            hasher,
            [
                item.section_id,
                item.document_id,
                item.heading,
                item.section_index,
                item.page_start,
                item.page_end,
                item.content,
                item.content_hash,
            ],
        )
    chunk_count = 0
    for item in session.scalars(select(DocumentChunk).order_by(DocumentChunk.chunk_id)):
        chunk_count += 1
        _hash_json(
            hasher,
            [
                item.chunk_id,
                item.document_id,
                item.section_id,
                item.chunk_index,
                item.chunk_text,
                item.pdf_page_index,
                item.pdf_page_number,
                item.printed_page_label,
            ],
        )
    embedding_count = 0
    for item in session.scalars(select(ChunkEmbedding).order_by(ChunkEmbedding.embedding_id)):
        embedding_count += 1
        vector = [float(value) for value in item.embedding]
        hasher.update(
            json.dumps(
                [item.chunk_id, item.model_id, item.model_revision, item.dimension],
                separators=(",", ":"),
            ).encode()
        )
        hasher.update(struct.pack(f"!{len(vector)}f", *vector))
    return {
        "documents": document_count,
        "sections": section_count,
        "chunks": chunk_count,
        "embeddings": embedding_count,
        "sha256": hasher.hexdigest(),
    }


def audit(pdf_path: Path, document_id: str) -> dict[str, object]:
    pdf = fitz.open(pdf_path)
    pdf_hash = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    page_text = [page.get_text("text") for page in pdf]
    page_tokens = [set(TOKEN.findall(text.casefold())) for text in page_text]
    db_url = __import__("os").environ["DATABASE_URL"]
    engine = create_database_engine(db_url)
    connection = engine.connect()
    transaction = connection.begin()
    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
    session = Session(bind=connection)
    try:
        document = session.get(AcademicDocument, document_id)
        if document is None:
            raise SystemExit("Requested document ID is not present in the corpus.")
        chunks = session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.pdf_page_number, DocumentChunk.chunk_index)
        ).all()
        vectors = session.scalars(
            select(ChunkEmbedding)
            .join(DocumentChunk, DocumentChunk.chunk_id == ChunkEmbedding.chunk_id)
            .where(DocumentChunk.document_id == document_id)
            .order_by(
                ChunkEmbedding.chunk_id,
                ChunkEmbedding.model_id,
                ChunkEmbedding.model_revision,
            )
        ).all()
        sections = session.scalars(
            select(DocumentSection).where(DocumentSection.document_id == document_id)
        ).all()
        chunk_text_by_page: dict[int, list[str]] = defaultdict(list)
        chunk_count_by_page: Counter[int] = Counter()
        chunks_by_id = {item.chunk_id: item for item in chunks}
        for item in chunks:
            chunk_text_by_page[item.pdf_page_number].append(item.chunk_text)
            chunk_count_by_page[item.pdf_page_number] += 1
        embedding_count_by_chunk: Counter[str] = Counter(item.chunk_id for item in vectors)
        expected_model_embeddings = sum(
            1
            for item in vectors
            if item.model_id == LOCAL_MODEL_ID and item.model_revision == LOCAL_MODEL_REVISION
        )
        overlap_by_page: dict[int, float | None] = {}
        for page_number, tokens in enumerate(page_tokens, start=1):
            stored = set(
                TOKEN.findall(" ".join(chunk_text_by_page.get(page_number, [])).casefold())
            )
            overlap_by_page[page_number] = (
                round(len(tokens & stored) / len(tokens), 4) if tokens else None
            )
        content_pages = [
            number
            for number, text in enumerate(page_text, start=1)
            if len(text.strip()) >= 40
        ]
        indexed_pages = set(chunk_count_by_page)
        missing_content_pages = [
            number for number in content_pages if number not in indexed_pages
        ]
        low_overlap_pages = [
            number
            for number in content_pages
            if overlap_by_page[number] is not None and overlap_by_page[number] < 0.5
        ]
        definition_cue_pages = [
            number
            for number, text in enumerate(page_text, start=1)
            if DEFINITION_OR_CONCEPT_CUE.search(text)
        ]
        sample: list[dict[str, object]] = []
        chosen: set[int] = set()

        def add_sample(page_number: int, category: str) -> None:
            if page_number in chosen or len(sample) >= 30:
                return
            chosen.add(page_number)
            sample.append(
                {
                    "page": page_number,
                    "sample_type": category,
                    "pdf_chars": len(page_text[page_number - 1].strip()),
                    "indexed_chunks": chunk_count_by_page[page_number],
                    "unique_word_overlap": overlap_by_page[page_number],
                    "physical_page_341_plus": page_number >= 341,
                    "manual_review": "UNVERIFIED",
                }
            )

        for page_number in sorted(
            low_overlap_pages,
            key=lambda number: (
                overlap_by_page[number] if overlap_by_page[number] is not None else -1,
                number,
            ),
        )[:10]:
            add_sample(page_number, "lowest_word_overlap")
        if content_pages:
            for index in range(20):
                page_index = round(index * (len(content_pages) - 1) / 19)
                add_sample(content_pages[page_index], "page_spread")
        for page_number in definition_cue_pages:
            if len(sample) >= 30:
                break
            add_sample(page_number, "definition_or_concept_cue")

        fingerprint = _corpus_fingerprint(session)
        book_fingerprint = hashlib.sha256()
        for item in sorted(chunks, key=lambda value: value.chunk_id):
            _hash_json(
                book_fingerprint,
                [
                    item.chunk_id,
                    item.pdf_page_index,
                    item.pdf_page_number,
                    item.printed_page_label,
                    item.chunk_text,
                ],
            )
        for item in vectors:
            book_fingerprint.update(
                json.dumps(
                    [item.chunk_id, item.model_id, item.model_revision, item.dimension],
                    separators=(",", ":"),
                ).encode()
            )
            vector = [float(value) for value in item.embedding]
            book_fingerprint.update(struct.pack(f"!{len(vector)}f", *vector))

        bibliography_section_ids = {
            item.section_id for item in sections if item.content_type.value == "BIBLIOGRAPHY"
        }
        bibliography_chunks = [
            item for item in chunks if item.section_id in bibliography_section_ids
        ]
        first_bibliography_chunk = min(
            bibliography_chunks,
            key=lambda item: (item.pdf_page_number, item.chunk_index),
            default=None,
        )

        valid_page_numbers = set(range(1, len(pdf) + 1))
        outside_page_numbers = sorted(indexed_pages - valid_page_numbers)
        page_overlaps = [
            value for value in overlap_by_page.values() if value is not None
        ]
        return {
            "document_id": document.document_id,
            "pdf_pages": len(pdf),
            "database_page_count": document.page_count,
            "pdf_sha256_matches_database_content_hash": pdf_hash == document.content_hash,
            "pdf_sha256": pdf_hash,
            "stored_content_hash": document.content_hash,
            "sections": len(sections),
            "section_page_ranges": [
                {
                    "content_type": item.content_type.value,
                    "page_start": item.page_start,
                    "page_end": item.page_end,
                }
                for item in sorted(sections, key=lambda value: value.section_index)
            ],
            "book_chunks": len(chunks),
            "book_embeddings": len(vectors),
            "expected_local_model_embeddings": expected_model_embeddings,
            "chunks_missing_embedding": sum(
                1 for item in chunks if embedding_count_by_chunk[item.chunk_id] == 0
            ),
            "content_pages_with_text": len(content_pages),
            "content_pages_with_chunks": sum(
                1 for number in content_pages if number in indexed_pages
            ),
            "pdf_pages_with_chunks": len(indexed_pages),
            "pdf_pages_without_chunks": sorted(set(range(1, len(pdf) + 1)) - indexed_pages),
            "content_pages_without_chunks": missing_content_pages,
            "pages_with_indexed_text_outside_pdf_range": outside_page_numbers,
            "physical_pages_341_plus": max(0, len(pdf) - 340),
            "physical_page_341_plus_chunks": sum(
                count for number, count in chunk_count_by_page.items() if number >= 341
            ),
            "bibliography_section_page_ranges": [
                [item.page_start, item.page_end]
                for item in sections
                if item.section_id in bibliography_section_ids
            ],
            "bibliography_section_chunks": len(bibliography_chunks),
            "bibliography_section_pages": len(
                {item.pdf_page_number for item in bibliography_chunks}
            ),
            "bibliography_section_embeddings": sum(
                1
                for item in vectors
                if item.model_id == LOCAL_MODEL_ID
                and item.model_revision == LOCAL_MODEL_REVISION
                and chunks_by_id[item.chunk_id].section_id in bibliography_section_ids
            ),
            "bibliography_first_chunk_page": (
                first_bibliography_chunk.pdf_page_number if first_bibliography_chunk else None
            ),
            "bibliography_first_chunk_printed_label": (
                first_bibliography_chunk.printed_page_label if first_bibliography_chunk else None
            ),
            "pages_with_definition_or_concept_cues": len(definition_cue_pages),
            "low_overlap_pages_below_0_5_unique_words": low_overlap_pages,
            "median_page_word_overlap": (
                sorted(page_overlaps)[len(page_overlaps) // 2] if page_overlaps else None
            ),
            "coverage_sample": sample,
            "book_storage_sha256": book_fingerprint.hexdigest(),
            "corpus_fingerprint": fingerprint,
        }
    finally:
        session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()
        pdf.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--document-id", required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.pdf, args.document_id), ensure_ascii=True, sort_keys=True))


if __name__ == "__main__":
    main()
