"""Keep database tests off the development corpus and prepare only an explicit test DB."""

from __future__ import annotations

import os

import pytest
from sqlalchemy.engine import make_url


def pytest_configure() -> None:
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        # Existing fixtures use DATABASE_URL; remove any developer default unless the
        # caller explicitly supplies a separate test database.
        os.environ.pop("DATABASE_URL", None)
        return
    url = make_url(test_url)
    database_name = (url.database or "").casefold()
    if url.get_backend_name() != "postgresql":
        raise pytest.UsageError("TEST_DATABASE_URL must point to PostgreSQL/pgvector")
    if not ("test" in database_name or "tmp" in database_name):
        raise pytest.UsageError("TEST_DATABASE_URL database name must include 'test' or 'tmp'")
    if url.host not in {"localhost", "127.0.0.1", "testdb"}:
        raise pytest.UsageError("TEST_DATABASE_URL must target a local disposable test service")
    os.environ["DATABASE_URL"] = test_url


def pytest_sessionstart(session: pytest.Session) -> None:
    del session
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        return
    from app.db import create_database_engine
    from app.models import Base
    from sqlalchemy import text

    engine = create_database_engine(test_url)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    engine.dispose()
