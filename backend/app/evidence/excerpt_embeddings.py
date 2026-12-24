"""Optional native PG store for vectors derived ONLY from rights-reviewed excerpts.

Explicit offline provisioning; importing/constructing this module performs no I/O.
A trusted local encoder is injected; no model loading, forwarding or network calls here.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    and_,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, Engine

from .sql_repository import decoded, exports, permitted_select

excerpt_schema = MetaData()
vectors = Table(
    "mcp_excerpt_vectors",
    excerpt_schema,
    Column("principal", String(256), primary_key=True),
    Column("item_id", String(68), primary_key=True),
    Column("model_id", String(256), primary_key=True),
    Column("model_revision", String(128), primary_key=True),
    Column("dimension", Integer, primary_key=True),
    Column("document_id", String(32), nullable=False),
    Column("document_hash", String(64), nullable=False),
    Column("chunk_id", String(64), nullable=False),
    Column("edition", String(256), nullable=False),
    Column("start_char", Integer, nullable=False),
    Column("char_count", Integer, nullable=False),
    Column("text_sha256", String(64), nullable=False),
    Column("embedding", Vector(), nullable=False),
    CheckConstraint(
        "dimension BETWEEN 1 AND 4096 AND vector_dims(embedding) = dimension",
        name="mcp_excerpt_vector_dims",
    ),
)
# Owner-installed triggers only on the NEW MCP approval tables. A revoke followed
# by restoring identical values must not resurrect a previously cached embedding.
# No functions/triggers are added to the existing Web corpus.
_TRIGGERS = (
    (
        "mcp_evidence_grants",
        "mcp_grant_purge_vector",
        "WHERE principal = OLD.principal AND item_id = OLD.item_id",
    ),
    ("mcp_evidence_releases", "mcp_release_purge_vector", "WHERE item_id = OLD.item_id"),
)


def provision_excerpt_store(engine: Engine) -> None:
    """Explicit DDL for a private, trusted schema only; not a runtime migration."""
    if engine.dialect.name != "postgresql":
        raise ValueError("PostgreSQL required")
    with engine.begin() as conn:
        excerpt_schema.create_all(conn)
        conn.exec_driver_sql("""
            CREATE OR REPLACE FUNCTION mcp_clear_excerpt_cache() RETURNS trigger
            LANGUAGE plpgsql SET search_path FROM CURRENT AS $body$
            BEGIN DELETE FROM mcp_excerpt_vectors; RETURN NULL; END $body$;
        """)
        for parent, trigger, predicate in _TRIGGERS:
            conn.exec_driver_sql(f"""
                CREATE OR REPLACE TRIGGER {trigger}_bulk AFTER TRUNCATE ON {parent}
                FOR EACH STATEMENT EXECUTE FUNCTION mcp_clear_excerpt_cache()
            """)
            # Identifiers/predicates are module constants. Freeze the operator's
            # trusted search path when creating functions instead of trusting readers.
            conn.exec_driver_sql(f"""
                CREATE OR REPLACE FUNCTION {trigger}() RETURNS trigger
                LANGUAGE plpgsql SET search_path FROM CURRENT AS $body$
                BEGIN
                    DELETE FROM mcp_excerpt_vectors {predicate};
                    RETURN OLD;
                END $body$;
            """)
            conn.exec_driver_sql(f"""
                CREATE OR REPLACE TRIGGER {trigger} AFTER UPDATE OR DELETE ON {parent}
                FOR EACH ROW EXECUTE FUNCTION {trigger}()
            """)


def _check_lifecycle(conn: Connection) -> None:
    expected = [(p, t, t + "()") for p, t, _ in _TRIGGERS]
    expected += [(p, t + "_bulk", "mcp_clear_excerpt_cache()") for p, t, _ in _TRIGGERS]
    for parent, trigger, function in expected:
        enabled = conn.scalar(
            text("""
            SELECT EXISTS(
                SELECT 1 FROM pg_trigger
                 WHERE tgrelid = to_regclass(:parent) AND tgname = :name
                   AND tgfoid = to_regprocedure(:function_name)
                   AND NOT tgisinternal AND tgenabled IN ('O','A'))
        """),
            {"parent": parent, "name": trigger, "function_name": function},
        )
        if not enabled:
            raise RuntimeError("Excerpt lifecycle controls are unavailable")


@dataclass(frozen=True)
class EncoderProfile:
    model_id: str
    revision: str
    dimension: int

    def __post_init__(self):
        if (
            not isinstance(self.model_id, str)
            or not 1 <= len(self.model_id.strip()) <= 256
            or not isinstance(self.revision, str)
            or not 1 <= len(self.revision.strip()) <= 128
            or type(self.dimension) is not int
            or not 1 <= self.dimension <= 4096
        ):
            raise ValueError("Invalid pinned encoder profile")

    def vector(self, raw: Sequence[float]) -> tuple[float, ...]:
        output = tuple(float(v) for v in raw)
        if (
            len(output) != self.dimension
            or not all(math.isfinite(v) for v in output)
            or not any(output)
        ):
            raise ValueError("Invalid excerpt embedding")
        return output


def _bound_select(principal: str | None, item_id: str | None = None):
    r = exports.c
    return permitted_select(principal, item_id=item_id).add_columns(
        r.document_id, r.document_hash, r.start_char, r.char_count
    )


def index_approved_excerpt(
    engine: Engine,
    principal: str,
    item_id: str,
    profile: EncoderProfile,
    local_encode: Callable[[str], Sequence[float]],
) -> bool:
    """Admin action: encode the verified substring, never the parent text or title.

    On an unknown, revoked, changed or ineligible release return False WITHOUT calling
    the encoder. Lock the approval and source joins until the embedded text is stored.
    """
    if engine.dialect.name != "postgresql" or not principal:
        return False
    with engine.begin() as conn:
        _check_lifecycle(conn)
        record = (
            conn.execute(_bound_select(principal, item_id).with_for_update(read=True))
            .mappings()
            .one_or_none()
        )
        item = decoded(record) if record is not None else None
        if item is None:
            return False
        vec = profile.vector(local_encode(item.text))
        vals = {
            "principal": principal,
            "item_id": item_id,
            "model_id": profile.model_id,
            "model_revision": profile.revision,
            "dimension": profile.dimension,
            "text_sha256": hashlib.sha256(item.text.encode()).hexdigest(),
            "embedding": list(vec),
        }
        for key in (
            "document_id",
            "document_hash",
            "chunk_id",
            "edition",
            "start_char",
            "char_count",
        ):
            vals[key] = record[key]
        stmt = insert(vectors).values(**vals)
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=list(vectors.primary_key.columns),
                set_={k: v for k, v in vals.items() if k not in vectors.primary_key.columns},
            )
        )
        return True


def excerpt_statement(principal, allowed_ids, profile, vector):
    vector = profile.vector(vector)
    permitted = (
        _bound_select(principal)
        .where(exports.c.item_id.in_(tuple(allowed_ids)))
        .subquery("eligible_excerpts")
    )
    p, v = permitted.c, vectors.c
    # The digest is computed in PostgreSQL over the current, permitted UTF-8
    # substring; importing vectors with an incorrect span cannot influence ranking.
    agree = [
        p[k] == v[k]
        for k in (
            "item_id",
            "document_id",
            "document_hash",
            "chunk_id",
            "edition",
            "start_char",
            "char_count",
        )
    ]
    return (
        select(p.item_id)
        .select_from(permitted.join(vectors, and_(*agree)))
        .where(
            v.principal == principal,
            v.model_id == profile.model_id,
            v.model_revision == profile.revision,
            v.dimension == profile.dimension,
            v.text_sha256 == func.encode(func.sha256(func.convert_to(p.passage, "UTF8")), "hex"),
        )
        .order_by(v.embedding.cosine_distance(list(vector)), p.item_id)
        .limit(50)
    )


def scoped_excerpt_ranker(
    engine: Engine, profile: EncoderProfile, local_encode_query: Callable[[str], Sequence[float]]
):
    if engine.dialect.name != "postgresql":
        raise ValueError("PostgreSQL required")

    def rank(principal, query, rows):
        if not principal or not rows:
            return []
        # Recheck live ACL in the SQL regardless of the candidate list's contents.
        with engine.connect() as conn:
            _check_lifecycle(conn)
            stmt = excerpt_statement(
                principal, [r.id for r in rows], profile, local_encode_query(query)
            )
            return list(conn.execute(stmt).scalars())

    return rank
