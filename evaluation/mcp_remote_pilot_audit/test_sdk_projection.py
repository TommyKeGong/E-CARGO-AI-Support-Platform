"""Compare synthetic projection to actual official SDK protected-resource output.

No listener or real authority. Authorization-server and host projections remain
invented; only the anonymous MCP resource discovery/challenge is observed.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import unittest
from pathlib import Path
from urllib.request import parse_http_list, parse_keqv_list

import httpx2
from cryptography.hazmat.primitives.asymmetric import rsa

from app.evidence.protected import ResourcePolicy, VerifiedAccessTokens, protected_app
from app.evidence.service import EvidenceService, MemoryRepository

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "scripts" / "audit_mcp_remote_pilot.py"
SPEC = importlib.util.spec_from_file_location("audit_mcp_remote_pilot", SCRIPT)
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)


class ActualAnonymousResourceProjection(unittest.IsolatedAsyncioTestCase):
    async def test_actual_mcp_sdk_projection(self):
        self.assertEqual("2.4.1", importlib.metadata.version("mcp"))
        fixture = json.loads((HERE / "fictional-new-chatgpt.json").read_text(encoding="utf-8"))
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        resource = fixture["resource"]
        policy = ResourcePolicy(
            fixture["issuer"], resource, {"test-ephemeral-public": key.public_key()},
            frozenset({fixture["client"]["client_id"]}),
        )
        verifier = VerifiedAccessTokens(policy, lambda *_: None, lambda *_: False)
        app = protected_app(EvidenceService(MemoryRepository(())), verifier)
        async with app.router.lifespan_context(app):
            # ASGITransport invokes the installed actual runtime without opening
            # a listener or resolving either reserved example.invalid host.
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="https://mcp.example.invalid",
                trust_env=False,
            ) as http:
                metadata = await http.get("/.well-known/oauth-protected-resource/mcp")
                self.assertEqual(200, metadata.status_code)
                body = {
                    "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
                }
                challenge = await http.post(
                    "/mcp", json=body, headers={
                        "Accept": "application/json, text/event-stream",
                        "Content-Type": "application/json",
                    },
                )
                self.assertEqual(401, challenge.status_code)
        actual_metadata = {field: metadata.json().get(field) for field in (
            "resource", "authorization_servers", "scopes_supported"
        )}
        headers = challenge.headers.get_list("www-authenticate")
        self.assertEqual(1, len(headers))
        scheme, _, params = headers[0].partition(" ")
        observed = parse_keqv_list(parse_http_list(params))
        challenge_projection = {
            "status": challenge.status_code,
            "scheme": scheme,
            "resource_metadata": observed.get("resource_metadata"),
            "scope": observed.get("scope", "").split(),
        }
        self.assertEqual(fixture["resource_metadata"], actual_metadata)
        self.assertEqual(fixture["challenge"], challenge_projection)
        fixture["resource_metadata"] = actual_metadata
        fixture["challenge"] = challenge_projection
        reviewed = audit_module.audit(fixture)
        self.assertEqual("static_profile_consistent_not_connected", reviewed["static_status"])
        self.assertEqual("not_checked", reviewed["actual_host"])
        self.assertEqual({"not_verified"}, set(reviewed["runtime_gates"].values()))
        print(json.dumps({
            "sdk_version": importlib.metadata.version("mcp"),
            "actual_sdk_asgi_requests": 2,
            "resource_discovery_status": metadata.status_code,
            "anonymous_challenge_status": challenge.status_code,
            "actual_protected_resource_projection_matches": True,
            "actual_challenge_projection_matches": True,
            "actual_public_listeners": 0,
            "external_network_requests": 0,
            "model_calls": 0,
            "actual_authority": False,
            "actual_commercial_host": False,
            "review_static_status": reviewed["static_status"],
        }, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
