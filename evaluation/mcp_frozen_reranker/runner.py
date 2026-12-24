"""T3 local-only protected comparison, no labels read."""

from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import importlib.util
import json
import os
import re
import resource
import sys
import tempfile
import time
from pathlib import Path

from core import pack, rerank, sha_text

ROOT = Path(__file__).resolve().parents[2]
T2 = ROOT / "evaluation/mcp_candidate_depth"
QUERY = ROOT / "evaluation/mcp_boundary_comparison/questions/questions-frozen.jsonl"
QUERY_SHA = "ebffb680e1ecd663bea3d6de440c8107047429280961f02a8d394fdab7ac7148"
PROTOCOL_SHA = "335228c4568f66e6c0afaff2a19479270e5f1d35c912b49f3664a7a454328048"
T2_PINS = {
    "run.py": "b290336b37d9380c1d30860657f302067ac3fb719adc77fcce677f436b48ce99",
    "bank.py": "42305ae79d0dd6d60205bfced104f56b18d1244f48524b37baa60589a0df5fa8",
    "diagnostic.py": "091f4ea55954fa873fcef24374d57af5ed90b9e7f550cf732abc3ac0e94aacc9",
}


def load_t2():
    for name, digest in T2_PINS.items():
        if hashlib.sha256((T2 / name).read_bytes()).hexdigest() != digest:
            raise ValueError("T2 fixture pin mismatch")
    sys.path.append(str(T2))
    spec = importlib.util.spec_from_file_location("frozen_t2_runner", T2 / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def timings(start, cpu):
    return {
        "wall_ms": round((time.perf_counter() - start) * 1000, 3),
        "process_cpu_ms": round((time.process_time() - cpu) * 1000, 3),
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


async def compare(client, service, verifier, token, entry, entries, t2, model):
    from diagnostic import _authorized

    row = await t2.compare_query(client, service, verifier, token, entry, entries)
    ids = row["depth_ids"]["20"]
    principal = await _authorized(verifier, token)
    bodies = []
    start, cpu = time.perf_counter(), time.process_time()
    for key in ids:
        visible = service.repository.visible(principal, item_id=key)
        if (
            len(visible) != 1
            or visible[0].id != key
            or visible[0] != entries[key].evidence
            or sha_text(visible[0].text) != sha_text(entries[key].evidence.text)
        ):
            raise PermissionError("No exact approved slice available")
        bodies.append(visible[0].text)
    if await _authorized(verifier, token) != principal:
        raise PermissionError("Principal changed")
    row["cross_authority"] = timings(start, cpu)
    start, cpu = time.perf_counter(), time.process_time()
    prior_pairs, prior_batches = model.pairs, model.batches
    ordered = rerank(ids, bodies, entry["question"], model.predict)
    row["cross_cpu"] = timings(start, cpu)
    row["cross_model_pairs"] = model.pairs - prior_pairs
    row["cross_model_batches"] = model.batches - prior_batches
    row["cross_authority_rechecks"] = len(ids)
    row["cross_order_ids"] = ordered
    row["cross_top5_ids"] = ordered[:5]
    row["cross_fetch_calls"] = 0
    row["cross_fetch_ms"] = []
    lengths = {}
    for key in ordered[:5]:
        start = time.perf_counter()
        reply = await client.call_tool("fetch", {"id": key})
        row["cross_fetch_ms"].append(round((time.perf_counter() - start) * 1000, 3))
        row["cross_fetch_calls"] += 1
        expected = entries[key].evidence.document()
        expected["metadata"]["receipt_url"] = (
            verifier.policy.resource + "/receipts/" + key
        )
        if reply.is_error or reply.structured_content != expected:
            raise PermissionError("Fresh authorized fetch did not agree")
        lengths[key] = len(reply.structured_content["text"])
    row["cross_packed_ids"], row["cross_packed_chars"] = pack(ordered[:5], lengths)
    return row


async def run_mode(t2, wire, entries, queries, model):
    origin, service, verifier, tokens, _registry, build_ms = wire
    auth = await t2.negative_auth(origin, service, verifier, tokens)
    async with t2.Client(
        origin + "/mcp",
        auth=t2.LocalBearer(origin, tokens["one"]),
        read_timeout_seconds=30,
    ) as client:
        tool_result = await client.list_tools()
        assert {x.name for x in tool_result.tools} == {"search", "fetch"}
        rows = [
            await compare(
                client, service, verifier, tokens["one"], query, entries, t2, model
            )
            for query in queries
        ]
    async with t2.Client(
        origin + "/mcp",
        auth=t2.LocalBearer(origin, tokens["two"]),
        read_timeout_seconds=30,
    ) as second:
        checked = await t2.compare_query(
            second, service, verifier, tokens["two"], t2.SYNTH_QUERIES[0], entries
        )
        if checked["depth_ids"]["20"] or checked["public_top5_ids"]:
            raise PermissionError("Second ungranted reader returned evidence")
    return rows, auth, build_ms


def run(a):
    from app.evidence.excerpt_embeddings import index_approved_excerpt
    from app.evidence.onnx_encoder import PROFILE, LocalONNXEncoder
    from app.evidence.sql_repository import SQLRepository
    from model import LocalCrossEncoder, verify
    from sqlalchemy import create_engine

    if os.environ.get("PYTHONHASHSEED") != "0":
        raise ValueError("Set PYTHONHASHSEED=0")
    for gate in (a.label_freeze_sha, a.runner_freeze_sha):
        if not re.fullmatch(r"[0-9a-f]{64}", gate):
            raise ValueError("Independent freeze gates required")
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != a.runner_freeze_sha:
        raise ValueError("Runner freeze mismatch")
    if (
        hashlib.sha256((Path(__file__).parent / "PROTOCOL.md").read_bytes()).hexdigest()
        != PROTOCOL_SHA
    ):
        raise ValueError("Protocol freeze mismatch")
    gate_file = ROOT / "evaluation/mcp_boundary_comparison/source-review-gate.json"
    if (
        a.label_freeze_sha
        != "754f57d4fbdbd1ad6b54452117d3edb9cdfe53ffe749c5f79ca645e916606e24"
        or hashlib.sha256(gate_file.read_bytes()).hexdigest() != a.label_freeze_sha
    ):
        raise ValueError("Independent source review gate mismatch")
    verify(a.cross_dir)
    t2 = load_t2()
    t2.PRINCIPAL = "t3-local-evaluation-only"
    t2.OTHER = "t3-ungranted-control"
    t2.validate_rank_copy()
    queries = t2.load_queries(QUERY, QUERY_SHA)
    if len(queries) != 10:
        raise ValueError("Unexpected frozen query count")
    entries = t2.load_bank()
    if len(entries) != 384 or len({e.evidence.source for e in entries.values()}) != 6:
        raise ValueError("Exact A0 bank size mismatch")
    scope = dict.fromkeys(entries, t2.PRINCIPAL)
    result = {
        "bank_sha": t2.BANK_SHA,
        "query_sha": QUERY_SHA,
        "protocol_sha": PROTOCOL_SHA,
        "label_gate_sha": a.label_freeze_sha,
        "runner_sha": a.runner_freeze_sha,
        "qrels_access": False,
        "generation_calls": 0,
        "external_inference_calls": 0,
        "scope": "isolated A0 evaluation only; no production changes",
        "job_grant": "new disposable local fixture; external release flag local loopback only, no real grant",
        "approved_items": len(entries),
        "rows": [],
        "mode_receipts": [],
    }
    with (
        tempfile.TemporaryDirectory(prefix="t3-", dir=a.scratch) as td,
        t2.pg.private_cluster(a.pg_bin, a.scratch) as owner,
    ):
        t2.insert_bank(owner, entries, scope)
        role, dsn = t2.reader_dsn(owner)
        reader = create_engine(dsn, hide_parameters=True)
        try:
            assert len(SQLRepository(reader).visible(t2.PRINCIPAL)) == 384
            start, cpu = time.perf_counter(), time.process_time()
            encoder = LocalONNXEncoder(a.model_dir)
            for key in sorted(entries):
                if not index_approved_excerpt(
                    owner, t2.PRINCIPAL, key, PROFILE, encoder.encode_query
                ):
                    raise ValueError("Index failed")
            result["embedding_index"] = timings(start, cpu)
            result["embedding_index_calls"] = 384
            del encoder
            gc.collect()
            start, cpu = time.perf_counter(), time.process_time()
            model = LocalCrossEncoder(a.cross_dir)
            result["cross_initialization"] = timings(start, cpu)
            result["cross_assets"] = model.identity
            for mode in ("bm25", "hybrid"):
                work = Path(td) / mode
                work.mkdir()
                with t2.protected_wire(work, mode, role, dsn, a.model_dir) as wire:
                    rows, auth, build_ms = asyncio.run(
                        run_mode(t2, wire, entries, queries, model)
                    )
                    for row in rows:
                        row["method"] = mode
                    result["rows"].extend(rows)
                    result["mode_receipts"].append(
                        {
                            "method": mode,
                            "build_ms": round(build_ms, 3),
                            "negative_auth": auth,
                            "public_route_unchanged": True,
                            "other_principal_zero": True,
                            "control_other_search_calls": 1,
                            "control_other_fetch_calls": 0,
                        }
                    )
                del wire
                gc.collect()
        finally:
            reader.dispose()
    result["private_cluster_stopped"] = True
    result["final_process_peak_rss_kib"] = resource.getrusage(
        resource.RUSAGE_SELF
    ).ru_maxrss
    return result


def main():
    from importlib.metadata import version

    p = argparse.ArgumentParser(description=__doc__)
    for name in (
        "pg-bin",
        "scratch",
        "model-dir",
        "cross-dir",
        "encoder-site-packages",
        "out",
    ):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--label-freeze-sha", required=True)
    p.add_argument("--runner-freeze-sha", required=True)
    a = p.parse_args()
    sys.path.append(str(a.encoder_site_packages.resolve(strict=True)))
    assert {n: version(n) for n in ("numpy", "onnxruntime", "tokenizers")} == {
        "numpy": "2.2.6",
        "onnxruntime": "1.24.2",
        "tokenizers": "0.22.2",
    }
    result = run(a)
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": "passed", "rows": len(result["rows"])}))


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:  # noqa: BLE001 - avoid leaking private fixture content
        print(
            json.dumps({"status": "failed", "error_type": type(ex).__name__}),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
