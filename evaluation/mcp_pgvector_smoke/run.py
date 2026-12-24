"""True PostgreSQL/pgvector integration on a new private loopback-only cluster only.

A database URL is deliberately not accepted. All documents and vectors are synthetic.
Run with PYTHONPATH=backend. No existing database or model is contacted.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from app.evidence.mcp_adapter import make_server
from app.evidence.service import Evidence, EvidenceService
from app.evidence.sql_repository import (
    SQLRepository,
    chunks,
    dense_statement,
    embeddings,
    exports,
    grants,
    manifest_metadata,
    papers,
    shared_pgvector_ranker,
)
from app.models import Base
from mcp import Client
from sqlalchemy import create_engine, insert, select, text, update
from sqlalchemy.engine import URL


@contextmanager
def private_cluster(pg_bin: Path, scratch: Path):
    if os.name != "posix" or os.geteuid() == 0:
        raise ValueError("This disposable harness requires a non-root POSIX user.")
    with tempfile.TemporaryDirectory(prefix="mcp-pg-", dir=scratch) as work:
        root = Path(work)
        data = root / "data"
        pwfile = root / "init.pw"
        password = secrets.token_urlsafe(40)
        with pwfile.open("x", encoding="utf-8") as scratch_pw:
            scratch_pw.write(password + "\n")
        pwfile.chmod(0o600)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]

        def pg(name, *args):
            subprocess.run(
                [str(pg_bin / name), *map(str, args)],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=90,
            )

        pg(
            "initdb",
            "-D",
            data,
            "--no-locale",
            "--encoding=UTF8",
            "--pwfile",
            pwfile,
            "--auth-local=reject",
            "--auth-host=scram-sha-256",
            "--username",
            "mcp_fixture_owner",
        )
        pwfile.unlink()
        # No non-loopback or Unix listener; unique per-run fixture credential.
        args = f"-c listen_addresses=127.0.0.1 -c unix_socket_directories='' -p {port}"
        try:
            pg(
                "pg_ctl",
                "-D",
                data,
                "-l",
                root / "server.log",
                "-o",
                args,
                "-w",
                "start",
            )
        except subprocess.CalledProcessError as exc:
            # This is only our newly-created synthetic cluster, never a shared server log.
            log = root / "server.log"
            diagnostic = (
                log.read_text(errors="replace")[-1200:] if log.is_file() else ""
            )
            raise RuntimeError("Disposable cluster failed: " + diagnostic) from exc
        try:
            engine = create_engine(
                URL.create(
                    "postgresql+psycopg",
                    username="mcp_fixture_owner",
                    database="postgres",
                    host="127.0.0.1",
                    port=port,
                    password=password,
                )
            )
            try:
                with engine.begin() as conn:
                    assert conn.scalar(text("SHOW listen_addresses")) == "127.0.0.1"
                    assert (
                        Path(conn.scalar(text("SHOW data_directory"))).resolve()
                        == data.resolve()
                    )
                    assert (
                        conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
                    )
                    conn.exec_driver_sql("CREATE EXTENSION vector")
                yield engine
            finally:
                engine.dispose()
        finally:
            pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


def fill(engine):
    Base.metadata.create_all(engine)
    manifest_metadata.create_all(engine)
    # kind, grantee, cleared, vector, embedding revision, text approved as full chunk?
    entries = [
        ("near", "one", True, [0.9, 0.1], "r1", True),
        ("far", "one", True, [0.1, 0.9], "r1", True),
        ("other", "two", True, [1.0, 0.0], "r1", True),
        ("withheld", "one", False, [1.0, 0.0], "r1", True),
        ("partial", "one", True, [1.0, 0.0], "r1", False),
        ("oldprofile", "one", True, [1.0, 0.0], "old", True),
        ("wrongdim", "one", True, [1.0, 0.0, 0.0], "r1", True),
        ("stale", "one", True, [1.0, 0.0], "r1", True),
    ]
    items = {}
    with engine.begin() as conn:
        for key, principal, allowed, vec, rev, full in entries:
            digest = hashlib.sha256(key.encode()).hexdigest()
            passage = f"A fictional {key} passage."
            item = Evidence(
                key,
                "invented-v1",
                "p1",
                f"Fixture {key}",
                passage,
                f"https://example.invalid/{key}",
                1,
                f"10.5555/{key}",
                None,
                "Invented integration fixture",
                "https://example.invalid/license",
            )
            items[key] = item
            conn.execute(
                insert(papers),
                {
                    "document_id": key,
                    "title": item.title,
                    "source_filename": key + ".test",
                    "content_hash": digest,
                    "page_count": 1,
                },
            )
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": key,
                    "document_id": key,
                    "chunk_index": 0,
                    "chunk_text": passage
                    if full
                    else passage + " Extra withheld paragraph.",
                    "pdf_page_index": 0,
                    "pdf_page_number": 1,
                },
            )
            conn.execute(
                insert(embeddings),
                {
                    "chunk_id": key,
                    "model_id": "synthetic-map",
                    "model_revision": rev,
                    "dimension": len(vec),
                    "embedding": vec,
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": key,
                    "document_hash": digest if key != "stale" else "f" * 64,
                    "chunk_id": key,
                    "start_char": 0,
                    "char_count": len(passage),
                    "source_key": key,
                    "edition": item.edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": item.doi,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": allowed,
                },
            )
            conn.execute(insert(grants), {"principal": principal, "item_id": item.id})
    return items


@contextmanager
def wire(service, principal):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        app = make_server(service, lambda: principal).streamable_http_app(
            stateless_http=True, json_response=True, host="127.0.0.1"
        )
        srv = uvicorn.Server(
            uvicorn.Config(
                app, access_log=False, log_level="error", proxy_headers=False
            )
        )
        th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        th.start()
        try:
            for _ in range(200):
                if srv.started:
                    break
                time.sleep(0.025)
            assert srv.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        finally:
            srv.should_exit = True
            th.join(8)
            assert not th.is_alive()


async def verify(engine):
    items = fill(engine)
    ids = lambda keys: [items[k].id for k in keys]
    all_ids = ids(items)
    repo = SQLRepository(engine)
    encode_calls = []

    def encode(q):
        encode_calls.append(q)
        return [1.0, 0.0]

    rank = shared_pgvector_ranker(
        engine, encode, model_id="synthetic-map", revision="r1", dimension=2
    )
    svc = EvidenceService(repo, scoped_dense=rank)
    with engine.connect() as conn:
        info = {
            "pg": conn.scalar(text("SHOW server_version")),
            "pgvector": conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            ),
        }
        # Deliberately pass the universe of known IDs: the SQL must enforce its OWN
        # grant/version/full-text filters before ranking rather than trust the caller.
        q = lambda actor: list(
            conn.execute(
                dense_statement(
                    actor, all_ids, [1.0, 0.0], model_id="synthetic-map", revision="r1"
                )
            ).scalars()
        )
        assert q("one") == ids(["near", "far"])
        assert q("two") == ids(["other"])
        assert q(None) == [] and q("nobody") == []
        # Real operator distances in this fixture: the denied row would rank first.
        distances = dict(
            conn.execute(
                select(
                    embeddings.c.chunk_id,
                    embeddings.c.embedding.cosine_distance([1.0, 0.0]),
                ).where(embeddings.c.dimension == 2)
            ).all()
        )
        assert distances["other"] < distances["near"] < distances["far"]

    calls = 0

    async def invoke(client, method, args):
        nonlocal calls
        calls += 1
        return await client.call_tool(method, args)

    with wire(svc, "one") as url1, wire(svc, "two") as url2:
        async with (
            Client(url1, read_timeout_seconds=8) as a,
            Client(url2, read_timeout_seconds=8) as b,
        ):
            for client, expected in ((a, ["near", "far"]), (b, ["other"])):
                got = await invoke(client, "search", {"query": "quuxprobe"})
                assert [r["id"] for r in got.structured_content["results"]] == ids(
                    expected
                )
            f = await invoke(a, "fetch", {"id": items["partial"].id})
            assert f.structured_content["text"] == items["partial"].text
            redacted = await invoke(a, "fetch", {"id": items["other"].id})
            unknown = await invoke(a, "fetch", {"id": "ev1_" + "f" * 64})
            assert redacted.is_error and redacted.content == unknown.content
            cnt = len(encode_calls)
            empty = await invoke(a, "search", {"query": "10.5555/unseen"})
            assert (
                empty.structured_content["results"] == [] and len(encode_calls) == cnt
            )
            with engine.begin() as conn:
                conn.execute(
                    update(exports)
                    .where(exports.c.item_id == items["near"].id)
                    .values(external_transfer=False)
                )
            denied = await invoke(a, "fetch", {"id": items["near"].id})
            assert denied.is_error and denied.content == unknown.content
            remain = await invoke(a, "search", {"query": "quuxprobe"})
            assert [r["id"] for r in remain.structured_content["results"]] == ids(
                ["far"]
            )
    return {
        **info,
        "source": "8 invented passages; hand-set 2D/3D vectors; no real encoder",
        "cluster": "ephemeral native PostgreSQL; SCRAM-authenticated TCP loopback only",
        "protocol": "official SDK live TCP Streamable HTTP; fixed test principals",
        "tool_calls": calls,
        "query_encoder_stub_calls": len(encode_calls),
        "before_revocation": ["near", "far"],
        "after_revocation": ["far"],
        "second_reader": ["other"],
        "unknown_doi_results": 0,
        "verified": "ACL, full-chunk eligibility, revision, vector dimension, denied release, stale doc hash, revocation",
        "generation_calls": 0,
        "external_ai_hosts": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--receipt", type=Path)
    args = p.parse_args()
    with private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as engine:
        out = asyncio.run(verify(engine))
    out["private_cluster_stopped"] = True
    body = json.dumps(out, indent=2) + "\n"
    if args.receipt:
        args.receipt.write_text(body, encoding="utf-8")
    print(body)


if __name__ == "__main__":
    main()
