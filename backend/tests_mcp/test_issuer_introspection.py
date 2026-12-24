"""No real authority requests: HTTP MockTransport responses and actual SDK ASGI."""

import time
import unittest
from urllib.parse import parse_qs

import httpx2

from app.evidence.issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from app.evidence.protected import protected_app
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release

ISSUER = "https://issuer.example.invalid/academic"
ENDPOINT = "https://issuer.example.invalid/introspect"
RESOURCE = "https://resource.example.invalid/mcp"


class Fixture:
    def __init__(self):
        self.calls = 0
        self.now = int(time.time())
        self.claims = {
            "active": True,
            "iss": ISSUER,
            "aud": RESOURCE,
            "sub": "alice",
            "client_id": "approved-host",
            "scope": "evidence:read",
            "exp": self.now + 240,
            "iat": self.now,
            "token_type": "Bearer",
        }
        self.status = 200
        self.override = None
        self.grants = {(ISSUER, "alice", "approved-host"): "alice-approved-host"}
        self.policy = IntrospectionPolicy(ISSUER, RESOURCE, ENDPOINT, frozenset({"approved-host"}))

    def handler(self, request):
        self.calls += 1
        assert request.method == "POST" and str(request.url) == ENDPOINT
        assert request.headers["authorization"].startswith("Basic ")
        assert parse_qs(request.content.decode()) == {
            "token": ["fictional-token"],
            "token_type_hint": ["access_token"],
        }
        if self.override is not None:
            return self.override
        return httpx2.Response(self.status, json=self.claims)

    def verifier(self, enabled=True):
        return IntrospectionVerifier(
            self.policy,
            "fixture-resource",
            "fixture-secret",
            lambda issuer, sub, client: self.grants.get((issuer, sub, client)),
            enabled=enabled,
            transport=httpx2.MockTransport(self.handler),
            now=lambda: self.now,
        )


class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_and_fresh_revocation(self):
        f = Fixture()
        self.assertIsNone(await f.verifier(False).verify_token("fictional-token"))
        self.assertEqual(f.calls, 0)
        v = f.verifier()
        token = await v.verify_token("fictional-token")
        self.assertEqual(token.resource, RESOURCE)
        self.assertEqual(token.claims, {"evidence_principal": "alice-approved-host"})
        f.claims["active"] = False
        self.assertIsNone(await v.verify_token("fictional-token"))
        f.claims["active"] = True
        f.grants.clear()
        self.assertIsNone(await v.verify_token("fictional-token"))
        self.assertEqual(f.calls, 3)

    async def test_authoritative_fields(self):
        for key, value in [
            ("active", 1),
            ("iss", "https://other.example.invalid"),
            ("aud", "https://other.example.invalid/mcp"),
            ("aud", [RESOURCE, "https://other.example.invalid/mcp"]),
            ("resource", "https://other.example.invalid"),
            ("sub", "someone"),
            ("client_id", "other-host"),
            ("scope", "other"),
            ("token_type", "refresh_token"),
            ("exp", False),
            ("exp", 0),
            ("iat", 99999999999),
            ("nbf", 99999999999),
        ]:
            with self.subTest(key=key, value=value):
                f = Fixture()
                f.claims[key] = value
                self.assertIsNone(await f.verifier().verify_token("fictional-token"))
        for key in ("iss", "aud", "sub", "client_id", "exp", "scope", "token_type"):
            f = Fixture()
            del f.claims[key]
            self.assertIsNone(await f.verifier().verify_token("fictional-token"))
        f = Fixture()
        f.claims["aud"] = [RESOURCE]
        self.assertIsNotNone(await f.verifier().verify_token("fictional-token"))

    async def test_unavailable_responses(self):
        for status in (401, 429, 500, 302):
            f = Fixture()
            f.status = status
            self.assertIsNone(await f.verifier().verify_token("fictional-token"))
            self.assertEqual(f.calls, 1)
        for response in (
            httpx2.Response(200, content=b"not json", headers={"content-type": "application/json"}),
            httpx2.Response(
                200,
                content=b'{"active":true,"active":false}',
                headers={"content-type": "application/json"},
            ),
            httpx2.Response(200, json={"active": True, "large": "x" * 20000}),
        ):
            f = Fixture()
            f.override = response
            self.assertIsNone(await f.verifier().verify_token("fictional-token"))

    async def test_actual_sdk_asgi(self):
        f = Fixture()
        a = Evidence(
            "fictional-a",
            "fixture-v1",
            "p1",
            "Alder",
            "Fictional amber record.",
            "https://example.invalid/a",
            1,
        )
        b = Evidence(
            "fictional-b",
            "fixture-v1",
            "p1",
            "Birch",
            "Fictional amber private.",
            "https://example.invalid/b",
            1,
        )
        svc = EvidenceService(
            MemoryRepository(
                (
                    Release(a, frozenset({"alice-approved-host"}), True),
                    Release(b, frozenset({"other"}), True),
                )
            )
        )
        app = protected_app(svc, f.verifier())
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="https://resource.example.invalid",
                trust_env=False,
            ) as http:
                body = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "search", "arguments": {"query": "amber"}},
                }
                response = await http.post("/mcp", json=body, headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertIn(
                    "/.well-known/oauth-protected-resource/mcp",
                    response.headers["www-authenticate"],
                )
                discovery = await http.get("/.well-known/oauth-protected-resource/mcp")
                self.assertEqual(discovery.json()["authorization_servers"], [ISSUER])
                self.assertEqual(discovery.json()["resource"], RESOURCE)
                headers["Authorization"] = "Bearer fictional-token"
                response = await http.post("/mcp", json=body, headers=headers)
                self.assertEqual(response.status_code, 200)
                result = response.json()["result"]["structuredContent"]["results"]
                self.assertEqual([r["id"] for r in result], [a.id])
                body["params"] = {"name": "fetch", "arguments": {"id": a.id}}
                response = await http.post("/mcp", json=body, headers=headers)
                self.assertEqual(response.json()["result"]["structuredContent"]["id"], a.id)
                body["params"]["arguments"]["id"] = b.id
                response = await http.post("/mcp", json=body, headers=headers)
                self.assertTrue(response.json()["result"]["isError"])
                f.claims["active"] = False
                body["params"]["arguments"]["id"] = a.id
                response = await http.post("/mcp", json=body, headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(f.calls, 4)


if __name__ == "__main__":
    unittest.main()
