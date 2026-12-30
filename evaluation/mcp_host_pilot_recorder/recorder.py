"""Offline paired-host pilot registry: metadata only, no model/API/network."""

import argparse
import json
import re
from pathlib import Path

ARMS = ("no_material", "direct_material", "mcp")
STATUSES = (
    "not_run",
    "blocked_rights",
    "unsupported_host",
    "unobservable",
    "completed",
)
HASH = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
FIELDS = (
    "host",
    "model",
    "version",
    "prompt_sha256",
    "pool",
    "material_budget",
    "output_budget",
    "fresh_chat",
)
SCORES = ("correctness", "claim_support", "citation_exactness", "citation_ability")


def keys(obj, required):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError("unexpected field set")


def ident(x):
    if not isinstance(x, str) or not ID.fullmatch(x):
        raise ValueError("invalid metadata label")


def digest(x):
    if not isinstance(x, str) or not HASH.fullmatch(x):
        raise ValueError("invalid digest")


def integer(x, low, high):
    if type(x) is not int or not low <= x <= high:
        raise ValueError("invalid integer")


def unique(items):
    if not isinstance(items, list) or len(items) != len(set(items)):
        raise ValueError("invalid or duplicate IDs")
    for x in items:
        ident(x)


def source_row(row):
    keys(row, ("id", "edition", "page", "sha256"))
    ident(row["id"])
    digest(row["edition"])
    digest(row["sha256"])
    integer(row["page"], 1, 100000)


def contract(obj):
    keys(obj, FIELDS)
    for k in ("host", "model", "version"):
        ident(obj[k])
    digest(obj["prompt_sha256"])
    unique(obj["pool"])
    integer(obj["material_budget"], 0, 100000)
    integer(obj["output_budget"], 1, 100000)
    if type(obj["fresh_chat"]) is not bool:
        raise ValueError("bad fresh-chat indicator")


def selection(items, universe):
    if not isinstance(items, list):
        raise TypeError("bad receipts")
    ids = []
    for row in items:
        source_row(row)
        id = row["id"]
        if universe.get(id) != row:
            raise ValueError("unapproved or inconsistent evidence")
        ids.append(id)
    unique(ids)


