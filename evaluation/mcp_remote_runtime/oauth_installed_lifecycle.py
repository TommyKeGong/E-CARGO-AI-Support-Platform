"""Connect the installed remote pilot to an actual synthetic OAuth SDK authority.

Reuses prior F3 provider and M18 installed console launcher. Independent
client process uses official SDK OAuth and actual loopback HTTPS. All private
fixture files and credentials are temporary, never in aggregate receipts.
"""

from __future__ import annotations

import argparse
import base64
import hmac
import importlib.util
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import httpx2
import installed_requalification as installed
import jwt
import native_requalification as native
import run as managed
import uvicorn
from app.evidence.recipient_access import (
    RecipientContext,
    RecipientSQLRepository,
    transfers,
)
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID
from fixtures import RESOURCE_CLIENT, cert_name, create_ca, setup, write
from mcp.client.oauth import issuer_hash
from mcp.server.auth.routes import build_metadata, create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from pydantic import AnyHttpUrl
from sqlalchemy import insert, select
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "f3_reused", ROOT / "evaluation/mcp_oauth_flow/run.py"
)
f3 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(f3)
RESOURCE = native.RESOURCE
ISSUER = native.ISSUER
ENDPOINT = native.ENDPOINT
SCOPE = f3.READ_SCOPE


class OAuthIssuer(f3.Issuer):
    """Prior SDK provider and protocol routes; add test-only RFC7662 response."""

    def __init__(self, callback, secret):
        super().__init__(ISSUER, RESOURCE, callback)
        self.basic = (
            "Basic "
            + base64.b64encode((RESOURCE_CLIENT + ":" + secret).encode()).decode()
        )
        self.secret_values.extend((secret, self.basic))
        self.introspection_posts = 0
        self.bad_claims = {}
        self.resource_refusals = 0

    async def authorize(self, client, params):
        # Prior F3 expects a trailing slash. Canonical path issuer has none.
        self.secret_values.extend(x for x in (params.state, params.code_challenge) if x)
        sent = await super().authorize(client, params)
        assert sent.startswith(self.issuer + "consent/")
        return self.issuer + "/consent/" + sent.removeprefix(self.issuer + "consent/")

    async def consent(self, request):
        r = await super().consent(request)
        if r.status_code == 303:
            target = urlsplit(r.headers["location"])
            params = {k: v[0] for k, v in parse_qs(target.query).items()}
            # RFC9207 metadata was explicitly advertised: even error callback
            # carries issuer, allowing official SDK to classify access_denied.
            if "iss" not in params:
                params["iss"] = ISSUER
                r.headers["location"] = urlunsplit(
                    target._replace(query=urlencode(params))
                )
        return r

    async def introspect(self, request):
        assert request.headers.get("host") == native.ISSUER_HOST
        if not hmac.compare_digest(
            request.headers.get("authorization", ""), self.basic
        ):
            return JSONResponse({"error": "invalid_client"}, status_code=401)
        body = await request.body()
        if len(body) > 8192:
            return JSONResponse({"active": False})
        values = parse_qs(body.decode("ascii"), strict_parsing=True)
        if (
            set(values) != {"token", "token_type_hint"}
            or values["token_type_hint"] != ["access_token"]
            or len(values["token"]) != 1
        ):
            return JSONResponse({"active": False})
        self.introspection_posts += 1
        token = values["token"][0]
        if token not in self.access:
            return JSONResponse({"active": False})
        try:
            claims = jwt.decode(
                token,
                self.signer.public_key(),
                algorithms=["RS256"],
                issuer=ISSUER,
                audience=RESOURCE,
                options={"strict_aud": True},
            )
        except jwt.PyJWTError:
            return JSONResponse({"active": False})
        if claims["jti"] not in self.active:
            return JSONResponse({"active": False})
        claims.update(
            active=True, token_type="Bearer", **self.bad_claims.get(token, {})
        )
        # Only return exact fixture claims, no credential logs or source text.
        return JSONResponse(claims, headers={"Cache-Control": "no-store"})

    def app(self):
        opts = ClientRegistrationOptions(enabled=False, valid_scopes=[SCOPE])
        rev = RevocationOptions(enabled=True)
        routes = create_auth_routes(
            self,
            AnyHttpUrl(ISSUER),
            client_registration_options=opts,
            revocation_options=rev,
        )
        meta = build_metadata(AnyHttpUrl(ISSUER), None, opts, rev)
        meta.authorization_response_iss_parameter_supported = True
        meta.introspection_endpoint = AnyHttpUrl(ENDPOINT)
        meta.introspection_endpoint_auth_methods_supported = ["client_secret_basic"]

        async def metadata(request):
            assert request.headers.get("host") == native.ISSUER_HOST
            return JSONResponse(meta.model_dump(mode="json", exclude_none=True))

        asgi = Starlette(
            routes=[
                Route(
                    "/.well-known/oauth-authorization-server/academic",
                    metadata,
                    methods=["GET"],
                ),
                Mount(
                    "/academic",
                    routes=[
                        *routes,
                        Route(
                            "/consent/{ticket}", self.consent, methods=["GET", "POST"]
                        ),
                    ],
                ),
                Route("/issuer/introspect", self.introspect, methods=["POST"]),
            ]
        )

        # SDK validates code, exact callback and S256, but this narrow fixture
        # additionally requires the canonical RFC8707 resource indicator on
        # every token exchange. Replay untouched request bytes to SDK handler.
        async def resource_guard(scope, receive, send):
            if (
                scope["type"] == "http"
                and scope.get("path") == "/academic/token"
                and scope.get("method") == "POST"
            ):
                data = bytearray()
                while True:
                    event = await receive()
                    if event["type"] != "http.request":
                        return
                    data.extend(event.get("body", b""))
                    if len(data) > 8192:
                        await JSONResponse(
                            {"error": "invalid_request"}, status_code=400
                        )(scope, receive, send)
                        return
                    if not event.get("more_body", False):
                        break
                values = parse_qs(data.decode("ascii", errors="strict"))
                self.secret_values.extend(values.get("code_verifier", []))
                if values.get("resource") != [RESOURCE]:
                    self.resource_refusals += 1
                    await JSONResponse({"error": "invalid_target"}, status_code=400)(
                        scope, receive, send
                    )
                    return
                once = False

                async def replay():
                    nonlocal once
                    if not once:
                        once = True
                        return {
                            "type": "http.request",
                            "body": bytes(data),
                            "more_body": False,
                        }
                    return await receive()

                await asgi(scope, replay, send)
            else:
                await asgi(scope, receive, send)

        return resource_guard


