"""U1 recipient profile: actual protected SDK/HTML/catalog and isolated native PG.

All documents, vectors, users, clients, recipient bindings and authority refs are invented.
No external host, model or production DSN. Owner changes only the private fixture.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import secrets
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx2
import jwt
import uvicorn
from app.evidence import candidate_runtime as runtime
from app.evidence.available_sources import URI
from app.evidence.excerpt_embeddings import (
    index_approved_excerpt,
    provision_excerpt_store,
)
from app.evidence.onnx_encoder import PROFILE
from app.evidence.recipient_access import (
    BINDING_BASIS,
    TRANSFER_PERMISSION,
    RecipientContext,
    RecipientSQLRepository,
    bindings,
    provision_recipient_store,
    recipient_excerpt_statement,
    transfers,
)
from app.evidence.service import Evidence
from app.evidence.sql_repository import (
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from sqlalchemy import delete, insert, select, text, update

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "u1_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)
ROLE = "u1_fixture_reader"
ISSUER = "https://issuer.example.invalid/u1"
OTHER_ISSUER = "https://different-issuer.example.invalid/u1"
CLIENTS = (
    "client-a",
    "client-b",
    "client-unbound",
    "client-expired",
    "client-disabled",
)
TABLES = "papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors,mcp_recipient_bindings,mcp_recipient_transfers"
MISSING = "ev1_" + "0" * 64


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")
    path.chmod(0o600)


def vector(axis=0):
    return [1.0 if i == axis else 0.0 for i in range(PROFILE.dimension)]


class FixtureEncoder:
    """Deterministic vector contract; no model asset load or query generation."""

    def __init__(self, _root):
        pass

    def encode_query(self, _query):
        return vector()


def setup_reader(owner):
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        conn.exec_driver_sql(f"GRANT SELECT ON TABLE {TABLES} TO {ROLE}")
        conn.exec_driver_sql(f"ALTER ROLE {ROLE} SET default_transaction_read_only=on")
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {ROLE}")
    return owner.url.set(username=ROLE, password=password).render_as_string(
        hide_password=False
    )


def fixture(owner, resource):
    now = int(time.time())
    alt_aud = "http://127.0.0.1:1/mcp"
    if alt_aud == resource:
        alt_aud = "http://127.0.0.1:2/mcp"
    docs = {
        "alpha": ("reader-a", True),
        "beta": ("reader-a", True),
        "bob": ("reader-b", True),
        "private": ("reader-a", True),
        "same-doi-hidden": ("reader-a", True),
        "no-export": ("reader-a", False),
        "expired": ("reader-a", True),
        "future": ("reader-a", True),
        "wrong-edition": ("reader-a", True),
        "wrong-digest": ("reader-a", True),
        "other-issuer": ("reader-a", True),
        "other-audience": ("reader-a", True),
        "fallback": ("reader-a", True),
    }
    bind_info = {
        "a": (
            ISSUER,
            resource,
            "client-a",
            "recipient-alpha",
            True,
            now - 60,
            now + 3600,
        ),
        "b": (
            ISSUER,
            resource,
            "client-b",
            "recipient-beta",
            True,
            now - 60,
            now + 3600,
        ),
        "expired": (
            ISSUER,
            resource,
            "client-expired",
            "recipient-old",
            True,
            now - 600,
            now - 60,
        ),
        "disabled": (
            ISSUER,
            resource,
            "client-disabled",
            "recipient-withdrawn",
            False,
            now - 60,
            now + 3600,
        ),
        "issuer": (
            OTHER_ISSUER,
            resource,
            "client-a",
            "recipient-issuer",
            True,
            now - 60,
            now + 3600,
        ),
        "audience": (
            ISSUER,
            alt_aud,
            "client-a",
            "recipient-audience",
            True,
            now - 60,
            now + 3600,
        ),
    }
    items = {}
    binding_rows = {}
    with owner.begin() as conn:
        # Disposable fixture only. Removing parent grants cascades new transfer rows.
        for t in (transfers, bindings, grants, exports, chunks, papers):
            conn.execute(delete(t))
        for key, (principal, eligible) in docs.items():
            doc_hash = sha("fixture-document-" + key)
            edition = sha("fixture-edition-" + key)
            doi = "10.5555/u1-" + ("alpha" if key == "same-doi-hidden" else key)
            item = Evidence(
                key,
                edition,
                "p1-a",
                "Synthetic " + key,
                "Amber owned synthetic evidence " + key + ".",
                "https://example.invalid/u1/" + key,
                1,
                doi,
                None,
                "Owned fixture; no real AI platform or rights claim",
                "https://example.invalid/fixture-license",
            )
            items[key] = item
            conn.execute(
                insert(papers),
                {
                    "document_id": key,
                    "title": item.title,
                    "source_filename": key + ".test",
                    "content_hash": doc_hash,
                    "page_count": 1,
                },
            )
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": key,
                    "document_id": key,
                    "chunk_index": 0,
                    "chunk_text": item.text,
                    "pdf_page_index": 0,
                    "pdf_page_number": 1,
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": key,
                    "document_hash": doc_hash,
                    "chunk_id": key,
                    "start_char": 0,
                    "char_count": len(item.text),
                    "source_key": key,
                    "edition": edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": doi,
                    "isbn": None,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": eligible,
                },
            )
            conn.execute(insert(grants), {"principal": principal, "item_id": item.id})
        for key, (iss, aud, client, recipient, active, start, end) in bind_info.items():
            row = {
                "binding_id": sha("binding-" + resource + key),
                "issuer": iss,
                "audience": aud,
                "client_id": client,
                "recipient_id": recipient,
                "basis": BINDING_BASIS,
                "attestation_sha256": sha("invented-binding-attestation-" + key),
                "active": active,
                "starts_at": start,
                "expires_at": end,
            }
            conn.execute(insert(bindings), row)
            binding_rows[key] = row

        def grant(item_key, binding_key, **override):
            item = items[item_key]
            binding = binding_rows[binding_key]
            conn.execute(
                insert(transfers),
                {
                    "binding_id": binding["binding_id"],
                    "recipient_id": binding["recipient_id"],
                    "issuer": binding["issuer"],
                    "audience": binding["audience"],
                    "client_id": binding["client_id"],
                    "principal": docs[item_key][0],
                    "item_id": item.id,
                    "edition": item.edition,
                    "document_hash": sha("fixture-document-" + item_key),
                    "locator": item.locator,
                    "excerpt_sha256": sha(item.text),
                    "permission": TRANSFER_PERMISSION,
                    "authority_sha256": sha(
                        "invented-transfer-" + item_key + binding_key
                    ),
                    "active": True,
                    "starts_at": now - 60,
                    "expires_at": now + 3600,
                    **override,
                },
            )

        grant("alpha", "a")
        grant("beta", "b")
        grant("bob", "a")
        grant("fallback", "a")
        grant("no-export", "a")
        grant("expired", "a", starts_at=now - 600, expires_at=now - 60)
        grant("future", "a", starts_at=now + 120, expires_at=now + 3600)
        grant("wrong-edition", "a", edition=sha("other-edition"))
        grant("wrong-digest", "a", excerpt_sha256=sha("different synthetic body"))
        grant("other-issuer", "issuer")
        grant("other-audience", "audience")
        grant("alpha", "expired")
        grant("alpha", "disabled")

    for key, (principal, exportable) in docs.items():
        # Intentionally no vector on permitted fallback excerpt. All other personally
        # eligible items have deterministic vectors; recipient ranks must still gate.
        if key != "fallback":
            assert (
                index_approved_excerpt(
                    owner, principal, items[key].id, PROFILE, lambda _body: vector()
                )
                == exportable
            )
    return items, binding_rows


def catalog_manifest(resource, items):
    now = int(time.time())
    contents = {
        ("reader-a", "client-a"): [
            "alpha",
            "beta",
            "private",
            "no-export",
            "expired",
            "future",
            "wrong-edition",
            "wrong-digest",
            "other-issuer",
            "other-audience",
            "fallback",
        ],
        ("reader-a", "client-b"): ["alpha", "beta"],
        ("reader-b", "client-a"): ["bob", "alpha"],
        ("reader-a", "client-unbound"): ["alpha"],
        ("reader-a", "client-expired"): ["alpha"],
        ("reader-a", "client-disabled"): ["alpha"],
    }
    return {
        "resource": resource,
        "issuer": ISSUER,
        "rows": [
            {
                "client_id": client,
                "principal": principal,
                "anchor_id": items[key].id,
                "edition": items[key].edition,
                "excerpt_sha256": sha(items[key].text),
                "title": items[key].title,
                "doi": items[key].doi,
                "isbn": None,
                "current": True,
                "expires_at": now + 3600,
                "permission": "explicit-bibliographic-list",
            }
            for (principal, client), keys in contents.items()
            for key in keys
        ],
    }


class Bearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin, self.token = origin, token

    def auth_flow(self, request):
        assert str(request.url).startswith(self.origin + "/")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


@contextmanager
def app_server(app, sock):
    server = uvicorn.Server(
        uvicorn.Config(app, access_log=False, log_level="error", proxy_headers=False)
    )
    th = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    th.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.025)
        assert server.started
        yield
    finally:
        server.should_exit = True
        th.join(10)
        assert not th.is_alive()


def candidate(config, dsn):
    old = os.environ.get(runtime.DSN_ENV)
    os.environ[runtime.DSN_ENV] = dsn
    try:
        with patch.object(runtime, "LocalONNXEncoder", FixtureEncoder):
            return runtime.build_candidate(config)
    finally:
        if old is None:
            os.environ.pop(runtime.DSN_ENV, None)
        else:
            os.environ[runtime.DSN_ENV] = old


def prep(root, origin, items, mode, *, recipient=True):
    signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (root / "public.pem").write_bytes(
        signer.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    resource = origin + "/mcp"
    now = int(time.time())
    subjects = {"subject-a": "reader-a", "subject-b": "reader-b"}
    rows = [
        {
            "subject": sub,
            "client_id": client,
            "jti": secrets.token_hex(16),
            "expires_at": now + 600,
        }
        for sub in subjects
        for client in CLIENTS
    ]
    registry = {"subjects": subjects, "active_tokens": rows}
    write(root / "registry.json", registry)
    write(root / "catalog.json", catalog_manifest(resource, items))
    config = {
        "issuer": ISSUER,
        "resource": resource,
        "public_keys": {"fixture": "public.pem"},
        "clients": list(CLIENTS),
        "registry": "registry.json",
        "db_role": ROLE,
        "retrieval_mode": mode,
        "available_sources_manifest": "catalog.json",
    }
    if recipient:
        config["recipient_profile"] = "recipient-bound-v1"
    if mode != "bm25":
        config.update(
            model_dir="fixture-encoder-not-loaded",
            model_id=PROFILE.model_id,
            model_revision=PROFILE.revision,
        )
    path = root / "config.json"
    write(path, config)

    def issue(sub, client, **change):
        row = next(r for r in rows if (r["subject"], r["client_id"]) == (sub, client))
        fields = {
            "iss": ISSUER,
            "aud": resource,
            "sub": sub,
            "client_id": client,
            "jti": row["jti"],
            "iat": now,
            "exp": now + 600,
            "scope": "evidence:read",
            **change,
        }
        return jwt.encode(
            fields,
            signer,
            algorithm="RS256",
            headers={"kid": "fixture", "typ": "at+jwt"},
        )

    return path, issue, registry


@contextmanager
def bound_server(owner, dsn, root, mode, *, recipient=True):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        items, binding_rows = fixture(owner, origin + "/mcp")
        cfg, issue, registry = prep(root, origin, items, mode, recipient=recipient)
        app = candidate(cfg, dsn)
        with app_server(app, sock):
            yield origin, items, binding_rows, cfg, issue, registry


async def card_titles(client):
    result = await client.read_resource(URI)
    assert len(result.contents) == 1 and str(result.contents[0].uri) == URI
    payload = json.loads(result.contents[0].text)
    return {row["title"] for row in payload["sources"]}


async def search_ids(client, query):
    result = await client.call_tool("search", {"query": query})
    assert not result.is_error
    return {row["id"] for row in result.structured_content["results"]}


async def deny_fetch(client, item):
    hidden = await client.call_tool("fetch", {"id": item.id})
    missing = await client.call_tool("fetch", {"id": MISSING})
    assert hidden.is_error and missing.is_error and hidden.content == missing.content


async def receipt(http, origin, item, status):
    res = await http.get(origin + "/mcp/receipts/" + item.id)
    assert res.status_code == status and "no-store" in res.headers["cache-control"]
    if status == 200:
        assert item.text in res.text
    else:
        missing = await http.get(origin + "/mcp/receipts/" + MISSING)
        assert missing.status_code == status and missing.content == res.content


@contextmanager
def sdk_options():
    # No external proxies or client caching. Every check hits protected service.
    yield


async def principal_view(
    origin, issue, sub, client, items, expected, *, check_broad=True
):
    token = issue(sub, client)
    allowed = {items[k].id for k in expected}
    async with (
        httpx2.AsyncClient(
            auth=Bearer(origin, token), trust_env=False, timeout=15
        ) as http,
        Client(
            streamable_http_client(origin + "/mcp", http_client=http),
            read_timeout_seconds=15,
            cache=None,
        ) as sdk,
    ):
        if check_broad:
            got = await search_ids(sdk, "amber")
            assert got <= allowed
        for key, item in items.items():
            if key == "same-doi-hidden":
                continue  # same canonical DOI intentionally identifies alpha too.
            found = await search_ids(sdk, item.doi)
            assert found == ({item.id} if key in expected else set())
            if key in expected:
                fetched = await sdk.call_tool("fetch", {"id": item.id})
                assert (
                    not fetched.is_error
                    and fetched.structured_content["text"] == item.text
                )
                await receipt(http, origin, item, 200)
            else:
                await deny_fetch(sdk, item)
                await receipt(http, origin, item, 404)
        titles = await card_titles(sdk)
        assert titles == {items[k].title for k in expected}
        # Same explicit DOI may have independently approved edition candidates.
        await deny_fetch(sdk, items["same-doi-hidden"])
        await receipt(http, origin, items["same-doi-hidden"], 404)


async def exercise_recipient(
    owner, origin, items, binding_rows, issue, registry, root, mode
):
    await principal_view(
        origin, issue, "subject-a", "client-a", items, {"alpha", "fallback"}
    )
    await principal_view(origin, issue, "subject-a", "client-b", items, {"beta"})
    await principal_view(origin, issue, "subject-b", "client-a", items, {"bob"})
    for client in ("client-unbound", "client-expired", "client-disabled"):
        await principal_view(origin, issue, "subject-a", client, items, set())
    primary = issue("subject-a", "client-a")
    async with httpx2.AsyncClient(trust_env=False, timeout=10) as raw:
        for tok in (
            issue("subject-a", "client-a", iss=OTHER_ISSUER),
            issue("subject-a", "client-a", aud="http://127.0.0.1:1/mcp"),
            issue("subject-a", "client-a", exp=int(time.time()) - 1),
        ):
            bad = await raw.post(
                origin + "/mcp",
                headers={
                    "Authorization": "Bearer " + tok,
                    "Accept": "application/json, text/event-stream",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
            assert bad.status_code == 401
        # Unauthenticated direct receipt must not yield material.
        assert (
            await raw.get(origin + "/mcp/receipts/" + items["alpha"].id)
        ).status_code == 401

    async with (
        httpx2.AsyncClient(
            auth=Bearer(origin, primary), trust_env=False, timeout=15
        ) as http,
        Client(
            streamable_http_client(origin + "/mcp", http_client=http),
            read_timeout_seconds=15,
            cache=None,
        ) as sdk,
    ):
        # Normal broad, identifier and previously-known exact ID paths after
        # explicit transfer withdrawal. Same-DOI other edition cannot refill it.
        with owner.begin() as conn:
            conn.execute(
                update(transfers)
                .where(
                    transfers.c.binding_id == binding_rows["a"]["binding_id"],
                    transfers.c.item_id == items["alpha"].id,
                )
                .values(active=False)
            )
        assert items["alpha"].id not in await search_ids(sdk, "amber")
        assert await search_ids(sdk, items["alpha"].doi) == set()
        await deny_fetch(sdk, items["alpha"])
        await receipt(http, origin, items["alpha"], 404)
        assert await card_titles(sdk) == {items["fallback"].title}
        # A normal stale rank input from a formerly valid request is rechecked
        # under the current grant; no old excerpt vector can rank it.
        ctx = RecipientContext(ISSUER, origin + "/mcp", "client-a", "reader-a")
        with owner.connect() as conn:
            assert (
                list(
                    conn.execute(
                        recipient_excerpt_statement(
                            ctx, [items["alpha"].id], PROFILE, vector()
                        )
                    ).scalars()
                )
                == []
            )
        # Recipient grant cascades when the underlying personal read grant
        # is withdrawn; restoring the base grant alone cannot resurrect it.
        with owner.begin() as conn:
            conn.execute(
                delete(grants).where(
                    grants.c.principal == "reader-a",
                    grants.c.item_id == items["fallback"].id,
                )
            )
            assert not conn.execute(
                select(transfers.c.item_id).where(
                    transfers.c.item_id == items["fallback"].id
                )
            ).all()
            conn.execute(
                insert(grants),
                {"principal": "reader-a", "item_id": items["fallback"].id},
            )
        assert await search_ids(sdk, items["fallback"].doi) == set()
        await deny_fetch(sdk, items["fallback"])
        await receipt(http, origin, items["fallback"], 404)
        assert await card_titles(sdk) == set()
        # Authorized health is ready before the reader relation is unavailable.
        assert (await http.get(origin + "/healthz")).json() == {"status": "ready"}
        with owner.begin() as conn:
            conn.exec_driver_sql(
                f"REVOKE SELECT ON mcp_recipient_transfers FROM {ROLE}"
            )
        try:
            failed = await sdk.call_tool("search", {"query": "amber"})
            assert failed.is_error and "Service unavailable" in str(failed.content)
            failed_fetch = await sdk.call_tool("fetch", {"id": items["alpha"].id})
            assert failed_fetch.is_error and "Service unavailable" in str(
                failed_fetch.content
            )
            res = await http.get(origin + "/mcp/receipts/" + items["alpha"].id)
            assert res.status_code == 503 and res.text == "Service unavailable"
            try:
                await sdk.read_resource(URI)
                raise AssertionError(
                    "catalog succeeded during database permission fault"
                )
            except MCPError as err:
                assert "Available sources unavailable" in str(err)
            health = await http.get(origin + "/healthz")
            assert health.status_code == 503 and health.json() == {
                "status": "unavailable"
            }
        finally:
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"GRANT SELECT ON mcp_recipient_transfers TO {ROLE}"
                )
        # Token-registry withdrawal while an established client exists.
        revoked = {
            "subjects": registry["subjects"],
            "active_tokens": [
                r
                for r in registry["active_tokens"]
                if not (r["subject"] == "subject-a" and r["client_id"] == "client-a")
            ],
        }
        write(root / "registry.json", revoked)
        denied = await http.post(
            origin + "/mcp",
            headers={"Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        assert denied.status_code == 401
        write(root / "registry.json", registry)

    # The independent operator can withdraw the intended host binding itself.
    with owner.begin() as conn:
        conn.execute(
            update(bindings)
            .where(bindings.c.binding_id == binding_rows["b"]["binding_id"])
            .values(active=False)
        )
    await principal_view(origin, issue, "subject-a", "client-b", items, set())
    return {
        "mode": mode,
        "distinct_recipient_views": True,
        "unbound_expired_disabled": True,
        "wrong_issuer_audience_and_expired_token_401": True,
        "same_doi_unavailable_not_refilled": True,
        "withdrawal_channels": [
            "broad_search",
            "identifier_search",
            "direct_fetch",
            "receipt_html",
            "optional_catalog",
            "stale_dense_sql",
        ],
        "personal_read_grant_cascade_no_resurrection": True,
        "recipient_binding_withdrawn": True,
        "generic_operational_error_and_health503": True,
        "registry_token_withdrawn": True,
        "unknown_and_hidden_equal": True,
        "vectors": "deterministic synthetic, actual native pgvector (no encoder model)",
    }


async def legacy_view(origin, items, issue):
    # No opt-in key: unchanged pre-U1 per-principal grant behavior, not a host proof.
    for client in ("client-a", "client-b"):
        async with (
            httpx2.AsyncClient(
                auth=Bearer(origin, issue("subject-a", client)),
                trust_env=False,
                timeout=15,
            ) as http,
            Client(
                streamable_http_client(origin + "/mcp", http_client=http),
                read_timeout_seconds=15,
                cache=None,
            ) as sdk,
        ):
            assert await search_ids(sdk, items["private"].doi) == {items["private"].id}
            got = await sdk.call_tool("fetch", {"id": items["private"].id})
            assert not got.is_error
            await receipt(http, origin, items["private"], 200)
            if client == "client-a":
                assert items["private"].title in await card_titles(sdk)
    return True


def run(args):
    result = {
        "scope": "owned synthetic U1 opt-in local protected SDK and native PostgreSQL",
        "modes": [],
        "external_hosts": 0,
        "model_calls": 0,
    }
    with (
        tempfile.TemporaryDirectory(
            prefix="u1-fixture-", dir=args.scratch.resolve()
        ) as tmp,
        pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner,
    ):
        root = Path(tmp)
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        provision_recipient_store(owner)
        dsn = setup_reader(owner)
        for mode in ("bm25", "dense", "hybrid"):
            work = root / mode
            work.mkdir()
            with bound_server(owner, dsn, work, mode) as (
                origin,
                items,
                binding_rows,
                cfg,
                issue,
                registry,
            ):
                result["modes"].append(
                    asyncio.run(
                        exercise_recipient(
                            owner,
                            origin,
                            items,
                            binding_rows,
                            issue,
                            registry,
                            work,
                            mode,
                        )
                    )
                )
                # Profile explicitly refuses bare principal even inside trusted local code.
                with owner.connect() as conn:
                    assert not conn.execute(
                        recipient_excerpt_statement(
                            None, [items["alpha"].id], PROFILE, vector()
                        )
                    ).all()
                assert RecipientSQLRepository(owner).visible("reader-a") == ()
        legacy = root / "legacy"
        legacy.mkdir()
        with bound_server(owner, dsn, legacy, "bm25", recipient=False) as (
            origin,
            items,
            _,
            cfg,
            issue,
            _,
        ):
            result["legacy_default_per_principal_unchanged"] = asyncio.run(
                legacy_view(origin, items, issue)
            )
        # No profile tables means opt-in startup unavailable, not fallback to old reader.
        with owner.begin() as conn:
            conn.exec_driver_sql("DROP TABLE mcp_recipient_transfers")
        doc = json.loads(cfg.read_text())
        doc["recipient_profile"] = "recipient-bound-v1"
        write(cfg, doc)
        try:
            candidate(cfg, dsn)
            raise AssertionError(
                "recipient profile succeeded with missing transfer table"
            )
        except RuntimeError as err:
            assert str(err) == "MCP candidate unavailable"
        result["missing_recipient_table_profile_startup_unavailable"] = True
        # The same existing default configuration still starts without U1 tables.
        doc.pop("recipient_profile")
        write(cfg, doc)
        app = candidate(cfg, dsn)

        async def close_app():
            async with app.router.lifespan_context(app):
                pass

        asyncio.run(close_app())
        result["legacy_startup_without_recipient_tables"] = True
        with owner.connect() as conn:
            result["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    result["private_cluster_stopped"] = True
    result["withdrawal_channel_checks"] = sum(
        len(m["withdrawal_channels"]) for m in result["modes"]
    )
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(
        "Recipient profile synthetic native-PG/SDK acceptance passed all three modes."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("pg-bin", "scratch", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - never print source or credential payloads
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"U1 fixture failed: {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
