"""Test-only two-socket HTTPS proxy fixture with real TLS certificate verification.

Never accepts an external URL or key. No live service, actual corpus, or installed
proxy configuration is modified. Not a production proxy implementation.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from pathlib import Path

import httpx2
import jwt
import uvicorn
from app.evidence.protected import (
    READ_SCOPE,
    ResourcePolicy,
    VerifiedAccessTokens,
    protected_app,
)
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent
MAX_BODY = 32768
MAX_RESULT = 1_048_576
MCP = "/mcp"
PRM = "/.well-known/oauth-protected-resource/mcp"
PROXY_HEADER = b"x-fixture-private-proxy"
FORWARD = {
    "authorization",
    "accept",
    "content-type",
    "mcp-protocol-version",
    "mcp-session-id",
    "mcp-method",
    "mcp-name",
    "last-event-id",
}
RETURN = {
    "content-type",
    "www-authenticate",
    "mcp-protocol-version",
    "mcp-session-id",
    "cache-control",
    "allow",
}


def tls_assets(folder: Path):
    """A short-lived private CA and loopback IP leaf, stored only in the temp dir."""
    now = datetime.now(UTC)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "Disposable MCP test CA")]
    )
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=2))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca_name)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=2))
        .not_valid_after(now + timedelta(minutes=20))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    capath, certpath, keypath = (
        folder / "ca.pem",
        folder / "leaf.pem",
        folder / "leaf-key.pem",
    )
    capath.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    certpath.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    with keypath.open("xb") as out:
        keypath.chmod(0o600)
        out.write(
            server_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    return capath, certpath, keypath


@contextmanager
def serving(app, sock, **tls):
    srv = uvicorn.Server(
        uvicorn.Config(
            app, log_level="error", access_log=False, proxy_headers=False, **tls
        )
    )
    worker = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
    worker.start()
    try:
        for _ in range(200):
            if srv.started:
                break
            time.sleep(0.025)
        if not srv.started:
            raise RuntimeError("Private fixture did not start")
        yield
    finally:
        srv.should_exit = True
        worker.join(8)
        if worker.is_alive():
            raise RuntimeError("Private fixture did not stop")


def trusted_backend(app, authority, public_origin, marker, trace):
    """Only the fixture proxy may supply the canonical trusted external identity.

    No general-purpose forwarded-header middleware. Remove the internal marker
    and assert that the proxy withheld any caller forwarding metadata.
    """

    async def wrapped(scope, receive, send):
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        h = scope["headers"]
        values = [v for k, v in h if k == PROXY_HEADER]
        hosts = [v for k, v in h if k == b"host"]
        origins = [v for k, v in h if k == b"origin"]
        if (
            not scope.get("client")
            or scope["client"][0] != "127.0.0.1"
            or len(values) != 1
            or not hmac.compare_digest(values[0], marker)
            or hosts != [authority.encode()]
            or origins not in ([], [public_origin.encode()])
        ):
            await PlainTextResponse("Unavailable", status_code=403)(
                scope, receive, send
            )
            return
        if any(k.startswith(b"x-forwarded-") or k == b"forwarded" for k, _ in h):
            await PlainTextResponse("Unavailable", status_code=403)(
                scope, receive, send
            )
            return
        trace["backend_verified_proxy_requests"] += 1
        clean = dict(scope)
        clean["scheme"] = "https"
        clean["server"] = ("127.0.0.1", int(authority.rsplit(":", 1)[1]))
        clean["headers"] = [(k, v) for k, v in h if k != PROXY_HEADER]
        await app(clean, receive, send)

    return wrapped


def frontend_proxy(authority, origin, backend, marker, trace):
    """Deliberately tiny fixture-only reverse proxy (bounded JSON/metadata)."""

    async def forward(request):
        if (
            request.scope["scheme"] != "https"
            or request.headers.get("host") != authority
            or request.headers.get("origin") not in (None, origin)
            or request.url.query
            or request.url.path not in {MCP, PRM}
        ):
            return PlainTextResponse("Unavailable", status_code=403)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_BODY:
                return PlainTextResponse("Unavailable", status_code=413)
            body.extend(part)
        headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARD}
        headers["Host"] = authority
        if request.headers.get("origin") is not None:
            headers["Origin"] = origin
        headers[PROXY_HEADER.decode()] = marker.decode()
        # The backend address and path are constants chosen by this fixture.
        # No redirects, no client-provided upstream selection, no request logs.
        async with httpx2.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=5
        ) as c:
            try:
                async with c.stream(
                    request.method,
                    backend + request.url.path,
                    headers=headers,
                    content=bytes(body),
                ) as result:
                    if 300 <= result.status_code < 400:
                        return PlainTextResponse("Unavailable", status_code=502)
                    data = bytearray()
                    async for part in result.aiter_bytes():
                        if len(data) + len(part) > MAX_RESULT:
                            return PlainTextResponse("Unavailable", status_code=502)
                        data.extend(part)
                    trace["frontend_forwarded_requests"] += 1
                    return Response(
                        bytes(data),
                        status_code=result.status_code,
                        headers={
                            k: v
                            for k, v in result.headers.items()
                            if k.lower() in RETURN
                        },
                    )
            except httpx2.HTTPError:
                return PlainTextResponse("Unavailable", status_code=502)

    return Starlette(
        routes=[
            Route(MCP, forward, methods=["GET", "POST", "DELETE"]),
            Route(PRM, forward, methods=["GET"]),
        ]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    # This fixture must rely on F2's verified official installed dependency only.
    package = (
        ROOT.parent
        / "mcp_host_compat/node_modules/@modelcontextprotocol/client/package.json"
    )
    sdk = json.loads(package.read_text(encoding="utf-8"))["version"]
    assert sdk == "2.6.0"
    trace = {"backend_verified_proxy_requests": 0, "frontend_forwarded_requests": 0}
    with (
        tempfile.TemporaryDirectory(prefix="mcp-https-fixture-") as tmp,
        socket.socket() as front,
        socket.socket() as back,
    ):
        capath, certpath, keypath = tls_assets(Path(tmp))
        front.bind(("127.0.0.1", 0))
        back.bind(("127.0.0.1", 0))
        authority = f"127.0.0.1:{front.getsockname()[1]}"
        origin = "https://" + authority
        resource = origin + MCP
        backend = f"http://127.0.0.1:{back.getsockname()[1]}"
        marker = secrets.token_urlsafe(32).encode()
        evidence = Evidence(
            "fictional",
            "fixture-v1",
            "p4",
            "Synthetic TLS fixture",
            "The imaginary book indexes data with amber tabs.",
            "https://example.invalid/sample#page=4",
            4,
            "10.5555/fixture",
            None,
            "Invented test content",
            "https://example.invalid/test-license",
        )
        repo = MemoryRepository(
            (Release(evidence, frozenset({"fixture-reader"}), True),)
        )
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        issuer = "https://issuer.example.invalid"
        policy = ResourcePolicy(
            issuer, resource, {"fixture": signer.public_key()}, frozenset({"test-sdk"})
        )
        verifier = VerifiedAccessTokens(
            policy,
            lambda iss, sub: (
                "fixture-reader" if iss == issuer and sub == "fixture-person" else None
            ),
            lambda sub, client, jti: (
                (sub, client, jti) == ("fixture-person", "test-sdk", "fixture-id")
            ),
        )
        protected = protected_app(EvidenceService(repo), verifier)
        auth_backend = trusted_backend(protected, authority, origin, marker, trace)
        proxied = frontend_proxy(authority, origin, backend, marker, trace)
        with (
            serving(auth_backend, back),
            serving(
                proxied, front, ssl_certfile=str(certpath), ssl_keyfile=str(keypath)
            ),
        ):
            # A normal certificate verification failure with the unrelated system
            # trust store proves we didn't disable certificate checks.
            with httpx2.Client(trust_env=False, timeout=5) as system:
                try:
                    system.get(origin + PRM)
                except httpx2.ConnectError as exc:
                    assert "CERTIFICATE_VERIFY_FAILED" in str(exc).upper()
                    trace["system_ca_rejects_ephemeral_leaf"] = True
                else:
                    raise AssertionError("Untrusted test CA was accepted unexpectedly")
            verified = ssl.create_default_context(cafile=str(capath))
            assert verified.check_hostname and verified.verify_mode == ssl.CERT_REQUIRED
            with httpx2.Client(
                verify=verified, trust_env=False, follow_redirects=False, timeout=5
            ) as http:
                # Ordinary forwarding metadata is deliberately not trusted or
                # propagated. The backend wrapper rejects any such forwarded fields.
                result = http.get(
                    origin + PRM,
                    headers={
                        "Origin": origin,
                        "X-Forwarded-Proto": "https",
                        "X-Forwarded-Host": authority,
                        "X-Forwarded-For": "127.0.0.1",
                    },
                )
                assert result.status_code == 200
                tls_stream = result.extensions["network_stream"].get_extra_info(
                    "ssl_object"
                )
                assert tls_stream is not None
                trace["tls_negotiated_version"] = tls_stream.version()
                assert trace["tls_negotiated_version"] in {"TLSv1.2", "TLSv1.3"}
                trace["ordinary_forwarding_headers_discarded"] = True
                meta = result.json()
                assert meta["resource"] == resource and meta[
                    "authorization_servers"
                ] == [issuer]
                assert READ_SCOPE in meta["scopes_supported"]
                unauth = http.post(
                    resource,
                    headers={
                        "Origin": origin,
                        "accept": "application/json, text/event-stream",
                    },
                    json={"jsonrpc": "2.0", "id": 91, "method": "tools/list"},
                )
                assert unauth.status_code == 401 and "location" not in unauth.headers
                challenge = unauth.headers["www-authenticate"]
                assert origin + PRM in challenge and "bearer" in challenge.lower()
                trace.update(
                    {
                        "tls_peer_hostname_valid": True,
                        "metadata_resource_https_exact": True,
                        "metadata_scope_exact": True,
                        "anonymous_http": 401,
                        "challenge_points_https_metadata": True,
                        "no_browser_redirect": True,
                    }
                )
            with httpx2.Client(trust_env=False, timeout=5) as direct:
                # Ordinary direct connection has no proxy identity and is refused.
                assert direct.get(backend + PRM).status_code == 403
                trace["direct_backend_without_proxy_identity"] = 403
            now = int(time.time())
            bearer = jwt.encode(
                {
                    "iss": issuer,
                    "aud": resource,
                    "sub": "fixture-person",
                    "client_id": "test-sdk",
                    "scope": READ_SCOPE,
                    "jti": "fixture-id",
                    "iat": now,
                    "exp": now + 90,
                },
                signer,
                algorithm="RS256",
                headers={"kid": "fixture", "typ": "at+jwt"},
            )
            wrong_aud = jwt.encode(
                {
                    "iss": issuer,
                    "aud": backend + MCP,
                    "sub": "fixture-person",
                    "client_id": "test-sdk",
                    "scope": READ_SCOPE,
                    "jti": "fixture-id",
                    "iat": now,
                    "exp": now + 90,
                },
                signer,
                algorithm="RS256",
                headers={"kid": "fixture", "typ": "at+jwt"},
            )
            # Basic config compatibility: a token issued for the internal origin
            # (rather than the canonical resource) is not a valid credential.
            with httpx2.Client(verify=verified, trust_env=False, timeout=5) as http:
                rejected = http.post(
                    resource,
                    headers={
                        "Origin": origin,
                        "accept": "application/json, text/event-stream",
                        "Authorization": "Bearer " + wrong_aud,
                    },
                    json={"jsonrpc": "2.0", "id": 92, "method": "tools/list"},
                )
                assert rejected.status_code == 401
                trace["wrong_internal_audience"] = 401
            child = subprocess.run(
                ["node", str(ROOT / "client.mjs")],
                input=json.dumps(
                    {
                        "resource": resource,
                        "bearer": bearer,
                        "listing": evidence.listing(),
                        "document": evidence.document(),
                        "sdk": sdk,
                    }
                ),
                text=True,
                capture_output=True,
                check=False,
                timeout=45,
                env={
                    "PATH": os.environ.get("PATH", os.defpath),
                    "LANG": "C.UTF-8",
                    "NODE_EXTRA_CA_CERTS": str(capath),
                },
            )
            assert bearer not in child.stdout and bearer not in child.stderr
            if child.returncode:
                raise RuntimeError("Private SDK fixture failed: " + child.stderr[:1200])
            trace["official_sdk"] = json.loads(child.stdout)
            assert (
                trace["official_sdk"]["excerptSha256"]
                == hashlib.sha256(evidence.text.encode()).hexdigest()
            )
            trace.update(
                python_mcp=version("mcp"),
                uvicorn=version("uvicorn"),
                httpx2=version("httpx2"),
                starlette=version("starlette"),
                proxy_test_only=True,
                backend_http_loopback=True,
                frontend_tls_loopback=True,
                external_host_calls=0,
                generative_calls=0,
                temporary_tls_private_key_file=True,
                client_forwarding_headers_not_used=True,
            )
            assert (
                trace["backend_verified_proxy_requests"]
                == trace["frontend_forwarded_requests"]
            )
    trace["temporary_listeners_stopped"] = True
    trace["temporary_ca_and_leaf_deleted"] = True
    trace["secrets_retained_after_cleanup"] = False
    out = json.dumps(trace, indent=2) + "\n"
    if args.receipt:
        args.receipt.write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
