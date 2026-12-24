"""Rank-blind V1 no-run decision. Never imports the retrieval service or reads labels."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPORA = HERE.parent / "corpora"
PROTOCOL_SHA = "428026a3767328871602ad48e01883d16ce36107ec912d6dc32a781a628ffc77"
MAIN_SHA = "3156228fa809b838e8703c07848078aa6e78534219a12c0a39b7b35b68fc14fb"
FILES = ("a0-metadata.jsonl", "a1-metadata.jsonl", "b-mechanical-candidates.jsonl")
BASE = {
    "source",
    "doi",
    "edition_sha256",
    "physical_page",
    "start",
    "end",
    "unicode_chars",
    "utf8_bytes",
    "text_sha256",
    "release_authority",
    "production_id",
}
FIELDS = {
    "A0": BASE | {"original_metadata_id", "license_url"},
    "A1": BASE | {"geometry_id", "license_url", "components"},
    "B": BASE
    | {
        "candidate_id",
        "layout_block",
        "layout_block_sha256",
        "layout_line_count",
        "raw_start",
        "raw_end",
        "primary_normalized_page_sha256",
        "raw_normalized_page_sha256",
    },
}
SHA = re.compile(r"[0-9a-f]{64}\Z")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_exact(directory, name, expected):
    check(SHA.fullmatch(expected) is not None, "Exact SHA-256 required")
    path = directory / name
    check(
        path.resolve(strict=True) == directory / name, "No symlink or alternate paths"
    )
    raw = path.read_bytes()
    check(len(raw) <= 1_000_000 and digest(raw) == expected, "Frozen input mismatch")
    return raw


def pairs(seq):
    result = {}
    for k, v in seq:
        check(k not in result, "Duplicate field")
        result[k] = v
    return result


def read_rows(directory, name, expected):
    return [
        json.loads(line, object_pairs_hook=pairs)
        for line in read_exact(directory, name, expected).splitlines()
        if line
    ]


def key(r):
    return tuple(
        r[k]
        for k in (
            "source",
            "edition_sha256",
            "physical_page",
            "start",
            "end",
            "unicode_chars",
            "utf8_bytes",
            "text_sha256",
        )
    )


def validate(arm, rows, pins):
    groups = defaultdict(list)
    ids = set()
    for r in rows:
        check(type(r) is dict and set(r) == FIELDS[arm], "Unrecognized metadata schema")
        check(r["source"] in pins, "Unknown source")
        pin = pins[r["source"]]
        for k in ("physical_page", "start", "end", "unicode_chars", "utf8_bytes"):
            check(type(r[k]) is int, "Integer coordinates required")
        n = r["unicode_chars"]
        cap = 640 if arm == "B" else 692
        check(
            r["edition_sha256"] == pin["pdf_sha256"]
            and r["doi"].casefold() == pin["doi"].casefold()
            and 1 <= r["physical_page"] <= pin["physical_pages"]
            and 0 <= r["start"] < r["end"]
            and r["end"] - r["start"] == n
            and 1 <= n <= cap
            and n <= r["utf8_bytes"] <= 4 * n
            and SHA.fullmatch(r["text_sha256"]) is not None
            and r["release_authority"] is False
            and r["production_id"] is False,
            "Invalid exact metadata",
        )
        ident = r[
            {"A0": "original_metadata_id", "A1": "geometry_id", "B": "candidate_id"}[
                arm
            ]
        ]
        check(
            type(ident) is str and ident not in ids and bool(ident),
            "Duplicate or empty ID",
        )
        ids.add(ident)
        if arm != "B":
            check(
                r["license_url"] == "https://creativecommons.org/licenses/by/4.0/",
                "Unapproved license",
            )
        groups[r["source"]].append(r)
    for rs in groups.values():
        last_page, last_end = -1, -1
        for r in sorted(rs, key=key):
            page, start, end = r["physical_page"], r["start"], r["end"]
            check(page != last_page or start >= last_end, "Overlapping intervals")
            last_page, last_end = page, end
    return groups


def assess(a0, a1, b, pins):
    groups = {
        a: validate(a, rows, pins) for a, rows in (("A0", a0), ("A1", a1), ("B", b))
    }
    details = {}
    for src, pin in pins.items():
        old = sorted(groups["A0"][src], key=key)
        new = sorted(groups["A1"][src], key=key)
        draft = groups["B"][src]
        check(
            len(old) == pin["a0_count"]
            and sum(r["unicode_chars"] for r in old) == pin["a0_characters"]
            and max(r["unicode_chars"] for r in old) == pin["a0_max"],
            "A0 exact counts disagree",
        )
        identical = [key(r) for r in old] == [key(r) for r in new]
        if identical:
            for a, z in zip(old, new, strict=True):
                component = {
                    k: a[k]
                    for k in (
                        "original_metadata_id",
                        "physical_page",
                        "start",
                        "end",
                        "text_sha256",
                        "unicode_chars",
                        "utf8_bytes",
                    )
                }
                check(z["components"] == [component], "Identity component mismatch")
        count_chars = sum(r["unicode_chars"] for r in draft)
        lower = math.ceil(pin["a0_characters"] * 98 / 100)
        details[src] = {
            "A0_target_count": len(old),
            "A1_target_count": len(new),
            "A1_geometry_and_text_hash_identical": identical,
            "B_mechanical_count": len(draft),
            "B_mechanical_char_upper_bound": count_chars,
            "B_minimum_characters": lower,
            "B_budget_impossible": count_chars < lower,
        }
    identity = all(r["A1_geometry_and_text_hash_identical"] for r in details.values())
    budget_impossible = any(r["B_budget_impossible"] for r in details.values())
    return {
        "decision": "NO_REAL_MATRIX",
        "A0": "no standalone V1 ranking",
        "A1": "identical; no duplicate ranking" if identity else "requires new review",
        "B": "HOLD: mechanical upper bound below minimum"
        if budget_impossible
        else "HOLD: independent passage approval and parent authorization required",
        "source_diagnostics": details,
        "real_search_calls": 0,
        "real_fetch_calls": 0,
        "real_generation_calls": 0,
        "qrels_access": False,
        "ranking_access": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory",
        required=True,
        type=Path,
        help="Rank-blind corpus agent's local metadata-only directory",
    )
    for name in ("a0-sha", "a1-sha", "b-sha"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve(strict=True)
    # Only exact files, only under the same isolated checkout or its sibling local fixture tree.
    root = HERE.parents[2]
    check(directory.is_relative_to(root.parent), "Outside isolated fixture tree")
    check(
        digest((HERE.parent / "PROTOCOL.md").read_bytes()) == MAIN_SHA,
        "V1 protocol mismatch",
    )
    protocol = json.loads(read_exact(CORPORA, "protocol.json", PROTOCOL_SHA))
    r = assess(
        *(
            read_rows(directory, n, h)
            for n, h in zip(FILES, (args.a0_sha, args.a1_sha, args.b_sha), strict=True)
        ),
        protocol["source_pins"],
    )
    r["input_sha256"] = dict(
        zip(FILES, (args.a0_sha, args.a1_sha, args.b_sha), strict=True)
    )
    r["protocol_sha256"] = PROTOCOL_SHA
    r["frozen_questions_sha256"] = (
        "ebffb680e1ecd663bea3d6de440c8107047429280961f02a8d394fdab7ac7148"
    )
    print(json.dumps(r, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
