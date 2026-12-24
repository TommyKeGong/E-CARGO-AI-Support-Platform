"""Finalize metadata-only V1 A0/A1 audit and B held draft after blind first review."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from geometry import HERE, PROTOCOL_SHA, protocol, sha
from paragraphs import select_budget
from prepare import summary, write, write_jsonl

SECONDARY_SHA = "0831fafd7285adbbba1169eeebdde89ab8f3ab17bfd07a58b22382828c93fff6"


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def metadata_receipt(path):
    raw = path.read_bytes()
    return {"filename": path.name, "bytes": len(raw), "sha256": sha(raw)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    pins = protocol()
    assert sha((HERE / "secondary-protocol.json").read_bytes()) == SECONDARY_SHA
    a.out.mkdir(exist_ok=True)
    filenames = (
        "a0-metadata.jsonl",
        "a1-metadata.jsonl",
        "a0-640-metadata.jsonl",
        "b-mechanical-candidates.jsonl",
        "b-mechanical-holds.jsonl",
        "geometry-audit.json",
    )
    # Copy only already generated metadata files, never raw or log files.
    for name in filenames:
        data = (a.prepared / name).read_bytes()
        with (a.out / name).open("xb") as f:
            f.write(data)
    audit = json.loads((a.out / "geometry-audit.json").read_text())
    a0 = rows(a.out / "a0-metadata.jsonl")
    a640 = rows(a.out / "a0-640-metadata.jsonl")
    pool = rows(a.out / "b-mechanical-candidates.jsonl")
    held = rows(a.out / "b-mechanical-holds.jsonl")
    review = json.loads((HERE / "b-first-review.json").read_text())
    assert review["release_authority"] is False and review["human_approval"] is False
    decisions = {r["candidate_id"]: r for r in review["decisions"]}
    assert len(decisions) == len(pool) == 10 and set(decisions) == {
        r["candidate_id"] for r in pool
    }
    accepted = []
    manually_held = []
    for row in pool:
        decision = decisions[row["candidate_id"]]
        assert all(
            decision[k] == row[k]
            for k in (
                "source",
                "edition_sha256",
                "physical_page",
                "start",
                "end",
                "text_sha256",
            )
        )
        annotated = {
            **row,
            "first_review_decision": decision["decision"],
            "first_review_reason": decision["reason"],
            "human_approval": False,
            "independent_second_review_required": True,
            "release_authority": False,
        }
        if decision["decision"] == "accepted-draft":
            accepted.append(annotated)
        else:
            assert decision["decision"] == "hold"
            manually_held.append(annotated)
    assert len(accepted) == 2 and len(manually_held) == 8
    write_jsonl(a.out / "b-first-reviewed-draft-pool.jsonl", accepted + manually_held)
    # Stage losses are not "rights lost"; many blocks are mechanically invalid,
    # overlapping or duplicate and never part of an authorized coordinate union.
    losses = {}
    for key in pins["source_pins"]:
        hp = [r for r in held if r["source"] == key]
        mp = [r for r in pool if r["source"] == key]
        ap = [r for r in accepted if r["source"] == key]
        mh = [r for r in manually_held if r["source"] == key]
        layout_ids = {r["layout_block"] for r in hp + mp}
        prefilter = {
            "too-short",
            "not-paragraph-like-layout",
            "low-prose-character-ratio",
            "reference-or-link-token",
            "math-or-symbol",
            "quotation-marker",
            "caption-reference-heading-or-metadata",
            "uncertain-paragraph-boundary",
        }
        geometry = {
            "long-block-ambiguous-sentence-boundary",
            "segment-length-bound",
            "dependent-opening",
            "uncertain-segment-boundary",
            "segment-dual-extraction-mismatch",
            "overlapping-layout-candidate",
        }
        classified = defaultdict(list)
        for r in hp:
            reason = r["reason"]
            stage = (
                "prose-layout-prefilter"
                if reason in prefilter
                else "two-extractor-exact-match"
                if reason == "nonunique-or-inexact-dual-extraction"
                else "segment-geometry"
            )
            assert reason in prefilter | geometry | {
                "nonunique-or-inexact-dual-extraction"
            }
            classified[stage].append(r)

        def loss_detail(records):
            count = Counter(r["reason"] for r in records)
            # Layout block characters can repeat across split holds; report types separately.
            whole = [
                r
                for r in records
                if "relative_start" not in r and "candidate_id" not in r
            ]
            segments = [
                r for r in records if "relative_start" in r or "candidate_id" in r
            ]
            return {
                "held_records": len(records),
                "distinct_layout_blocks": len({r["layout_block"] for r in records}),
                "hold_reasons": dict(sorted(count.items())),
                "whole_block_chars_not_authorized_union": sum(
                    r["layout_block_chars"] for r in whole
                ),
                "segment_chars_not_authorized_union": sum(
                    r.get(
                        "unicode_chars",
                        r.get("relative_end", 0) - r.get("relative_start", 0),
                    )
                    for r in segments
                ),
            }

        losses[key] = {
            "publisher_license_scope": "exact CC BY 4.0 edition identity verified; no release permission claimed",
            "nonempty_layout_blocks": len(layout_ids),
            "mechanical_stage_holds": {
                k: loss_detail(v) for k, v in sorted(classified.items())
            },
            "mechanical_pass_count": len(mp),
            "mechanical_pass_chars": sum(r["unicode_chars"] for r in mp),
            "manual_first_review_accepted_count": len(ap),
            "manual_first_review_accepted_chars": sum(r["unicode_chars"] for r in ap),
            "manual_first_review_hold_count": len(mh),
            "manual_first_review_hold_chars": sum(r["unicode_chars"] for r in mh),
            "manual_hold_reasons": dict(
                sorted(Counter(r["first_review_reason"] for r in mh).items())
            ),
        }
    write(a.out / "b-stage-losses.json", losses)
    budgets = {}
    selection_tables = {}
    for name, base in [("B-primary", a0), ("B640-secondary", a640)]:
        selected_all = []
        budgets[name] = {}
        for key in pins["source_pins"]:
            quota = Counter()
            for row in base:
                if row["source"] == key:
                    quota[row["physical_page"]] += row["unicode_chars"]
            proposed = [r for r in accepted if r["source"] == key]
            chosen, receipt = select_budget(proposed, dict(quota), pins["seed"])
            receipt["deficit_to_lower"] = max(0, receipt["lower"] - receipt["observed"])
            receipt["selection_summary"] = summary(chosen)
            receipt["released"] = False
            budgets[name][key] = receipt
            selected_all.extend(
                {
                    **r,
                    "budget_status": receipt["status"],
                    "arm": name,
                    "release_authority": False,
                }
                for r in chosen
            )
        assert not all(v["budget_matched"] for v in budgets[name].values())
        selection_tables[name] = selected_all
    write_jsonl(a.out / "b-primary-held-draft.jsonl", selection_tables["B-primary"])
    write_jsonl(
        a.out / "b640-secondary-held-draft.jsonl", selection_tables["B640-secondary"]
    )
    write(
        a.out / "b-budget-audit.json",
        {
            "primary_protocol_sha": PROTOCOL_SHA,
            "secondary_protocol_sha": SECONDARY_SHA,
            "status": "HOLD-no-matched-budget-comparison",
            "budgets": budgets,
            "not_a_retrieval_arm": True,
            "no_new_release_or_public_tool": True,
        },
    )
    geometry_gate = {
        "schema": "V1-a0-a1-geometry-gate-v1",
        "protocol_sha": PROTOCOL_SHA,
        "sources": audit["source_metadata"],
        "universal_upper_bound": 692,
        "geometry_identical": True,
        "authoritative_page_union_equal": True,
        "a0": metadata_receipt(a.out / "a0-metadata.jsonl"),
        "a1": metadata_receipt(a.out / "a1-metadata.jsonl"),
        "audit": metadata_receipt(a.out / "geometry-audit.json"),
        "release_authority": False,
        "production_ids": False,
        "comparison_eligible": False,
        "disposition": "Identical geometry; no meaningful boundary-only treatment. No retrieval superiority claim.",
    }
    assert all(
        info["geometry_identical"] and info["strict_union_and_bytes_equal"]
        for info in audit["sources"].values()
    )
    write(a.out / "a0-a1-gate.json", geometry_gate)
    selected_paths = [a.out / name for name in filenames] + [
        HERE / "b-first-review.json",
        a.out / "b-first-reviewed-draft-pool.jsonl",
        a.out / "b-stage-losses.json",
        a.out / "b-primary-held-draft.jsonl",
        a.out / "b640-secondary-held-draft.jsonl",
        a.out / "b-budget-audit.json",
        a.out / "a0-a1-gate.json",
    ]
    manifest = {
        "schema": "V1-metadata-only-handoff-v1",
        "protocol_sha": PROTOCOL_SHA,
        "secondary_protocol_sha": SECONDARY_SHA,
        "files": [metadata_receipt(path) for path in selected_paths],
        "B_review_required": True,
        "B_matched_budget": False,
        "A1_same_geometry": True,
        "no_questions_labels_ranks_or_text": True,
        "release_authority": False,
    }
    write(a.out / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": "A1-identical-B-HOLD",
                "reviewed": len(pool),
                "accepted_draft": len(accepted),
                "held": len(manually_held),
                "manifest_sha": metadata_receipt(a.out / "manifest.json")["sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
