"""Launch the actual candidate executable against a private temporary PostgreSQL instance.
Never accepts an existing DSN. Only two pinned CC BY article fixtures are supported.
Run with PYTHONPATH=backend and a Python with SDK, PG, pdf and pinned CPU ONNX dependencies.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import httpx2
import jwt
from app.evidence.excerpt_embeddings import index_approved_excerpt
from app.evidence.sql_repository import grants
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from sqlalchemy import delete, insert, text

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "e2fixture", ROOT / "evaluation/mcp_licensed_retrieval/run.py"
)
e2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e2)
READER = e2.READER
ROLE = "mcp_fixture_reader"
TABLES = (
    "papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors"
)


class LocalBearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin, self.token = origin, token

    def auth_flow(self, request):
        if not str(request.url).startswith(self.origin + "/"):
            raise RuntimeError("Test bearer cannot leave the fixture origin")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value) + "\n", encoding="utf8")
    temp.chmod(0o600)
    temp.replace(path)


def authorize_connection(owner):
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        # All setup targets the fresh harness-owned, empty cluster; no external DSN path.
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        conn.exec_driver_sql(f"GRANT SELECT ON TABLE {TABLES} TO {ROLE}")
        conn.exec_driver_sql(
            f"ALTER ROLE {ROLE} SET default_transaction_read_only = on"
        )
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {ROLE}")
    return owner.url.set(username=ROLE, password=password).render_as_string(
        hide_password=False
    )


class QuoteReader(HTMLParser):
    """Parse HTML-decoded element text, not source-string substrings."""

    def __init__(self):
        super().__init__()
        self.elements = {}
        self.hrefs = []
        self.tag = None
        self.current = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h2", "blockquote", "dt", "dd"}:
            assert self.tag is None
            self.tag, self.current = tag, []
        if tag == "a":
            self.hrefs.append(dict(attrs).get("href"))

    def handle_data(self, data):
        if self.tag is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.elements.setdefault(tag, []).append("".join(self.current))
            self.tag = None

    def verify(self, doc):
        m = doc["metadata"]
        assert self.elements["h2"] == [doc["title"]]
        assert self.elements["blockquote"] == [doc["text"]]
        assert self.hrefs == [doc["url"]]
        assert dict(zip(self.elements["dt"], self.elements["dd"], strict=True)) == {
            "Evidence ID": doc["id"],
            "Edition": m["edition"],
            "Physical page (pinned edition)": str(m.get("pdf_page", "Not recorded")),
            "Evidence locator": m["locator"],
            "Excerpt SHA-256": sha256(doc["text"].encode("utf-8")).hexdigest(),
            "DOI": m.get("doi", "Not recorded"),
            "ISBN": m.get("isbn", "Not recorded"),
            "Attribution": m.get("attribution", "Not recorded"),
            "License": m.get("license_url", "Not recorded"),
        }


def assert_doc(actual, expected, resource):
    base = expected.document()
    base["metadata"]["receipt_url"] = resource + "/receipts/" + expected.id
    assert actual == base
    return actual["metadata"]["receipt_url"]


async def exercise(
    proc,
    origin,
    conf,
    registry,
    signed,
    first_id,
    other_id,
    other_doc,
    stored,
    owner,
    trace,
    started,
):
    endpoint = origin + "/mcp"
    body = {"jsonrpc": "2.0", "id": 10, "method": "tools/list"}
    headers = {
        "accept": "application/json, text/event-stream",
        "content-type": "application/json",
    }
    async with httpx2.AsyncClient(
        timeout=5, trust_env=False, follow_redirects=False
    ) as http:
        for _ in range(180):
            if proc.poll() is not None:
                raise RuntimeError("Candidate exited before startup")
            try:
                ready = await http.get(origin + "/healthz")
                if ready.status_code == 200:
                    break
            except httpx2.ConnectError:
                pass
            await asyncio.sleep(0.5)
        else:
            raise TimeoutError("Candidate did not become ready")
        assert len(ready.content) < 128 and "ready" in ready.text.lower()
        trace["health_without_secret"] = ready.status_code
        trace["startup_to_readiness_s"] = round(time.monotonic() - started, 3)
        anon = await http.post(endpoint, json=body, headers=headers)
        assert anon.status_code == 401 and "location" not in anon.headers
        assert (
            origin + "/.well-known/oauth-protected-resource/mcp"
            in anon.headers["www-authenticate"]
        )
        meta = await http.get(origin + "/.well-known/oauth-protected-resource/mcp")
        assert meta.status_code == 200 and meta.json()["resource"] == endpoint
        assert meta.json()["authorization_servers"] == [conf["issuer"]]
        trace.update(anonymous_mcp=401, discovery=200, exact_metadata=True)
        expired = await http.post(
            endpoint,
            json=body,
            headers={**headers, "Authorization": "Bearer " + signed["expired"]},
        )
        assert expired.status_code == 401
        trace["expired"] = 401
        async with Client(
            endpoint, auth=LocalBearer(origin, signed["one"]), read_timeout_seconds=30
        ) as a:
            names = {x.name for x in (await a.list_tools()).tools}
            assert names == {"search", "fetch"}
            trace["advertised_tools"] = sorted(names)
            # Not in the E2 precomputed vector bank. Dense-only means a matching result
            # requires the genuinely loaded local query encoder as well as stored vectors.
            search_query = "In the scheduling paper, when is a worker free to be allocated to another activity?"
            result = await a.call_tool("search", {"query": search_query})
            assert not result.is_error
            hits = result.structured_content["results"]
            assert 1 <= len(hits) <= 5 and all(h["id"] != other_id for h in hits)
            fetched = await a.call_tool("fetch", {"id": hits[0]["id"]})
            assert not fetched.is_error
            doc = fetched.structured_content
            receipt_url = assert_doc(doc, stored[hits[0]["id"]][1], endpoint)
            assert "?" not in receipt_url and "#" not in receipt_url
            user_one = {"Authorization": "Bearer " + signed["one"]}
            anon_receipt = await http.get(receipt_url)
            assert (
                anon_receipt.status_code == 401
                and "location" not in anon_receipt.headers
            )
            assert "no-store" in anon_receipt.headers["cache-control"]
            assert (
                await http.get(
                    receipt_url,
                    headers={"Authorization": "Bearer " + signed["no_scope"]},
                )
            ).status_code == 403
            assert (
                await http.get(
                    receipt_url,
                    headers={"Authorization": "Bearer " + signed["expired"]},
                )
            ).status_code == 401
            page = await http.get(receipt_url, headers=user_one)
            assert (
                page.status_code == 200 and "text/html" in page.headers["content-type"]
            )
            parser = QuoteReader()
            parser.feed(page.text)
            parser.close()
            parser.verify(doc)
            assert (
                "no-store" in page.headers["cache-control"]
                and page.headers["referrer-policy"] == "no-referrer"
            )
            assert (
                "default-src 'none'" in page.headers["content-security-policy"]
                and "set-cookie" not in page.headers
            )
            assert (
                await http.get(receipt_url + "?debug=false", headers=user_one)
            ).status_code == 400
            assert (
                await http.get(
                    receipt_url,
                    headers={**user_one, "Origin": "https://outside.example.invalid"},
                )
            ).status_code == 403
            unknown_page = await http.get(
                endpoint + "/receipts/ev1_" + "e" * 64, headers=user_one
            )
            second_page = await http.get(
                endpoint + "/receipts/" + other_id, headers=user_one
            )
            assert (
                unknown_page.status_code == second_page.status_code == 404
                and unknown_page.content == second_page.content
            )
            trace["versioned_receipt"] = {
                "sdk_and_html_quote_exact": True,
                "all_visible_metadata_and_publisher_url_equal": True,
                "missing_scope": 403,
                "expired_token": 401,
                "pinned_edition": doc["metadata"]["edition"],
                "ordinary_browser_no_auth": 401,
                "different_origin": 403,
                "query_parameters_rejected": 400,
                "unauthorized_and_unknown_same": 404,
                "publisher_url_not_version_guarantee": True,
            }
            assert "edition" in doc["metadata"] and "locator" in doc["metadata"]
            assert doc["metadata"]["doi"] == "10.3390/app162010298"
            assert doc["url"].endswith(f"#page={doc['metadata']['pdf_page']}")
            assert (
                doc["url"].startswith("https://www.mdpi.com/") and len(doc["text"]) > 0
            )
            trace[conf["retrieval_mode"] + "_only_fresh_query"] = {
                "visible": len(hits),
                "top_doi": doc["metadata"]["doi"],
                "top_url": doc["url"],
                "id": doc["id"],
                "returned_excerpt_sha256": sha256(doc["text"].encode()).hexdigest(),
            }
            unknown = await a.call_tool("fetch", {"id": "ev1_" + "0" * 64})
            cross = await a.call_tool("fetch", {"id": other_id})
            assert (
                unknown.is_error and cross.is_error and unknown.content == cross.content
            )
            trace["unknown_and_other_reader_identical"] = True
            async with Client(
                endpoint,
                auth=LocalBearer(origin, signed["two"]),
                read_timeout_seconds=30,
            ) as b:
                own = await b.call_tool(
                    "search", {"query": "How were workers retrained on the work site?"}
                )
                assert not own.is_error and [
                    x["id"] for x in own.structured_content["results"]
                ] == [other_id]
                bdoc = await b.call_tool("fetch", {"id": other_id})
                assert not bdoc.is_error
                b_receipt = assert_doc(bdoc.structured_content, other_doc, endpoint)
                auth_b = {"Authorization": "Bearer " + signed["two"]}
                assert (await http.get(b_receipt, headers=auth_b)).status_code == 200
                denied = await b.call_tool("fetch", {"id": first_id})
                assert denied.is_error
                with owner.begin() as conn:
                    conn.execute(
                        delete(grants).where(
                            grants.c.principal == "licensed-reader-b",
                            grants.c.item_id == other_id,
                        )
                    )
                revoked = await b.call_tool("fetch", {"id": other_id})
                assert revoked.is_error
                assert (await http.get(b_receipt, headers=auth_b)).status_code == 404
                trace["receipt_denied_after_withdrawal"] = True
                trace["grant_revocation_active_session"] = True
        # A self-contained issuer simulation for a resource server; no real OAuth login.
        snapshot = json.loads(registry.read_text())
        snapshot["active_tokens"] = [
            t for t in snapshot["active_tokens"] if t["subject"] != "test-one"
        ]
        save(registry, snapshot)
        denied = await http.post(
            endpoint,
            json=body,
            headers={**headers, "Authorization": "Bearer " + signed["one"]},
        )
        assert denied.status_code == 401
        trace["revoked_token"] = 401
        assert (await http.get(receipt_url, headers=user_one)).status_code == 401
        save(registry, {"invalid": True})
        unhealthy = await http.get(origin + "/healthz")
        assert unhealthy.status_code == 503 and unhealthy.json() == {
            "status": "unavailable"
        }
        save(registry, snapshot)
        assert (await http.get(origin + "/healthz")).json() == {"status": "ready"}
        trace["invalid_registry_unavailable_and_recovered"] = True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=["dense", "bm25"], default="dense")
    p.add_argument(
        "--reference-checkout",
        type=Path,
        help="Optional clean, pinned G1 worktree for a paired old BM25 worker measurement",
    )
    reference = "b75c83be5d567a6a48fbdb5259a479b6c3547f7c"
    for name in ("fixture-dir", "pg-bin", "scratch", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    for name in ("inputs", "vectors", "encoder-receipt", "model-dir"):
        p.add_argument("--" + name, type=Path)
    args = p.parse_args()
    corpus, _, texts = e2.inputs(args.fixture_dir)
    assets = (args.inputs, args.vectors, args.encoder_receipt, args.model_dir)
    if args.mode == "bm25":
        if args.reference_checkout:
            if any(x is not None for x in assets[:3]) or not args.model_dir:
                p.error(
                    "Prior BM25 reference needs model-dir only; use no stored vectors"
                )
            checkout = args.reference_checkout.resolve()
            head = subprocess.check_output(
                ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
            ).strip()
            dirty = subprocess.check_output(
                ["git", "-C", str(checkout), "status", "--porcelain", "--", "backend"],
                text=True,
            ).strip()
            if head != reference or dirty or (checkout / "backend/app").is_symlink():
                p.error("Use a clean, independently checked-out G1 reference commit")
        elif any(x is not None for x in assets):
            p.error(
                "Do not supply encoder or vector assets for the new BM25-only smoke"
            )
        encoded = None
    else:
        if args.reference_checkout:
            p.error("This before/after study compares BM25 only")
        if any(x is None for x in assets):
            p.error("Dense smoke requires all four encoder/vector inputs")
        contents = e2.canonical_texts(texts)
        assert args.inputs.read_bytes() == contents
        receipt = json.loads(args.encoder_receipt.read_text())
        assert (
            receipt["local_only"]
            and receipt["revision"] == e2.PROFILE.revision
            and receipt["dimension"] == 384
        )
        assert receipt["input_file_sha256"] == e2.digest(contents) and receipt[
            "vector_file_sha256"
        ] == e2.digest(args.vectors.read_bytes())
        encoded = dict(zip(texts, json.loads(args.vectors.read_text()), strict=True))
    trace = {
        "scope": "test-only loopback; two licensed papers; isolated pgvector; mock issuer, real evidence service",
        "retrieval_mode": args.mode,
        "qwen_calls": 0,
        "external_ai_hosts": 0,
    }
    with (
        tempfile.TemporaryDirectory(
            prefix="mcp-candidate-smoke-", dir=args.scratch
        ) as tempdir,
        e2.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner,
    ):
        work = Path(tempdir).resolve()
        stored = e2.index(owner, corpus, encoded)
        only_b = next(
            (i, item) for i, (r, item) in stored.items() if r["paper"] == "training"
        )
        only_a = next(i for i, (r, _) in stored.items() if r["paper"] == "agra")
        # Reader A receives only AGRA. Reader B receives only one reviewed training excerpt.
        with owner.begin() as conn:
            t_ids = [i for i, (r, _) in stored.items() if r["paper"] == "training"]
            conn.execute(
                delete(grants).where(
                    grants.c.principal == READER, grants.c.item_id.in_(t_ids)
                )
            )
            conn.execute(
                insert(grants).values(principal="licensed-reader-b", item_id=only_b[0])
            )
        if encoded is not None:
            assert index_approved_excerpt(
                owner, "licensed-reader-b", only_b[0], e2.PROFILE, encoded.__getitem__
            )
        with owner.connect() as conn:
            trace["fixture_excerpt_vector_rows"] = conn.scalar(
                text("SELECT count(*) FROM mcp_excerpt_vectors")
            )
        assert (trace["fixture_excerpt_vector_rows"] == 0) == (args.mode == "bm25")
        dsn = authorize_connection(owner)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        issuer = "https://issuer.example.invalid/academic"
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        (work / "public.pem").write_bytes(
            signer.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        conf = {
            "issuer": issuer,
            "resource": origin + "/mcp",
            "public_keys": {"test-kid": "public.pem"},
            "clients": ["registered-test"],
            "registry": "registry.json",
            "db_role": ROLE,
            "retrieval_mode": args.mode,
        }
        if args.mode == "dense" or args.reference_checkout:
            conf.update(
                model_dir=str(args.model_dir.resolve()),
                model_id=e2.PROFILE.model_id,
                model_revision=e2.PROFILE.revision,
            )
        now = int(time.time())
        tokenrows = [
            {
                "subject": "test-one",
                "client_id": "registered-test",
                "jti": secrets.token_hex(16),
                "expires_at": now + 600,
            },
            {
                "subject": "test-two",
                "client_id": "registered-test",
                "jti": secrets.token_hex(16),
                "expires_at": now + 600,
            },
        ]
        registry = work / "registry.json"
        save(
            registry,
            {
                "subjects": {"test-one": READER, "test-two": "licensed-reader-b"},
                "active_tokens": tokenrows,
            },
        )
        configpath = work / "candidate.json"
        save(configpath, conf)

        def sign(i, exp, scope="evidence:read"):
            t = tokenrows[i]
            return jwt.encode(
                {
                    "iss": issuer,
                    "aud": conf["resource"],
                    "sub": t["subject"],
                    "iat": now - 60,
                    "exp": exp,
                    "jti": t["jti"],
                    "client_id": t["client_id"],
                    "scope": scope,
                },
                signer,
                algorithm="RS256",
                headers={"kid": "test-kid", "typ": "at+jwt"},
            )

        signed = {
            "one": sign(0, now + 480),
            "two": sign(1, now + 480),
            "expired": sign(0, now - 1),
            "no_scope": sign(0, now + 480, scope=""),
        }
        env = os.environ.copy()
        env.update(
            ECARGO_MCP_DATABASE_URL=dsn,
            PYTHONNOUSERSITE="1",
            NO_PROXY="127.0.0.1,localhost",
            no_proxy="127.0.0.1,localhost",
        )
        if args.reference_checkout:
            # Invoke the checked-in reference implementation in its own process.
            env["PYTHONPATH"] = (
                str(args.reference_checkout.resolve() / "backend")
                + os.pathsep
                + env.get("PYTHONPATH", "")
            )
            trace["reference_worker_commit"] = reference
        # Do not serialize the complete environment, database URL, or fixture credentials.
        with (work / "server.log").open("wb") as log:
            started = time.monotonic()
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "app.evidence.candidate_runtime",
                    "--config",
                    str(configpath),
                ],
                env=env,
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
            )
            try:
                asyncio.run(
                    exercise(
                        child,
                        origin,
                        conf,
                        registry,
                        signed,
                        only_a,
                        only_b[0],
                        only_b[1],
                        stored,
                        owner,
                        trace,
                        started,
                    )
                )
                status = Path(f"/proc/{child.pid}/status").read_text()
                trace["worker_peak_rss_kib"] = int(
                    next(
                        line.split()[1]
                        for line in status.splitlines()
                        if line.startswith("VmHWM:")
                    )
                )
                trace["onnxruntime_mapped"] = (
                    "onnxruntime" in Path(f"/proc/{child.pid}/maps").read_text()
                )
                assert trace["onnxruntime_mapped"] == (
                    args.mode == "dense" or bool(args.reference_checkout)
                )
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=20)
                trace["child_stopped"] = child.poll() is not None
                output = (work / "server.log").read_text(errors="replace")
                assert all(
                    v not in output
                    for v in [dsn, *signed.values(), *{t["jti"] for t in tokenrows}]
                )
                trace["no_credential_observed_in_server_log"] = True
        with owner.begin() as conn:
            conn.exec_driver_sql(f"GRANT UPDATE ON TABLE paper_chunks TO {ROLE}")
        bad = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.evidence.candidate_runtime",
                "--config",
                str(configpath),
            ],
            env=env,
            check=False,
            timeout=25,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        assert bad.returncode != 0 and "candidate unavailable" in bad.stdout.lower()
        assert dsn not in bad.stdout and all(
            tok not in bad.stdout for tok in signed.values()
        )
        trace["startup_rejects_write_capable_reader"] = True
    trace["private_cluster_stopped"] = True
    args.out.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf8")
    print(json.dumps(trace, indent=2))


if __name__ == "__main__":
    main()
