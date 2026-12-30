"""Independent native SQL and actual TLS/SDK remote-pilot qualification.

All data, authorities and DNS names are invented. The only network traffic
is to fixture-owned listeners on 127.0.0.1. No existing DSN is accepted.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import anyio
import httpx2
import uvicorn
from app.evidence import remote_pilot_runtime as remote
from app.evidence.recipient_access import (
    RecipientContext,
    RecipientSQLRepository,
    bindings,
    transfers,
)
from app.evidence.sql_repository import chunks, grants, papers
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID
from fixtures import cert_name, create_ca, setup, write
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

# The previously reviewed managed harness provides private-cluster setup,
# actual synthetic authority HTTP wire, recipient fixture and DB preflight.
from run import Authority, authority_server, exact_binaries, init_managed_db, u1
from sqlalchemy import create_engine, delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError

RESOURCE = "https://mcp.example.invalid/mcp"
HOST = "mcp.example.invalid"
ISSUER_HOST = "issuer.example.invalid"
ISSUER = "https://issuer.example.invalid/academic"
ENDPOINT = "https://issuer.example.invalid/issuer/introspect"
DB = "mcp_managed_pilot_remote_fixture"
ROLE = "mcp_managed_reader_remote_fixture"
READER = {"subject": "alice", "client_id": "client-a", "principal": "reader-a"}
HDR = {
    "Host": HOST,
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issuer_certificate(root):
    """New independent test CA and certificate explicitly valid for canonical DNS."""
    key, ca = create_ca("Fictional remote issuer CA")
    leaf = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(cert_name(ISSUER_HOST))
        .issuer_name(ca.subject)
        .public_key(leaf.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(minutes=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(ISSUER_HOST)]), critical=False
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    ca_path, certificate, private = (
        root / n
        for n in ("remote-ca.pem", "remote-authority.pem", "remote-authority-key.pem")
    )
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(
        leaf.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    for path in (ca_path, certificate, private):
        path.chmod(0o600)
    return ca_path, certificate, private


def trust(path):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=str(path))
    return ctx


@contextmanager
def local_listener(config_path, doc):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(16)
        port = sock.getsockname()[1]
        write(config_path, dict(doc, listen_port=port))
        app, settings = remote.build_remote_candidate(config_path, enabled=True)
        config = remote.server_config(app, settings)
        assert config.host == "127.0.0.1" and not config.proxy_headers
        server = uvicorn.Server(config)
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            deadline = time.monotonic() + 8
            while (
                not server.started and thread.is_alive() and time.monotonic() < deadline
            ):
                time.sleep(0.02)
            assert server.started, "Remote pilot loopback startup failed"
            yield f"https://127.0.0.1:{port}/mcp"
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive(), "Remote pilot loopback did not stop"


class CanonicalAuthority(Authority):
    async def introspect(self, request):
        assert request.headers.get("host") == ISSUER_HOST
        return await super().introspect(request)


class Exercise:
    def __init__(
        self, port, trust_context, authority, owner, items, binding_rows, root
    ):
        self.url, self.trust, self.authority = port, trust_context, authority
        self.owner, self.items, self.rows, self.root = owner, items, binding_rows, root
        self.checks = []
        self.sdk_calls = self.raw_calls = self.receipt_calls = 0
        self.allowed_ids = {items[key].id for key in ("alpha", "fallback")}
        self.auth = authority.add("alice", "client-a")

    def check(self, name, passed):
        assert passed, name
        self.checks.append(name)

    def http(self, token=None, extra=None, *, cert=None):
        return httpx2.AsyncClient(
            verify=cert or self.trust,
            trust_env=False,
            follow_redirects=False,
            timeout=8,
            headers={
                "Host": HOST,
                **({"Authorization": "Bearer " + token} if token else {}),
                **(extra or {}),
            },
        )

    async def denied(self, token, label, status=401, extra=None, path=None):
        async with self.http(token, extra) as http:
            r = await http.post(
                path or self.url,
                json=BODY,
                headers={"Accept": HDR["Accept"], "Content-Type": HDR["Content-Type"]},
            )
            self.raw_calls += 1
            self.check(label, r.status_code == status and "location" not in r.headers)
            if status == 401:
                self.check(
                    label + "-canonical-challenge",
                    f"https://{HOST}/.well-known/oauth-protected-resource/mcp"
                    in r.headers.get("www-authenticate", ""),
                )

    async def tools(self, client, name, args, *, denied=False):
        self.sdk_calls += 1
        r = await client.call_tool(name, args)
        assert r.is_error is denied, (name, "unexpected tool result")
        return r.structured_content

    async def query(self, client, http, key, expected):
        item = self.items[key]
        found = await self.tools(client, "search", {"query": item.doi})
        self.check(
            "search-" + key + "-" + str(expected),
            bool(found["results"]) is expected
            and {row["id"] for row in found["results"]} <= self.allowed_ids
            and (not expected or found["results"][0]["id"] == item.id),
        )
        f = await self.tools(client, "fetch", {"id": item.id}, denied=not expected)
        if expected:
            self.check(
                "exact-" + key,
                f["id"] == item.id
                and f["text"] == item.text
                and f["metadata"]["edition"] == item.edition
                and f["metadata"]["locator"] == item.locator
                and f["metadata"]["pdf_page"] == item.page
                and f["metadata"]["receipt_url"] == RESOURCE + "/receipts/" + item.id,
            )
        page = await http.get(self.url + "/receipts/" + item.id)
        self.receipt_calls += 1
        self.check(
            "receipt-" + key + "-" + str(expected),
            page.status_code == (200 if expected else 404)
            and (item.text in page.text) is expected
            and (not expected or sha(item.text) in page.text),
        )
        return page

    async def run(self):
        origin = self.url.removesuffix("/mcp")
        async with self.http() as anon:
            metadata = await anon.get(
                origin + "/.well-known/oauth-protected-resource/mcp"
            )
            self.raw_calls += 1
            self.check(
                "canonical-protected-resource-discovery",
                metadata.status_code == 200
                and metadata.json()["resource"] == RESOURCE
                and metadata.json()["authorization_servers"] == [ISSUER]
                and metadata.json()["scopes_supported"] == ["evidence:read"],
            )
            page = await anon.get(self.url + "/receipts/" + self.items["alpha"].id)
            self.receipt_calls += 1
            self.check("anonymous-receipt-401", page.status_code == 401)
        await self.denied(None, "anonymous-tool-401")
        before = self.authority.calls
        await self.denied(
            self.auth,
            "wrong-host-refused",
            400,
            {"Host": "other.example.invalid", "X-Forwarded-Host": HOST},
        )
        await self.denied(
            self.auth,
            "wrong-origin-refused",
            400,
            {"Origin": "https://other.example.invalid"},
        )
        await self.denied(
            self.auth, "health-route-hidden", 404, path=origin + "/healthz"
        )
        self.check(
            "transport-denial-before-introspection", self.authority.calls == before
        )

        for label, subject, client_id, changes in (
            (
                "wrong-issuer",
                "alice",
                "client-a",
                {"iss": "https://other.example.invalid/issuer"},
            ),
            ("wrong-audience", "alice", "client-a", {"aud": self.url}),
            ("wrong-client", "alice", "client-b", {}),
            ("wrong-subject", "bob", "client-a", {}),
            ("wrong-scope", "alice", "client-a", {"scope": "unrelated:read"}),
            ("expired", "alice", "client-a", {"exp": int(time.time()) - 10}),
            ("inactive", "alice", "client-a", {"active": False}),
        ):
            await self.denied(self.authority.add(subject, client_id, **changes), label)

        async with (
            self.http(self.auth) as http,
            Client(
                streamable_http_client(self.url, http_client=http),
                mode="auto",
                cache=None,
                read_timeout_seconds=12,
            ) as client,
        ):
            self.check("official-sdk-protocol", client.protocol_version == "2026-07-28")
            self.check(
                "only-search-fetch-tools",
                {x.name for x in (await client.list_tools()).tools}
                == {"search", "fetch"},
            )
            broad = await self.tools(client, "search", {"query": "amber"})
            self.check(
                "exactly-two-before-ranking",
                {r["id"] for r in broad["results"]} == self.allowed_ids,
            )
            for key in ("alpha", "fallback"):
                await self.query(client, http, key, True)
            third = await self.query(client, http, "private", False)
            unknown = "ev1_" + "0" * 64
            await self.tools(client, "fetch", {"id": unknown}, denied=True)
            page = await http.get(self.url + "/receipts/" + unknown)
            self.receipt_calls += 1
            self.check(
                "third-and-unknown-receipts-indistinguishable",
                third.status_code == page.status_code == 404
                and third.content == page.content,
            )
            await self.query(client, http, "beta", False)
            # Changed text without a reviewed version/transfer must immediately
            # invalidate the old ID and HTML receipt, even on the same client.
            with self.owner.begin() as conn:
                conn.execute(
                    update(chunks)
                    .where(chunks.c.chunk_id == "alpha")
                    .values(chunk_text=self.items["alpha"].text + " Changed fixture.")
                )
            # A change outside the approved slice does not change the approved
            # passage: exact old text remains authorized and tail is never returned.
            await self.query(client, http, "alpha", True)
            self.check("unapproved-appended-tail-not-exposed", True)
            with self.owner.begin() as conn:
                conn.execute(
                    update(chunks)
                    .where(chunks.c.chunk_id == "alpha")
                    .values(chunk_text="Cedar" + self.items["alpha"].text[5:])
                )
            await self.query(client, http, "alpha", False)
            await self.query(client, http, "fallback", True)
            self.check("same-session-approved-span-content-mismatch-denied", True)
            # Restore exact invented initial bytes for the distinct revoke test.
            with self.owner.begin() as conn:
                conn.execute(
                    update(chunks)
                    .where(chunks.c.chunk_id == "alpha")
                    .values(chunk_text=self.items["alpha"].text)
                )
            await self.query(client, http, "alpha", True)
            with self.owner.begin() as conn:
                conn.execute(
                    update(papers)
                    .where(papers.c.document_id == "alpha")
                    .values(content_hash=sha("new-fictional-edition-alpha"))
                )
            await self.query(client, http, "alpha", False)
            await self.query(client, http, "fallback", True)
            self.check("same-session-document-version-mismatch-denied", True)
            with self.owner.begin() as conn:
                conn.execute(
                    update(papers)
                    .where(papers.c.document_id == "alpha")
                    .values(content_hash=sha("fixture-document-alpha"))
                )
            await self.query(client, http, "alpha", True)
            with self.owner.begin() as conn:
                conn.execute(
                    delete(grants).where(
                        grants.c.principal == "reader-a",
                        grants.c.item_id == self.items["alpha"].id,
                    )
                )
            await self.query(client, http, "alpha", False)
            await self.query(client, http, "fallback", True)
            self.check("same-session-personal-withdrawal-preserves-other", True)
            with self.owner.begin() as conn:
                conn.execute(
                    update(bindings)
                    .where(bindings.c.binding_id == self.rows["a"]["binding_id"])
                    .values(active=False)
                )
            await self.query(client, http, "fallback", False)
            self.check("same-session-recipient-binding-withdrawal", True)
            # A separate test fixture stage explicitly restores the binding, not
            # a product grant or automatic restoration of any revoked item.
            with self.owner.begin() as conn:
                conn.execute(
                    update(bindings)
                    .where(bindings.c.binding_id == self.rows["a"]["binding_id"])
                    .values(active=True)
                )
            await self.query(client, http, "fallback", True)
            await self.query(client, http, "alpha", False)
            self.check("binding-restore-does-not-restore-personal-revoke", True)
            with self.owner.begin() as conn:
                conn.execute(
                    update(transfers)
                    .where(
                        transfers.c.binding_id == self.rows["a"]["binding_id"],
                        transfers.c.item_id == self.items["fallback"].id,
                    )
                    .values(active=False)
                )
            await self.query(client, http, "fallback", False)
            await self.query(client, http, "private", False)
            self.check("same-session-transfer-withdrawal-and-third-still-hidden", True)
        write(self.root / "readers.json", {"bindings": []})
        await self.denied(self.auth, "current-reader-map-withdrawn")
        write(self.root / "readers.json", {"bindings": [READER]})
        self.authority.deactivate(self.auth)
        await self.denied(self.auth, "current-authority-token-withdrawn")
        self.authority.deactivate(self.auth, inactive=False)
        (self.root / "readers.json").write_text("not-json", encoding="utf-8")
        await self.denied(self.auth, "reader-map-malformed")
        write(self.root / "readers.json", {"bindings": [READER]})
        return {
            "checks": self.checks,
            "sdk_tool_calls": self.sdk_calls,
            "raw_controls": self.raw_calls,
            "html_receipt_calls": self.receipt_calls,
        }


def run(pg_bin, scratch):
    assert version("mcp") == "2.4.1"
    with tempfile.TemporaryDirectory(dir=scratch, prefix="remote-native-") as temp:
        folder = Path(temp)
        root = folder / "config"
        config_path, doc, _, _ = setup(root)
        ca, cert, key = issuer_certificate(root)
        client_trust = trust(root / "issuer-ca.pem")
        doc.update(
            profile=remote.PROFILE,
            resource=RESOURCE,
            issuer=ISSUER,
            introspection_endpoint=ENDPOINT,
            clients=["client-a"],
            db_name=DB,
            db_role=ROLE,
            issuer_ca=ca.name,
            listen_port=28769,
            approved_item_ids=["ev1_" + "a" * 64, "ev1_" + "b" * 64],
        )
        write(root / "readers.json", {"bindings": [READER]})
        secret = secrets.token_hex(32)
        authority = CanonicalAuthority(doc, secret)
        with u1.pg.private_cluster(pg_bin, folder) as admin:
            with patch("run.DB", DB), patch("run.ROLE", ROLE):
                owner, dsn, items, binding_rows = init_managed_db(admin, doc)
            try:
                doc["approved_item_ids"] = [items[x].id for x in ("alpha", "fallback")]
                write(config_path, doc)
                # Validate the actual public CLI's explicit switch without any
                # database or issuer secret in its environment.
                cmd = [
                    sys.executable,
                    "-B",
                    "-m",
                    "app.evidence.remote_pilot_runtime",
                    "--config",
                    str(config_path),
                    "--validate-config-only",
                ]
                isolated = {
                    "PATH": os.defpath,
                    "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "backend"),
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
                refuse = subprocess.run(
                    cmd,
                    env=isolated,
                    cwd=root,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                assert refuse.returncode == 1 and "unavailable" in refuse.stderr
                validated = subprocess.run(
                    cmd + ["--enable-remote-pilot"],
                    env=isolated,
                    cwd=root,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                assert validated.returncode == 0 and json.loads(validated.stdout) == {
                    "status": "remote_pilot_configuration_reviewed_not_started"
                }
                reader = create_engine(dsn, hide_parameters=True, echo=False)
                try:
                    with reader.connect() as conn:
                        assert conn.scalar(text("SELECT current_user")) == ROLE
                        assert conn.scalar(text("SHOW transaction_read_only")) == "on"
                        assert not conn.scalar(
                            text(
                                "SELECT has_table_privilege(current_user,'papers','UPDATE')"
                            )
                        )
                        try:
                            conn.exec_driver_sql(
                                "UPDATE papers SET title=title WHERE false"
                            )
                        except DBAPIError:
                            pass
                        else:
                            raise AssertionError("Reader accepted write statement")
                finally:
                    reader.dispose()
                # The third item has a valid personal grant and identical
                # recipient/client scope. Prove the allowlist adds real filtering.
                with owner.begin() as conn:
                    row = dict(
                        conn.execute(
                            select(transfers).where(
                                transfers.c.binding_id
                                == binding_rows["a"]["binding_id"],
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
                        document_hash=sha("fixture-document-private"),
                        excerpt_sha256=sha(item.text),
                        authority_sha256=sha("third-test-review"),
                    )
                    conn.execute(insert(transfers), row)
                context = RecipientContext(ISSUER, RESOURCE, "client-a", "reader-a")
                all_ids = {r.id for r in RecipientSQLRepository(owner).visible(context)}
                assert all_ids == {
                    items[x].id for x in ("alpha", "fallback", "private")
                }

                real_connect = anyio.connect_tcp
                mapped = []
                with socket.socket() as asock:
                    asock.bind(("127.0.0.1", 0))
                    asock.listen(16)
                    authority_port = asock.getsockname()[1]

                    async def local_connect(remote_host, remote_port, **kwargs):
                        if remote_host == ISSUER_HOST and remote_port == 443:
                            mapped.append(1)
                            return await real_connect(
                                "127.0.0.1", authority_port, **kwargs
                            )
                        if remote_host == "127.0.0.1":
                            return await real_connect(
                                remote_host, remote_port, **kwargs
                            )
                        raise AssertionError("Non-fixture transport refused")

                    with patch.dict(
                        os.environ,
                        {remote.DATABASE_ENV: dsn, remote.SECRET_ENV: secret},
                        clear=True,
                    ):
                        with owner.begin() as conn:
                            conn.exec_driver_sql("GRANT UPDATE ON papers TO " + ROLE)
                        try:
                            remote.build_remote_candidate(config_path, enabled=True)
                        except RuntimeError:
                            pass
                        else:
                            raise AssertionError("Writable reader accepted")
                        finally:
                            with owner.begin() as conn:
                                conn.exec_driver_sql(
                                    "REVOKE UPDATE ON papers FROM " + ROLE
                                )
                        with (
                            patch.object(anyio, "connect_tcp", local_connect),
                            authority_server(authority, asock, cert, key),
                        ):
                            before = authority.calls
                            with local_listener(
                                config_path, dict(doc, issuer_ca="wrong-ca.pem")
                            ) as wrong_url:
                                token = authority.add("alice", "client-a")

                                async def wrong():
                                    async with httpx2.AsyncClient(
                                        verify=client_trust, trust_env=False, timeout=8
                                    ) as http:
                                        r = await http.post(
                                            wrong_url,
                                            json=BODY,
                                            headers={
                                                **HDR,
                                                "Authorization": "Bearer " + token,
                                            },
                                        )
                                        assert r.status_code == 401

                                asyncio.run(wrong())
                            assert authority.calls == before and len(mapped) > 0
                            with local_listener(config_path, doc) as url:
                                exercise = Exercise(
                                    url,
                                    client_trust,
                                    authority,
                                    owner,
                                    items,
                                    binding_rows,
                                    root,
                                )
                                result = asyncio.run(exercise.run())
                            assert (
                                authority.calls == authority.authenticated_calls
                                and authority.calls > 0
                            )
                with owner.connect() as conn:
                    pg_version = conn.scalar(text("SHOW server_version"))
                    vector_version = conn.scalar(
                        text(
                            "SELECT extversion FROM pg_extension WHERE extname='vector'"
                        )
                    )
                result.update(
                    {
                        "status": "passed",
                        "fictional_only": True,
                        "sdk_version": version("mcp"),
                        "postgres_version": pg_version,
                        "pgvector_version": vector_version,
                        "legacy_scoped_visible": len(all_ids),
                        "remote_allowlist": 2,
                        "actual_tls_issuer_posts": authority.calls,
                        "authenticated_issuer_posts": authority.authenticated_calls,
                        "canonical_issuer_socket_mappings": len(mapped),
                        "wrong_pinned_ca_denied_without_issuer_post": True,
                        "writable_reader_start_refused": True,
                        "reader_actual_write_statement_refused": True,
                        "cli_validate_config_success_no_credentials": True,
                        "cli_without_enable_refused": True,
                        "cli_config_calls": 2,
                        "remote_tls_listeners_stopped": 2,
                        "authority_stopped": True,
                        "external_service_calls": 0,
                        "model_calls": 0,
                        "public_listeners": 0,
                        "real_issuer": False,
                        "historical_native_harness_recovered": False,
                    }
                )
            finally:
                owner.dispose()
        result["cluster_stopped"] = True
    result["private_fixture_directory_removed"] = not folder.exists()
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("pg-bin", "scratch", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    pg_bin = exact_binaries(args.pg_bin)
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir())
    assert args.out.parent.is_dir() and not args.out.exists()
    result = run(pg_bin, scratch)
    assert not any(scratch.iterdir()) and result["private_fixture_directory_removed"]
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")
    print("Independent remote pilot native SQL and canonical TLS qualification passed")


if __name__ == "__main__":
    main()
