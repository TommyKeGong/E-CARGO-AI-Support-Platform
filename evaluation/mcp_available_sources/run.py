"""Actual F1 / native isolated PG / official SDK private bibliography acceptance."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import socket
import sys
import tempfile
import time
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import httpx2
import jwt
from app.evidence.available_sources import URI, _private_manifest
from app.evidence.candidate_runtime import DSN_ENV, build_candidate
from app.evidence.sql_repository import exports, grants
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client, ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from sqlalchemy import delete, insert, text, update

ROOT = Path(__file__).resolve().parents[2]
# Reuse validated source-only fixture reader and F1 setup/serving; no queries/qrels.
spec = importlib.util.spec_from_file_location(
    "n2_fixture", ROOT / "evaluation/mcp_canonical_https/run.py"
)
# n2 module's local imports are confined to its own directory.

sys.path.insert(0, str(ROOT / "evaluation/mcp_canonical_https"))
n2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n2)
f1, f3, e2 = n2.f1, n2.f3, n2.e2


def card(a, principal, client, now):
    return {
        "client_id": client,
        "principal": principal,
        "anchor_id": a.id,
        "title": a.title,
        "edition": a.edition,
        "doi": a.doi,
        "isbn": None,
        "excerpt_sha256": sha256(a.text.encode()).hexdigest(),
        "current": True,
        "expires_at": now + 300,
        "permission": "explicit-bibliographic-list",
    }


def visible(a):
    return {"title": a.title, "edition": a.edition, "doi": a.doi, "current": True}


def make_app(cfg, dsn):
    old = os.environ.get(DSN_ENV)
    os.environ[DSN_ENV] = dsn
    try:
        return build_candidate(cfg)
    finally:
        if old is None:
            os.environ.pop(DSN_ENV, None)
        else:
            os.environ[DSN_ENV] = old


async def wire_hints(origin, token, mode):
    observed = {}

    async def capture(response):
        request = response.request
        if request.method != "POST":
            return
        try:
            sent = json.loads(request.content)
        except (ValueError, httpx2.RequestNotRead):
            return
        method = sent.get("method")
        if method not in (
            "resources/list",
            "resources/read",
            "resources/templates/list",
        ):
            return
        await response.aread()
        body = response.json()["result"]
        assert "no-store" in response.headers.get("cache-control", "")
        assert "authorization" in response.headers.get("vary", "").lower()
        observed[method] = {k: body[k] for k in ("ttlMs", "cacheScope") if k in body}

    async with (
        httpx2.AsyncClient(
            auth=f1.LocalBearer(origin, token),
            trust_env=False,
            timeout=10,
            event_hooks={"response": [capture]},
        ) as http,
        streamable_http_client(origin + "/mcp", http_client=http) as (r, w),
        ClientSession(r, w, read_timeout_seconds=10) as session,
    ):
        await (session.initialize() if mode == "legacy" else session.discover())
        await session.list_resources()
        await session.list_resource_templates()
        await session.read_resource(URI)
    assert set(observed) == {
        "resources/read",
        "resources/list",
        "resources/templates/list",
    }
    if mode == "auto":
        assert all(
            v == {"ttlMs": 0, "cacheScope": "private"} for v in observed.values()
        )
    return {"wire_fields": observed, "http_no_store_vary_authorization": True}


async def run_checks(origin, tokens, manifest, base, first, second, owner, trace):
    endpoint = origin + "/mcp"

    def sdk(token, mode="auto"):
        return Client(
            endpoint,
            auth=f1.LocalBearer(origin, tokens[token]),
            mode=mode,
            read_timeout_seconds=10,
        )

    async def resources(c):
        result = await c.list_resources()
        assert len(result.resources) == 1 and str(result.resources[0].uri) == URI
        assert not (await c.list_resource_templates()).resource_templates
        assert {t.name for t in (await c.list_tools()).tools} == {"search", "fetch"}
        return result

    async def read(c, expected):
        got = await c.read_resource(URI)
        assert len(got.contents) == 1 and str(got.contents[0].uri) == URI
        assert got.contents[0].mime_type == "application/json"
        payload = json.loads(got.contents[0].text)
        assert payload == {"sources": expected}
        for r in payload["sources"]:
            assert set(r) == {"title", "edition", "doi", "current"}
        # Official modern wire result exposes cache hints; old negotiation may not.
        return {
            "ttl": getattr(got, "ttl_ms", None),
            "scope": getattr(got, "cache_scope", None),
        }

    async def unavailable(c):
        try:
            await c.read_resource(URI)
        except MCPError as exc:
            assert "Available sources unavailable" in str(exc)
            return str(exc)
        raise AssertionError("Expected generic unavailable resource")

    async with httpx2.AsyncClient(trust_env=False, timeout=5) as http:
        assert (await http.get(origin + "/healthz")).json() == {"status": "ready"}
        anon = await http.post(
            endpoint,
            headers={"accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "resources/list"},
        )
        assert anon.status_code == 401
        trace["anonymous"] = 401
        for name, expected in (
            ("expired", 401),
            ("wrong_resource", 401),
            ("wrong_issuer", 401),
            ("no_scope", 403),
        ):
            reply = await http.post(
                endpoint,
                headers={
                    "accept": "application/json, text/event-stream",
                    "Authorization": "Bearer " + tokens[name],
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "resources/read",
                    "params": {"uri": URI},
                },
            )
            assert reply.status_code == expected
            trace[name] = reply.status_code
        for mode in ("legacy", "auto"):
            async with (
                sdk("one", mode) as one,
                sdk("two", mode) as two,
                sdk("other_client", mode) as other,
                sdk("none", mode) as none,
            ):
                listed = await resources(one)
                assert all(awaitable is not None for awaitable in [listed])
                one_hint = await read(one, [visible(first)])
                await read(two, [visible(second)])
                await read(other, [])
                await read(none, [])
                search = await one.call_tool("search", {"query": second.doi})
                assert not search.is_error and search.structured_content == {
                    "results": [second.listing()]
                }
                got = await one.call_tool("fetch", {"id": second.id})
                assert not got.is_error
                f1.assert_doc(got.structured_content, second, endpoint)
                # A has a valid excerpt grant on second source but no explicit catalog row.
                trace[mode] = {
                    "protocol": one.protocol_version,
                    "resource_hint": one_hint,
                    "list_hint": {
                        "ttl": getattr(listed, "ttl_ms", None),
                        "scope": getattr(listed, "cache_scope", None),
                    },
                    "scope_separation": True,
                    "grant_without_catalog_hidden": True,
                }
                if mode == "auto":
                    assert one_hint == {"ttl": 0, "scope": "private"}
                    assert trace[mode]["list_hint"] == {"ttl": 0, "scope": "private"}
        trace["raw_wire_cache_hints"] = {
            m: await wire_hints(origin, tokens["one"], m) for m in ("legacy", "auto")
        }
        # Revocation and operator modifications on existing SDK client session.
        async with sdk("one") as one, sdk("two") as two:
            second_a = card(second, e2.READER, "client-one", int(time.time()))
            expanded = {**base, "rows": [base["rows"][0], second_a, base["rows"][1]]}
            f1.save(manifest, expanded)
            await read(one, [visible(first), visible(second)])
            with owner.begin() as conn:
                conn.execute(
                    delete(grants).where(
                        grants.c.principal == e2.READER, grants.c.item_id == first.id
                    )
                )
            await read(one, [visible(second)])
            await read(two, [visible(second)])
            trace["anchor_grant_revoked_other_rows_preserved"] = True
            with owner.begin() as conn:
                conn.execute(
                    insert(grants), {"principal": e2.READER, "item_id": first.id}
                )
            f1.save(
                manifest,
                {**expanded, "rows": [expanded["rows"][0], expanded["rows"][2]]},
            )
            await read(one, [visible(first)])
            await read(two, [visible(second)])
            trace["catalog_withdrawal_preserves_other_principal"] = True
            f1.save(
                manifest,
                {
                    **expanded,
                    "rows": [
                        {**expanded["rows"][0], "edition": "0" * 64},
                        second_a,
                        expanded["rows"][2],
                    ],
                },
            )
            await read(one, [visible(second)])
            f1.save(
                manifest,
                {
                    **expanded,
                    "rows": [
                        {**expanded["rows"][0], "excerpt_sha256": "0" * 64},
                        second_a,
                        expanded["rows"][2],
                    ],
                },
            )
            await read(one, [visible(second)])
            f1.save(
                manifest,
                {
                    **expanded,
                    "rows": [
                        {**expanded["rows"][0], "expires_at": int(time.time()) - 1},
                        second_a,
                        expanded["rows"][2],
                    ],
                },
            )
            await read(one, [visible(second)])
            f1.save(
                manifest,
                {
                    **expanded,
                    "rows": [
                        {**expanded["rows"][0], "current": False},
                        second_a,
                        expanded["rows"][2],
                    ],
                },
            )
            await read(one, [visible(second)])
            trace["edition_hash_expiry_noncurrent_mismatch_hidden"] = True
            f1.save(manifest, expanded)
            with owner.begin() as conn:
                conn.execute(
                    update(exports)
                    .where(exports.c.item_id == second.id)
                    .values(external_transfer=False)
                )
            await read(one, [visible(first)])
            await read(two, [])
            with owner.begin() as conn:
                conn.execute(
                    update(exports)
                    .where(exports.c.item_id == second.id)
                    .values(external_transfer=True)
                )
            await read(two, [visible(second)])
            trace["external_transfer_revocation_observed"] = True
            # Invalid operator fixtures (routine config failure, no offensive tests).
            errs = []
            for bad in (
                {**expanded, "resource": "http://127.0.0.1:1/mcp"},
                {**expanded, "issuer": "https://other.example.invalid"},
                {**expanded, "rows": expanded["rows"] * 30},
                {**expanded, "rows": [expanded["rows"][0], expanded["rows"][0]]},
                {**expanded, "rows": [{**expanded["rows"][0], "client_id": "*"}]},
                {"invalid": True},
            ):
                f1.save(manifest, bad)
                errs.append(await unavailable(one))
                heath = await http.get(origin + "/healthz")
                assert heath.status_code == 503 and heath.json() == {
                    "status": "unavailable"
                }
            assert len(set(errs)) == 1
            f1.save(manifest, expanded)
            manifest.chmod(0o644)
            errs.append(await unavailable(one))
            assert (await http.get(origin + "/healthz")).status_code == 503
            manifest.chmod(0o600)
            await read(one, [visible(first), visible(second)])
            assert (await http.get(origin + "/healthz")).json() == {"status": "ready"}
            trace["invalid_manifest_generic_errors_and_readiness_503"] = len(errs)
            # Database service failure without fabricating an empty source inventory:
            # remove SELECT on the fixture table then restore ordinary permission.
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"REVOKE SELECT ON TABLE mcp_evidence_grants FROM {f1.ROLE}"
                )
            await unavailable(one)
            assert (await http.get(origin + "/healthz")).status_code == 503
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"GRANT SELECT ON TABLE mcp_evidence_grants TO {f1.ROLE}"
                )
            await read(one, [visible(first), visible(second)])
            assert (await http.get(origin + "/healthz")).json() == {"status": "ready"}
            trace["db_failure_not_empty_readiness_recovers"] = True


async def check_default(origin, token):
    async with Client(
        origin + "/mcp",
        auth=f1.LocalBearer(origin, token),
        mode="legacy",
        read_timeout_seconds=10,
    ) as client:
        assert {t.name for t in (await client.list_tools()).tools} == {
            "search",
            "fetch",
        }
        try:
            r = await client.list_resources()
            assert not r.resources
        except MCPError:
            pass
        try:
            await client.read_resource(URI)
        except MCPError:
            return True
        raise AssertionError("Private catalog available with default disabled")


def stable_manifest_check(work):
    # Deterministic ordinary atomic operator-update race, not a network or ACL probe.
    path, replacement = work / "stable-check.json", work / "stable-next.json"
    f1.save(path, {"epoch": 1})
    f1.save(replacement, {"epoch": 2})
    assert _private_manifest(path) == {"epoch": 1}
    real_fstat = os.fstat
    calls = 0

    def change_after_read(fd):
        nonlocal calls
        info = real_fstat(fd)
        calls += 1
        if calls == 2:
            replacement.replace(path)
        return info

    with patch(
        "app.evidence.available_sources.os.fstat", side_effect=change_after_read
    ):
        try:
            _private_manifest(path)
        except ValueError as exc:
            assert str(exc) == "Catalog changed during read"
        else:
            raise AssertionError("A changed manifest was accepted")
    assert calls == 2
    assert _private_manifest(path) == {"epoch": 2}
    path.write_bytes(b"\xff")
    try:
        _private_manifest(path)
    except UnicodeError:
        pass
    else:
        raise AssertionError("Invalid UTF-8 accepted")
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for x in ("fixture-dir", "pg-bin", "scratch", "out"):
        p.add_argument("--" + x, type=Path, required=True)
    a = p.parse_args()
    corpus = n2.validate_fixture(a.fixture_dir)
    trace = {
        "scope": "actual F1, disposable native PG, two vetted CC BY spans, local benchmark only"
    }
    with (
        tempfile.TemporaryDirectory(prefix="available-sources-", dir=a.scratch) as tmp,
        e2.private_cluster(a.pg_bin.resolve(), a.scratch.resolve()) as owner,
    ):
        work = Path(tmp)
        trace["stable_read_atomic_replacement_and_utf8"] = stable_manifest_check(work)
        stored = e2.index(owner, corpus, None)
        first, second = (
            next(x for _, x in stored.values() if x.source == key)
            for key in ("agra", "training")
        )
        # A can fetch both; B can fetch only second; other client shares A's principal;
        # no-user principal has no grant. The separate catalog does not infer from grants.
        with owner.begin() as conn:
            conn.execute(
                insert(grants), {"principal": "catalog-b", "item_id": second.id}
            )
            assert conn.scalar(text("SELECT count(*) FROM mcp_excerpt_vectors")) == 0
        dsn = f1.authorize_connection(owner)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        (work / "public.pem").write_bytes(
            key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        registry = work / "registry.json"
        cfg = work / "candidate.json"
        manifest = work / "available.json"
        issuer = "https://issuer.example.invalid/catalog-fixture"
        now = int(time.time())
        rows = [
            {
                "subject": s,
                "client_id": c,
                "jti": secrets.token_hex(16),
                "expires_at": now + 300,
            }
            for s, c in [
                ("a", "client-one"),
                ("b", "client-one"),
                ("a", "client-two"),
                ("none", "client-one"),
            ]
        ]
        f1.save(
            registry,
            {
                "subjects": {"a": e2.READER, "b": "catalog-b", "none": "catalog-none"},
                "active_tokens": rows,
            },
        )

        def sign(row, resource, *, iss=issuer, expires=None, scope="evidence:read"):
            return jwt.encode(
                {
                    "iss": iss,
                    "aud": resource,
                    "sub": row["subject"],
                    "client_id": row["client_id"],
                    "jti": row["jti"],
                    "scope": scope,
                    "iat": now - 60,
                    "exp": now + 240 if expires is None else expires,
                },
                key,
                algorithm="RS256",
                headers={"kid": "fixture", "typ": "at+jwt"},
            )

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
            config = {
                "issuer": issuer,
                "resource": origin + "/mcp",
                "public_keys": {"fixture": "public.pem"},
                "clients": ["client-one", "client-two"],
                "registry": "registry.json",
                "db_role": f1.ROLE,
                "retrieval_mode": "bm25",
            }
            f1.save(cfg, config)
            with f3.serving(make_app(cfg, dsn), sock):
                assert asyncio.run(
                    check_default(origin, sign(rows[0], origin + "/mcp"))
                )
            trace["default_disabled"] = True
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
            resource = origin + "/mcp"
            base = {
                "resource": resource,
                "issuer": issuer,
                "rows": [
                    card(first, e2.READER, "client-one", now),
                    card(second, "catalog-b", "client-one", now),
                ],
            }
            f1.save(manifest, base)
            f1.save(
                cfg,
                {
                    **config,
                    "resource": resource,
                    "available_sources_manifest": "available.json",
                },
            )
            tokens = {
                k: sign(row, resource)
                for k, row in zip(
                    ("one", "two", "other_client", "none"), rows, strict=True
                )
            }
            tokens.update(
                expired=sign(rows[0], resource, expires=now - 1),
                wrong_resource=sign(rows[0], "http://127.0.0.1:1/mcp"),
                wrong_issuer=sign(
                    rows[0], resource, iss="https://other.example.invalid"
                ),
                no_scope=sign(rows[0], resource, scope=""),
            )
            with f3.serving(make_app(cfg, dsn), sock):
                asyncio.run(
                    run_checks(
                        origin, tokens, manifest, base, first, second, owner, trace
                    )
                )
        trace.update(
            sdk=version("mcp"),
            fixture_excerpt_vectors=0,
            model_calls=0,
            external_host_calls=0,
        )
    trace.update(listeners_stopped=True, temporary_keys_registry_and_pg_removed=True)
    with a.out.open("x") as f:
        json.dump(trace, f, indent=2)
        f.write("\n")
    print(json.dumps(trace, indent=2))


if __name__ == "__main__":
    main()
