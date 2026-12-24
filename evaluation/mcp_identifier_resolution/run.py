"""K1: frozen direct and real protected MCP/PG behavior. No live DSN or external resolver."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import secrets
import socket
import threading
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import httpx2
import jwt
import uvicorn
from app.evidence.candidate_runtime import SafeEvidenceService
from app.evidence.identifiers import GUIDANCE, MAX_CANDIDATES, IdentifierGuidance
from app.evidence.protected import (
    READ_SCOPE,
    ResourcePolicy,
    VerifiedAccessTokens,
    protected_app,
)
from app.evidence.service import Evidence, MemoryRepository, Release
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
from sqlalchemy import create_engine, delete, event, insert, text

ROOT = Path(__file__).resolve().parents[2]
FROZEN = Path(__file__).with_name("frozen.json")
FROZEN_HASH = "9388b6acaf87cc93115f58caf7be3cebf84924bfe10131d63a121ae4722d8776"
READER = "k1-reader"
ROLE = "mcp_k1_reader"
spec = importlib.util.spec_from_file_location(
    "k1_pg_harness", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_data():
    assert digest(FROZEN) == FROZEN_HASH
    data = json.loads(FROZEN.read_text())
    items = {
        k: Evidence(
            k,
            "fixture-v1",
            "p1-a",
            "Synthetic fixture " + k,
            r["text"],
            "https://example.invalid/" + k,
            1,
            r["doi"],
            r["isbn"],
            "Owned invented fixture",
            "https://example.invalid/test-license",
        )
        for k, r in data["rows"].items()
    }
    return data, items


def releases(items, state):
    return tuple(
        Release(
            items[k],
            frozenset({READER if typ != "hidden" else "other"}),
            typ != "withheld",
        )
        for typ in ("visible", "hidden", "withheld")
        for k in state[typ]
    )


class RankSpy:
    def __init__(self):
        self.calls = []

    def __call__(self, query, items):
        self.calls.append(tuple(i.source for i in items))
        # Intentional deterministic no-op dense comparator; ordinary BM25 remains active.
        return []


class ObservedSQL(SQLRepository):
    def __init__(self, engine):
        super().__init__(engine)
        self.calls = []

    def visible(self, principal, **kwargs):
        out = super().visible(principal, **kwargs)
        selectors = kwargs.get("identifiers")
        assert selectors is None or len(selectors) <= MAX_CANDIDATES
        self.calls.append((selectors, tuple(item.source for item in out)))
        return out


def check_direct(svc, case, labels, spy):
    expected = case["expected"]
    count = len(spy.calls)
    try:
        result = svc.search(READER, case["query"])
    except IdentifierGuidance as err:
        assert expected["kind"] == "guidance" and str(err) == GUIDANCE, case["id"]
        assert len(spy.calls) == count, case["id"]
        return
    assert expected["kind"] != "guidance", case["id"]
    assert [labels[x["id"]] for x in result["results"]] == expected["source_labels"], (
        case["id"]
    )
    if expected["kind"] == "exact":
        assert spy.calls[-1] == tuple(expected["source_labels"]), case["id"]
    elif expected["kind"] == "empty":
        assert len(spy.calls) == count, case["id"]


def direct(data, items):
    labels = {r.id: k for k, r in items.items()}
    counts = Counter()
    for case in data["cases"]:
        spy = RankSpy()
        svc = SafeEvidenceService(
            MemoryRepository(releases(items, data["snapshots"][case["snapshot"]])),
            dense=spy,
        )
        check_direct(svc, case, labels, spy)
        counts[case["expected"]["kind"]] += 1
    return dict(counts)


def insert_item(conn, key, item, typ):
    version = hashlib.sha256(key.encode()).hexdigest()
    conn.execute(
        insert(papers),
        {
            "document_id": key,
            "title": item.title,
            "source_filename": key + ".test",
            "content_hash": version,
            "page_count": item.page or 1,
        },
    )
    conn.execute(
        insert(chunks),
        {
            "chunk_id": key,
            "document_id": key,
            "chunk_index": 0,
            "chunk_text": item.text,
            "pdf_page_index": (item.page or 1) - 1,
            "pdf_page_number": item.page,
        },
    )
    conn.execute(
        insert(exports),
        {
            "item_id": item.id,
            "document_id": key,
            "document_hash": version,
            "chunk_id": key,
            "start_char": 0,
            "char_count": len(item.text),
            "source_key": item.source,
            "edition": item.edition,
            "locator": item.locator,
            "title": item.title,
            "canonical_url": item.url,
            "doi": item.doi,
            "isbn": item.isbn,
            "attribution": item.attribution,
            "license_url": item.license_url,
            "external_transfer": typ != "withheld",
        },
    )
    conn.execute(
        insert(grants),
        {"principal": "other" if typ == "hidden" else READER, "item_id": item.id},
    )


def setup_snapshot(owner, items, state):
    with owner.begin() as conn:
        for table in (grants, exports, chunks, papers):
            conn.execute(delete(table))
        for typ in ("visible", "hidden", "withheld"):
            for key in state[typ]:
                insert_item(conn, key, items[key], typ)


@contextmanager
def reader_engine(owner):
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        assert conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        conn.exec_driver_sql(
            f"GRANT SELECT ON TABLE papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants TO {ROLE}"
        )
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {ROLE}")
    engine = create_engine(
        owner.url.set(username=ROLE, password=password),
        hide_parameters=True,
        echo=False,
        connect_args={
            "options": "-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=1000"
        },
    )
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("SHOW transaction_read_only")) == "on"
            timeout = conn.scalar(text("SHOW statement_timeout"))
            assert timeout == "5s"
            assert conn.scalar(text("SHOW lock_timeout")) == "1s"
        yield engine
    finally:
        engine.dispose()


class Bearer(httpx2.Auth):
    def __init__(self, endpoint, token):
        self.endpoint, self.token = endpoint, token

    def auth_flow(self, request):
        assert str(request.url).split("?", 1)[0] == self.endpoint
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


@contextmanager
def wire(service):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        issuer = "https://issuer.example.invalid/fixture"
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        client_id = "k1-registered-fixture"
        policy = ResourcePolicy(
            issuer, endpoint, {"ephemeral": signer.public_key()}, frozenset({client_id})
        )
        verifier = VerifiedAccessTokens(
            policy,
            lambda i, sub: READER if i == issuer and sub == "fixture-subject" else None,
            lambda sub, client, jti: (
                (sub, client, jti) == ("fixture-subject", client_id, "k1-fixture")
            ),
        )
        now = int(time.time())
        token = jwt.encode(
            {
                "iss": issuer,
                "aud": endpoint,
                "sub": "fixture-subject",
                "iat": now,
                "exp": now + 600,
                "jti": "k1-fixture",
                "client_id": client_id,
                "scope": READ_SCOPE,
            },
            signer,
            algorithm="RS256",
            headers={"kid": "ephemeral", "typ": "at+jwt"},
        )
        server = uvicorn.Server(
            uvicorn.Config(
                protected_app(service, verifier),
                access_log=False,
                log_level="error",
                proxy_headers=False,
            )
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            yield endpoint, Bearer(endpoint, token)
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def public_fixture(path):
    expected = {
        "agra": "758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14",
        "training": "c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3",
    }
    for key, sha in expected.items():
        assert digest(path / f"{key}.pdf") == sha
    corpus = path / "corpus.jsonl"
    assert (
        digest(corpus)
        == "cacf45f2c9d2446391256ed60949fc89b076bc6879c6c61df1c61684cdd7ed6d"
    )
    assert digest(path / "corpus-reconstructed.jsonl") == digest(corpus)
    rows = [json.loads(v) for v in corpus.read_text().splitlines()]
    out = {}
    for key, sha in expected.items():
        row = next(r for r in rows if r["paper"] == key)
        assert (
            row["edition"] == sha
            and row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        )
        assert hashlib.sha256(row["text"].encode()).hexdigest() == row["sha256"]
        out[key] = Evidence(
            key,
            sha,
            row["locator"],
            row["title"],
            row["text"],
            row["url"],
            row["pdf_page"],
            row["doi"],
            None,
            row["attribution"],
            row["license_url"],
        )
    return out


async def exercise(owner, repo, data, items, spy, statements, public):
    labels = {r.id: k for k, r in items.items()}
    svc = SafeEvidenceService(repo, dense=spy)
    receipt = {"sdk_cases": [], "guidance_same": True, "public": {}}
    wire_errors = []
    max_sql, max_candidates, max_rows = 0, 0, 0
    with wire(svc) as (endpoint, auth):
        async with (
            httpx2.AsyncClient(auth=auth, trust_env=False, timeout=15) as http,
            Client(
                streamable_http_client(endpoint, http_client=http),
                read_timeout_seconds=15,
            ) as client,
        ):
            tools = (await client.list_tools()).tools
            assert {
                tool.name: set(tool.input_schema["properties"]) for tool in tools
            } == {"search": {"query"}, "fetch": {"id"}}
            for state_name, state in data["snapshots"].items():
                setup_snapshot(owner, items, state)
                for case in (c for c in data["cases"] if c["snapshot"] == state_name):
                    expected = case["expected"]
                    before_calls = len(repo.calls)
                    before_spy = len(spy.calls)
                    before_statements = len(statements)
                    result = await client.call_tool("search", {"query": case["query"]})
                    sql_count = len(statements) - before_statements
                    assert sql_count <= 1, case["id"]
                    max_sql = max(max_sql, sql_count)
                    for selectors, rows in repo.calls[before_calls:]:
                        max_candidates = max(max_candidates, len(selectors or ()))
                        max_rows = max(max_rows, len(rows))
                        assert set(rows) <= set(state["visible"]), case["id"]
                    if expected["kind"] == "guidance":
                        assert result.is_error and GUIDANCE in str(result.content), (
                            case["id"]
                        )
                        wire_errors.append(result.content)
                        assert len(spy.calls) == before_spy, case["id"]
                    else:
                        assert not result.is_error, case["id"]
                        got = result.structured_content["results"]
                        assert [labels[x["id"]] for x in got] == expected[
                            "source_labels"
                        ], case["id"]
                        if expected["kind"] == "exact":
                            assert spy.calls[-1] == tuple(expected["source_labels"]), (
                                case["id"]
                            )
                        elif expected["kind"] == "empty":
                            assert len(spy.calls) == before_spy, case["id"]
                            assert result.structured_content == {"results": []}, case[
                                "id"
                            ]
                        for hit in got:
                            fetched = await client.call_tool("fetch", {"id": hit["id"]})
                            assert (
                                not fetched.is_error
                                and fetched.structured_content
                                == items[labels[hit["id"]]].document()
                            ), case["id"]
                    receipt["sdk_cases"].append(
                        {
                            "id": case["id"],
                            "passed": True,
                            "search_sql": sql_count,
                            "kind": expected["kind"],
                        }
                    )
            assert wire_errors and all(error == wire_errors[0] for error in wire_errors)
            # Additional bounds fixed as post-freeze diagnostics, not folded into 79.
            setup_snapshot(owner, items, data["snapshots"]["base"])
            start = len(statements)
            cap = await client.call_tool(
                "search", {"query": "10.5555/ficta" + "?" * 31}
            )
            assert not cap.is_error and [
                x["id"] for x in cap.structured_content["results"]
            ] == [items["F"].id]
            assert (
                len(statements) - start == 1
                and len(repo.calls[-1][0]) == MAX_CANDIDATES
            )
            start = len(statements)
            over = await client.call_tool(
                "search", {"query": "10.5555/ficta" + "?" * 32}
            )
            assert over.is_error and len(statements) == start
            receipt["selector_bound_32_pass_33_refused"] = True

            # An authorized superseded variant may fill the union cap. Never
            # rank partial rows or choose the wrong variant to avoid that cap.
            original_cap = repo.max_visible
            try:
                repo.max_visible = 1
                setup_snapshot(owner, items, data["snapshots"]["both"])
                before_rank = len(spy.calls)
                before_select = len(statements)
                refused = await client.call_tool("search", {"query": "10.5555/ficta?"})
                assert refused.is_error and "Service unavailable" in str(
                    refused.content
                )
                assert (
                    len(spy.calls) == before_rank
                    and len(statements) - before_select == 1
                )
                setup_snapshot(owner, items, data["snapshots"]["hidden-variant"])
                authorized = await client.call_tool(
                    "search", {"query": "10.5555/ficta?"}
                )
                assert not authorized.is_error and [
                    r["id"] for r in authorized.structured_content["results"]
                ] == [items["F"].id]
                setup_snapshot(owner, items, data["snapshots"]["both"])
                repo.max_visible = 2
                literal = await client.call_tool("search", {"query": "10.5555/ficta?"})
                assert not literal.is_error and [
                    r["id"] for r in literal.structured_content["results"]
                ] == [items["FQ"].id]
                receipt["union_capacity_fail_closed_not_wrong_literal"] = True
            finally:
                repo.max_visible = original_cap
            setup_snapshot(owner, items, data["snapshots"]["base"])

            # Compare hidden and nonexistent direct fetch; revoke the base grant.
            hidden = await client.call_tool("fetch", {"id": items["H"].id})
            missing = await client.call_tool("fetch", {"id": "ev1_" + "0" * 64})
            assert (
                hidden.is_error
                and missing.is_error
                and hidden.content == missing.content
            )
            with owner.begin() as conn:
                conn.execute(delete(grants).where(grants.c.item_id == items["F"].id))
            withdrawn = await client.call_tool("fetch", {"id": items["F"].id})
            assert withdrawn.is_error and withdrawn.content == missing.content
            empty = await client.call_tool(
                "search", {"query": "What about 10.5555/ficta?"}
            )
            assert not empty.is_error and empty.structured_content == {"results": []}
            receipt["fetch_acl_revocation_and_next_search"] = True

            # Public-source smoke: only first already screened excerpt per article,
            # exact pinned bytes checked above (no new corpus download or retrieval score).
            setup_snapshot(
                owner,
                public,
                {"visible": list(public), "hidden": [], "withheld": []},
            )
            for key, item in public.items():
                for q in (f"What about {item.doi}?", f"https://doi.org/{item.doi}"):
                    hit = await client.call_tool("search", {"query": q})
                    assert not hit.is_error and [
                        h["id"] for h in hit.structured_content["results"]
                    ] == [item.id]
                    got = await client.call_tool("fetch", {"id": item.id})
                    assert (
                        not got.is_error and got.structured_content == item.document()
                    )
                receipt["public"][key] = {"single_source_search_fetch": 2}
            compare = await client.call_tool(
                "search",
                {
                    "query": f"Compare DOI {public['agra'].doi} and DOI {public['training'].doi}."
                },
            )
            assert compare.is_error and compare.content == wire_errors[0]
            receipt["public"]["distinct_source_fixed_guidance"] = True
    receipt["sdk_cases"].sort(key=lambda r: r["id"])
    receipt["sdk_case_count"] = len(receipt["sdk_cases"])
    receipt["max_search_sql_statements_frozen"] = max_sql
    receipt["max_selector_count_frozen"] = max_candidates
    receipt["max_candidate_rows_frozen"] = max_rows
    receipt["tool_signatures_unchanged"] = True
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("pg-bin", "scratch", "public-fixture", "out"):
        parser.add_argument("--" + flag, required=True, type=Path)
    args = parser.parse_args()
    data, items = fixture_data()
    public = public_fixture(args.public_fixture)
    direct_counts = direct(data, items)
    with pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner:
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        with reader_engine(owner) as reader:
            statements = []

            @event.listens_for(reader, "before_cursor_execute")
            def count(_conn, _cursor, statement, _params, _ctx, _many):
                # Keep no SQL/values; count reader SELECT only.
                if statement.lstrip().upper().startswith("SELECT"):
                    statements.append(True)

            repo = ObservedSQL(reader)
            spy = RankSpy()
            receipt = asyncio.run(
                exercise(owner, repo, data, items, spy, statements, public)
            )
        with owner.connect() as conn:
            receipt["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    receipt.update(
        {
            "scope": "protected actual SDK TCP plus disposable PostgreSQL; owned synthetic fixtures and two pinned licensed excerpts",
            "direct_counts": direct_counts,
            "frozen_sha256": FROZEN_HASH,
            "private_cluster_stopped": True,
            "external_hosts": 0,
            "model_calls": 0,
        }
    )
    args.out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(
        f"K1 passed {receipt['sdk_case_count']} frozen SDK cases; direct={sum(direct_counts.values())}; supplemental bounds, ACL and two public sources passed."
    )


if __name__ == "__main__":
    main()
