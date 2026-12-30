"""Independent loopback MCP candidate. No web mount, migrations, issuer or generation."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from starlette.responses import JSONResponse

from .excerpt_embeddings import _check_lifecycle, scoped_excerpt_ranker
from .identifiers import IdentifierGuidance
from .onnx_encoder import PROFILE, LocalONNXEncoder
from .protected import ResourcePolicy, VerifiedAccessTokens, protected_app
from .receipts import add_receipts
from .service import EvidenceService
from .sql_repository import SQLRepository

DSN_ENV = "ECARGO_MCP_DATABASE_URL"
_REQUIRED_TABLES = (
    "papers",
    "paper_chunks",
    "mcp_evidence_releases",
    "mcp_evidence_grants",
    "mcp_excerpt_vectors",
)
_WRITE_NAMES = ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")


def _operator_file(path: Path, limit: int) -> bytes:
    # Operator-controlled files, with atomic replacement allowed for revocation.
    # Fail closed on nonregular files, overly large files, or insecure POSIX modes.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    # On POSIX, do not follow symlinks or block waiting on an accidental FIFO.
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size > limit
            or (os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o022))
        ):
            raise ValueError("Invalid operator file")
        data = handle.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Operator file too large")
        return data


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate configuration key")
        result[key] = value
    return result


def _object(path: Path):
    value = json.loads(_operator_file(path, 262144), object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError("Invalid configuration object")
    return value


def _identity(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and not any(ord(c) < 33 or ord(c) == 127 for c in value)
    )


def _loopback_resource(value: str):
    u = urlsplit(value)
    if (
        u.scheme != "http"
        or u.hostname != "127.0.0.1"
        or u.port is None
        or not 1 <= u.port <= 65535
        or value != f"http://127.0.0.1:{u.port}/mcp"
    ):
        raise ValueError("Candidate requires explicit HTTP loopback resource")
    return u.port


@dataclass(frozen=True)
class Settings:
    issuer: str
    resource: str
    public_keys: dict[str, Path]
    clients: frozenset[str]
    registry: Path
    model_dir: Path | None
    db_role: str
    retrieval_mode: str
    max_visible: int = 500
    available_sources_manifest: Path | None = None
    recipient_profile: str | None = None
    listing_locations_manifest: Path | None = None
    public_bibliography_manifest: Path | None = None
    public_bibliography_sha256: str | None = None


def _local_https_resource(value: str):
    """Explicit local TLS profile, never a public hostname or implicit listener."""
    u = urlsplit(value)
    if (
        u.scheme != "https"
        or u.hostname != "127.0.0.1"
        or u.port is None
        or not 1 <= u.port <= 65535
        or value != f"https://127.0.0.1:{u.port}/mcp"
    ):
        raise ValueError("Candidate requires explicit HTTPS loopback resource")
    return u.port


def read_settings(config_path: Path, *, transport_profile: str = "loopback") -> Settings:
    doc = _object(config_path)
    common = {
        "issuer",
        "resource",
        "public_keys",
        "clients",
        "registry",
        "db_role",
        "retrieval_mode",
    }
    model = {"model_dir", "model_id", "model_revision"}
    # Only the operator can opt lexical mode into a larger bounded snapshot.
    # Dense/hybrid remain on the existing 500-row policy; a supplied key in
    # those modes is rejected even when its value is 500.
    max_visible = doc.get("max_visible", 500)
    if "max_visible" in doc and (
        doc.get("retrieval_mode") != "bm25"
        or type(max_visible) is not int
        or not 1 <= max_visible <= 2000
    ):
        raise ValueError("Invalid lexical snapshot capacity")
    sources_manifest = doc.get("available_sources_manifest")
    if "available_sources_manifest" in doc and (
        not isinstance(sources_manifest, str) or not sources_manifest
    ):
        raise ValueError("Invalid available-sources manifest")
    recipient_profile = doc.get("recipient_profile")
    if "recipient_profile" in doc and recipient_profile != "recipient-bound-v1":
        raise ValueError("Invalid explicit recipient profile")
    locations_manifest = doc.get("listing_locations_manifest")
    if "listing_locations_manifest" in doc and (
        not isinstance(locations_manifest, str)
        or not locations_manifest
        or recipient_profile != "recipient-bound-v1"
        or transport_profile != "loopback"
    ):
        raise ValueError("Listing locations requires explicit local HTTP recipient profile")
    bibliography_manifest=doc.get("public_bibliography_manifest")
    bibliography_sha=doc.get("public_bibliography_sha256")
    if "public_bibliography_manifest" in doc or "public_bibliography_sha256" in doc:
        if (not isinstance(bibliography_manifest,str) or not bibliography_manifest
                or Path(bibliography_manifest).is_absolute() or ".." in Path(bibliography_manifest).parts
                or not isinstance(bibliography_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",bibliography_sha)
                or recipient_profile!="recipient-bound-v1"):
            raise ValueError("Explicit paired publication catalog manifest/digest and recipient profile required")
    fields = set(doc) - {
        "max_visible",
        "available_sources_manifest",
        "recipient_profile",
        "listing_locations_manifest",
        "public_bibliography_manifest",
        "public_bibliography_sha256",
    }
    # A legacy BM25 config may have the complete recognized model fields. They
    # are never loaded in lexical mode. An incomplete or unknown profile is an error.
    has_profile = fields == common | model
    if not has_profile and not (fields == common and doc.get("retrieval_mode") == "bm25"):
        raise ValueError("Missing or unexpected candidate settings")
    if has_profile and (
        doc["model_id"] != PROFILE.model_id
        or doc["model_revision"] != PROFILE.revision
        or not isinstance(doc["model_dir"], str)
        or not doc["model_dir"]
    ):
        raise ValueError("Unsupported encoder profile")
    clients = doc["clients"]
    keys = doc["public_keys"]
    if (
        not isinstance(clients, list)
        or not clients
        or not all(_identity(c) and c != "*" for c in clients)
        or len(clients) != len(set(clients))
        or not isinstance(keys, dict)
        or not keys
        or not all(_identity(k) and isinstance(v, str) and v for k, v in keys.items())
        or not isinstance(doc["db_role"], str)
        or not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", doc["db_role"])
        or doc["retrieval_mode"] not in {"bm25", "dense", "hybrid"}
        or not isinstance(doc["issuer"], str)
        or not isinstance(doc["resource"], str)
        or not isinstance(doc["registry"], str)
        or not doc["registry"]
    ):
        raise ValueError("Invalid candidate settings")
    if transport_profile == "loopback":
        _loopback_resource(doc["resource"])
    elif transport_profile == "local_https":
        _local_https_resource(doc["resource"])
    else:
        raise ValueError("Invalid explicit transport profile")
    issuer = urlsplit(doc["issuer"])
    if transport_profile == "local_https" and issuer.scheme != "https":
        raise ValueError("Local HTTPS profile requires HTTPS issuer")
    if (
        not issuer.hostname
        or issuer.query
        or issuer.fragment
        or issuer.username is not None
        or issuer.password is not None
        or any(c.isspace() for c in doc["issuer"])
        or not (
            issuer.scheme == "https" or (issuer.scheme == "http" and issuer.hostname == "127.0.0.1")
        )
    ):
        raise ValueError("Invalid explicit issuer")
    root = config_path.resolve().parent
    return Settings(
        doc["issuer"],
        doc["resource"],
        {k: root / v for k, v in keys.items()},
        frozenset(clients),
        root / doc["registry"],
        root / doc["model_dir"] if has_profile and doc["retrieval_mode"] != "bm25" else None,
        doc["db_role"],
        doc["retrieval_mode"],
        max_visible,
        root / sources_manifest if sources_manifest else None,
        recipient_profile,
        root / locations_manifest if locations_manifest else None,
        root / bibliography_manifest if bibliography_manifest else None,
        bibliography_sha,
    )


def _policy(settings: Settings):
    public = {}
    for kid, path in settings.public_keys.items():
        key = serialization.load_pem_public_key(_operator_file(path, 16384))
        if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
            raise ValueError("Explicit RSA verification keys required")
        public[kid] = key
    return ResourcePolicy(settings.issuer, settings.resource, public, settings.clients)


def read_registry(settings: Settings):
    doc = _object(settings.registry)
    if set(doc) != {"subjects", "active_tokens"}:
        raise ValueError("Invalid registry")
    subjects, tokens = doc["subjects"], doc["active_tokens"]
    if (
        not isinstance(subjects, dict)
        or not all(
            _identity(k) and _identity(v) and k != "*" and v != "*" for k, v in subjects.items()
        )
        or len(subjects.values()) != len(set(subjects.values()))
        or not isinstance(tokens, list)
    ):
        raise ValueError("Invalid registry")
    active = {}
    for row in tokens:
        if (
            not isinstance(row, dict)
            or set(row) != {"subject", "client_id", "jti", "expires_at"}
            or not all(_identity(row[k]) for k in ("subject", "client_id", "jti"))
            or row["subject"] not in subjects
            or row["client_id"] not in settings.clients
            or type(row["expires_at"]) is not int
            or row["expires_at"] <= 0
        ):
            raise ValueError("Invalid registry")
        index = (row["subject"], row["client_id"], row["jti"])
        if index in active:
            raise ValueError("Duplicate active token")
        active[index] = row["expires_at"]
    return subjects, active


class RegistryVerifier(VerifiedAccessTokens):
    """Use a single fresh, validated operator registry snapshot on each request."""

    def __init__(self, settings: Settings):
        self.settings = settings
        super().__init__(_policy(settings), lambda *_: None, lambda *_: False)

    async def verify_token(self, token: str):
        try:
            subjects, active = read_registry(self.settings)
        except (OSError, ValueError, TypeError):
            return None
        # No raw token values in this registry. The issuer signs access tokens
        # independently; both signed expiry and local activity expiry must pass.
        verifier = VerifiedAccessTokens(
            self.policy,
            lambda iss, sub: subjects.get(sub) if iss == self.settings.issuer else None,
            lambda sub, client, jti: active.get((sub, client, jti), 0) > time.time(),
        )
        return await verifier.verify_token(token)


def _database_url(expected_role: str):
    raw = os.environ.get(DSN_ENV)
    if not raw:
        raise ValueError("Explicit reader DSN required")
    try:
        url = make_url(raw)
        valid = (
            url.drivername == "postgresql+psycopg"
            and url.username == expected_role
            and bool(url.password)
            and url.host == "127.0.0.1"
            and bool(url.port)
            and bool(url.database)
            and not url.query
        )
    except (ArgumentError, ValueError, TypeError):
        valid = False
    if not valid:
        raise ValueError("Invalid candidate reader DSN")
    return url


def _reader_preflight(engine, role: str, *, recipient_bound: bool = False):
    with engine.connect() as conn:
        who = (
            conn.execute(
                text("""
            SELECT current_user AS actor, session_user AS login, r.rolsuper,
                   r.rolcreaterole, r.rolcreatedb, r.rolreplication, r.rolbypassrls,
                   EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid) AS member,
                   has_database_privilege(r.rolname,current_database(),'CREATE') AS dbcreate,
                   has_database_privilege(r.rolname,current_database(),'TEMP') AS dbtemp,
                   has_schema_privilege(r.rolname,'public','CREATE') AS schemacreate,
                   EXISTS (SELECT 1 FROM pg_database d
                           WHERE d.datname=current_database() AND d.datdba=r.oid) AS dbowner,
                   EXISTS (SELECT 1 FROM pg_namespace n
                           WHERE n.nspowner=r.oid AND n.nspname='public') AS schemaowner
            FROM pg_roles r WHERE r.rolname=current_user
        """)
            )
            .mappings()
            .one()
        )
        if (
            who["actor"] != role
            or who["login"] != role
            or any(who[n] for n in who if n not in {"actor", "login"})
            or conn.scalar(text("SHOW transaction_read_only")) != "on"
            or conn.scalar(text("SHOW default_transaction_read_only")) != "on"
        ):
            raise ValueError("Unsafe database reader privileges")
        # Refuse ownership or effective DML anywhere in the application database,
        # not just the five expected relations (system catalogs excluded).
        if conn.scalar(
            text("""
            SELECT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname NOT IN ('pg_catalog','information_schema')
                   AND n.nspname NOT LIKE 'pg_%'
                   AND (
                       c.relowner=(SELECT oid FROM pg_roles WHERE rolname=current_user)
                       OR CASE WHEN c.relkind IN ('r','p','v','m','f') THEN
                           (has_table_privilege(current_user,c.oid,
                             'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                            OR has_any_column_privilege(current_user,c.oid,
                             'INSERT,UPDATE,REFERENCES'))
                          WHEN c.relkind='S' THEN
                           has_sequence_privilege(current_user,c.oid,'USAGE,UPDATE')
                          ELSE FALSE END
                   )
            )
        """)
        ) or conn.scalar(
            text("""
            SELECT EXISTS (
                SELECT 1 FROM pg_namespace n
                 WHERE n.nspname NOT IN ('pg_catalog','information_schema')
                   AND n.nspname NOT LIKE 'pg_%'
                   AND has_schema_privilege(current_user,n.oid,'CREATE')
            )
        """)
        ):
            raise ValueError("Unsafe database reader object privileges")
        tables = _REQUIRED_TABLES
        if recipient_bound:
            tables += ("mcp_recipient_bindings", "mcp_recipient_transfers")
        for relation in tables:
            # Relation names are fixed module constants; privilege strings are bound.
            name = f"public.{relation}"
            row = (
                conn.execute(
                    text("""
                    SELECT c.relkind AS kind, c.relowner=r.oid AS owner,
                           has_table_privilege(r.rolname,c.oid,'SELECT') AS readable
                    FROM pg_class c JOIN pg_roles r ON r.rolname=current_user
                    WHERE c.oid=to_regclass(:name)
                """),
                    {"name": name},
                )
                .mappings()
                .one_or_none()
            )
            if row is None or row["kind"] not in {"r", "p"} or row["owner"] or not row["readable"]:
                raise ValueError("Unsafe database reader relation")
            for privilege in _WRITE_NAMES:
                if conn.scalar(
                    text("SELECT has_table_privilege(current_user,:name,:p)"),
                    {"name": name, "p": privilege},
                ):
                    raise ValueError("Unsafe database reader write privilege")
            # PostgreSQL supports individual-column DML grants independently.
            for privilege in ("INSERT", "UPDATE", "REFERENCES"):
                if conn.scalar(
                    text("SELECT has_any_column_privilege(current_user,:name,:p)"),
                    {"name": name, "p": privilege},
                ):
                    raise ValueError("Unsafe database reader column write privilege")
        _check_lifecycle(conn)


class SafeEvidenceService(EvidenceService):
    """Never expose driver/model exception detail via MCP or traceback."""

    def __init__(self, *args, receipt_resource=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.receipt_resource = receipt_resource

    def search(self, principal, query):
        try:
            return super().search(principal, query)
        except IdentifierGuidance:
            # Adapter emits the fixed, visibility-independent operational message.
            raise
        except ValueError:
            raise ToolError("Invalid input or unavailable") from None
        except Exception:
            raise ToolError("Service unavailable") from None

    def fetch(self, principal, item_id):
        try:
            doc = super().fetch(principal, item_id)
            if self.receipt_resource:
                doc["metadata"]["receipt_url"] = f"{self.receipt_resource}/receipts/{doc['id']}"
            return doc
        except LookupError:
            raise LookupError("Evidence unavailable") from None
        except Exception:
            raise ToolError("Service unavailable") from None


def build_candidate(config_path: str | Path, *, transport_profile: str = "loopback"):
    """Build only after mandatory model, registry, PG and reader preflights pass."""
    engine = None
    try:
        settings = read_settings(Path(config_path), transport_profile=transport_profile)
        verifier = RegistryVerifier(settings)
        read_registry(settings)
        engine = create_engine(
            _database_url(settings.db_role),
            hide_parameters=True,
            echo=False,
            pool_pre_ping=True,
            pool_size=4,
            max_overflow=0,
            pool_timeout=2,
            connect_args={
                "connect_timeout": 4,
                "options": (
                    "-c default_transaction_read_only=on -c statement_timeout=5000 "
                    "-c lock_timeout=1000 -c idle_in_transaction_session_timeout=10000 "
                    "-c search_path=pg_catalog,public"
                ),
            },
        )
        recipient_bound = settings.recipient_profile == "recipient-bound-v1"
        _reader_preflight(engine, settings.db_role, recipient_bound=recipient_bound)
        resolver = None
        if recipient_bound:
            from .recipient_access import (
                RecipientSQLRepository,
                context_from_verified,
                scoped_recipient_ranker,
            )

            repository = RecipientSQLRepository(engine, max_visible=settings.max_visible)
            resolver = partial(context_from_verified, policy=verifier.policy)
        else:
            repository = SQLRepository(engine, max_visible=settings.max_visible)
        dense_ranker = None
        if settings.retrieval_mode != "bm25":
            if settings.model_dir is None:
                raise ValueError("The requested ranking mode requires an encoder")
            encoder = LocalONNXEncoder(settings.model_dir)
            dense_ranker = (
                scoped_recipient_ranker(engine, PROFILE, encoder.encode_query)
                if recipient_bound
                else scoped_excerpt_ranker(engine, PROFILE, encoder.encode_query)
            )
        service = SafeEvidenceService(
            repository,
            scoped_dense=dense_ranker,
            retrieval_mode=settings.retrieval_mode,
            receipt_resource=settings.resource,
        )
        catalog = None
        if settings.available_sources_manifest is not None:
            from .available_sources import AvailableSources

            catalog = AvailableSources(
                settings.available_sources_manifest,
                settings.resource,
                settings.issuer,
                settings.clients,
            )
            catalog.ready()
        locations = None
        if settings.listing_locations_manifest is not None:
            from .listing_locations import ListingLocations

            locations = ListingLocations(
                settings.listing_locations_manifest,
                settings.resource,
                settings.issuer,
                settings.clients,
            )
            locations.ready()
        publication_catalog=None
        if settings.public_bibliography_manifest is not None:
            from .public_bibliography import PublicBibliography
            publication_catalog=PublicBibliography(settings.public_bibliography_manifest,settings.public_bibliography_sha256)
            publication_catalog.ready()
        optional_locations = {"listing_locations": locations} if locations is not None else {}
        if publication_catalog is not None:
            optional_locations["public_bibliography"]=publication_catalog
        app = protected_app(
            service,
            verifier,
            available_sources=catalog,
            access_context=resolver,
            **optional_locations,
        )
        add_receipts(app, service, settings.resource, access_context=resolver)

        def health(request):
            try:
                read_registry(settings)
                _reader_preflight(engine, settings.db_role, recipient_bound=recipient_bound)
                if catalog is not None:
                    catalog.ready()
                if locations is not None:
                    locations.ready()
                if publication_catalog is not None:
                    publication_catalog.ready()
            except Exception:
                return JSONResponse(
                    {"status": "unavailable"},
                    status_code=503,
                    headers={"Cache-Control": "no-store"},
                )
            return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})

        app.add_route("/healthz", health, methods=["GET"])
        # Preserve SDK's existing lifespan manager while disposing our own engine.
        original_lifespan = app.router.lifespan_context
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def lifespan(application):
            try:
                async with original_lifespan(application) as state:
                    yield state
            finally:
                engine.dispose()

        app.router.lifespan_context = lifespan
        return app
    except Exception:
        if engine is not None:
            engine.dispose()
        raise RuntimeError("MCP candidate unavailable") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        port = _loopback_resource(read_settings(args.config).resource)
        application = build_candidate(args.config)
    except Exception:
        parser.exit(1, "MCP candidate unavailable; inspect operator configuration locally.\n")
    import uvicorn

    uvicorn.run(
        application,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
