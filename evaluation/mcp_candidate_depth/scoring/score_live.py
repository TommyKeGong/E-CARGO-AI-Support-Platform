"""T2 offline metadata-only scoring, with exact OR-of-AND bounded witnesses."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "evaluation/mcp_candidate_depth"
LABELS = ROOT / "evaluation/mcp_t2_candidate_depth"
BANK = ROOT / "evaluation/mcp_external_source_pairs/bank-verified.json"
BANK_SHA = "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
QUERY_SHA = "8b388ab1853f3a664dfec41da1239aa697476ae44613c34b8f854e3bdfb63c12"
QUESTION_SHA = "56e57aa525074702ccedf1d5189fd6c30e17f38eed77187637ed6ef4c77e4fef"
PROTOCOL_SHA = "47d48303205d2f48954fcc0e12b610be2aebf503005d54ae54c76a970a32be7a"
QREL_SHA = {
    "author": "001d0f70f60587b5938df7e3978e745946d6a69084ace77860ff185521695171",
    "independent": "dd466222f5671c54b3e73cd252cca64ee186f76e057ea4e542d053f0ec125606",
}
MODES = ("bm25", "dense", "hybrid")
DEPTHS = (5, 10, 20)
BUDGET = {
    "max_search_results": 5,
    "max_fetches": 5,
    "max_packed": 3,
    "max_packed_unicode_chars": 2400,
}
TIMING_KEYS = {
    "index_ms",
    "build_ms",
    "public_search_ms",
    "public_fetch_ms",
    "diagnostic_ms_including_rechecks",
}
COUNTS = {
    "agra": 107,
    "training": 46,
    "privacy": 48,
    "maintenance": 64,
    "offload": 50,
    "gmraccf": 69,
}


def require(value, msg):
    if not value:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path, expected):
    require(digest(path) == expected, f"SHA mismatch: {path.name}")
    return json.loads(path.read_text())


def jsonl(path, expected):
    require(digest(path) == expected, f"SHA mismatch: {path.name}")
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def load_bank():
    bank = pin(BANK, BANK_SHA)
    require(bank["source_counts"] == COUNTS, "wrong bank dimensions")
    rows = bank["bank"]
    by_alias = {r["excerpt_id"]: r for r in rows}
    by_id = {r["evidence_id"]: r for r in rows}
    require(len(rows) == len(by_alias) == len(by_id) == 384, "duplicate bank identity")
    require(Counter(r["paper"] for r in rows) == COUNTS, "source count mismatch")
    for r in rows:
        require(re.fullmatch(r"ev1_[0-9a-f]{64}", r["evidence_id"]), "bad immutable ID")
        for key in ("excerpt_sha256", "edition", "normalized_page_sha256"):
            require(re.fullmatch(r"[0-9a-f]{64}", r[key]), f"bad {key}")
        require(type(r["physical_page"]) is int and r["physical_page"] >= 1, "bad page")
        require(
            type(r["unicode_chars"]) is int and 0 < r["unicode_chars"] <= 3600,
            "bad length",
        )
        require(
            r["end_char"] - r["start_char"] == r["unicode_chars"]
            and r["start_char"] >= 0,
            "bad span",
        )
        require(
            r["locator"] == f"p{r['physical_page']}:{r['start_char']}-{r['end_char']}",
            "bad locator",
        )
        require(r["source"] == r["paper"], "wrong source")
    return by_alias, by_id


def load_questions():
    q = jsonl(LABELS / "questions-frozen.jsonl", QUESTION_SHA)
    query = jsonl(BASE / "query-only.jsonl", QUERY_SHA)
    require(
        len(q) == len(query) == 14 and len({x["family"] for x in q}) == 14,
        "wrong questions",
    )
    require(len({x["id"] for x in q}) == 14, "duplicate question")
    require(
        [{"id": r["id"], "question": r["question"]} for r in q] == query,
        "query text changed",
    )
    require(
        sum(x["planned_category"] == "scoped-insufficient-control" for x in q) == 2,
        "wrong controls",
    )
    return {x["id"]: x for x in q}


def load_qrels(path, name, questions, aliases):
    qrel = pin(path, QREL_SHA[name])
    qsha = qrel.get("question_sha256", qrel.get("questions_sha256"))
    require(qsha == QUESTION_SHA, "qrel questions mismatch")
    rows = qrel["questions"]
    require(
        len(rows) == 14 and {r["id"] for r in rows} == questions.keys(),
        "qrel question IDs differ",
    )
    out = {}
    for r in rows:
        q = questions[r["id"]]
        require(r["paper"] == q["paper"] and r["doi"] == q["doi"], "wrong qrel source")
        require(r.get("family", q["family"]) == q["family"], "wrong qrel family")
        require(
            r["source_status"]
            in ("complete", "partial", "insufficient", "not-supported-in-this-paper"),
            "bad source status",
        )
        groups = []
        names = set()
        for g in r["evidence_groups"]:
            require(g["name"] not in names, "duplicate group")
            names.add(g["name"])
            alternatives = g["alternatives"]
            require(
                isinstance(alternatives, list) and len(alternatives) <= 64,
                "bad alternatives",
            )
            normalized = []
            for a in alternatives:
                require(
                    isinstance(a, list) and 0 < len(a) <= 64 and len(a) == len(set(a)),
                    "bad AND",
                )
                require(set(a) <= aliases.keys(), "non-bank supporting alias")
                require(
                    all(aliases[x]["paper"] == q["paper"] for x in a),
                    "wrong-source support",
                )
                normalized.append(frozenset(a))
            require(len(normalized) == len(set(normalized)), "duplicate OR alternative")
            groups.append(tuple(normalized))
        require(0 <= len(groups) <= 32, "bad group count")
        require(
            groups or q["planned_category"] == "scoped-insufficient-control",
            "positive without groups",
        )
        relevant = set().union(*(a for g in groups for a in g))
        require(
            len(relevant) <= 64, "approved relevance union exceeds exact scoring cap"
        )
        out[r["id"]] = {
            "groups": tuple(groups),
            "source_status": r["source_status"],
            "pool_status_reported": r["pool_status"],
        }
    return out


def group_mask(groups, ids):
    pool = frozenset(ids)
    return tuple(any(alt <= pool for alt in g) for g in groups)


def coverage(groups, ids):
    mask = group_mask(groups, ids)
    return {
        "groups_hit": sum(mask),
        "groups_n": len(mask),
        "complete": bool(mask) and all(mask),
    }


def oracle(groups, ids, lengths, limit=3, chars=2400):
    """Enumerate useful sub-combinations only, exact for nonnegative lengths.

    Any selected <=3 fitting items can be returned in a <=5 list. Extra unrelated
    items cannot improve a monotone group predicate and never reduce length.
    Tie: most groups, fewer items, fewer chars, lexicographic aliases.
    """
    require(type(limit) is int and 0 <= limit <= 5, "bad item budget")
    require(type(chars) is int and chars >= 0, "bad char budget")
    require(
        len(ids) == len(set(ids)) and set(ids) <= lengths.keys(), "bad candidate IDs"
    )
    require(
        all(type(lengths[i]) is int and lengths[i] > 0 for i in ids),
        "bad candidate length",
    )
    relevant = set().union(*(a for g in groups for a in g))
    pool = sorted(set(ids) & relevant)
    require(len(pool) <= 64, "oracle candidate cap")
    if limit > 3:
        require(len(pool) <= 20, "5-item enumeration restricted to depth K")
    best_key = None
    best = None
    combined = [False] * len(groups)
    checked = 0
    feasible = 0
    for n in range(min(limit, len(pool)) + 1):
        for selected in itertools.combinations(pool, n):
            checked += 1
            size = sum(lengths[i] for i in selected)
            if size > chars:
                continue
            feasible += 1
            mask = group_mask(groups, selected)
            combined = [a or b for a, b in zip(combined, mask, strict=True)]
            key = (-sum(mask), n, size, selected)
            if best_key is None or key < best_key:
                best_key = key
                best = {
                    "groups_hit": sum(mask),
                    "groups_n": len(groups),
                    "complete": bool(mask) and all(mask),
                    "witness": list(selected),
                    "chars": size,
                }
    require(best is not None, "empty subset must be feasible")
    return {
        **best,
        "individually_affordable_groups": sum(combined),
        "subsets_checked": checked,
        "feasible_subsets": feasible,
    }


def verify_row(r, queries, bank):
    require(r["id"] in queries and r["method"] in MODES, "unknown cell")
    require(
        r["query_sha256"]
        == hashlib.sha256(queries[r["id"]]["question"].encode()).hexdigest(),
        "query mismatch",
    )
    require(r["exact_public_top5"] is True, "prefix mismatch")
    require(
        set(r["depth_ids"]) == set(r["depth_excerpt_ids"]) == {"5", "10", "20"},
        "depth mismatch",
    )
    for k in DEPTHS:
        ids = r["depth_ids"][str(k)]
        require(
            isinstance(ids, list)
            and len(ids) == len(set(ids)) <= k
            and set(ids) <= bank.keys(),
            "bad prefix",
        )
        require(
            [bank[i]["excerpt_id"] for i in ids] == r["depth_excerpt_ids"][str(k)],
            "alias mapping mismatch",
        )
    p = r["depth_ids"]
    require(p["5"] == p["10"][:5] and p["10"] == p["20"][:10], "non-nested prefix")
    require(r["public_top5_ids"] == p["5"], "actual public result mismatched")
    require(
        type(r["public_search_calls"]) is int and r["public_search_calls"] == 1,
        "bad public search count",
    )
    require(
        type(r["public_fetch_calls"]) is int
        and r["public_fetch_calls"] == len(p["5"]) <= 5,
        "bad fetch count",
    )
    require(
        type(r["diagnostic_candidate_rechecks"]) is int
        and r["diagnostic_candidate_rechecks"] == len(p["20"]) <= 20,
        "bad recheck count",
    )
    pack = []
    size = 0
    for i in p["5"]:
        n = bank[i]["unicode_chars"]
        if len(pack) < 3 and size + n <= 2400:
            pack.append(i)
            size += n
    require(
        r["public_packed_ids"] == pack and r["public_packed_chars"] == size,
        "packing mismatch",
    )
    require(r["status"] in ("ok", "empty", "fixed_guidance"), "unexpected tool status")
    require((r["status"] == "ok") == bool(p["5"]), "status/result mismatch")
    require(len(r["public_fetch_ms"]) == r["public_fetch_calls"], "missed timing")
    for t in [
        r["public_search_ms"],
        r["diagnostic_ms_including_rechecks"],
        *r["public_fetch_ms"],
    ]:
        require(type(t) in (int, float) and math.isfinite(t) and t >= 0, "bad timing")


def stable(obj):
    if isinstance(obj, dict):
        return {k: stable(v) for k, v in obj.items() if k not in TIMING_KEYS}
    if isinstance(obj, list):
        return [stable(v) for v in obj]
    return obj


def verify_receipt(r, queries, bank, qrel_pin, matrix_pin):
    require(
        r["real_bank"] is True
        and r["bank_sha"] == BANK_SHA
        and r["approved_a_items"] == 384,
        "not real pinned bank",
    )
    require(
        r["query_only_sha"] == QUERY_SHA and r["protocol_sha"] == PROTOCOL_SHA,
        "frozen input mismatch",
    )
    require(
        r["qrel_freeze_sha_from_parent"] == qrel_pin
        and r["matrix_freeze_sha_from_parent"] == matrix_pin,
        "opaque pre-run freeze receipt mismatched",
    )
    require(
        r["qrels_access"] is False
        and r["scoring"] is False
        and r["private_cluster_stopped"] is True,
        "unblinded/unclosed receipt",
    )
    require(
        r["generation_calls"] == r["external_ai_hosts"] == 0, "unexpected generation"
    )
    require(
        tuple(r["methods"]) == MODES
        and tuple(r["depths"]) == DEPTHS
        and r["public_budget"] == BUDGET,
        "protocol dimensions mismatch",
    )
    rows = r["rows"]
    keys = {(x["id"], x["method"]) for x in rows}
    require(
        len(rows) == len(keys) == 42
        and keys == {(q, m) for q in queries for m in MODES},
        "missing/duplicate cells",
    )
    for x in rows:
        verify_row(x, queries, bank)
    for key in (
        "public_search_calls",
        "public_fetch_calls",
        "diagnostic_candidate_rechecks",
    ):
        require(r[key] == sum(x[key] for x in rows), f"bad total {key}")
    require(
        r["public_search_calls"] == 42
        and r["public_fetch_calls"] <= 210
        and r["diagnostic_candidate_rechecks"] <= 840,
        "budget exceeded",
    )
    require(len(r["mode_receipts"]) == 3, "mode controls absent")
    for m in r["mode_receipts"]:
        require(
            m["unchanged_public_top5"]
            and m["public_tool_schema_unchanged"]
            and m["revoked_active_token_denied"]
            and m["revoked_grant_recheck"] is False
            and m["other_principal_checked"],
            "authorization/protocol fixture control failed",
        )
        require(
            all(
                m["control_cost_excluded_from_main"][key] == 0
                for key in (
                    "revocation_search_calls",
                    "revocation_fetch_calls",
                    "revocation_diagnostic_rechecks",
                )
            ),
            "real fixture must not mutate approved grant/vector snapshot",
        )
    return rows


def reason(groups, source_status, full_pool, available, budget, served):
    if source_status != "complete":
        return "source_support_incomplete"
    if not full_pool["complete"]:
        return "missing_approved_pool"
    if not available["complete"]:
        return "missing_from_K"
    if not budget["complete"]:
        return "present_but_joint_budget_impossible"
    if not served["complete"]:
        return "affordable_but_not_served"
    return "served_complete"


def score_cell(raw, q, label, aliases, bank):
    groups = label["groups"]
    lengths = {k: r["unicode_chars"] for k, r in aliases.items()}

    def alias(ids):
        return [bank[i]["excerpt_id"] for i in ids]

    all_ids = list(aliases)
    pool_avail = coverage(groups, all_ids)
    pool_budget = oracle(groups, all_ids, lengths)
    top = coverage(groups, alias(raw["public_top5_ids"]))
    served = coverage(groups, alias(raw["public_packed_ids"]))
    source = q["paper"]
    top_sources = {bank[i]["paper"] for i in raw["public_top5_ids"]}
    pack_sources = {bank[i]["paper"] for i in raw["public_packed_ids"]}
    out = {
        "id": q["id"],
        "family": q["family"],
        "method": raw["method"],
        "source": source,
        "control": q["planned_category"] == "scoped-insufficient-control",
        "source_status": label["source_status"],
        "pool_status_reported": label["pool_status_reported"],
        "pool_available": pool_avail,
        "pool_budget_oracle": pool_budget,
        "actual_top5": top,
        "actual_served_pack": served,
        "source_location": {
            "top5": source in top_sources,
            "served_pack": source in pack_sources,
            "depth": {
                str(k): any(
                    bank[i]["paper"] == source for i in raw["depth_ids"][str(k)]
                )
                for k in DEPTHS
            },
        },
        "public_search_calls": raw["public_search_calls"],
        "public_fetch_calls": raw["public_fetch_calls"],
        "diagnostic_rechecks": raw["diagnostic_candidate_rechecks"],
        "status": raw["status"],
        "returned": len(raw["public_top5_ids"]),
        "packed": len(raw["public_packed_ids"]),
        "packed_chars": raw["public_packed_chars"],
        "depth": {},
    }
    for k in DEPTHS:
        ids = alias(raw["depth_ids"][str(k)])
        av = coverage(groups, ids)
        best = oracle(groups, ids, lengths)
        return_only = oracle(groups, ids, lengths, limit=5, chars=5 * 3600)
        # Full-pool budget infeasibility is preserved as its own preliminary category.
        classification = reason(
            groups, label["source_status"], pool_avail, av, best, served
        )
        out["depth"][str(k)] = {
            "returned_candidates": len(ids),
            "availability": av,
            "five_return_upper_bound": return_only,
            "three_pack_upper_bound": best,
            "classification": classification,
            "groups_missing_approved_pool": len(groups) - pool_avail["groups_hit"],
            "groups_missing_depth": pool_avail["groups_hit"] - av["groups_hit"],
            "groups_not_jointly_affordable": av["groups_hit"] - best["groups_hit"],
            "groups_affordable_plus_not_served": best["groups_hit"]
            - served["groups_hit"],
        }
        require(
            best["groups_hit"] >= served["groups_hit"],
            "served exceeds valid upper bound",
        )
    require(out["depth"]["5"]["availability"] == top, "actual top5 mismatch")
    for a, b in ((5, 10), (10, 20)):
        require(
            out["depth"][str(a)]["three_pack_upper_bound"]["groups_hit"]
            <= out["depth"][str(b)]["three_pack_upper_bound"]["groups_hit"],
            "non-monotonic oracle",
        )
    return out


def sums(rows, extractor):
    values = [extractor(r) for r in rows]
    return {
        "complete": sum(v["complete"] for v in values),
        "n": len(values),
        "group_hits": sum(v["groups_hit"] for v in values),
        "group_n": sum(v["groups_n"] for v in values),
    }


def summarize(rows):
    positive = [r for r in rows if not r["control"]]
    controls = [r for r in rows if r["control"]]
    result = {
        "positive_n": len(positive),
        "source_complete": sum(r["source_status"] == "complete" for r in positive),
        "pool_available": sums(positive, lambda x: x["pool_available"]),
        "pool_budget_oracle": sums(positive, lambda x: x["pool_budget_oracle"]),
        "actual_top5": sums(positive, lambda x: x["actual_top5"]),
        "actual_served_pack": sums(positive, lambda x: x["actual_served_pack"]),
        "source_location": {
            "top5": sum(r["source_location"]["top5"] for r in positive),
            "served_pack": sum(r["source_location"]["served_pack"] for r in positive),
            "denominator": len(positive),
        },
        "controls": {
            "n": len(controls),
            "rows": [
                {
                    "id": r["id"],
                    "status": r["status"],
                    "returned": r["returned"],
                    "source_location": r["source_location"],
                }
                for r in controls
            ],
        },
        "depth": {},
    }
    result["source_location"]["depth"] = {
        str(k): sum(r["source_location"]["depth"][str(k)] for r in positive)
        for k in DEPTHS
    }
    for k in DEPTHS:
        depth = str(k)
        result["depth"][depth] = {
            "availability": sums(
                positive, lambda x, depth=depth: x["depth"][depth]["availability"]
            ),
            "five_return_upper_bound": sums(
                positive,
                lambda x, depth=depth: x["depth"][depth]["five_return_upper_bound"],
            ),
            "three_pack_upper_bound": sums(
                positive,
                lambda x, depth=depth: x["depth"][depth]["three_pack_upper_bound"],
            ),
            "classification_counts": dict(
                Counter(r["depth"][depth]["classification"] for r in positive)
            ),
            "paired_gain_vs_served": sum(
                r["depth"][depth]["three_pack_upper_bound"]["complete"]
                and not r["actual_served_pack"]["complete"]
                for r in positive
            ),
            "paired_loss_vs_served": sum(
                not r["depth"][depth]["three_pack_upper_bound"]["complete"]
                and r["actual_served_pack"]["complete"]
                for r in positive
            ),
            "paired_gain_vs_K5": sum(
                r["depth"][depth]["three_pack_upper_bound"]["complete"]
                and not r["depth"]["5"]["three_pack_upper_bound"]["complete"]
                for r in positive
            ),
            "paired_loss_vs_K5": sum(
                not r["depth"][depth]["three_pack_upper_bound"]["complete"]
                and r["depth"]["5"]["three_pack_upper_bound"]["complete"]
                for r in positive
            ),
        }
    return result


def cost(rows):
    return {
        "public_search_calls": sum(r["public_search_calls"] for r in rows),
        "public_fetch_calls": sum(r["public_fetch_calls"] for r in rows),
        "internal_candidate_rechecks": sum(
            r["diagnostic_candidate_rechecks"] for r in rows
        ),
        "mean_public_search_ms": round(mean(r["public_search_ms"] for r in rows), 3),
        "median_public_search_ms": round(
            median(r["public_search_ms"] for r in rows), 3
        ),
        "mean_public_fetch_total_ms": round(
            mean(sum(r["public_fetch_ms"]) for r in rows), 3
        ),
        "mean_internal_rank_and_recheck_ms": round(
            mean(r["diagnostic_ms_including_rechecks"] for r in rows), 3
        ),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for x in ("first", "replay", "author-qrels", "independent-qrels", "out"):
        p.add_argument("--" + x, type=Path, required=True)
    for x in ("first-sha", "replay-sha", "qrel-freeze-sha", "matrix-freeze-sha"):
        p.add_argument("--" + x, required=True)
    a = p.parse_args()
    for x in (a.first_sha, a.replay_sha, a.qrel_freeze_sha, a.matrix_freeze_sha):
        require(re.fullmatch(r"[0-9a-f]{64}", x), "explicit frozen SHA required")
    aliases, bank = load_bank()
    qs = load_questions()
    require(digest(BASE / "PROTOCOL.md") == PROTOCOL_SHA, "modified protocol")
    # Two independent receipt files are validated before scoring any labels.
    first, replay = pin(a.first, a.first_sha), pin(a.replay, a.replay_sha)
    rows = verify_receipt(first, qs, bank, a.qrel_freeze_sha, a.matrix_freeze_sha)
    verify_receipt(replay, qs, bank, a.qrel_freeze_sha, a.matrix_freeze_sha)
    require(stable(first) == stable(replay), "non-timing replay differs")
    qrels = {
        "author": load_qrels(a.author_qrels, "author", qs, aliases),
        "independent": load_qrels(a.independent_qrels, "independent", qs, aliases),
    }
    result = {
        "raw_input_sha256": [a.first_sha, a.replay_sha],
        "frozen_input": {
            "query": QUERY_SHA,
            "question": QUESTION_SHA,
            "bank": BANK_SHA,
            "qrels": QREL_SHA,
            "protocol": PROTOCOL_SHA,
            "qrel_freeze": a.qrel_freeze_sha,
            "matrix_freeze": a.matrix_freeze_sha,
        },
        "scorer_sha256": digest(Path(__file__)),
        "non_timing_replay_equal": True,
        "scope": "metadata-only designated evidence and exact hindsight bounds; not answer quality or gold labels",
        "cost": {
            mode: {m: cost([r for r in src["rows"] if r["method"] == m]) for m in MODES}
            for mode, src in (("first", first), ("replay", replay))
        },
        "reviewers": {},
    }
    for name, labels in qrels.items():
        scored = [
            score_cell(r, qs[r["id"]], labels[r["id"]], aliases, bank) for r in rows
        ]
        result["reviewers"][name] = {
            "rows": scored,
            "by_method": {
                m: summarize([r for r in scored if r["method"] == m]) for m in MODES
            },
        }
    left = {(r["id"], r["method"]): r for r in result["reviewers"]["author"]["rows"]}
    right = {
        (r["id"], r["method"]): r for r in result["reviewers"]["independent"]["rows"]
    }
    agreement = []
    for key, l in left.items():
        r = right[key]
        if l["control"]:
            continue
        values = {
            "actual_top5": (l["actual_top5"]["complete"], r["actual_top5"]["complete"]),
            "actual_served_pack": (
                l["actual_served_pack"]["complete"],
                r["actual_served_pack"]["complete"],
            ),
            **{
                f"oracle_K{k}": (
                    l["depth"][str(k)]["three_pack_upper_bound"]["complete"],
                    r["depth"][str(k)]["three_pack_upper_bound"]["complete"],
                )
                for k in DEPTHS
            },
            "pool_available": (
                l["pool_available"]["complete"],
                r["pool_available"]["complete"],
            ),
        }
        agreement.append(
            {
                "id": l["id"],
                "family": l["family"],
                "method": l["method"],
                "both_complete": {v: bool(a and b) for v, (a, b) in values.items()},
                "reviewer_disagreement": {
                    v: bool(a != b) for v, (a, b) in values.items()
                },
            }
        )
    result["descriptive_agreement"] = {
        "rows": agreement,
        "by_method": {
            m: {
                k: sum(r["both_complete"][k] for r in agreement if r["method"] == m)
                for k in agreement[0]["both_complete"]
            }
            for m in MODES
        },
        "denominator_per_method": 12,
    }
    with a.out.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(
        json.dumps(
            {n: v["by_method"] for n, v in result["reviewers"].items()}, indent=2
        )
    )


if __name__ == "__main__":
    main()
