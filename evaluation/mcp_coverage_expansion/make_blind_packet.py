"""Create a private mixed evidence packet; public output is metadata only."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from bank_extension import HERE, alias_map, build_banks, bytes_pin, ids_sha, metadata_rows, sha

QUERY_SHA = "f1ba6a26a7e2ecd8a06d3644d3a2f5859de2aea83e54661e61cacc1e57d89d2f"
AUTHOR_SHA = "7e7849aa1ecac17e038a172a14745114acb405a79d29817ac4bf80df4ebb21ba"


def dump(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=True, indent=2)
        out.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--metadata", type=Path, required=True)
    args = p.parse_args()
    old, union = build_banks()
    aliases = alias_map(union)
    query = {
        r["id"]: r["question"] for r in map(
            json.loads, bytes_pin(HERE / "queries.jsonl", QUERY_SHA).splitlines()
        )
    }
    labels = json.loads(bytes_pin(HERE / "author-labels.json", AUTHOR_SHA))["labels"]
    assert len(query) == len(labels) == 12 and set(query) == {x["id"] for x in labels}
    task = [
        {"id": r["id"], "question": query[r["id"]],
         "groups": [
             {"id": f"G{i+1}", "claim": g["claim"]}
             for i, g in enumerate(r["required_claim_groups"])
         ]}
        for r in labels
    ]
    # Reviewer sees only mixed aliases, title, page, exact authorized text
    # and a claim-only task. No source-arm indicators, coordinate map, original
    # labels or rankings. Do not transfer this packet outside local reviewers.
    os.mkdir(args.private, 0o700)
    packet = args.private / "mixed-bank-private.jsonl"
    fd = os.open(packet, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
        for key, item in sorted(union.items(), key=lambda kv: aliases[kv[0]]):
            out.write(json.dumps(
                {"alias": aliases[key], "title": item.evidence.title,
                 "physical_page": item.evidence.page, "text": item.evidence.text},
                ensure_ascii=False, sort_keys=True,
            ) + "\n")
    task_file = args.private / "question-claims.json"
    dump(task_file, task)
    task_file.chmod(0o600)
    manifest = {
        "schema": "ce1-mixed-bank-map-v1",
        "baseline_ids_sha256": ids_sha(old),
        "union_ids_sha256": ids_sha(union),
        "baseline_count": len(old), "union_count": len(union),
        "private_packet_sha256": sha(packet.read_bytes()),
        "reviewer_task_sha256": sha(task_file.read_bytes()),
        "reviewer_order": "deterministic opaque aliases, no arm information",
        "rows": metadata_rows(old, union),
    }
    dump(args.metadata, manifest)
    print("Prepared", len(union), "masked local passages; no passage text printed.")


if __name__ == "__main__":
    main()
