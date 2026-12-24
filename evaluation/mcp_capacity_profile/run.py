"""Actual candidate CLI for bounded BM25; only a fresh, synthetic PostgreSQL cluster.

No external DSN, documents, model files, issuer account or existing service.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

import httpx2
import jwt
from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release
from app.evidence.sql_repository import (
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from sqlalchemy import delete, insert, text

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "capacity_private_cluster", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
pg_fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg_fixture)

COUNTS = (500, 1687, 2000, 2001)
ROLE = "mcp_capacity_profile_reader"
QUERY = "common capacity record"
ISSUER = "https://issuer.example.invalid"


class Bearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin, self.token = origin, token

    def auth_flow(self, request):
        if not str(request.url).startswith(self.origin + "/"):
            raise RuntimeError("Fixture token refused outside its origin")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


def fill(owner):
    Base.metadata.create_all(owner)
    manifest_metadata.create_all(owner)
    provision_excerpt_store(owner)
    documents, passages, releases, acl, evidence = [], [], [], [], []
    # 2001 allowed items to p2001, nested grants for smaller principals; one
    # independent item belongs only to a fifth, unrelated principal.
    for i in range(2002):
        other = i == 2001
        key = f"row{i:04}"
        digest = hashlib.sha256(key.encode()).hexdigest()
        body = (
            f"Invented {i}. Common capacity record. " + "neutral " * (i % 9 + 1)
            if not other
            else "INACCESSIBLE_FICTIONAL_SENTINEL"
        )
        item = Evidence(
            key,
            "invented-v1",
            "p1",
            f"Fixture {i}",
            body,
            f"https://example.invalid/{key}",
            1,
            f"10.5555/{key}",
            None,
            "Invented synthetic fixture",
            "https://example.invalid/license",
        )
        evidence.append(item)
        documents.append(
            {
                "document_id": key,
                "title": item.title,
                "source_filename": key + ".test",
                "content_hash": digest,
                "page_count": 1,
            }
        )
        prefix = "HIDDEN_PREFIX " if i == 0 else ""
        suffix = " HIDDEN_SUFFIX" if i == 0 else ""
        passages.append(
            {
                "chunk_id": key,
                "document_id": key,
                "chunk_index": 0,
                "chunk_text": prefix + item.text + suffix,
                "pdf_page_index": 0,
                "pdf_page_number": 1,
            }
        )
        releases.append(
            {
                "item_id": item.id,
                "document_id": key,
                "document_hash": digest,
                "chunk_id": key,
                "start_char": len(prefix),
                "char_count": len(item.text),
                "source_key": key,
                "edition": item.edition,
                "locator": item.locator,
                "title": item.title,
                "canonical_url": item.url,
                "doi": item.doi,
                "attribution": item.attribution,
                "license_url": item.license_url,
                "external_transfer": True,
            }
        )
        if other:
            acl.append({"principal": "other", "item_id": item.id})
        else:
            acl.extend(
                {"principal": f"p{n}", "item_id": item.id} for n in COUNTS if i < n
            )
    with owner.begin() as conn:
        for table, rows in (
            (papers, documents),
            (chunks, passages),
            (exports, releases),
            (grants, acl),
        ):
            conn.execute(insert(table), rows)
        counts = dict(
            conn.execute(
                text(
                    "SELECT principal, count(*) FROM mcp_evidence_grants GROUP BY principal"
                )
            ).all()
        )
        assert counts == {**{f"p{n}": n for n in COUNTS}, "other": 1}
    return evidence


def reader_url(owner):
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        conn.exec_driver_sql(
            "GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,"
            f"mcp_evidence_grants,mcp_excerpt_vectors TO {ROLE}"
        )
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {ROLE}")
        conn.exec_driver_sql(f"ALTER ROLE {ROLE} SET default_transaction_read_only=on")
    return owner.url.set(username=ROLE, password=password).render_as_string(
        hide_password=False
    )


@contextmanager
def candidate(dsn, cap, scratch):
    # A separate loopback process starts the real unchanged CLI entrypoint.
    with tempfile.TemporaryDirectory(prefix="mcp-cap-profile-", dir=scratch) as temp:
        path = Path(temp)
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        (path / "public.pem").write_bytes(
            signer.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        subjects = {f"subject-{n}": f"p{n}" for n in COUNTS}
        subjects["subject-other"] = "other"
        subjects["subject-empty"] = "empty"
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            origin = f"http://127.0.0.1:{reserve.getsockname()[1]}"
        endpoint = origin + "/mcp"
        config = {
            "issuer": ISSUER,
            "resource": endpoint,
            "public_keys": {"fixture": "public.pem"},
            "clients": ["fixture-client"],
            "registry": "registry.json",
            "db_role": ROLE,
            "retrieval_mode": "bm25",
        }
        if cap is not None:
            config["max_visible"] = cap
        (path / "config.json").write_text(json.dumps(config), encoding="utf-8")
        now = int(time.time())
        registry = {
            "subjects": subjects,
            "active_tokens": [
                {
                    "subject": s,
                    "client_id": "fixture-client",
                    "jti": "issuance-" + s,
                    "expires_at": now + 180,
                }
                for s in subjects
            ],
        }
        (path / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
        tokens = {
            principal: jwt.encode(
                {
                    "iss": ISSUER,
                    "aud": endpoint,
                    "sub": subject,
                    "iat": now,
                    "exp": now + 180,
                    "jti": "issuance-" + subject,
                    "scope": "evidence:read",
                    "client_id": "fixture-client",
                },
                signer,
                algorithm="RS256",
                headers={"kid": "fixture", "typ": "at+jwt"},
            )
            for subject, principal in subjects.items()
        }
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "LANG": "C.UTF-8",
            "PYTHONPATH": str(ROOT / "backend"),
            "ECARGO_MCP_DATABASE_URL": dsn,
        }
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "app.evidence.candidate_runtime",
                "--config",
                str(path / "config.json"),
            ],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with httpx2.Client(trust_env=False, timeout=5) as client:
                for _ in range(120):
                    if proc.poll() is not None:
                        raise RuntimeError(
                            "Capacity candidate stopped before readiness"
                        )
                    try:
                        h = client.get(origin + "/healthz")
                        if h.status_code == 200 and h.json() == {"status": "ready"}:
                            break
                    except httpx2.HTTPError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Capacity candidate did not become ready")
                anon = client.post(
                    endpoint,
                    headers={"accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                )
                assert anon.status_code == 401
            yield origin, endpoint, tokens
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def expected(evidence, size):
    repo = MemoryRepository(
        tuple(Release(item, frozenset({"oracle"}), True) for item in evidence[:size])
    )
    return EvidenceService(repo, retrieval_mode="bm25").search("oracle", QUERY)


def assert_generic(result):
    assert result.is_error
    messages = [block.text for block in result.content if block.type == "text"]
    assert messages == ["Error executing tool search: Service unavailable"], messages
    return True


async def exercise(origin, endpoint, tokens, cap, evidence, owner):
    calls = 0
    output = {}

    async def invoke(client, method, args):
        nonlocal calls
        calls += 1
        return await client.call_tool(method, args)

    for n in COUNTS:
        principal = f"p{n}"
        async with Client(
            endpoint, auth=Bearer(origin, tokens[principal]), read_timeout_seconds=20
        ) as client:
            t0 = time.perf_counter()
            ret = await invoke(client, "search", {"query": QUERY})
            elapsed = round((time.perf_counter() - t0) * 1000, 2)
            if n <= cap:
                assert not ret.is_error and ret.structured_content == expected(
                    evidence, n
                )
                output[str(n)] = {
                    "unscoped": "success",
                    "top5_same_lexical": True,
                    "n_results": len(ret.structured_content["results"]),
                    "latency_ms": elapsed,
                }
            else:
                assert_generic(ret)
                output[str(n)] = {
                    "unscoped": "generic unavailability",
                    "latency_ms": elapsed,
                }
            # Explicit DOI and exact fetch remain scoped, even if global capacity
            # of this principal is exceeded. Adjacent unapproved text stays hidden.
            exact = await invoke(client, "search", {"query": evidence[0].doi})
            assert not exact.is_error and exact.structured_content == {
                "results": [evidence[0].listing()]
            }
            doc = await invoke(client, "fetch", {"id": evidence[0].id})
            assert not doc.is_error
            assert doc.structured_content["text"] == evidence[0].text
            denied = await invoke(client, "fetch", {"id": evidence[-1].id})
            missing = await invoke(client, "fetch", {"id": "ev1_" + "0" * 64})
            assert (
                denied.is_error
                and missing.is_error
                and denied.content == missing.content
            )
            hidden = await invoke(client, "search", {"query": evidence[-1].doi})
            assert not hidden.is_error and hidden.structured_content == {"results": []}
            output[str(n)].update(
                exact_doi=True, exact_fetch=True, ungranted_hidden=True
            )
    for principal, wanted in (
        ("other", {"results": [evidence[-1].listing()]}),
        ("empty", {"results": []}),
    ):
        async with Client(
            endpoint, auth=Bearer(origin, tokens[principal]), read_timeout_seconds=20
        ) as client:
            result = await invoke(client, "search", {"query": evidence[-1].doi})
            assert not result.is_error and result.structured_content == wanted
            if principal == "other":
                own = await invoke(client, "fetch", {"id": evidence[-1].id})
                assert (
                    not own.is_error
                    and own.structured_content["text"] == evidence[-1].text
                )
                wrong = await invoke(client, "fetch", {"id": evidence[0].id})
                assert wrong.is_error
            output[principal] = {
                "allowed_results": len(wanted["results"]),
                "scoped": True,
            }
    concurrency = None
    live_revocation = None
    if cap == 2000:
        async with Client(
            endpoint, auth=Bearer(origin, tokens["p2000"]), read_timeout_seconds=20
        ) as client:
            response = await asyncio.gather(
                *(invoke(client, "search", {"query": QUERY}) for _ in range(4))
            )
            assert all(
                not r.is_error and r.structured_content == expected(evidence, 2000)
                for r in response
            )
        concurrency = {
            "concurrently_scheduled_calls": 4,
            "success": 4,
            "same_lexical": True,
        }
        target = evidence[0]
        async with (
            Client(
                endpoint, auth=Bearer(origin, tokens["p2000"]), read_timeout_seconds=20
            ) as reader,
            Client(
                endpoint, auth=Bearer(origin, tokens["p1687"]), read_timeout_seconds=20
            ) as other,
            httpx2.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=5
            ) as http,
        ):
            before = await invoke(reader, "search", {"query": target.doi})
            assert before.structured_content == {"results": [target.listing()]}
            previous = await invoke(reader, "fetch", {"id": target.id})
            assert (
                not previous.is_error
                and previous.structured_content["text"] == target.text
            )
            receipt_url = previous.structured_content["metadata"]["receipt_url"]
            assert receipt_url == endpoint + "/receipts/" + target.id
            auth = {"Authorization": "Bearer " + tokens["p2000"]}
            auth_other = {"Authorization": "Bearer " + tokens["p1687"]}
            available = await http.get(receipt_url, headers=auth)
            assert available.status_code == 200 and target.text in available.text
            with owner.begin() as conn:
                changed = conn.execute(
                    delete(grants).where(
                        grants.c.principal == "p2000", grants.c.item_id == target.id
                    )
                )
                assert changed.rowcount == 1
            # The same still-authorized SDK session must observe the grant change.
            unscoped = await invoke(reader, "search", {"query": QUERY})
            assert unscoped.structured_content == expected(evidence[1:2000], 1999)
            exact = await invoke(reader, "search", {"query": target.doi})
            assert not exact.is_error and exact.structured_content == {"results": []}
            denied = await invoke(reader, "fetch", {"id": target.id})
            missing = await invoke(reader, "fetch", {"id": "ev1_" + "0" * 64})
            assert (
                denied.is_error
                and missing.is_error
                and denied.content == missing.content
            )
            denied_receipt = await http.get(receipt_url, headers=auth)
            missing_receipt = await http.get(
                endpoint + "/receipts/ev1_" + "0" * 64, headers=auth
            )
            assert denied_receipt.status_code == missing_receipt.status_code == 404
            assert denied_receipt.content == missing_receipt.content
            unaffected = await invoke(other, "fetch", {"id": target.id})
            assert (
                not unaffected.is_error
                and unaffected.structured_content["text"] == target.text
            )
            other_receipt = await http.get(receipt_url, headers=auth_other)
            assert (
                other_receipt.status_code == 200 and target.text in other_receipt.text
            )
            live_revocation = {
                "same_active_sessions": True,
                "search_excludes_revoked": True,
                "doi_empty_after_revoke": True,
                "fetch_unknown_equal": True,
                "receipt_before": 200,
                "receipt_after": 404,
                "receipt_unknown_equal": True,
                "other_principal_fetch_and_receipt_retained": True,
                "receipt_http_checks": 4,
            }
    return {
        "configured_cap": cap,
        "by_principal_grant_count": output,
        "authenticated_tool_calls": calls,
        "anonymous_tools_http": 401,
        "concurrency": concurrency,
        "live_revocation": live_revocation,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    # The official SDK may construct its default HTTP client from the environment.
    # This synthetic, loopback-only test must not use an inherited system proxy
    # or require optional SOCKS support. Changes last only for this test process.
    for variable in tuple(os.environ):
        if variable.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}:
            os.environ.pop(variable)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost,::1"
    scratch = args.scratch.resolve()
    results = []
    with pg_fixture.private_cluster(args.pg_bin.resolve(), scratch) as owner:
        evidence = fill(owner)
        dsn = reader_url(owner)
        with owner.connect() as conn:
            pg = conn.scalar(text("SHOW server_version"))
            pgvector = conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            )
        for configured in (None, 1687, 2000):
            with candidate(dsn, configured, scratch) as (origin, endpoint, tokens):
                result = asyncio.run(
                    exercise(
                        origin, endpoint, tokens, configured or 500, evidence, owner
                    )
                )
                result["operator_key_present"] = configured is not None
                results.append(result)
    result = {
        "python_mcp": version("mcp"),
        "postgres": pg,
        "pgvector": pgvector,
        "retrieval_mode": "bm25",
        "fixture_total_rows": len(evidence),
        "no_model_assets_configured": True,
        "synthetic_only": True,
        "actual_subprocess_cli": True,
        "external_model_calls": 0,
        "node_or_host_account_used": False,
        "production_changed": False,
        "private_cluster_and_cli_processes_stopped": True,
        "profiles": results,
    }
    args.receipt.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
