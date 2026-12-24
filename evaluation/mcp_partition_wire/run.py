"""Question-blind paired boundary benchmark; private temporary native PG, real SDK."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import logging
import re
import sys
import tempfile
import time
from pathlib import Path

import httpx2
import pypdf
from app.evidence.service import Evidence
from app.evidence.sql_repository import grants
from mcp import Client
from sqlalchemy import delete

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation/mcp_candidate_depth"))
spec = importlib.util.spec_from_file_location(
    "v2w_depth_helpers", ROOT / "evaluation/mcp_candidate_depth/run.py"
)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
from bank import Entry, normalize, pinned

h.PRINCIPAL = "v2w-isolated-study-reader"
h.OTHER = "v2w-isolated-other"
DIR = ROOT / "evaluation/mcp_partition_feasibility/independent"
PINS = {
    "joint-report.json": "fb658bff19437f6d2b50aaa6fd8520bcca808ef94614b5e52b9cc6ad3e25b60e",
    "joint-parents-blind.json": "5b02bef9b8aa57e0d270d11e715156ee152f58da63bebc474d737e9f6cb63442",
    "joint-children-metadata.json": "c37a3e6570cfa4b247ce4052d9bc5eccccfe5ce57c5906cb7d808e1da3782ce6",
}
SOURCES = {"agra", "privacy", "maintenance"}
PROTOCOL_SHA = "351c463f6686cd2e582730aae2f2ac228533a116ee151de0d5c35d69356dc134"


def sha(x):
    return hashlib.sha256(x).hexdigest()


def materialize():
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    assert pypdf.__version__ == "6.21.4"
    docs = {}
    for filename, digest in PINS.items():
        raw = (DIR / filename).read_bytes()
        assert sha(raw) == digest
        docs[filename] = json.loads(raw)
    report = docs["joint-report.json"]
    assert set(report["joint_qualifying_sources"]) == SOURCES
    parents = docs["joint-parents-blind.json"]
    children = docs["joint-children-metadata.json"]
    assert len(parents) == 37 and len(children) == 148
    scopes = {
        r["key"]: r
        for r in json.loads(pinned("evaluation/mcp_academic_scope/scopes.json"))[
            "sources"
        ]
        if r["key"] in SOURCES
    }
    metas = {
        r["id"]: r
        for line in pinned(
            "evaluation/mcp_academic_scope/approved-315-metadata.jsonl"
        ).splitlines()
        if (r := json.loads(line))["paper"] in SOURCES
    }
    bank = {
        r["excerpt_id"]: r
        for r in json.loads(
            pinned("evaluation/mcp_external_source_pairs/bank-verified.json")
        )["bank"]
    }
    prior = [
        *json.loads(pinned("evaluation/mcp_licensed_smoke/manifest.json"))["articles"],
        *json.loads(pinned("evaluation/mcp_multisource_retrieval/frozen/sources.json"))[
            "articles"
        ],
    ]
    authors = {
        r["key"]: (r["authors"], r["year"]) for r in prior if r["key"] in SOURCES
    }
    pdfs = {}
    for key, source in scopes.items():
        path = (ROOT / source["pdf_path"]).resolve(strict=True)
        assert sha(path.read_bytes()) == source["edition"]
        pdfs[key] = pypdf.PdfReader(path)
        assert len(pdfs[key].pages) == source["pages"]
    arms = {"a": {}, "b": {}}
    coords = {"a": {}, "b": {}}
    cache = {}
    used = set()
    ranges = {}
    for parent in parents:
        key, pid, page = parent["source"], parent["id"], parent["physical_page"]
        assert key in SOURCES and pid not in used
        used.add(pid)
        meta = metas[pid]
        src = scopes[key]
        low, high = parent["start"], parent["end"]
        assert (
            meta["page"],
            meta["start_char"],
            meta["end_char"],
            meta["edition"],
            meta["sha256"],
        ) == (page, low, high, parent["edition_sha256"], parent["parent_sha256"])
        assert (
            meta["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
            and src["edition"] == meta["edition"]
        )
        old = ranges.setdefault((key, page), [])
        assert all(high <= s or low >= e for s, e in old)
        old.append((low, high))
        if (key, page) not in cache:
            cache[key, page] = normalize(pdfs[key].pages[page - 1].extract_text())
        normalized = cache[key, page]
        assert sha(normalized.encode()) == bank[pid]["normalized_page_sha256"]
        body = normalized[low:high]
        assert sha(body.encode()) == parent["parent_sha256"] and len(body) == high - low
        author, year = authors[key]
        for arm, arm_entries in arms.items():
            pair = sorted(
                (c for c in children if c["parent_id"] == pid and c["arm"] == arm),
                key=lambda c: c["ordinal"],
            )
            assert len(pair) == 2 and [r["ordinal"] for r in pair] == [1, 2]
            assert (
                pair[0]["start"] == low
                and pair[0]["end"] == pair[1]["start"]
                and pair[1]["end"] == high
            )
            parts = []
            for c in pair:
                assert (c["source"], c["edition_sha256"], c["physical_page"]) == (
                    key,
                    meta["edition"],
                    page,
                )
                passage = normalized[c["start"] : c["end"]]
                assert (
                    len(passage) == c["unicode_chars"] == c["end"] - c["start"]
                    and 70 <= len(passage) <= 400
                )
                assert sha(passage.encode()) == c["sha256"]
                parts.append(passage)
                item = Evidence(
                    key,
                    meta["edition"],
                    f"p{page}:{c['start']}-{c['end']}",
                    meta["title"],
                    passage,
                    meta["url"],
                    page,
                    meta["doi"].casefold(),
                    None,
                    f"{author} ({year}); normalized publisher PDF excerpt",
                    meta["license_url"],
                )
                assert item.id not in arm_entries
                arm_entries[item.id] = Entry(
                    item, f"{pid}:{c['ordinal']}", src["pages"]
                )
                coords[arm][item.id] = c
            assert "".join(parts).encode() == body.encode()
    assert all(
        len(a) == 74 and sum(len(e.evidence.text) for e in a.values()) == 17695
        for a in arms.values()
    )
    return arms, coords


def synthetic():
    arms = {}
    coords = {}
    parent = "A synthetic project requires scheduling workers and tools. A separate assignment must use the available teams."
    for arm, cut in (("a", 52), ("b", 57)):
        arms[arm] = {}
        coords[arm] = {}
        for ordinal, (lo, hi) in enumerate(((0, cut), (cut, len(parent))), start=1):
            body = parent[lo:hi]
            item = Evidence(
                "fixture",
                "a" * 64,
                f"p1:{lo}-{hi}",
                "Synthetic scheduling",
                body,
                "https://example.invalid/fixture#page=1",
                1,
                "10.5555/v2w-synthetic",
                None,
                "Owned fiction",
                "https://example.invalid/license",
            )
            arms[arm][item.id] = Entry(item, f"fixture:{ordinal}", 1)
            coords[arm][item.id] = {
                "parent_id": "fixture",
                "source": "fixture",
                "edition_sha256": item.edition,
                "physical_page": 1,
                "arm": arm,
                "ordinal": ordinal,
                "start": lo,
                "end": hi,
                "sha256": sha(body.encode()),
                "unicode_chars": len(body),
            }
    return arms, coords


async def measure(origin, tokens, entries, queries, owner):
    timing = []
    output = []
    async with httpx2.AsyncClient(trust_env=False, timeout=10) as http:
        res = await http.post(
            origin + "/mcp",
            headers={
                "accept": "application/json, text/event-stream",
                "content-type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert res.status_code in (401, 403)
    async with Client(
        origin + "/mcp",
        auth=h.LocalBearer(origin, tokens["two"]),
        read_timeout_seconds=30,
        cache=None,
    ) as client:
        result = await client.call_tool("search", {"query": queries[0]["question"]})
        assert not result.is_error and result.structured_content == {"results": []}
    async with Client(
        origin + "/mcp",
        auth=h.LocalBearer(origin, tokens["one"]),
        read_timeout_seconds=30,
        cache=None,
    ) as client:
        schema = (await client.list_tools()).tools
        assert {t.name: set(t.input_schema["properties"]) for t in schema} == {
            "search": {"query"},
            "fetch": {"id"},
        }
        schema_sha = sha(
            json.dumps(
                [t.model_dump(mode="json", by_alias=True) for t in schema],
                sort_keys=True,
            ).encode()
        )
        for q in queries:
            begin = time.perf_counter()
            r = await client.call_tool("search", {"query": q["question"]})
            search_ms = (time.perf_counter() - begin) * 1000
            ranked = []
            packed = []
            packed_chars = 0
            fetched = 0
            fetch_ms = []
            status = "ok"
            if r.is_error:
                assert any(h.GUIDANCE in getattr(x, "text", "") for x in r.content)
                status = "fixed_guidance"
            else:
                assert set(r.structured_content) == {"results"}
                listed = r.structured_content["results"]
                assert len(listed) <= 5
                for record in listed:
                    key = record["id"]
                    expected = entries[key].evidence
                    assert expected.listing() == record and key not in ranked
                    ranked.append(key)
                    started = time.perf_counter()
                    got = await client.call_tool("fetch", {"id": key})
                    fetch_ms.append(round((time.perf_counter() - started) * 1000, 3))
                    fetched += 1
                    assert not got.is_error
                    want = expected.document()
                    want["metadata"]["receipt_url"] = origin + "/mcp/receipts/" + key
                    assert got.structured_content == want
                    size = len(want["text"])
                    if len(packed) < 3 and packed_chars + size <= 2400:
                        packed.append(key)
                        packed_chars += size
                if not ranked:
                    status = "empty"
            output.append(
                {
                    "id": q["id"],
                    "query_sha256": sha(q["question"].encode()),
                    "status": status,
                    "ranked_ids": ranked,
                    "packed_ids": packed,
                    "packed_chars": packed_chars,
                    "search_calls": 1,
                    "fetch_calls": fetched,
                }
            )
            timing.append(
                {"id": q["id"], "search_ms": round(search_ms, 3), "fetch_ms": fetch_ms}
            )
        nohit = await client.call_tool(
            "search", {"query": "10.9999/v2w-never-existing-fixture"}
        )
        assert not nohit.is_error and nohit.structured_content == {"results": []}
        revoked = next(iter(entries))
        with owner.begin() as conn:
            conn.execute(
                delete(grants).where(
                    grants.c.principal == h.PRINCIPAL, grants.c.item_id == revoked
                )
            )
        denied = await client.call_tool("fetch", {"id": revoked})
        assert denied.is_error
        after = await client.call_tool(
            "search", {"query": entries[revoked].evidence.doi}
        )
        assert not after.is_error and revoked not in {
            r["id"] for r in after.structured_content["results"]
        }
        return {
            "tool_schema_sha256": schema_sha,
            "protocol": client.protocol_version,
            "rows": output,
            "negative_checks": {
                "anonymous_denied": True,
                "other_principal_empty": True,
                "unknown_doi_empty": True,
                "revoked_denied": True,
            },
        }, timing


def run(args):
    assert sha((Path(__file__).parent / "PROTOCOL.md").read_bytes()) == PROTOCOL_SHA
    if args.query:
        assert args.query_sha and args.clearance
        raw = args.query.read_bytes()
        assert (
            args.query_sha
            == "66221b2ed17c545233a34654acb24fb88d72f221590677220b43d6c84bfbb612"
            and sha(raw) == args.query_sha
        )
        queries = json.loads(raw, object_pairs_hook=h.unique_pairs)
        assert isinstance(queries, list) and len(queries) == 12
        assert all(
            isinstance(q, dict)
            and set(q) == {"id", "question"}
            and isinstance(q["id"], str)
            and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", q["id"])
            and isinstance(q["question"], str)
            and 1 <= len(q["question"].strip()) <= 512
            and len(q["question"]) <= 512
            for q in queries
        )
        assert len({q["id"] for q in queries}) == 12
        arms, coords = materialize()
    else:
        assert not args.query_sha and not args.clearance
        queries = [
            {"id": "S1", "question": "synthetic project scheduling assignment"},
            {"id": "S2", "question": "qqqzzznomatch"},
        ]
        arms, coords = synthetic()
    captures = {}
    timings = {}
    for rep, order in ((1, "ab"), (2, "ba")):
        for arm in order:
            with (
                tempfile.TemporaryDirectory(prefix="v2w-", dir=args.scratch) as tmp,
                h.pg.private_cluster(
                    args.pg_bin.resolve(), args.scratch.resolve()
                ) as owner,
            ):
                entries = arms[arm]
                h.insert_bank(owner, entries, {key: h.PRINCIPAL for key in entries})
                role, dsn = h.reader_dsn(owner)
                with h.protected_wire(Path(tmp), "bm25", role, dsn, None) as (
                    origin,
                    _service,
                    _verifier,
                    tokens,
                    _registry,
                    build_ms,
                ):
                    stable, timing = asyncio.run(
                        measure(origin, tokens, entries, queries, owner)
                    )
                key = f"{arm}{rep}"
                captures[key] = stable
                timings[key] = {"candidate_build_ms": build_ms, "queries": timing}
    assert captures["a1"] == captures["a2"] and captures["b1"] == captures["b2"]
    assert captures["a1"]["tool_schema_sha256"] == captures["b1"]["tool_schema_sha256"]
    result = {
        "scope": "private synthetic or explicitly authorized local study; no generation/external transfer authorization",
        "synthetic": not bool(args.query),
        "query_sha256": args.query_sha,
        "protocol_sha256": PROTOCOL_SHA,
        "source_pins": PINS if args.query else {},
        "coords": coords,
        "captures": captures,
        "replicate_exact": True,
        "same_schema": True,
        "private_clusters_stopped": 4,
        "model_calls": 0,
        "external_calls": 0,
    }
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    args.timing.write_text(json.dumps(timings, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for flag in ("pg-bin", "scratch", "out", "timing"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--query", type=Path)
    p.add_argument("--query-sha")
    p.add_argument("--clearance", action="store_true")
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - never print source prose, database DSNs or tokens
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"V2W failed {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
