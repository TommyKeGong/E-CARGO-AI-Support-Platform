"""Protected official MCP depth diagnosis; synthetic default, real bank only with frozen question SHA."""

from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import importlib.util
import json
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import httpx2
import jwt
import uvicorn
from app.evidence import candidate_runtime as runtime
from app.evidence.excerpt_embeddings import (
    index_approved_excerpt,
    provision_excerpt_store,
    vectors,
)
from app.evidence.identifiers import GUIDANCE, IdentifierGuidance
from app.evidence.onnx_encoder import PROFILE, LocalONNXEncoder
from app.evidence.operator_input import unique_pairs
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
from bank import BANK_SHA, Entry, load_bank
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from diagnostic import DEPTHS, diagnostic_candidates, validate_rank_copy
from mcp import Client
from sqlalchemy import create_engine, delete, insert, select, text, update

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "depth_native_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)
METHODS = ("bm25", "dense", "hybrid")
PRINCIPAL = "p2-local-benchmark-reader"
OTHER = "p2-other"
T2_QUERY_SHA = "8b388ab1853f3a664dfec41da1239aa697476ae44613c34b8f854e3bdfb63c12"
T2_PROTOCOL_SHA = "47d48303205d2f48954fcc0e12b610be2aebf503005d54ae54c76a970a32be7a"
BUDGET = {
    "max_search_results": 5,
    "max_fetches": 5,
    "max_packed": 3,
    "max_packed_unicode_chars": 2400,
}
SYNTH_QUERIES = [
    {"id": "S01", "question": "project assignment resource scheduling common"},
    {"id": "S02", "question": "project role allocation planning common"},
    {"id": "S03", "question": "10.5555/depth-a project assignment"},
    {"id": "S04", "question": "10.5555/depth-unseen"},
    {"id": "S05", "question": "zzunmatchedtoken"},
    {"id": "S06", "question": "Compare 10.5555/depth-a and 10.5555/depth-b"},
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_queries(path: Path, expected: str):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Explicit frozen question SHA required")
    raw = path.read_bytes()
    if len(raw) > 1_000_000 or sha(raw) != expected:
        raise ValueError("Frozen query-only file mismatch")
    rows = [
        json.loads(line, object_pairs_hook=unique_pairs)
        for line in raw.splitlines()
        if line.strip()
    ]
    if not 1 <= len(rows) <= 200:
        raise ValueError("Query count bound")
    ids = set()
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"id", "question"}
            or not isinstance(row["id"], str)
            or not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", row["id"])
            or row["id"] in ids
            or not isinstance(row["question"], str)
            or not 1 <= len(row["question"].strip()) <= 512
            or len(row["question"]) > 512
        ):
            raise ValueError("Only unique id/question records accepted")
        ids.add(row["id"])
    return rows


def insert_bank(
    owner,
    entries,
    scope,
    *,
    partial_ids=frozenset(),
    withdrawn_ids=frozenset(),
    stale_ids=frozenset(),
):
    Base.metadata.create_all(owner)
    manifest_metadata.create_all(owner)
    provision_excerpt_store(owner)
    seen = {}
    with owner.begin() as conn:
        for i, entry in enumerate(sorted(entries.values(), key=lambda x: x.excerpt_id)):
            item = entry.evidence
            source = item.source
            if source not in seen:
                seen[source] = item.edition
                conn.execute(
                    insert(papers),
                    {
                        "document_id": source,
                        "source_filename": source + ".local-fixture",
                        "title": item.title,
                        "content_hash": item.edition,
                        "doi": item.doi,
                        "page_count": entry.page_count,
                    },
                )
            if seen[source] != item.edition:
                raise ValueError("Ambiguous source edition")
            chunk_id = f"depth-x{i:04d}"
            prefix = "HIDDEN_NEIGHBOR_PRE " if item.id in partial_ids else ""
            suffix = " HIDDEN_NEIGHBOR_POST" if prefix else ""
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": chunk_id,
                    "document_id": source,
                    "chunk_index": i,
                    "chunk_text": prefix + item.text + suffix,
                    "pdf_page_index": item.page - 1,
                    "pdf_page_number": item.page,
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": source,
                    "document_hash": "f" * 64 if item.id in stale_ids else item.edition,
                    "chunk_id": chunk_id,
                    "start_char": len(prefix),
                    "char_count": len(item.text),
                    "source_key": source,
                    "edition": item.edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": item.doi,
                    "isbn": item.isbn,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": item.id not in withdrawn_ids,
                },
            )
            conn.execute(
                insert(grants), {"principal": scope[item.id], "item_id": item.id}
            )


