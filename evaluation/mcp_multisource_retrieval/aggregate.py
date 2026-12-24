"""Validate original/repeated E3 receipts, then write metadata-only comparison files.
No access to PDF text, vectors, ranking implementation, providers, or databases.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
from statistics import mean

METHODS = ("bm25", "dense", "hybrid", "hybrid_round_robin20", "hybrid_mmr20")
MANIFEST_SHA = "6be9bdf8bdff1a95faf43bce4c9a739bdfd9165429ba5e2d2e1b0dc0acadedea"
PROTOCOL_SHA = "f6e4285724c202aedd500280ed97e6e7435b974c0afae6547124051ea32663d4"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]


def write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def oracle(groups, candidates, lengths):
    if not groups:
        return None
    pool = sorted(set(candidates) & set.union(*groups))
    return any(
        sum(lengths[i] for i in selected) <= 2400
        and all(set(selected) & g for g in groups)
        for n in range(1, min(3, len(pool)) + 1)
        for selected in itertools.combinations(pool, n)
    )


def row_signature(r):
    return {k: v for k, v in r.items() if k != "search_and_fetch_ms"}


def combine(first_path, replay_path, folder, output, rebuild_path=None):
    require(
        digest(folder / "frozen_manifest.json") == MANIFEST_SHA,
        "Unexpected E3 manifest revision",
    )
    manifest = json.loads((folder / "frozen_manifest.json").read_text())
    for filename in ("corpus-metadata.jsonl", "queries.jsonl"):
        require(
            digest(folder / filename) == manifest["hashes"][filename],
            "Frozen metadata changed",
        )
    items = {r["id"]: r for r in read_jsonl(folder / "corpus-metadata.jsonl")}
    lengths = {k: r["end_char"] - r["start_char"] for k, r in items.items()}
    qs = {q["id"]: q for q in read_jsonl(folder / "queries.jsonl")}
    require(len(items) == 265 and len(qs) == 28, "Unexpected universe")
    all_pool_oracle = {
        k: oracle([set(g) for g in q["groups"]], items, lengths) for k, q in qs.items()
    }
    first, replay = [json.loads(p.read_text()) for p in (first_path, replay_path)]
    for x in (first, replay):
        require(
            x["protocol_sha256"] == PROTOCOL_SHA
            and x["frozen_query_sha256"] == manifest["hashes"]["queries.jsonl"],
            "Protocol changed",
        )
        require(
            x["passages"] == 265 and x["papers"] == 4 and x["questions"] == 28,
            "Unexpected dimensions",
        )
        require(
            x["private_cluster_stopped"]
            and x["generation_calls"] == 0
            and x["external_ai_hosts"] == 0,
            "Unexpected execution",
        )
        require(set(x["methods"]) == set(METHODS), "Unexpected methods")
        require(
            len(x["rows"]) == 140
            and len({(r["method"], r["id"]) for r in x["rows"]}) == 140,
            "Unexpected result count",
        )
        require(
            x["encoder"]["local_only"] and x["encoder"]["dimension"] == 384,
            "Unexpected encoder",
        )
    require(
        first["encoder"]["input_file_sha256"] == replay["encoder"]["input_file_sha256"]
        and first["encoder"]["vector_file_sha256"]
        == replay["encoder"]["vector_file_sha256"],
        "Encoder replay differs",
    )
    require(
        first["methods"] == replay["methods"]
        and first["tool_calls"] == replay["tool_calls"],
        "Summary or tool counts differ",
    )
    replay_map = {(r["method"], r["id"]): r for r in replay["rows"]}
    rows = []
    for r in first["rows"]:
        key = (r["method"], r["id"])
        require(
            row_signature(r) == row_signature(replay_map[key]),
            f"Ranking/packing replay differs: {key}",
        )
        q = qs[r["id"]]
        require(
            r["category"] == q["category"] and r["answerable"] == q["answerable"],
            "Question identity mismatch",
        )
        ranked = r["ranked"]
        require(
            len(set(ranked)) == len(ranked) <= 5 and set(ranked) <= set(items),
            "Rank list invalid",
        )
        packed = []
        nchars = 0
        for i in ranked:
            if len(packed) < 3 and nchars + lengths[i] <= 2400:
                packed.append(i)
                nchars += lengths[i]
        require(
            packed == r["packed"] and nchars == r["packed_chars"], "Packing mismatch"
        )
        groups = [set(g) for g in q["groups"]]
        eval_fields = {}
        top_groups = []
        pack_groups = []
        if groups:
            truth = set.union(*groups)
            top_groups = [i + 1 for i, g in enumerate(groups) if g & set(ranked)]
            pack_groups = [i + 1 for i, g in enumerate(groups) if g & set(packed)]
            eval_fields = {
                "hit1": bool(set(ranked[:1]) & truth),
                "hit5": bool(set(ranked) & truth),
                "complete5": len(top_groups) == len(groups),
                "groups_found": len(top_groups),
                "groups_n": len(groups),
                "packed_complete": len(pack_groups) == len(groups),
                "rr5": next(
                    (1 / i for i, k in enumerate(ranked, 1) if k in truth), 0.0
                ),
                "oracle_pack_possible": oracle(groups, ranked, lengths),
            }
        else:
            eval_fields = {
                "empty": not ranked,
                "n": len(ranked),
                "oracle_pack_possible": None,
            }
        require(all(r[k] == v for k, v in eval_fields.items()), "Scoring mismatch")
        calls = 1 + len(ranked)
        rows.append(
            {
                **row_signature(r),
                "top5_group_indices": top_groups,
                "packed_group_indices": pack_groups,
                "packed_groups_found": len(pack_groups),
                "pool_oracle_pack_possible": all_pool_oracle[q["id"]],
                "sdk_tool_calls": calls,
                "replay_matched": True,
                "first_search_and_fetch_ms": r["search_and_fetch_ms"],
                "replay_search_and_fetch_ms": replay_map[key]["search_and_fetch_ms"],
            }
        )
    summary = []
    paired = []
    baseline = {
        r["id"]: r["packed_complete"]
        for r in rows
        if r["answerable"] and r["method"] == "bm25"
    }
    for method in METHODS:
        m = [r for r in rows if r["method"] == method]
        require(
            sum(r["sdk_tool_calls"] for r in m) == first["tool_calls"][method],
            "Tool count mismatch",
        )
        categories = ["all", *sorted({r["category"] for r in m})]
        for category in categories:
            r = m if category == "all" else [x for x in m if x["category"] == category]
            good = [x for x in r if x["answerable"]]
            controls = [x for x in r if not x["answerable"]]
            counts = {
                k: sum(x[k] for x in good)
                for k in (
                    "hit1",
                    "hit5",
                    "complete5",
                    "packed_complete",
                    "oracle_pack_possible",
                    "groups_found",
                    "groups_n",
                    "packed_groups_found",
                    "pool_oracle_pack_possible",
                )
            }
            summary.append(
                {
                    "method": method,
                    "category": category,
                    "answerable": len(good),
                    "controls": len(controls),
                    **counts,
                    "empty_controls": sum(x["empty"] for x in controls),
                    "mrr5": round(mean(x["rr5"] for x in good), 4) if good else None,
                    "sdk_tool_calls": sum(x["sdk_tool_calls"] for x in r),
                }
            )
        gain = [
            r["id"]
            for r in m
            if r["answerable"] and r["packed_complete"] and not baseline[r["id"]]
        ]
        loss = [
            r["id"]
            for r in m
            if r["answerable"] and not r["packed_complete"] and baseline[r["id"]]
        ]
        paired.append(
            {
                "method": method,
                "baseline": "bm25",
                "gained_complete_packed": gain,
                "lost_complete_packed": loss,
                "net": len(gain) - len(loss),
                "difference_pp": round((len(gain) - len(loss)) / 24 * 100, 2),
            }
        )
    metadata = {
        "scope": "E3.1 four-paper pre-frozen single-reviewer designated-support retrieval diagnostic; no generation",
        "papers": 4,
        "passages": 265,
        "answerable": 24,
        "controls": 4,
        "groups": 43,
        "methods": list(METHODS),
        "shared_budget": {
            "results": 5,
            "fetches": 5,
            "packed_passages": 3,
            "packed_unicode_chars": 2400,
        },
        "per_run_sdk_tool_calls": sum(first["tool_calls"].values()),
        "total_sdk_tool_calls_two_runs": sum(first["tool_calls"].values())
        + sum(replay["tool_calls"].values()),
        "private_clusters_stopped": 2,
        "generation_calls": 0,
        "external_ai_hosts": 0,
        "identical_ranked_and_packed_rows": len(rows),
        "vector_file_sha256": first["encoder"]["vector_file_sha256"],
        "frozen_manifest_sha256": MANIFEST_SHA,
        "protocol_sha256": PROTOCOL_SHA,
        "first_result_sha256": digest(first_path),
        "replay_result_sha256": digest(replay_path),
        "encoder_first": first["encoder"],
        "encoder_replay": replay["encoder"],
        "pool_oracle_feasible_answerable": sum(
            v is True for v in all_pool_oracle.values()
        ),
        "pool_oracle_infeasible_ids": sorted(
            k for k, v in all_pool_oracle.items() if v is False
        ),
        "paired_vs_bm25": paired,
        "summary": summary,
        "rows": rows,
    }
    if rebuild_path:
        rebuild = json.loads(rebuild_path.read_text())
        require(
            rebuild["sha256"] == manifest["hashes"]["corpus.jsonl"]
            and rebuild["new_sha256"] == manifest["hashes"]["new-corpus.jsonl"]
            and rebuild["distractor_sha256"] == manifest["distractor_sha256"],
            "Reconstruction mismatch",
        )
        metadata["metadata_reconstruction"] = rebuild
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "observed.json", metadata)
    for name, records in [("summary.csv", summary), ("per-question.csv", rows)]:
        keys = list(dict.fromkeys(k for r in records for k in r))
        with (output / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, keys, lineterminator="\n")
            w.writeheader()
            w.writerows(
                [
                    {
                        k: json.dumps(v, ensure_ascii=False)
                        if isinstance(v, (list, dict))
                        else v
                        for k, v in r.items()
                    }
                    for r in records
                ]
            )
    print(
        json.dumps(
            {
                k: metadata[k]
                for k in (
                    "identical_ranked_and_packed_rows",
                    "per_run_sdk_tool_calls",
                    "total_sdk_tool_calls_two_runs",
                    "pool_oracle_feasible_answerable",
                    "pool_oracle_infeasible_ids",
                    "paired_vs_bm25",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first", type=Path, required=True)
    p.add_argument("--replay", type=Path, required=True)
    p.add_argument("--frozen", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--rebuild-receipt", type=Path)
    a = p.parse_args()
    combine(a.first, a.replay, a.frozen, a.output, a.rebuild_receipt)
