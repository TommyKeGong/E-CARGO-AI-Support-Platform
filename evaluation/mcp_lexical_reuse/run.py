"""Private pinned baseline/candidate AB/BA, unchanged native PG and official MCP."""

from __future__ import annotations

import argparse
import asyncio
import difflib
import hashlib
import importlib.util
import io
import json
import math
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import AsyncExitStack
from pathlib import Path
from statistics import median
from unittest.mock import patch

from app.evidence.sql_repository import grants, papers
from mcp import Client
from sqlalchemy import delete, insert, update

ROOT = Path(__file__).resolve().parents[2]
BASE = "ef7134a42359e182289e5d6077d393ec21fd562d"
PROTOCOL = "6a21b2c5c76e1c7beb212963ab4035ce4ac282a596d245c081701cbf6568e08a"
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "pfr2_cap", ROOT / "evaluation/mcp_capacity_profile/run.py"
)
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare(root):
    archive = subprocess.check_output(["git", "archive", BASE, "backend"], cwd=ROOT)
    paths = {}
    for arm in ("A", "B"):
        dst = root / arm
        dst.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            tf.extractall(dst, filter="data")
        paths[arm] = dst
    changes = []
    for rel in (
        "backend/app/evidence/service.py",
        "backend/app/evidence/sql_repository.py",
    ):
        p = paths["B"] / rel
        before = p.read_text()
        if rel.endswith("service.py"):
            old = "    license_url: str | None = None\n\n    def __post_init__"
            new = "    license_url: str | None = None\n    _verified_sql_id: str | None = field(default=None, init=False, repr=False, compare=False)\n\n    def __post_init__"
            assert before.count(old) == 1
            after = before.replace(old, new)
            old = "    def id(self) -> str:\n        # Include"
            new = "    def id(self) -> str:\n        if self._verified_sql_id is not None:\n            return self._verified_sql_id\n        # Include"
            assert after.count(old) == 1
            after = after.replace(old, new)
        else:
            old = "def decoded(record: Mapping) -> Evidence | None:"
            new = "def decoded(record: Mapping, *, _reuse_snapshot_id: bool = False) -> Evidence | None:"
            assert before.count(old) == 1
            after = before.replace(old, new)
            old = '    return item if item.id == record["item_id"] else None'
            new = """    computed = item.id
    if computed != record["item_id"]:
        return None
    if _reuse_snapshot_id:
        # Newly materialized immutable object; this is identity, never authorization.
        object.__setattr__(item, "_verified_sql_id", computed)
    return item"""
            assert after.count(old) == 1
            after = after.replace(old, new)
            old = "        return tuple(item for record in records if (item := decoded(record)) is not None)"
            new = """        return tuple(
            item for record in records
            if (item := decoded(record, _reuse_snapshot_id=item_id is None)) is not None
        )"""
            assert after.count(old) == 1
            after = after.replace(old, new)
        p.write_text(after)
        changes.extend(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile="a/" + rel,
                tofile="b/" + rel,
            )
        )
    return paths, "".join(changes), sha(archive)


def check_candidate(paths):
    script = """
from dataclasses import replace, FrozenInstanceError
from app.evidence.service import Evidence,MemoryRepository,Release,EvidenceService
from app.evidence.sql_repository import decoded
e=Evidence("fiction","edition","p1","Title","Synthetic body","https://example.invalid",1,None,None,"Author","https://example.invalid/license")
record={"source_key":e.source,"edition":e.edition,"locator":e.locator,"title":e.title,"passage":e.text,"canonical_url":e.url,"pdf_page":e.page,"doi":e.doi,"isbn":e.isbn,"attribution":e.attribution,"license_url":e.license_url,"item_id":e.id}
d=decoded(record,_reuse_snapshot_id=True)
assert d.id==e.id and d._verified_sql_id==e.id and d==e
assert decoded(record)._verified_sql_id is None
assert decoded(dict(record,passage="changed"),_reuse_snapshot_id=True) is None
assert decoded(dict(record,item_id="ev1_"+"0"*64),_reuse_snapshot_id=True) is None
assert replace(d,text="Changed").id!=d.id and replace(d,text="Changed")._verified_sql_id is None
try: d.text="changed"
except FrozenInstanceError: pass
else: raise AssertionError()
m=MemoryRepository((Release(d,frozenset({"allowed"}),True),))
s=EvidenceService(m,retrieval_mode="bm25")
assert s.search("denied","Synthetic")=={"results":[]}
m.replace(())
try: s.fetch("allowed",d.id)
except LookupError: pass
else: raise AssertionError()
"""
    subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=paths["B"],
        env={"PYTHONPATH": str(paths["B"] / "backend"), "PYTHONHASHSEED": "0"},
        check=True,
        capture_output=True,
    )


