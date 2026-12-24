"""Opt-in recipient context and strict config; only synthetic test declarations."""

import json
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.auth.provider import AccessToken
from sqlalchemy.dialects.postgresql import dialect

from app.evidence.candidate_runtime import read_settings
from app.evidence.excerpt_embeddings import EncoderProfile
from app.evidence.protected import ResourcePolicy
from app.evidence.recipient_access import (
    RecipientContext,
    context_from_verified,
    recipient_excerpt_statement,
    recipient_permitted_select,
)


@pytest.fixture
def base_config(tmp_path):
    value = {
        "issuer": "https://issuer.example.invalid",
        "resource": "http://127.0.0.1:8765/mcp",
        "public_keys": {"fixture": "pub.pem"},
        "clients": ["registered-fixture"],
        "registry": "registry.json",
        "db_role": "fixture_reader",
        "retrieval_mode": "bm25",
    }
    return tmp_path / "config.json", value


def test_recipient_profile_is_explicit_and_conflict_rejected(base_config):
    path, value = base_config

    def load(doc):
        path.write_text(json.dumps(doc))
        return read_settings(path)

    assert load(value).recipient_profile is None
    assert (
        load({**value, "recipient_profile": "recipient-bound-v1"}).recipient_profile
        == "recipient-bound-v1"
    )
    for wrong in (True, False, None, "legacy", "recipient-bound-v2", {}):
        with pytest.raises(ValueError):
            load({**value, "recipient_profile": wrong})
    with pytest.raises(ValueError):
        load(
            {
                **value,
                "recipient_profile": "recipient-bound-v1",
                "recipient_id": "not-configuration",
            }
        )
    path.write_text(
        json.dumps(value)[:-1]
        + ', "recipient_profile":"recipient-bound-v1", "recipient_profile":"legacy"}'
    )
    with pytest.raises(ValueError):
        read_settings(path)


def test_context_preserves_trusted_integration_not_host_hint():
    signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer = "https://issuer.example.invalid"
    resource = "http://127.0.0.1:8765/mcp"
    policy = ResourcePolicy(
        issuer, resource, {"fixture": signer.public_key()}, frozenset({"registered-fixture"})
    )
    base = {
        "token": "fixture-in-memory",
        "client_id": "registered-fixture",
        "scopes": ["evidence:read"],
        "resource": resource,
        "subject": "fixture-subject",
        "expires_at": int(time.time()) + 90,
        "claims": {"evidence_principal": "real-reader", "recipient_id": "untrusted-host-label"},
    }
    token = AccessToken(**base)
    context = context_from_verified(token, policy)
    assert context == RecipientContext(issuer, resource, "registered-fixture", "real-reader")
    assert not hasattr(context, "recipient_id")
    for wrong in (
        {"client_id": "other"},
        {"scopes": []},
        {"resource": "http://127.0.0.1:8766/mcp"},
        {"subject": None},
        {"expires_at": None},
        {"expires_at": int(time.time()) - 1},
        {"claims": {"recipient_id": "untrusted-host-label"}},
        {"claims": {"evidence_principal": "*"}},
    ):
        assert context_from_verified(AccessToken(**{**base, **wrong}), policy) is None


def test_recipient_sql_gate_and_untagged_scope():
    context = RecipientContext(
        "https://issuer.example.invalid",
        "http://127.0.0.1:8765/mcp",
        "registered-fixture",
        "reader-a",
    )
    stmt = str(
        recipient_permitted_select(context, identifiers=(("doi", "10.5555/fixture"),)).compile(
            dialect=dialect()
        )
    )
    assert all(
        fragment in stmt
        for fragment in (
            "mcp_evidence_grants",
            "mcp_recipient_bindings",
            "mcp_recipient_transfers",
            "external_transfer",
            "document_hash",
            "excerpt_sha256",
            "clock_timestamp",
            "EXISTS",
        )
    )
    denied = str(recipient_permitted_select("reader-a").compile(dialect=dialect()))
    assert "WHERE false" in denied
    dense = str(
        recipient_excerpt_statement(
            context, ["ev1_" + "0" * 64], EncoderProfile("fixture", "one", 2), [1.0, 0.0]
        ).compile(dialect=dialect())
    )
    assert all(
        fragment in dense
        for fragment in (
            "mcp_recipient_bindings",
            "mcp_recipient_transfers",
            "mcp_excerpt_vectors",
        )
    )
