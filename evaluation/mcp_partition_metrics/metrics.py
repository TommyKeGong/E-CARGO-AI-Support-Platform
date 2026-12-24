"""V2 frozen geometry metric: pure metadata, no source text or retrieval."""

from __future__ import annotations

import hashlib
import itertools
import sys
from collections import defaultdict
from pathlib import Path

SCORER = Path(__file__).resolve().parents[1] / "mcp_boundary_comparison" / "scoring"
PIN = "11db54ef02870616448ad33cf4af6064e38b08f58540d3b64883d8aed10f4ee6"
if hashlib.sha256((SCORER / "bounds.py").read_bytes()).hexdigest() != PIN:
    raise RuntimeError("Pinned V1 coordinate implementation changed")
sys.path.insert(0, str(SCORER))
from bounds import CoordinateMetric, Question, Span, rank_order_pack

K = 5
MAX_COUNT = 3
MAX_CHARS = 2400


def validate_equal_banks(parents, children):
    """Validate exactly two disjoint children per arm per frozen parent."""
    lookup = {p["id"]: p for p in parents}
    if len(lookup) != len(parents) or not lookup:
        raise ValueError("Duplicate or empty parent bank")
    by = defaultdict(list)
    ids = set()
    for r in children:
        parent = lookup[r["parent_id"]]
        if (
            r["arm"] not in ("a", "b")
            or r["id"] in ids
            or (r["paper"], r["edition"], r["page"], r["page_sha256"])
            != (
                parent["paper"],
                parent["edition"],
                parent["page"],
                parent["page_sha256"],
            )
            or r["len"] != r["end"] - r["start"]
            or not 70 <= r["len"] <= 400
        ):
            raise ValueError("Invalid child metadata")
        ids.add(r["id"])
        by[r["arm"], r["parent_id"]].append(r)
    if set(by) != {(arm, id) for arm in ("a", "b") for id in lookup}:
        raise ValueError("Incomplete paired parent bank")
    arms = defaultdict(list)
    for (arm, id), pair in by.items():
        pair.sort(key=lambda x: x["ordinal"])
        if len(pair) != 2 or [r["ordinal"] for r in pair] != [1, 2]:
            raise ValueError("Expected exactly two ordered children")
        a, b = pair
        p = lookup[id]
        if not (
            a["start"] == p["start"] and a["end"] == b["start"] and b["end"] == p["end"]
        ):
            raise ValueError("Gap/overlap or shifted parent boundary")
        for r in pair:
            arms[arm].append(
                Span(
                    r["id"],
                    r["paper"],
                    r["edition"],
                    r["page"],
                    r["page_sha256"],
                    r["start"],
                    r["end"],
                    r["len"],
                )
            )
    if len(arms["a"]) != len(arms["b"]) or sum(s.char_cost for s in arms["a"]) != sum(
        s.char_cost for s in arms["b"]
    ):
        raise ValueError("Unequal geometry or cost")
    return {k: tuple(v) for k, v in arms.items()}


def exhaustive(metric, ids):
    """Complete-pool oracle: exactly all count-feasible combinations, 0–3.

    74 segments bound the maximum combination count; no heuristic pruning.
    Budget-infeasible combinations are counted but cannot witness feasibility.
    """
    ids = tuple(ids)
    metric.mask_for_ids(ids)
    if len(ids) > 74:
        raise ValueError("V2 exhaustive oracle limited to 74 child excerpts")
    if not metric.q.answerable:
        return {"status": "NOT_APPLICABLE", "best_complete_groups": None, "examined": 0}
    best = None
    examined = feasible = 0
    for n in range(min(MAX_COUNT, len(ids)) + 1):
        for subset in itertools.combinations(sorted(ids), n):
            examined += 1
            cost = sum(metric.bank[id].char_cost for id in subset)
            if cost > MAX_CHARS:
                continue
            feasible += 1
            groups = metric.group_hit_count(metric.mask_for_ids(subset))
            # Maximize groups, then minimize chars/number and lexical ID
            # (witness deterministic, does not change exact YES/NO).
            key = (-groups, cost, len(subset), subset)
            if best is None or key < best:
                best = key
    assert best is not None
    return {
        "status": "YES" if -best[0] == len(metric.q.groups) else "NO",
        "best_complete_groups": -best[0],
        "best_chars": best[1],
        "witness": list(best[3]),
        "examined": examined,
        "budget_feasible_combinations": feasible,
    }


def score_one(question: Question, bank, expected_source, ranked, delivered):
    m = CoordinateMetric(question, bank)
    ranked, delivered = tuple(ranked), tuple(delivered)
    if len(ranked) > K or len(delivered) > MAX_COUNT:
        raise ValueError("Returned evidence count beyond frozen budget")
    if tuple(i for i in ranked if i in delivered) != delivered:
        raise ValueError("Pack is not a ranked subset")
    rm = m.mask_for_ids(ranked)
    dm = m.mask_for_ids(delivered)
    chars = sum(m.bank[i].char_cost for i in delivered)
    if chars > MAX_CHARS:
        raise ValueError("Returned evidence cost beyond frozen budget")

    def source_hit(ids):
        return any((m.bank[i].paper, m.bank[i].edition) == expected_source for i in ids)

    return {
        "question": question.id,
        "answerable": question.answerable,
        "source_version_hit_top5": source_hit(ranked),
        "source_version_hit_packed": source_hit(delivered),
        "ranked": m.coverage(rm),
        "packed": m.coverage(dm),
        "pool": m.coverage(m.mask_for_ids(m.bank)),
        "pool_budget_oracle": exhaustive(m, m.bank),
        "top5_budget_oracle": exhaustive(m, ranked),
        "ranked_ids": list(ranked),
        "packed_ids": list(delivered),
        "packed_chars": chars,
        "rank_order_agrees": rank_order_pack(m.bank, ranked, MAX_COUNT, MAX_CHARS)
        == delivered,
    }


def paired(a, b):
    """Question-family paired outcomes, not independent arm proportions."""
    if a["question"] != b["question"] or a["answerable"] != b["answerable"]:
        raise ValueError("Mismatched paired question")
    out = {"question": a["question"], "answerable": a["answerable"]}
    for stage in ("ranked", "packed", "pool"):
        ac, bc = (r[stage]["complete_question"] for r in (a, b))
        ag, bg = (r[stage]["complete_groups"] for r in (a, b))
        out[stage + "_complete_delta"] = None if ac is None else int(bc) - int(ac)
        out[stage + "_groups_delta"] = None if ag is None else bg - ag
    for field in ("source_version_hit_top5", "source_version_hit_packed"):
        out[field + "_delta"] = int(b[field]) - int(a[field])
    out["packed_chars_delta"] = b["packed_chars"] - a["packed_chars"]
    return out
