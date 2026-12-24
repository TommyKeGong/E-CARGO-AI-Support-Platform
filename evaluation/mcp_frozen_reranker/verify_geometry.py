"""Compare the two independently frozen implementations without changing labels."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import score_original


def semantic(value):
    if isinstance(value, list):
        return [semantic(x) for x in value]
    if isinstance(value, dict):
        return {
            k: semantic(v)
            for k, v in value.items()
            if k
            not in {
                "nodes",
                "work_steps",
                "source_interval_ids",
                "contributing_candidates",
                "witness",
                "witness_chars",
            }
        }
    return value


def check_witness(metric, feasible, candidates):
    if feasible["status"] == "INDETERMINATE":
        raise ValueError("No equivalence credit for indeterminate")
    if feasible["status"] != "YES":
        return 0
    ids = feasible["witness"]
    chars = sum(metric.bank[i].char_cost for i in ids)
    if (
        len(ids) > 3
        or len(set(ids)) != len(ids)
        or chars > 2400
        or chars != feasible["witness_chars"]
        or not set(ids) <= set(candidates)
        or not metric.complete(metric.mask_for_ids(ids))
    ):
        raise ValueError("Invalid complete witness")
    return 1


def verify(a, b, bank, reviewers, raw):
    from bounds import CoordinateMetric

    if semantic(a) != semantic(b):
        raise ValueError("Geometry outputs disagree")
    raw_rows = {(r["id"], r["method"]): r for r in raw["rows"]}
    metrics = {
        (reviewer, q.id): CoordinateMetric(q, bank)
        for reviewer, questions in reviewers.items()
        for q in questions
    }
    count = 0
    for output in (a, b):
        for row in output["rows"]:
            m = metrics[row["reviewer"], row["id"]]
            key = row["id"], row["method"]
            count += check_witness(
                m, row["same_pool20_budget"], raw_rows[key]["depth_ids"]["20"]
            )
            for arm in ("original", "reranked"):
                score = row[arm]
                count += check_witness(m, score["pool_budget_feasibility"], m.bank)
                count += check_witness(
                    m, score["ranked_budget_feasibility"], score["ranked_ids"]
                )
    return count


def main():
    orig, bounded, pages, pages_sha, raw, out = sys.argv[1:]
    a, b = (json.loads(Path(f).read_text()) for f in (orig, bounded))
    bank, reviewers = score_original.load_geometry(Path(pages), pages_sha)
    count = verify(a, b, bank, reviewers, json.loads(Path(raw).read_text()))
    page_rows = json.loads(Path(pages).read_text())
    obj = {
        "exact_quality_semantics": True,
        "rows_per_version": len(a["rows"]),
        "canonical_pages": len(page_rows),
        "empty_pages": sum(x["normalized_chars"] == 0 for x in page_rows),
        "bank_spans": len(bank),
        "checked_complete_witnesses": count,
        "indeterminate": 0,
    }
    Path(out).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
