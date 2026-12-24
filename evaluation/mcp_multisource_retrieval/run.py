"""E3 preregistered four-paper diagnostic; never ranked using answer/support labels.

Actual scoped PostgreSQL candidate retrieval and local TCP MCP tools. Source round robin
and MMR are evaluation-only candidates; no deployment path imports this module.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import itertools
import json
import re
from collections import deque
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np
from app.evidence.excerpt_embeddings import scoped_excerpt_ranker
from app.evidence.service import EvidenceService, lexical
from app.evidence.sql_repository import SQLRepository
from mcp import Client

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "e2eval", ROOT / "evaluation/mcp_licensed_retrieval/run.py"
)
e2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e2)
E2_ARTS = dict(e2.ARTS)
METHODS = ("bm25", "dense", "hybrid", "hybrid_round_robin20", "hybrid_mmr20")
FROZEN_E3_MANIFEST_SHA = (
    "6be9bdf8bdff1a95faf43bce4c9a739bdfd9165429ba5e2d2e1b0dc0acadedea"
)
FROZEN_E2_MANIFEST_SHA = (
    "37e7c2dde22c750cb780e0d0793a57977e1175930a16064a88acfef5cf2804b4"
)
FROZEN_PROTOCOL_SHA = "f6e4285724c202aedd500280ed97e6e7435b974c0afae6547124051ea32663d4"


def verify_frozen_inputs(e2dir, e3dir):
    for filename, expected in (
        (e2dir / "frozen_manifest.json", FROZEN_E2_MANIFEST_SHA),
        (e3dir / "frozen_manifest.json", FROZEN_E3_MANIFEST_SHA),
        (Path(__file__).with_name("protocol.json"), FROZEN_PROTOCOL_SHA),
    ):
        if e2.digest(filename.read_bytes()) != expected:
            raise ValueError(f"Unexpected frozen revision: {filename.name}")
    frozen = json.loads((e3dir / "frozen_manifest.json").read_text())
    for name in (
        "sources.json",
        "versions.json",
        "corpus-metadata.jsonl",
        "corpus.jsonl",
        "new-corpus.jsonl",
        "queries.jsonl",
    ):
        if e2.digest((e3dir / name).read_bytes()) != frozen["hashes"][name]:
            raise ValueError(f"Frozen E3 dataset changed: {name}")
    if e2.digest((e2dir / "corpus.jsonl").read_bytes()) != frozen["distractor_sha256"]:
        raise ValueError("Fixed E2 distractor corpus changed")


def derive(e2dir, e3dir):
    verify_frozen_inputs(e2dir, e3dir)
    e2.ARTS = dict(E2_ARTS)
    old, _, _ = e2.inputs(e2dir)
    sources = json.loads((e3dir / "sources.json").read_text())
    assert sources["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    versions = json.loads((e3dir / "versions.json").read_text())
    arts = {x["key"]: {**x, **versions[x["key"]]} for x in sources["articles"]}
    assert len(arts) == 2 and not (set(arts) & set(E2_ARTS))
    e2.ARTS = arts
    new, questions, _ = e2.inputs(e3dir, c_name="new-corpus.jsonl")
    e2.ARTS = dict(E2_ARTS, **arts)
    corpus = sorted(old + new, key=lambda r: r["id"])
    frozen = json.loads((e3dir / "frozen_manifest.json").read_text())
    assert (
        e2.digest((e3dir / "corpus.jsonl").read_bytes())
        == frozen["hashes"]["corpus.jsonl"]
    )
    assert (
        sorted(e2.read_jsonl(e3dir / "corpus.jsonl"), key=lambda r: r["id"]) == corpus
    )
    assert len(corpus) == len({r["id"] for r in corpus})
    texts = [r["text"] for r in corpus] + [q["question"] for q in questions]
    return corpus, questions, texts


def diversified(order, by_id, scores, embeddings, method):
    pool = order[:20]
    if method == "hybrid_round_robin20":
        queues = {}
        for key in pool:
            queues.setdefault(by_id[key].source, deque()).append(key)
        chosen = []
        while len(chosen) < 5 and any(queues.values()):
            for group in queues.values():
                if group and len(chosen) < 5:
                    chosen.append(group.popleft())
        return chosen
    if method != "hybrid_mmr20":
        raise ValueError("Unknown experimental method")
    if not pool:
        return []
    selected = [pool[0]]
    remain = pool[1:]
    maximum = scores[pool[0]]
    while remain and len(selected) < 5:

        def value(k):
            cosine = max(
                [0.0] + [float(np.dot(embeddings[k], embeddings[s])) for s in selected]
            )
            return 0.7 * scores[k] / maximum - 0.3 * cosine

        winner = min(remain, key=lambda k: (-value(k), k))
        selected.append(winner)
        remain.remove(winner)
    return selected


class DiagnosticService(EvidenceService):
    def __init__(self, repo, ranker, method, vectors):
        super().__init__(
            repo,
            scoped_dense=ranker,
            retrieval_mode=method if method in METHODS[:3] else "hybrid",
        )
        self.method, self.vectors = method, vectors

    def search(self, principal, q):
        if self.method in METHODS[:3]:
            return super().search(principal, q)
        if not isinstance(q, str) or not 1 <= len(q.strip()) <= 512 or len(q) > 512:
            raise ValueError("Invalid input")
        doi = re.search(r"\b10\.\d{4,9}/[^\s]+", q, re.IGNORECASE)
        isbn = re.search(
            r"\bISBN(?:-1[03])?[\s:]+([0-9X][0-9X -]{8,20}[0-9X])", q, re.IGNORECASE
        )
        rows = self.repository.visible(
            principal,
            doi=doi.group().rstrip(".,;").casefold() if doi else None,
            isbn=re.sub(r"[\s-]", "", isbn[1]).upper() if isbn else None,
        )
        if not rows:
            return {"results": []}
        by_id = {x.id: x for x in rows}
        scores = {}
        for ranking in [lexical(q, rows), self.scoped_dense(principal, q, rows)]:
            for rank, item in enumerate(
                dict.fromkeys(k for k in ranking if k in by_id), 1
            ):
                scores[item] = scores.get(item, 0) + 1 / (60 + rank)
        if (doi or isbn) and not scores:
            # Exact identifier with no scored vectors: preserve plain baseline fallback.
            return {"results": [by_id[k].listing() for k in sorted(by_id)[:5]]}
        order = sorted(scores, key=lambda k: (-scores[k], k))
        chosen = diversified(order, by_id, scores, self.vectors, self.method)
        return {"results": [by_id[k].listing() for k in chosen]}


def oracle_possible(ids, q, lengths):
    # Diagnostic ONLY. The host does not know qrels or see oracle-selected items.
    if not q["answerable"]:
        return None
    return any(
        sum(lengths[i] for i in subset) <= 2400
        and all(set(subset) & set(group) for group in q["groups"])
        for n in range(1, min(3, len(ids)) + 1)
        for subset in itertools.combinations(ids, n)
    )


def measures(rows):
    good = [r for r in rows if r["answerable"]]
    no = [r for r in rows if not r["answerable"]]
    met = {}
    for key in (
        "hit1",
        "hit5",
        "complete5",
        "packed_complete",
        "oracle_pack_possible",
        "groups_found",
        "groups_n",
    ):
        met[key] = sum(r[key] for r in good)
    met.update(
        n=len(good),
        controls=len(no),
        empty_controls=sum(r["empty"] for r in no),
        mrr5=round(mean(r["rr5"] for r in good), 4) if good else None,
    )
    return met


async def trial(engine, corpus, qs, encoded):
    stored = e2.index(engine, corpus, encoded)
    ranker = scoped_excerpt_ranker(engine, e2.PROFILE, encoded.__getitem__)
    embeddings = {
        k: np.asarray(encoded[item.text], dtype=np.float64)
        for k, (_, item) in stored.items()
    }
    all_rows = []
    counts = {}
    summary = {}
    for mode in METHODS:
        service = DiagnosticService(SQLRepository(engine), ranker, mode, embeddings)
        calls = 0
        rows = []
        with e2.wire(service, e2.READER) as endpoint:
            async with Client(endpoint, read_timeout_seconds=30) as client:
                for q in qs:
                    t = perf_counter()
                    search = await client.call_tool("search", {"query": q["question"]})
                    calls += 1
                    assert not search.is_error
                    listed = search.structured_content["results"]
                    assert len(listed) <= 5
                    ranked = []
                    packed = []
                    lengths = {}
                    used = 0
                    for entry in listed:
                        f = await client.call_tool("fetch", {"id": entry["id"]})
                        calls += 1
                        raw, expected = stored[entry["id"]]
                        assert (
                            not f.is_error
                            and f.structured_content == expected.document()
                        )
                        ranked.append(raw["id"])
                        lengths[raw["id"]] = len(expected.text)
                        if len(packed) < 3 and used + len(expected.text) <= 2400:
                            packed.append(raw["id"])
                            used += len(expected.text)
                    rows.append(
                        dict(
                            id=q["id"],
                            method=mode,
                            category=q["category"],
                            answerable=q["answerable"],
                            ranked=ranked,
                            packed=packed,
                            packed_chars=used,
                            oracle_pack_possible=oracle_possible(ranked, q, lengths),
                            search_and_fetch_ms=round((perf_counter() - t) * 1000, 2),
                            **e2.score(ranked, packed, q),
                        )
                    )
        counts[mode] = calls
        summary[mode] = {
            "all": measures(rows),
            "by_category": {
                category: measures([r for r in rows if r["category"] == category])
                for category in sorted({r["category"] for r in rows})
            },
        }
        all_rows.extend(rows)
    return {"methods": summary, "rows": all_rows, "tool_calls": counts}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["prepare", "run"])
    for k in ["e2-dir", "e3-dir", "inputs"]:
        p.add_argument("--" + k, type=Path, required=True)
    for k in ["vectors", "encoder-receipt", "pg-bin", "scratch", "out"]:
        p.add_argument("--" + k, type=Path)
    args = p.parse_args()
    corpus, qs, texts = derive(args.e2_dir, args.e3_dir)
    canonical = e2.canonical_texts(texts)
    if args.action == "prepare":
        args.inputs.write_bytes(canonical)
        print(
            f"Frozen corpus = {len(corpus)}, questions = {len(qs)}; SHA256 = {e2.digest(canonical)}"
        )
        return
    assert args.inputs.read_bytes() == canonical
    receipt = json.loads(args.encoder_receipt.read_text())
    assert receipt["input_file_sha256"] == e2.digest(canonical) and receipt[
        "vector_file_sha256"
    ] == e2.digest(args.vectors.read_bytes())
    assert (
        receipt["model_id"] == e2.PROFILE.model_id.removesuffix(":onnx-fp32")
        and receipt["revision"] == e2.PROFILE.revision
        and receipt["dimension"] == 384
        and receipt["local_only"] is True
        and receipt["variant"] == "model.onnx"
    )
    arr = json.loads(args.vectors.read_text())
    assert len(arr) == len(texts)
    encoded = {}
    for t, v in zip(texts, arr, strict=True):
        w = e2.PROFILE.vector(v)
        assert abs(np.linalg.norm(w) - 1) < 0.001
        if t in encoded:
            assert encoded[t] == w
        encoded[t] = w
    with e2.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as engine:
        output = asyncio.run(trial(engine, corpus, qs, encoded))
    output.update(
        papers=len(e2.ARTS),
        passages=len(corpus),
        questions=len(qs),
        generation_calls=0,
        external_ai_hosts=0,
        private_cluster_stopped=True,
        encoder=receipt,
        protocol_sha256=e2.digest(
            Path(__file__).with_name("protocol.json").read_bytes()
        ),
        frozen_query_sha256=e2.digest((args.e3_dir / "queries.jsonl").read_bytes()),
    )
    args.out.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({k: v["all"] for k, v in output["methods"].items()}, indent=2))


if __name__ == "__main__":
    main()
