"""Transactional PDF persistence."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.pdf import chunk_classified_extraction, extract_pdf
from app.ingestion.sections import classify_pdf_sections
from app.models import AcademicDocument, DocumentChunk, DocumentSection


@dataclass(frozen=True)
class IngestionResult:
    document_id: str
    source_filename: str
    page_count: int
    chunk_count: int
    status: str
    empty_text_pages: tuple[int, ...]
    replacement_character_pages: tuple[int, ...]


def document_id_for(content_hash: str) -> str:
    if len(content_hash) != 64 or any(char not in "0123456789abcdef" for char in content_hash):
        raise ValueError("content_hash must be a lowercase SHA-256 digest")
    return f"DOC-{content_hash[:20]}"


def ingest_pdf(
    session: Session,
    path: Path,
    *,
    rights_status: str = "unknown",
    source_filename: str | None = None,
) -> IngestionResult:
    """Persist one parsed PDF; callers may provide a safe display filename for temporary uploads."""
    display_filename = source_filename or path.name
    extraction = extract_pdf(path)
    existing = session.scalar(
        select(AcademicDocument).where(AcademicDocument.content_hash == extraction.content_hash)
    )
    if existing:
        return IngestionResult(
            existing.document_id,
            existing.source_filename,
            existing.page_count,
            len(existing.chunks),
            "duplicate_skipped",
            extraction.empty_text_pages,
            extraction.replacement_character_pages,
        )
    document_id = document_id_for(extraction.content_hash)
    segments = classify_pdf_sections(extraction)
    chunks = chunk_classified_extraction(extraction)
    if not chunks:
        raise ValueError(f"PDF produced no non-empty chunks: {path.name}")
    session.add(
        AcademicDocument(
            document_id=document_id,
            title=None,
            authors=None,
            publication_year=None,
            publication_venue=None,
            doi=None,
            source_filename=display_filename,
            content_hash=extraction.content_hash,
            rights_status=rights_status,
            page_count=extraction.page_count,
        )
    )
    section_segments: dict[int, list] = {}
    for segment in segments:
        section_segments.setdefault(segment.section_index, []).append(segment)
    section_ids = {index: f"{document_id}-S{index:04d}" for index in section_segments}
    sections = []
    for section_index, items in sorted(section_segments.items()):
        content = "\n\n".join(item.text for item in items)
        sections.append(
            DocumentSection(
                section_id=section_ids[section_index],
                document_id=document_id,
                heading=items[0].section_heading,
                section_index=section_index,
                page_start=min(item.pdf_page_number for item in items),
                page_end=max(item.pdf_page_number for item in items),
                content=content,
                content_hash=sha256(content.encode()).hexdigest(),
            )
        )
    session.add_all(sections)
    for index, chunk in enumerate(chunks):
        digest = sha256(f"{document_id}:{index}:{chunk.text}".encode()).hexdigest()[:16]
        session.add(
            DocumentChunk(
                chunk_id=f"{document_id}-C{index:04d}-{digest}",
                document_id=document_id,
                section_id=section_ids[chunk.section_index],
                chunk_index=index,
                chunk_text=chunk.text,
                pdf_page_index=chunk.pdf_page_index,
                pdf_page_number=chunk.pdf_page_number,
                printed_page_label=None,
                embedding=None,
            )
        )
    session.flush()
    return IngestionResult(
        document_id,
        display_filename,
        extraction.page_count,
        len(chunks),
        "imported",
        extraction.empty_text_pages,
        extraction.replacement_character_pages,
    )
