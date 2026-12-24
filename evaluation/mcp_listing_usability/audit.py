"""M0 read-only historical listing collision audit; no DB, models, text or network."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
I1 = ROOT / "evaluation/mcp_decomposed_search/results/wire.json"
E2 = ROOT / "evaluation/mcp_licensed_retrieval/observed.json"
E3 = ROOT / "evaluation/mcp_multisource_retrieval/results/first-receipt.json"
M2 = ROOT / "evaluation/mcp_licensed_retrieval/frozen/corpus-metadata.jsonl"
M3 = ROOT / "evaluation/mcp_multisource_retrieval/frozen/corpus-metadata.jsonl"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def metadata(path):
    data = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    assert len(data) == len({r["id"] for r in data})
    return {
        r["id"]: {
            k: r[k]
            for k in (
                "paper",
                "page",
                "edition",
                "publisher",
                "title",
                "locator",
                "start_char",
                "end_char",
            )
        }
        for r in data
    }


def historical(path, meta, row_key):
    data = load(path)
    assert data["private_cluster_stopped"] is True
    lists = []
    for row in data[row_key]:
        ids = row["ranked"]
        assert len(ids) == len(set(ids)) <= 5 and set(ids) <= meta.keys()
        lists.append(
            (
                row["method"],
                row["id"],
                0,
                [
                    {
                        "id": key,
                        **meta[key],
                        "url": meta[key]["publisher"]
                        + f"/pdf#page={meta[key]['page']}",
                    }
                    for key in ids
                ],
            )
        )
    return lists


def i1(path, meta):
    data = load(path)
    universe = data["approved_metadata"]
    for r in data["rows"]:
        assert r["listing_verified"] and r["exact_fresh_fetch_verified"]
        for ids in r["searches"]:
            assert len(ids) == len(set(ids)) <= 5 and set(ids) <= universe.keys()
    lists = []
    for row in data["rows"]:
        for j, ids in enumerate(row["searches"]):
            items = []
            for key in ids:
                m = universe[key]
                ref = meta[m["id"]]
                assert (
                    m["edition"],
                    m["page"],
                    m["source"],
                    m["locator"],
                    m["url"],
                ) == (
                    ref["edition"],
                    ref["page"],
                    ref["paper"],
                    ref["locator"],
                    ref["publisher"] + f"/pdf#page={ref['page']}",
                )
                items.append({"id": m["id"], **ref, "url": m["url"]})
            lists.append((row["method"], row["id"], j, items))
    return lists


def counts(lists):
    result = Counter()
    for _, _, _, items in lists:
        result["searches"] += 1
        result["returned_positions"] += len(items)
        if not items:
            continue
        result["nonempty"] += 1
        groups = Counter((x["paper"], x["page"], x["url"]) for x in items)
        title_url = Counter((x["title"], x["url"]) for x in items)
        assert sorted(groups.values()) == sorted(title_url.values())
        repeats = sum(v - 1 for v in groups.values())
        result["searches_with_same_page_collision"] += bool(repeats)
        result["extra_same_page_positions"] += repeats
        result["distinct_collision_groups"] += sum(v > 1 for v in groups.values())
        result["positions_in_collision_groups"] += sum(
            v for v in groups.values() if v > 1
        )
        locate = Counter(
            (x["paper"], x["edition"], x["page"], x["locator"]) for x in items
        )
        result["extra_positions_with_exact_location"] += sum(
            v - 1 for v in locate.values()
        )
        # Neither source nor page alone distinguishes two excerpts from that page.
        with_page = Counter((x["title"], x["url"], x["page"]) for x in items)
        assert sorted(with_page.values()) == sorted(groups.values())
    keys = (
        "searches",
        "nonempty",
        "returned_positions",
        "searches_with_same_page_collision",
        "extra_same_page_positions",
        "distinct_collision_groups",
        "positions_in_collision_groups",
        "extra_positions_with_exact_location",
    )
    return {k: result[k] for k in keys}


def audit_set(lists, meta):
    # Anonymize source & excerpt keys globally, no title, URL, excerpt text or query.
    papers = {
        k: f"S{i + 1}"
        for i, k in enumerate(sorted({r["paper"] for r in meta.values()}))
    }
    ids = {k: f"X{i + 1:03}" for i, k in enumerate(sorted(meta))}
    all_rows = []
    for method, q, j, items in lists:
        example = []
        for x in items:
            example.append(
                {
                    "source": papers[x["paper"]],
                    "page": x["page"],
                    "anon_id": ids[x["id"]],
                    "start": x["start_char"],
                    "end": x["end_char"],
                    "title_chars": len(x["title"]),
                    "excerpt_chars": x["end_char"] - x["start_char"],
                }
            )
        all_rows.append(
            {
                "method": method,
                "question_id": q,
                "search_index": j,
                "positions": example,
            }
        )
    return {
        "all": counts(lists),
        "by_method": {
            m: counts([x for x in lists if x[0] == m])
            for m in sorted({x[0] for x in lists})
        },
        "listing_rows": all_rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    m2, m3 = metadata(M2), metadata(M3)
    data = {
        "inputs_sha256": {
            str(x.relative_to(ROOT)): digest(x) for x in (I1, E2, E3, M2, M3)
        },
        "I1": audit_set(i1(I1, m3), m3),
        "E2": audit_set(historical(E2, m2, "per_question"), m2),
        "E3": audit_set(historical(E3, m3, "rows"), m3),
        "scope": "I1 actual search listings verified at retrieval; E2/E3 listing collisions inferred from ranked IDs and verified corpus metadata, one run each, no replay double count. No ranking changes.",
    }
    for suite in ("I1", "E2", "E3"):
        print(
            suite,
            json.dumps({k: data[suite][k] for k in ("all", "by_method")}, indent=2),
        )
    with a.out.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
