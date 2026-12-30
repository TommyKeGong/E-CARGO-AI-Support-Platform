"""Real loopback TLS fixture for public readiness diagnostic; no OAuth exchange."""
import copy
import datetime
import http.server
import json
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import probe_mcp_remote_readiness as check

CONFIG = {
    "profile": check.PROFILE, "fictional_only": True,
    "resource": "https://mcp.example.invalid/mcp",
    "resource_metadata_url": "https://mcp.example.invalid/.well-known/oauth-protected-resource/mcp",
    "issuer": "https://issuer.example.invalid/tenant",
    "issuer_metadata_url": "https://issuer.example.invalid/.well-known/oauth-authorization-server/tenant",
    "registration_mode": "cimd", "token_auth_method": "none",
}
RESOURCE = {
    "resource": CONFIG["resource"], "authorization_servers": [CONFIG["issuer"]],
    "scopes_supported": ["evidence:read"], "bearer_methods_supported": ["header"],
}
ISSUER = {
    "issuer": CONFIG["issuer"],
    "authorization_endpoint": CONFIG["issuer"] + "/authorize",
    "token_endpoint": CONFIG["issuer"] + "/token",
    "introspection_endpoint": CONFIG["issuer"] + "/introspect",
    "registration_endpoint": CONFIG["issuer"] + "/register",
    "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
    "code_challenge_methods_supported": ["S256"],
    "scopes_supported": ["evidence:read", "offline_access"],
    "token_endpoint_auth_methods_supported": ["none"],
    "introspection_endpoint_auth_methods_supported": ["client_secret_basic"],
    "client_id_metadata_document_supported": True,
    "authorization_response_iss_parameter_supported": True,
}
AUTH = 'Bearer resource_metadata="' + CONFIG["resource_metadata_url"] + '", scope="evidence:read"'


