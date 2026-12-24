"""V3N question-only adapter to the frozen V2W native runner; never reads judgments."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import resource
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
RELEASE = "8a5345e2b2b78b3d663a3a2154fd61a199b014d9"
V2 = ROOT / "evaluation/mcp_partition_wire"
V2_CODE_SHA = "34eb6d504bf239fb144e4200f4734395e6d5cdab2a53fd1b965820e5c7617435"
PROTOCOL_SHA = "66efc42b213b0d6cf0fc150008f852debbfd7ecb6a551304a724c82ee80e8dda"
QUERY_SHA = "39484dfa77eee50e2038f14ee4384a45366fc4c8a2b5f4e9b9cba835f5d68777"
CODE_PINS = {
    "evaluation/mcp_partition_wire/run.py": V2_CODE_SHA,
    "backend/app/evidence/service.py": "c8e5338643a33e4ca2896fbe150f1616ddaefdcabd72034a4a000779c174973c",
    "backend/app/evidence/sql_repository.py": "3901998358bd44b82b95db17daffe46978881a2e31573296045053e03a289632",
    "backend/app/evidence/mcp_adapter.py": "6fd9a207f483e1793c003ae793aaffed96090969503946273612a0f2acc25fef",
    "backend/app/evidence/protected.py": "4657dc367c1efdf1455741c9fd39419cbec9048f2417dc0a2fb63d5c15a38046",
    "backend/app/evidence/candidate_runtime.py": "bda3c346d77f8301e916d41d7f90f4e0e39700ced556fc1bbe6098f24517c918",
    "evaluation/mcp_candidate_depth/run.py": "b290336b37d9380c1d30860657f302067ac3fb719adc77fcce677f436b48ce99",
    "evaluation/mcp_candidate_depth/bank.py": "42305ae79d0dd6d60205bfced104f56b18d1244f48524b37baa60589a0df5fa8",
}
# Directly relevant supporting runtime modules frozen via release Git blobs.
RELEASE_FILES = (
    "backend/app/evidence/identifiers.py",
    "backend/app/evidence/receipts.py",
    "backend/app/evidence/excerpt_embeddings.py",
    "backend/app/evidence/onnx_encoder.py",
    "backend/app/models.py",
    "backend/app/ingestion/sections.py",
    "evaluation/mcp_pgvector_smoke/run.py",
)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("V3N frozen input or contract mismatch")


def preflight():
    # V2's explicit assertions are part of its contract and cannot be optimized away.
    require(__debug__ and os.environ.get("PYTHONHASHSEED") == "0")
    require(sha((HERE.parent / "PROTOCOL.md").read_bytes()) == PROTOCOL_SHA)
    require(sha((HERE.parent / "queries.json").read_bytes()) == QUERY_SHA)
    for name, expected in CODE_PINS.items():
        require(sha((ROOT / name).read_bytes()) == expected)
    for name in RELEASE_FILES:
        frozen = subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "-C",
                str(ROOT),
                "show",
                f"{RELEASE}:{name}",
            ]
        )
        require(sha((ROOT / name).read_bytes()) == sha(frozen))
    spec = importlib.util.spec_from_file_location("v3n_frozen_v2", V2 / "run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.h.PRINCIPAL = "v3n-isolated-study-reader"
    runner.h.OTHER = "v3n-isolated-other"
    require(sha((V2 / "PROTOCOL.md").read_bytes()) == runner.PROTOCOL_SHA)
    return runner


def write_new(path, obj):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def run(args):
    v2 = preflight()
    if args.formal:
        require(
            args.clearance
            and all(
                isinstance(x, str)
                and re.fullmatch(r"[0-9a-f]{64}", x)
                and x != "0" * 64
                for x in (args.reviewer_a_sha, args.reviewer_b_sha)
            )
            and args.reviewer_a_sha != args.reviewer_b_sha
        )
        require(
            (args.reviewer_a_sha, args.reviewer_b_sha)
            == (
                "90f5f932d5ed376f08b2cc8fcf16cdfb7d0e1e8a1909b23559e678158dbf2058",
                "20a881c02ff06981e6dce2488423b1c094d8d09c0ba85860cf284f47a264b0e4",
            )
        )
        raw = (HERE.parent / "queries.json").read_bytes()
        require(sha(raw) == QUERY_SHA)
        queries = json.loads(raw, object_pairs_hook=v2.h.unique_pairs)
        require(isinstance(queries, list) and len(queries) == 12)
        require(
            all(
                isinstance(q, dict)
                and set(q) == {"id", "question"}
                and isinstance(q["id"], str)
                and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", q["id"])
                and isinstance(q["question"], str)
                and 1 <= len(q["question"].strip()) <= 512
                and len(q["question"]) <= 512
                for q in queries
            )
        )
        require(len({q["id"] for q in queries}) == 12)
        arms, coords = v2.materialize()
    else:
        require(
            not args.clearance and not args.reviewer_a_sha and not args.reviewer_b_sha
        )
        queries = [
            {"id": "S1", "question": "synthetic project scheduling assignment"},
            {"id": "S2", "question": "qqqzzznomatch"},
        ]
        arms, coords = v2.synthetic()
    captures, timings = {}, {}
    t0 = time.perf_counter()
    for rep, order in ((1, "ab"), (2, "ba")):
        for arm in order:
            with (
                tempfile.TemporaryDirectory(prefix="v3n-", dir=args.scratch) as tmp,
                v2.h.pg.private_cluster(
                    args.pg_bin.resolve(), args.scratch.resolve()
                ) as owner,
            ):
                entries = arms[arm]
                v2.h.insert_bank(
                    owner, entries, {key: v2.h.PRINCIPAL for key in entries}
                )
                role, dsn = v2.h.reader_dsn(owner)
                with v2.h.protected_wire(Path(tmp), "bm25", role, dsn, None) as (
                    origin,
                    _service,
                    _verifier,
                    tokens,
                    _registry,
                    build_ms,
                ):
                    stable, timing = asyncio.run(
                        v2.measure(origin, tokens, entries, queries, owner)
                    )
                key = f"{arm}{rep}"
                captures[key] = stable
                timings[key] = {"candidate_build_ms": build_ms, "queries": timing}
    require(captures["a1"] == captures["a2"] and captures["b1"] == captures["b2"])
    require(
        captures["a1"]["tool_schema_sha256"] == captures["b1"]["tool_schema_sha256"]
    )
    rows = [row for cap in captures.values() for row in cap["rows"]]
    calls = {
        "query_search": sum(row["search_calls"] for row in rows),
        "query_fetch": sum(row["fetch_calls"] for row in rows),
        "control_search": 12,
        "control_fetch": 4,
        "anonymous_http": 4,
    }
    require(calls["query_search"] == (48 if args.formal else 8))
    result = {
        "scope": "private synthetic or explicitly authorized local V3N study only",
        "synthetic": not args.formal,
        "query_sha256": QUERY_SHA if args.formal else None,
        "protocol_sha256": PROTOCOL_SHA,
        "release": RELEASE,
        "wrapper_sha256": sha(Path(__file__).read_bytes()),
        "v2_code_pins": CODE_PINS,
        "reviewer_opaque_sha256": [args.reviewer_a_sha, args.reviewer_b_sha]
        if args.formal
        else [],
        "source_pins": v2.PINS if args.formal else {},
        "coords": coords,
        "captures": captures,
        "replicate_exact": True,
        "same_schema": True,
        "private_clusters_stopped": 4,
        "model_calls": 0,
        "external_calls": 0,
    }
    write_new(args.out, result)
    write_new(args.timing, timings)
    write_new(
        args.resources,
        {
            "wall_seconds": round(time.perf_counter() - t0, 3),
            "calls": calls,
            "self_maxrss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "children_maxrss_kib_linux": resource.getrusage(
                resource.RUSAGE_CHILDREN
            ).ru_maxrss,
            "private_clusters_stopped": 4,
            "exit": 0,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for flag in ("pg-bin", "scratch", "out", "timing", "resources"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--formal", action="store_true")
    p.add_argument("--clearance", action="store_true")
    p.add_argument("--reviewer-a-sha")
    p.add_argument("--reviewer-b-sha")
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - no raw text, tokens or DSNs in errors
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"V3N failed {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
