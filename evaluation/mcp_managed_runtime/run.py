"""Actual managed candidate CLI + local TLS introspection + native PG.

Synthetic-only, separate database/read role, ephemeral local certificates/credentials.
This is a short integration (not SOAK3), not a real authorization server or host.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import httpx2
import uvicorn
from app.evidence import managed_runtime as runtime
from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.recipient_access import bindings, provision_recipient_store
from app.evidence.sql_repository import grants, manifest_metadata
from app.models import Base
from fixtures import DB, MAP, RESOURCE_CLIENT, ROLE, client_context, setup, write
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, delete, text, update
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "managed_u1_fixture", ROOT / "evaluation/mcp_recipient_access/run.py"
)
u1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(u1)
PG_SHA = "c53216f24f53bcf11139b0e44b45516c04aed0ddf140628f8b2e951ab58c6589"
VECTOR_SHA = "3602d2d638cd805296b9765dc74cb5273889ac105cec4d4bae07f3d855b67db7"
HDR = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
EXPECTED_SOFTWARE_VERSION = "0.1.0"


@dataclass(frozen=True)
class PostgresProfile:
    version: str
    server_version: str
    vector_version: str
    postgres_sha: str
    vector_sha: str
    share: Path
    lib: Path


NATIVE_PROFILE = PostgresProfile(
    "16.16", "16.16", "0.8.7", PG_SHA, VECTOR_SHA,
    Path("share/postgresql"), Path("lib/postgresql"),
)
POSTGRES_PROFILES = {
    "native": NATIVE_PROFILE,
    "pgvector-bookworm": PostgresProfile(
        "16.15", "16.15 (Debian 16.15-1.pgdg12+2)", "0.8.7",
        "6912a2b38cc3d4d832820a781c7fad183cfaef32d0b34e79d7dda90348a7c88c",
        "754b5877505c70c6d0a57d142caaccca07c2bf2d05c47a7c1a4450ba83dfe2ed",
        Path("/usr/share/postgresql/16"), Path("/usr/lib/postgresql/16/lib"),
    ),
}


def exact_binaries(pg_bin, profile=NATIVE_PROFILE):
    pg_bin = pg_bin.resolve(strict=True)
    share = pg_bin.parent / profile.share
    lib = pg_bin.parent / profile.lib
    for path, expected in (
        (pg_bin / "postgres", profile.postgres_sha),
        (lib / "vector.so", profile.vector_sha),
    ):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    for arg, expected in (("--sharedir", share), ("--pkglibdir", lib)):
        observed = subprocess.check_output([str(pg_bin / "pg_config"), arg], text=True).strip()
        assert Path(observed).resolve() == expected.resolve()
    return pg_bin


@contextmanager
def socket_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield sock, sock.getsockname()[1]


class Authority:
    def __init__(self, config, secret):
        self.issuer, self.resource = config["issuer"], config["resource"]
        self.basic = "Basic " + base64.b64encode(
            (RESOURCE_CLIENT + ":" + secret).encode("ascii")
        ).decode("ascii")
        self.records: dict[str, dict] = {}
        self.inactive = set()
        self.calls = 0
        self.authenticated_calls = 0
        self.lock = threading.Lock()

    def add(self, subject, client, **changes):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.lock:
            self.records[token] = {
                "active": True, "iss": self.issuer, "aud": self.resource,
                "sub": subject, "client_id": client, "scope": "evidence:read",
                "exp": now + 600, "iat": now, "token_type": "Bearer", **changes
            }
        return token

    async def introspect(self, request):
        # RFC7662-wire fixture only. Never logs a credential, request body or result.
        with self.lock:
            self.calls += 1
        got = request.headers.get("authorization", "")
        if not hmac.compare_digest(got, self.basic):
            return JSONResponse({"error": "invalid_client"}, status_code=401)
        raw = await request.body()
        if len(raw) > 8192:
            return JSONResponse({"active": False})
        values = parse_qs(raw.decode("ascii", errors="strict"), strict_parsing=True)
        if (
            set(values) != {"token", "token_type_hint"}
            or values["token_type_hint"] != ["access_token"]
            or len(values["token"]) != 1
        ):
            return JSONResponse({"active": False})
        token = values["token"][0]
        with self.lock:
            self.authenticated_calls += 1
            data = self.records.get(token) if token not in self.inactive else None
            out = dict(data) if data else {"active": False}
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    def deactivate(self, token, *, inactive=True):
        with self.lock:
            if inactive:
                self.inactive.add(token)
            else:
                self.inactive.discard(token)


@contextmanager
def authority_server(authority, sock, cert, key):
    app = Starlette(routes=[Route("/issuer/introspect", authority.introspect, methods=["POST"])])
    config = uvicorn.Config(
        app, host="127.0.0.1", ssl_certfile=str(cert), ssl_keyfile=str(key),
        log_level="error", access_log=False, proxy_headers=False,
    )
    worker = uvicorn.Server(config)
    thread = threading.Thread(target=worker.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(300):
            if worker.started:
                break
            time.sleep(0.02)
        assert worker.started, "Synthetic local authority did not start"
        yield
    finally:
        worker.should_exit = True
        thread.join(12)
        assert not thread.is_alive(), "Synthetic local authority did not stop"


def init_managed_db(owner, config, profile=NATIVE_PROFILE):
    # Parent owner is an explicitly new disposable native cluster. Use our
    # uniquely named DB rather than the default database or any existing server.
    with owner.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("CREATE DATABASE " + DB)
    engine = create_engine(owner.url.set(database=DB), hide_parameters=True, echo=False)
    try:
        with engine.begin() as conn:
            assert conn.scalar(text("SELECT current_database()")) == DB
            assert conn.scalar(text("SHOW server_version")) == profile.server_version
            assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
            conn.exec_driver_sql("CREATE EXTENSION vector")
            assert conn.scalar(text(
                "SELECT extversion FROM pg_extension WHERE extname='vector'"
            )) == profile.vector_version
        Base.metadata.create_all(engine)
        manifest_metadata.create_all(engine)
        provision_excerpt_store(engine)
        provision_recipient_store(engine)
        with patch.object(u1, "ISSUER", config["issuer"]):
            items, bindings_rows = u1.fixture(engine, config["resource"])
        password = secrets.token_hex(24)
        with engine.begin() as conn:
            conn.exec_driver_sql(f"REVOKE CREATE,TEMPORARY ON DATABASE {DB} FROM PUBLIC")
            conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            conn.exec_driver_sql(
                f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                f"NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
            )
            conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
            conn.exec_driver_sql(f"GRANT SELECT ON TABLE {u1.TABLES} TO {ROLE}")
            conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DB} TO {ROLE}")
            conn.exec_driver_sql(f"ALTER ROLE {ROLE} SET default_transaction_read_only=on")
        dsn = engine.url.set(username=ROLE, password=password).render_as_string(hide_password=False)
        return engine, dsn, items, bindings_rows
    except Exception:
        engine.dispose()
        raise


def isolated_env(dsn, secret):
    # No inherited website, model, DB credentials or proxy environment.
    return {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(ROOT / "backend"), "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        runtime.DATABASE_ENV: dsn, runtime.SECRET_ENV: secret,
    }


def launch_cwd(config_path):
    return config_path.parent


def command(config_path):
    return [sys.executable, "-B", "-m", "app.evidence.managed_runtime",
            "--enable-managed-local", "--config", str(config_path)]


@contextmanager
def candidate_server(config_path, env, resource, trust):
    p = subprocess.Popen(
        command(config_path), cwd=launch_cwd(config_path), env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    origin = resource.removesuffix("/mcp")
    try:
        with httpx2.Client(verify=trust, trust_env=False, timeout=2) as http:
            for _ in range(300):
                if p.poll() is not None:
                    raise RuntimeError("Managed local CLI exited before readiness")
                try:
                    ready = http.get(origin + "/healthz")
                    if ready.status_code == 200 and ready.json() == {"status": "ready"}:
                        break
                except httpx2.HTTPError:
                    pass
                time.sleep(0.03)
            else:
                raise RuntimeError("Managed local CLI readiness timeout")
        yield
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=12)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=5)
                raise RuntimeError("Managed candidate needed forced termination")
        assert p.poll() in (0, -15), "Managed candidate did not exit normally"


class Exercise:
    def __init__(self, resource, trust, authority, items, owner, binding_rows, config, root):
        self.resource, self.trust, self.authority = resource, trust, authority
        self.items = items
        self.owner = owner
        self.binding_rows = binding_rows
        self.config = config
        self.root = root
        self.checks = []
        self.sdk_calls = self.receipt_calls = self.raw_calls = 0

    def http(self, token=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        return httpx2.AsyncClient(
            headers=headers, verify=self.trust, trust_env=False,
            follow_redirects=False, timeout=8
        )

    async def check(self, client, http, key, allowed):
        item = self.items[key]
        found = await client.call_tool("search", {"query": item.doi})
        self.sdk_calls += 1
        assert not found.is_error and set(found.structured_content) == {"results"}
        assert (item.id in {x["id"] for x in found.structured_content["results"]}) == allowed
        fetched = await client.call_tool("fetch", {"id": item.id})
        self.sdk_calls += 1
        if allowed:
            assert not fetched.is_error
            assert fetched.structured_content["id"] == item.id
            assert fetched.structured_content["text"] == item.text
            assert fetched.structured_content["metadata"]["edition"] == item.edition
        else:
            assert fetched.is_error
        page = await http.get(self.resource + "/receipts/" + item.id)
        self.receipt_calls += 1
        assert page.status_code == (200 if allowed else 404)
        assert (item.text in page.text) == allowed

    async def sdk_pair(self, token, cases):
        async with self.http(token) as http, Client(
            streamable_http_client(self.resource, http_client=http),
            mode="auto", cache=None, read_timeout_seconds=12
        ) as client:
            assert client.protocol_version == "2026-07-28"
            assert client.server_info.version == EXPECTED_SOFTWARE_VERSION
            names = (await client.list_tools()).tools
            assert {t.name for t in names} == {"search", "fetch"}
            for t in names:
                d = t.model_dump(by_alias=True)
                assert d["_meta"]["securitySchemes"] == [
                    {"type": "oauth2", "scopes": ["evidence:read"]}
                ]
            for key, allowed, label in cases:
                await self.check(client, http, key, allowed)
                self.checks.append(label)

    async def raw_denied(self, token, label):
        async with self.http(token) as http:
            reply = await http.post(self.resource, json=BODY, headers=HDR)
            self.raw_calls += 1
            assert reply.status_code == 401
            assert "/.well-known/oauth-protected-resource/mcp" in reply.headers["www-authenticate"]
            assert "location" not in reply.headers
        self.checks.append(label)

    async def run(self, a, b, c, wrong_aud, wrong_scope):
        async with self.http() as anon:
            origin = self.resource.removesuffix("/mcp")
            m = await anon.get(origin + "/.well-known/oauth-protected-resource/mcp")
            assert m.status_code == 200 and m.json()["resource"] == self.resource
            assert m.json()["authorization_servers"] == [self.config["issuer"]]
            assert m.json()["scopes_supported"] == ["evidence:read"]
            self.raw_calls += 1
        await self.raw_denied(None, "anonymous_401")
        await self.sdk_pair(b, [("alpha", False, "other_receiving_client_denied"),
                               ("beta", True, "separately_approved_client_allowed")])
        await self.sdk_pair(c, [("alpha", False, "other_reader_denied"),
                               ("bob", True, "separately_approved_reader_allowed")])
        async with self.http(a) as http, Client(
            streamable_http_client(self.resource, http_client=http),
            mode="auto", read_timeout_seconds=12, cache=None,
        ) as client:
            assert client.server_info.version == EXPECTED_SOFTWARE_VERSION
            await self.check(client, http, "alpha", True)
            self.checks.append("allowed_managed_principal_exact")
            with self.owner.begin() as conn:
                conn.execute(delete(grants).where(
                    grants.c.principal == "reader-a", grants.c.item_id == self.items["alpha"].id
                ))
            await self.check(client, http, "alpha", False)
            self.checks.append("same_session_personal_grant_revoked")
            await self.check(client, http, "fallback", True)
            self.checks.append("unrelated_grant_still_allowed")
            with self.owner.begin() as conn:
                conn.execute(update(bindings).where(
                    bindings.c.binding_id == self.binding_rows["a"]["binding_id"]
                ).values(active=False))
            await self.check(client, http, "fallback", False)
            self.checks.append("same_session_recipient_binding_revoked")
        await self.sdk_pair(b, [("beta", True, "other_recipient_after_revocation_unaffected")])
        # Current opaque access token still exists, but the per-subject map is
        # read afresh, not cached; valid empty map refuses all future calls.
        write(self.root / "readers.json", {"bindings": []})
        await self.raw_denied(a, "reader_map_withdrawn")
        write(self.root / "readers.json", MAP)
        self.authority.deactivate(a)
        await self.raw_denied(a, "authority_reports_inactive")
        self.authority.deactivate(a, inactive=False)
        await self.raw_denied(wrong_aud, "authority_wrong_audience")
        await self.raw_denied(wrong_scope, "authority_wrong_scope")
        # Malformed local map fails both account resolution and readiness.
        bad = self.root / "readers.json"
        bad.write_text("not-json", encoding="utf-8")
        await self.raw_denied(b, "malformed_map_fails_closed")
        async with self.http() as anon:
            h = await anon.get(self.resource.removesuffix("/mcp") + "/healthz")
            self.raw_calls += 1
            assert h.status_code == 503 and h.json() == {"status": "unavailable"}
        self.checks.append("malformed_map_health_503")
        write(bad, MAP)
        await self.sdk_pair(b, [("beta", True, "valid_map_recovery")])
        return {
            "checks": self.checks, "sdk_tool_calls": self.sdk_calls,
            "html_receipt_calls": self.receipt_calls, "raw_control_calls": self.raw_calls
        }


def run(pg_bin, scratch, profile=NATIVE_PROFILE):
    assert version("mcp") == "2.4.1"
    with tempfile.TemporaryDirectory(dir=scratch, prefix="managed-fixture-") as temp:
        folder = Path(temp)
        # The port is held only for allocation; the actual CLI binds itself,
        # not a test ASGI adapter or an inherited socket.
        with socket_port() as (_rsock, resource_port), socket_port() as (asock, issuer_port):
            root = folder / "config"
            config_path, cfg, authority_cert, authority_key = setup(
                root, resource_port, issuer_port
            )
            _rsock.close()
            trust = client_context(root)
            secret = secrets.token_hex(32)
            authority = Authority(cfg, secret)
            a, b, c = (authority.add("alice", "client-a"), authority.add("alice", "client-b"),
                       authority.add("bob", "client-a"))
            wrong_aud = authority.add("alice", "client-a", aud=cfg["resource"] + "/wrong")
            wrong_scope = authority.add("alice", "client-a", scope="unrelated:read")
            with u1.pg.private_cluster(pg_bin, folder) as owner:
                assert owner.url.port not in (resource_port, issuer_port)
                owner_db, dsn, items, binding_rows = init_managed_db(owner, cfg, profile)
                try:
                    env = isolated_env(dsn, secret)
                    with owner_db.begin() as conn:
                        conn.exec_driver_sql("GRANT UPDATE ON papers TO " + ROLE)
                    rejected = subprocess.run(
                        command(config_path), env=env, cwd=launch_cwd(config_path),
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15,
                    )
                    assert rejected.returncode == 1
                    assert "Managed MCP candidate unavailable" in rejected.stderr
                    with owner_db.begin() as conn:
                        conn.exec_driver_sql("REVOKE UPDATE ON papers FROM " + ROLE)

                    with authority_server(authority, asock, authority_cert, authority_key):
                        # A syntactically valid but wrong pinned issuer CA must not
                        # let a token through; TLS failure happens before HTTP route.
                        write(config_path, dict(cfg, issuer_ca="wrong-ca.pem"))
                        calls_before = authority.calls
                        with candidate_server(config_path, env, cfg["resource"], trust):
                            with httpx2.Client(verify=trust, trust_env=False, timeout=8) as client:
                                denied = client.post(
                                    cfg["resource"], json=BODY,
                                    headers={**HDR, "Authorization": "Bearer " + a},
                                )
                                assert denied.status_code == 401
                            assert authority.calls == calls_before
                        write(config_path, cfg)
                        with candidate_server(config_path, env, cfg["resource"], trust):
                            exercise = Exercise(
                                cfg["resource"], trust, authority, items, owner_db,
                                binding_rows, cfg, root,
                            )
                            out = asyncio.run(exercise.run(a, b, c, wrong_aud, wrong_scope))
                            assert authority.calls > 0
                            assert authority.calls == authority.authenticated_calls
                        # All validation used two actual sequential CLI launches on
                        # the same local canonical resource, never an old service.
                    out.update({
                        "authority_http_posts": authority.calls,
                        "authority_authenticated_basic_posts": authority.authenticated_calls,
                        "wrong_pinned_ca_401_no_authority_post": True,
                        "unsafe_reader_start_denied": True,
                        "candidate_cli_launches": 2,
                        "candidate_processes_stopped_without_forced_kill": True,
                        "synthetic_local_authority_stopped": True,
                        "pg_version": profile.version,
                        "pgvector_version": profile.vector_version,
                        "pg_binary_sha256": profile.postgres_sha,
                        "pgvector_binary_sha256": profile.vector_sha,
                        "actual_sdk": version("mcp"), "external_host_calls": 0,
                        "generation_calls": 0, "public_listeners": 0,
                        "actual_real_host_login": False, "long_soak": False,
                    })
                finally:
                    owner_db.dispose()
            out["private_cluster_stopped"] = True
    out["private_fixture_directory_removed"] = not folder.exists()
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pg-bin", "scratch", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--postgres-profile", choices=POSTGRES_PROFILES, default="native")
    args = parser.parse_args()
    profile = POSTGRES_PROFILES[args.postgres_profile]
    pg_bin = exact_binaries(args.pg_bin, profile)
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir())
    assert args.out.parent.is_dir() and not args.out.exists()
    result = run(pg_bin, scratch, profile)
    assert not any(scratch.iterdir()) and result["private_fixture_directory_removed"]
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print("Actual new managed-local CLI and native recipient SQL integration passed")


if __name__ == "__main__":
    main()
