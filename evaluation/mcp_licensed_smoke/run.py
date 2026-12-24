"""Local evidence-only smoke: no downloads, remote routes or LLM."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import re
import socket
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

import uvicorn
from mcp import Client
from pypdf import PdfReader
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, create_engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence.mcp_adapter import make_server  # noqa: E402
from app.evidence.service import Evidence, EvidenceService  # noqa: E402
from app.evidence.sql_repository import (  # noqa: E402
    SQLRepository,
    exports,
    grants,
    manifest_metadata,
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalized(text):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text)
        ).split()
    )


def create_temp_index(engine, config, folder):
    # Local disposable schema: the names/column meanings used by SQLRepository
    # match its corpus dependencies. This is not a pgvector database or migration.
    meta = MetaData()
    papers = Table(
        "papers",
        meta,
        Column("document_id", String, primary_key=True),
        Column("content_hash", String, nullable=False),
    )
    chunks = Table(
        "paper_chunks",
        meta,
        Column("chunk_id", String, primary_key=True),
        Column("document_id", String, nullable=False),
        Column("chunk_text", Text, nullable=False),
        Column("pdf_page_number", Integer, nullable=False),
    )
    meta.create_all(engine)
    manifest_metadata.create_all(engine)
    index = {}
    for record in config["articles"]:
        path = folder / (record["key"] + ".pdf")
        if digest(path.read_bytes()) != record["sha256"]:
            raise ValueError(f"Wrong publisher edition: {record['key']}")
        source = PdfReader(path)
        if len(source.pages) != record["pages"]:
            raise ValueError("Wrong page count")
        authors = (
            f"{record['authors']} ({record['year']}); {record['title']}; "
            "CC BY 4.0. Excerpt; whitespace, ligatures and line-break hyphenation normalized."
        )
        with engine.begin() as conn:
            conn.execute(
                papers.insert(),
                dict(document_id=record["key"], content_hash=record["sha256"]),
            )
            for unit, page, start, end, hash_value in record["spans"]:
                t = normalized(source.pages[page - 1].extract_text())
                s = t[start:end]
                if digest(s.encode()) != hash_value:
                    raise ValueError(
                        f"Text does not match frozen edition: {unit}, p{page}"
                    )
                evidence = Evidence(
                    record["doi"],
                    record["sha256"],
                    unit,
                    record["title"],
                    s,
                    record["publisher"] + "/pdf#page=" + str(page),
                    page,
                    record["doi"],
                    None,
                    authors,
                    config["license_url"],
                )
                # Page-level text is local, grant covers only the exact bounded excerpt.
                cid = f"{record['key']}-{unit}"
                conn.execute(
                    chunks.insert(),
                    dict(
                        chunk_id=cid,
                        document_id=record["key"],
                        chunk_text=t,
                        pdf_page_number=page,
                    ),
                )
                conn.execute(
                    exports.insert(),
                    dict(
                        item_id=evidence.id,
                        document_id=record["key"],
                        document_hash=record["sha256"],
                        chunk_id=cid,
                        start_char=start,
                        char_count=end - start,
                        source_key=evidence.source,
                        edition=evidence.edition,
                        locator=unit,
                        title=evidence.title,
                        canonical_url=evidence.url,
                        doi=evidence.doi,
                        isbn=None,
                        attribution=authors,
                        license_url=config["license_url"],
                        external_transfer=True,
                    ),
                )
                conn.execute(
                    grants.insert(),
                    dict(principal="local-academic-evaluation", item_id=evidence.id),
                )
                index[evidence.id] = (unit, page, hash_value, evidence.url)
    return index


async def exercise(url, config, index):
    receipts = []
    n_calls = 0
    samp = []

    async def no_sampling(*args, **kwargs):
        samp.append(1)
        raise RuntimeError("Unexpected sampling")

    async with Client(
        url, sampling_callback=no_sampling, read_timeout_seconds=10
    ) as client:
        tools = await client.list_tools()
        if {t.name for t in tools.tools} != {"search", "fetch"}:
            raise RuntimeError("Unexpected tool contract")
        for case in config["turns"]:
            t0 = time.perf_counter()
            res = await client.call_tool("search", {"query": case["query"]})
            n_calls += 1
            if (
                res.is_error
                or json.loads(res.content[0].text) != res.structured_content
            ):
                raise RuntimeError("Unexpected search failure or contract mismatch")
            matches = res.structured_content["results"]
            fetched = []
            for row in matches:
                rec = await client.call_tool("fetch", {"id": row["id"]})
                n_calls += 1
                if (
                    rec.is_error
                    or json.loads(rec.content[0].text) != rec.structured_content
                ):
                    raise RuntimeError("Fetch/structure check failed")
                obj = rec.structured_content
                unit, page, sha, cite = index[obj["id"]]
                if (
                    digest(obj["text"].encode()) != sha
                    or obj["url"] != cite
                    or row["url"] != cite
                    or obj["metadata"]["pdf_page"] != page
                    or obj["metadata"]["license_url"] != config["license_url"]
                ):
                    raise RuntimeError("Citation/provenance mismatch")
                fetched.append(
                    {
                        "unit": unit,
                        "doi": obj["metadata"]["doi"],
                        "page": page,
                        "id": obj["id"],
                        "text_sha256": sha,
                        "publisher_page_url": cite,
                    }
                )
            ids = [x["unit"] for x in fetched]
            expected = case["expected"]
            receipts.append(
                {
                    "turn": case["label"],
                    "host_supplied_query": case["query"],
                    "expected_locator": expected,
                    "rank_of_support": 1 + ids.index(expected)
                    if expected in ids
                    else None,
                    "scope_note": case.get("scope"),
                    "results": fetched,
                    "search_plus_all_fetch_ms": round(
                        1000 * (time.perf_counter() - t0), 2
                    ),
                }
            )
    assert not samp
    assert not any(
        n in sys.modules for n in ("app.rag.providers", "app.rag.orchestrator")
    )
    return {
        "scope": "Two PDFs, eight reviewed excerpts; not held out and not model accuracy.",
        "storage": "ephemeral SQLite via SQLRepository",
        "retrieval": "lexical BM25; explicit DOI scopes",
        "transport": "official MCP client, loopback TCP Streamable HTTP",
        "tool_calls": n_calls,
        "sampling_callbacks": len(samp),
        "receipts": receipts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(
        Path(__file__).with_name("manifest.json").read_text(encoding="utf-8")
    )
    # PDF CFF font warnings apply to unselected text. Every released text span must
    # match its frozen digest or indexing aborts; no OCR or math reconstruction.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        engine = create_engine("sqlite:///" + (Path(tmp) / "academic.db").as_posix())
        try:
            index = create_temp_index(engine, config, args.pdf_dir)
            assert len(index) == 8
            svc = EvidenceService(SQLRepository(engine))
            sdk = make_server(svc, lambda: "local-academic-evaluation")
            app = sdk.streamable_http_app(
                stateless_http=True, json_response=True, max_request_body_size=32768
            )
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            server = uvicorn.Server(
                uvicorn.Config(
                    app, proxy_headers=False, access_log=False, log_level="error"
                )
            )
            thr = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thr.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.025)
                if not server.started:
                    raise RuntimeError("Loopback server did not start")
                result = asyncio.run(
                    exercise(f"http://127.0.0.1:{port}/mcp", config, index)
                )
            finally:
                server.should_exit = True
                thr.join(8)
                if thr.is_alive():
                    raise RuntimeError("Loopback server did not stop")
        finally:
            engine.dispose()
    # No source text, client keys or transcripts from any user appear in receipts.
    args.receipt.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for r in result["receipts"]:
        print(
            r["turn"], "count", len(r["results"]), "support_rank", r["rank_of_support"]
        )
    print("tool_calls", result["tool_calls"], "sampling", result["sampling_callbacks"])


if __name__ == "__main__":
    main()
