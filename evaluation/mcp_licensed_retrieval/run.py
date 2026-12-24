"""Frozen licensed excerpt retrieval, real local encoder + scoped PG + MCP over TCP.

Input files must be the independently reviewed, owner-approved open research fixture.
No private documents, Internet calls or generation; operator supplies cached vectors.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean
from time import perf_counter

from app.evidence.excerpt_embeddings import (
    EncoderProfile,
    index_approved_excerpt,
    provision_excerpt_store,
    scoped_excerpt_ranker,
)
from app.evidence.service import Evidence, EvidenceService
from app.evidence.sql_repository import (
    SQLRepository,
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from mcp import Client
from pypdf import PdfReader
from sqlalchemy import insert

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation" / "mcp_pgvector_smoke"))
from run import private_cluster, wire

PROFILE = EncoderProfile(
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2:onnx-fp32",
    "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
    384,
)
READER = "licensed-evaluation"
PROTOCOL = json.loads((Path(__file__).with_name("protocol.json")).read_text())
MANIFEST = json.loads(
    (ROOT / "evaluation/mcp_licensed_smoke/manifest.json").read_text()
)
ARTS = {a["key"]: a for a in MANIFEST["articles"]}


def digest(b):
    return sha256(b).hexdigest()


def read_jsonl(path):
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


def inputs(folder, c_name="corpus.jsonl", q_name="queries.jsonl"):
    frozen = json.loads((folder / "frozen_manifest.json").read_text("utf-8"))
    for filename in (c_name, q_name):
        if digest((folder / filename).read_bytes()) != frozen["hashes"][filename]:
            raise ValueError(f"Frozen dataset changed: {filename}")
    corpus = sorted(read_jsonl(folder / c_name), key=lambda r: r["id"])
    qs = sorted(read_jsonl(folder / q_name), key=lambda r: r["id"])
    assert len({r["id"] for r in corpus}) == len(corpus)
    assert len({q["id"] for q in qs}) == len(qs)
    ids = {r["id"] for r in corpus}
    pages = {}
    for key, article in ARTS.items():
        pdf = folder / (key + ".pdf")
        assert digest(pdf.read_bytes()) == article["sha256"]
        reader = PdfReader(pdf)
        assert len(reader.pages) == article["pages"]
        for i in sorted({r["page"] for r in corpus if r["paper"] == key}):
            page_text = re.sub(
                r"(?<=[a-z])-\s*\n(?=[a-z])", "", reader.pages[i - 1].extract_text()
            )
            pages[key, i] = " ".join(unicodedata.normalize("NFKC", page_text).split())
    for r in corpus:
        assert r["paper"] in ARTS and r["doi"] == ARTS[r["paper"]]["doi"]
        assert (
            pages[r["paper"], r["page"]][r["start_char"] : r["end_char"]] == r["text"]
        )
        assert (
            r["sha256"] == digest(r["text"].encode())
            and r["edition"] == ARTS[r["paper"]]["sha256"]
        )
        assert (
            0 < len(r["text"]) <= 3600 and 1 <= r["page"] <= ARTS[r["paper"]]["pages"]
        )
    for q in qs:
        assert isinstance(q["answerable"], bool) and 0 < len(q["question"]) <= 512
        groups = q.get("groups", [[x] for x in q["gold"]])
        assert all(g and set(g) <= ids for g in groups)
        assert bool(groups) == q["answerable"]
    texts = [r["text"] for r in corpus] + [q["question"] for q in qs]
    return corpus, qs, texts


def index(engine, corpus, encoded):
    Base.metadata.create_all(engine)
    manifest_metadata.create_all(engine)
    provision_excerpt_store(engine)
    stored = {}
    scoped_pages = defaultdict(list)
    for r in corpus:
        scoped_pages[r["paper"], r["page"]].append(r)
    with engine.begin() as conn:
        for key, a in ARTS.items():
            conn.execute(
                insert(papers),
                {
                    "document_id": key,
                    "title": a["title"],
                    "source_filename": key + ".pdf",
                    "content_hash": a["sha256"],
                    "doi": a["doi"],
                    "page_count": a["pages"],
                },
            )
        for serial, r in enumerate(corpus):
            a = ARTS[r["paper"]]
            locator = r.get("locator") or str(r["id"])
            url = a["publisher"] + "/pdf#page=" + str(r["page"])
            item = Evidence(
                r["paper"],
                a["sha256"],
                locator,
                a["title"],
                r["text"],
                url,
                r["page"],
                a["doi"],
                None,
                f"{a['authors']} ({a['year']}); excerpt normalized from the publisher PDF",
                MANIFEST["license_url"],
            )
            assert item.id not in stored
            stored[item.id] = (r, item)
            # Reconstruct a local same-page parent from released passages only, to verify
            # exact slice registration, not to feed neighbors to an encoder.
            page = scoped_pages[r["paper"], r["page"]]
            parts = [x["text"] for x in page]
            which = next(i for i, x in enumerate(page) if x["id"] == r["id"])
            parent = "\n".join(parts)
            start = sum(len(x) + 1 for x in parts[:which])
            assert parent[start : start + len(item.text)] == item.text
            key = f"x{serial:04d}"
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": key,
                    "document_id": r["paper"],
                    "chunk_index": serial,
                    "chunk_text": parent,
                    "pdf_page_index": r["page"] - 1,
                    "pdf_page_number": r["page"],
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": r["paper"],
                    "document_hash": a["sha256"],
                    "chunk_id": key,
                    "start_char": start,
                    "char_count": len(item.text),
                    "source_key": item.source,
                    "edition": item.edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": url,
                    "doi": item.doi,
                    "isbn": None,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": True,
                },
            )
            conn.execute(insert(grants), {"principal": READER, "item_id": item.id})
    if encoded is not None:  # The optional lexical-only smoke stores no vectors.
        for item_id in stored:
            assert index_approved_excerpt(
                engine, READER, item_id, PROFILE, encoded.__getitem__
            )
    return stored


def score(ids, packed, q):
    groups = [set(g) for g in q.get("groups", [[x] for x in q["gold"]])]
    if not groups:
        return {"empty": not ids, "n": len(ids)}
    truth = set.union(*groups)
    hits = sum(bool(g & set(ids)) for g in groups)
    return {
        "hit1": bool(set(ids[:1]) & truth),
        "hit5": bool(set(ids) & truth),
        "complete5": hits == len(groups),
        "groups_found": hits,
        "groups_n": len(groups),
        "packed_complete": all(g & set(packed) for g in groups),
        "rr5": next((1 / i for i, x in enumerate(ids, 1) if x in truth), 0.0),
    }


async def run(engine, corpus, qs, encoded):
    started = perf_counter()
    stored = index(engine, corpus, encoded)
    indexed = perf_counter() - started
    ranker = scoped_excerpt_ranker(engine, PROFILE, encoded.__getitem__)
    rows = []
    calls = 0
    by_mode = {}
    for mode in PROTOCOL["methods"]:
        service = EvidenceService(
            SQLRepository(engine), scoped_dense=ranker, retrieval_mode=mode
        )
        with wire(service, READER) as endpoint:
            async with Client(endpoint, read_timeout_seconds=20) as client:
                for q in qs:
                    start = perf_counter()
                    result = await client.call_tool("search", {"query": q["question"]})
                    calls += 1
                    assert not result.is_error
                    search_ms = (perf_counter() - start) * 1000
                    refs = result.structured_content["results"]
                    ranked, packed = [], []
                    chars = 0
                    for ref in refs:
                        f = await client.call_tool("fetch", {"id": ref["id"]})
                        calls += 1
                        assert not f.is_error
                        entry, expected = stored[ref["id"]]
                        assert f.structured_content == expected.document()
                        ranked.append(entry["id"])
                        n = len(f.structured_content["text"])
                        if len(packed) < 3 and chars + n <= 2400:
                            packed.append(entry["id"])
                            chars += n
                    rows.append(
                        {
                            "id": q["id"],
                            "answerable": q["answerable"],
                            "method": mode,
                            "ranked": ranked,
                            "packed": packed,
                            "packed_chars": chars,
                            "search_ms_precomputed_query_vector": round(search_ms, 3),
                            "search_and_fetch_ms": round(
                                (perf_counter() - start) * 1000, 3
                            ),
                            **score(ranked, packed, q),
                        }
                    )
        yes = [r for r in rows if r["method"] == mode and r["answerable"]]
        no = [r for r in rows if r["method"] == mode and not r["answerable"]]
        by_mode[mode] = {
            "answerable": len(yes),
            "insufficient": len(no),
            **{
                k: sum(r[k] for r in yes)
                for k in [
                    "hit1",
                    "hit5",
                    "complete5",
                    "packed_complete",
                    "groups_found",
                    "groups_n",
                ]
            },
            "mrr5": round(mean(r["rr5"] for r in yes), 4),
            "insufficient_returning_empty": sum(r["empty"] for r in no),
            "mean_search_ms_precomputed_query_vector": round(
                mean(r["search_ms_precomputed_query_vector"] for r in yes + no), 3
            ),
        }
    return {
        "counts": {
            "papers": len(ARTS),
            "passages": len(corpus),
            "questions": len(qs),
            "real_sdk_tool_calls": calls,
            "generation_calls": 0,
            "external_ai_hosts": 0,
        },
        "methods": by_mode,
        "local_pg_index_seconds_precomputed_vectors": round(indexed, 3),
        "rows": rows,
    }


def canonical_texts(texts):
    return (
        json.dumps(texts, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run"])
    parser.add_argument("--fixture-dir", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--vectors", type=Path)
    parser.add_argument("--encoder-receipt", type=Path)
    parser.add_argument("--pg-bin", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    corpus, qs, texts = inputs(args.fixture_dir)
    s = canonical_texts(texts)
    if args.action == "prepare":
        args.inputs.write_bytes(s)
        print("Frozen encoder input:", len(texts), "texts; SHA256", digest(s))
        return
    assert args.inputs.read_bytes() == s, "frozen encoder inputs changed; stop"
    assert all(
        [args.vectors, args.encoder_receipt, args.pg_bin, args.scratch, args.out]
    )
    receipt = json.loads(args.encoder_receipt.read_text(encoding="utf-8"))
    assert receipt["model_id"] == PROFILE.model_id.removesuffix(":onnx-fp32")
    assert (
        receipt["revision"] == PROFILE.revision
        and receipt["dimension"] == PROFILE.dimension
    )
    assert (
        receipt["variant"] == "model.onnx"
        and receipt["n"] == len(texts)
        and receipt["local_only"] is True
    )
    if receipt["input_file_sha256"] != digest(s) or receipt[
        "vector_file_sha256"
    ] != digest(args.vectors.read_bytes()):
        raise ValueError("Encoder receipt does not match frozen inputs and vectors")
    vectors = json.loads(args.vectors.read_text(encoding="utf-8"))
    assert len(vectors) == len(texts)
    encoded = {}
    for t, v in zip(texts, vectors, strict=True):
        w = PROFILE.vector(v)
        assert abs(math.sqrt(sum(x * x for x in w)) - 1) < 0.001
        if t in encoded:
            assert encoded[t] == w
        encoded[t] = w
    with private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as engine:
        result = asyncio.run(run(engine, corpus, qs, encoded))
    result.update(
        {
            "source_file_sha256": PROTOCOL["paper_sha256"],
            "input_texts_sha256": digest(s),
            "protocol_sha256": digest(
                Path(__file__).with_name("protocol.json").read_bytes()
            ),
            "corpus_sha256": digest((args.fixture_dir / "corpus.jsonl").read_bytes()),
            "queries_sha256": digest((args.fixture_dir / "queries.jsonl").read_bytes()),
            "vector_file_sha256": digest(args.vectors.read_bytes()),
            "encoder_receipt": json.loads(args.encoder_receipt.read_text()),
            "private_cluster_stopped": True,
        }
    )
    args.out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    print(
        json.dumps({"counts": result["counts"], "methods": result["methods"]}, indent=2)
    )


if __name__ == "__main__":
    main()
