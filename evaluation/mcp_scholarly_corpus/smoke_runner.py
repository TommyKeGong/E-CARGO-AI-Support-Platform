"""P1 blind retrieval-only runner. Synthetic H1b/L1 dry-run; no external AI or DSN."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import httpx2
import jwt
import uvicorn
from app.evidence.approval_catalog import CC0, SYNTH_NORMALIZER, ApprovalCatalog
from app.evidence.approval_input import ReviewedLoader
from app.evidence.candidate_runtime import SafeEvidenceService
from app.evidence.excerpt_embeddings import (
    index_approved_excerpt,
    provision_excerpt_store,
    scoped_excerpt_ranker,
)
from app.evidence.onnx_encoder import PROFILE, LocalONNXEncoder
from app.evidence.operator_input import canonical, sha
from app.evidence.operator_runtime import operator_metadata, state
from app.evidence.protected import (
    READ_SCOPE,
    ResourcePolicy,
    VerifiedAccessTokens,
    protected_app,
)
from app.evidence.service import Evidence
from app.evidence.sql_repository import (
    SQLRepository,
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, insert, select, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "p1_private_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
pg = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pg)
PROTOCOL = Path(__file__).with_name("PROTOCOL-RUNNER.md")
PROTOCOL_SHA = "2dd00a286b48265509040811fe439cde96d1e115cdda9ac775171ca258af1518"
PRINCIPAL = "p1-reader"
BENCHMARK_PRINCIPAL = "p1-local-benchmark-reader"
P1_PINS = {
    "scopes": "ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c",
    "manifest": "b8bcc7fe343097018cb2c06bb749d49dec42b2b5e13fc74ba28bf3749376bc3f",
    "metadata": "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906",
    "private_corpus": "8474dca6ca78cc51a0892e181dc3cb704edc1c74e1eaca113305d042c5cef956",
    "questions": "2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617",
    "historic": "f2d76d51c5d316a3963674c008bb12312d8d15f749f8c0c7c67c98ecbb5ad3c6",
}
P1_COUNTS = {
    "agra": 107,
    "training": 46,
    "privacy": 48,
    "maintenance": 64,
    "offload": 50,
}
OTHER = "p1-other"
BUDGET = {
    "max_search_results": 5,
    "max_fetches": 5,
    "max_packed": 3,
    "max_packed_unicode_chars": 2400,
}
SYNTH_QUESTIONS = [
    {"id": "S01", "question": "amber"},
    {"id": "S02", "question": "short"},
    {"id": "S03", "question": "What about DOI 10.5555/p1-nonexistent?"},
]


@dataclass(frozen=True)
class Approved:
    evidence: Evidence
    approval_id: str | None
    excerpt_id: str
    recipients: tuple[str, ...]

    def receipt(self):
        item = self.evidence
        return {
            "evidence_id": item.id,
            "approval_id": self.approval_id,
            "excerpt_id": self.excerpt_id,
            "source": item.source,
            "paper": item.source,
            "edition": item.edition,
            "physical_page": item.page,
            "excerpt_sha256": sha(item.text.encode()),
            "unicode_chars": len(item.text),
        }


def write_private(path, value):
    path.write_bytes(canonical(value) + b"\n")
    path.chmod(0o600)
    return sha(path.read_bytes())


def synthetic_catalog(root, deployment):
    sources = root / "sources"
    sources.mkdir()
    reviewed = []
    # Fixed artificial corpus: 5 long matching slices, 5 short matching slices,
    # plus one restricted slice. Adjacency is deliberately not reviewed.
    groups = (
        ("long", "amber planning fixture. ", (2700, 1500, 1200, 900, 800), PRINCIPAL),
        ("short", "short work fixture. ", (80, 90, 100, 110, 120), PRINCIPAL),
        ("private", "amber short different reader fixture. ", (200,), OTHER),
    )
    for name, phrase, lengths, principal in groups:
        identity = "synthetic-p1-" + name
        key = "reviewed-" + identity
        body = ""
        excerpts = []
        for i, length in enumerate(lengths, 1):
            passage = (phrase * ((length // len(phrase)) + 1))[:length].rstrip()
            body += "Unapproved neighboring marker. "
            low = len(body)
            body += passage
            excerpts.append(
                {
                    "excerpt_id": f"{name}-{i}",
                    "page": 1,
                    "start": low,
                    "end": len(body),
                    "text_sha": sha(passage.encode()),
                    "external_transfer": True,
                    "recipients": [principal],
                    "scope": "reviewed-synthetic-prose",
                }
            )
        artifact = name + ".txt"
        (sources / artifact).write_bytes(body.encode())
        (sources / artifact).chmod(0o600)
        url = "http://127.0.0.1/synthetic/" + key
        reviewed.append(
            {
                "approval_id": "fixture-" + name,
                "source_type": "synthetic-text",
                "source_identity": identity,
                "doi": None,
                "title": "Synthetic fixture " + name,
                "authors": "Test operator fixture",
                "year": 2026,
                "publisher": url,
                "citation_base": url,
                "license_url": CC0,
                "rights_basis": "operator-authored-synthetic-CC0",
                "license_evidence": "operator-authored-fixture",
                "artifact": artifact,
                "artifact_sha": sha(body.encode()),
                "page_count": 1,
                "normalization": SYNTH_NORMALIZER,
                "external_transfer": True,
                "recipients": [principal],
                "excerpts": excerpts,
            }
        )
    catalog = root / "catalog.json"
    catalog_sha = write_private(
        catalog,
        {
            "format": 1,
            "catalog_id": str(uuid.uuid4()),
            "revision": 1,
            "deployment": deployment,
            "reviewed_at": "2026-12-24T00:00:00Z",
            "reviewer": "synthetic-test-operator",
            "purpose": "reviewed-excerpt-external-transfer",
            "sources": reviewed,
        },
    )
    return catalog, catalog_sha, sources


@contextmanager
def isolated_database(admin, deployment, policy):
    suffix = deployment.replace("-", "")[:12]
    if policy is not None:
        db = "mcp_candidate_" + deployment.replace("-", "")
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
    else:
        # Benchmark-to-self only; no product target, marker, or L1 approval.
        db = "mcp_p1_benchmark_" + deployment.replace("-", "")
        op, reader = "mcp_p1_operator_" + suffix, "mcp_p1_reader_" + suffix
    op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE ROLE {op} LOGIN PASSWORD '{op_pw}'")
        conn.exec_driver_sql(f"CREATE ROLE {reader} LOGIN PASSWORD '{reader_pw}'")
        conn.exec_driver_sql(f"CREATE DATABASE {db} OWNER {op}")
        conn.exec_driver_sql(
            f"ALTER ROLE {reader} SET default_transaction_read_only=on"
        )

    def engine(username, password, is_reader=False):
        return create_engine(
            URL.create(
                "postgresql+psycopg",
                username=username,
                password=password,
                host="127.0.0.1",
                port=admin.url.port,
                database=db,
            ),
            hide_parameters=True,
            echo=False,
            connect_args={
                "options": "-c search_path=public -c statement_timeout=5000 -c lock_timeout=1000"
            }
            if is_reader
            else {},
        )

    bootstrap = engine(admin.url.username, admin.url.password)
    owner = engine(op, op_pw)
    read = engine(reader, reader_pw, True)
    try:
        with bootstrap.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION vector")
            conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {reader}")
            conn.exec_driver_sql(f"REVOKE ALL ON DATABASE {db} FROM PUBLIC")
            conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {db} TO {reader}")
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        if policy is not None:
            operator_metadata.create_all(owner)
            with owner.begin() as conn:
                conn.execute(
                    state.insert().values(
                        singleton=1,
                        deployment=deployment,
                        policy_sha=policy,
                        generation=0,
                    )
                )
        with owner.begin() as conn:
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}"
            )
        with read.connect() as conn:
            assert conn.scalar(text("SHOW transaction_read_only")) == "on"
            assert conn.scalar(text("SHOW statement_timeout")) == "5s"
            assert conn.scalar(text("SHOW lock_timeout")) == "1s"
        yield (
            owner,
            read,
            {"db": db, "operator": op, "reader": reader, "operator_password": op_pw},
        )
    finally:
        bootstrap.dispose()
        owner.dispose()
        read.dispose()


def import_synthetic(
    root, admin, deployment, db, catalog_path, catalog_sha, source_dir, policy
):
    """Use real product CLI only for the wholly invented approved test fixture."""
    target = root / "target.json"
    write_private(
        target,
        {
            "format": 2,
            "deployment": deployment,
            "host": "127.0.0.1",
            "port": admin.url.port,
            "database": db["db"],
            "operator": db["operator"],
            "reader": db["reader"],
            "allowed_principals": [OTHER, PRINCIPAL],
            "review_catalog_sha": catalog_sha,
        },
    )
    allowed = frozenset({PRINCIPAL, OTHER})
    catalog = ApprovalCatalog(
        catalog_path, source_dir, catalog_sha, deployment, allowed
    )
    loader = ReviewedLoader(catalog)
    additions = []
    approved = {}
    for entry in catalog.entries.values():
        row = {
            "kind": "reviewed",
            "catalog_sha": catalog_sha,
            "approval_id": entry.approval_id,
            "excerpt_id": entry.excerpt_id,
            "edition": entry.artifact_sha,
            "excerpt_sha": entry.text_sha,
            "principals": list(entry.recipients),
        }
        additions.append(row)
        decoded = loader(row, allowed)
        item = decoded.evidence
        assert item.id not in approved
        approved[item.id] = Approved(
            item, entry.approval_id, entry.excerpt_id, entry.recipients
        )
    manifest, plan = root / "manifest.json", root / "plan.json"
    manifest_sha = write_private(
        manifest,
        {
            "format": 1,
            "operation": str(uuid.uuid4()),
            "expected_generation": 0,
            "policy_sha": policy,
            "add": additions,
            "revoke": [],
            "retire": [],
            "replace": [],
        },
    )

    def cli(mode, approval=None):
        cmd = [
            sys.executable,
            "-m",
            "app.evidence.operator_cli",
            mode,
            "--target",
            str(target),
            "--manifest",
            str(manifest),
            "--plan",
            str(plan),
            "--review-catalog",
            str(catalog_path),
            "--review-catalog-sha",
            catalog_sha,
            "--pdf-dir",
            str(source_dir),
        ]
        if approval is not None:
            cmd += ["--plan-sha", approval]
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
            env={
                **os.environ,
                "PYTHONPATH": str(ROOT / "backend"),
                "MCP_OPERATOR_PASSWORD": db["operator_password"],
            },
        )
        assert proc.returncode == 0, "synthetic operator CLI failed"
        return json.loads(proc.stdout)

    planned = cli("dry-run")
    assert planned["status"] == "planned"
    applied = cli("apply", planned["plan_sha"])
    assert applied["generation"] == 1
    return approved, {
        "catalog_sha": catalog_sha,
        "manifest_sha": manifest_sha,
        "cli_calls": 2,
        "generation": 1,
        "source_mode": "synthetic-L1-H1b",
    }


class LoopbackBearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin, self.token = origin, token

    def auth_flow(self, request):
        assert str(request.url).split("?", 1)[0] == self.origin
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


@contextmanager
def wire(service, principal):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        issuer = "https://issuer.example.invalid/p1"
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        client = "registered-p1"
        subject = "p1-test-subject"
        jti = secrets.token_hex(16)
        policy = ResourcePolicy(
            issuer, endpoint, {"fixture": signer.public_key()}, frozenset({client})
        )
        verifier = VerifiedAccessTokens(
            policy,
            lambda i, s: principal if (i, s) == (issuer, subject) else None,
            lambda s, c, j: (s, c, j) == (subject, client, jti),
        )
        now = int(time.time())
        bearer = jwt.encode(
            {
                "iss": issuer,
                "aud": endpoint,
                "sub": subject,
                "client_id": client,
                "iat": now,
                "exp": now + 1800,
                "jti": jti,
                "scope": READ_SCOPE,
            },
            signer,
            algorithm="RS256",
            headers={"kid": "fixture", "typ": "at+jwt"},
        )
        server = uvicorn.Server(
            uvicorn.Config(
                protected_app(service, verifier),
                access_log=False,
                log_level="error",
                proxy_headers=False,
            )
        )
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            yield endpoint, LoopbackBearer(endpoint, bearer)
        finally:
            server.should_exit = True
            worker.join(10)
            assert not worker.is_alive()


def approved_set(owner, reader, approved, principal):
    expected = {k for k, v in approved.items() if principal in v.recipients}
    assert 1 <= len(expected) <= 500, "fixed corpus exceeds current candidate capacity"
    with owner.connect() as conn:
        assert set(conn.execute(select(exports.c.item_id)).scalars()) == set(approved)
        assert set(conn.execute(select(chunks.c.chunk_text)).scalars()) == {
            v.evidence.text for v in approved.values()
        }
        assert set(
            conn.execute(select(grants.c.principal, grants.c.item_id)).all()
        ) == {(caller, k) for k, v in approved.items() for caller in v.recipients}
    got = SQLRepository(reader).visible(principal)
    assert {v.id for v in got} == expected
    assert all(approved[v.id].evidence == v for v in got)
    return expected


async def one_method(
    service,
    principal,
    approved,
    visible,
    questions,
    method,
    *,
    hidden_probe,
    encoder_counts,
):
    results = []
    with wire(service, principal) as (endpoint, auth):
        async with (
            httpx2.AsyncClient(auth=auth, trust_env=False, timeout=20) as transport,
            Client(
                streamable_http_client(endpoint, http_client=transport),
                read_timeout_seconds=20,
            ) as sdk,
        ):
            tools = (await sdk.list_tools()).tools
            assert {t.name: set(t.input_schema["properties"]) for t in tools} == {
                "search": {"query"},
                "fetch": {"id"},
            }
            for q in questions:
                encoder_before = encoder_counts["query"]
                row = {
                    "method": method,
                    "question_id": q["id"],
                    "question_sha256": sha(q["question"].encode()),
                    "search_calls": 1,
                    "fetch_calls": 0,
                    "search_results": [],
                    "fetch_results": [],
                    "packed_evidence_ids": [],
                    "packed_excerpt_ids": [],
                    "packed_unicode_chars": 0,
                    "status": "ok",
                    "error": None,
                }
                try:
                    result = await sdk.call_tool("search", {"query": q["question"]})
                except Exception:  # noqa: BLE001 - do not emit secret-bearing tool exception strings
                    row.update(status="error", error="search_transport")
                    row["query_encoder_calls"] = (
                        encoder_counts["query"] - encoder_before
                    )
                    results.append(row)
                    continue
                row["query_encoder_calls"] = encoder_counts["query"] - encoder_before
                if result.is_error:
                    row.update(status="error", error="search_tool")
                    results.append(row)
                    continue
                hits = result.structured_content["results"]
                ids = [h["id"] for h in hits]
                assert len(ids) <= BUDGET["max_search_results"] and len(ids) == len(
                    set(ids)
                )
                assert all(key in visible for key in ids)
                row["search_results"] = [approved[key].receipt() for key in ids]
                if not hits:
                    row["status"] = "empty"
                for key, hit in zip(ids, hits, strict=True):
                    item = approved[key]
                    assert hit == item.evidence.listing()
                    row["fetch_calls"] += 1
                    try:
                        got = await sdk.call_tool("fetch", {"id": key})
                    except Exception:  # noqa: BLE001 - only generic reason enters receipt
                        row["fetch_results"].append(
                            {
                                "evidence_id": key,
                                "status": "error",
                                "error": "fetch_transport",
                            }
                        )
                        row.update(status="error", error="fetch_transport")
                        continue
                    if got.is_error:
                        row["fetch_results"].append(
                            {
                                "evidence_id": key,
                                "status": "error",
                                "error": "fetch_tool",
                            }
                        )
                        row.update(status="error", error="fetch_tool")
                        continue
                    assert got.structured_content == item.evidence.document(), (
                        "exact approved fetch mismatch"
                    )
                    count = len(got.structured_content["text"])
                    entry = item.receipt()
                    assert entry["unicode_chars"] == count
                    entry["status"] = "verified"
                    row["fetch_results"].append(entry)
                    if (
                        len(row["packed_evidence_ids"]) < BUDGET["max_packed"]
                        and row["packed_unicode_chars"] + count
                        <= BUDGET["max_packed_unicode_chars"]
                    ):
                        row["packed_evidence_ids"].append(key)
                        row["packed_excerpt_ids"].append(item.excerpt_id)
                        row["packed_unicode_chars"] += count
                assert row["fetch_calls"] <= BUDGET["max_fetches"]
                results.append(row)
            if hidden_probe:
                missing = await sdk.call_tool("fetch", {"id": "ev1_" + "0" * 64})
                hidden = await sdk.call_tool("fetch", {"id": hidden_probe})
                assert (
                    missing.is_error
                    and hidden.is_error
                    and missing.content == hidden.content
                )
    return results


def ranking_run(owner, reader, approved, questions, model_dir, *, principal, probe):
    visible = approved_set(owner, reader, approved, principal)
    encoder = None
    methods = ("bm25",)
    calls = {"index": 0, "query": 0}
    if model_dir is not None:
        encoder = LocalONNXEncoder(model_dir)
        methods = ("bm25", "dense", "hybrid")

        def encode_excerpt(body):
            calls["index"] += 1
            return encoder.encode_query(body)

        for key in sorted(visible):
            assert index_approved_excerpt(
                owner, principal, key, PROFILE, encode_excerpt
            )
        assert calls["index"] == len(visible)
    rows = []
    for method in methods:
        rank = None
        if method != "bm25":

            def encode_query(query):
                calls["query"] += 1
                return encoder.encode_query(query)

            rank = scoped_excerpt_ranker(reader, PROFILE, encode_query)
        service = SafeEvidenceService(
            SQLRepository(reader), scoped_dense=rank, retrieval_mode=method
        )
        rows.extend(
            asyncio.run(
                one_method(
                    service,
                    principal,
                    approved,
                    visible,
                    questions,
                    method,
                    hidden_probe=probe,
                    encoder_counts=calls,
                )
            )
        )
    return {
        "methods": list(methods),
        "budget": BUDGET,
        "rows": rows,
        "eligible_count": len(visible),
        "catalog_count": len(approved),
        "protected_sdk": True,
        "reader_read_only": True,
        "exact_fetch_verified": all(r["status"] != "error" for r in rows),
        "encoder": None
        if encoder is None
        else {
            "model_id": PROFILE.model_id,
            "revision": PROFILE.revision,
            "dimension": PROFILE.dimension,
            "max_tokens": 128,
            "provider": "CPUExecutionProvider",
            "calls": calls,
        },
        "external_ai_hosts": 0,
        "generation_calls": 0,
    }


def run_synthetic(args):
    deployment = str(uuid.uuid4())
    with (
        tempfile.TemporaryDirectory(
            prefix="p1-synthetic-", dir=args.scratch.resolve()
        ) as tmp,
        pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as admin,
    ):
        root = Path(tmp)
        catalog, catalog_sha, source_dir = synthetic_catalog(root, deployment)
        policy = sha(
            canonical(["operator-policy-v2", sorted([PRINCIPAL, OTHER]), catalog_sha])
        )
        with isolated_database(admin, deployment, policy) as (owner, reader, db):
            approved, import_receipt = import_synthetic(
                root, admin, deployment, db, catalog, catalog_sha, source_dir, policy
            )
            foreign = next(k for k, v in approved.items() if v.recipients == (OTHER,))
            receipt = ranking_run(
                owner,
                reader,
                approved,
                SYNTH_QUESTIONS,
                args.model_dir,
                principal=PRINCIPAL,
                probe=foreign,
            )
            assert all(r["status"] != "error" for r in receipt["rows"])
            for method in receipt["methods"]:
                selected = {
                    r["question_id"]: r
                    for r in receipt["rows"]
                    if r["method"] == method
                }
                assert selected["S03"]["status"] == "empty"
                assert len(selected["S01"]["search_results"]) == 5
                assert len(selected["S02"]["search_results"]) == 5
            lexical = {
                r["question_id"]: r for r in receipt["rows"] if r["method"] == "bm25"
            }
            assert any(
                x["unicode_chars"] > 2400 for x in lexical["S01"]["search_results"]
            )
            assert len(lexical["S01"]["packed_evidence_ids"]) < 3
            assert len(lexical["S02"]["packed_evidence_ids"]) == 3
            receipt.update(import_receipt)
            receipt["synthetic_caps_exercised"] = True
            receipt["hidden_fetch_indistinguishable"] = True
            receipt["question_set_sha256"] = sha(canonical(SYNTH_QUESTIONS))
            with owner.connect() as conn:
                receipt["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    receipt["private_cluster_stopped"] = True
    return receipt


def _verified_bytes(path, key):
    data = path.read_bytes()
    assert sha(data) == P1_PINS[key], "frozen input differs"
    return data


def _jsonl(raw):
    return [
        json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()
    ]


def _normalize(text_value):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text_value)
        ).split()
    )


def benchmark_inputs(args):
    """Independently match exact benchmark-only rows to their pinned PDFs; no qrels."""
    import pypdf

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    assert pypdf.__version__ == "6.21.4"
    scope = json.loads(_verified_bytes(args.scopes, "scopes"))
    manifest = json.loads(_verified_bytes(args.manifest, "manifest"))
    metadata = _jsonl(_verified_bytes(args.metadata, "metadata"))
    rows = _jsonl(_verified_bytes(args.corpus, "private_corpus"))
    historic = _jsonl(_verified_bytes(args.historic_corpus, "historic"))
    questions = _jsonl(_verified_bytes(args.questions, "questions"))
    assert manifest["external_transfer_authorization"] is False
    assert manifest["production_permissions_changed"] is False
    assert manifest["scope"] == "p1-five-pinned"
    assert manifest["final_spans"] == len(rows) == len(metadata) == 315
    assert manifest["source_counts"] == P1_COUNTS
    assert manifest["final_metadata_sha256"] == P1_PINS["metadata"]
    assert manifest["final_private_sha256"] == P1_PINS["private_corpus"]
    assert manifest["historic_private_sha256"] == P1_PINS["historic"]
    assert manifest["frozen_inputs"]["scopes.json"] == P1_PINS["scopes"]
    assert manifest["frozen_inputs"]["questions.jsonl"] == P1_PINS["questions"]
    assert scope["questions_sha256"] == P1_PINS["questions"]
    assert scope["source_count"] == 5
    assert len(questions) == len({q["id"] for q in questions}) == 12
    assert all(
        set(q) == {"id", "question"}
        and isinstance(q["id"], str)
        and isinstance(q["question"], str)
        and 1 <= len(q["question"].strip()) <= 512
        for q in questions
    )
    assert len({r["id"] for r in rows}) == 315
    assert Counter(r["paper"] for r in rows) == P1_COUNTS
    assert {r["id"]: r for r in rows if r["paper"] != "offload"} == {
        r["id"]: r for r in historic
    }
    assert len(historic) == 265
    assert [{k: v for k, v in r.items() if k != "text"} for r in rows] == metadata

    sources = {s["key"]: s for s in scope["sources"]}
    assert set(sources) == set(P1_COUNTS)
    assert {name: s["edition"] for name, s in sources.items()} == manifest[
        "source_pdf_sha256"
    ]
    # Preserve E3 identity construction for its 265 historical rows, including its
    # original author punctuation/attribution recipe rather than changing tie IDs.
    e2 = json.loads((ROOT / "evaluation/mcp_licensed_smoke/manifest.json").read_text())
    e3 = json.loads(
        (ROOT / "evaluation/mcp_multisource_retrieval/frozen/sources.json").read_text()
    )
    previous = {r["key"]: r for r in e2["articles"] + e3["articles"]}
    authors = {
        key: (previous[key]["authors"], previous[key]["year"]) for key in previous
    }
    authors["offload"] = (
        sources["offload"]["authors"],
        int(sources["offload"]["published"][:4]),
    )
    assert set(authors) == set(sources)
    cache = {}
    for key, source in sources.items():
        # Path is from exact independently frozen source metadata, not an input query.
        path = (ROOT / source["pdf_path"]).resolve(strict=True)
        assert sha(path.read_bytes()) == source["edition"]
        assert source["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        pdf = pypdf.PdfReader(path)
        assert len(pdf.pages) == source["pages"]
        for page in sorted({r["page"] for r in rows if r["paper"] == key}):
            assert 1 <= page <= source["pages"]
            cache[key, page] = _normalize(pdf.pages[page - 1].extract_text())

    offsets = defaultdict(list)
    approved = {}
    for row in rows:
        key, page, low, high = (
            row["paper"],
            row["page"],
            row["start_char"],
            row["end_char"],
        )
        source = sources[key]
        assert row["source_key"] == key
        assert row["edition"] == source["edition"] and row["doi"] == source["doi"]
        assert (
            row["title"] == source["title"] and row["publisher"] == source["publisher"]
        )
        assert row["license_url"] == source["license_url"]
        assert row["locator"] == row["loc"] == f"p{page}:{low}-{high}"
        assert page == row["pdf_page"] and 0 <= low < high <= len(cache[key, page])
        assert all(high <= a or low >= b for a, b in offsets[key, page])
        offsets[key, page].append((low, high))
        exact = cache[key, page][low:high]
        assert exact == row["text"] and sha(exact.encode()) == row["sha256"]
        assert row["url"] == source["publisher"] + "/pdf#page=" + str(page)
        author, year = authors[key]
        item = Evidence(
            key,
            row["edition"],
            row["locator"],
            row["title"],
            exact,
            row["url"],
            page,
            row["doi"],
            None,
            f"{author} ({year}); excerpt normalized from the publisher PDF",
            row["license_url"],
        )
        assert item.id not in approved
        # No actual human approval was given. The corpus's ID is retained for blind join.
        approved[item.id] = Approved(item, None, row["id"], (BENCHMARK_PRINCIPAL,))
    assert (
        len(approved) == 315 and len({a.excerpt_id for a in approved.values()}) == 315
    )
    return approved, sources, questions


def index_benchmark(owner, approved, sources):
    """Direct E3-style fixture import in private benchmark-only DB, not L1 approval."""
    with owner.begin() as conn:
        for key, source in sources.items():
            conn.execute(
                insert(papers),
                {
                    "document_id": key,
                    "title": source["title"],
                    "source_filename": key + ".pdf",
                    "content_hash": source["edition"],
                    "doi": source["doi"],
                    "page_count": source["pages"],
                    "rights_status": "benchmark_to_self_agent_screened_only",
                },
            )
        for serial, entry in enumerate(
            sorted(approved.values(), key=lambda a: a.excerpt_id)
        ):
            item = entry.evidence
            chunk_id = f"p1x{serial:04d}"
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": chunk_id,
                    "document_id": item.source,
                    "chunk_index": serial,
                    "chunk_text": item.text,
                    "pdf_page_index": item.page - 1,
                    "pdf_page_number": item.page,
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": item.source,
                    "document_hash": item.edition,
                    "chunk_id": chunk_id,
                    "start_char": 0,
                    "char_count": len(item.text),
                    "source_key": item.source,
                    "edition": item.edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": item.doi,
                    "isbn": None,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    # This field opens only the isolated authorized loopback reader path.
                    # It is NOT a consent claim for actual third-party platform transfer.
                    "external_transfer": True,
                },
            )
            conn.execute(
                insert(grants), {"principal": BENCHMARK_PRINCIPAL, "item_id": item.id}
            )


def run_benchmark(args):
    assert args.model_dir is not None, (
        "three fixed real conditions require approved encoder"
    )
    approved, sources, questions = benchmark_inputs(args)
    deployment = str(uuid.uuid4())
    with (
        pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as admin,
        isolated_database(admin, deployment, None) as (owner, reader, _),
    ):
        index_benchmark(owner, approved, sources)
        result = ranking_run(
            owner,
            reader,
            approved,
            questions,
            args.model_dir,
            principal=BENCHMARK_PRINCIPAL,
            probe=None,
        )
        assert result["methods"] == ["bm25", "dense", "hybrid"]
        assert len(result["rows"]) == 36 and result["eligible_count"] == 315
        with owner.connect() as conn:
            result["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    result.update(
        {
            "private_cluster_stopped": True,
            "source_mode": "E3-style benchmark-to-self only",
            "external_transfer_authorization": False,
            "production_permissions_changed": False,
            "human_review_or_l1_approval": False,
            "frozen_input_sha256": P1_PINS,
            "question_set_sha256": P1_PINS["questions"],
            "source_counts": P1_COUNTS,
            "pdf_sha256": {k: s["edition"] for k, s in sources.items()},
            "fresh_pdf_and_all_offsets_verified": True,
            "historic_265_rows_unchanged": True,
            "reader_principal": BENCHMARK_PRINCIPAL,
            "authorization_fixture": "ephemeral signed bearer, official protected SDK; no real IdP",
            "qrels_access": False,
            "ranking_receipt_only": True,
        }
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--synthetic", action="store_true")
    modes.add_argument("--benchmark", action="store_true")
    for flag in ("pg-bin", "scratch", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--encoder-site-packages", type=Path)
    for flag in (
        "scopes",
        "manifest",
        "metadata",
        "corpus",
        "historic-corpus",
        "questions",
    ):
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    if args.encoder_site_packages is not None:
        assert args.model_dir is not None
        # Existing independently approved model dependency environment only;
        # append after SDK dependencies, never download or change either environment.
        packages = args.encoder_site_packages.resolve(strict=True)
        assert packages.is_dir() and packages.name == "site-packages"
        sys.path.append(str(packages))
    if args.model_dir is not None:
        assert {p: version(p) for p in ("numpy", "onnxruntime", "tokenizers")} == {
            "numpy": "2.2.6",
            "onnxruntime": "1.24.2",
            "tokenizers": "0.22.2",
        }
    assert hashlib.sha256(PROTOCOL.read_bytes()).hexdigest() == PROTOCOL_SHA
    if args.benchmark:
        assert all(
            getattr(args, flag) is not None
            for flag in (
                "scopes",
                "manifest",
                "metadata",
                "corpus",
                "historic_corpus",
                "questions",
            )
        )
        result = run_benchmark(args)
    else:
        result = run_synthetic(args)
    result["protocol_sha256"] = PROTOCOL_SHA
    result["versions"] = {
        p: version(p) for p in ("mcp", "httpx2", "SQLAlchemy", "psycopg")
    }
    result["implementation_sha256"] = {
        n: sha((ROOT / "backend/app/evidence" / n).read_bytes())
        for n in (
            "identifiers.py",
            "service.py",
            "sql_repository.py",
            "mcp_adapter.py",
            "onnx_encoder.py",
            "excerpt_embeddings.py",
        )
    }
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(
        f"P1 receipt recorded; {len(result['rows'])} method/question rows, zero generation."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - no source/credential-bearing exception payload
        import traceback

        location = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"P1 runner failed: {type(exc).__name__} at line {location.lineno}"
        ) from None
