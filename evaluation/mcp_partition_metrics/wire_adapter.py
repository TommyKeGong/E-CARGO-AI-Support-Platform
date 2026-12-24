# ruff: noqa: I001
"""Explicit V2 wire geometry adapter. Reads only hash-authorized receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from metrics import Question, Span
from bounds import Group
from report import evaluate, write_outputs

INPUT_PIN = "c715f13ed2c88102349cee47289804a46977a5e80766c85b6d212a00b226cb78"
PROTOCOL_PIN = "351c463f6686cd2e582730aae2f2ac228533a116ee151de0d5c35d69356dc134"
QUERY_PIN = "66221b2ed17c545233a34654acb24fb88d72f221590677220b43d6c84bfbb612"


def read_pin(path, digest):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Unapproved input receipt hash")
    return json.loads(raw)


def match_coords(inputs, receipt):
    children = {(r["arm"], r["parent_id"], r["ordinal"]): r for r in inputs["children"]}
    aliases = {}
    for arm in ("a", "b"):
        alias = {}
        mapped = set()
        for public, row in receipt["coords"][arm].items():
            exact = children[arm, row["parent_id"], row["ordinal"]]
            if (
                row["arm"] != arm
                or not public
                or public in alias
                or exact["id"] in mapped
            ):
                raise ValueError("Non-bijective runtime ID mapping")
            pairs = (
                ("edition_sha256", "edition"),
                ("physical_page", "page"),
                ("source", "paper"),
                ("start", "start"),
                ("end", "end"),
                ("sha256", "span_sha256"),
                ("unicode_chars", "len"),
            )
            if any(row[a] != exact[b] for a, b in pairs):
                raise ValueError("Runtime/source geometry mismatch")
            alias[public] = exact["id"]
            mapped.add(exact["id"])
        if mapped != {r["id"] for r in children.values() if r["arm"] == arm}:
            raise ValueError("Runtime bank differs from frozen bank")
        aliases[arm] = alias
    return aliases


def questions(inputs):
    result = {}
    for reviewer, rows in inputs["reviewers"].items():
        rs = []
        for q in rows:
            groups = []
            for g in q["groups"]:
                alts = []
                for alt in g["alternatives"]:
                    alts.append(
                        tuple(
                            Span(
                                **{
                                    k: r[k]
                                    for k in (
                                        "id",
                                        "paper",
                                        "edition",
                                        "page",
                                        "page_sha256",
                                        "start",
                                        "end",
                                        "char_cost",
                                    )
                                }
                            )
                            for r in alt
                        )
                    )
                groups.append(Group(g["id"], tuple(alts)))
            rs.append(Question(q["id"], q["answerable"], tuple(groups)))
        result[reviewer] = tuple(rs)
    return result


def rows_from_receipt(inputs, receipt, timing, method="bm25"):
    if (
        receipt["synthetic"]
        or receipt["protocol_sha256"] != PROTOCOL_PIN
        or receipt["query_sha256"] != QUERY_PIN
    ):
        raise ValueError("Not the frozen genuine V2 protocol")
    if (
        receipt["external_calls"]
        or receipt["model_calls"]
        or receipt["private_clusters_stopped"] != 4
    ):
        raise ValueError("Runtime boundary changed")
    if not receipt["replicate_exact"] or not receipt["same_schema"]:
        raise ValueError("Independent repeated wire receipt did not match")
    aliases = match_coords(inputs, receipt)
    timing_rows = {}
    if set(timing) != set(receipt["captures"]) or set(timing) != {
        "a1",
        "a2",
        "b1",
        "b2",
    }:
        raise ValueError("Timing build set mismatch")
    for build, capture in receipt["captures"].items():
        tr = timing[build]["queries"]
        by_id = {r["id"]: r for r in tr}
        if len(by_id) != len(tr) or set(by_id) != {r["id"] for r in capture["rows"]}:
            raise ValueError("Timing query IDs mismatch")
        for r in capture["rows"]:
            t = by_id[r["id"]]
            if r["search_calls"] != 1 or len(t["fetch_ms"]) != r["fetch_calls"]:
                raise ValueError("Timing call counts mismatch")
            if any(
                type(v) not in (int, float) or not 0 <= v < float("inf")
                for v in [t["search_ms"], *t["fetch_ms"]]
            ):
                raise ValueError("Malformed measured timing")
            timing_rows[build, r["id"]] = (t["search_ms"], sum(t["fetch_ms"]))
    if not all(
        all(c["negative_checks"].values()) for c in receipt["captures"].values()
    ):
        raise ValueError("Negative checks did not pass")
    out = []
    for arm in ("a", "b"):
        captures = [receipt["captures"][f"{arm}{n}"] for n in (1, 2)]
        first, second = captures
        if (
            first["rows"] != second["rows"]
            or first["negative_checks"] != second["negative_checks"]
            or first["tool_schema_sha256"] != second["tool_schema_sha256"]
        ):
            raise ValueError("Declared replay exactness mismatched")
        for row in first["rows"]:
            id = row["id"]
            if row["query_sha256"] != inputs["query_hashes"][id]:
                raise ValueError("Query row wording mismatched")
            out.append(
                {
                    "arm": arm,
                    "method": method,
                    "question": id,
                    "status": row["status"],
                    "ranked_ids": [aliases[arm][k] for k in row["ranked_ids"]],
                    "packed_ids": [aliases[arm][k] for k in row["packed_ids"]],
                    "packed_chars": row["packed_chars"],
                    "search_calls": row["search_calls"],
                    "fetch_calls": row["fetch_calls"],
                    "search_ms": timing_rows[f"{arm}1", id][0],
                    "fetch_ms": timing_rows[f"{arm}1", id][1],
                }
            )
    return out


def run(inputs, receipt, timing, output):
    rows = rows_from_receipt(inputs, receipt, timing)
    scored, paired = evaluate(
        inputs["parents"],
        inputs["children"],
        questions(inputs),
        {k: tuple(v) for k, v in inputs["sources"].items()},
        ["bm25"],
        rows,
    )
    write_outputs(output, scored, paired)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--wire", type=Path, required=True)
    ap.add_argument("--wire-sha256", required=True)
    ap.add_argument("--timing", type=Path, required=True)
    ap.add_argument("--timing-sha256", required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    run(
        read_pin(args.inputs, INPUT_PIN),
        read_pin(args.wire, args.wire_sha256),
        read_pin(args.timing, args.timing_sha256),
        args.output,
    )
