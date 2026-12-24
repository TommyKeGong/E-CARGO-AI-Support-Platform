"""Check sealed independent runs and summarize actual operations without labels."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stable(obj):
    if isinstance(obj, list):
        return [stable(x) for x in obj]
    if isinstance(obj, dict):
        return {
            k: stable(v)
            for k, v in obj.items()
            if not k.endswith(("_ms", "_kib"))
            and k
            not in {
                "embedding_index",
                "cross_initialization",
                "diagnostic_ms_including_rechecks",
            }
        }
    return obj


def checked(file, expected):
    if digest(file) != expected:
        raise ValueError("Raw seal mismatch")
    data = json.loads(file.read_text())
    if (
        data["qrels_access"] is not False
        or data["generation_calls"]
        or data["external_inference_calls"]
        or data["approved_items"] != 384
        or data["private_cluster_stopped"] is not True
        or len(data["rows"]) != 20
    ):
        raise ValueError("Unexpected real receipt provenance")
    keys = {(x["method"], x["id"]) for x in data["rows"]}
    if len(keys) != 20 or {x[0] for x in keys} != {"bm25", "hybrid"}:
        raise ValueError("Invalid cells")
    for row in data["rows"]:
        pool = row["depth_ids"]["20"]
        reranked = row["cross_order_ids"]
        if (
            len(pool) != len(set(pool))
            or len(reranked) != len(set(reranked))
            or set(pool) != set(reranked)
            or row["public_top5_ids"] != pool[:5]
            or row["cross_top5_ids"] != reranked[:5]
            or row["public_search_calls"] != 1
            or row["public_fetch_calls"] != len(pool[:5])
            or row["cross_fetch_calls"] != len(pool[:5])
            or row["cross_model_pairs"] != len(pool)
            or row["cross_authority_rechecks"] != len(pool)
            or row["diagnostic_candidate_rechecks"] != len(pool)
            or row["cross_model_batches"] != (len(pool) + 3) // 4
        ):
            raise ValueError("Candidate and cost mismatch")
    return data


def summary(data):
    result = {
        "final_process_peak_rss_kib": data["final_process_peak_rss_kib"],
        "modes": {},
    }
    for mode in ("bm25", "hybrid"):
        rows = [x for x in data["rows"] if x["method"] == mode]
        result["modes"][mode] = {
            "cells": len(rows),
            "public_search_calls": sum(x["public_search_calls"] for x in rows),
            "original_public_fetch_calls": sum(x["public_fetch_calls"] for x in rows),
            "candidate_rechecks": sum(x["diagnostic_candidate_rechecks"] for x in rows),
            "cross_authority_rechecks": sum(
                x["cross_authority_rechecks"] for x in rows
            ),
            "cross_model_pairs": sum(x["cross_model_pairs"] for x in rows),
            "cross_model_batches": sum(x["cross_model_batches"] for x in rows),
            "cross_public_fetch_calls": sum(x["cross_fetch_calls"] for x in rows),
            "top5_changed_cells": sum(
                x["cross_top5_ids"] != x["public_top5_ids"] for x in rows
            ),
            "pack_changed_cells": sum(
                x["cross_packed_ids"] != x["public_packed_ids"] for x in rows
            ),
            "mean_public_search_ms": mean(x["public_search_ms"] for x in rows),
            "mean_private_rank_recheck_ms": mean(
                x["diagnostic_ms_including_rechecks"] for x in rows
            ),
            "mean_base_fetch_ms": mean(sum(x["public_fetch_ms"]) for x in rows),
            "mean_cross_fresh_authority_ms": mean(
                x["cross_authority"]["wall_ms"] for x in rows
            ),
            "mean_cross_onnx_wall_ms": mean(x["cross_cpu"]["wall_ms"] for x in rows),
            "mean_cross_onnx_cpu_ms": mean(
                x["cross_cpu"]["process_cpu_ms"] for x in rows
            ),
            "mean_cross_fetch_ms": mean(sum(x["cross_fetch_ms"]) for x in rows),
        }
    return result


def main():
    first, first_sha, replay, replay_sha, out = sys.argv[1:]
    a = checked(Path(first), first_sha)
    b = checked(Path(replay), replay_sha)
    result = {
        "first_sha": first_sha,
        "replay_sha": replay_sha,
        "non_timing_exact": stable(a) == stable(b),
        "first": summary(a),
        "replay": summary(b),
    }
    Path(out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    if not result["non_timing_exact"]:
        raise ValueError("Non-timing replay differs")


if __name__ == "__main__":
    main()