def rss(proc):
    return int(
        next(
            line
            for line in Path(f"/proc/{proc.pid}/status").read_text().splitlines()
            if line.startswith("VmHWM:")
        ).split()[1]
    )


def metrics(xs):
    return {
        "n": len(xs),
        "p50": round(median(xs), 3),
        "p95": round(sorted(xs)[math.ceil(0.95 * len(xs)) - 1], 3),
    }


def result_bytes(r):
    return r.model_dump_json(by_alias=True).encode()


async def exercise(origin, endpoint, tokens, evidence, n, owner):
    principal = f"p{n}"
    want = cap.expected(evidence, n)
    scoped = {"results": [evidence[0].listing()]}
    doc = evidence[0].document()
    doc["metadata"]["receipt_url"] = endpoint + "/receipts/" + evidence[0].id
    outcomes = {}
    samples = {k: [] for k in ("broad", "doi", "fetch", "concurrent")}

    async def invoke(client, kind, tool, args, expected, *, timed=False):
        start = time.perf_counter()
        r = await client.call_tool(tool, args)
        ms = (time.perf_counter() - start) * 1000
        assert not r.is_error and r.structured_content == expected
        digest = sha(result_bytes(r))
        if kind in outcomes:
            assert outcomes[kind] == digest
        else:
            outcomes[kind] = digest
        if timed:
            samples[kind].append(ms)
        return ms

    async with Client(
        endpoint,
        auth=cap.Bearer(origin, tokens[principal]),
        read_timeout_seconds=20,
        cache=None,
    ) as client:
        schema = sha(
            (await client.list_tools()).model_dump_json(by_alias=True).encode()
        )
        first = await invoke(client, "broad", "search", {"query": cap.QUERY}, want)
        await invoke(client, "broad", "search", {"query": cap.QUERY}, want)
        await invoke(client, "doi", "search", {"query": evidence[0].doi}, scoped)
        await invoke(client, "fetch", "fetch", {"id": evidence[0].id}, doc)
        for _ in range(20):
            await invoke(
                client, "broad", "search", {"query": cap.QUERY}, want, timed=True
            )
        for _ in range(20):
            await invoke(
                client, "doi", "search", {"query": evidence[0].doi}, scoped, timed=True
            )
        for _ in range(20):
            await invoke(
                client, "fetch", "fetch", {"id": evidence[0].id}, doc, timed=True
            )
        protocol = client.protocol_version
        hidden = await client.call_tool("fetch", {"id": evidence[-1].id})
        missing = await client.call_tool("fetch", {"id": "ev1_" + "0" * 64})
        assert (
            hidden.is_error
            and missing.is_error
            and result_bytes(hidden) == result_bytes(missing)
        )
        outcomes["hidden_fetch"] = sha(result_bytes(hidden))
        unknown = await client.call_tool("search", {"query": "10.5555/pfr-unknown-doi"})
        assert not unknown.is_error and unknown.structured_content == {"results": []}
        outcomes["empty_search"] = sha(result_bytes(unknown))
        key = evidence[0].id
        with owner.begin() as conn:
            conn.execute(
                delete(grants).where(
                    grants.c.principal == principal, grants.c.item_id == key
                )
            )
        try:
            denied = await client.call_tool("fetch", {"id": key})
            r = await client.call_tool("search", {"query": evidence[0].doi})
            assert denied.is_error and result_bytes(denied) == result_bytes(hidden)
            assert not r.is_error and result_bytes(r) == result_bytes(unknown)
        finally:
            with owner.begin() as conn:
                conn.execute(insert(grants), {"principal": principal, "item_id": key})
        with owner.begin() as conn:
            conn.execute(
                update(papers)
                .where(papers.c.document_id == evidence[0].source)
                .values(content_hash="f" * 64)
            )
        try:
            denied = await client.call_tool("fetch", {"id": key})
            r = await client.call_tool("search", {"query": evidence[0].doi})
            assert denied.is_error and result_bytes(denied) == result_bytes(hidden)
            assert not r.is_error and result_bytes(r) == result_bytes(unknown)
        finally:
            with owner.begin() as conn:
                conn.execute(
                    update(papers)
                    .where(papers.c.document_id == evidence[0].source)
                    .values(content_hash=sha(evidence[0].source.encode()))
                )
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
        for _ in range(5):
            await asyncio.gather(
                *(
                    invoke(
                        c,
                        "concurrent",
                        "search",
                        {"query": cap.QUERY},
                        want,
                        timed=True,
                    )
                    for c in clients
                )
            )
    assert outcomes["concurrent"] == outcomes["broad"]
    for p, expected in (
        ("other", {"results": [evidence[-1].listing()]}),
        ("empty", {"results": []}),
    ):
        async with Client(
            endpoint,
            auth=cap.Bearer(origin, tokens[p]),
            read_timeout_seconds=20,
            cache=None,
        ) as c:
            result = await c.call_tool("search", {"query": evidence[-1].doi})
            assert not result.is_error and result.structured_content == expected
            outcomes[p] = sha(result_bytes(result))
    return {
        "schema_sha256": schema,
        "protocol": protocol,
        "result_sha256": outcomes,
        "first_broad_ms": first,
        "samples_ms": samples,
        "summary": {k: metrics(v) for k, v in samples.items()},
        "unexpected_errors": 0,
        "negative_controls_all_pass": True,
    }