def synthetic(owner):
    entries = {}
    scope = {}
    lookup = {}
    for i in range(26):
        key = "depth-a" if i < 13 else "depth-b"
        edition = sha(key.encode())
        body = (
            f"Fictional common project role assignment planning resource scheduling task. Case {i} "
            + (
                "staff qualification capacity "
                if i % 2
                else "resource assignment project planning "
            )
            * (1 + i % 4)
        )
        item = Evidence(
            key,
            edition,
            f"p1:{i}",
            "Fictional depth " + key,
            body,
            f"https://example.invalid/{key}#page=1",
            1,
            f"10.5555/{key}",
            None,
            "Invented synthetic fixture",
            "https://example.invalid/synthetic-license",
        )
        entries[item.id] = Entry(item, f"SYN-{i:02}", 1)
        scope[item.id] = PRINCIPAL
        lookup[f"row{i}"] = item.id
    for key in ("private", "withdrawn", "stale"):
        source = f"depth-{key}"
        item = Evidence(
            source,
            sha(source.encode()),
            "p1:1",
            "Fictional withheld fixture",
            "HIDDEN_SENTINEL project assignment resource scheduling common " * 4,
            f"https://example.invalid/{source}#page=1",
            1,
            f"10.5555/{source}",
            None,
            "Invented synthetic fixture",
            "https://example.invalid/synthetic-license",
        )
        entries[item.id] = Entry(item, f"SYN-{key}", 1)
        scope[item.id] = OTHER if key == "private" else PRINCIPAL
        lookup[key] = item.id
    insert_bank(
        owner,
        entries,
        scope,
        partial_ids={lookup["row1"]},
        withdrawn_ids={lookup["withdrawn"]},
        stale_ids={lookup["stale"]},
    )
    return entries, scope, lookup


def reader_dsn(owner):
    role = "mcp_depth_reader"
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        conn.exec_driver_sql(
            f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {role}"
        )
        conn.exec_driver_sql(f"ALTER ROLE {role} SET default_transaction_read_only=on")
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {role}")
    return role, owner.url.set(username=role, password=password).render_as_string(
        hide_password=False
    )


def private_write(path, obj):
    path.write_text(json.dumps(obj) + "\n", encoding="utf-8")
    path.chmod(0o600)


class LocalBearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin = origin
        self.token = token

    def auth_flow(self, request):
        if not str(request.url).startswith(self.origin + "/"):
            raise RuntimeError("Fixture bearer cannot leave loopback origin")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


