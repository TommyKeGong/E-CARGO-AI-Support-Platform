"""Produce A0/A1 geometry and question-blind B mechanical candidates; no passage text files."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from geometry import (
    PROTOCOL_SHA,
    canonical,
    merge_a1,
    page_audit,
    page_counts,
    protocol,
    read_sources,
    span_key,
)
from paragraphs import candidate_pool


def write(path, obj):
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def write_jsonl(path, rows):
    with path.open("xb") as f:
        for row in rows:
            f.write(canonical(row) + b"\n")


def summary(rows):
    lengths = [r["unicode_chars"] for r in rows]
    large = [r for r in rows if r["unicode_chars"] > 640]
    return {
        "count": len(rows),
        "unicode_chars": sum(lengths),
        "utf8_bytes": sum(r["utf8_bytes"] for r in rows),
        "min": min(lengths) if lengths else None,
        "median": median(lengths) if lengths else None,
        "max": max(lengths) if lengths else None,
        "pages": len(page_counts(rows)),
        "page_characters": page_counts(rows),
        "length_bins": {
            f"{a}-{b}": sum(a <= v <= b for v in lengths)
            for a, b in [
                (1, 100),
                (101, 200),
                (201, 300),
                (301, 400),
                (401, 500),
                (501, 640),
                (641, 692),
            ]
        },
        "over640_count": len(large),
        "over640_unicode_chars": sum(r["unicode_chars"] for r in large),
        "over640_utf8_bytes": sum(r["utf8_bytes"] for r in large),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    pins = protocol()
    sources = read_sources()
    all_a0 = []
    all_a1 = []
    all_a640 = []
    candidates = []
    held = []
    audit = {
        "protocol_sha256": PROTOCOL_SHA,
        "universal_upper_bound": 692,
        "b_construction_cap": 640,
        "source_metadata": {},
        "sources": {},
        "no_text_output": True,
        "no_question_or_label_access": True,
    }
    for key, src in sorted(sources.items()):
        a0 = sorted(src["a0"], key=span_key)
        a1 = merge_a1(a0, src["pages"], cap=692)
        a640 = [r for r in a0 if r["unicode_chars"] <= 640]
        audit["source_metadata"][key] = src["source_metadata"]
        components = [c for row in a1 for c in row["components"]]
        large_components = [c for c in components if c["unicode_chars"] > 640]
        geometry_equal = len(a0) == len(a1) and all(
            span_key(x) == span_key(y) for x, y in zip(a0, a1, strict=True)
        )
        audit["sources"][key] = {
            "A0": summary(a0),
            "A1": summary(a1),
            "A0_640_secondary": summary(a640),
            "A1_original_components_over640": {
                "count": len(large_components),
                "unicode_chars": sum(c["unicode_chars"] for c in large_components),
                "utf8_bytes": sum(c["utf8_bytes"] for c in large_components),
            },
            "strict_union_and_bytes_equal": True,
            "geometry_identical": geometry_equal,
            "merge_count": len(a0) - len(a1),
            "page_run_audit": page_audit(a0, a1, src["pages"]),
        }
        all_a0.extend(a0)
        all_a1.extend(a1)
        all_a640.extend(a640)
        ready, blocked = candidate_pool(
            key, src, pins["source_pins"][key], pins["seed"]
        )
        candidates.extend(ready)
        held.extend(blocked)
        audit["sources"][key]["B_mechanical_candidates"] = {
            "count": len(ready),
            "unicode_chars": sum(x["unicode_chars"] for x in ready),
            "held_blocks_or_segments": len(blocked),
            "hold_reasons": dict(sorted(Counter(r["reason"] for r in blocked).items())),
        }
    a.out.mkdir(exist_ok=True)
    write_jsonl(a.out / "a0-metadata.jsonl", all_a0)
    write_jsonl(a.out / "a1-metadata.jsonl", all_a1)
    write_jsonl(a.out / "a0-640-metadata.jsonl", all_a640)
    write_jsonl(a.out / "b-mechanical-candidates.jsonl", candidates)
    write_jsonl(a.out / "b-mechanical-holds.jsonl", held)
    write(a.out / "geometry-audit.json", audit)
    print(
        json.dumps(
            {
                key: {
                    "a0": info["A0"]["count"],
                    "a1": info["A1"]["count"],
                    "a1_geometry_identical": info["geometry_identical"],
                    "B_candidates": info["B_mechanical_candidates"]["count"],
                    "B_candidate_chars": info["B_mechanical_candidates"][
                        "unicode_chars"
                    ],
                }
                for key, info in audit["sources"].items()
            }
        )
    )


if __name__ == "__main__":
    main()