def report(doc, *, oracle_ids_by_question=None):
    keys(doc, ("schema", "pilot_id", "fixture_only", "preregistered", "runs"))
    if doc["schema"] != "mcp-host-pilot-v1" or type(doc["fixture_only"]) is not bool:
        raise ValueError("schema")
    ident(doc["pilot_id"])
    pre = doc["preregistered"]
    keys(
        pre,
        (
            "contract",
            "evidence",
            "questions",
            "review_rule_sha256",
            "blind_review_expected",
        ),
    )
    contract(pre["contract"])
    digest(pre["review_rule_sha256"])
    if type(pre["blind_review_expected"]) is not bool:
        raise ValueError("review flag")
    universe = {}
    for row in pre["evidence"]:
        source_row(row)
        if row["id"] in universe:
            raise ValueError("duplicate source")
        universe[row["id"]] = row
    if (
        set(pre["contract"]["pool"]) != set(universe)
        or not pre["contract"]["fresh_chat"]
    ):
        raise ValueError("invalid preregistered pool")
    questions = {}
    for q in pre["questions"]:
        keys(q, ("id", "question_sha256", "required_points"))
        ident(q["id"])
        digest(q["question_sha256"])
        unique(q["required_points"])
        if not q["required_points"] or q["id"] in questions:
            raise ValueError("duplicate/empty question")
        questions[q["id"]] = q
    runs = {}
    counts = {a: {s: 0 for s in STATUSES} for a in ARMS}
    for r in doc["runs"]:
        keys(
            r,
            (
                "question_id",
                "question_sha256",
                "arm",
                "status",
                "contract",
                "timestamp_utc",
                "actual_evidence",
                "tool_trace",
                "review",
                "latency_ms",
                "user_experience",
                "cost_observed",
                "revocation",
            ),
        )
        q, a = r["question_id"], r["arm"]
        if (
            q not in questions
            or a not in ARMS
            or r["status"] not in STATUSES
            or (q, a) in runs
        ):
            raise ValueError("bad run identity")
        if r["question_sha256"] is not None:
            digest(r["question_sha256"])
        runs[q, a] = r
        counts[a][r["status"]] += 1
        if r["status"] != "completed" and any(
            r[k] is not None
            for k in (
                "review",
                "actual_evidence",
                "tool_trace",
                "latency_ms",
                "user_experience",
                "cost_observed",
                "revocation",
            )
        ):
            raise ValueError("not-completed records cannot be scored")
        if r["contract"] is not None:
            contract(r["contract"])
        if r["timestamp_utc"] is not None and (
            not isinstance(r["timestamp_utc"], str)
            or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", r["timestamp_utc"]
            )
        ):
            raise ValueError("UTC timestamp")
        if r["status"] == "completed" and (
            r["contract"] is None or r["timestamp_utc"] is None
        ):
            raise ValueError("completed requires observed contract/time")
        if r["actual_evidence"] is not None:
            keys(r["actual_evidence"], ("seen", "fetched", "visible_chars"))
            for k in ("seen", "fetched"):
                selection(r["actual_evidence"][k], universe)
            integer(r["actual_evidence"]["visible_chars"], 0, 10000000)
            evidence = r["actual_evidence"]
            seen_ids = {x["id"] for x in evidence["seen"]}
            fetched_ids = {x["id"] for x in evidence["fetched"]}
            if not fetched_ids.issubset(seen_ids):
                raise ValueError("fetched evidence not included in seen")
            if bool(seen_ids) != bool(evidence["visible_chars"]):
                raise ValueError("seen evidence and exposed characters inconsistent")
            if a != "mcp" and fetched_ids:
                raise ValueError("non-MCP arm cannot record MCP fetched evidence")
        if r["tool_trace"] is not None:
            keys(r["tool_trace"], ("search_calls", "fetch_calls", "receipts"))
            integer(r["tool_trace"]["search_calls"], 0, 10000)
            integer(r["tool_trace"]["fetch_calls"], 0, 10000)
            selection(r["tool_trace"]["receipts"], universe)
            if len(r["tool_trace"]["receipts"]) > r["tool_trace"]["fetch_calls"]:
                raise ValueError("receipt count")
            if a == "mcp" and r["actual_evidence"] is not None:
                trace_ids = {x["id"] for x in r["tool_trace"]["receipts"]}
                if trace_ids != fetched_ids:
                    raise ValueError("fetched evidence and receipt set mismatch")
        if r["review"] is not None:
            rev = r["review"]
            keys(
                rev,
                (
                    "reviewer_id",
                    "independent",
                    "blinded",
                    "points",
                    "point_support",
                    "correctness",
                    "claim_support",
                    "citation_exactness",
                    "citation_ability",
                ),
            )
            ident(rev["reviewer_id"])
            if any(type(rev[k]) is not bool for k in ("independent", "blinded")):
                raise ValueError("review flags")
            keys(rev["points"], questions[q]["required_points"])
            keys(rev["point_support"], questions[q]["required_points"])
            if any(
                v
                not in (
                    "supported",
                    "unsupported",
                    "partial",
                    "not_assessed",
                    "not_applicable",
                )
                for v in rev["point_support"].values()
            ):
                raise ValueError("point support enum")
            if any(
                v not in ("met", "partial", "missing", "not_assessed")
                for v in rev["points"].values()
            ):
                raise ValueError("point enum")
            for k in SCORES:
                if rev[k] not in (
                    "pass",
                    "fail",
                    "partial",
                    "not_assessed",
                    "not_applicable",
                ):
                    raise ValueError("score enum")
        if r["latency_ms"] is not None:
            integer(r["latency_ms"], 0, 100000000)
        if r["user_experience"] not in (None, "easy", "friction", "blocked"):
            raise ValueError("UX enum")
        if r["cost_observed"] not in (
            None,
            "zero",
            "metered",
            "subscription",
            "unknown",
        ):
            raise ValueError("cost enum")
        if r["revocation"] not in (
            None,
            "not_tested",
            "denied",
            "still_available",
            "unobservable",
        ):
            raise ValueError("revocation enum")
    rows = []
    paired = []
    for q in questions:
        reasons = []
        for a in ARMS:
            r = runs.get((q, a))
            if r is None:
                reasons.append(a + ":missing_run")
                counts[a]["not_run"] += 1
                continue
            if r["status"] != "completed":
                reasons.append(a + ":" + r["status"])
                continue
            expected = dict(pre["contract"])
            if a == "no_material":
                expected.update(pool=[], material_budget=0)
            if r["question_sha256"] != questions[q]["question_sha256"]:
                reasons.append(a + ":question_mismatch")
            if r["contract"] != expected:
                reasons.append(a + ":contract_mismatch")
            e = r["actual_evidence"]
            if e is None:
                reasons.append(a + ":visibility_unobservable")
            elif e["visible_chars"] > expected["material_budget"] or (
                a == "no_material" and (e["seen"] or e["fetched"])
            ):
                reasons.append(a + ":exposure_mismatch")
            if (
                a == "direct_material"
                and e is not None
                and {x["id"] for x in e["seen"]}
                != set(
                    expected["pool"]
                    if oracle_ids_by_question is None
                    else oracle_ids_by_question[q]
                )
            ):
                reasons.append(a + ":direct_material_incomplete")
            if a == "mcp" and r["tool_trace"] is None:
                reasons.append(a + ":tool_use_unobservable")
            if (
                a != "mcp"
                and r["tool_trace"] is not None
                and (r["tool_trace"]["search_calls"] or r["tool_trace"]["fetch_calls"])
            ):
                reasons.append(a + ":unexpected_mcp_calls")
            rev = r["review"]
            if (
                rev is None
                or not rev["independent"]
                or (pre["blind_review_expected"] and not rev["blinded"])
            ):
                reasons.append(a + ":review_missing_or_not_independent")
            elif "not_assessed" in rev["points"].values() or rev["correctness"] in (
                "not_assessed",
                "not_applicable",
            ):
                reasons.append(a + ":quality_not_assessed")
        if not reasons:
            paired.append(q)
        rows.append({"question_id": q, "eligible": not reasons, "reasons": reasons})
    quality = {}
    observations = {}
    arm_denominators = {}
    for a in ARMS:
        completed = [
            r for (_, arm), r in runs.items() if arm == a and r["status"] == "completed"
        ]
        reviewed = [
            r
            for r in completed
            if r["review"] is not None
            and r["review"]["independent"]
            and (not pre["blind_review_expected"] or r["review"]["blinded"])
            and "not_assessed" not in r["review"]["points"].values()
            and r["review"]["correctness"] not in ("not_assessed", "not_applicable")
        ]
        arm_denominators[a] = {
            "planned": len(questions),
            "completed": len(completed),
            "complete_exposure_observed": sum(
                r["actual_evidence"] is not None for r in completed
            ),
            "complete_tool_trace_observed": sum(
                r["tool_trace"] is not None for r in completed
            ),
            "independently_scored_correctness": len(reviewed),
            "paired_eligible": len(paired),
        }
        reviews = [runs[q, a]["review"] for q in paired]
        points = [v for r in reviews for v in r["points"].values()]
        support = [
            v
            for r in reviews
            for v in r["point_support"].values()
            if v not in ("not_assessed", "not_applicable")
        ]
        qscores = {}
        for k in SCORES:
            vals = [
                r[k] for r in reviews if r[k] not in ("not_assessed", "not_applicable")
            ]
            qscores[k] = {
                "denominator": len(vals),
                "pass": vals.count("pass"),
                "partial": vals.count("partial"),
                "fail": vals.count("fail"),
            }
        eligible_runs = [runs[q, a] for q in paired]
        latencies = [
            r["latency_ms"] for r in eligible_runs if r["latency_ms"] is not None
        ]
        trace = [r["tool_trace"] for r in eligible_runs if r["tool_trace"] is not None]
        observations[a] = {
            "latency_observed_n": len(latencies),
            "mean_latency_ms": sum(latencies) / len(latencies) if latencies else None,
            "tool_trace_observed_n": len(trace),
            "search_calls": sum(x["search_calls"] for x in trace) if trace else None,
            "fetch_calls": sum(x["fetch_calls"] for x in trace) if trace else None,
            "ux": {
                v: sum(r["user_experience"] == v for r in eligible_runs)
                for v in ("easy", "friction", "blocked", None)
            },
            "cost": {
                v: sum(r["cost_observed"] == v for r in eligible_runs)
                for v in ("zero", "metered", "subscription", "unknown", None)
            },
            "revocation": {
                v: sum(r["revocation"] == v for r in eligible_runs)
                for v in (
                    "not_tested",
                    "denied",
                    "still_available",
                    "unobservable",
                    None,
                )
            },
        }
        quality[a] = {
            "n_paired": len(reviews),
            "points": {
                "denominator": len(points),
                "met": points.count("met"),
                "partial": points.count("partial"),
                "missing": points.count("missing"),
            },
            "scores": qscores,
            "claim_support_points": {
                "denominator": len(support),
                "supported": support.count("supported"),
                "unsupported": support.count("unsupported"),
                "partial": support.count("partial"),
            },
        }
    return {
        "schema": "mcp-host-pilot-report-v1",
        "pilot_id": doc["pilot_id"],
        "fixture_only": doc["fixture_only"],
        "planned_questions": len(questions),
        "paired_questions": len(paired),
        "counts": counts,
        "comparability": rows,
        "quality": quality,
        "arm_denominators": arm_denominators,
        "observations": observations,
        "limitation": "Small paired descriptive pilot; not statistical superiority. Missing/blocked/unobservable not scored. Tool calls not sample counts. Recorder executes no AI calls.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path)
    p.add_argument("--format", choices=("json", "summary"), default="summary")
    a = p.parse_args()
    try:
        raw = a.record.read_bytes()
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("large input")

        def unique_object(pairs):
            obj = {}
            for k, v in pairs:
                if k in obj:
                    raise ValueError("duplicate JSON field")
                obj[k] = v
            return obj

        result = report(json.loads(raw, object_pairs_hook=unique_object))
    except (OSError, ValueError, TypeError, KeyError):
        print("Record invalid. No source or private fields displayed.")
        return 2
    if a.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Paired eligible questions: {result['paired_questions']}/{result['planned_questions']}"
        )
        if result["fixture_only"]:
            print("FICTIONAL FIXTURE ONLY — no live AI calls.")
        for arm in ARMS:
            print(
                arm,
                result["counts"][arm],
                "correctness:",
                result["quality"][arm]["scores"]["correctness"],
            )
        for row in result["comparability"]:
            if not row["eligible"]:
                print(row["question_id"], "; ".join(row["reasons"]))
        print(result["limitation"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
