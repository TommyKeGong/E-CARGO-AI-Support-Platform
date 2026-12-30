"""Invented identities and passages only; no external endpoints or databases."""

from __future__ import annotations

import asyncio
import os
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx2
import uvicorn
from app.evidence import managed_runtime as local
from app.evidence import remote_pilot_runtime as remote
from app.evidence.issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from app.evidence.protected import protected_app
from app.evidence.recipient_access import RecipientContext, RecipientSQLRepository
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release
from fixtures import client_context, setup, write
from sqlalchemy.dialects.postgresql import dialect

RESOURCE = "https://mcp.example.invalid/mcp"
ISSUER = "https://issuer.example.invalid/academic"
ENDPOINT = "https://issuer.example.invalid/introspect"
HOST = "mcp.example.invalid"
IDS = ["ev1_" + x * 64 for x in ("a", "b")]


class Configuration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config, original, _, _ = setup(self.root)
        self.doc = dict(
            original,
            profile=remote.PROFILE,
            resource=RESOURCE,
            issuer=ISSUER,
            introspection_endpoint=ENDPOINT,
            clients=["client-a"],
            listen_port=28769,
            approved_item_ids=IDS,
            db_name="mcp_managed_pilot_remote_fixture",
            db_role="mcp_managed_reader_remote_fixture",
        )
        self.reader = {
            "subject": "alice",
            "client_id": "client-a",
            "principal": "reader-a",
        }
        write(self.root / "readers.json", {"bindings": [self.reader]})
        write(self.config, self.doc)

    def test_explicit_remote_and_local_profile_separation(self):
        with self.assertRaises(ValueError):
            remote.read_settings(self.config)
        with self.assertRaises(ValueError):
            local.read_settings(self.config, enabled=True)
        s = remote.read_settings(self.config, enabled=True)
        self.assertEqual(s.managed.resource, RESOURCE)
        self.assertEqual(s.listen_port, 28769)
        self.assertEqual(s.approved_item_ids, frozenset(IDS))
        self.assertTrue(remote.validate_files(s).check_hostname)
        # Old database/secret environment may not be used by the remote launcher.
        with patch.dict(
            os.environ,
            {local.DATABASE_ENV: "fictional-old", local.SECRET_ENV: "old"},
            clear=True,
        ):
            with self.assertRaises(ValueError):
                local._database_url(s.managed, env_name=remote.DATABASE_ENV)
            with self.assertRaises(ValueError):
                local._issuer_secret(env_name=remote.SECRET_ENV)
        config = remote.server_config(RemoteOriginStub(), s)
        self.assertEqual((config.host, config.port), ("127.0.0.1", 28769))
        self.assertFalse(config.proxy_headers)
        self.assertGreaterEqual(config.ssl.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_reject_unsafe_or_ambiguous_settings(self):
        for change in (
            {"resource": "http://mcp.example.invalid/mcp"},
            {"resource": "https://127.0.0.1/mcp"},
            {"resource": RESOURCE + "?token=x"},
            {"resource": "https://mcp.example.invalid:444/mcp"},
            {"resource": "https://mcp.example.invalid/mcp/"},
            {
                "issuer": "https://mcp.example.invalid/issuer",
                "introspection_endpoint": RESOURCE,
            },
            {"introspection_endpoint": "https://other.example.invalid/introspect"},
            {"introspection_endpoint": "https://issuer.example.invalid/../introspect"},
            {"clients": ["client-a", "client-b"]},
            {"clients": ["*"]},
            {"approved_item_ids": [IDS[0]]},
            {"approved_item_ids": [IDS[0]] * 2},
            {"approved_item_ids": IDS + ["ev1_" + "c" * 64]},
            {"approved_item_ids": ["*", IDS[1]]},
            {"listen_port": True},
            {"listen_port": 443},
            {"bind_host": "0.0.0.0"},
            {"db_name": "mcp_managed_pilot_fixture"},
            {"db_role": "mcp_managed_reader_fixture"},
            {"reader_map": "../readers.json"},
        ):
            with self.subTest(change=change):
                write(self.config, dict(self.doc, **change))
                with self.assertRaises(ValueError):
                    remote.read_settings(self.config, enabled=True)

    def test_fresh_reader_cap_and_withdrawal(self):
        s = remote.read_settings(self.config, enabled=True)
        self.assertEqual(len(remote._read_single_reader(s.managed)), 1)
        write(self.root / "readers.json", {"bindings": []})
        self.assertEqual(remote._read_single_reader(s.managed), {})
        write(
            self.root / "readers.json",
            {
                "bindings": [
                    self.reader,
                    dict(self.reader, subject="other", principal="other"),
                ]
            },
        )
        with self.assertRaises(ValueError):
            remote._read_single_reader(s.managed)

    def test_factory_uses_only_explicit_remote_profile(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(local, "_prepare_managed") as prepare,
        ):
            with self.assertRaises(RuntimeError):
                remote.build_remote_candidate(self.config, enabled=True)
            prepare.assert_not_called()
        with (
            patch.dict(os.environ, {remote.SECRET_ENV: "fictional-only"}, clear=True),
            patch.object(local, "_prepare_managed") as prepare,
        ):
            guard, settings = remote.build_remote_candidate(self.config, enabled=True)
            self.assertIsInstance(guard, remote.RemoteOriginGuard)
            self.assertEqual(
                prepare.call_args.kwargs["database_env"], remote.DATABASE_ENV
            )
            self.assertEqual(
                prepare.call_args.kwargs["approved_item_ids"], frozenset(IDS)
            )
            self.assertEqual(prepare.call_args.args[0], settings.managed)
            self.assertIs(
                prepare.call_args.kwargs["reader_loader"],
                remote._read_single_reader,
            )

    def test_allowlist_present_in_all_sql_reads(self):
        engine = MagicMock()
        engine.dialect.name = "postgresql"
        conn = engine.connect.return_value.__enter__.return_value
        conn.execute.return_value.mappings.return_value.all.return_value = []
        repo = RecipientSQLRepository(
            engine, max_visible=2, approved_item_ids=frozenset(IDS)
        )
        context = RecipientContext(ISSUER, RESOURCE, "client-a", "reader-a")
        for selectors in (
            {},
            {"doi": "10.5555/fixture"},
            {"item_id": "ev1_" + "c" * 64},
        ):
            self.assertEqual(repo.visible(context, **selectors), ())
            stmt = conn.execute.call_args.args[0].compile(dialect=dialect())
            self.assertIn("mcp_evidence_releases.item_id IN", str(stmt))
            self.assertTrue(
                any(
                    isinstance(v, list) and sorted(v) == IDS
                    for v in stmt.params.values()
                )
            )
            self.assertIn("mcp_recipient_transfers", str(stmt))
        with self.assertRaises(ValueError):
            RecipientSQLRepository(
                engine, max_visible=2, approved_item_ids=frozenset({"*"})
            )


class RemoteOriginStub:
    async def __call__(self, scope, receive, send):
        raise AssertionError("Not a live app")


class ScopeGuard(unittest.IsolatedAsyncioTestCase):
    async def test_no_forwarded_identity_or_duplicate_headers(self):
        app = remote.RemoteOriginGuard(RemoteOriginStub(), RESOURCE)
        for url, peer, headers in (
            (RESOURCE, ("192.0.2.1", 11111), [("X-Forwarded-For", "127.0.0.1")]),
            (
                RESOURCE.replace("https:", "http:"),
                ("127.0.0.1", 11111),
                [("X-Forwarded-Proto", "https")],
            ),
            (RESOURCE, ("127.0.0.1", 11111), [("Host", HOST), ("Host", HOST)]),
            (
                RESOURCE,
                ("127.0.0.1", 11111),
                [("Authorization", "Bearer one"), ("Authorization", "Bearer two")],
            ),
        ):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app, client=peer),
                trust_env=False,
            ) as http:
                response = await http.post(url, headers=headers)
                self.assertEqual(response.status_code, 400)


