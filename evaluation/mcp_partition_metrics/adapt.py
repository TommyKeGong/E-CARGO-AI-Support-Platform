"""V2 source-label/geometry adapter; source verification only, no ranking read."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

import pypdf

ROOT = Path(__file__).resolve().parents[1]
PINNED = {
    "mcp_partition_feasibility/independent/joint-parents-blind.json": "5b02bef9b8aa57e0d270d11e715156ee152f58da63bebc474d737e9f6cb63442",
    "mcp_partition_feasibility/independent/joint-children-metadata.json": "c37a3e6570cfa4b247ce4052d9bc5eccccfe5ce57c5906cb7d808e1da3782ce6",
    "mcp_partition_questions/answer-key.json": "5e535bcd0ee66f848cbd5f7e13e9dd84706937ae2cd8397a754b51f589fbeb55",
    "mcp_partition_questions/queries.json": "66221b2ed17c545233a34654acb24fb88d72f221590677220b43d6c84bfbb612",
    "mcp_partition_independent_review/review.json": "5ce2c1caab005c85964895377eba16727bd3b750029621b81421460a11caef90",
    "mcp_boundary_comparison/scoring/canonical-pages-six.json": "a614378c92c4606d770cbb75f32e9d224fdf11b6633b3278c497212dcafdab52",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(name):
    raw = (ROOT / name).read_bytes()
    if sha(raw) != PINNED[name]:
        raise ValueError("Frozen metadata hash changed")
    return json.loads(raw)


def normalize(s):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", s)
        ).split()
    )


def adapt(paths):
    if pypdf.__version__ != "6.21.4":
        raise ValueError("Extractor mismatch")
    parents_raw, children_raw, author, queries, review, sidecar = (
        read(name) for name in PINNED
    )
    if set(paths) != {"agra", "privacy", "maintenance"}:
        raise ValueError("Exact three source paths required")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    pdfs = {k: pypdf.PdfReader(v) for k, v in paths.items()}
    editions = {k: sha(v.read_bytes()) for k, v in paths.items()}
    canonical = {(p["paper"], p["edition"], p["physical_pdf_page"]): p for p in sidecar}
    pages = {}

    def page(source, edition, pg):
        if editions[source] != edition:
            raise ValueError("Source edition mismatch")
        key = source, edition, pg
        if key not in pages:
            p = normalize(pdfs[source].pages[pg - 1].extract_text())
            receipt = canonical[key]
            if (
                sha(p.encode()) != receipt["normalized_page_sha256"]
                or len(p) != receipt["normalized_chars"]
            ):
                raise ValueError("Canonical page hash mismatch")
            pages[key] = p
        return pages[key], canonical[key]["normalized_page_sha256"]

    parents = {}
    for p in parents_raw:
        source, edition, pg = p["source"], p["edition_sha256"], p["physical_page"]
        body, ph = page(source, edition, pg)
        lo, hi = p["start"], p["end"]
        assert (
            0 <= lo < hi <= len(body)
            and sha(body[lo:hi].encode()) == p["parent_sha256"]
        )
        if p["id"] in parents:
            raise ValueError("Duplicate parent")
        parents[p["id"]] = {
            "id": p["id"],
            "paper": source,
            "edition": edition,
            "page": pg,
            "page_sha256": ph,
            "start": lo,
            "end": hi,
            "parent_sha256": p["parent_sha256"],
        }
    children = []
    for r in children_raw:
        p = parents[r["parent_id"]]
        assert (r["source"], r["edition_sha256"], r["physical_page"]) == (
            p["paper"],
            p["edition"],
            p["page"],
        )
        lo, hi = r["start"], r["end"]
        body, _ = page(p["paper"], p["edition"], p["page"])
        assert (
            p["start"] <= lo < hi <= p["end"]
            and sha(body[lo:hi].encode()) == r["sha256"]
        )
        children.append(
            {
                "id": f"{r['arm']}:{r['parent_id']}:{r['ordinal']}",
                "parent_id": r["parent_id"],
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

    def ref(r, expected, id):
        p = parents[r["parent_id"]]
        lo, hi = r["start"], r["end"]
        assert expected == p["paper"] == r["source"]
        assert p["edition"] == r["edition_sha256"] and p["page"] == r["physical_page"]
        assert p["start"] <= lo < hi <= p["end"]
        if "parent_sha256" in r:
            assert r["parent_sha256"] == p["parent_sha256"]
        s = r.get("span_sha256", r.get("sha256"))
        body, _ = page(p["paper"], p["edition"], p["page"])
        assert sha(body[lo:hi].encode()) == s
        return {
            "id": id,
            "paper": p["paper"],
            "edition": p["edition"],
            "page": p["page"],
            "page_sha256": p["page_sha256"],
            "start": lo,
            "end": hi,
            "char_cost": hi - lo,
            "parent_id": p["id"],
            "span_sha256": s,
        }

    auth = []
    ind = []
    sources = {}
    for q in author:
        id = q["id"]
        source = q["source"]
        if q["case_type"] not in ("positive", "scope_insufficient"):
            raise ValueError("Unexpected case type")
        answerable = q["case_type"] == "positive"
        sources[id] = [source, editions[source]]
        groups = []
        for i, c in enumerate(q["claims"], 1):
            # The frozen author supplied no alternatives. Unknown shapes
            # fail closed rather than inventing semantics.
            assert not c["acceptable_alternatives"]
            groups.append(
                {
                    "id": f"G{i}",
                    "alternatives": [
                        [
                            ref(r, source, f"{id}:author:G{i}:A1:R{j}")
                            for j, r in enumerate(c["required_spans"], 1)
                        ]
                    ],
                }
            )
        auth.append({"id": id, "answerable": answerable, "groups": groups})
        other = review[id]
        assert other["answerability"] in ("supported", "unsupported_in_supplied_bank")
        assert (other["answerability"] == "supported") == answerable
        groups = []
        for g in other["essential_propositions"]:
            groups.append(
                {
                    "id": g["id"],
                    "alternatives": [
                        [
                            ref(r, source, f"{id}:independent:{g['id']}:A{i}:R{j}")
                            for j, r in enumerate(alt, 1)
                        ]
                        for i, alt in enumerate(g["support_or_of_and"], 1)
                    ],
                }
            )
        ind.append({"id": id, "answerable": answerable, "groups": groups})
    assert set(sources) == set(review) == {q["id"] for q in queries}
    return {
        "metadata_pins": PINNED,
        "parents": list(parents.values()),
        "children": children,
        "reviewers": {"author": auth, "independent": ind},
        "sources": sources,
        "query_hashes": {q["id"]: sha(q["question"].encode()) for q in queries},
        "source_text_emitted": False,
        "ranking_read": False,
    }


def main():
    ap = argparse.ArgumentParser()
    for k in ("agra", "privacy", "maintenance"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    args = ap.parse_args()
    print(json.dumps(adapt(vars(args)), indent=2))


if __name__ == "__main__":
    main()
