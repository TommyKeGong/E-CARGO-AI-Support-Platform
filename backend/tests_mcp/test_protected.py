"""Official resource-server interoperability with a temporary in-process test issuer."""

import asyncio
import json
import logging
import os
import socket
import threading
import time
import unittest
from pathlib import Path

import httpx2
import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client

from app.evidence.local_preview import sample_releases
from app.evidence.protected import READ_SCOPE, ResourcePolicy, VerifiedAccessTokens, protected_app
from app.evidence.service import EvidenceService, MemoryRepository, Release


class FixtureBearer(httpx2.Auth):
    def __init__(self, token, origin):
        self.token, self.origin = token, origin

    def auth_flow(self, request):
        if not str(request.url).startswith(self.origin + "/"):
            raise RuntimeError("Fixture token is local only")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, rec):
        self.lines.append(rec.getMessage())


class ProtectedTests(unittest.TestCase):
    def test_real_http_resource_server(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            origin = f"http://127.0.0.1:{port}"
            resource = origin + "/mcp"
            issuer = "https://issuer.example.invalid/academic"
            signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            revoked = set()
            readers = {"a": "reader-A", "b": "reader-B"}

            def identity(iss, sub):
                return readers.get(sub) if iss == issuer else None

            def active(sub, client, jti):
                return jti not in revoked

            policy = ResourcePolicy(
                issuer, resource, {"ephemeral": signer.public_key()}, frozenset({"fixture-editor"})
            )
            verifier = VerifiedAccessTokens(policy, identity, active)
            source = sample_releases(port)
            repo = MemoryRepository(
                (
                    Release(source[0].evidence, frozenset({"reader-A"}), True),
                    Release(source[1].evidence, frozenset({"reader-B"}), True),
                )
            )
            app = protected_app(EvidenceService(repo), verifier)
            server = uvicorn.Server(
                uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False)
            )
            worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            capture = Capture()
            rootlog = logging.getLogger()
            rootlog.addHandler(capture)
            worker.start()
            tokens = []

            def issue(sub="a", **overrides):
                now = int(time.time())
                c = {
                    "sub": sub,
                    "aud": resource,
                    "iss": issuer,
                    "scope": READ_SCOPE,
                    "iat": now,
                    "exp": now + 240,
                    "jti": "sample-" + sub,
                    "client_id": "fixture-editor",
                    **overrides,
                }
                tok = jwt.encode(
                    c, signer, algorithm="RS256", headers={"kid": "ephemeral", "typ": "at+jwt"}
                )
                tokens.append(tok)
                return tok

            try:
                for _ in range(220):
                    if server.started:
                        break
                    time.sleep(0.025)
                self.assertTrue(server.started)
                asyncio.run(self.exercise(origin, issuer, issue, repo, revoked, source))
            finally:
                server.should_exit = True
                worker.join(8)
                rootlog.removeHandler(capture)
            self.assertFalse(worker.is_alive())
            # No sensitive request data in captured *application* records; no claims
            # about external reverse-proxy, IdP, or unaudited deployment logs.
            self.assertFalse(any(token in line for token in tokens for line in capture.lines))

    async def exercise(self, origin, issuer, issue, repo, revoked, source):
        resource = origin + "/mcp"
        metadata = origin + "/.well-known/oauth-protected-resource/mcp"
        headers = {
            "accept": "application/json, text/event-stream",
            "content-type": "application/json",
        }
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        observed = {}
        async with httpx2.AsyncClient(trust_env=False, follow_redirects=False, timeout=6) as http:
            anon = await http.post(resource, json=body, headers=headers)
            self.assertEqual(anon.status_code, 401)
            self.assertIn(metadata, anon.headers["www-authenticate"])
            self.assertIn("bearer", anon.headers["www-authenticate"].lower())
            self.assertNotIn("location", anon.headers)
            observed["anonymous_http"] = anon.status_code
            discovery = await http.get(metadata)
            self.assertEqual(discovery.status_code, 200)
            doc = discovery.json()
            self.assertEqual(doc["resource"], resource)
            self.assertIn(issuer, doc["authorization_servers"])
            self.assertIn(READ_SCOPE, doc["scopes_supported"])
            for label, tok, want in (
                ("expired", issue(exp=int(time.time()) - 60), 401),
                ("wrong_issuer", issue(iss="https://other.example.invalid"), 401),
                ("wrong_audience", issue(aud=origin + "/other"), 401),
                ("unknown_client", issue(client_id="different-fixture-client"), 401),
                ("unmapped_subject", issue("not-a-reader"), 401),
                ("missing_required_scope", issue(scope="profile"), 403),
            ):
                reply = await http.post(
                    resource, json=body, headers={**headers, "Authorization": "Bearer " + tok}
                )
                self.assertEqual(reply.status_code, want, label)
                self.assertNotIn(tok, reply.text)
                self.assertNotIn("location", reply.headers, label)
                observed[label] = reply.status_code

            async def as_reader(tok, key):
                async with Client(
                    resource, auth=FixtureBearer(tok, origin), read_timeout_seconds=6
                ) as client:
                    result = await client.call_tool("search", {"query": key})
                    self.assertFalse(result.is_error)
                    return result.structured_content["results"]

            token_a, token_b = issue(), issue("b")
            # Two clients, two server-mapped principals; never take caller ID from tool args.
            a, b = await asyncio.gather(as_reader(token_a, "amber"), as_reader(token_b, "dividers"))
            self.assertEqual(a[0]["id"], source[0].evidence.id)
            self.assertEqual(b[0]["id"], source[1].evidence.id)
            self.assertEqual(await as_reader(token_a, "dividers"), [])
            async with Client(
                resource, auth=FixtureBearer(token_a, origin), read_timeout_seconds=6
            ) as client:
                okay = await client.call_tool("fetch", {"id": a[0]["id"]})
                self.assertFalse(okay.is_error)
                forbidden = await client.call_tool("fetch", {"id": b[0]["id"]})
                missing = await client.call_tool("fetch", {"id": "ev1_" + "e" * 64})
                self.assertTrue(forbidden.is_error)
                self.assertEqual(forbidden.content, missing.content)
                repo.replace(())
                self.assertTrue((await client.call_tool("fetch", {"id": a[0]["id"]})).is_error)

            revoked.add("sample-a")
            inactive = await http.post(
                resource, json=body, headers={**headers, "Authorization": "Bearer " + token_a}
            )
            self.assertEqual(inactive.status_code, 401)
            observed["token_revoked"] = inactive.status_code
            for path in ("/sample/alpha", "/papers", "/evidence/" + a[0]["id"]):
                self.assertEqual((await http.get(origin + path)).status_code, 404)
            observed.update(
                {
                    "protected_metadata": 200,
                    "two_principals_isolated": True,
                    "grant_revoked_in_active_session": True,
                    "no_document_route": True,
                }
            )
        if path := os.environ.get("ECARGO_MCP_AUTH_TRACE"):
            Path(path).write_text(
                json.dumps(
                    {
                        "issuer": "local simulated issuer; ephemeral signing key",
                        "transport": "actual loopback HTTP; official SDK clients",
                        "observed": observed,
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf8",
            )
