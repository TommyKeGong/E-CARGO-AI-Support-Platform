import os
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.ingestion.service import document_id_for, ingest_pdf
from app.models import AcademicDocument, DocumentChunk, DocumentSection


def make_pdf(path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "authorised fixture text " * 100)
    document.save(path)
    document.close()


def make_pdf_with_bibliography(path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 80), "Main content explains role assignment.", fontsize=11)
    page.insert_text((250, 650), "REFERENCES", fontname="hebo", fontsize=14)
    page.insert_text(
        (72, 680),
        "[1] Author, A. (2023). Collaboration and role assignment. Journal, 4(1), 1-8.",
        fontsize=10,
    )
    document.save(path)
    document.close()


@pytest.fixture()
def database_session() -> Session:
    database_url = os.environ.get("DATABASE_URL")
    if database_url is None:
        pytest.skip("DATABASE_URL required for PostgreSQL integration tests")
    engine = create_database_engine(database_url)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()
        engine.dispose()


def test_metadata_identity_requires_sha256() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        document_id_for("not-a-sha")


def test_duplicate_ingestion_and_chunk_association(
    database_session: Session, tmp_path: Path
) -> None:
    path = tmp_path / "fixture.pdf"
    make_pdf(path)

    first = ingest_pdf(database_session, path)
    second = ingest_pdf(database_session, path)

    assert first.status == "imported"
    assert second.status == "duplicate_skipped"
    assert (
        database_session.scalar(
            select(AcademicDocument).where(AcademicDocument.document_id == first.document_id)
        )
        is not None
    )


def test_new_ingestion_persists_section_types_and_separate_chunks(
    database_session: Session, tmp_path: Path
) -> None:
    path = tmp_path / "sections.pdf"
    make_pdf_with_bibliography(path)

    result = ingest_pdf(database_session, path)
    sections = list(
        database_session.scalars(
            select(DocumentSection)
            .where(DocumentSection.document_id == result.document_id)
            .order_by(DocumentSection.section_index)
        )
    )
    chunks = list(
        database_session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == result.document_id)
            .order_by(DocumentChunk.chunk_index)
        )
    )

    assert [section.heading for section in sections] == ["Main Content", "References"]
    assert [chunk.content_type.value for chunk in chunks] == ["MAIN_CONTENT", "BIBLIOGRAPHY"]
    assert chunks[0].section_id != chunks[1].section_id
    assert chunks[0].pdf_page_number == chunks[1].pdf_page_number == 1


def test_chunk_foreign_key_is_enforced(database_session: Session) -> None:
    database_session.add(
        DocumentChunk(
            chunk_id="invalid-foreign-key",
            document_id="missing-document",
            chunk_index=0,
            chunk_text="text",
            pdf_page_index=0,
            pdf_page_number=1,
        )
    )

    with pytest.raises(IntegrityError):
        database_session.flush()


def test_nested_transaction_rollback_leaves_no_document(
    database_session: Session, tmp_path: Path
) -> None:
    path = tmp_path / "rollback.pdf"
    make_pdf(path)
    with pytest.raises(RuntimeError):
        with database_session.begin_nested():
            result = ingest_pdf(database_session, path)
            raise RuntimeError("force rollback")

    assert (
        database_session.scalar(
            select(AcademicDocument).where(AcademicDocument.document_id == result.document_id)
        )
        is None
    )
