"""Post-seal T3 scoring using V1 independently frozen coordinate geometry.

Never invoked by the blind runner. No text, expected answers, or rankings are
provided back to candidate selection.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

from compare_live import checked, stable

ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "evaluation/mcp_boundary_comparison"
PINS = {
    "questions/source-qrels-candidate.json": "3976d7cda8cf675cde8097d9a91b73ba329138dc2783e8b31a1f3b657501691e",
    "questions/origins.json": "d20632ba85eee8183085ffb50e1fa11ce8bd0cb866605751e8144de456576d3f",
    "independent/source-qrels.json": "2c5ca097eca454f7d4a60d09b27023fa5f93397dc3f6617e370f86ac445d5595",
    "scoring/bounds.py": "11db54ef02870616448ad33cf4af6064e38b08f58540d3b64883d8aed10f4ee6",
    "scoring/adapters.py": "2f05eab25c55aaa860da9f6e281b9f1714e37af7cd362e9123034be95aed44ab",
}
BANK_SHA = "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"


def pinned(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Frozen input mismatch")
    return raw


def load_geometry(page_file, page_sha):
    for name, pin in PINS.items():
        path = (
            Path(__file__).parent / "frozen_v1_bounded" / Path(name).name
            if name.startswith("scoring/")
            else V1 / name
        )
        pinned(path, pin)
    sys.path.insert(0, str(Path(__file__).parent / "frozen_v1_bounded"))
    from adapters import (
        CanonicalPages,
        author_labels,
        canonical_bank,
        independent_labels,
    )

    page_raw = json.loads(pinned(page_file, page_sha))
    pages = CanonicalPages(
        page_raw if isinstance(page_raw, list) else page_raw["pages"]
    )
    raw_bank = json.loads(
        pinned(
            ROOT / "evaluation/mcp_external_source_pairs/bank-verified.json", BANK_SHA
        )
    )
    if (
        raw_bank["external_transfer_authorization"]
        or raw_bank["human_review_or_production_claim"]
    ):
        raise ValueError("Bank is not evaluation-only")
    bank = canonical_bank(
        [
            {
                "id": r["evidence_id"],
                "paper": r["paper"],
                "edition": r["edition"],
                "physical_pdf_page": r["physical_page"],
                "start_char": r["start_char"],
                "end_char": r["end_char"],
                "span_sha256": r["excerpt_sha256"],
                "normalized_page_sha256": r["normalized_page_sha256"],
                "char_cost": r["unicode_chars"],
            }
            for r in raw_bank["bank"]
        ],
        pages,
    )
    if len(bank) != 384:
        raise ValueError("Wrong bank")
    refs = {
        "author": author_labels(
            json.loads(
                pinned(
                    V1 / "questions/source-qrels-candidate.json",
                    PINS["questions/source-qrels-candidate.json"],
                )
            ),
            json.loads(
                pinned(V1 / "questions/origins.json", PINS["questions/origins.json"])
            ),
            pages,
        ),
        "independent": independent_labels(
            json.loads(
                pinned(
                    V1 / "independent/source-qrels.json",
                    PINS["independent/source-qrels.json"],
                )
            ),
            pages,
        ),
    }
    return bank, refs


def score_cells(data, bank, reviewers):
    from bounds import CoordinateMetric, score

    named = {s.id: s for s in bank}
    rows = []
    for reviewer, questions in reviewers.items():
        labels = {q.id: q for q in questions}
        if len(labels) != 10 or {q.id for q in questions} != {
            r["id"] for r in data["rows"]
        }:
            raise ValueError("Label/receipt IDs differ")
        metrics = {qid: CoordinateMetric(q, bank) for qid, q in labels.items()}
        for entry in data["rows"]:
            m = metrics[entry["id"]]
            original = score(m, entry["public_top5_ids"], entry["public_packed_ids"])
            reranked = score(m, entry["cross_top5_ids"], entry["cross_packed_ids"])
            if not original["rank_order_agrees"] or not reranked["rank_order_agrees"]:
                raise ValueError("Recorded and reconstructed pack differ")
            if (
                original["delivered_chars"] != entry["public_packed_chars"]
                or reranked["delivered_chars"] != entry["cross_packed_chars"]
            ):
                raise ValueError("Character budget differs")
            candidates = entry["depth_ids"]["20"]
            sources = {
                s.paper
                for group in m.q.groups
                for alt in group.alternatives
                for s in alt
            }

            def location(ids, sources=sources):
                return bool(sources) and sources <= {named[id].paper for id in ids}

            rows.append(
                {
                    "reviewer": reviewer,
                    "id": entry["id"],
                    "method": entry["method"],
                    "answerable": m.q.answerable,
                    "original": original,
                    "reranked": reranked,
                    "same_pool20": m.coverage(m.mask_for_ids(candidates)),
                    "same_pool20_budget": m.feasible(candidates),
                    "source_location": {
                        "original_top5": location(entry["public_top5_ids"]),
                        "reranked_top5": location(entry["cross_top5_ids"]),
                        "original_pack": location(entry["public_packed_ids"]),
                        "reranked_pack": location(entry["cross_packed_ids"]),
                        "pool20": location(candidates),
                    },
                }
            )
    return rows


def summarize(rows):
    result = {}
    for reviewer in ("author", "independent"):
        result[reviewer] = {}
        for mode in ("bm25", "hybrid"):
            subset = [
                r for r in rows if r["reviewer"] == reviewer and r["method"] == mode
            ]
            positives = [r for r in subset if r["answerable"]]
            controls = [r for r in subset if not r["answerable"]]
            group_count = sum(len(r["original"]["pool"]["groups"]) for r in positives)
            summary = {
                "positive_questions": len(positives),
                "required_groups": group_count,
                "controls": len(controls),
                "pool_complete": sum(
                    r["original"]["pool"]["complete_question"] for r in positives
                ),
                "pool_budget_yes": sum(
                    r["original"]["pool_budget_feasibility"]["status"] == "YES"
                    for r in positives
                ),
                "pool20_complete": sum(
                    r["same_pool20"]["complete_question"] for r in positives
                ),
                "pool20_budget_yes": sum(
                    r["same_pool20_budget"]["status"] == "YES" for r in positives
                ),
                "pool20_budget_indeterminate": sum(
                    r["same_pool20_budget"]["status"] == "INDETERMINATE"
                    for r in positives
                ),
                "source_location": {
                    k: sum(r["source_location"][k] for r in positives)
                    for k in positives[0]["source_location"]
                },
                "gained_pack_complete": [
                    r["id"]
                    for r in positives
                    if r["reranked"]["delivered"]["complete_question"]
                    and not r["original"]["delivered"]["complete_question"]
                ],
                "lost_pack_complete": [
                    r["id"]
                    for r in positives
                    if r["original"]["delivered"]["complete_question"]
                    and not r["reranked"]["delivered"]["complete_question"]
                ],
            }
            for arm in ("original", "reranked"):
                summary[arm] = {
                    part: {
                        "complete_questions": sum(
                            r[arm][part]["complete_question"] for r in positives
                        ),
                        "complete_groups": sum(
                            r[arm][part]["complete_groups"] for r in positives
                        ),
                        "mean_best_alternative_char_coverage": mean(
                            r[arm][part]["mean_best_alternative_char_coverage"]
                            for r in positives
                        ),
                    }
                    for part in ("ranked", "delivered")
                }
                summary[arm]["nonempty_controls"] = sum(
                    bool(r[arm]["ranked_ids"]) for r in controls
                )
            result[reviewer][mode] = summary
    return result


def main():
    first, first_sha, replay, replay_sha, pages, pages_sha, out = sys.argv[1:]
    a = checked(Path(first), first_sha)
    b = checked(Path(replay), replay_sha)
    if stable(a) != stable(b):
        raise ValueError("Non-timing replay differs")
    bank, refs = load_geometry(Path(pages), pages_sha)
    rows = score_cells(a, bank, refs)
    result = {
        "raw_sha": [first_sha, replay_sha],
        "page_receipt_sha": pages_sha,
        "blinded_rank_replay": True,
        "summary": summarize(rows),
        "rows": rows,
    }
    Path(out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
