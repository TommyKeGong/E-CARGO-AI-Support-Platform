"""Scoped, read-only SQLAlchemy bridge; no DDL, migrations, corpus loading or clients on import.

A separate rights-reviewed manifest maps a version and an exact fixed character slice to
an export ID. Neither a paper's local ingestion rights nor knowledge of a chunk ID grants
external transfer. The application owner controls both release decisions and reader grants.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    and_,
    false,
    func,
    or_,
    select,
)
from sqlalchemy.engine import Engine

from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk

from .identifiers import validate_candidates
from .service import Evidence

manifest_metadata = MetaData()
exports = Table(
    "mcp_evidence_releases",
    manifest_metadata,
    Column("item_id", String(68), primary_key=True),
    Column("document_id", String(32), nullable=False),
    Column("document_hash", String(64), nullable=False),
    Column("chunk_id", String(64), nullable=False),
    Column("start_char", Integer, nullable=False),
    Column("char_count", Integer, nullable=False),
    Column("source_key", String(256), nullable=False),
    Column("edition", String(256), nullable=False),
    Column("locator", String(256), nullable=False),
    Column("title", String(240), nullable=False),
    Column("canonical_url", String(2048), nullable=False),
    Column("doi", String(256)),
    Column("isbn", String(256)),
    Column("attribution", String(512), nullable=False),
    Column("license_url", String(256), nullable=False),
    Column("external_transfer", Boolean, nullable=False, server_default=false()),
)
grants = Table(
    "mcp_evidence_grants",
    manifest_metadata,
    Column("principal", String(256), primary_key=True),
    Column("item_id", String(68), primary_key=True),
)

papers = AcademicDocument.__table__
chunks = DocumentChunk.__table__
embeddings = ChunkEmbedding.__table__


def permitted_select(principal: str | None, *, doi=None, isbn=None, item_id=None, identifiers=None):
    validate_candidates(identifiers)
    if identifiers is not None and any(v is not None for v in (doi, isbn, item_id)):
        raise ValueError("Mixed source selectors")
    r, g, p, c = exports.c, grants.c, papers.c, chunks.c
    joined = (
        exports.join(grants, g.item_id == r.item_id)
        .join(papers, and_(p.document_id == r.document_id, p.content_hash == r.document_hash))
        .join(chunks, and_(c.chunk_id == r.chunk_id, c.document_id == p.document_id))
    )
    stmt = (
        select(
            r.item_id,
            r.chunk_id,
            r.source_key,
            r.edition,
            r.locator,
            r.title,
            r.canonical_url,
            c.pdf_page_number.label("pdf_page"),
            r.doi,
            r.isbn,
            r.attribution,
            r.license_url,
            func.substr(c.chunk_text, r.start_char + 1, r.char_count).label("passage"),
        )
        .select_from(joined)
        .where(
            g.principal == principal if principal else false(),
            r.external_transfer.is_(True),
            r.start_char >= 0,
            r.char_count.between(1, 3600),
            func.length(c.chunk_text) >= r.start_char + r.char_count,
            func.length(r.attribution).between(1, 512),
            func.length(r.license_url).between(1, 256),
        )
    )
    if item_id is not None:
        stmt = stmt.where(r.item_id == item_id)
    # Manifest imports require canonical DOI (lowercase) and ISBN (no hyphens/spaces).
    if doi is not None:
        stmt = stmt.where(r.doi == doi)
    if isbn is not None:
        stmt = stmt.where(r.isbn == isbn)
    if identifiers is not None:
        predicates = []
        for kind, column in (("doi", r.doi), ("isbn", r.isbn)):
            values = [value for k, value in identifiers if k == kind]
            if values:
                predicates.append(column.in_(values))
        stmt = stmt.where(or_(*predicates))
    return stmt


def decoded(record: Mapping) -> Evidence | None:
    try:
        item = Evidence(
            record["source_key"],
            record["edition"],
            record["locator"],
            record["title"],
            record["passage"],
            record["canonical_url"],
            record["pdf_page"],
            record["doi"],
            record["isbn"],
            record["attribution"],
            record["license_url"],
        )
    except (ValueError, TypeError):
        return None
    return item if item.id == record["item_id"] else None


class SQLRepository:
    """Accept an owner-provided engine, never open a new deployment or edit a live schema."""

    def __init__(self, engine: Engine, *, max_visible: int = 500):
        if not 1 <= max_visible <= 2000:
            raise ValueError("Invalid scoped corpus capacity")
        self.engine = engine
        self.max_visible = max_visible

    def visible(self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None):
        if not principal:
            return ()
        stmt = permitted_select(
            principal, doi=doi, isbn=isbn, item_id=item_id, identifiers=identifiers
        )
        with self.engine.connect() as conn:
            records = conn.execute(stmt.limit(self.max_visible + 1)).mappings().all()
        if len(records) > self.max_visible:
            # A partial vocabulary would bias BM25; refuse until a scalable
            # permission-partitioned implementation is validated.
            raise RuntimeError("Permitted corpus exceeds local preview capacity")
        return tuple(item for record in records if (item := decoded(record)) is not None)


def dense_statement(principal, allowed_ids, vector, *, model_id, revision):
    """Portable SQL expression compiled for PostgreSQL; cosine distance requires pgvector.

    Scoring over the chunk embedding is optional and is safe ONLY for approved full chunks:
    a partly hidden neighboring sentence must not influence an authorized excerpt's rank.
    """
    r, c, e = exports.c, chunks.c, embeddings.c
    allowed = (
        permitted_select(principal)
        .where(
            r.item_id.in_(tuple(allowed_ids)),
            r.start_char == 0,
            r.char_count == func.length(c.chunk_text),
        )
        .subquery("eligible_full_chunks")
    )
    distance = e.embedding.cosine_distance(list(vector))
    return (
        select(allowed.c.item_id)
        .select_from(allowed.join(embeddings, allowed.c.chunk_id == e.chunk_id))
        .where(e.model_id == model_id, e.model_revision == revision, e.dimension == len(vector))
        .order_by(distance.asc(), allowed.c.item_id)
        .limit(50)
    )


def shared_pgvector_ranker(
    engine: Engine,
    encode_query: Callable[[str], Sequence[float]],
    *,
    model_id: str,
    revision: str,
    dimension: int,
):
    """No model construction. Inject the existing, local query encoder as a dependency."""
    if (
        engine.dialect.name != "postgresql"
        or not model_id
        or not revision
        or not 1 <= dimension <= 4096
    ):
        raise ValueError("PostgreSQL and a pinned embedding profile are required")

    def rank(principal, query, items):
        if not principal or not items:
            return []
        vector = tuple(encode_query(query))
        if len(vector) != dimension or not all(math.isfinite(x) for x in vector) or not any(vector):
            raise ValueError("Invalid query embedding")
        stmt = dense_statement(
            principal, [i.id for i in items], vector, model_id=model_id, revision=revision
        )
        with engine.connect() as conn:
            return list(conn.execute(stmt).scalars())

    return rank