def certificates(folder):
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fictional readiness CA")])
    ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - datetime.timedelta(minutes=1))
          .not_valid_after(now + datetime.timedelta(hours=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .sign(ca_key, hashes.SHA256()))
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mcp.example.invalid")])
    leaf = (x509.CertificateBuilder().subject_name(leaf_name).issuer_name(name)
            .public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([
                x509.DNSName("mcp.example.invalid"), x509.DNSName("issuer.example.invalid"),
            ]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    ca_path, leaf_path, key_path = (folder / n for n in ("ca.pem", "leaf.pem", "key.pem"))
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    leaf_path.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(leaf_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(leaf_path, key_path)
    client = ssl.create_default_context(cafile=ca_path)
    assert client.check_hostname and client.verify_mode == ssl.CERT_REQUIRED
    return server, client


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.observed.append((self.command, self.headers["Host"], self.path,
                                     "Authorization" in self.headers, json.loads(data)["method"]))
        self.respond(self.server.auth)

    def do_GET(self):
        self.server.observed.append((self.command, self.headers["Host"], self.path,
                                     "Authorization" in self.headers, None))
        if self.headers["Host"] == "mcp.example.invalid":
            self.respond(self.server.resource)
        else:
            self.respond(self.server.issuer)

    def respond(self, response):
        status, headers, body = response
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass


def document(data, mime="application/json"):
    return 200, [("Content-Type", mime)], json.dumps(data).encode()


class ReadinessTests(unittest.TestCase):
    requests = 0
    cases = 0

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo readiness tls ")
        self.addCleanup(self.temp.cleanup)
        server_ctx, self.client_ctx = certificates(Path(self.temp.name))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.socket = server_ctx.wrap_socket(self.server.socket, server_side=True)
        self.server.observed = []
        self.server.auth = 401, [("WWW-Authenticate", AUTH)], b"fictional error body"
        self.server.resource = document(RESOURCE)
        self.server.issuer = document(ISSUER)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .03})
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        ReadinessTests.requests += len(self.server.observed)
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())

    def connect(self, hostname):
        self.assertIn(hostname, ("mcp.example.invalid", "issuer.example.invalid"))
        return socket.create_connection(("127.0.0.1", self.server.server_port), timeout=2)

    def run_probe(self, config=None):
        ReadinessTests.cases += 1
        result = check.probe(config or copy.deepcopy(CONFIG), fixture=True,
                             transport=lambda url, method: check.request(
                                 url, method, context=self.client_ctx, connect=self.connect))
        self.assertFalse(result["credentials_sent"])
        self.assertEqual(result["tool_calls"], 0)
        self.assertEqual(result["actual_host_connection"], "not_verified")
        self.assertFalse(any(row[3] for row in self.server.observed))
        return result

    def test_success_three_requests(self):
        result = self.run_probe()
        self.assertEqual(result["status"], "public_discovery_ready_not_connected")
        self.assertEqual(result["network_requests"], 3)
        self.assertTrue(result["refresh_token_advertised"])
        self.assertEqual(self.server.observed, [
            ("POST", "mcp.example.invalid", "/mcp", False, "initialize"),
            ("GET", "mcp.example.invalid", "/.well-known/oauth-protected-resource/mcp", False, None),
            ("GET", "issuer.example.invalid", "/.well-known/oauth-authorization-server/tenant", False, None),
        ])

    def test_redirect_not_followed(self):
        self.server.auth = 302, [("Location", "https://wrong.example.invalid/login")], b""
        self.assertEqual(self.run_probe()["issue"], "anonymous_mcp_not_401")
        self.assertEqual(len(self.server.observed), 1)

    def test_wrong_challenge_metadata_no_discovered_url_request(self):
        self.server.auth = 401, [("WWW-Authenticate", AUTH.replace(
            "mcp.example.invalid", "wrong.example.invalid"))], b""
        self.assertEqual(self.run_probe()["issue"], "challenge_metadata_url_mismatch")
        self.assertEqual(len(self.server.observed), 1)

    def test_wrong_resource_no_issuer_request(self):
        self.server.resource = document({**RESOURCE, "resource": "https://wrong.example.invalid/mcp"})
        self.assertEqual(self.run_probe()["issue"], "resource_metadata_mismatch")
        self.assertEqual(len(self.server.observed), 2)

    def test_missing_pkce_wrong_issuer_cimd(self):
        for changes, issue in (
            ({"issuer": "https://wrong.example.invalid"}, "issuer_metadata_mismatch"),
            ({"code_challenge_methods_supported": ["plain"]}, "code_challenge_methods_supported_missing"),
            ({"client_id_metadata_document_supported": False}, "cimd_not_advertised"),
            ({"token_endpoint": "https://wrong.example.invalid/token"}, "token_endpoint_wrong_origin"),
        ):
            with self.subTest(issue=issue):
                self.server.issuer = document({**ISSUER, **changes})
                prior = len(self.server.observed)
                self.assertEqual(self.run_probe()["issue"], issue)
                self.assertEqual(len(self.server.observed) - prior, 3)

    def test_dcr_and_provided_profile(self):
        for mode in ("dcr", "provided"):
            config = {**CONFIG, "registration_mode": mode}
            self.assertEqual(self.run_probe(config)["status"], "public_discovery_ready_not_connected")
        config = {**CONFIG, "registration_mode": "dcr"}
        self.server.issuer = document({**ISSUER, "registration_endpoint": "https://wrong.example.invalid/register"})
        self.assertEqual(self.run_probe(config)["issue"], "registration_wrong_origin")

    def test_malformed_oversized_duplicate_metadata(self):
        for payload, issue in (
            (b'{"resource":"x","resource":"y"}', "duplicate_json_field"),
            (b"x" * (check.CAP + 1), "metadata_too_large"),
            (b'{"resource":NaN}', "invalid_json_constant"),
        ):
            self.server.resource = 200, [("Content-Type", "application/json")], payload
            self.assertEqual(self.run_probe()["issue"], issue)

    def test_invalid_config_never_connects(self):
        for config in (
            {**CONFIG, "issuer": "http://issuer.example.invalid"},
            {**CONFIG, "resource_metadata_url": CONFIG["resource"] + "?token=fictional"},
            {**CONFIG, "resource": "https://wrong.example.invalid/mcp"},
            {**CONFIG, "fictional_only": False},
            {**CONFIG, "unexpected": "invalid"},
        ):
            self.assertEqual(self.run_probe(config)["network_requests"], 0)
        self.assertEqual(self.server.observed, [])

    def test_tls_untrusted_fails_before_http(self):
        for ctx, hostname in ((ssl.create_default_context(), "mcp.example.invalid"),
                              (self.client_ctx, "wrong.example.invalid")):
            with self.assertRaises(ssl.SSLError):
                check.request("https://" + hostname + "/mcp", "POST",
                              context=ctx,
                              connect=lambda _: socket.create_connection(
                                  ("127.0.0.1", self.server.server_port), timeout=2))
        self.assertEqual(self.server.observed, [])

    def test_public_dns_rejects_mixed_private(self):
        with patch.object(socket, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]):
            with self.assertRaisesRegex(check.Invalid, "non_public_dns_resolution"):
                check.public_addresses("mcp.example.invalid")

    def test_actual_cli_explicit_gate_and_redacted_errors(self):
        config = Path(self.temp.name) / "fixture.json"
        config.write_text(json.dumps(CONFIG), encoding="utf-8")
        command = [sys.executable, "-B", str(Path(check.__file__).resolve())]
        for args, code in [
            (["--config", str(config)], 2),
            (["--config", str(config), "--probe-approved-fictional-remote"], 1),
            (["--config", str(config), "--config", "DO_NOT_ECHO", "--probe-approved-fictional-remote"], 2),
            (["--unknown", "DO_NOT_ECHO"], 2),
        ]:
            run = subprocess.run(command + args, capture_output=True, text=True,
                                 encoding="utf-8", timeout=5)
            self.assertEqual(run.returncode, code)
            self.assertNotIn("DO_NOT_ECHO", run.stdout + run.stderr)
            if code == 1:
                self.assertEqual(json.loads(run.stdout)["network_requests"], 0)
        self.assertEqual(self.server.observed, [])

    @classmethod
    def tearDownClass(cls):
        print(f"diagnostic calls={cls.cases}; actual HTTPS request receipts={cls.requests}")


if __name__ == "__main__":
    unittest.main()
