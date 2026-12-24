"""Cross-SDK private transport smoke with an invented corpus and signed fixture bearer.

Requires project's MCP/test Python env and isolated Node SDK npm installation.
No database, browser account, remote identity provider or generative model.
Never accepts a caller-provided server URL or credential.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import threading
import time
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
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parent


def fixture():
    return (
        Evidence(
            "fictional-a",
            "fixture-v1",
            "PDF p4, paragraph two",
            "Invented reference: Alder",
            "The invented Alder fixture sorts records using amber labels.",
            "https://example.invalid/alder#page=4",
            4,
            "10.5555/fictional-a",
            None,
            "A fictional author (invented test only)",
            "https://example.invalid/fixture-license",
        ),
        Evidence(
            "fictional-b",
            "fixture-v1",
            "PDF p2",
            "Synthetic private fixture",
            "The invented Birch fixture sorts records using teal labels.",
            "https://example.invalid/birch#page=2",
            2,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--sdk", choices=("v1", "v2", "legacy"), default="v1")
    args = parser.parse_args()
    public, hidden = fixture()
    package, expected = {
        "v1": ("@modelcontextprotocol/sdk", "1.32.3"),
        "v2": ("@modelcontextprotocol/client", "2.6.0"),
        "legacy": ("mcp-sdk-legacy", "1.17.4"),
    }[args.sdk]
    sdk_version = json.loads(
        (ROOT / "node_modules" / package / "package.json").read_text(encoding="utf-8")
    )["version"]
    assert sdk_version == expected
    repo = MemoryRepository(
        (
            Release(public, frozenset({"test-reader"}), True),
            Release(hidden, frozenset({"other-reader"}), True),
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        resource = origin + "/mcp"
        issuer = "https://issuer.example.invalid"
        sign = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        policy = ResourcePolicy(
            issuer, resource, {"test-key": sign.public_key()}, frozenset({"ts-fixture"})
        )
        token_verifier = VerifiedAccessTokens(
            policy,
            lambda iss, sub: (
                "test-reader" if iss == issuer and sub == "test-a" else None
            ),
            lambda sub, client, jti: (
                (sub, client, jti) == ("test-a", "ts-fixture", "test-id")
            ),
        )
        app = protected_app(EvidenceService(repo), token_verifier)
        srv = uvicorn.Server(
            uvicorn.Config(
                app, log_level="error", access_log=False, proxy_headers=False
            )
        )
        th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        th.start()
        try:
            for _ in range(160):
                if srv.started:
                    break
                time.sleep(0.025)
            assert srv.started
            with httpx2.Client(
                trust_env=False, follow_redirects=False, timeout=5
            ) as http:
                anon = http.post(
                    resource,
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    headers={"accept": "application/json, text/event-stream"},
                )
                assert anon.status_code == 401 and "location" not in anon.headers
                discovery = http.get(
                    origin + "/.well-known/oauth-protected-resource/mcp"
                )
                assert discovery.status_code == 200
                assert discovery.json()["resource"] == resource
            now = int(time.time())
            bearer = jwt.encode(
                {
                    "iss": issuer,
                    "sub": "test-a",
                    "aud": resource,
                    "iat": now,
                    "exp": now + 90,
                    "jti": "test-id",
                    "client_id": "ts-fixture",
                    "scope": READ_SCOPE,
                },
                sign,
                algorithm="RS256",
                headers={"kid": "test-key", "typ": "at+jwt"},
            )
            proc = subprocess.run(
                ["node", str(ROOT / "host-smoke.mjs")],
                input=json.dumps(
                    {
                        "resource": resource,
                        "bearer": bearer,
                        "listing": public.listing(),
                        "document": public.document(),
                        "deniedId": hidden.id,
                        "sdkVersion": sdk_version,
                        "sdkFlavor": args.sdk,
                    }
                ),
                text=True,
                env={"PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8"},
                check=False,
                capture_output=True,
                timeout=35,
            )
            assert bearer not in proc.stdout and bearer not in proc.stderr
            if proc.returncode:
                # Child only sees fictional fixture data and has an egress guard.
                raise RuntimeError("TS fixture failed: " + proc.stderr[:1400])
            receipt = json.loads(proc.stdout)
            receipt.update(
                python_mcp_version=version("mcp"),
                anonymous_http=401,
                metadata_http=200,
                fixture="2 invented passages, no real documents",
            )
        finally:
            srv.should_exit = True
            th.join(8)
            assert not th.is_alive()
    out = json.dumps(receipt, indent=2) + "\n"
    if args.receipt:
        args.receipt.write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
