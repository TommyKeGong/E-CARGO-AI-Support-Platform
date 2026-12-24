"""Formal V3N adapters, verified exact wire and timing receipts."""

# ruff: noqa: I001
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from score import score_rows, write_outputs
from wire_adapter import match_coords

ROOT = Path(__file__).resolve().parents[3]
PINS = {
    "inputs": "be80efd5638569fa2769c80100393d87dad56a415d4948506089dff50915354a",
    "captures": "51933dc4afec1b8b112f1eecdbbda9c2435117797503c8d1f813897563669706",
    "timing": "8fd9f99670ef5510b1aaa806e546ea8acb1edba73ed49b75bc1e9a56310184a2",
    "resources": "44fe747f206e30a15f373e2d42718d984918f7a03ed3a526b4d990ae3ed9fb9a",
}
PROTOCOL = "66efc42b213b0d6cf0fc150008f852debbfd7ecb6a551304a724c82ee80e8dda"
QUERY = "39484dfa77eee50e2038f14ee4384a45366fc4c8a2b5f4e9b9cba835f5d68777"
WRAPPER = "baa040f7dadfc855a41a32578d38aaa996e694c516eed3bf124c080814e9b468"
REVIEWERS = [
    "90f5f932d5ed376f08b2cc8fcf16cdfb7d0e1e8a1909b23559e678158dbf2058",
    "20a881c02ff06981e6dce2488423b1c094d8d09c0ba85860cf284f47a264b0e4",
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(path, name):
    raw = path.read_bytes()
    if sha(raw) != PINS[name]:
        raise ValueError("Formal receipt hash changed")
    return json.loads(raw)


def adapt(inputs, wire, timing, resources):
    assert (
        wire["protocol_sha256"] == PROTOCOL
        and wire["query_sha256"] == QUERY
        and wire["wrapper_sha256"] == WRAPPER
    )
    assert (
        sha((ROOT / "evaluation/mcp_natural_boundary/wire/run.py").read_bytes())
        == WRAPPER
    )
    assert wire["reviewer_opaque_sha256"] == REVIEWERS
    assert wire["replicate_exact"] and wire["same_schema"] and not wire["synthetic"]
    assert (
        wire["private_clusters_stopped"] == 4
        and wire["external_calls"] == wire["model_calls"] == 0
    )
    assert resources["exit"] == 0
    for path, digest in wire["v2_code_pins"].items():
        assert sha((ROOT / path).read_bytes()) == digest
    for fn, digest in wire["source_pins"].items():
        assert (
            sha(
                (
                    ROOT / "evaluation/mcp_partition_feasibility/independent" / fn
                ).read_bytes()
            )
            == digest
        )
    mapping = match_coords(inputs, wire)
    assert set(wire["captures"]) == set(timing) == {"a1", "a2", "b1", "b2"}
    rows = []
    measured = {}
    for arm in ("a", "b"):
        first, second = [wire["captures"][f"{arm}{n}"] for n in (1, 2)]
        assert first == second
        for n, capture in ((1, first), (2, second)):
            build = f"{arm}{n}"
            tr = timing[build]["queries"]
            by = {t["id"]: t for t in tr}
            assert len(by) == len(tr) == len(capture["rows"]) == 12
            assert set(by) == {r["id"] for r in capture["rows"]}
            assert all(capture["negative_checks"].values())
            for row in capture["rows"]:
                id = row["id"]
                t = by[id]
                assert (
                    row["query_sha256"] == inputs["query_hashes"][id]
                    and row["search_calls"] == 1
                )
                assert len(t["fetch_ms"]) == row["fetch_calls"]
                assert all(
                    type(v) in (float, int) and 0 <= v < float("inf")
                    for v in [t["search_ms"], *t["fetch_ms"]]
                )
                measured[build, id] = (t["search_ms"], sum(t["fetch_ms"]))
                if n == 1:
                    rows.append(
                        {
                            "question": id,
                            "arm": arm,
                            "status": row["status"],
                            "ranked_ids": [mapping[arm][k] for k in row["ranked_ids"]],
                            "packed_ids": [mapping[arm][k] for k in row["packed_ids"]],
                            "packed_chars": row["packed_chars"],
                            "search_calls": row["search_calls"],
                            "fetch_calls": row["fetch_calls"],
                            "search_ms": measured[build, id][0],
                            "fetch_ms": measured[build, id][1],
                        }
                    )
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for name in (*PINS, "output"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    args = ap.parse_args()
    inputs, wire, timing, resources = (read(getattr(args, k), k) for k in PINS)
    rows = adapt(inputs, wire, timing, resources)
    scored = score_rows(
        inputs["parents"],
        inputs["children"],
        inputs["reviewers"],
        inputs["scopes"],
        rows,
    )
    write_outputs(args.output, scored)
