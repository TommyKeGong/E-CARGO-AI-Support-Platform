"""Create a secret-free SHA-256 snapshot of the academic corpus using read-only SQL."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any


def _hash_rows(hasher: Any, rows: list[tuple[Any, ...]]) -> None:
    for row in rows:
        hasher.update(
            json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
        )
        hasher.update(b"\n")


def snapshot_corpus(database_url: str | None = None) -> dict[str, Any]:
    """Hash metadata, chunk text digests, and vector values without returning content."""
    from sqlalchemy import create_engine, text

    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must be configured")
    engine = create_engine(url, pool_pre_ping=True)
    hasher = hashlib.sha256()
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN TRANSACTION READ ONLY")
            papers = connection.execute(
                text(
                    "SELECT document_id, coalesce(title, ''), coalesce(authors::text, ''), "
                    "coalesce(publication_year, 0), source_filename, content_hash, rights_status, "
                    "retrieval_weight, page_count FROM papers ORDER BY document_id"
                )
            ).all()
            sections = connection.execute(
                text(
                    "SELECT section_id, document_id, coalesce(heading, ''), section_index, "
                    "coalesce(page_start, 0), coalesce(page_end, 0), content_hash, content "
                    "FROM paper_sections "
                    "ORDER BY section_id"
                )
            ).all()
            chunks = connection.execute(
                text(
                    "SELECT chunk_id, document_id, coalesce(section_id, ''), chunk_index, "
                    "pdf_page_index, pdf_page_number, coalesce(printed_page_label, ''), "
                    "chunk_text FROM paper_chunks ORDER BY chunk_id"
                )
            ).all()
            embeddings = connection.execute(
                text(
                    "SELECT chunk_id, model_id, model_revision, dimension, embedding::text "
                    "FROM chunk_embeddings ORDER BY chunk_id, model_id, model_revision"
                )
            ).all()
            vector_counts = connection.execute(
                text(
                    "SELECT model_id, model_revision, dimension, count(*) "
                    "FROM chunk_embeddings GROUP BY model_id, model_revision, dimension "
                    "ORDER BY model_id, model_revision, dimension"
                )
            ).all()
            migration = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            _hash_rows(hasher, [("paper", *row) for row in papers])
            _hash_rows(
                hasher,
                [
                    ("section", *row[:-1], hashlib.sha256(row[-1].encode("utf-8")).hexdigest())
                    for row in sections
                ],
            )
            _hash_rows(
                hasher,
                [
                    ("chunk", *row[:-1], hashlib.sha256(row[-1].encode("utf-8")).hexdigest())
                    for row in chunks
                ],
            )
            _hash_rows(hasher, [("embedding", *row) for row in embeddings])
            result = {
                "fingerprint_algorithm": "sha256-canonical-read-only-corpus-v1",
                "corpus_fingerprint": hasher.hexdigest(),
                "documents": len(papers),
                "sections": len(sections),
                "chunks": len(chunks),
                "embeddings": len(embeddings),
                "embedding_profiles": [
                    {
                        "model_id": row[0],
                        "model_revision": row[1],
                        "dimension": row[2],
                        "count": row[3],
                    }
                    for row in vector_counts
                ],
                "alembic_revision": migration,
                "read_only": True,
            }
            connection.rollback()
            return result
    finally:
        engine.dispose()


if __name__ == "__main__":
    print(json.dumps(snapshot_corpus(), ensure_ascii=False, indent=2))
