"""I1 blind retrieval: fixed approved CC BY corpus, native PG, official MCP SDK.
No qrels argument, model, corpus-derived queries or nonlocal endpoints.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from fractions import Fraction
import importlib.util
import json
from pathlib import Path
import re
from time import perf_counter
import unicodedata
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
MULTI_MODES = ("whole_repeat", "holistic", "decomposed")
MODES = ("single_original", *MULTI_MODES)
LIMITS = ((3, 2400), (5, 4000))
CORPUS_HASHES = {
    "corpus.jsonl": "f2d76d51c5d316a3963674c008bb12312d8d15f749f8c0c7c67c98ecbb5ad3c6",
    "sources.json": "eb0d737f98382f74e33fa2a86ba0ed817c930832f1ee282925d1b44a21387cf1",
    "versions.json": "74d4f0a690fc023af6fca389347e3f82db0a922d4640971b43628a3ea837a335",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def query_input(questions, strategies):
    q = read_jsonl(questions)
    s = read_jsonl(strategies)
    assert all(set(x) == {"id", "question"} for x in q)
    assert all(set(x) == {"id", *MULTI_MODES} for x in s)
    qs = {x["id"]: x["question"] for x in q}
    ss = {x["id"]: x for x in s}
    assert qs.keys() == ss.keys() and len(qs) == len(q) == len(s) > 0
    for key, row in ss.items():
        assert row["whole_repeat"] == [qs[key], qs[key]]
        assert row["holistic"][0] == qs[key]
        assert all(isinstance(row[m], list) and len(row[m]) == 2 for m in MULTI_MODES)
        assert all(isinstance(x, str) and 1 <= len(x.strip()) <= len(x) <= 512
                   for m in MULTI_MODES for x in row[m])
    return [{**ss[x["id"]], "single_original": [x["question"]]} for x in q]


def fuse(rankings):
    score, best, seen = defaultdict(Fraction), {}, {}
    for ranking in rankings:
        assert len(ranking) == len(set(ranking)) <= 5
        for rank, key in enumerate(ranking, 1):
            score[key] += Fraction(1, 60 + rank)
            best[key] = min(best.get(key, rank), rank)
            if key not in seen:
                seen[key] = len(seen)
    return sorted(score, key=lambda key: (-score[key], best[key], seen[key], key))


def pack(ids, lengths, n, chars):
    chosen, used = [], 0
    for key in ids:
        if len(chosen) < n and used + lengths[key] <= chars:
            chosen.append(key)
            used += lengths[key]
    return {"ids": chosen, "chars": used}


def corpus_input(folder):
    # Load only approved passage spans and bibliographic source/version data.
    from pypdf import PdfReader
    spec = importlib.util.spec_from_file_location(
        "e2eval", ROOT / "evaluation/mcp_licensed_retrieval/run.py")
    e2 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e2)
    assert all(digest(folder / n) == h for n, h in CORPUS_HASHES.items())
    sources = json.loads((folder / "sources.json").read_text())
    versions = json.loads((folder / "versions.json").read_text())
    assert sources["license_url"] == e2.MANIFEST["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    e2.ARTS.update({a["key"]: {**a, **versions[a["key"]]} for a in sources["articles"]})
    corpus = sorted(read_jsonl(folder / "corpus.jsonl"), key=lambda x: x["id"])
    assert len(corpus) == len({x["id"] for x in corpus}) == 265 and len(e2.ARTS) == 4
    for key, art in e2.ARTS.items():
        source = folder / (key + ".pdf")
        assert digest(source) == art["sha256"]
        pdf = PdfReader(source)
        assert len(pdf.pages) == art["pages"]
        pages = {}
        for row in [r for r in corpus if r["paper"] == key]:
            i = row["page"]
            assert 1 <= i <= art["pages"] and row["edition"] == art["sha256"]
            assert row["doi"] == art["doi"]
            if i not in pages:
                t = re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", pdf.pages[i-1].extract_text())
                pages[i] = " ".join(unicodedata.normalize("NFKC", t).split())
            assert 0 < len(row["text"]) <= 3600
            assert pages[i][row["start_char"]:row["end_char"]] == row["text"]
            assert sha256(row["text"].encode()).hexdigest() == row["sha256"]
    assert {r["paper"] for r in corpus} == set(e2.ARTS)
    return corpus, e2


async def trial(engine, corpus, strategies, e2):
    from app.evidence.service import EvidenceService
    from app.evidence.sql_repository import SQLRepository, grants
    from mcp import Client
    from sqlalchemy import delete, insert
    stored = e2.index(engine, corpus, None)
    provider_calls = 0

    def forbidden(*args, **kwargs):
        nonlocal provider_calls
        provider_calls += 1
        raise RuntimeError("Unexpected model call")

    service = EvidenceService(SQLRepository(engine), scoped_dense=forbidden,
                              retrieval_mode="bm25")
    rows = []
    manifest = {}
    for key, (r, expected) in stored.items():
        manifest[key] = {"id": r["id"], "source": r["paper"], "edition": r["edition"],
                         "page": r["page"], "url": expected.url, "sha256": r["sha256"],
                         "chars": len(expected.text), "license_url": expected.license_url,
                         "doi": expected.doi, "locator": expected.locator}
    with e2.wire(service, e2.READER) as endpoint:
        assert endpoint.startswith("http://127.0.0.1:")
        async with Client(endpoint, read_timeout_seconds=30) as client:
            for row in strategies:
                for mode in MODES:
                    start = perf_counter()
                    rankings, search_ms, fetched, fetch_ms = [], [], [], []
                    for query in row[mode]:
                        t = perf_counter()
                        result = await client.call_tool("search", {"query": query})
                        search_ms.append(round((perf_counter()-t)*1000, 3))
                        assert not result.is_error
                        refs = result.structured_content["results"]
                        assert len(refs) <= 5
                        ids = [ref["id"] for ref in refs]
                        assert len(ids) == len(set(ids))
                        for ref in refs:
                            assert ref == stored[ref["id"]][1].listing()
                        rankings.append(ids)
                    pool = fuse(rankings)
                    for key in pool[:5]:
                        t = perf_counter()
                        result = await client.call_tool("fetch", {"id": key})
                        fetch_ms.append(round((perf_counter()-t)*1000, 3))
                        assert not result.is_error
                        assert result.structured_content == stored[key][1].document()
                        fetched.append(key)
                    lengths = {key: manifest[key]["chars"] for key in fetched}
                    rows.append({"id": row["id"], "method": mode, "searches": rankings,
                                 "search_ms": search_ms, "fused": pool, "fetched": fetched,
                                 "fetch_ms": fetch_ms, "fetched_chars": sum(lengths.values()),
                                 "packs": {f"{n}/{chars}": pack(fetched, lengths, n, chars)
                                           for n, chars in LIMITS},
                                 "wall_ms": round((perf_counter()-start)*1000, 3),
                                 "listing_verified": True, "exact_fresh_fetch_verified": True})
            # Isolated post-run revocation challenge outside all retrieval metrics.
            key = min(stored)
            first = await client.call_tool("fetch", {"id": key})
            assert not first.is_error and first.structured_content == stored[key][1].document()
            with engine.begin() as conn:
                conn.execute(delete(grants).where(grants.c.principal == e2.READER,
                                                  grants.c.item_id == key))
            denied = await client.call_tool("fetch", {"id": key})
            unknown = await client.call_tool("fetch", {"id": "ev1_"+"f"*64})
            assert denied.is_error and unknown.is_error and denied.content == unknown.content
            with engine.begin() as conn:
                conn.execute(insert(grants), {"principal": e2.READER, "item_id": key})
            restored = await client.call_tool("fetch", {"id": key})
            assert not restored.is_error and restored.structured_content == stored[key][1].document()
    assert provider_calls == 0
    return {"rows": rows, "approved_metadata": manifest,
            "method_calls": sum(len(r["searches"])+len(r["fetched"]) for r in rows),
            "rights_check_calls": 4, "rights_check_id": key,
            "revocation_and_restore_verified": True, "provider_calls": provider_calls,
            "generation_calls": 0, "external_ai_hosts": 0,
            "transport": "official MCP SDK / local TCP / scoped PostgreSQL / BM25-only"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("fixture", "questions", "strategies", "pg-bin", "scratch", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args()
    strategies = query_input(args.questions, args.strategies)
    corpus, e2 = corpus_input(args.fixture)
    with e2.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as engine:
        result = asyncio.run(trial(engine, corpus, strategies, e2))
    result.update({"private_cluster_stopped": True, "question_sha256": digest(args.questions),
                   "strategy_sha256": digest(args.strategies), "runner_sha256": digest(Path(__file__)),
                   "protocol_sha256": digest(Path(__file__).with_name("README.md")),
                   "corpus_sha256": CORPUS_HASHES["corpus.jsonl"]})
    with args.out.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(f"Completed {len(result['rows'])} retrieval rows and {result['method_calls']} tool calls.")


if __name__ == "__main__":
    main()