def run(args):
    assert sha((HERE / "PROTOCOL.md").read_bytes()) == PROTOCOL
    captures = []
    with (
        tempfile.TemporaryDirectory(prefix="pfr2-", dir=args.scratch) as tmp,
        cap.pg_fixture.private_cluster(
            args.pg_bin.resolve(), args.scratch.resolve()
        ) as owner,
    ):
        root = Path(tmp)
        paths, diff, archive_sha = prepare(root)
        check_candidate(paths)
        evidence = cap.fill(owner)
        dsn = cap.reader_url(owner)
        original_popen = subprocess.Popen
        original_bind = socket.socket.bind
        for n in (500, 1687):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            for block, order in ((1, "AB"), (2, "BA")):
                for arm in order:
                    procs = []

                    def popen(command, *a, arm=arm, procs=procs, **kw):
                        assert command[1:3] == ["-m", "app.evidence.candidate_runtime"]
                        kw["env"]["PYTHONPATH"] = str(paths[arm] / "backend")
                        kw["env"]["PYTHONHASHSEED"] = "0"
                        kw["cwd"] = paths[arm]
                        proc = original_popen(command, *a, **kw)
                        procs.append(proc)
                        return proc

                    def bind(sock, address, port=port):
                        if address == ("127.0.0.1", 0):
                            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                            address = ("127.0.0.1", port)
                        return original_bind(sock, address)

                    with (
                        patch.object(cap.subprocess, "Popen", popen),
                        patch.object(socket.socket, "bind", bind),
                        cap.candidate(dsn, None if n == 500 else 2000, root) as (
                            origin,
                            endpoint,
                            tokens,
                        ),
                    ):
                        assert origin == f"http://127.0.0.1:{port}"
                        row = asyncio.run(
                            exercise(origin, endpoint, tokens, evidence, n, owner)
                        )
                        row["server_peak_rss_kib"] = rss(procs[0])
                    assert procs[0].poll() is not None
                    row.update(n=n, arm=arm, block=block)
                    captures.append(row)
        result = {
            "protocol_sha256": PROTOCOL,
            "baseline_commit": BASE,
            "backend_archive_sha256": archive_sha,
            "candidate_diff_sha256": sha(diff.encode()),
            "candidate_immutable_integrity_test": True,
            "captures": captures,
            "private_cluster_stopped": True,
            "model_calls": 0,
            "external_calls": 0,
        }
        args.diff.write_text(diff)
    comparisons = []
    for n in (500, 1687):
        arms = {a: [r for r in captures if r["n"] == n and r["arm"] == a] for a in "AB"}
        assert len(arms["A"]) == len(arms["B"]) == 2
        assert all(
            x["result_sha256"] == arms["A"][0]["result_sha256"]
            and x["schema_sha256"] == arms["A"][0]["schema_sha256"]
            for x in arms["A"] + arms["B"]
        )
        pooled = {
            a: {
                k: metrics([v for r in rows for v in r["samples_ms"][k]])
                for k in ("broad", "doi", "fetch", "concurrent")
            }
            for a, rows in arms.items()
        }
        pct = {
            k: {
                m: round(100 * (pooled["B"][k][m] / pooled["A"][k][m] - 1), 3)
                for m in ("p50", "p95")
            }
            for k in pooled["A"]
        }
        peaks = {
            a: max(r["server_peak_rss_kib"] for r in rows) for a, rows in arms.items()
        }
        rss_pct = round(100 * (peaks["B"] / peaks["A"] - 1), 3)
        gate = (
            pct["broad"]["p50"] <= -10
            and all(v["p95"] <= 5 for v in pct.values())
            and rss_pct <= 5
        )
        comparisons.append(
            {
                "n": n,
                "pooled": pooled,
                "percent_change_candidate_vs_baseline": pct,
                "peak_rss_kib": peaks,
                "rss_percent_change": rss_pct,
                "all_response_bytes_identical": True,
                "gate_pass": gate,
            }
        )
    result["comparisons"] = comparisons
    result["overall_gate_pass"] = all(x["gate_pass"] for x in comparisons)
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for flag in ("pg-bin", "scratch", "out", "diff"):
        p.add_argument("--" + flag, type=Path, required=True)
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - safe fixed error, no SQL or private body
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"PFR2 failed {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
