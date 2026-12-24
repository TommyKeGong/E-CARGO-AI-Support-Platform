# ruff: noqa: I001
"""V3N frozen metadata-only natural transfer scoring."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

V2 = Path(__file__).resolve().parents[2] / "mcp_partition_metrics"
PIN = "3eb55d5165fd3a6029ce75f60c3a4a26369840afb39b1993f68a92a7c17ecf4f"
if hashlib.sha256((V2 / "metrics.py").read_bytes()).hexdigest() != PIN:
    raise RuntimeError("V2 frozen scorer hash mismatch")
sys.path.insert(0, str(V2))
from metrics import Question, Span, score_one, validate_equal_banks
from bounds import Group

STATUSES = ("complete", "partial", "insufficient", "uncertain")
STAGES = ("ranked", "packed", "pool")
ORACLES = ("pool_budget_oracle", "top5_budget_oracle")


def convert_label(id, annotation):
    status = annotation["status"]
    if status not in STATUSES:
        raise ValueError("Unknown pre-ranked status")
    points = annotation["points"]
    if status == "complete" and not points:
        raise ValueError("Complete label without support points")
    # Only complete/partial labels constitute support-testable points.
    # Preserve other status and its point count; do not promote uncertain
    # annotations or silently count an empty group as support.
    if status not in ("complete", "partial") or not points:
        return Question(id, False, ())
    groups = []
    for i, point in enumerate(points, 1):
        alternatives = tuple(
            tuple(
                Span(
                    **{
                        k: s[k]
                        for k in (
                            "id",
                            "paper",
                            "edition",
                            "page",
                            "page_sha256",
                            "start",
                            "end",
                            "char_cost",
                        )
                    }
                )
                for s in alt
            )
            for alt in point["alternatives"]
        )
        if not alternatives:
            raise ValueError("Support-testable point without alternatives")
        groups.append(Group(f"P{i}", alternatives))
    return Question(id, True, tuple(groups))


def score_rows(parents, children, reviewers, scopes, rows, *, formal=True):
    bank = validate_equal_banks(parents, children)
    if formal and (
        len(parents) != 37
        or any(
            len(r) != 74 or sum(s.char_cost for s in r) != 17695 for r in bank.values()
        )
        or len(scopes) != 12
    ):
        raise ValueError("Frozen V3 geometry/question count mismatch")
    planned = {(arm, id) for arm in ("a", "b") for id in scopes}
    seen = {(r["arm"], r["question"]) for r in rows}
    if seen != planned or len(seen) != len(rows):
        raise ValueError("Missing or repeated paired wire rows")
    out = []
    for reviewer, labels in sorted(reviewers.items()):
        if set(labels) != set(scopes):
            raise ValueError("Reviewer scope mismatch")
        for row in sorted(rows, key=lambda r: (r["arm"], r["question"])):
            id = row["question"]
            arm = row["arm"]
            annotation = labels[id]
            q = convert_label(id, annotation)
            status = annotation["status"]
            r = {
                "reviewer": reviewer,
                "arm": arm,
                "question": id,
                "source": scopes[id][0],
                "label_status": status,
                "labelled_points": len(annotation["points"]),
                "testable_points": len(q.groups) if q.answerable else 0,
                "wire_status": row["status"],
            }
            for k in ("search_calls", "fetch_calls", "search_ms", "fetch_ms"):
                v = row[k]
                if k.endswith("calls"):
                    if type(v) is not int or v < 0:
                        raise ValueError("Bad tool count")
                elif v is not None and (
                    type(v) not in (float, int) or not 0 <= v < float("inf")
                ):
                    raise ValueError("Bad request timing")
                r[k] = v
            if row["status"] != "ok":
                r["result"] = None
            else:
                result = score_one(
                    q,
                    bank[arm],
                    tuple(scopes[id]),
                    row["ranked_ids"],
                    row["packed_ids"],
                )
                if result["packed_chars"] != row["packed_chars"]:
                    raise ValueError("Wire/coordinate cost mismatch")
                r["result"] = result
                for stage in STAGES:
                    # For partial support this measures available labelled
                    # points, never complete answer credit.
                    r[f"{stage}_full_all12"] = bool(
                        status == "complete" and result[stage]["complete_question"]
                    )
                for stage in ORACLES:
                    r[f"{stage}_full_all12"] = bool(
                        status == "complete" and result[stage]["status"] == "YES"
                    )
            out.append(r)
    return out


def summarize_one(rows):
    good = [r for r in rows if r["result"] is not None]
    full = [r for r in good if r["label_status"] == "complete"]
    points = [r for r in good if r["testable_points"]]
    out = {
        "planned": len(rows),
        "scored": len(good),
        "failed": len(rows) - len(good),
        "adjudicable_complete_scored": len(full),
        "all_testable_points": sum(r["testable_points"] for r in points),
        "planned_testable_points": sum(r["testable_points"] for r in rows),
    }
    for status in STATUSES:
        out[f"{status}_planned"] = sum(r["label_status"] == status for r in rows)
        out[f"{status}_scored"] = sum(r["label_status"] == status for r in good)
        out[f"{status}_nonempty_packed"] = sum(
            bool(r["result"]["packed_ids"]) for r in good if r["label_status"] == status
        )
    for stage in (*STAGES, *ORACLES):
        out[f"{stage}_full_all12_n"] = sum(r[f"{stage}_full_all12"] for r in good)
    for stage in STAGES:
        out[f"{stage}_known_groups"] = sum(
            r["result"][stage]["complete_groups"] for r in points
        )
        out[f"{stage}_known_groups_fraction"] = (
            out[f"{stage}_known_groups"] / out["all_testable_points"]
            if out["all_testable_points"]
            else None
        )
        out[f"{stage}_char_fraction_mean"] = (
            sum(
                r["result"][stage]["mean_best_alternative_char_coverage"]
                for r in points
            )
            / len(points)
            if points
            else None
        )
    for k in ("source_version_hit_top5", "source_version_hit_packed"):
        out[k] = sum(r["result"][k] for r in good)
    for k in ("search_calls", "fetch_calls", "search_ms", "fetch_ms"):
        out[k] = None if any(r[k] is None for r in rows) else sum(r[k] for r in rows)
    out["packed_chars"] = sum(r["result"]["packed_chars"] for r in good)
    return out


def paired_one(rows):
    by = {(r["arm"], r["question"]): r for r in rows}
    ids = sorted({r["question"] for r in rows})
    result = []
    for id in ids:
        a, b = (by[arm, id] for arm in ("a", "b"))
        delta = {
            "question": id,
            "source": a["source"],
            "label_status": a["label_status"],
        }
        if a["result"] is None or b["result"] is None:
            delta["paired"] = False
        else:
            delta["paired"] = True
            for stage in (*STAGES, *ORACLES):
                field = f"{stage}_full_all12"
                delta[field + "_B_minus_A"] = int(b[field]) - int(a[field])
            for stage in STAGES:
                delta[stage + "_known_groups_B_minus_A"] = (
                    (
                        b["result"][stage]["complete_groups"]
                        - a["result"][stage]["complete_groups"]
                    )
                    if a["testable_points"]
                    else None
                )
        result.append(delta)
    return result


def summaries(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["reviewer"]].append(r)
    summary = []
    pairs = []
    sensitivity = []
    for reviewer, rs in sorted(by.items()):
        pair = paired_one(rs)
        pairs.extend(dict(reviewer=reviewer, **p) for p in pair)
        sources = sorted({r["source"] for r in rs})
        selections = (
            [("all", rs)]
            + [(f"source:{s}", [r for r in rs if r["source"] == s]) for s in sources]
            + [(f"leave_out:{s}", [r for r in rs if r["source"] != s]) for s in sources]
        )
        for stratum, relevant in selections:
            for arm in ("a", "b"):
                summary.append(
                    dict(
                        reviewer=reviewer,
                        stratum=stratum,
                        arm=arm,
                        **summarize_one([r for r in relevant if r["arm"] == arm]),
                    )
                )
            ids = {r["question"] for r in relevant}
            pp = [p for p in pair if p["question"] in ids and p["paired"]]
            record = {
                "reviewer": reviewer,
                "stratum": stratum,
                "paired_questions": len(pp),
                "planned_questions": len(ids),
                "paired_adjudicable_complete": sum(
                    p["label_status"] == "complete" for p in pp
                ),
            }
            for field in (
                "ranked_full_all12_B_minus_A",
                "packed_full_all12_B_minus_A",
                "packed_known_groups_B_minus_A",
            ):
                vv = [p[field] for p in pp if p[field] is not None]
                record[field + "_positive"] = sum(v > 0 for v in vv)
                record[field + "_negative"] = sum(v < 0 for v in vv)
                record[field + "_ties"] = sum(v == 0 for v in vv)
                record[field + "_net"] = sum(vv)
            sensitivity.append(record)
    return summary, pairs, sensitivity


def write_outputs(directory: Path, rows):
    summary, pairs, sensitivity = summaries(rows)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "metrics.json").write_text(
        json.dumps(
            {
                "per_query": rows,
                "summary": summary,
                "pairs": pairs,
                "sensitivity": sensitivity,
            },
            indent=2,
        )
        + "\n"
    )
    per = []
    for r in rows:
        flat = {k: v for k, v in r.items() if k != "result"}
        x = r["result"]
        if x is not None:
            for stage in STAGES:
                flat[stage + "_known_points"] = x[stage]["complete_groups"]
            for stage in ORACLES:
                flat[stage + "_known_points_feasibility"] = x[stage]["status"]
            for k in (
                "source_version_hit_top5",
                "source_version_hit_packed",
                "packed_chars",
            ):
                flat[k] = x[k]
        per.append(flat)
    for name, records in (
        ("per-query", per),
        ("summary", summary),
        ("pairs", pairs),
        ("sensitivity", sensitivity),
    ):
        fields = list(dict.fromkeys(k for r in records for k in r))
        with (directory / (name + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(records)
