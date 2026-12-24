"""Create a preregistered, balanced three-arm run order; never run a host."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import re
from pathlib import Path

ARMS = ("no_material", "direct_material", "mcp")
SIZES = {"smoke": 3, "holdout": 12}
SCHEME = "ecargo-three-arm-order-v1"
ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("Duplicate JSON field")
        out[k] = v
    return out


def make_order(raw, pinned_sha, stage):
    if stage not in SIZES or not HASH.fullmatch(pinned_sha) or sha(raw) != pinned_sha:
        raise ValueError("Expected exact frozen question-only input")
    if len(raw) > 100_000:
        raise ValueError("Bounded question manifest required")
    rows = [json.loads(s, object_pairs_hook=unique_pairs) for s in raw.splitlines() if s.strip()]
    if len(rows) != SIZES[stage]:
        raise ValueError("Unexpected stage size")
    qids = set()
    seen_questions = set()
    for row in rows:
        if (
            not isinstance(row, dict) or set(row) != {"id", "question"}
            or not isinstance(row["id"], str) or not ID.fullmatch(row["id"])
            or row["id"] in qids
            or not isinstance(row["question"], str)
            or not 1 <= len(row["question"].strip()) <= 512
            or len(row["question"]) > 512
        ):
            raise ValueError("Invalid question-only manifest")
        qids.add(row["id"])
        normalized = " ".join(row["question"].casefold().split())
        if normalized in seen_questions:
            raise ValueError("Duplicate question wording")
        seen_questions.add(normalized)
    # A content-independent assignment over the already frozen IDs.
    # This is reproducible counterbalancing, not statistical random sampling.
    rows.sort(key=lambda x: sha((SCHEME + "|" + stage + "|" + x["id"]).encode()))
    orders = (
        [(ARMS[i], ARMS[(i+1)%3], ARMS[(i+2)%3]) for i in range(3)]
        if stage == "smoke"
        else list(itertools.permutations(ARMS)) * 2
    )
    result = []
    for block, (row, order) in enumerate(zip(rows, orders, strict=True), 1):
        for position, arm in enumerate(order, 1):
            result.append({
                "study_stage": stage,
                "question_manifest_sha256": pinned_sha,
                "block": block,
                "within_question_order": position,
                "question_id": row["id"],
                "question_sha256": sha(row["question"].encode("utf-8")),
                "arm": arm,
                "status": "not_run",
            })
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=tuple(SIZES), required=True)
    p.add_argument("--questions", type=Path, required=True)
    p.add_argument("--question-file-sha", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    try:
        rows = make_order(args.questions.read_bytes(), args.question_file_sha, args.stage)
        with args.out.open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    except (OSError, ValueError, TypeError, UnicodeError):
        p.exit(1, "Invalid frozen manifest or unavailable output; no host was contacted.\n")
    print(f"Planned {len(rows)//3} matched families and {len(rows)} not-run arm records.")


if __name__ == "__main__":
    main()
