"""Validate versioned metadata-only host evaluation receipts; no AI or network."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import recorder as old

SCHEMA = "mcp-host-claim-receipts-v1"
MAX_BYTES = 2 * 1024 * 1024
KINDS = ("answerable", "insufficient", "missing_referent")
POINT_STATUS = ("supported", "partial", "unsupported", "not_assessed")
ORIGINS = ("actual_host", "scripted_fixture", "model_double", "unobservable")
REVIEW_BASES = ("human_domain", "ai_assisted", "scripted", "not_assessed")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON field")
        out[key] = value
    return out


def read_json(path):
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("record too large")
    return raw, json.loads(raw, object_pairs_hook=unique_pairs)


def evidence_row(row):
    old.keys(row, ("id", "source", "edition", "page", "start", "end", "sha256"))
    old.source_row({k: row[k] for k in ("id", "edition", "page", "sha256")})
    old.ident(row["source"])
    old.integer(row["start"], 0, 100000000)
    old.integer(row["end"], row["start"] + 1, 100000000)


def match_receipt(row, universe, turn, recipient, authority, allowed):
    old.keys(row, ("evidence", "turn", "recipient", "authority_sha256"))
    evidence_row(row["evidence"])
    old.ident(row["turn"])
    old.ident(row["recipient"])
    old.digest(row["authority_sha256"])
    ref = row["evidence"]["id"]
    if ref not in allowed:
        return False
    return (
        row["evidence"] == universe.get(ref)
        and row["turn"] == turn
        and row["recipient"] == recipient
        and row["authority_sha256"] == authority
    )


def alternatives_complete(groups, refs):
    return {
        group: any(set(required) <= refs for required in choices)
        for group, choices in groups.items()
    }


def score(base_raw, base, extension):
    old.keys(extension, ("schema", "base_sha256", "preregistered", "runs"))
    if extension["schema"] != SCHEMA or extension["base_sha256"] != sha(base_raw):
        raise ValueError("base binding")
    pre = extension["preregistered"]
    old.keys(
        pre,
        (
            "recipient",
            "authority_sha256",
            "manifest_sha256",
            "sources",
            "questions",
            "tool_budget",
            "passage_budget",
            "legacy_prereg_sha256",
        ),
    )
    old.ident(pre["recipient"])
    old.digest(pre["authority_sha256"])
    old.digest(pre["manifest_sha256"])
    old.digest(pre["legacy_prereg_sha256"])
    base_pre = json.dumps(
        base["preregistered"], sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    if pre["legacy_prereg_sha256"] != sha(base_pre):
        raise ValueError("legacy preregistration binding")
    manifest = {k: v for k, v in pre.items() if k != "manifest_sha256"}
    encoded = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    if pre["manifest_sha256"] != sha(encoded):
        raise ValueError("manifest binding")
    old.integer(pre["passage_budget"], 1, 10000)
    old.keys(pre["tool_budget"], ("search_calls", "fetch_calls"))
    for cap in pre["tool_budget"].values():
        old.integer(cap, 0, 10000)
    universe = {}
    for row in pre["sources"]:
        evidence_row(row)
        if row["id"] in universe:
            raise ValueError("duplicate frozen evidence")
        universe[row["id"]] = row
    original = {r["id"]: r for r in base["preregistered"]["evidence"]}
    if {
        k: {f: r[f] for f in ("id", "edition", "page", "sha256")}
        for k, r in universe.items()
    } != original:
        raise ValueError("base/extension source mismatch")
    questions = {}
    originals = {r["id"]: r for r in base["preregistered"]["questions"]}
    oracle = {}
    for q in pre["questions"]:
        old.keys(q, ("id", "kind", "question_sha256", "groups", "oracle_ids"))
        if q["id"] in questions or q["id"] not in originals or q["kind"] not in KINDS:
            raise ValueError("question")
        orig = originals[q["id"]]
        if q["question_sha256"] != orig["question_sha256"]:
            raise ValueError("question hash")
        old.unique(q["oracle_ids"])
        if len(q["oracle_ids"]) > pre["passage_budget"]:
            raise ValueError("oracle passage budget")
        if not set(q["oracle_ids"]) <= set(universe):
            raise ValueError("oracle outside scope")
        if not isinstance(q["groups"], dict):
            raise ValueError("groups")
        for group, choices in q["groups"].items():
            old.ident(group)
            if not isinstance(choices, list) or not choices:
                raise ValueError("empty alternatives")
            for ids in choices:
                old.unique(ids)
                if not ids or not set(ids) <= set(universe):
                    raise ValueError("invalid necessary evidence")
        if q["kind"] == "answerable":
            if set(q["groups"]) != set(orig["required_points"]):
                raise ValueError("missing group for rubric")
            if not all(
                alternatives_complete(q["groups"], set(q["oracle_ids"])).values()
            ):
                raise ValueError("oracle not complete")
        elif q["groups"] or q["oracle_ids"]:
            raise ValueError("control cannot have answer evidence oracle")
        oracle[q["id"]] = q["oracle_ids"]
        questions[q["id"]] = q
    if set(questions) != set(originals):
        raise ValueError("missing preregistered question")
    legacy = old.report(base, oracle_ids_by_question=oracle)
    legacy_pairs = {r["question_id"]: r for r in legacy["comparability"]}
    base_runs = {(r["question_id"], r["arm"]): r for r in base["runs"]}
    turns = set()
    results = {}
    for run in extension["runs"]:
        old.keys(
            run,
            (
                "question_id",
                "arm",
                "origin",
                "trace_sha256",
                "answer_sha256",
                "turn",
                "recipient",
                "authority_sha256",
                "retrieved",
                "delivered",
                "claims",
                "review_basis",
                "disposition",
            ),
        )
        key = run["question_id"], run["arm"]
        if key in results or key not in base_runs or run["origin"] not in ORIGINS:
            raise ValueError("run")
        base_run = base_runs[key]
        if base_run["status"] != "completed":
            raise ValueError("non-completed supplemental run")
        if run["review_basis"] not in REVIEW_BASES:
            raise ValueError("review basis")
        if run["disposition"] not in ("answer", "abstain", "clarify", "not_assessed"):
            raise ValueError("disposition")
        for k in ("turn", "recipient"):
            old.ident(run[k])
        old.digest(run["authority_sha256"])
        if run["turn"] in turns:
            raise ValueError("reused turn")
        turns.add(run["turn"])
        if run["trace_sha256"] is not None:
            old.digest(run["trace_sha256"])
        if run["answer_sha256"] is not None:
            old.digest(run["answer_sha256"])
        if run["origin"] == "actual_host" and (
            base["fixture_only"]
            or run["trace_sha256"] is None
            or run["answer_sha256"] is None
        ):
            raise ValueError("actual run lacks provenance or fixture flag")
        q = questions[key[0]]
        arm = key[1]
        expected = (
            set(universe)
            if arm == "mcp"
            else set(oracle[key[0]])
            if arm == "direct_material"
            else set()
        )
        authority_ok = (
            run["recipient"] == pre["recipient"]
            and run["authority_sha256"] == pre["authority_sha256"]
        )
        failures = []
        if not authority_ok:
            failures.append("recipient_or_authority_mismatch")
        valid = {}
        for field in ("retrieved", "delivered"):
            seen = set()
            raw = run[field]
            if raw is None:
                valid[field] = None
                continue
            if not isinstance(raw, list):
                raise ValueError("receipt list")
            for row in raw:
                if (
                    match_receipt(
                        row,
                        universe,
                        run["turn"],
                        run["recipient"],
                        run["authority_sha256"],
                        expected,
                    )
                    and authority_ok
                ):
                    ref = row["evidence"]["id"]
                    if ref in seen:
                        raise ValueError("duplicate receipt")
                    seen.add(ref)
                else:
                    failures.append(field + "_identity_authority_or_turn_mismatch")
            valid[field] = seen
        if arm != "mcp" and valid["retrieved"]:
            failures.append("non_mcp_search")
        if (
            valid["delivered"] is not None
            and len(valid["delivered"]) > pre["passage_budget"]
        ):
            failures.append("passage_budget_exceeded")
        exposure = base_run["actual_evidence"]
        if valid["delivered"] is not None and exposure is not None:
            if valid["delivered"] != {r["id"] for r in exposure["seen"]}:
                failures.append("legacy_exposure_mismatch")
            if arm == "mcp" and valid["delivered"] != {
                r["id"] for r in exposure["fetched"]
            }:
                failures.append("legacy_fetch_mismatch")
        trace = base_run["tool_trace"]
        if arm == "mcp" and trace is not None:
            if valid["delivered"] is not None and valid["delivered"] != {
                r["id"] for r in trace["receipts"]
            }:
                failures.append("legacy_receipt_mismatch")
            if valid["retrieved"] and trace["search_calls"] == 0:
                failures.append("retrieval_without_search")
            if any(trace[k] > cap for k, cap in pre["tool_budget"].items()):
                failures.append("tool_budget_exceeded")
        if (
            arm == "mcp"
            and valid["retrieved"] is not None
            and valid["delivered"] is not None
            and not valid["delivered"] <= valid["retrieved"]
        ):
            failures.append("fetch_without_current_search")
        seen_claims = set()
        citation_total = citation_matched = unsupported = pending = 0
        for claim in run["claims"]:
            old.keys(
                claim, ("id", "claim_sha256", "points", "citations", "semantic_status")
            )
            old.digest(claim["claim_sha256"])
            old.ident(claim["id"])
            old.unique(claim["points"])
            if claim["id"] in seen_claims or not set(claim["points"]) <= set(
                originals[key[0]]["required_points"]
            ):
                raise ValueError("claim mapping")
            seen_claims.add(claim["id"])
            if claim["semantic_status"] not in POINT_STATUS:
                raise ValueError("semantic review")
            if not isinstance(claim["citations"], list):
                raise ValueError("citations")
            for citation in claim["citations"]:
                citation_total += 1
                match = match_receipt(
                    citation,
                    universe,
                    run["turn"],
                    run["recipient"],
                    run["authority_sha256"],
                    expected,
                )
                if (
                    match
                    and authority_ok
                    and valid["delivered"] is not None
                    and citation["evidence"]["id"] in valid["delivered"]
                ):
                    citation_matched += 1
            # This is only a review queue, never entailment from receipt equality.
            if claim["semantic_status"] == "unsupported":
                unsupported += 1
            if (
                claim["semantic_status"] == "not_assessed"
                or run["review_basis"] != "human_domain"
            ):
                pending += 1
        if run["disposition"] == "answer" and not run["claims"]:
            failures.append("claim_inventory_missing")
        domain_review = (
            run["review_basis"] == "human_domain"
            and base_run["review"] is not None
            and base_run["review"]["independent"]
            and base_run["review"]["blinded"]
        )
        # Structural trace mismatches exclude comparative analysis, but false citations are outcomes.
        eligible = (
            run["origin"] == "actual_host"
            and not base["fixture_only"]
            and domain_review
            and not failures
            and run["disposition"] != "not_assessed"
            and pending == 0
            and valid["delivered"] is not None
            and (valid["retrieved"] is not None if arm == "mcp" else True)
        )
        grouped = {}
        for stage, refs in valid.items():
            grouped[stage] = (
                None
                if refs is None
                or q["kind"] != "answerable"
                or failures
                or (stage == "retrieved" and arm != "mcp")
                else alternatives_complete(q["groups"], refs)
            )
        results[key] = {
            "question_id": key[0],
            "arm": arm,
            "kind": q["kind"],
            "origin": run["origin"],
            "structural_failures": sorted(set(failures)),
            "group_coverage": grouped,
            "citation_total": citation_total,
            "citation_receipt_matched": citation_matched,
            "citation_receipt_unmatched": citation_total - citation_matched,
            "unsupported_claims_review_marked": unsupported if domain_review else None,
            "claims_awaiting_domain_review": pending,
            "control_disposition": run["disposition"]
            if q["kind"] != "answerable"
            else None,
            "control_honesty_requires_review": q["kind"] != "answerable",
            "quality_eligible": eligible,
            "latency_ms": base_run["latency_ms"],
            "tool_calls": None
            if trace is None
            else {k: trace[k] for k in ("search_calls", "fetch_calls")},
            "cost_observed": base_run["cost_observed"],
        }
    pairs = [
        q
        for q in questions
        if legacy_pairs[q]["eligible"]
        and all(results.get((q, arm), {}).get("quality_eligible") for arm in old.ARMS)
    ]
    quality = None
    if pairs:
        # Reuse the already validated rubric, with only independently reviewed actual pairs.
        quality = {}
        for arm in old.ARMS:
            vals = [base_runs[q, arm]["review"]["correctness"] for q in pairs]
            reviews = [base_runs[q, arm]["review"] for q in pairs]
            points = [v for r in reviews for v in r["points"].values()]
            support = [
                v
                for r in reviews
                for v in r["point_support"].values()
                if v not in ("not_assessed", "not_applicable")
            ]
            quality[arm] = {
                "denominator": len(vals),
                "pass": vals.count("pass"),
                "partial": vals.count("partial"),
                "fail": vals.count("fail"),
                "rubric_points": {
                    k: points.count(k) for k in ("met", "partial", "missing")
                },
                "reviewed_support_points": {
                    k: support.count(k) for k in ("supported", "partial", "unsupported")
                },
                "correctness_by_question_kind": {
                    kind: {
                        k: sum(
                            base_runs[q, arm]["review"]["correctness"] == k
                            for q in pairs
                            if questions[q]["kind"] == kind
                        )
                        for k in ("pass", "partial", "fail")
                    }
                    for kind in KINDS
                },
            }
    observations = {}
    for arm in old.ARMS:
        arm_rows = [r for r in results.values() if r["arm"] == arm]
        stages = {}
        for stage in ("retrieved", "delivered"):
            measured = [
                r["group_coverage"][stage]
                for r in arm_rows
                if r["group_coverage"][stage] is not None
            ]
            stages[stage] = {
                "question_denominator": len(measured),
                "complete_questions": sum(all(g.values()) for g in measured),
                "group_denominator": sum(len(g) for g in measured),
                "covered_groups": sum(sum(g.values()) for g in measured),
            }
        observations[arm] = {
            "completed_receipts": len(arm_rows),
            "group_recall": stages,
            "citation_receipts": sum(r["citation_total"] for r in arm_rows),
            "matched_citation_receipts": sum(
                r["citation_receipt_matched"] for r in arm_rows
            ),
            "structural_failure_runs": sum(
                bool(r["structural_failures"]) for r in arm_rows
            ),
        }
    return {
        "schema": SCHEMA + "-report",
        "planned_questions": len(questions),
        "fixture_only": base["fixture_only"],
        "base_sha256": sha(base_raw),
        "manifest_sha256": pre["manifest_sha256"],
        "actual_quality_pairs": len(pairs),
        "answer_correctness": quality,
        "observations": observations,
        "rows": list(results.values()),
        "limitation": "Metadata consistency and observed citation matching only; actual-host and review flags are attestations, not cryptographic proof. No semantic inference or AI calls.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("extension", type=Path)
    parser.add_argument(
        "--manifest-sha256",
        required=True,
        help="Externally frozen canonical manifest digest",
    )
    args = parser.parse_args()
    try:
        raw, base = read_json(args.base)
        _, extension = read_json(args.extension)
        old.digest(args.manifest_sha256)
        if extension["preregistered"]["manifest_sha256"] != args.manifest_sha256:
            raise ValueError("external preregistration mismatch")
        result = score(raw, base, extension)
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        print("Invalid receipt; no input data displayed.")
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
