"""Exact source validation of sealed V3 natural labels; no retrieval I/O."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

import pypdf

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    "mcp_natural_boundary/queries.json": "39484dfa77eee50e2038f14ee4384a45366fc4c8a2b5f4e9b9cba835f5d68777",
    "mcp_natural_boundary/scope.json": "a5f1cf43e676b33cbab95027c25065db70ec634e423218e60705edaebbfc9855",
    "mcp_natural_boundary/review-a.json": "90f5f932d5ed376f08b2cc8fcf16cdfb7d0e1e8a1909b23559e678158dbf2058",
    "mcp_natural_boundary/review-b.json": "20a881c02ff06981e6dce2488423b1c094d8d09c0ba85860cf284f47a264b0e4",
    "mcp_partition_feasibility/independent/joint-parents-blind.json": "5b02bef9b8aa57e0d270d11e715156ee152f58da63bebc474d737e9f6cb63442",
    "mcp_partition_feasibility/independent/joint-children-metadata.json": "c37a3e6570cfa4b247ce4052d9bc5eccccfe5ce57c5906cb7d808e1da3782ce6",
    "mcp_boundary_comparison/scoring/canonical-pages-six.json": "a614378c92c4606d770cbb75f32e9d224fdf11b6633b3278c497212dcafdab52",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(name):
    raw = (ROOT / name).read_bytes()
    if sha(raw) != PINS[name]:
        raise ValueError("Frozen receipt mismatch")
    return json.loads(raw)


def normalize(s):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", s)
        ).split()
    )


def adapt(paths):
    assert pypdf.__version__ == "6.21.4"
    queries, scope, review_a, review_b, raw_parents, raw_children, sidecar = (
        read(name) for name in PINS
    )
    if (
        sha((ROOT / "mcp_natural_boundary/PROTOCOL.md").read_bytes())
        != "66efc42b213b0d6cf0fc150008f852debbfd7ecb6a551304a724c82ee80e8dda"
    ):
        raise ValueError("Frozen natural experiment protocol changed")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    editions = {k: sha(v.read_bytes()) for k, v in paths.items()}
    pdfs = {k: pypdf.PdfReader(v) for k, v in paths.items()}
    canonical = {(r["paper"], r["edition"], r["physical_pdf_page"]): r for r in sidecar}
    cache = {}

    def page(paper, edition, pg):
        assert edition == editions[paper]
        key = paper, edition, pg
        if key not in cache:
            s = normalize(pdfs[paper].pages[pg - 1].extract_text())
            assert (
                sha(s.encode()) == canonical[key]["normalized_page_sha256"]
                and len(s) == canonical[key]["normalized_chars"]
            )
            cache[key] = s
        return cache[key], canonical[key]["normalized_page_sha256"]

    parents = {}
    for p in raw_parents:
        paper, edition, pg = p["source"], p["edition_sha256"], p["physical_page"]
        t, ph = page(paper, edition, pg)
        lo, hi = p["start"], p["end"]
        assert 0 <= lo < hi <= len(t) and sha(t[lo:hi].encode()) == p["parent_sha256"]
        assert p["id"] not in parents
        parents[p["id"]] = {
            "id": p["id"],
            "paper": paper,
            "edition": edition,
            "page": pg,
            "page_sha256": ph,
            "start": lo,
            "end": hi,
            "parent_sha256": p["parent_sha256"],
        }
    children = []
    for r in raw_children:
        p = parents[r["parent_id"]]
        assert (r["source"], r["edition_sha256"], r["physical_page"]) == (
            p["paper"],
            p["edition"],
            p["page"],
        )
        lo, hi = r["start"], r["end"]
        t, _ = page(p["paper"], p["edition"], p["page"])
        assert (
            p["start"] <= lo < hi <= p["end"] and sha(t[lo:hi].encode()) == r["sha256"]
        )
        children.append(
            {
                "id": f"{r['arm']}:{r['parent_id']}:{r['ordinal']}",
                "parent_id": p["id"],
                "arm": r["arm"],
                "ordinal": r["ordinal"],
                "paper": p["paper"],
                "edition": p["edition"],
                "page": p["page"],
                "page_sha256": p["page_sha256"],
                "start": lo,
                "end": hi,
                "len": r["unicode_chars"],
                "span_sha256": r["sha256"],
            }
        )

    def ref(raw, paper, id):
        p = parents[raw["parent_id"]]
        lo, hi = raw["start"], raw["end"]
        assert p["paper"] == paper and p["start"] <= lo < hi <= p["end"]
        t, _ = page(paper, p["edition"], p["page"])
        assert sha(t[lo:hi].encode()) == raw["sha256"]
        return {
            "id": id,
            "parent_id": p["id"],
            "paper": paper,
            "edition": p["edition"],
            "page": p["page"],
            "page_sha256": p["page_sha256"],
            "start": lo,
            "end": hi,
            "char_cost": hi - lo,
            "span_sha256": raw["sha256"],
        }

    converted = {}
    assert set(scope) == {q["id"] for q in queries}
    for reviewer, review in (("review-a", review_a), ("review-b", review_b)):
        assert set(review) == set(scope)
        result = {}
        for id, r in review.items():
            assert r["status"] in ("complete", "partial", "insufficient", "uncertain")
            points = []
            for i, g in enumerate(r["points"], 1):
                points.append(
                    {
                        "alternatives": [
                            [
                                ref(v, scope[id], f"{id}:{reviewer}:P{i}:A{j}:R{k}")
                                for k, v in enumerate(alt, 1)
                            ]
                            for j, alt in enumerate(g["alternatives"], 1)
                        ]
                    }
                )
            result[id] = {"status": r["status"], "points": points}
        converted[reviewer] = result
    return {
        "pins": PINS,
        "parents": list(parents.values()),
        "children": children,
        "reviewers": converted,
        "scopes": {id: [paper, editions[paper]] for id, paper in scope.items()},
        "query_hashes": {q["id"]: sha(q["question"].encode()) for q in queries},
        "ranking_read": False,
        "source_text_emitted": False,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for paper in ("agra", "privacy", "maintenance"):
        ap.add_argument(f"--{paper}", type=Path, required=True)
    print(json.dumps(adapt(vars(ap.parse_args())), indent=2))
