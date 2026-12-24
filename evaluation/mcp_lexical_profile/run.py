"""PFR1 baseline and separate instrumented native PostgreSQL/SDK run."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import math
import subprocess
import tempfile
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

from app.evidence.sql_repository import grants
from mcp import Client
from sqlalchemy import delete, insert

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "pfr_capacity", ROOT / "evaluation/mcp_capacity_profile/run.py"
)
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)


def stats(values):
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p50_ms": round(median(values), 3),
        "p95_ms": round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 3),
        "min_ms": round(min(values), 3),
        "max_ms": round(max(values), 3),
    }


def rss(proc):
    try:
        for line in Path(f"/proc/{proc.pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    except OSError:
        pass
    return None


async def measure(origin, endpoint, tokens, evidence, n, owner, instrumented):
    principal = f"p{n}"
    expected = cap.expected(evidence, n)
    error_count = 0
    samples = {
        "first_broad": [],
        "warm_broad": [],
        "warm_doi": [],
        "warm_fetch": [],
        "concurrent_broad": [],
    }
    calls = {k: 0 for k in samples}

    async def invoke(client, kind, tool, args, want):
        nonlocal error_count
        calls[kind] += 1
        start = time.perf_counter()
        ret = await client.call_tool(tool, args)
        elapsed = (time.perf_counter() - start) * 1000
        if ret.is_error:
            error_count += 1
            raise AssertionError("Unexpected tool error")
        assert ret.structured_content == want
        samples[kind].append(elapsed)

    doc = evidence[0].document()
    doc["metadata"]["receipt_url"] = endpoint + "/receipts/" + evidence[0].id
    async with Client(
        endpoint,
        auth=cap.Bearer(origin, tokens[principal]),
        read_timeout_seconds=20,
        cache=None,
    ) as client:
        schemas = (await client.list_tools()).tools
        schema_sha = hashlib.sha256(
            json.dumps(
                [t.model_dump(mode="json", by_alias=True) for t in schemas],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        await invoke(client, "first_broad", "search", {"query": cap.QUERY}, expected)
        for _ in range(3 if instrumented else 12):
            await invoke(client, "warm_broad", "search", {"query": cap.QUERY}, expected)
        for _ in range(3 if instrumented else 8):
            await invoke(
                client,
                "warm_doi",
                "search",
                {"query": evidence[0].doi},
                {"results": [evidence[0].listing()]},
            )
        for _ in range(3 if instrumented else 8):
            await invoke(client, "warm_fetch", "fetch", {"id": evidence[0].id}, doc)
        protocol = client.protocol_version
        if not instrumented:
            hidden = await client.call_tool("fetch", {"id": evidence[-1].id})
            missing = await client.call_tool("fetch", {"id": "ev1_" + "0" * 64})
            assert (
                hidden.is_error
                and missing.is_error
                and hidden.content == missing.content
            )
            ret = await client.call_tool("search", {"query": "10.5555/pfr-unknown-doi"})
            assert not ret.is_error and ret.structured_content == {"results": []}
            with owner.begin() as conn:
                conn.execute(
                    delete(grants).where(
                        grants.c.principal == principal,
                        grants.c.item_id == evidence[0].id,
                    )
                )
            try:
                denied = await client.call_tool("fetch", {"id": evidence[0].id})
                assert denied.is_error
                hidden = await client.call_tool("search", {"query": evidence[0].doi})
                assert not hidden.is_error and hidden.structured_content == {
                    "results": []
                }
            finally:
                with owner.begin() as conn:
                    conn.execute(
                        insert(grants),
                        {"principal": principal, "item_id": evidence[0].id},
                    )
    wave_ms = []
    if not instrumented:
        from contextlib import AsyncExitStack

        async with AsyncExitStack() as stack:
            clients = [
                await stack.enter_async_context(
                    Client(
                        endpoint,
                        auth=cap.Bearer(origin, tokens[principal]),
                        read_timeout_seconds=20,
                        cache=None,
                    )
                )
                for _ in range(4)
            ]
            for _ in range(4):
                start = time.perf_counter()
                await asyncio.gather(
                    *(
                        invoke(
                            c,
                            "concurrent_broad",
                            "search",
                            {"query": cap.QUERY},
                            expected,
                        )
                        for c in clients
                    )
                )
                wave_ms.append((time.perf_counter() - start) * 1000)
    return {
        "protocol": protocol,
        "schema_sha256": schema_sha,
        "latency": {k: stats(v) for k, v in samples.items()},
        "calls": calls,
        "wave_latency": stats(wave_ms),
        "unexpected_errors": error_count,
        "negative_controls": not instrumented,
        "full_expected_result_verified": True,
    }


def run(args):
    result = {
        "scope": "invented existing H1 fixture, no model, external host or live DB",
        "cohorts": [],
    }
    with (
        tempfile.TemporaryDirectory(prefix="pfr-", dir=args.scratch) as tmp,
        cap.pg_fixture.private_cluster(
            args.pg_bin.resolve(), args.scratch.resolve()
        ) as owner,
    ):
        evidence = cap.fill(owner)
        url = cap.reader_url(owner)
        original = subprocess.Popen
        for n in (500, 1687):
            for instrumented in (False, True):
                observed = Path(tmp) / f"profile-{n}.jsonl"
                procs = []

                def popen(
                    command,
                    *a,
                    instrumented=instrumented,
                    observed=observed,
                    procs=procs,
                    **kw,
                ):
                    assert command[1:3] == ["-m", "app.evidence.candidate_runtime"]
                    if instrumented:
                        command = [
                            command[0],
                            str(HERE / "instrument.py"),
                            str(observed),
                            *command[3:],
                        ]
                    proc = original(command, *a, **kw)
                    procs.append(proc)
                    return proc

                start = time.perf_counter()
                with (
                    patch.object(cap.subprocess, "Popen", popen),
                    cap.candidate(url, None if n == 500 else 2000, Path(tmp)) as (
                        origin,
                        endpoint,
                        tokens,
                    ),
                ):
                    ready = (time.perf_counter() - start) * 1000
                    run_result = asyncio.run(
                        measure(
                            origin, endpoint, tokens, evidence, n, owner, instrumented
                        )
                    )
                    assert len(procs) == 1
                    run_result["server_peak_rss_kib"] = rss(procs[0])
                assert all(p.poll() is not None for p in procs)
                run_result.update(
                    n=n,
                    cap=500 if n == 500 else 2000,
                    instrumented=instrumented,
                    startup_to_ready_ms=ready,
                )
                if instrumented:
                    rows = [
                        json.loads(line) for line in observed.read_text().splitlines()
                    ]
                    assert len(
                        [r for r in rows if r["kind"] != "sdk_convert"]
                    ) == 10 and all(r["ok"] for r in rows if r["kind"] != "sdk_convert")
                    run_result["instrumentation"] = rows
                result["cohorts"].append(run_result)
    result["private_cluster_stopped"] = True
    result["model_calls"] = 0
    result["external_calls"] = 0
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for flag in ("pg-bin", "scratch", "out"):
        p.add_argument("--" + flag, type=Path, required=True)
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - fixed safe failure, no SQL or token payload
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"PFR fixture failed {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
