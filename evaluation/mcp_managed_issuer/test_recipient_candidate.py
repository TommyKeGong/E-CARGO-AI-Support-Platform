"""Offline recipient constructor and SQL binding checks."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
from app.evidence.issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from app.evidence.recipient_access import RecipientContext, recipient_permitted_select
from recipient_candidate import build_recipient_introspection_candidate
from sqlalchemy.dialects import postgresql


class TestCandidate(unittest.TestCase):
    def test_fail_closed(self):
        policy = IntrospectionPolicy(
            "https://issuer.example.invalid",
            "https://resource.example.invalid/mcp",
            "https://issuer.example.invalid/introspect",
            frozenset({"host-a"}),
        )

        def verifier(enabled):
            return IntrospectionVerifier(
                policy,
                "fixture",
                "fixture-secret",
                lambda *_: "reader",
                enabled=enabled,
                transport=httpx2.MockTransport(lambda _: None),
            )

        pg = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
        sqlite = SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))
        for kwargs in (
            {
                "verifier": verifier(True),
                "engine": pg,
                "enabled": False,
                "recipient_profile": "recipient-bound-v1",
            },
            {
                "verifier": verifier(False),
                "engine": pg,
                "enabled": True,
                "recipient_profile": "recipient-bound-v1",
            },
            {
                "verifier": verifier(True),
                "engine": pg,
                "enabled": True,
                "recipient_profile": "legacy",
            },
            {
                "verifier": verifier(True),
                "engine": sqlite,
                "enabled": True,
                "recipient_profile": "recipient-bound-v1",
            },
        ):
            with (
                patch(
                    "recipient_candidate._reader_preflight",
                    side_effect=AssertionError("unexpected DB"),
                ),
                self.assertRaises(ValueError),
            ):
                build_recipient_introspection_candidate(reader_role="reader", **kwargs)

    def test_compiled_recipient_filter(self):
        context = RecipientContext(
            "https://issuer.example.invalid",
            "https://resource.example.invalid/mcp",
            "host-a",
            "reader",
        )
        stmt = recipient_permitted_select(context, doi="10.5555/fictional")
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        self.assertIn("mcp_recipient_bindings", sql)
        self.assertIn("mcp_recipient_transfers", sql)
        self.assertIn("mcp_evidence_grants", sql)
        reject = str(
            recipient_permitted_select(None).compile(dialect=postgresql.dialect())
        )
        self.assertIn("false", reject.lower())


if __name__ == "__main__":
    unittest.main()
