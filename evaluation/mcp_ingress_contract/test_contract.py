import os
import socket

import pytest
from app.evidence.protected import ResourcePolicy, VerifiedAccessTokens
from app.evidence.service import EvidenceService, MemoryRepository
from contract import Ingress, candidate_app, private_listener
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

RESOURCE = "https://mcp.example.invalid/mcp"


def config(path, **updates):
    return Ingress.read(
        {
            "profile": "owner-only-uds-v1",
            "canonical_resource": RESOURCE,
            "private_socket": str(path),
            "dedicated_service_uid": os.geteuid(),
            **updates,
        }
    )


def verifier(resource=RESOURCE):
    policy = ResourcePolicy(
        "https://issuer.example.invalid",
        resource,
        {
            "local-test": rsa.generate_private_key(
                public_exponent=65537, key_size=2048
            ).public_key()
        },
        frozenset({"invented-client"}),
    )
    return VerifiedAccessTokens(policy, lambda *_: None, lambda *_: False)


def test_canonical_config(tmp_path):
    p = tmp_path / "mcp.sock"
    c = config(p)
    assert c.authority == "mcp.example.invalid"
    for bad in (
        "http://mcp.example.invalid/mcp",
        "https://127.0.0.1/mcp",
        RESOURCE + "/",
        "https://mcp.example.invalid:443/mcp",
        RESOURCE + "?x=1",
        "https://user@mcp.example.invalid/mcp",
        "https://*.example.invalid/mcp",
    ):
        with pytest.raises(ValueError):
            config(p, canonical_resource=bad)
    with pytest.raises(ValueError):
        config(p, profile="unknown")
    with pytest.raises(ValueError):
        config(p, dedicated_service_uid=True)


def test_private_listener(tmp_path):
    p = tmp_path / "mcp.sock"
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError):
        config(p).validate_parent()
    tmp_path.chmod(0o700)
    c = config(p)
    try:
        with private_listener(c) as s:
            assert s.family == socket.AF_UNIX
            assert s.getsockname() == str(p)
            assert p.stat().st_mode & 0o777 == 0o600
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(str(p))
                conn, _ = s.accept()
                conn.close()
            with pytest.raises(ValueError):
                c.validate_parent()
    except PermissionError as exc:
        pytest.skip(f"environment denies AF_UNIX bind/connect ({exc.errno})")
    assert not p.exists()


def test_canonical_native_sdk_metadata_and_auth(tmp_path):
    c = config(tmp_path / "mcp.sock")
    service = EvidenceService(MemoryRepository(), retrieval_mode="bm25")
    with pytest.raises(ValueError):
        candidate_app(c, service, verifier("https://other.example.invalid/mcp"))
    app = candidate_app(c, service, verifier())
    with TestClient(app, base_url=c.origin) as client:
        meta = client.get("/.well-known/oauth-protected-resource/mcp")
        assert meta.status_code == 200
        assert meta.json()["resource"] == RESOURCE
        assert meta.json()["authorization_servers"] == [
            "https://issuer.example.invalid"
        ]
        assert meta.json()["scopes_supported"] == ["evidence:read"]
        denial = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"accept": "application/json, text/event-stream"},
        )
        assert denial.status_code == 401
        assert (
            c.origin + "/.well-known/oauth-protected-resource/mcp"
            in denial.headers["www-authenticate"]
        )
        for headers in (
            {"host": "wrong.example.invalid"},
            {"origin": "https://wrong.example.invalid"},
            {"x-forwarded-host": "mcp.example.invalid"},
        ):
            assert (
                client.get(
                    "/.well-known/oauth-protected-resource/mcp", headers=headers
                ).status_code
                == 403
            )


def test_incomplete_deployment_no_app_or_tcp_fallback(tmp_path):
    from contract import prepare_candidate

    service = EvidenceService(MemoryRepository(), retrieval_mode="bm25")
    raw = {
        "profile": "owner-only-uds-v1",
        "canonical_resource": RESOURCE,
        "private_socket": str(tmp_path / "missing-directory" / "mcp.sock"),
        "dedicated_service_uid": os.geteuid(),
    }
    with pytest.raises(FileNotFoundError), prepare_candidate(raw, service, verifier()):
        pytest.fail("incomplete deployment yielded a listener")
    raw["private_socket"] = str(tmp_path / "mcp.sock")
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError), prepare_candidate(raw, service, verifier()):
        pytest.fail("unprotected socket directory yielded a listener")
    tmp_path.chmod(0o700)
    raw["dedicated_service_uid"] = os.geteuid() + 1
    with pytest.raises(ValueError), prepare_candidate(raw, service, verifier()):
        pytest.fail("unexpected UID yielded a listener")
    assert not (tmp_path / "mcp.sock").exists()
