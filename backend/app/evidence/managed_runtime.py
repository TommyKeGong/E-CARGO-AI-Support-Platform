"""Explicit operator-only managed-issuer HTTPS loopback candidate.

No production gateway, local authorization server, source migration, model, or
credential discovery. The existing HTTP/JWT launcher is unchanged.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import stat
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from starlette.responses import JSONResponse

from .candidate_runtime import (
    SafeEvidenceService,
    _local_https_resource,
    _object,
    _operator_file,
    _reader_preflight,
)
from .issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from .protected import protected_app
from .receipts import add_receipts
from .recipient_access import RecipientSQLRepository, context_from_verified

PROFILE = "managed-issuer-local-https-v1"
RECIPIENT = "recipient-bound-v1"
DATABASE_ENV = "ECARGO_MCP_MANAGED_DATABASE_URL"
SECRET_ENV = "ECARGO_MCP_MANAGED_INTROSPECTION_SECRET"
MAX_READERS = 512
MAX_CLIENTS = 16
MAX_VISIBLE = 500
MAX_MANAGED_IN_FLIGHT = 8
_FIELDS = frozenset({
    "profile", "recipient_profile", "retrieval_mode", "resource", "issuer",
    "introspection_endpoint", "introspection_client_id", "clients",
    "reader_map", "issuer_ca", "server_certificate", "server_private_key",
    "db_role", "db_name",
})


@dataclass(frozen=True)
class ManagedSettings:
    resource: str
    issuer: str
    endpoint: str
    clients: frozenset[str]
    introspection_client_id: str
    reader_map: Path
    issuer_ca: Path
    server_certificate: Path
    server_private_key: Path
    db_role: str
    db_name: str


def _id(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and value != "*"
        and value.isascii()
        and all(c.isprintable() and not c.isspace() for c in value)
    )


def _loopback_authority(value, *, endpoint=False):
    """No hostname resolution; require exact HTTPS loopback and explicit port."""
    if (
        not isinstance(value, str)
        or not value.isascii()
        or len(value) > 1024
        or any(not c.isprintable() or c.isspace() for c in value)
    ):
        raise ValueError("Invalid local authority")
    u = urlsplit(value)
    if (
        u.scheme != "https"
        or u.hostname != "127.0.0.1"
        or u.port is None
        or not 1 <= u.port <= 65535
        or u.netloc != f"127.0.0.1:{u.port}"
        or u.username is not None
        or u.password is not None
        or "?" in value
        or "#" in value
        or not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)*", u.path)
        or any(part in (".", "..") for part in u.path.split("/"))
        or (endpoint and not u.path)
        or value != f"https://{u.netloc}{u.path}"
    ):
        raise ValueError("Invalid local authority")
    return u.port


def _private_directory(path):
    # This candidate's TLS private-file boundary deliberately uses POSIX DAC.
    # A different OS/operator model requires a separate reviewed implementation.
    if os.name != "posix" or path.is_symlink():
        raise ValueError("Private POSIX operator directory required")
    info = path.stat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Private POSIX operator directory required")
    return path.resolve(strict=True)


def _local_file(root, name):
    # Restrict all auxiliary paths to a distinct filename within the explicitly
    # selected, owner-private directory. No traversal or absolute-path fallback.
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", name)
        or name in (".", "..")
    ):
        raise ValueError("Explicit local filename required")
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid local operator file")
    return path


def read_settings(config_path: Path, *, enabled=False):
    if enabled is not True:
        raise ValueError("Explicit managed-local enablement required")
    config_path = Path(config_path)
    root = _private_directory(config_path.parent)
    if config_path.is_symlink() or not config_path.is_file():
        raise ValueError("Invalid local configuration file")
    doc = _object(config_path)
    if (
        set(doc) != _FIELDS
        or doc["profile"] != PROFILE
        or doc["recipient_profile"] != RECIPIENT
        or doc["retrieval_mode"] != "bm25"
    ):
        raise ValueError("Exact managed-recipient local profile required")
    if not isinstance(doc["resource"], str):
        raise ValueError("Explicit HTTPS resource required")
    port = _local_https_resource(doc["resource"])
    issuer_port = _loopback_authority(doc["issuer"])
    endpoint_port = _loopback_authority(doc["introspection_endpoint"], endpoint=True)
    if issuer_port != endpoint_port or issuer_port == port:
        raise ValueError("Separate explicitly pinned local issuer origin required")
    clients = doc["clients"]
    resource_id = doc["introspection_client_id"]
    if (
        not isinstance(clients, list)
        or not 1 <= len(clients) <= MAX_CLIENTS
        or not all(_id(x) for x in clients)
        or len(set(clients)) != len(clients)
        or not _id(resource_id)
        or resource_id in clients
    ):
        raise ValueError("Explicit distinct resource and receiving clients required")
    # Deliberately distinct first-pilot DB/role names and environment variable.
    # The default website DB, old HTTP launcher and their environment are not used.
    if (
        not isinstance(doc["db_role"], str)
        or not re.fullmatch(r"mcp_managed_reader_[a-z0-9_]{1,44}", doc["db_role"])
        or not isinstance(doc["db_name"], str)
        or not re.fullmatch(r"mcp_managed_pilot_[a-z0-9_]{1,44}", doc["db_name"])
    ):
        raise ValueError("Separate managed-pilot database and reader role required")
    files = tuple(_local_file(root, doc[k]) for k in (
        "reader_map", "issuer_ca", "server_certificate", "server_private_key"
    ))
    if len(set(files)) != len(files) or config_path.resolve() in files:
        raise ValueError("Distinct operator files required")
    return ManagedSettings(
        doc["resource"], doc["issuer"], doc["introspection_endpoint"],
        frozenset(clients), resource_id, *files, doc["db_role"], doc["db_name"]
    )


def read_reader_map(settings):
    # Current exact verified issuer/subject/client -> local person. No wildcard,
    # environment-derived fallback, or positive cache. A valid empty map denies all.
    doc = _object(settings.reader_map)
    if (
        set(doc) != {"bindings"}
        or not isinstance(doc["bindings"], list)
        or len(doc["bindings"]) > MAX_READERS
    ):
        raise ValueError("Invalid reader map")
    result, by_subject, by_principal = {}, {}, {}
    for row in doc["bindings"]:
        if not isinstance(row, dict) or set(row) != {"subject", "client_id", "principal"}:
            raise ValueError("Invalid reader mapping")
        sub, client, person = (row[k] for k in ("subject", "client_id", "principal"))
        if not all(_id(x) for x in (sub, client, person)) or client not in settings.clients:
            raise ValueError("Invalid reader mapping")
        key = (settings.issuer, sub, client)
        if (
            key in result
            or (sub in by_subject and by_subject[sub] != person)
            or (person in by_principal and by_principal[person] != sub)
        ):
            raise ValueError("Duplicate or conflicting reader mapping")
        result[key] = person
        by_subject[sub] = person
        by_principal[person] = sub
    return result


def _trust_context(settings):
    # Only this operator-pinned local test CA is trusted for introspection.
    # Hostname/IP SAN and certificate validation remain mandatory.
    ca = _operator_file(settings.issuer_ca, 65536).decode("ascii")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=ca)
    return context


def _server_tls_preflight(settings):
    _operator_file(settings.server_certificate, 65536)
    info = settings.server_private_key.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Private TLS key permissions required")
    _operator_file(settings.server_private_key, 65536)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    # The private configuration directory is trusted and operator-owned.
    context.load_cert_chain(
        str(settings.server_certificate), str(settings.server_private_key), password=""
    )
    return context


def validate_files(settings):
    read_reader_map(settings)
    trust = _trust_context(settings)
    _server_tls_preflight(settings)
    return trust


def _database_url(settings, *, env_name=DATABASE_ENV):
    raw = os.environ.get(env_name)
    if not raw:
        raise ValueError("Explicit managed candidate reader DSN required")
    try:
        url = make_url(raw)
        valid = (
            url.drivername == "postgresql+psycopg"
            and url.username == settings.db_role
            and bool(url.password)
            and url.host == "127.0.0.1"
            and isinstance(url.port, int)
            and 1 <= url.port <= 65535
            and url.database == settings.db_name
            and not url.query
        )
    except (ArgumentError, ValueError, TypeError):
        valid = False
    if not valid:
        raise ValueError("Invalid managed candidate reader DSN")
    return url


def _issuer_secret(*, env_name=SECRET_ENV):
    value = os.environ.get(env_name)
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 4096
        or not value.isascii()
        or any(not c.isprintable() for c in value)
    ):
        raise ValueError("Explicit managed resource introspection credential required")
    return value


def _reader_engine(settings, *, env_name=DATABASE_ENV):
    return create_engine(
        _database_url(settings, env_name=env_name),
        hide_parameters=True,
        echo=False,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=2,
        connect_args={
            "connect_timeout": 4,
            "options": (
                "-c default_transaction_read_only=on -c statement_timeout=5000 "
                "-c lock_timeout=1000 -c idle_in_transaction_session_timeout=10000 "
                "-c search_path=pg_catalog,public"
            )
        },
    )


class ManagedRequestAdmission:
    """Bound slow managed-authority work before SDK token authentication.

    This opt-in local transport is stateless JSON HTTP. Saturated requests
    receive a temporary 503 rather than a fake invalid-credential challenge.
    No authentication decision or content is cached, and no requester
    identity is derived from a header by this admission guard.
    """

    def __init__(self, app):
        self.app = app
        self._slots = BoundedSemaphore(MAX_MANAGED_IN_FLIGHT)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        authorization_present = any(
            name.lower() == b"authorization" for name, _ in scope.get("headers", ())
        )
        # Also gate Authorization-bearing health/metadata/other paths, since
        # the outer authentication middleware may otherwise introspect there.
        if not (path == "/mcp" or path.startswith("/mcp/") or authorization_present):
            await self.app(scope, receive, send)
            return
        if not self._slots.acquire(blocking=False):
            await JSONResponse(
                {"status": "temporarily_unavailable"},
                status_code=503,
                headers={
                    "Retry-After": "1", "Cache-Control": "no-store, private",
                    "Vary": "Authorization",
                },
            )(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            self._slots.release()


@dataclass(frozen=True)
class Prepared:
    app: object
    settings: ManagedSettings


def build_managed_candidate(config_path, *, enabled=False):
    """Explicit local opt-in; no alternate repository, listener or old JWT mode."""
    try:
        settings = read_settings(Path(config_path), enabled=enabled)
        trust = validate_files(settings)
        secret = _issuer_secret()
        return _prepare_managed(settings, trust, secret)
    except Exception:
        raise RuntimeError("Managed MCP candidate unavailable") from None


def _prepare_managed(
    settings, trust, secret, *, reader_loader=read_reader_map,
    database_env=DATABASE_ENV, approved_item_ids=None, public_bibliography=None,
):
    """Assemble the same recipient-bound service after profile-specific validation."""
    engine = None
    try:
        policy = IntrospectionPolicy(
            settings.issuer, settings.resource, settings.endpoint, settings.clients
        )
        verifier = IntrospectionVerifier(
            policy, settings.introspection_client_id, secret,
            lambda iss, subject, client: reader_loader(settings).get((iss, subject, client)),
            enabled=True, ssl_context=trust,
        )
        engine = _reader_engine(settings, env_name=database_env)
        if engine.dialect.name != "postgresql":
            raise ValueError("Managed candidate requires PostgreSQL recipient store")
        _reader_preflight(engine, settings.db_role, recipient_bound=True)
        repository = RecipientSQLRepository(
            engine,
            max_visible=MAX_VISIBLE if approved_item_ids is None else len(approved_item_ids),
            approved_item_ids=approved_item_ids,
        )
        resolver = partial(context_from_verified, policy=policy)
        service = SafeEvidenceService(
            repository, retrieval_mode="bm25", receipt_resource=settings.resource
        )
        app = protected_app(service, verifier, access_context=resolver,
                            **({"public_bibliography": public_bibliography} if public_bibliography is not None else {}))
        add_receipts(app, service, settings.resource, access_context=resolver)
        # Outermost local managed admission occurs before bearer verification;
        # other protected and stdio launch paths are deliberately unchanged.
        app.add_middleware(ManagedRequestAdmission)

        def health(_request):
            # No tokenless introspection call. Read-side health is not a
            # claim that a user can authenticate or has an excerpt grant.
            try:
                reader_loader(settings)
                _reader_preflight(engine, settings.db_role, recipient_bound=True)
                if public_bibliography is not None:
                    public_bibliography.ready()
            except Exception:
                return JSONResponse({"status": "unavailable"}, status_code=503,
                                    headers={"Cache-Control": "no-store"})
            return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})

        app.add_route("/healthz", health, methods=["GET"])
        original_lifespan = app.router.lifespan_context

        @asynccontextmanager
        async def lifespan(application):
            try:
                async with original_lifespan(application) as state:
                    yield state
            finally:
                engine.dispose()

        app.router.lifespan_context = lifespan
        return Prepared(app, settings)
    except Exception:
        if engine is not None:
            engine.dispose()
        raise RuntimeError("Managed MCP candidate unavailable") from None


def server_config(prepared):
    """The sole launcher binds the configured canonical loopback port with TLS."""
    from uvicorn import Config

    config = Config(
        prepared.app, host="127.0.0.1",
        port=_local_https_resource(prepared.settings.resource),
        ssl_certfile=str(prepared.settings.server_certificate),
        ssl_keyfile=str(prepared.settings.server_private_key),
        ssl_version=ssl.PROTOCOL_TLS_SERVER,
        log_level="warning", access_log=False, proxy_headers=False,
        server_header=False,
    )
    config.load()
    config.ssl.minimum_version = ssl.TLSVersion.TLSv1_2
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--enable-managed-local", action="store_true")
    parser.add_argument("--validate-config-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_config_only:
            settings = read_settings(args.config, enabled=args.enable_managed_local)
            validate_files(settings)
            print(json.dumps({"status": "local_configuration_reviewed_not_started"}))
            return 0
        ready = build_managed_candidate(args.config, enabled=args.enable_managed_local)
        config = server_config(ready)
    except Exception:
        parser.exit(
            1, "Managed MCP candidate unavailable; inspect private configuration locally.\n"
        )
    from uvicorn import Server

    Server(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
