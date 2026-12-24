"""No listener, DB, real credential or model: managed configuration and gates."""

from __future__ import annotations

import copy
import json
import os
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.evidence import managed_runtime as runtime
from app.evidence.issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from fixtures import MAP, ROLE, DB, setup, write

ROOT = Path(__file__).resolve().parents[2]


class Config(unittest.TestCase):
    def setUp(self):
        if os.name != "posix":
            self.skipTest("This candidate deliberately requires private POSIX files")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config, self.doc, _, _ = setup(self.root)

    def good(self):
        write(self.config, self.doc)
        return runtime.read_settings(self.config, enabled=True)

    def test_default_denied_and_explicit_configuration(self):
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config)
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config, enabled=1)
        s = self.good()
        ctx = runtime.validate_files(s)
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(ctx.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(s.db_role, ROLE)
        self.assertEqual(s.db_name, DB)
        self.assertEqual(len(runtime.read_reader_map(s)), 3)

    def test_invalid_explicit_profiles_and_fields(self):
        modifications = [
            {"profile": "old"},
            {"recipient_profile": "principal-only"},
            {"recipient_profile": None},
            {"retrieval_mode": "hybrid"},
            {"retrieval_mode": "dense"},
            {"resource": "http://127.0.0.1:28761/mcp"},
            {"resource": "https://mcp.example.invalid:28761/mcp"},
            {"resource": "https://127.0.0.1/mcp"},
            {"resource": "https://127.0.0.1:28761/mcp/"},
            {"issuer": "https://example.invalid/issuer"},
            {"issuer": "http://127.0.0.1:28762/issuer"},
            {"issuer": "https://127.0.0.1:28761/issuer",
             "introspection_endpoint": "https://127.0.0.1:28761/introspect"},
            {"issuer": "https://127.0.0.1:28762/../issuer"},
            {"introspection_endpoint": "https://127.0.0.1:28763/introspect"},
            {"introspection_endpoint": "https://127.0.0.1:28762/introspect?x=y"},
            {"introspection_endpoint": "https://127.0.0.1:28762"},
            {"clients": ["client-a", "client-a"]},
            {"clients": ["*"]},
            {"clients": []},
            {"introspection_client_id": "client-a"},
            {"db_role": "u1_fixture_reader"},
            {"db_name": "postgres"},
            {"reader_map": "../readers.json"},
            {"server_private_key": str(self.root / "resource-key.pem")},
            {"issuer_ca": "absent.pem"},
            {"issuer_ca": "readers.json"},
            {"client_secret": "fictional-never-echo"},
            {"bind_host": "0.0.0.0"},
            {"max_visible": 2000},
        ]
        for change in modifications:
            with self.subTest(change=list(change)):
                doc = dict(self.doc, **change)
                write(self.config, doc)
                with self.assertRaises(ValueError):
                    runtime.read_settings(self.config, enabled=True)
        for field in self.doc:
            with self.subTest(missing=field):
                doc = dict(self.doc)
                doc.pop(field)
                write(self.config, doc)
                with self.assertRaises(ValueError):
                    runtime.read_settings(self.config, enabled=True)

    def test_file_permissions_nonregular_and_duplicate_json(self):
        s = self.good()
        s.server_private_key.chmod(0o644)
        with self.assertRaises(ValueError):
            runtime.validate_files(s)
        s.server_private_key.chmod(0o600)
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config, enabled=True)
        self.root.chmod(0o700)
        self.config.write_text('{"profile":"first","profile":"second"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config, enabled=True)
        s = self.good()
        alias = self.root / "alias.pem"
        alias.symlink_to(s.issuer_ca)
        write(self.config, dict(self.doc, issuer_ca=alias.name))
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config, enabled=True)
        pipe = self.root / "a-fifo"
        os.mkfifo(pipe)
        write(self.config, dict(self.doc, reader_map=pipe.name))
        with self.assertRaises(ValueError):
            runtime.read_settings(self.config, enabled=True)

    def test_reader_replacement_and_conflicting_mapping(self):
        s = self.good()
        key = (s.issuer, "alice", "client-a")
        self.assertEqual(runtime.read_reader_map(s)[key], "reader-a")
        write(s.reader_map, {"bindings": []})
        self.assertEqual(runtime.read_reader_map(s), {})
        for row in (
            {"subject": "alice", "client_id": "client-a", "principal": "reader-a"},
            {"subject": "alice", "client_id": "client-b", "principal": "other"},
            {"subject": "different", "client_id": "client-a", "principal": "reader-a"},
            {"subject": "*", "client_id": "client-a", "principal": "someone"},
            {"subject": "different", "client_id": "unknown", "principal": "someone"},
        ):
            write(s.reader_map, {"bindings": [*copy.deepcopy(MAP["bindings"]), row]})
            with self.assertRaises(ValueError):
                runtime.read_reader_map(s)
        write(s.reader_map, MAP)
        self.assertEqual(runtime.read_reader_map(s)[key], "reader-a")

    def test_separate_explicit_environment_and_wrong_dsn(self):
        s = self.good()
        old = "postgresql+psycopg://old:fictional@127.0.0.1:5432/postgres"
        with patch.dict(os.environ, {"ECARGO_MCP_DATABASE_URL": old}, clear=True):
            with self.assertRaises(ValueError):
                runtime._database_url(s)
            with self.assertRaises(ValueError):
                runtime._issuer_secret()
        prefix = f"postgresql+psycopg://{ROLE}:fictional@127.0.0.1:5432/"
        for value in (
            old, prefix + "postgres", prefix + DB + "?sslmode=disable",
            prefix.replace("127.0.0.1", "db.example.invalid") + DB,
            prefix.replace(ROLE, "other") + DB,
        ):
            with patch.dict(os.environ, {runtime.DATABASE_ENV: value}, clear=True):
                with self.assertRaises(ValueError):
                    runtime._database_url(s)
        with patch.dict(os.environ, {
            runtime.DATABASE_ENV: prefix + DB, runtime.SECRET_ENV: "fictional-only"
        }, clear=True):
            self.assertEqual(runtime._database_url(s).database, DB)
            self.assertEqual(runtime._issuer_secret(), "fictional-only")

    def test_cli_config_review_no_database_secret_or_listener(self):
        def cmd(enable):
            args = [sys.executable, "-B", "-m", "app.evidence.managed_runtime",
                    "--config", str(self.config), "--validate-config-only"]
            if enable:
                args.append("--enable-managed-local")
            return subprocess.run(args, env={"PYTHONPATH": str(ROOT / "backend")},
                                  cwd=self.root, capture_output=True, text=True, timeout=15)
        a = cmd(False)
        self.assertEqual(a.returncode, 1)
        b = cmd(True)
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertEqual(json.loads(b.stdout), {"status": "local_configuration_reviewed_not_started"})
        self.assertNotIn(str(self.root), b.stdout + b.stderr)

    def test_custom_tls_context_cannot_relax_verification(self):
        s = self.good()
        policy = IntrospectionPolicy(s.issuer, s.resource, s.endpoint, s.clients)
        insecure = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        insecure.check_hostname = False
        insecure.verify_mode = ssl.CERT_NONE
        with self.assertRaises(ValueError):
            IntrospectionVerifier(policy, s.introspection_client_id, "fictional",
                                  lambda *_: None, enabled=True, ssl_context=insecure)
        secure = runtime.validate_files(s)
        IntrospectionVerifier(policy, s.introspection_client_id, "fictional",
                              lambda *_: None, enabled=True, ssl_context=secure)


if __name__ == "__main__":
    unittest.main(verbosity=2)
