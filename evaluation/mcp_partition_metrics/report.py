"""Deterministic V2 report generation; no I/O except explicitly passed receipts."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from metrics import paired, score_one, validate_equal_banks


def evaluate(
    parents, children, reviewers, expected_sources, methods, rows, *, enforce_pins=True
):
    banks = validate_equal_banks(parents, children)
    if enforce_pins and (
        len(parents) != 37 or any(len(b) != 74 for b in banks.values())
    ):
        raise ValueError("Wrong frozen bank geometry")
    planned = {
        (a, m, id) for a in ("a", "b") for m in methods for id in expected_sources
    }
    observed = {(r["arm"], r["method"], r["question"]) for r in rows}
    if planned != observed or len(observed) != len(rows):
        raise ValueError("Incomplete or duplicate arm/method/question rows")
    result = []
    for reviewer, questions in sorted(reviewers.items()):
        by = {q.id: q for q in questions}
        if len(by) != len(questions) or set(by) != set(expected_sources):
            raise ValueError("Reviewer question set does not match frozen questions")
        if enforce_pins and (
            sum(q.answerable for q in questions) != 9 or len(questions) != 12
        ):
            raise ValueError("Expected 9 positive and 3 control rows")
        for row in sorted(rows, key=lambda r: (r["arm"], r["method"], r["question"])):
            arm, method, id = row["arm"], row["method"], row["question"]
            costs = {
                k: row[k]
                for k in ("search_calls", "fetch_calls", "search_ms", "fetch_ms")
            }
            if any(
                type(costs[k]) is not int or costs[k] < 0
                for k in ("search_calls", "fetch_calls")
            ):
                raise ValueError("Invalid measured calls")
            if any(
                type(costs[k]) not in (float, int) or not 0 <= costs[k] < float("inf")
                for k in ("search_ms", "fetch_ms")
            ):
                raise ValueError("Invalid measured timings")
            if row["status"] == "ok":
                scored = score_one(
                    by[id],
                    banks[arm],
                    expected_sources[id],
                    row["ranked_ids"],
                    row["packed_ids"],
                )
                if scored["packed_chars"] != row["packed_chars"]:
                    raise ValueError("Wire/verified span char cost mismatch")
            else:
                scored = None
            result.append(
                {
                    "reviewer": reviewer,
                    "arm": arm,
                    "method": method,
                    "question": id,
                    "answerable": by[id].answerable,
                    "status": row["status"],
                    **costs,
                    "result": scored,
                }
            )
    pairs = []
    lookup = {(r["reviewer"], r["method"], r["question"], r["arm"]): r for r in result}
    for reviewer in sorted(reviewers):
        for method in sorted(methods):
            for id in sorted(expected_sources):
                a, b = (lookup[reviewer, method, id, arm] for arm in ("a", "b"))
                values = (
                    None
                    if a["result"] is None or b["result"] is None
                    else paired(a["result"], b["result"])
                )
                pairs.append(
                    {
                        "reviewer": reviewer,
                        "method": method,
                        "question": id,
                        "answerable": a["answerable"],
                        "a_status": a["status"],
                        "b_status": b["status"],
                        "delta": values,
                    }
                )
    return result, pairs


def summarize(rows, pairs):
    groups = defaultdict(list)
    for r in rows:
        groups[r["reviewer"], r["arm"], r["method"]].append(r)
    summary = []
    for (reviewer, arm, method), rs in sorted(groups.items()):
        positive = [r for r in rs if r["answerable"]]
        scored = [r["result"] for r in positive if r["result"] is not None]
        controls = [r for r in rs if not r["answerable"]]
        c = [r["result"] for r in controls if r["result"] is not None]
        s = {
            "reviewer": reviewer,
            "arm": arm,
            "method": method,
            "positive_planned": len(positive),
            "positive_scored": len(scored),
            "positive_failed": len(positive) - len(scored),
            "controls_planned": len(controls),
            "controls_scored": len(c),
            "controls_nonempty": sum(bool(r["packed_ids"]) for r in c),
        }
        for stage in ("ranked", "packed", "pool"):
            s[f"{stage}_complete"] = sum(r[stage]["complete_question"] for r in scored)
            s[f"{stage}_complete_groups"] = sum(
                r[stage]["complete_groups"] for r in scored
            )
        for field in ("source_version_hit_top5", "source_version_hit_packed"):
            s[field] = sum(r[field] for r in scored)
        for field in ("pool_budget_oracle", "top5_budget_oracle"):
            s[field + "_yes"] = sum(r[field]["status"] == "YES" for r in scored)
        for key in ("search_calls", "fetch_calls", "search_ms", "fetch_ms"):
            s[key] = sum(r[key] for r in rs)
        s["packed_chars_total"] = sum(
            r["result"]["packed_chars"] for r in rs if r["result"] is not None
        )
        summary.append(s)
    ps = []
    pp = defaultdict(list)
    for r in pairs:
        pp[r["reviewer"], r["method"]].append(r)
    for (reviewer, method), rs in sorted(pp.items()):
        positive = [r for r in rs if r["answerable"]]
        deltas = [r["delta"] for r in positive if r["delta"] is not None]
        s = {
            "reviewer": reviewer,
            "method": method,
            "paired_positive_planned": len(positive),
            "paired_positive_scored": len(deltas),
        }
        for field in (
            "ranked_complete_delta",
            "packed_complete_delta",
            "ranked_groups_delta",
            "packed_groups_delta",
            "source_version_hit_top5_delta",
        ):
            s[field + "_B_better"] = sum(r[field] > 0 for r in deltas)
            s[field + "_A_better"] = sum(r[field] < 0 for r in deltas)
            s[field + "_tie"] = sum(r[field] == 0 for r in deltas)
        ps.append(s)
    return summary, ps


def write_outputs(directory: Path, rows, pairs):
    directory.mkdir(exist_ok=False, parents=True)
    summary, paired_summary = summarize(rows, pairs)
    data = {
        "statement": "Strict coordinate coverage; not model generation correctness, semantic expert evidence, or broad performance.",
        "per_question": rows,
        "pairs": pairs,
        "summary": summary,
        "paired_summary": paired_summary,
    }
    (directory / "metrics.json").write_text(json.dumps(data, indent=2) + "\n")
    per = []
    for row in rows:
        r = {k: v for k, v in row.items() if k != "result"}
        if row["result"] is not None:
            x = row["result"]
            for stage in ("ranked", "packed", "pool"):
                for field in (
                    "complete_question",
                    "complete_groups",
                    "unique_char_coverage",
                ):
                    r[stage + "_" + field] = x[stage][field]
            for field in (
                "source_version_hit_top5",
                "source_version_hit_packed",
                "packed_chars",
            ):
                r[field] = x[field]
            for field in ("pool_budget_oracle", "top5_budget_oracle"):
                r[field + "_status"] = x[field]["status"]
        per.append(r)
    flat_pairs = [
        {**{k: v for k, v in r.items() if k != "delta"}, **(r["delta"] or {})}
        for r in pairs
    ]
    for name, records in (
        ("per-question", per),
        ("pairs", flat_pairs),
        ("summary", summary),
        ("paired-summary", paired_summary),
    ):
        fields = list(dict.fromkeys(key for row in records for key in row))
        with (directory / (name + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(records)