@contextmanager
def protected_wire(work, mode, role, dsn, model_dir):
    """Actual candidate factory; capture delegates unchanged and adds no route/tool."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        resource = origin + "/mcp"
        issuer = "https://issuer.example.invalid/depth-test"
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = work / "public.pem"
        public.write_bytes(
            signer.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        public.chmod(0o600)
        now = int(time.time())
        subjects = {"one": PRINCIPAL, "two": OTHER}
        records = [
            {
                "subject": sub,
                "client_id": "depth-test-client",
                "jti": secrets.token_hex(16),
                "expires_at": now + 1800,
            }
            for sub in subjects
        ]
        registry = work / "registry.json"
        private_write(registry, {"subjects": subjects, "active_tokens": records})
        config = {
            "issuer": issuer,
            "resource": resource,
            "public_keys": {"depth-kid": public.name},
            "clients": ["depth-test-client"],
            "registry": registry.name,
            "db_role": role,
            "retrieval_mode": mode,
        }
        if mode != "bm25":
            config.update(
                model_dir=str(model_dir),
                model_id=PROFILE.model_id,
                model_revision=PROFILE.revision,
            )
        config_path = work / "candidate.json"
        private_write(config_path, config)

        def sign(i, scope="evidence:read", exp=now + 1500, subject=None):
            rec = records[i]
            return jwt.encode(
                {
                    "iss": issuer,
                    "aud": resource,
                    "sub": subject or rec["subject"],
                    "iat": now - 2,
                    "exp": exp,
                    "jti": rec["jti"],
                    "client_id": rec["client_id"],
                    "scope": scope,
                },
                signer,
                algorithm="RS256",
                headers={"kid": "depth-kid", "typ": "at+jwt"},
            )

        tokens = {
            "one": sign(0),
            "two": sign(1),
            "expired": sign(0, exp=now - 1),
            "unknown": sign(0, subject="unknown"),
            "no_scope": sign(0, scope=""),
        }
        captured = {}
        real_factory = runtime.protected_app

        def capture(service, verifier, **kwargs):
            captured.update(service=service, verifier=verifier)
            return real_factory(service, verifier, **kwargs)

        start = time.perf_counter()
        # Only the isolated fixture DSN is used; factory is restored before server runs.
        with (
            patch.dict(os.environ, {"ECARGO_MCP_DATABASE_URL": dsn}),
            patch.object(runtime, "protected_app", capture),
        ):
            app = runtime.build_candidate(config_path)
        build_ms = 1000 * (time.perf_counter() - start)
        service = captured["service"]
        verifier = captured["verifier"]
        assert service.search.__func__ is runtime.SafeEvidenceService.search
        assert service.retrieval_mode == mode and service.repository.max_visible == 500
        srv = uvicorn.Server(
            uvicorn.Config(
                app, access_log=False, log_level="error", proxy_headers=False
            )
        )
        th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        th.start()
        try:
            for _ in range(240):
                if srv.started:
                    break
                time.sleep(0.025)
            assert srv.started
            yield origin, service, verifier, tokens, registry, build_ms
        finally:
            srv.should_exit = True
            th.join(15)
            assert not th.is_alive()
            captured.clear()


async def negative_auth(origin, service, verifier, tokens):
    q = SYNTH_QUERIES[0]["question"]
    for key in ("expired", "unknown", "no_scope"):
        try:
            await diagnostic_candidates(service, verifier, tokens[key], q)
        except PermissionError:
            pass
        else:
            raise AssertionError("Diagnostic accepted unavailable authority")
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {
        "accept": "application/json, text/event-stream",
        "content-type": "application/json",
    }
    async with httpx2.AsyncClient(
        timeout=10, trust_env=False, follow_redirects=False
    ) as http:
        statuses = {}
        for key in ("anonymous", "expired", "unknown", "no_scope"):
            h = dict(headers)
            if key != "anonymous":
                h["Authorization"] = "Bearer " + tokens[key]
            result = await http.post(origin + "/mcp", headers=h, json=payload)
            assert result.status_code in (401, 403)
            statuses[key] = result.status_code
    return statuses


async def compare_query(client, service, verifier, token, entry, entries):
    q = entry["question"]
    diagnostic_start = time.perf_counter()
    try:
        prefixes, checks = await diagnostic_candidates(service, verifier, token, q)
        diagnostic_guidance = False
    except IdentifierGuidance:
        prefixes = {str(x): [] for x in DEPTHS}
        checks = 0
        diagnostic_guidance = True
    diagnostic_ms = round(1000 * (time.perf_counter() - diagnostic_start), 3)
    started = time.perf_counter()
    wire = await client.call_tool("search", {"query": q})
    wire_ms = round(1000 * (time.perf_counter() - started), 3)
    row = {
        "id": entry["id"],
        "query_sha256": sha(q.encode()),
        "depth_ids": prefixes,
        "depth_excerpt_ids": {
            k: [entries[i].excerpt_id for i in ids] for k, ids in prefixes.items()
        },
        "diagnostic_candidate_rechecks": checks,
        "diagnostic_ms_including_rechecks": diagnostic_ms,
        "public_search_calls": 1,
        "public_search_ms": wire_ms,
        "public_fetch_calls": 0,
        "public_fetch_ms": [],
        "public_top5_ids": [],
        "public_packed_ids": [],
        "public_packed_chars": 0,
    }
    if diagnostic_guidance:
        assert wire.is_error and any(
            GUIDANCE in getattr(x, "text", "") for x in wire.content
        )
        row.update(status="fixed_guidance", exact_public_top5=True)
        return row
    if wire.is_error:
        raise AssertionError("Unexpected public tool error")
    listed = wire.structured_content["results"]
    ids = [x["id"] for x in listed]
    assert len(ids) <= 5 and ids == prefixes["5"]
    assert prefixes["5"] == prefixes["10"][:5] and prefixes["10"] == prefixes["20"][:10]
    for item_id, record in zip(ids, listed, strict=True):
        expected = entries[item_id].evidence
        assert expected.listing() == record
        start = time.perf_counter()
        got = await client.call_tool("fetch", {"id": item_id})
        row["public_fetch_ms"].append(round(1000 * (time.perf_counter() - start), 3))
        row["public_fetch_calls"] += 1
        assert not got.is_error
        doc = got.structured_content
        want = expected.document()
        want["metadata"]["receipt_url"] = (
            verifier.policy.resource + "/receipts/" + item_id
        )
        assert doc == want and "HIDDEN_NEIGHBOR_" not in doc["text"]
        length = len(doc["text"])
        if (
            len(row["public_packed_ids"]) < 3
            and row["public_packed_chars"] + length <= 2400
        ):
            row["public_packed_ids"].append(item_id)
            row["public_packed_chars"] += length
    assert row["public_fetch_calls"] <= 5
    row.update(
        status="ok" if ids else "empty", exact_public_top5=True, public_top5_ids=ids
    )
    return row


async def run_mode(
    origin, service, verifier, tokens, registry, entries, queries, owner, lookup
):
    auth = await negative_auth(origin, service, verifier, tokens)
    rows = []
    control_cost = {
        "discovery_calls": 1,
        "public_auth_http_calls": 4,
        "diagnostic_auth_denials": 3,
        "revocation_search_calls": 0,
        "revocation_fetch_calls": 0,
        "revocation_diagnostic_rechecks": 0,
    }
    async with Client(
        origin + "/mcp",
        auth=LocalBearer(origin, tokens["one"]),
        read_timeout_seconds=30,
    ) as c:
        tools = await c.list_tools()
        assert {t.name for t in tools.tools} == {"search", "fetch"}
        assert {t.name: set(t.input_schema["properties"]) for t in tools.tools} == {
            "search": {"query"},
            "fetch": {"id"},
        }
        for q in queries:
            rows.append(
                await compare_query(c, service, verifier, tokens["one"], q, entries)
            )
        if lookup:
            forbidden = {lookup[k] for k in ("private", "withdrawn", "stale")}
            assert all(not forbidden.intersection(r["depth_ids"]["20"]) for r in rows)
            assert len(rows[0]["depth_ids"]["20"]) == 20
            if service.retrieval_mode == "dense":
                # Invalid text digest and missing vector are still lexical-eligible,
                # but cannot affect genuine dense rankings.
                assert all(
                    not {lookup["row2"], lookup["row3"]}.intersection(
                        r["depth_ids"]["20"]
                    )
                    for r in rows
                )
            # Exact revoked item was initially visible; after H1 grant removal,
            # neither public fetch nor a fresh internal candidate ranking may show it.
            key = rows[0]["public_top5_ids"][0]
            with owner.begin() as conn:
                conn.execute(
                    delete(grants).where(
                        grants.c.principal == PRINCIPAL, grants.c.item_id == key
                    )
                )
            try:
                denied = await c.call_tool("fetch", {"id": key})
                assert denied.is_error
                fresh = await compare_query(
                    c, service, verifier, tokens["one"], queries[0], entries
                )
                assert key not in fresh["depth_ids"]["20"]
                control_cost["revocation_search_calls"] = fresh["public_search_calls"]
                control_cost["revocation_fetch_calls"] = fresh["public_fetch_calls"] + 1
                control_cost["revocation_diagnostic_rechecks"] = fresh[
                    "diagnostic_candidate_rechecks"
                ]
            finally:
                with owner.begin() as conn:
                    conn.execute(
                        insert(grants), {"principal": PRINCIPAL, "item_id": key}
                    )
                # Cache trigger removes vector on withdrawal; restore the fixture only
                # after this protected worker is stopped, outside this function.
            revoked = key
        else:
            revoked = None
        # Second reader fresh token has no access to reader A. Synthetic B has
        # exactly one separately granted item; real benchmark B has no grants.
        async with Client(
            origin + "/mcp",
            auth=LocalBearer(origin, tokens["two"]),
            read_timeout_seconds=30,
        ) as b:
            other = await compare_query(
                b,
                service,
                verifier,
                tokens["two"],
                {"id": "B-control", "question": SYNTH_QUERIES[0]["question"]},
                entries,
            )
            if lookup:
                assert other["depth_ids"]["20"] == [lookup["private"]]
            else:
                assert other["depth_ids"]["20"] == []
        control_cost.update(
            other_search_calls=other["public_search_calls"],
            other_fetch_calls=other["public_fetch_calls"],
            other_diagnostic_rechecks=other["diagnostic_candidate_rechecks"],
        )
        snapshot = json.loads(registry.read_text())
        snapshot["active_tokens"] = [
            t for t in snapshot["active_tokens"] if t["subject"] != "one"
        ]
        private_write(registry, snapshot)
        try:
            await diagnostic_candidates(
                service, verifier, tokens["one"], SYNTH_QUERIES[0]["question"]
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("Revoked token accepted")
        async with httpx2.AsyncClient(
            timeout=10, trust_env=False, follow_redirects=False
        ) as http:
            rejected = await http.post(
                origin + "/mcp",
                json={"jsonrpc": "2.0", "id": 10, "method": "tools/list"},
                headers={
                    "accept": "application/json, text/event-stream",
                    "content-type": "application/json",
                    "Authorization": "Bearer " + tokens["one"],
                },
            )
            assert rejected.status_code == 401
        control_cost["revoked_token_public_http_calls"] = 1
        control_cost["revoked_token_diagnostic_denials"] = 1
    return rows, auth, revoked, control_cost


def run(args):
    assert os.environ.get("PYTHONHASHSEED") == "0"
    validate_rank_copy()
    if args.real:
        if args.queries is None or args.query_sha != T2_QUERY_SHA:
            raise ValueError("Exact T2 frozen query-only SHA required")
        if not all(
            isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
            for v in (args.qrel_freeze_sha, args.matrix_freeze_sha)
        ):
            raise ValueError(
                "Parent review gates required (hashes only; never read labels)"
            )
        queries = load_queries(args.queries, args.query_sha)
        if len(queries) != 14:
            raise ValueError("Exact T2 frozen question count required")
        entries = load_bank()
        scope = {i: PRINCIPAL for i in entries}
    else:
        if any(
            v is not None
            for v in (
                args.queries,
                args.query_sha,
                args.qrel_freeze_sha,
                args.matrix_freeze_sha,
            )
        ):
            raise ValueError("Synthetic uses fixed invented queries only")
        queries = SYNTH_QUERIES
    result = {
        "scope": "isolated benchmark-to-self; no human approval/external transfer or deployment",
        "real_bank": args.real,
        "bank_sha": BANK_SHA if args.real else None,
        "query_only_sha": args.query_sha,
        "protocol_sha": T2_PROTOCOL_SHA if args.real else None,
        "qrel_freeze_sha_from_parent": args.qrel_freeze_sha,
        "matrix_freeze_sha_from_parent": args.matrix_freeze_sha,
        "methods": METHODS,
        "depths": DEPTHS,
        "public_budget": BUDGET,
        "search_source_sha": validate_rank_copy(),
        "qrels_access": False,
        "scoring": False,
        "generation_calls": 0,
        "external_ai_hosts": 0,
        "rows": [],
        "mode_receipts": [],
    }
    with (
        tempfile.TemporaryDirectory(prefix="depth-", dir=args.scratch) as td,
        pg.private_cluster(args.pg_bin, args.scratch) as owner,
    ):
        work = Path(td)
        if args.real:
            insert_bank(owner, entries, scope)
            lookup = None
        else:
            entries, scope, lookup = synthetic(owner)
        with owner.connect() as conn:
            result["pg"] = conn.scalar(text("SHOW server_version"))
            result["pgvector"] = conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            )
        role, dsn = reader_dsn(owner)
        reader = create_engine(dsn, hide_parameters=True)
        try:
            assert len(SQLRepository(reader).visible(PRINCIPAL)) == (
                384 if args.real else 26
            )
            encoder = LocalONNXEncoder(args.model_dir)
            index_start = time.perf_counter()
            calls = 0

            def encode(body):
                nonlocal calls
                calls += 1
                return encoder.encode_query(body)

            indexed = {}
            for i, entry in sorted(entries.items()):
                ok = index_approved_excerpt(owner, scope[i], i, PROFILE, encode)
                indexed[i] = ok
            if lookup:
                assert not indexed[lookup["stale"]] and not indexed[lookup["withdrawn"]]
                assert indexed[lookup["private"]]
                with owner.begin() as conn:
                    conn.execute(
                        update(vectors)
                        .where(vectors.c.item_id == lookup["row2"])
                        .values(text_sha256="f" * 64)
                    )
                    conn.execute(
                        delete(vectors).where(vectors.c.item_id == lookup["row3"])
                    )
            assert calls == sum(indexed.values())
            result["initial_real_encoder_index_calls"] = calls
            result["index_ms"] = round(1000 * (time.perf_counter() - index_start), 3)
            # Save only a genuine, bounded vector per potential synthetic revocation
            # so restoring the fixture between modes does not reload a second model.
            restore_vectors = {}
            if lookup:
                with owner.connect() as conn:
                    restore_vectors = {
                        r["item_id"]: dict(r)
                        for r in conn.execute(
                            select(vectors).where(vectors.c.principal == PRINCIPAL)
                        ).mappings()
                    }
            del encode
            encoder = None
            gc.collect()
            for mode in METHODS:
                mode_dir = work / mode
                mode_dir.mkdir()
                with protected_wire(mode_dir, mode, role, dsn, args.model_dir) as (
                    origin,
                    service,
                    verifier,
                    tokens,
                    registry,
                    build_ms,
                ):
                    rows, auth, revoked, control_cost = asyncio.run(
                        run_mode(
                            origin,
                            service,
                            verifier,
                            tokens,
                            registry,
                            entries,
                            queries,
                            owner,
                            lookup,
                        )
                    )
                    for row in rows:
                        row["method"] = mode
                    result["rows"].extend(rows)
                    result["mode_receipts"].append(
                        {
                            "method": mode,
                            "build_ms": round(build_ms, 3),
                            "public_auth_negative_status": auth,
                            "diagnostic_auth_negatives": 3,
                            "unchanged_public_top5": all(
                                r["exact_public_top5"] for r in rows
                            ),
                            "revoked_active_token_denied": True,
                            "revoked_grant_recheck": bool(revoked),
                            "other_principal_checked": True,
                            "public_tool_schema_unchanged": True,
                            "control_cost_excluded_from_main": control_cost,
                        }
                    )
                if revoked is not None and revoked in restore_vectors:
                    # Restore the entire exact synthetic vector fixture record,
                    # including deliberately bad digest controls. No simulated
                    # embedding or new ranking is introduced.
                    with owner.begin() as conn:
                        conn.execute(insert(vectors), restore_vectors[revoked])
                del service, verifier
                gc.collect()
            result["approved_a_items"] = len(SQLRepository(reader).visible(PRINCIPAL))
        finally:
            reader.dispose()
    result["private_cluster_stopped"] = True
    result["public_search_calls"] = sum(
        r["public_search_calls"] for r in result["rows"]
    )
    result["public_fetch_calls"] = sum(r["public_fetch_calls"] for r in result["rows"])
    result["diagnostic_candidate_rechecks"] = sum(
        r["diagnostic_candidate_rechecks"] for r in result["rows"]
    )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--synthetic", action="store_true")
    choice.add_argument("--real", action="store_true")
    for arg in ("pg-bin", "scratch", "model-dir", "encoder-site-packages", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--queries", type=Path)
    p.add_argument("--query-sha")
    p.add_argument("--qrel-freeze-sha")
    p.add_argument("--matrix-freeze-sha")
    a = p.parse_args()
    packages = a.encoder_site_packages.resolve(strict=True)
    if packages.name != "site-packages":
        raise ValueError("Existing pinned encoder dependency folder required")
    sys.path.append(str(packages))
    assert {n: version(n) for n in ("numpy", "onnxruntime", "tokenizers")} == {
        "numpy": "2.2.6",
        "onnxruntime": "1.24.2",
        "tokenizers": "0.22.2",
    }
    a.model_dir = a.model_dir.resolve(strict=True)
    result = run(a)
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "rows": len(result["rows"]),
                "public_search_calls": result["public_search_calls"],
                "public_fetch_calls": result["public_fetch_calls"],
                "diagnostic_candidate_rechecks": result[
                    "diagnostic_candidate_rechecks"
                ],
            }
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:  # noqa: BLE001 - private PG / SDK exceptions may contain evidence or credentials
        print(
            json.dumps({"status": "failed", "error_type": type(ex).__name__}),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
