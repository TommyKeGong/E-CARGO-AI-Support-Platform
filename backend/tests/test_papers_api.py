"""Papers API tests with synthetic transaction-scoped rows in TEST_DATABASE_URL only."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from app.db import create_database_engine, get_db_session
from app.main import app
from app.models import AcademicDocument, DocumentChunk
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


@pytest.fixture()
def paper_api_session(monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    database_url = os.environ.get("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("Set TEST_DATABASE_URL to a disposable local PostgreSQL/pgvector database")
    engine = create_database_engine(database_url)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    document_id = "TEST-PAPER-API"
    session.add(
        AcademicDocument(
            document_id=document_id,
            title="Synthetic API fixture",
            authors=["Test Reviewer"],
            publication_year=2026,
            publication_venue="Test-only",
            doi=None,
            source_filename="synthetic-paper-api.pdf",
            content_hash="f" * 64,
            rights_status="test_only",
            page_count=2,
        )
    )
    session.add_all(
        [
            DocumentChunk(
                chunk_id=f"{document_id}-C{i:04d}",
                document_id=document_id,
                section_id=None,
                chunk_index=i,
                chunk_text=f"Synthetic E-CARGO fixture chunk {i}.",
                pdf_page_index=i,
                pdf_page_number=i + 1,
                printed_page_label=None,
            )
            for i in range(2)
        ]
    )
    session.flush()

    def override_session() -> Generator[Session, None, None]:
        request_session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides[get_db_session] = override_session
    try:
        yield session
    finally:
        app.dependency_overrides.clear()
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()
        engine.dispose()


async def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_paper_list_and_detail_use_imported_fixture(
    paper_api_session: Session,
) -> None:
    async with await _client() as client:
        response = await client.get("/api/v1/papers")
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["document_id"] == "TEST-PAPER-API"
        assert body["items"][0]["chunk_count"] == 2
        detail = await client.get("/api/v1/papers/TEST-PAPER-API")
    assert detail.status_code == 200
    assert detail.json()["document_id"] == "TEST-PAPER-API"
    assert detail.json()["rights_status"] == "test_only"


async def test_chunk_pagination_and_unknown_document(paper_api_session: Session) -> None:
    async with await _client() as client:
        first_page = await client.get("/api/v1/papers/TEST-PAPER-API/chunks?limit=1&offset=0")
        second_page = await client.get("/api/v1/papers/TEST-PAPER-API/chunks?limit=1&offset=1")
        missing = await client.get("/api/v1/papers/does-not-exist")
    assert first_page.status_code == 200
    assert first_page.json()["total"] == 2
    assert first_page.json()["items"][0]["chunk_index"] == 0
    assert second_page.json()["items"][0]["chunk_index"] == 1
    assert missing.status_code == 404


async def test_keyword_search_is_bounded_and_empty_query_is_rejected(
    paper_api_session: Session,
) -> None:
    async with await _client() as client:
        response = await client.get("/api/v1/papers/search", params={"q": "E-CARGO", "limit": 1})
        empty = await client.get("/api/v1/papers/search?q=")
    assert response.status_code == 200
    assert response.json()["search_type"] == "keyword"
    assert response.json()["total"] <= 1
    assert empty.status_code == 422


async def test_database_errors_are_controlled() -> None:
    class FailingSession:
        def execute(self, *args: object, **kwargs: object) -> None:
            raise SQLAlchemyError("test database failure")

    def failing_session() -> Generator[FailingSession, None, None]:
        yield FailingSession()

    app.dependency_overrides[get_db_session] = failing_session
    try:
        async with await _client() as client:
            response = await client.get("/api/v1/papers")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert "database" in response.json()["detail"].lower()


async def test_read_only_endpoints_do_not_mutate_fixture(paper_api_session: Session) -> None:
    before = (
        paper_api_session.scalar(select(func.count()).select_from(AcademicDocument)),
        paper_api_session.scalar(select(func.count()).select_from(DocumentChunk)),
    )
    async with await _client() as client:
        await client.get("/api/v1/papers")
        await client.get("/api/v1/papers/TEST-PAPER-API")
        await client.get("/api/v1/papers/TEST-PAPER-API/chunks?limit=2")
        await client.get("/api/v1/papers/search", params={"q": "E-CARGO"})
    after = (
        paper_api_session.scalar(select(func.count()).select_from(AcademicDocument)),
        paper_api_session.scalar(select(func.count()).select_from(DocumentChunk)),
    )
    assert after == before == (1, 2)
