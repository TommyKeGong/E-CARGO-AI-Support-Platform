"""CE1 actual private PG + SDK BM25, no labels, scope/model or generated output."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import httpx2
from app.evidence.sql_repository import SQLRepository
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, text

from bank_extension import ROOT, HERE, build_banks, bytes_pin, ids_sha, metadata_rows, require, sha

DEPTH = ROOT / "evaluation/mcp_candidate_depth"
QUERY_SHA = "f1ba6a26a7e2ecd8a06d3644d3a2f5859de2aea83e54661e61cacc1e57d89d2f"
PROTOCOL_SHA = "7c022b460c3a38ecf3e90a83569c42ebda7eaf34b7266d64832959024fd4693f"
HELPER_SHA = "b290336b37d9380c1d30860657f302067ac3fb719adc77fcce677f436b48ce99"
PG_HELPER_SHA = "9fd8db73250e8a4688c5eb1d17aa71f5b96ca46e3494c2ff629b2700378dd900"
PRODUCTION_PINS = {
    "service.py": "c8e5338643a33e4ca2896fbe150f1616ddaefdcabd72034a4a000779c174973c",
    "candidate_runtime.py": "bda3c346d77f8301e916d41d7f90f4e0e39700ced556fc1bbe6098f24517c918",
    "sql_repository.py": "3901998358bd44b82b95db17daffe46978881a2e31573296045053e03a289632",
}
BUDGET = {"search": 1, "top": 5, "fetch": 5, "pack": 3, "pack_chars": 2400}


def load_helpers():
    path = DEPTH / "run.py"
    bytes_pin(path, HELPER_SHA)
    bytes_pin(ROOT / "evaluation/mcp_pgvector_smoke/run.py", PG_HELPER_SHA)
    for filename, digest in PRODUCTION_PINS.items():
        bytes_pin(ROOT / "backend/app/evidence" / filename, digest)
    sys.path.insert(0, str(DEPTH))
    spec = importlib.util.spec_from_file_location("ce1_test_helpers", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    require(mod.PRINCIPAL == "p2-local-benchmark-reader", "Wrong fixture principal")
    return mod


def read_queries():
    raw = bytes_pin(HERE / "queries.jsonl", QUERY_SHA)
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    require(len(rows) == 12 and {q["id"] for q in rows} == {
        f"CX{i:02}" for i in range(1, 13)
    }, "Wrong frozen queries")
    require(all(set(r) == {"id", "question"} and
                1 <= len(r["question"]) <= 512 for r in rows), "Query-only contract failed")
    return rows


def dump(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, indent=2, ensure_ascii=True, sort_keys=True)
        out.write("\n")


async def search_and_fetch(client, origin, item_rows, query):
    result = await client.call_tool("search", {"query": query["question"]})
    require(not result.is_error, "Unexpected search error")
    listed = result.structured_content["results"]
    ids = [x["id"] for x in listed]
    require(len(ids) <= 5 and len(ids) == len(set(ids)) and
            set(ids) <= set(item_rows), "Unexpected unapproved or duplicate search ID")
    packed = []
    packed_chars = 0
    matches = []
    for key, listing in zip(ids, listed, strict=True):
        item = item_rows[key].evidence
        require(item.listing() == listing, "Unexpected result identity")
        fetched = await client.call_tool("fetch", {"id": key})
        require(not fetched.is_error, "Unexpected fetch error")
        doc = item.document()
        doc["metadata"]["receipt_url"] = origin + "/mcp/receipts/" + key
        require(fetched.structured_content == doc, "Exact approved fetch mismatch")
        size = len(doc["text"])
        if len(packed) < 3 and packed_chars + size <= 2400:
            packed.append(key)
            packed_chars += size
        matches.append({"id": key, "edition": item.edition, "page": item.page,
                        "text_sha256": sha(item.text.encode()), "unicode_chars": size})
    return {
        "id": query["id"],
        "query_sha256": sha(query["question"].encode()),
        "search_calls": 1,
        "fetch_calls": len(ids),
        "top5": ids,
        "fetch_verification": matches,
        "packed": packed,
        "packed_chars": packed_chars,
        "status": "ok" if ids else "empty",
    }


async def wire(mod, origin, tokens, rows, queries):
    # Real official SDK over a private IPv4 loopback transport. Explicitly
    # decline ambient external proxy configuration for this local-only
    # fixture; never expose the bearer to a proxy or change system settings.
    require(re.fullmatch(r"http://127\.0\.0\.1:\d+", origin) is not None,
            "Not the private fixture origin")
    async with (
        httpx2.AsyncClient(auth=mod.LocalBearer(origin, tokens["one"]),
                           trust_env=False, follow_redirects=False, timeout=35) as http,
        Client(streamable_http_client(origin + "/mcp", http_client=http),
               read_timeout_seconds=35) as client,
    ):
        tools = await client.list_tools()
        require({t.name: set(t.input_schema["properties"]) for t in tools.tools}
                == {"search": {"query"}, "fetch": {"id"}}, "Wrong tools")
        results = []
        for q in queries:
            results.append(await search_and_fetch(client, origin, rows, q))
        proto = client.protocol_version
    # Independent second fixture reader with no grants; not part of Q counts.
    async with (
        httpx2.AsyncClient(auth=mod.LocalBearer(origin, tokens["two"]),
                           trust_env=False, follow_redirects=False, timeout=35) as http,
        Client(streamable_http_client(origin + "/mcp", http_client=http),
               read_timeout_seconds=35) as other,
    ):
        result = await other.call_tool("search", {"query": queries[0]["question"]})
        require(not result.is_error and not result.structured_content["results"],
                "Second reader saw evidence")
        denied = await other.call_tool("fetch", {"id": next(iter(sorted(rows)))})
        require(denied.is_error, "Second reader fetched permitted first-reader evidence")
    return results, proto


def execute_arm(mod, arm, rows, queries, args, pins):
    # Each arm has a separately created, private cluster and test issuer.
    with (
        tempfile.TemporaryDirectory(prefix="ce1-wire-", dir=args.scratch) as location,
        mod.pg.private_cluster(args.pg_bin, args.scratch) as owner,
    ):
        work = Path(location)
        mod.insert_bank(owner, rows, {key: mod.PRINCIPAL for key in rows})
        role, dsn = mod.reader_dsn(owner)
        reader = create_engine(dsn, hide_parameters=True)
        try:
            visible = SQLRepository(reader).visible(mod.PRINCIPAL)
            require({e.id for e in visible} == set(rows) and
                    not SQLRepository(reader).visible(mod.OTHER), "Scoped corpus mismatch")
            with owner.connect() as conn:
                pg_version = conn.scalar(text("SHOW server_version"))
                vector_version = conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
            require(pg_version == "16.16" and vector_version == "0.8.7", "Different pinned PG runtime")
            with mod.protected_wire(work, "bm25", role, dsn, None) as (
                origin, service, verifier, tokens, registry, startup_ms,
            ):
                require(
                    service.retrieval_mode == "bm25" and
                    service.repository.max_visible == 500 and
                    service.dense is None and service.scoped_dense is None,
                    "Unexpected ranking config or encoder",
                )
                results, protocol = asyncio.run(wire(mod, origin, tokens, rows, queries))
        finally:
            reader.dispose()
    # Return only after all context-manager shutdowns and deletion succeed.
    return {
        "arm": arm, "method": "bm25", "eligible_count": len(rows),
        "eligible_ids_sha256": ids_sha(rows), "sdk": version("mcp"),
        "pg": pg_version, "pgvector": vector_version, "protocol": protocol,
        "budget": BUDGET, "rows": results, "controls": {
            "wrong_reader_search_empty": True, "wrong_reader_fetch_denied": True,
            "control_search_calls": 1, "control_fetch_calls": 1,
        },
        "observed": {
            "queries": len(results),
            "search_calls": sum(r["search_calls"] for r in results),
            "fetch_calls": sum(r["fetch_calls"] for r in results),
            "new_fixture_cluster_and_service_closed": True,
        },
        "pins": pins, "model_calls": 0, "external_ai_hosts": 0,
        "no_corpus_body_export": True, "qrels_read": False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--order", choices=("AB", "BA"), required=True)
    p.add_argument("--bank-sha", required=True)
    p.add_argument("--review-a-sha", required=True)
    p.add_argument("--review-b-sha", required=True)
    p.add_argument("--outdir", type=Path, required=True)
    args = p.parse_args()
    require(os.environ.get("PYTHONHASHSEED") == "0" and version("mcp") == "2.4.1",
            "Historical lean protocol profile required")
    require(all(re.fullmatch(r"[0-9a-f]{64}", x) for x in
                (args.bank_sha, args.review_a_sha, args.review_b_sha))
            and args.review_a_sha != args.review_b_sha, "Two independently frozen review SHAs required")
    bytes_pin(HERE / "PROTOCOL.md", PROTOCOL_SHA)
    mod = load_helpers()
    a, b = build_banks()
    ready = json.loads(bytes_pin(HERE / "bank-metadata.json", args.bank_sha))
    require(ready["rows"] == metadata_rows(a, b), "Mixed bank freeze mismatch")
    queries = read_queries()
    pins = {"bank_metadata_sha": args.bank_sha, "query_sha": QUERY_SHA,
            "protocol_sha": PROTOCOL_SHA, "frozen_review_a_sha_opaque": args.review_a_sha,
            "frozen_review_b_sha_opaque": args.review_b_sha,
            "production": PRODUCTION_PINS}
    args.outdir.mkdir(mode=0o700, exist_ok=False)
    result = {}
    for arm in args.order:
        run = execute_arm(mod, arm, a if arm == "A" else b, queries, args, pins)
        dump(args.outdir / f"{arm}.json", run)
        result[arm] = run
        print("Arm", arm, "actual", run["observed"], flush=True)
    dump(args.outdir / "combined.json", {"order": args.order, "arms": result})


if __name__ == "__main__":
    main()