class Transport(unittest.TestCase):
    def test_real_tls_listener_and_sdk_with_simulated_issuer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path, doc, _, _ = setup(root)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                sock.listen(16)
                port = sock.getsockname()[1]
                doc.update(
                    profile=remote.PROFILE,
                    resource=RESOURCE,
                    issuer=ISSUER,
                    introspection_endpoint=ENDPOINT,
                    clients=["client-a"],
                    listen_port=port,
                    approved_item_ids=IDS,
                    db_name="mcp_managed_pilot_remote_fixture",
                    db_role="mcp_managed_reader_remote_fixture",
                )
                write(config_path, doc)
                write(
                    root / "readers.json",
                    {
                        "bindings": [
                            {
                                "subject": "alice",
                                "client_id": "client-a",
                                "principal": "reader-a",
                            }
                        ]
                    },
                )
                settings = remote.read_settings(config_path, enabled=True)
                claims = {
                    "active": True,
                    "iss": ISSUER,
                    "aud": RESOURCE,
                    "sub": "alice",
                    "client_id": "client-a",
                    "scope": "evidence:read",
                    "exp": int(time.time()) + 150,
                    "token_type": "Bearer",
                }
                calls = []

                def authority(request):
                    calls.append(str(request.url))
                    return httpx2.Response(200, json=claims)

                verifier = IntrospectionVerifier(
                    IntrospectionPolicy(
                        ISSUER, RESOURCE, ENDPOINT, frozenset({"client-a"})
                    ),
                    "fixture-resource",
                    "fictional-secret",
                    lambda iss, sub, client: remote._read_single_reader(
                        settings.managed
                    ).get((iss, sub, client)),
                    enabled=True,
                    transport=httpx2.MockTransport(authority),
                )
                evidence = Evidence(
                    "fixture",
                    "v1",
                    "p1",
                    "Alder",
                    "Fictional amber record.",
                    "https://example.invalid/a",
                    1,
                )
                app = protected_app(
                    EvidenceService(
                        MemoryRepository(
                            (Release(evidence, frozenset({"reader-a"}), True),)
                        )
                    ),
                    verifier,
                )
                guarded = remote.RemoteOriginGuard(app, RESOURCE)
                server = uvicorn.Server(remote.server_config(guarded, settings))
                thread = threading.Thread(
                    target=server.run, kwargs={"sockets": [sock]}, daemon=True
                )
                thread.start()
                try:
                    deadline = time.monotonic() + 8
                    while (
                        not server.started
                        and thread.is_alive()
                        and time.monotonic() < deadline
                    ):
                        time.sleep(0.02)
                    self.assertTrue(server.started)
                    asyncio.run(self._check(port, root, evidence, claims, calls))
                finally:
                    server.should_exit = True
                    thread.join(8)
                    self.assertFalse(thread.is_alive())

    async def _check(self, port, root, evidence, claims, calls):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": "amber"}},
        }
        headers = {"Host": HOST, "Accept": "application/json, text/event-stream"}
        async with httpx2.AsyncClient(
            base_url=f"https://127.0.0.1:{port}",
            verify=client_context(root),
            trust_env=False,
            timeout=4,
        ) as http:

            async def send(extra=None, path="/mcp"):
                return await http.post(
                    path, headers={**headers, **(extra or {})}, json=body
                )

            denied = await send()
            self.assertEqual(denied.status_code, 401)
            self.assertIn(
                f"https://{HOST}/.well-known/oauth-protected-resource/mcp",
                denied.headers["www-authenticate"],
            )
            metadata = await http.get(
                "/.well-known/oauth-protected-resource/mcp", headers=headers
            )
            self.assertEqual(metadata.status_code, 200)
            self.assertEqual(metadata.json()["resource"], RESOURCE)
            self.assertEqual(metadata.json()["authorization_servers"], [ISSUER])
            valid = {"Authorization": "Bearer fictional-token"}
            self.assertEqual(
                (
                    await send(
                        {
                            **valid,
                            "Host": "other.example.invalid",
                            "X-Forwarded-Host": HOST,
                        }
                    )
                ).status_code,
                400,
            )
            self.assertEqual(
                (
                    await send({**valid, "Origin": "https://other.example.invalid"})
                ).status_code,
                400,
            )
            self.assertEqual((await send(valid, "/healthz")).status_code, 404)
            self.assertEqual(calls, [])
            response = await send(valid)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json()["result"]["structuredContent"]["results"][0]["id"],
                evidence.id,
            )
            body["params"] = {"name": "fetch", "arguments": {"id": evidence.id}}
            self.assertEqual(
                (await send(valid)).json()["result"]["structuredContent"]["text"],
                "Fictional amber record.",
            )
            claims["aud"] = f"https://127.0.0.1:{port}/mcp"
            self.assertEqual((await send(valid)).status_code, 401)
            claims["aud"] = RESOURCE
            write(root / "readers.json", {"bindings": []})
            self.assertEqual((await send(valid)).status_code, 401)
            self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
