"""Opt-in recipient-bound read-only SQL profile; no default or migration on import.

The trusted issuer/registered client/audience identifies an authenticated integration.
The independently operator-attested binding identifies its intended recipient. A grant
to read a passage is necessary but not sufficient to transfer it to that recipient.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from mcp.server.auth.provider import AccessToken
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    and_,
    false,
    func,
    select,
)
from sqlalchemy.engine import Engine

from .excerpt_embeddings import EncoderProfile, _check_lifecycle, vectors
from .sql_repository import chunks, decoded, exports, grants, permitted_select

BINDING_BASIS = "operator-reviewed-recipient-binding"
TRANSFER_PERMISSION = "explicit-recipient-excerpt-transfer"
recipient_metadata = MetaData()


def _hash_constraint(column):
    # PostgreSQL-only opt-in store. A reference/digest is not authentication of
    # a reviewer; its authority is the trusted operator's independently verified act.
    return CheckConstraint(f"{column} ~ '^[0-9a-f]{{64}}$'")


bindings = Table(
    "mcp_recipient_bindings",
    recipient_metadata,
    Column("binding_id", String(64), primary_key=True),
    Column("issuer", String(1024), nullable=False),
    Column("audience", String(1024), nullable=False),
    Column("client_id", String(256), nullable=False),
    Column("recipient_id", String(256), nullable=False),
    Column("basis", String(64), nullable=False),
    Column("attestation_sha256", String(64), nullable=False),
    Column("active", Boolean, nullable=False, server_default=false()),
    Column("starts_at", BigInteger, nullable=False),
    Column("expires_at", BigInteger, nullable=False),
    UniqueConstraint("issuer", "audience", "client_id", name="mcp_recipient_unique_client"),
    UniqueConstraint(
        "binding_id",
        "issuer",
        "audience",
        "client_id",
        "recipient_id",
        name="mcp_recipient_unique_binding",
    ),
    CheckConstraint("starts_at > 0 AND expires_at > starts_at"),
    CheckConstraint(f"basis = '{BINDING_BASIS}'"),
    CheckConstraint("recipient_id ~ '^[a-zA-Z0-9][a-zA-Z0-9._:@-]{0,255}$'"),
    CheckConstraint("attestation_sha256 <> repeat('0', 64)"),
    _hash_constraint("binding_id"),
    _hash_constraint("attestation_sha256"),
)

transfers = Table(
    "mcp_recipient_transfers",
    recipient_metadata,
    Column("binding_id", String(64), primary_key=True),
    Column("recipient_id", String(256), primary_key=True),
    Column("issuer", String(1024), nullable=False),
    Column("audience", String(1024), nullable=False),
    Column("client_id", String(256), nullable=False),
    Column("principal", String(256), primary_key=True),
    Column("item_id", String(68), primary_key=True),
    Column("edition", String(256), nullable=False),
    Column("document_hash", String(64), nullable=False),
    Column("locator", String(256), nullable=False),
    Column("excerpt_sha256", String(64), nullable=False),
    Column("permission", String(64), nullable=False),
    Column("authority_sha256", String(64), nullable=False),
    Column("active", Boolean, nullable=False, server_default=false()),
    Column("starts_at", BigInteger, nullable=False),
    Column("expires_at", BigInteger, nullable=False),
    ForeignKeyConstraint(
        ["binding_id", "issuer", "audience", "client_id", "recipient_id"],
        [
            bindings.c.binding_id,
            bindings.c.issuer,
            bindings.c.audience,
            bindings.c.client_id,
            bindings.c.recipient_id,
        ],
        ondelete="CASCADE",
    ),
    # Removing the underlying read grant also withdraws this transfer permission.
    # The additive table has no effect in the legacy schema when not provisioned.
    ForeignKeyConstraint(
        ["principal", "item_id"],
        [grants.c.principal, grants.c.item_id],
        ondelete="CASCADE",
    ),
    CheckConstraint("starts_at > 0 AND expires_at > starts_at"),
    CheckConstraint(f"permission = '{TRANSFER_PERMISSION}'"),
    CheckConstraint("authority_sha256 <> repeat('0', 64)"),
    _hash_constraint("document_hash"),
    _hash_constraint("excerpt_sha256"),
    _hash_constraint("authority_sha256"),
)


def provision_recipient_store(engine: Engine) -> None:
    """Explicit owner-only provisioning into a separately approved candidate schema.

    Existing base release/grant tables must already exist. No service startup,
    read request, import, or production migration invokes this function.
    """
    if engine.dialect.name != "postgresql":
        raise ValueError("PostgreSQL recipient profile required")
    recipient_metadata.create_all(engine)


def _identity(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and value != "*"
        and value.isprintable()
        and not any(c.isspace() for c in value)
    )


def _endpoint(value, *, resource=False):
    if not isinstance(value, str) or not 1 <= len(value) <= 1024:
        return False
    try:
        uri = urlsplit(value)
        return bool(
            uri.hostname
            and (uri.scheme == "https" or (uri.scheme == "http" and uri.hostname == "127.0.0.1"))
            and uri.username is None
            and uri.password is None
            and not (uri.query or uri.fragment)
            and not any(c.isspace() for c in value)
            and (not resource or uri.path == "/mcp")
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class RecipientContext:
    """Request-local verified integration and mapped person. Never a tool input.

    There is deliberately no caller-provided recipient/host field. The SQL
    binding is the authoritative, independently operator-reviewed recipient map.
    """

    issuer: str
    audience: str
    client_id: str
    principal: str

    def __post_init__(self):
        if (
            not _endpoint(self.issuer)
            or not _endpoint(self.audience, resource=True)
            or not _identity(self.client_id)
            or not _identity(self.principal)
        ):
            raise ValueError("Invalid recipient context")


def context_from_verified(token: AccessToken | None, policy) -> RecipientContext | None:
    """Use only an already verified SDK token and its exact trusted policy.

    The authentication middleware must establish AccessToken first. Issuer and
    audience come from that verifier's configured policy, not a client header,
    decoded untrusted token, session ID, or a user-supplied host claim.
    """
    if (
        token is None
        or not isinstance(token, AccessToken)
        or token.client_id not in policy.accepted_clients
        or token.resource != policy.resource
        or "evidence:read" not in token.scopes
        or type(token.expires_at) is not int
        or token.expires_at <= time.time()
        or not _identity(token.subject)
    ):
        return None
    principal = (token.claims or {}).get("evidence_principal")
    try:
        return RecipientContext(policy.issuer, policy.resource, token.client_id, principal)
    except ValueError:
        return None


def recipient_permitted_select(
    context: RecipientContext | None, *, doi=None, isbn=None, item_id=None, identifiers=None
):
    """Existing personal read permission INTERSECT fresh recipient permission."""
    principal = context.principal if isinstance(context, RecipientContext) else None
    stmt = permitted_select(principal, doi=doi, isbn=isbn, item_id=item_id, identifiers=identifiers)
    if not isinstance(context, RecipientContext):
        return stmt.where(false())

    b, t, r, c = bindings.c, transfers.c, exports.c, chunks.c
    now = func.extract("epoch", func.clock_timestamp())
    passage = func.substr(c.chunk_text, r.start_char + 1, r.char_count)
    digest = func.encode(func.sha256(func.convert_to(passage, "UTF8")), "hex")
    # A malformed or drifted binding table must not permit multiple intended
    # recipients for the same verified integration even if uniqueness is absent.
    binding_count = (
        select(func.count())
        .select_from(bindings)
        .where(
            b.issuer == context.issuer,
            b.audience == context.audience,
            b.client_id == context.client_id,
        )
        .scalar_subquery()
    )
    gate = (
        select(1)
        .select_from(
            bindings.join(
                transfers,
                and_(
                    b.binding_id == t.binding_id,
                    b.recipient_id == t.recipient_id,
                    b.issuer == t.issuer,
                    b.audience == t.audience,
                    b.client_id == t.client_id,
                ),
            )
        )
        .where(
            b.issuer == context.issuer,
            b.audience == context.audience,
            b.client_id == context.client_id,
            b.basis == BINDING_BASIS,
            b.recipient_id.op("~")("^[a-zA-Z0-9][a-zA-Z0-9._:@-]{0,255}$"),
            b.attestation_sha256.op("~")("^[0-9a-f]{64}$"),
            b.attestation_sha256 != "0" * 64,
            b.active.is_(True),
            b.starts_at <= now,
            b.expires_at > now,
            t.principal == context.principal,
            t.item_id == r.item_id,
            t.document_hash == r.document_hash,
            t.edition == r.edition,
            t.locator == r.locator,
            t.excerpt_sha256 == digest,
            t.permission == TRANSFER_PERMISSION,
            t.authority_sha256.op("~")("^[0-9a-f]{64}$"),
            t.authority_sha256 != "0" * 64,
            t.active.is_(True),
            t.starts_at <= now,
            t.expires_at > now,
        )
        .correlate(exports, chunks)
        .exists()
    )
    return stmt.where(binding_count == 1, gate)


class RecipientSQLRepository:
    """No bare-principal downgrade; every call issues a fresh scoped SQL read."""

    def __init__(self, engine: Engine, *, max_visible: int = 500, approved_item_ids=None):
        if engine.dialect.name != "postgresql" or not 1 <= max_visible <= 2000:
            raise ValueError("Invalid recipient repository policy")
        if approved_item_ids is not None:
            if (
                not isinstance(approved_item_ids, frozenset)
                or not 1 <= len(approved_item_ids) <= max_visible
                or not all(
                    isinstance(x, str) and re.fullmatch(r"ev1_[0-9a-f]{64}", x)
                    for x in approved_item_ids
                )
            ):
                raise ValueError("Invalid explicit evidence allowlist")
        self.engine, self.max_visible = engine, max_visible
        self.approved_item_ids = approved_item_ids

    def visible(self, context, *, doi=None, isbn=None, item_id=None, identifiers=None):
        if not isinstance(context, RecipientContext):
            return ()
        stmt = recipient_permitted_select(
            context, doi=doi, isbn=isbn, item_id=item_id, identifiers=identifiers
        )
        if self.approved_item_ids is not None:
            # Intersect in SQL, before ranking, for both search and direct fetch.
            stmt = stmt.where(exports.c.item_id.in_(sorted(self.approved_item_ids)))
        with self.engine.connect() as conn:
            records = conn.execute(stmt.limit(self.max_visible + 1)).mappings().all()
        if len(records) > self.max_visible:
            raise RuntimeError("Permitted corpus exceeds local preview capacity")
        return tuple(item for record in records if (item := decoded(record)) is not None)


def recipient_excerpt_statement(context, allowed_ids, profile, vector):
    """Exact released-slice pgvector SQL; recheck recipient AND personal grant."""
    vector = profile.vector(vector)
    r = exports.c
    gated = (
        recipient_permitted_select(context)
        .where(r.item_id.in_(tuple(allowed_ids)))
        .add_columns(r.document_id, r.document_hash, r.start_char, r.char_count)
        .subquery("recipient_eligible_excerpts")
    )
    p, v = gated.c, vectors.c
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
    principal = context.principal if isinstance(context, RecipientContext) else None
    return (
        select(p.item_id)
        .select_from(gated.join(vectors, and_(*agree)))
        .where(
            v.principal == principal if principal else false(),
            v.model_id == profile.model_id,
            v.model_revision == profile.revision,
            v.dimension == profile.dimension,
            v.text_sha256 == func.encode(func.sha256(func.convert_to(p.passage, "UTF8")), "hex"),
        )
        .order_by(v.embedding.cosine_distance(list(vector)), p.item_id)
        .limit(50)
    )


def scoped_recipient_ranker(
    engine: Engine, profile: EncoderProfile, local_encode_query: Callable[[str], Sequence[float]]
):
    if engine.dialect.name != "postgresql":
        raise ValueError("PostgreSQL recipient profile required")

    def rank(context, query, rows):
        if not isinstance(context, RecipientContext) or not rows:
            return []
        with engine.connect() as conn:
            _check_lifecycle(conn)
            stmt = recipient_excerpt_statement(
                context, [r.id for r in rows], profile, local_encode_query(query)
            )
            return list(conn.execute(stmt).scalars())

    return rank
