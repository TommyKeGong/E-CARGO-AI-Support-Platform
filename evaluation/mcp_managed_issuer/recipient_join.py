"""Real isolated PG + actual SDK ASGI; synthetic authority and corpus only."""

import argparse
import asyncio
import importlib.util
import json
import time
from pathlib import Path
from urllib.parse import parse_qs

import httpx2
from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from app.evidence.recipient_access import bindings, provision_recipient_store
from app.evidence.sql_repository import grants, manifest_metadata
from app.models import Base
from recipient_candidate import build_recipient_introspection_candidate
from sqlalchemy import create_engine, delete, text, update

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "u1_fixture", ROOT / "evaluation/mcp_recipient_access/run.py"
)
u1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u1)
RESOURCE = "https://resource.example.invalid/mcp"
ENDPOINT = "https://issuer.example.invalid/introspect"


async def exercise(owner, engine, items, binding_rows):
    now = int(time.time())
    authority = {
        "fixture-a": {"sub": "alice", "client_id": "client-a"},
        "fixture-b": {"sub": "alice", "client_id": "client-b"},
        "fixture-c": {"sub": "bob", "client_id": "client-a"},
    }
    access = {
        (u1.ISSUER, "alice", "client-a"): "reader-a",
        (u1.ISSUER, "alice", "client-b"): "reader-a",
        (u1.ISSUER, "bob", "client-a"): "reader-b",
    }
    inactive = set()
    requests = 0

    def mock(request):
        nonlocal requests
        requests += 1
        assert str(request.url) == ENDPOINT and request.method == "POST"
        token = parse_qs(request.content.decode())["token"][0]
        if token not in authority or token in inactive:
            return httpx2.Response(200, json={"active": False})
        return httpx2.Response(
            200,
            json={
                "active": True,
                "iss": u1.ISSUER,
                "aud": RESOURCE,
                "scope": "evidence:read",
                "token_type": "Bearer",
                "exp": now + 600,
                "iat": now,
                **authority[token],
            },
        )

    policy = IntrospectionPolicy(
        u1.ISSUER, RESOURCE, ENDPOINT, frozenset({"client-a", "client-b"})
    )
    verifier = IntrospectionVerifier(
        policy,
        "fictional-resource",
        "fictional-secret",
        lambda issuer, sub, client: access.get((issuer, sub, client)),
        enabled=True,
        transport=httpx2.MockTransport(mock),
    )
    app = build_recipient_introspection_candidate(
        verifier=verifier,
        engine=engine,
        reader_role=u1.ROLE,
        enabled=True,
        recipient_profile="recipient-bound-v1",
    )
    checks = []
    hdr = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    total_authenticated = 0
    async with app.router.lifespan_context(app), httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="https://resource.example.invalid",
        trust_env=False,
    ) as http:

        async def call(token, name, args):
            nonlocal total_authenticated
            headers = {**hdr}
            if token:
                headers["Authorization"] = "Bearer " + token
                total_authenticated += 1
            r = await http.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": args},
                },
                headers=headers,
            )
            return r.status_code, r.json()

        async def receipt(token, item):
            nonlocal total_authenticated
            total_authenticated += 1
            r = await http.get(
                "/mcp/receipts/" + item.id,
                headers={"Authorization": "Bearer " + token},
            )
            return r

        async def assert_access(label, token, item, allowed):
            status, doc = await call(token, "search", {"query": item.doi})
            assert status == 200
            got = doc["result"]["structuredContent"]["results"]
            assert (item.id in {x["id"] for x in got}) == allowed
            status, doc = await call(token, "fetch", {"id": item.id})
            assert status == 200
            if allowed:
                assert doc["result"]["structuredContent"]["id"] == item.id
            else:
                assert doc["result"]["isError"]
            r = await receipt(token, item)
            assert r.status_code == (200 if allowed else 404)
            assert (item.text in r.text) == allowed
            checks.append(label)

        async def auth_deny(label, token, item):
            for name, args in (
                ("search", {"query": item.doi}),
                ("fetch", {"id": item.id}),
            ):
                status, _ = await call(token, name, args)
                assert status == 401
            assert (await receipt(token, item)).status_code == 401
            checks.append(label)

        status, _ = await call(None, "search", {"query": "amber"})
        assert status == 401
        metadata = await http.get("/.well-known/oauth-protected-resource/mcp")
        assert metadata.json()["resource"] == RESOURCE and metadata.json()[
            "authorization_servers"
        ] == [u1.ISSUER]
        assert requests == 0
        await assert_access(
            "reader-a/client-a alpha", "fixture-a", items["alpha"], True
        )
        await assert_access(
            "same reader/client-b alpha denied", "fixture-b", items["alpha"], False
        )
        await assert_access(
            "reader-a/client-b beta", "fixture-b", items["beta"], True
        )
        await assert_access(
            "reader-b/client-a bob", "fixture-c", items["bob"], True
        )
        await assert_access(
            "reader-b/client-a alpha denied", "fixture-c", items["alpha"], False
        )
        inactive.add("fixture-a")
        await auth_deny("authority inactive", "fixture-a", items["alpha"])
        inactive.clear()
        access.pop((u1.ISSUER, "alice", "client-a"))
        await auth_deny(
            "operator reader mapping removed", "fixture-a", items["alpha"]
        )
        access[(u1.ISSUER, "alice", "client-a")] = "reader-a"
        with owner.begin() as conn:
            conn.execute(
                delete(grants).where(
                    grants.c.principal == "reader-a",
                    grants.c.item_id == items["alpha"].id,
                )
            )
        await assert_access(
            "SQL reader grant removed", "fixture-a", items["alpha"], False
        )
        await assert_access(
            "other still allowed", "fixture-a", items["fallback"], True
        )
        with owner.begin() as conn:
            conn.execute(
                update(bindings)
                .where(bindings.c.binding_id == binding_rows["a"]["binding_id"])
                .values(active=False)
            )
        await assert_access(
            "receiving client-a revoked", "fixture-a", items["fallback"], False
        )
        await assert_access("client-b unaffected", "fixture-b", items["beta"], True)
        assert requests == total_authenticated
    return {
        "three_channel_cases": checks,
        "authenticated_http_requests": total_authenticated,
        "authority_post_requests": requests,
        "anonymous_401": True,
        "metadata_verified": True,
        "actual_sdk": "2.4.1 ASGI",
        "authority": "MockTransport synthetic",
        "external_host_calls": 0,
        "generation_calls": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pg-bin", "scratch", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    with u1.pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner:
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        provision_recipient_store(owner)
        items, bindings_rows = u1.fixture(owner, RESOURCE)
        dsn = u1.setup_reader(owner)
        engine = create_engine(
            dsn,
            hide_parameters=True,
            echo=False,
            connect_args={
                "options": "-c default_transaction_read_only=on -c search_path=pg_catalog,public"
            },
        )
        try:
            result = asyncio.run(exercise(owner, engine, items, bindings_rows))
            with owner.connect() as conn:
                result["postgresql_version"] = conn.scalar(text("SHOW server_version"))
        finally:
            engine.dispose()
    result["private_cluster_stopped"] = True
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print("Recipient-bound managed-issuer integration passed")


if __name__ == "__main__":
    main()
