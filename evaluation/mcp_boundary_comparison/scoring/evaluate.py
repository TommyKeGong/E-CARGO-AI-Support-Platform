"""Score verified metadata receipts, without retrieval or source-text access."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from adapters import (
    CanonicalPages,
    approved_bank,
    author_labels,
    canonical_bank,
    independent_labels,
)
from bounds import CoordinateMetric, score

PINS = {
    "questions": "ebffb680e1ecd663bea3d6de440c8107047429280961f02a8d394fdab7ac7148",
    "origins": "d20632ba85eee8183085ffb50e1fa11ce8bd0cb866605751e8144de456576d3f",
    "author": "3976d7cda8cf675cde8097d9a91b73ba329138dc2783e8b31a1f3b657501691e",
    "independent": "2c5ca097eca454f7d4a60d09b27023fa5f93397dc3f6617e370f86ac445d5595",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_rows(path):
    return [json.loads(line) for line in Path(path).read_bytes().splitlines()]


def json_data(path):
    return json.loads(Path(path).read_bytes())


def pin(path, digest):
    raw = Path(path).read_bytes()
    if sha(raw) != digest:
        raise ValueError(f"Input receipt SHA mismatch: {Path(path).name}")
    return raw


def checked_id_map(rows, aliases):
    # A versioned canonical public ID must map to exactly one approved alias,
    # and aliases may not be missing. This is supplied by the independent
    # ingest/SDK execution receipt; it is never inferred from a search result.
    mapped = {}
    for row in rows:
        public, alias = row["public_id"], row["approved_id"]
        if not public or public in mapped or alias not in aliases:
            raise ValueError("Public identifier mapping is invalid")
        mapped[public] = alias
    if len(mapped) != len(aliases) or set(mapped.values()) != set(aliases):
        raise ValueError("Public ID manifest is not bijective")
    return mapped


def score_rows(
    reviewers,
    question_hashes,
    banks,
    id_maps,
    rows,
    expected_arms_methods,
    *,
    k=5,
    max_count=3,
    max_chars=2400,
    max_nodes=200_000,
    success_status="ok",
):
    # The expected Cartesian product is an input plan frozen before scoring.
    # Fail closed if runs are absent, repeated or outside the scope.
    pairs = set(expected_arms_methods)
    if not pairs or {a for a, _ in pairs} != set(banks):
        raise ValueError("Experiment bank/plan mismatch")
    expected = {(arm, method, q) for arm, method in pairs for q in question_hashes}
    observed = {(r["arm"], r["method"], r["id"]) for r in rows}
    if len(rows) != len(observed) or expected != observed:
        raise ValueError("Incomplete or unexpected arm/method/question receipts")
    output = []
    metrics = {}
    for reviewer, questions in reviewers.items():
        if {q.id for q in questions} != set(question_hashes):
            raise ValueError("Reviewer question ID mismatch")
        by_id = {q.id: q for q in questions}
        if len(by_id) != len(questions):
            raise ValueError("Duplicate reviewer question")
        for row in sorted(rows, key=lambda r: (r["arm"], r["method"], r["id"])):
            arm, method, id = row["arm"], row["method"], row["id"]
            if row["query_sha256"] != question_hashes[id]:
                raise ValueError("Query wording does not match frozen receipt")
            if any(
                key in row for key in ("text", "body", "excerpt", "content", "answer")
            ):
                raise ValueError("Expected only metadata receipts")
            call_counts = {
                key: row[key]
                for key in (
                    "public_fetch_calls",
                    "public_search_calls",
                )
            }
            if any(type(v) is not int or v < 0 for v in call_counts.values()):
                raise ValueError("Invalid tool call count")
            timings = {key: row[key] for key in ("public_search_ms", "public_fetch_ms")}
            if any(
                type(v) not in (int, float) or not 0 <= v < float("inf")
                for v in timings.values()
            ):
                raise ValueError("Invalid measured timing")
            base = {
                "reviewer": reviewer,
                "arm": arm,
                "method": method,
                "question": id,
                "answerable": by_id[id].answerable,
                "execution_status": row["status"],
                **call_counts,
                **timings,
            }
            if row["status"] != success_status:
                # Operational failures are explicitly separate from completed
                # no-hit receipts. Do not manufacture a retrieval-failure score.
                output.append(dict(base, result=None))
                continue
            public_ranks = row["public_top5_excerpt_ids"]
            public_packs = row["public_packed_excerpt_ids"]
            if type(public_ranks) is not list or type(public_packs) is not list:
                raise ValueError("Ranked and packed IDs must be ordered lists")
            mapping = id_maps[arm]
            try:
                ranked = [mapping[i] for i in public_ranks]
                packed = [mapping[i] for i in public_packs]
            except KeyError as e:
                raise ValueError(
                    "Receipt contains unapproved public excerpt identity"
                ) from e
            key = reviewer, arm, id
            if key not in metrics:
                metrics[key] = CoordinateMetric(by_id[id], banks[arm])
            result = score(
                metrics[key],
                ranked,
                packed,
                k=k,
                max_count=max_count,
                max_chars=max_chars,
                max_nodes=max_nodes,
            )
            if result["delivered_chars"] != row["public_packed_chars"]:
                raise ValueError("Runtime/metadata character accounting mismatch")
            output.append(dict(base, result=result))
    return output


def aggregates(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["reviewer"], row["arm"], row["method"])].append(row)
    result = []
    for (reviewer, arm, method), records in grouped.items():
        answers = [r for r in records if r["answerable"]]
        controls = [r for r in records if not r["answerable"]]
        answered = [r["result"] for r in answers if r["result"] is not None]
        cc = [r["result"] for r in controls if r["result"] is not None]
        row = {
            "reviewer": reviewer,
            "arm": arm,
            "method": method,
            "n_positive_planned": len(answers),
            "n_positive_scored": len(answered),
            "n_positive_execution_failed": len(answers) - len(answered),
            "n_controls_planned": len(controls),
            "n_controls_scored": len(cc),
            "controls_nonempty_delivery": sum(bool(r["delivered_ids"]) for r in cc),
            "total_public_search_calls": sum(r["public_search_calls"] for r in records),
            "total_public_fetch_calls": sum(r["public_fetch_calls"] for r in records),
            "total_public_search_ms": sum(r["public_search_ms"] for r in records),
            "total_public_fetch_ms": sum(r["public_fetch_ms"] for r in records),
            "total_delivered_chars_scored": sum(
                r["result"]["delivered_chars"]
                for r in records
                if r["result"] is not None
            ),
            "rank_order_disagreements_scored": sum(
                not r["result"]["rank_order_agrees"]
                for r in records
                if r["result"] is not None
            ),
        }
        for context in ("pool", "ranked", "delivered", "rank_order_coverage"):
            row[f"{context}_complete_questions"] = sum(
                r[context]["complete_question"] for r in answered
            )
            row[f"{context}_complete_groups"] = sum(
                r[context]["complete_groups"] for r in answered
            )
            row[f"{context}_mean_unique_char_fraction"] = (
                sum(r[context]["unique_char_coverage"] for r in answered)
                / len(answered)
                if answered
                else None
            )
            row[f"{context}_mean_group_char_fraction"] = (
                sum(r[context]["mean_best_alternative_char_coverage"] for r in answered)
                / len(answered)
                if answered
                else None
            )
        for context in ("pool_budget_feasibility", "ranked_budget_feasibility"):
            for status in ("YES", "NO", "INDETERMINATE"):
                row[f"{context}_{status.lower()}"] = sum(
                    r[context]["status"] == status for r in answered
                )
        result.append(row)
    return sorted(result, key=lambda r: (r["reviewer"], r["arm"], r["method"]))


def flatten(row):
    base = {k: v for k, v in row.items() if k != "result"}
    r = row["result"]
    if r is None:
        return base
    for c in ("pool", "ranked", "delivered", "rank_order_coverage"):
        for field in (
            "complete_question",
            "complete_groups",
            "unique_char_coverage",
            "mean_best_alternative_char_coverage",
        ):
            base[f"{c}_{field}"] = r[c][field]
    for c in ("pool_budget_feasibility", "ranked_budget_feasibility"):
        base[f"{c}_status"] = r[c]["status"]
    base["ranked_ids"] = ";".join(r["ranked_ids"])
    base["delivered_ids"] = ";".join(r["delivered_ids"])
    base["delivered_chars"] = r["delivered_chars"]
    base["rank_order_agrees"] = r["rank_order_agrees"]
    return base


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="") as file:
        w = csv.DictWriter(file, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    for name in (
        "questions",
        "origins",
        "author",
        "independent",
        "pages",
        "manifest",
        "rows",
        "output",
    ):
        ap.add_argument(f"--{name}", type=Path, required=True)
    ap.add_argument("--manifest-sha256", required=True)
    args = ap.parse_args()
    # Explicit input receipt: independently approved exact bank geometry and
    # execution must already be verified upstream. No file discovery/globs.
    manifest = json.loads(pin(args.manifest, args.manifest_sha256))
    for key, digest in PINS.items():
        pin(getattr(args, key), digest)
    questions = json_rows(args.questions)
    query_hashes = {q["id"]: sha(q["question"].encode("utf-8")) for q in questions}
    if len(query_hashes) != len(questions):
        raise ValueError("Duplicate question IDs")
    pages = CanonicalPages(json.loads(pin(args.pages, manifest["pages_sha256"])))
    reviewers = {
        "author": author_labels(json_data(args.author), json_data(args.origins), pages),
        "independent": independent_labels(json_data(args.independent), pages),
    }
    banks = {}
    maps = {}
    for entry in manifest["banks"]:
        arm = entry["arm"]
        if arm in banks:
            raise ValueError("Duplicate experiment arm")
        metadata = args.manifest.parent / entry["bank"]
        raw = pin(metadata, entry["bank_sha256"])
        rows = [json.loads(l) for l in raw.splitlines()]
        adapter = {"approved-v1": approved_bank, "canonical-v1": canonical_bank}[
            entry["schema"]
        ]
        banks[arm] = adapter(rows, pages)
        id_map = json.loads(
            pin(args.manifest.parent / entry["id_map"], entry["id_map_sha256"])
        )
        maps[arm] = checked_id_map(id_map, {s.id for s in banks[arm]})
    receipt_raw = pin(args.rows, manifest["rows_sha256"])
    rows = [json.loads(l) for l in receipt_raw.splitlines()]
    scored = score_rows(
        reviewers,
        query_hashes,
        banks,
        maps,
        rows,
        [(a["arm"], a["method"]) for a in manifest["plan"]],
        **manifest["protocol"],
    )
    summary = aggregates(scored)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "scored.json").write_text(
        json.dumps(
            {
                "metric": "strict source-coordinate coverage; not semantic answer correctness",
                "manifest_sha256": args.manifest_sha256,
                "label_pins": PINS,
                "rows": scored,
                "summary": summary,
            },
            indent=2,
        )
        + "\n"
    )
    write_csv(args.output / "summary.csv", summary)
    write_csv(args.output / "per-query.csv", [flatten(r) for r in scored])


if __name__ == "__main__":
    main()
