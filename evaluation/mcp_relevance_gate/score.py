"""Score the one frozen NT1 diagnostic without consulting passage text."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BANK = ROOT / "evaluation/mcp_relevance_gate"
PINS = {
    "questions": (
        BANK / "query_freeze/query-only.jsonl",
        "dd26f9d94c664574973b7a6802c336df8abf962bbfd3c58e7c5707d2d9a40948",
    ),
    "blind": (
        BANK / "query_freeze/review-blind.jsonl",
        "a6926a272b2e5c9c9258122809250b418ea7e565de433eb6300c8257aadb068b",
    ),
    "crosswalk": (
        BANK / "query_freeze/review-crosswalk.jsonl",
        "fca7a8dfae88c29837f4b21e458ec4d3361e6861824eb05b11faefe5080ba777",
    ),
    "judgments": (
        BANK / "review/independent-review-2.jsonl",
        "b4546ab59bf157a179c7d0730cf1a6b28bf9ec761e7bc9ece6de8c0428579bb0",
    ),
    "design": (
        BANK / "query_freeze/query-freeze.jsonl",
        "ac5b1539fb5575b6345283da7fcb6780f61b8ccb32b4448f5e266c61ce35a7ff",
    ),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_pinned(src):
    out = {}
    for name, (p, sha) in src.items():
        b = p.read_bytes()
        if digest(b) != sha:
            raise ValueError(f"frozen input changed: {name}")
        out[name] = [json.loads(x) for x in b.splitlines()]
    return out


def uid(rows, key="id"):
    out = {x[key]: x for x in rows}
    if len(out) != len(rows) or len(out) != 24:
        raise ValueError("missing/non-unique identity")
    return out


def count(rows):
    clean = [r for r in rows if r["ok"]]
    return {
        "n": len(rows),
        "errors": len(rows) - len(clean),
        "baseline_nonempty": sum(bool(r["n_baseline"]) for r in clean),
        "candidate_nonempty": sum(bool(r["n_candidate"]) for r in clean),
        "newly_emptied": sum(
            bool(r["n_baseline"]) and not r["n_candidate"] for r in clean
        ),
        "nominated_hits_before": sum(bool(r["nom_baseline"]) for r in clean),
        "nominated_hits_after": sum(bool(r["nom_candidate"]) for r in clean),
    }


def scores(raw, inputs):
    q = uid(inputs["questions"])
    b = uid(inputs["blind"])
    j = uid(inputs["judgments"])
    d = uid(inputs["design"])
    m = uid(inputs["crosswalk"], "anonymous_id")
    wire = uid(raw["rows"])
    if (
        set(q) != set(d)
        or set(q) != set(wire)
        or set(m) != set(b)
        or set(m) != set(j)
        or {x["question_id"] for x in m.values()} != set(q)
        or raw["question_list_sha256"] != PINS["questions"][1]
        or raw["protocol_sha256"]
        != "191a48e7e07fe210ca5687a8ed3d37da815fd407f94ea03f0f76f374fb9b189c"
        or raw["authorized_count"] != 384
        or any(
            raw[k] != 0
            for k in ["generation_calls", "model_calls", "external_host_calls"]
        )
        or raw["labels_read"] is not False
    ):
        raise ValueError("incompatible run/identities")
    rows = []
    for anon, link in m.items():
        k = link["question_id"]
        item = wire[k]
        lab = j[anon]
        if (
            b[anon]["question"] != q[k]["question"]
            or q[k]["question"] != d[k]["question"]
        ):
            raise ValueError("blind crosswalk changed")
        if item["question_sha256"] != digest(q[k]["question"].encode()):
            raise ValueError("mismatched query")
        ok = item["status"] == "ok"
        before = item["baseline"]
        after = item["candidate"]
        nom = {
            (x["excerpt_id"], x["excerpt_sha256"], x["physical_page"])
            for x in lab["evidence"]
        }
        if ok and (
            not isinstance(before, list) or len(before) > 5 or after not in [before, []]
        ):
            raise ValueError("changed order, partial retention or unsuitable count")

        def overlap(res, nominated):
            if res is None:
                return None
            return sorted(
                {(x["excerpt_id"], x["excerpt_sha256"], x["page"]) for x in res}
                & nominated
            )

        rows.append(
            {
                "id": k,
                "blinded_id": anon,
                "ok": ok,
                "category": d[k]["author_expected_category"],
                "relevance": lab["standalone_relevance"],
                "support": lab["support_in_authorized_pool"],
                "n_baseline": None if before is None else len(before),
                "n_candidate": None if after is None else len(after),
                "nom_baseline": overlap(before, nom),
                "nom_candidate": overlap(after, nom),
            }
        )
    rows.sort(key=lambda x: x["id"])
    by_j = {
        k: count([r for r in rows if r["relevance"] == k])
        for k in sorted({r["relevance"] for r in rows})
    }
    by_s = {
        k: count([r for r in rows if r["support"] == k])
        for k in sorted({r["support"] for r in rows})
    }
    by_d = {
        k: count([r for r in rows if r["category"] == k])
        for k in sorted({r["category"] for r in rows})
    }
    supported = count(
        [r for r in rows if (r["relevance"], r["support"]) == ("relevant", "full")]
    )

    def half(c):
        return (
            c["baseline_nonempty"] > 0
            and 2 * c["newly_emptied"] >= c["baseline_nonempty"]
        )

    checks = {
        "all_24_completed_without_error": all(r["ok"] for r in rows),
        "zero_incremental_abstention_on_independently_full_relevant": supported["n"] > 0
        and supported["baseline_nonempty"] > 0
        and supported["newly_emptied"] == 0,
        "suppress_at_least_half_of_outside_baseline_nonempty": half(
            by_j["plainly_outside"]
        ),
        "suppress_at_least_half_of_missing_referent_baseline_nonempty": half(
            by_j["referent_missing"]
        ),
    }
    return {
        "n": 24,
        "approved_count": 384,
        "primary_checks": checks,
        "all_preconditions_met": all(checks.values()),
        "overall": count(rows),
        "independent_relevance": by_j,
        "independent_support": by_s,
        "author_design_groups": by_d,
        "supported_related": supported,
        "per_question": rows,
        "citation_overlap_is_any_nominated_id_hash_page_not_semantic_precision_or_complete_support": True,
        "model_answers_evaluated": 0,
        "external_hosts_tested": 0,
    }


def main():
    a = argparse.ArgumentParser()
    for key in ["first", "replay", "out"]:
        a.add_argument("--" + key, type=Path, required=True)
    ns = a.parse_args()
    first = ns.first.read_bytes()
    replay = ns.replay.read_bytes()
    if (
        first != replay
        or digest(first)
        != "057d75d4b136fa2665a242ff5411c196ecf091b4e1e8b732e7c3971bf6ff1a50"
        or ns.out.exists()
    ):
        raise ValueError(
            "rank receipt changed, JSON bytes differ, or output already exists"
        )
    out = scores(json.loads(first), load_pinned(PINS))
    out["run_sha256"] = digest(first)
    out["input_sha256"] = {k: v[1] for k, v in PINS.items()}
    ns.out.write_bytes(
        (json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    )


if __name__ == "__main__":
    main()