def resource_certificate(root):
    """Independent synthetic CA and resource DNS+loopback SAN for direct fixture TLS."""
    ca_key, ca = create_ca("Fictional resource CA")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(cert_name(native.HOST))
        .issuer_name(ca.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(minutes=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName(native.HOST),
                    x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    paths = [
        root / name
        for name in ("resource-dns-ca.pem", "resource-dns.pem", "resource-dns-key.pem")
    ]
    for p, b in zip(
        paths,
        (
            ca.public_bytes(serialization.Encoding.PEM),
            cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
        ),
        strict=True,
    ):
        p.write_bytes(b)
        p.chmod(0o600)
    return paths


@contextmanager
def authority_server(authority, sock, cert, key):
    server = uvicorn.Server(
        uvicorn.Config(
            authority.app(),
            host="127.0.0.1",
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            log_level="error",
            access_log=False,
            proxy_headers=False,
            log_config=None,
        )
    )
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.02)
        assert server.started
        yield
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


def safe_process_error(error, private_values):
    message = error
    for value in private_values:
        message = message.replace(value, "[fixture-token]")
    message = re.sub(r"https?://[^\s'\"]+\?[^\s'\"]+", "[fixture-url]", message)
    message = re.sub(r"[A-Za-z0-9_.-]{32,}", "[redacted]", message)
    return "\n".join(message.splitlines()[-14:])


def exercise(args):
    venv = args.venv.absolute()
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir()) and not args.out.exists()
    pg_bin = managed.exact_binaries(args.pg_bin)
    env = {
        "PATH": str(venv / "bin") + os.pathsep + os.defpath,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    capture = f3.CapturedLogs()
    logger = logging.getLogger()
    old_handlers, old_level = logger.handlers[:], logger.level
    logger.handlers = [capture]
    logger.setLevel(logging.WARNING)
    try:
        with tempfile.TemporaryDirectory(dir=scratch, prefix="remote-oauth-") as tmp:
            folder = Path(tmp)
            empty = folder / "empty"
            empty.mkdir()
            wrapper = folder / "fixture-dial.py"
            wrapper.write_text(installed.WRAPPER, encoding="utf-8")
            info = installed.verify(venv, empty, args.wheel.resolve(strict=True), env)
            root = folder / "config"
            config, doc, _, _ = setup(root)
            issuer_ca, issuer_cert, issuer_key = native.issuer_certificate(root)
            resource_ca, resource_cert, resource_key = resource_certificate(root)
            client_ca = root / "client-combined-ca.pem"
            client_ca.write_bytes(issuer_ca.read_bytes() + resource_ca.read_bytes())
            client_ca.chmod(0o600)
            trust = native.trust(client_ca)
            doc.update(
                profile=native.remote.PROFILE,
                resource=RESOURCE,
                issuer=ISSUER,
                introspection_endpoint=ENDPOINT,
                clients=["client-a"],
                db_name=native.DB,
                db_role=native.ROLE,
                issuer_ca=issuer_ca.name,
                server_certificate=resource_cert.name,
                server_private_key=resource_key.name,
                listen_port=28769,
                approved_item_ids=["ev1_" + "a" * 64, "ev1_" + "b" * 64],
            )
            write(root / "readers.json", {"bindings": [native.READER]})
            secret = secrets.token_hex(32)
            with socket.socket() as cb:
                cb.bind(("127.0.0.1", 0))
                callback = f"http://127.0.0.1:{cb.getsockname()[1]}/{issuer_hash(ISSUER)}/callback"
            with (
                patch.object(f3, "CLIENT", "client-a"),
                patch.object(f3, "SUBJECT", "alice"),
            ):
                authority = OAuthIssuer(callback, secret)
                with managed.u1.pg.private_cluster(pg_bin, folder) as admin:
                    with (
                        patch.object(managed, "DB", native.DB),
                        patch.object(managed, "ROLE", native.ROLE),
                    ):
                        owner, dsn, items, rows = managed.init_managed_db(admin, doc)
                    try:
                        doc["approved_item_ids"] = [
                            items[x].id for x in ("alpha", "fallback")
                        ]
                        write(config, doc)
                        with owner.begin() as conn:
                            row = dict(
                                conn.execute(
                                    select(transfers).where(
                                        transfers.c.binding_id
                                        == rows["a"]["binding_id"],
                                        transfers.c.item_id == items["alpha"].id,
                                    )
                                )
                                .mappings()
                                .one()
                            )
                            item = items["private"]
                            row.update(
                                item_id=item.id,
                                edition=item.edition,
                                locator=item.locator,
                                document_hash=native.sha("fixture-document-private"),
                                excerpt_sha256=native.sha(item.text),
                                authority_sha256=native.sha("third-oauth-review"),
                            )
                            conn.execute(insert(transfers), row)
                        ordinary = {
                            r.id
                            for r in RecipientSQLRepository(owner).visible(
                                RecipientContext(
                                    ISSUER, RESOURCE, "client-a", "reader-a"
                                )
                            )
                        }
                        assert ordinary == {
                            items[x].id for x in ("alpha", "fallback", "private")
                        }
                        # Independent valid-but-malformed introspection cases,
                        # deliberately not acquired by the user's OAuth flow.
                        bad = []
                        for label, override, scopes in (
                            (
                                "wrong-issuer",
                                {"iss": "https://other.example.invalid/issuer"},
                                [SCOPE],
                            ),
                            (
                                "wrong-audience",
                                {"aud": "https://other.example.invalid/mcp"},
                                [SCOPE],
                            ),
                            ("missing-read-scope", {}, []),
                        ):
                            token = authority.issue(scopes).access_token
                            authority.bad_claims[token] = override
                            bad.append((label, token))
                        launcher = installed.Installed(venv, empty, wrapper, trust, env)
                        service_env = {
                            **env,
                            native.remote.DATABASE_ENV: dsn,
                            native.remote.SECRET_ENV: secret,
                        }
                        with socket.socket() as sock:
                            sock.bind(("127.0.0.1", 0))
                            sock.listen(16)
                            issuer_port = sock.getsockname()[1]
                            with authority_server(
                                authority, sock, issuer_cert, issuer_key
                            ):
                                with launcher.launch(
                                    config, doc, issuer_port, service_env
                                ) as loopback:
                                    controls = {}
                                    with httpx2.Client(
                                        verify=trust, trust_env=False, timeout=8
                                    ) as http:
                                        for label, tok in bad:
                                            r = http.post(
                                                loopback,
                                                json=native.BODY,
                                                headers={
                                                    **native.HDR,
                                                    "Authorization": "Bearer " + tok,
                                                },
                                            )
                                            assert r.status_code == 401
                                            controls[label] = 401
                                    fixture = folder / "client-config.json"
                                    fixture.write_text(
                                        json.dumps(
                                            {
                                                "callback": callback,
                                                "resource_port": urlsplit(
                                                    loopback
                                                ).port,
                                                "issuer_port": issuer_port,
                                                "client_ca": str(client_ca),
                                                "items": [
                                                    {
                                                        "id": items[k].id,
                                                        "text": items[k].text,
                                                        "edition": items[k].edition,
                                                        "locator": items[k].locator,
                                                    }
                                                    for k in (
                                                        "alpha",
                                                        "fallback",
                                                        "private",
                                                    )
                                                ],
                                            }
                                        )
                                    )
                                    fixture.chmod(0o600)
                                    probe = (
                                        Path(__file__)
                                        .with_name("oauth_client_probe.py")
                                        .resolve()
                                    )
                                    child = subprocess.run(
                                        [
                                            str(venv / "bin/python"),
                                            "-I",
                                            "-B",
                                            str(probe),
                                            "--fixture",
                                            str(fixture),
                                        ],
                                        cwd=empty,
                                        env=env,
                                        capture_output=True,
                                        text=True,
                                        timeout=120,
                                    )
                                    if child.returncode:
                                        raise RuntimeError(
                                            "Independent SDK client failed:\n"
                                            + safe_process_error(
                                                child.stderr, authority.secret_values
                                            )
                                        )
                                    out = json.loads(child.stdout)
                                assert (
                                    authority.exchanges == 1
                                    and authority.renewals == 1
                                    and authority.revocations == 1
                                )
                                assert authority.denied == 1 and authority.approved == 3
                                assert authority.resource_refusals == 1
                        assert not any(
                            value in line
                            for value in authority.secret_values
                            for line in capture.lines
                        )
                        out.update(info)
                        out.update(
                            {
                                "status": "passed",
                                "actual_installed_runtime": True,
                                "fresh_cli_processes": launcher.starts,
                                "legacy_scoped_visible": len(ordinary),
                                "remote_allowlist": 2,
                                "server_actual_authorizations_approved": authority.approved,
                                "server_actual_denials": authority.denied,
                                "actual_code_exchanges": authority.exchanges,
                                "actual_refresh_exchanges": authority.renewals,
                                "actual_revocations": authority.revocations,
                                "wrong_token_resource_refusals": authority.resource_refusals,
                                "actual_rfc7662_posts": authority.introspection_posts,
                                "invalid_claim_raw_controls": controls,
                                "no_fixture_credentials_in_captured_logs": True,
                                "mock_issuer_stopped": True,
                                "installed_console_stopped": True,
                                "actual_real_host": False,
                                "model_calls": 0,
                                "public_listeners": 0,
                            }
                        )
                    finally:
                        owner.dispose()
                out["cluster_stopped"] = True
            assert not any(empty.iterdir())
            out["empty_execution_directory_unchanged"] = True
        out["private_fixture_removed"] = not folder.exists()
    finally:
        logger.handlers, logger.level = old_handlers, old_level
    assert not any(scratch.iterdir())
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(out, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("venv", "wheel", "pg-bin", "scratch", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    exercise(p.parse_args())
    print("Installed remote pilot end-to-end official OAuth client lifecycle passed")
