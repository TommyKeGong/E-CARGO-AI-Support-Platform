"""Descriptor-only regression on actual SDK; fictional evidence and temporary signer."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

import httpx2
import jwt
from app.evidence.protected import READ_SCOPE, ResourcePolicy, VerifiedAccessTokens, protected_app
from app.evidence.service import EvidenceService, MemoryRepository
from app.evidence.stdio_pack import parse_pack
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "evaluation/mcp_stdio_pack/sample.json"
PRINCIPAL = "local-demo"
ORIGIN = "https://resource.example.invalid"
RESOURCE = ORIGIN + "/mcp"
ISSUER = "https://issuer.example.invalid/academic"
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
SCHEME = [{"type": "oauth2", "scopes": [READ_SCOPE]}]
MODES = (("legacy", "2025-11-25", "initialize"), ("auto", "2026-07-28", "discover"))


def sha(value):
    return hashlib.sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def normalized_tools(result, expected_auth):
    tools = {
        t.name: t.model_dump(mode="json", by_alias=True, exclude_none=True)
        for t in result.tools
    }
    assert set(tools) == {"search", "fetch"}
    declarations = {}
    for name, tool in tools.items():
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["destructiveHint"] is False
        assert set(tool["inputSchema"]["properties"]) == {
            "query" if name == "search" else "id"
        }
        meta = tool.get("_meta", {})
        declaration = meta.pop("securitySchemes", None)
        assert declaration == (SCHEME if expected_auth else None)
        declarations[name] = declaration
        if not meta:
            tool.pop("_meta", None)
    return {
        "canonical_descriptor_sha256": sha(tools),
        "advertised_oauth_scopes": declarations,
        "names": sorted(tools),
    }


async def exercise(client, protocol, handshake, expected_auth, exact):
    assert client.protocol_version == protocol
    actual = "initialize" if client.session.initialize_result else "discover"
    assert actual == handshake
    descriptors = normalized_tools(await client.list_tools(), expected_auth)
    outputs = []
    for tool, args, expected in (
        ("search", {"query": "amber"}, {"results": [exact.listing()]}),
        ("fetch", {"id": exact.id}, exact.document()),
        ("search", {"query": "10.5555/unknown-synthetic-source"}, {"results": []}),
        ("fetch", {"id": "ev1_" + "0"*64}, None),
    ):
        r = await client.call_tool(tool, args)
        if expected is None:
            assert r.is_error
        else:
            assert not r.is_error and r.structured_content == expected
            assert len(r.content) == 1 and json.loads(r.content[0].text) == expected
        outputs.append(r.model_dump(mode="json", by_alias=True, exclude_none=True))
    return {
        **descriptors, "protocol": protocol, "handshake": handshake,
        "response_sha256": sha(outputs), "tool_calls": len(outputs),
        "software_version": client.server_info.version,
    }


async def local(mode, protocol, handshake, exact):
    # True official SDK-managed stdio subprocess, not a protected HTTP server
    # invoked in-process through a local transport.
    params = StdioServerParameters(
        command=sys.executable,
        args=["-B", "-m", "app.evidence.stdio_pack",
              "--pack", str(SAMPLE), "--principal", PRINCIPAL],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "backend")},
    )
    async with Client(params, mode=mode, read_timeout_seconds=15, cache=None) as client:
        return await exercise(client, protocol, handshake, False, exact)


class SyntheticNoLocations:
    """Tests optional descriptor branch; no real locator service/SQL used."""
    def read(self, *_args):
        return []


async def protected(mode, protocol, handshake, expected_auth, releases, *, optional=False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    registry = {"fictional-jti"}
    policy = ResourcePolicy(
        ISSUER, RESOURCE, {"ephemeral": key.public_key()},
        frozenset({"one-fixture-client"}),
    )
    verifier = VerifiedAccessTokens(
        policy,
        lambda iss, sub: PRINCIPAL if (iss, sub) == (ISSUER, "fixture-subject") else None,
        lambda _sub, _client, jti: jti in registry,
    )

    def token(scope):
        now = int(time.time())
        return jwt.encode({
            "sub": "fixture-subject", "aud": RESOURCE, "iss": ISSUER, "scope": scope,
            "iat": now, "exp": now + 300, "jti": "fictional-jti",
            "client_id": "one-fixture-client",
        }, key, algorithm="RS256", headers={"kid": "ephemeral", "typ": "at+jwt"})

    extra = {}
    if optional:
        extra.update(
            access_context=lambda verified: (
                (verified.claims or {}).get("evidence_principal") if verified else None
            ),
            listing_locations=SyntheticNoLocations(),
        )
    service = EvidenceService(MemoryRepository(releases), retrieval_mode="bm25")
    app = protected_app(service, verifier, **extra)
    bearer = token(READ_SCOPE)
    no_scope = token("other:read")
    async with app.router.lifespan_context(app):
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=ORIGIN,
            trust_env=False, follow_redirects=False, timeout=15,
        ) as raw:
            anonymous = await raw.post("/mcp", json=BODY, headers=HEADERS)
            assert anonymous.status_code == 401
            assert "resource_metadata" in anonymous.headers["www-authenticate"]
            assert "location" not in anonymous.headers
            missing_scope = await raw.post(
                "/mcp", json=BODY,
                headers={**HEADERS, "Authorization": "Bearer " + no_scope},
            )
            assert missing_scope.status_code == 403
            metadata = await raw.get("/.well-known/oauth-protected-resource/mcp")
            assert metadata.status_code == 200
            assert metadata.json()["resource"] == RESOURCE
            assert metadata.json()["scopes_supported"] == [READ_SCOPE]
        async with (
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url=ORIGIN,
                headers={"Authorization": "Bearer " + bearer}, trust_env=False, timeout=15,
            ) as http,
            Client(streamable_http_client(RESOURCE, http_client=http),
                   mode=mode, read_timeout_seconds=15, cache=None) as client,
        ):
            result = await exercise(client, protocol, handshake, expected_auth, releases[0].evidence)
            registry.clear()
            revoked = await http.post("/mcp", json=BODY, headers=HEADERS)
            assert revoked.status_code == 401
    result.update({
        "anonymous": anonymous.status_code, "missing_scope": missing_scope.status_code,
        "withdrawn": revoked.status_code, "resource_discovery": metadata.status_code,
        "discovery_sha256": sha(metadata.json()),
    })
    return result


async def run(expected_auth):
    assert version("mcp") == "2.4.1"
    releases = parse_pack(SAMPLE.read_bytes(), PRINCIPAL)
    assert len(releases) == 2
    rows = {}
    for mode, protocol, handshake in MODES:
        rows["stdio-" + mode] = await local(mode, protocol, handshake, releases[0].evidence)
        rows["protected-" + mode] = await protected(
            mode, protocol, handshake, expected_auth, releases
        )
        rows["optional-protected-" + mode] = await protected(
            mode, protocol, handshake, expected_auth, releases, optional=True
        )
    return {
        "sdk": version("mcp"),
        "fictional_sample_sha256": hashlib.sha256(SAMPLE.read_bytes()).hexdigest(),
        "actual_legacy_and_current_protocol": True,
        "external_network_requests": 0, "model_calls": 0,
        "actual_local_stdio_subprocess_runs": 2,
        "actual_protected_sdk_asgi_sessions": 4,
        "optional_location_service": "no-op synthetic stub only",
        "tool_calls": sum(row["tool_calls"] for row in rows.values()),
        "host_login": False, "actual_public_listeners": 0, "sessions": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("before", "candidate"), required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.expect == "candidate")), sort_keys=True, indent=2))
