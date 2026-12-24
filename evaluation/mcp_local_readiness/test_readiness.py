"""Standard-library tests, with optional separate genuine MCP SDK fixture."""

import contextlib
import json
import os
import socket
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import check_mcp_local_readiness as probe

ISSUER = "https://issuer.example.invalid"


@contextlib.contextmanager
def fixture(mode):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests.append(
                (
                    self.path,
                    self.headers.get("Authorization"),
                    self.headers.get("Cookie"),
                )
            )
            origin = f"http://127.0.0.1:{self.server.server_port}"
            status, content_type, obj = 200, "application/json", None
            if mode == "redirect":
                self.send_response(302)
                self.send_header("Location", "http://example.invalid/never")
                self.end_headers()
                return
            if mode == "webpage":
                content_type, obj = "text/html", "<html>fiction</html>"
            elif self.path == "/healthz":
                obj = {"status": "ready"} if mode != "bad_json" else "{"
            elif self.path == "/.well-known/oauth-protected-resource/mcp":
                obj = {"resource": origin + "/mcp", "authorization_servers": [ISSUER]}
                if mode == "bad_issuer":
                    obj["authorization_servers"] = ["https://other.example.invalid"]
                if mode == "missing_metadata":
                    status = 404
                if mode == "oversize":
                    obj["padding"] = "x" * 20000
            elif self.path == "/mcp":
                self.send_response(401 if mode != "no_401" else 200)
                if mode != "no_header":
                    self.send_header(
                        "WWW-Authenticate",
                        'Bearer error="invalid_token", resource_metadata="'
                        + origin
                        + '/.well-known/oauth-protected-resource/mcp"',
                    )
                self.end_headers()
                return
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            try:
                self.wfile.write(
                    (obj if isinstance(obj, str) else json.dumps(obj)).encode()
                )
            except BrokenPipeError:
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port, requests
        finally:
            server.shutdown()
            worker.join()


class ReadinessTests(unittest.TestCase):
    def test_default_invalid_no_network(self):
        with patch.object(
            probe, "request", side_effect=AssertionError("unexpected network")
        ):
            self.assertEqual(probe.check()["status"], "not_checked")
            for args in [
                (0, ISSUER),
                (65536, ISSUER),
                ("5432", ISSUER),
                (123, None),
                (123, "http://example.invalid"),
                (123, "https://secret:user@example.invalid"),
            ]:
                self.assertEqual(probe.check(*args)["status"], "invalid_configuration")

    def test_modes(self):
        for mode in [
            "healthy",
            "redirect",
            "webpage",
            "bad_json",
            "missing_metadata",
            "bad_issuer",
            "oversize",
            "no_401",
            "no_header",
        ]:
            with (
                self.subTest(mode=mode),
                fixture(mode) as (port, calls),
                patch.dict(
                    os.environ,
                    {
                        "HTTP_PROXY": "http://127.0.0.1:1",
                        "ALL_PROXY": "http://127.0.0.1:1",
                        "NO_PROXY": "",
                    },
                ),
            ):
                result = probe.check(port, ISSUER)
                self.assertEqual(
                    result["status"] == "anonymous_local_readiness_verified",
                    mode == "healthy",
                )
                self.assertEqual(
                    calls,
                    [
                        (p, None, None)
                        for p in [
                            "/healthz",
                            "/.well-known/oauth-protected-resource/mcp",
                            "/mcp",
                        ]
                    ],
                )
                self.assertNotIn(ISSUER, json.dumps(result))
                self.assertNotIn("invalid_token", json.dumps(result))
                self.assertEqual(result["login"], "not_checked")
                self.assertEqual(result["corpus_permission"], "not_checked")
                self.assertEqual(result["search"], "not_checked")
                self.assertEqual(result["public_availability"], "not_checked")

    def test_offline(self):
        # Retain an explicitly bound, non-listening ephemeral port.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.assertEqual(
                probe.check(sock.getsockname()[1], ISSUER)["status"],
                "anonymous_local_readiness_not_verified",
            )

    @unittest.skipUnless(
        os.getenv("MCP_READINESS_SDK_FIXTURE") == "1", "optional installed SDK fixture"
    )
    def test_real_sdk(self):
        # Genuine protected transport/discovery; synthetic health route only,
        # does not claim a PostgreSQL candidate preflight.
        import uvicorn
        from app.evidence.protected import (
            ResourcePolicy,
            VerifiedAccessTokens,
            protected_app,
        )
        from app.evidence.service import EvidenceService, MemoryRepository
        from cryptography.hazmat.primitives.asymmetric import rsa
        from starlette.responses import JSONResponse

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            policy = ResourcePolicy(
                ISSUER,
                f"http://127.0.0.1:{port}/mcp",
                {
                    "fictional-key": rsa.generate_private_key(
                        public_exponent=65537, key_size=2048
                    ).public_key()
                },
                frozenset({"fictional-client"}),
            )
            verifier = VerifiedAccessTokens(policy, lambda *_: None, lambda *_: False)
            app = protected_app(EvidenceService(MemoryRepository(())), verifier)
            app.add_route(
                "/healthz", lambda _: JSONResponse({"status": "ready"}), methods=["GET"]
            )
            server = uvicorn.Server(
                uvicorn.Config(
                    app, log_level="error", access_log=False, proxy_headers=False
                )
            )
            worker = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            worker.start()
            try:
                for _ in range(160):
                    if server.started:
                        break
                    time.sleep(0.025)
                self.assertTrue(server.started)
                self.assertEqual(
                    probe.check(port, ISSUER)["status"],
                    "anonymous_local_readiness_verified",
                )
            finally:
                server.should_exit = True
                worker.join(10)


if __name__ == "__main__":
    unittest.main()
