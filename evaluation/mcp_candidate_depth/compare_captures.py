"""Compare blind capture identities and summarize timings only; never read scoring labels."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

METHODS = ("bm25", "dense", "hybrid")
DEPTHS = ("5", "10", "20")
TIMINGS = ("diagnostic_ms_including_rechecks", "public_search_ms", "public_fetch_ms")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    raw = path.read_bytes()
    result = json.loads(raw)
    assert result["real_bank"] and result["approved_a_items"] == 384
    assert result["initial_real_encoder_index_calls"] == 384
    assert result["qrels_access"] is False and result["scoring"] is False
    assert result["generation_calls"] == result["external_ai_hosts"] == 0
    assert result["private_cluster_stopped"]
    assert result["public_budget"] == {
        "max_search_results": 5,
        "max_fetches": 5,
        "max_packed": 3,
        "max_packed_unicode_chars": 2400,
    }
    rows = result["rows"]
    assert len(rows) == 42 and Counter(r["method"] for r in rows) == dict.fromkeys(
        METHODS, 14
    )
    by_key = {(r["method"], r["id"]): r for r in rows}
    assert len(by_key) == 42 and len({r["id"] for r in rows}) == 14
    for r in rows:
        depth = r["depth_ids"]
        aliases = r["depth_excerpt_ids"]
        assert set(depth) == set(aliases) == set(DEPTHS)
        for d in DEPTHS:
            assert len(depth[d]) == len(set(depth[d])) == len(aliases[d]) <= int(d)
        assert depth["5"] == depth["20"][:5] == r["public_top5_ids"]
        assert depth["10"] == depth["20"][:10]
        assert r["diagnostic_candidate_rechecks"] == len(depth["20"])
        assert (
            r["public_search_calls"] == 1
            and r["public_fetch_calls"] == len(depth["5"]) <= 5
        )
        assert len(r["public_packed_ids"]) <= 3 and r["public_packed_chars"] <= 2400
        assert [key for key in depth["5"] if key in r["public_packed_ids"]] == r[
            "public_packed_ids"
        ]
        assert r["exact_public_top5"] is True
        assert r["status"] in ("ok", "empty", "fixed_guidance")
    assert result["public_search_calls"] == sum(r["public_search_calls"] for r in rows)
    assert result["public_fetch_calls"] == sum(r["public_fetch_calls"] for r in rows)
    assert result["diagnostic_candidate_rechecks"] == sum(
        r["diagnostic_candidate_rechecks"] for r in rows
    )
    assert all(
        x["unchanged_public_top5"]
        and x["public_tool_schema_unchanged"]
        and x["revoked_active_token_denied"]
        and x["other_principal_checked"]
        for x in result["mode_receipts"]
    )
    return (
        result,
        by_key,
        {"filename": path.name, "bytes": len(raw), "sha256": sha(raw)},
    )


def stats(xs):
    if not xs:
        return {"n": 0, "p50_ms": None, "p95_ms": None}
    return {
        "n": len(xs),
        "p50_ms": round(median(xs), 3),
        "p95_ms": round(sorted(xs)[math.ceil(0.95 * len(xs)) - 1], 3),
    }


def timing_summary(capture):
    out = {"index_ms": capture["index_ms"], "modes": {}}
    for mode in METHODS:
        rows = [r for r in capture["rows"] if r["method"] == mode]
        construction = next(x for x in capture["mode_receipts"] if x["method"] == mode)
        out["modes"][mode] = {
            "candidate_build_ms": construction["build_ms"],
            "public_search": stats([r["public_search_ms"] for r in rows]),
            "public_fetch": stats([v for r in rows for v in r["public_fetch_ms"]]),
            "private_diagnostic_including_rechecks": stats(
                [r["diagnostic_ms_including_rechecks"] for r in rows]
            ),
        }
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first", type=Path, required=True)
    p.add_argument("--replay", type=Path, required=True)
    p.add_argument("--comparison", type=Path, required=True)
    p.add_argument("--timing", type=Path, required=True)
    a = p.parse_args()
    first, f, first_file = read(a.first)
    replay, r, replay_file = read(a.replay)
    assert set(f) == set(r)
    pins = (
        "bank_sha",
        "query_only_sha",
        "protocol_sha",
        "qrel_freeze_sha_from_parent",
        "matrix_freeze_sha_from_parent",
        "search_source_sha",
        "methods",
        "depths",
        "public_budget",
    )
    assert all(first[k] == replay[k] for k in pins)
    assert all(
        {k: v for k, v in f[key].items() if k not in TIMINGS}
        == {k: v for k, v in r[key].items() if k not in TIMINGS}
        for key in f
    )
    assert [
        {k: v for k, v in x.items() if k != "build_ms"} for x in first["mode_receipts"]
    ] == [
        {k: v for k, v in x.items() if k != "build_ms"} for x in replay["mode_receipts"]
    ]
    digest_fields = {
        "files": [first_file, replay_file],
        "pins": {k: first[k] for k in pins},
    }
    result = {
        "status": "exact-replay",
        "fresh_native_captures": 2,
        **digest_fields,
        "method_query_cells_each": 42,
        "candidate_ids_and_order_all_depths_exact": True,
        "public_top5_fetch_and_packing_exact": True,
        "all_non_timing_rows_exact": True,
        "public_search_calls_each": first["public_search_calls"],
        "public_fetch_calls_each": first["public_fetch_calls"],
        "private_internal_id_rechecks_each": first["diagnostic_candidate_rechecks"],
        "generation_calls": 0,
        "qrels_access": False,
        "scoring": False,
        "actual_public_and_internal_costs_not_combined": True,
        "notes": "Metadata-only captures, no excerpt text. Runtime times differ by design.",
    }
    timing = {
        "status": "observed",
        "files": [first_file, replay_file],
        "first": timing_summary(first),
        "replay": timing_summary(replay),
        "note": "Small isolated sequential samples; diagnostic includes extra local authorization and ID rechecks. Do not treat as public/deployed latency or quality.",
    }
    for path, obj in ((a.comparison, result), (a.timing, timing)):
        with path.open("x", encoding="utf-8") as dest:
            dest.write(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": "exact-replay",
                "cells": 42,
                "public_fetches_each": first["public_fetch_calls"],
                "internal_rechecks_each": first["diagnostic_candidate_rechecks"],
            }
        )
    )


if __name__ == "__main__":
    main()
