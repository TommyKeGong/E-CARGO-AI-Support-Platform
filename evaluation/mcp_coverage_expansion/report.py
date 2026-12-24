"""Generate compact, text-free CE1 score tables from the exact observed receipt."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCORE_SHA = "bb4e8574e7225ae262828ef495cf37fd424ad481375f01ce29a0800c84a6768f"
WIRE_SHA = "b30d76ca44bde0d8f4ae80821c9164bbf1e09841da3e3ccb925bba187dc00f9d"
BANK_SHA = "1467da3065ce76854cc5e5b526a3db7d67d21633a1013dd25f32cd3e0075009f"
SCHEMES = ("strict_geometry", "semantic_reader_A", "semantic_reader_B", "semantic_both")


def load(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Frozen scored metadata mismatch")
    return json.loads(raw)


def save(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    score = load(HERE/"observed.json", SCORE_SHA)
    bank = load(HERE/"bank-metadata.json", BANK_SHA)["rows"]
    wire = load(HERE/"wire/ab.json", WIRE_SHA)["arms"]
    metadata = {r["evidence_id"]:r for r in bank}
    by = {arm:{r["id"]:r for r in wire[arm]["rows"]} for arm in ("A","B")}
    summary=[]
    detail=[]
    controls=[]
    for scheme in SCHEMES:
        data=score["results"][scheme]
        for arm in ("A","B"):
            for stratum in ("all","target_papers","other_papers"):
                r=data["summary"][arm][stratum]
                summary.append({"scheme":scheme,"arm":arm,
                    "eligible_passages":384 if arm=="A" else 442,
                    "stratum":stratum,"questions":r["questions"],
                    "required_groups":r["required_groups"],
                    "pool_groups":r["group_support"]["pool"],
                    "top5_groups":r["group_support"]["top5"],
                    "pack_groups":r["group_support"]["pack"],
                    "pool_complete":r["complete_questions"]["pool"],
                    "hindsight_top5_complete":r["hindsight_complete_top5"],
                    "hindsight_pack_complete":r["hindsight_complete_pack"],
                    "actual_top5_complete":r["complete_questions"]["top5"],
                    "actual_pack_complete":r["complete_questions"]["pack"],
                    "pool_missing_groups":r["group_waterfall"][0],
                    "top5_stage_missing_groups":r["group_waterfall"][1],
                    "pack_missing_groups":r["group_waterfall"][2],
                    "served_groups":r["group_waterfall"][3]})
        answers={(r["arm"],r["id"]):r for r in data["detail"]}
        for question in sorted({r["id"] for r in data["detail"]}):
            a,b=(answers[arm,question] for arm in ("A","B"))
            x,y=(by[arm][question] for arm in ("A","B"))
            detail.append({"scheme":scheme,"id":question,"stratum":a["stratum"],
                 "required_groups":a["required_groups"],
                 "A_pool_groups":a["groups"]["pool"],"B_pool_groups":b["groups"]["pool"],
                 "A_top5_groups":a["groups"]["top5"],"B_top5_groups":b["groups"]["top5"],
                 "A_pack_groups":a["groups"]["pack"],"B_pack_groups":b["groups"]["pack"],
                 "A_pool_complete":int(a["complete"]["pool"]),"B_pool_complete":int(b["complete"]["pool"]),
                 "A_top5_complete":int(a["complete"]["top5"]),"B_top5_complete":int(b["complete"]["top5"]),
                 "A_pack_complete":int(a["complete"]["pack"]),"B_pack_complete":int(b["complete"]["pack"]),
                 "B_new_in_top5":sum(not metadata[i]["in_A"] for i in y["top5"]),
                 "B_new_in_pack":sum(not metadata[i]["in_A"] for i in y["packed"]),
                 "top5_order_changed":int(x["top5"]!=y["top5"]),
                 "A_pack_chars":x["packed_chars"],"B_pack_chars":y["packed_chars"]})
        for r in data["controls"]:
            controls.append({"scheme":scheme,"id":r["id"],"arm":r["arm"],
                "retrieved":r["results"],"packed":r["packed"],
                "pool_direct":int(r["direct_support"]["pool"]),
                "top5_direct":int(r["direct_support"]["top5"]),
                "pack_direct":int(r["direct_support"]["pack"]),
                "pool_scope":int(r["scope_support"]["pool"]),
                "top5_scope":int(r["scope_support"]["top5"]),
                "pack_scope":int(r["scope_support"]["pack"])})
    args.output.mkdir(exist_ok=True)
    save(args.output/"summary.csv",summary)
    save(args.output/"paired-questions.csv",detail)
    save(args.output/"controls.csv",controls)
    print("Wrote",len(summary),len(detail),len(controls),"metadata rows")


if __name__ == "__main__":
    main()
