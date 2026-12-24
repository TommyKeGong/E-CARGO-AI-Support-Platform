"""Synthetic official-MCP stdio search/fetch smoke. Reports no evidence content."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.types import LATEST_PROTOCOL_VERSION


def commands(root, sample=None, principal=None):
    args = ["-B", "-m", "app.evidence.stdio_pack"]
    if sample is not None:
        args += ["--pack", str(sample)]
    if principal is not None:
        args += ["--principal", principal]
    env = {
        "PYTHONPATH": str(root / "backend"),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return args, env


def raw_stdout_probe(root, sample, principal):
    """A separate raw stdio handshake rejects any non-JSON-RPC stdout line."""
    args, small_env = commands(root, sample, principal)
    # Do not forward arbitrary credentials to the echo-free stdio fixture.
    keep = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(small_env)
    proc = subprocess.Popen(
        [sys.executable, *args],
        cwd=root,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )
    lines = queue.Queue()
    parsed = []

    def collect():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()

    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def parse(line):
        if line is None:
            raise ValueError("Unexpected stdio EOF")
        x = json.loads(line)
        if not isinstance(x, dict) or x.get("jsonrpc") != "2.0":
            raise ValueError("Non-protocol stdout")
        parsed.append(x)
        return x

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": LATEST_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "portable-smoke", "version": "1"},
                },
            }
        )
        obj = parse(lines.get(timeout=20))
        if obj.get("id") != 1 or "result" not in obj:
            raise ValueError("Invalid initialize response")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        # Permit JSON-RPC notifications, but no non-JSON chatter.
        for _ in range(10):
            obj = parse(lines.get(timeout=20))
            if obj.get("id") == 2:
                if "result" not in obj:
                    raise ValueError("Invalid tools/list response")
                break
        else:
            raise ValueError("No tools/list response")
    finally:
        proc.stdin.close()
        try:
            rc = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise ValueError("Stdio server failed to exit")
        reader.join(timeout=5)
    # Drain after EOF: reject trailing non-protocol output too.
    while not lines.empty():
        line = lines.get_nowait()
        if line is not None:
            parse(line)
    if rc != 0:
        raise ValueError("Stdio server failed")
    return len(parsed)


async def official_probe(root, sample, pack):
    sources = {(s["source"], s["edition"]): s for s in pack["sources"]}
    permitted = {
        i["id"]: i
        for i in pack["items"]
        if i["external_transfer"]
        and sources[(i["source"], i["edition"])]["external_transfer"]
    }
    withheld = {i["id"] for i in pack["items"] if i["id"] not in permitted}
    if not permitted:
        raise ValueError("Synthetic pack must have an approved item")
    first = next(iter(permitted.values()))
    source = sources[(first["source"], first["edition"])]
    query = source.get("doi") or source["title"]
    principal = pack["principal"]
    calls = 0
    args, env = commands(root, sample, principal)
    async with Client(
        StdioServerParameters(command=sys.executable, args=args, env=env, cwd=root),
        read_timeout_seconds=20,
    ) as c:
        toolset = await c.list_tools()
        calls += 1
        if {t.name for t in toolset.tools} != {"search", "fetch"}:
            raise ValueError("Unexpected tool surface")
        r = await c.call_tool("search", {"query": query})
        calls += 1
        if r.is_error:
            raise ValueError("Synthetic search failed")
        ids = [x["id"] for x in r.structured_content["results"]]
        if (
            not ids
            or len(ids) > 5
            or len(ids) != len(set(ids))
            or any(i not in permitted for i in ids)
        ):
            raise ValueError("Scoped search mismatch")
        trailing = await c.call_tool("search", {"query": f"What about {query}?"})
        calls += 1
        if (
            trailing.is_error
            or [row["id"] for row in trailing.structured_content["results"]] != ids
        ):
            raise ValueError("Terminal punctuation changed a synthetic DOI result")
        two = await c.call_tool(
            "search", {"query": f"Compare {query} and 10.99999/portable-absent-probe"}
        )
        calls += 1
        if not two.is_error or not any(
            "Use separate search and fetch calls" in getattr(block, "text", "")
            for block in two.content
        ):
            raise ValueError("Multi-source guidance was not returned")
        for key in ids:
            f = await c.call_tool("fetch", {"id": key})
            calls += 1
            if f.is_error:
                raise ValueError("Authorized fetch failed")
            doc = f.structured_content
            if (
                doc["id"] != key
                or hashlib.sha256(doc["text"].encode()).hexdigest()
                != permitted[key]["text_sha256"]
            ):
                raise ValueError("Fetched text identity mismatch")
        for key in sorted(withheld | {"ev1_" + "f" * 64}):
            f = await c.call_tool("fetch", {"id": key})
            calls += 1
            if not f.is_error:
                raise ValueError("Denied item exposed")
        r = await c.call_tool("search", {"query": "10.99999/portable-absent-probe"})
        calls += 1
        if r.is_error or r.structured_content != {"results": []}:
            raise ValueError("Unknown source was not empty")
        r = await c.call_tool("search", {"query": "x" * 513})
        calls += 1
        if not r.is_error:
            raise ValueError("Overlong query accepted")
    # File-free empty mode: independent local process, no implicit corpus.
    args, env = commands(root)
    async with Client(
        StdioServerParameters(command=sys.executable, args=args, env=env, cwd=root),
        read_timeout_seconds=20,
    ) as c:
        r = await c.call_tool("search", {"query": query})
        calls += 1
        if r.is_error or r.structured_content != {"results": []}:
            raise ValueError("Empty startup loaded data")
    # Mutable copy outside package integrity tree. The source pack remains unchanged.
    with tempfile.TemporaryDirectory(prefix="kit-revoke-") as td:
        mutable = Path(td) / "mutable fixture.json"
        mutable.write_bytes(sample.read_bytes())
        args, env = commands(root, mutable, principal)
        async with Client(
            StdioServerParameters(command=sys.executable, args=args, env=env, cwd=root),
            read_timeout_seconds=20,
        ) as c:
            f = await c.call_tool("fetch", {"id": first["id"]})
            calls += 1
            if f.is_error:
                raise ValueError("Fixture pre-revocation fetch failed")
            changed = json.loads(mutable.read_bytes())
            for item in changed["items"]:
                if item["id"] == first["id"]:
                    item["external_transfer"] = False
            replacement = mutable.with_name("replacement.json")
            replacement.write_text(json.dumps(changed), encoding="utf-8")
            replacement.replace(mutable)
            f = await c.call_tool("fetch", {"id": first["id"]})
            calls += 1
            r = await c.call_tool("search", {"query": query})
            calls += 1
            if (
                not f.is_error
                or r.is_error
                or any(x["id"] == first["id"] for x in r.structured_content["results"])
            ):
                raise ValueError("Revoked evidence exposed")
        args, env = commands(root, mutable, "incorrect-principal")
        async with Client(
            StdioServerParameters(command=sys.executable, args=args, env=env, cwd=root),
            read_timeout_seconds=20,
        ) as c:
            r = await c.call_tool("search", {"query": query})
            calls += 1
            if r.is_error or r.structured_content != {"results": []}:
                raise ValueError("Incorrect principal saw evidence")
    return {
        "official_sdk_calls": calls,
        "authorized_search_listings": len(ids),
        "authorized_fetch_hashes_verified": len(ids),
        "denied_ids_checked": len(withheld) + 1,
        "empty_startup": True,
        "unknown_doi_empty": True,
        "literal_first_punctuation": True,
        "multiple_sources_actionable": True,
        "overlong_rejected": True,
        "revocation_rechecked": True,
        "incorrect_principal_empty": True,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    a = p.parse_args()
    try:
        if sys.version_info[:2] != (3, 12) or sys.prefix == sys.base_prefix:
            raise ValueError("Dedicated Python 3.12 venv required")
        root = a.root.resolve()
        sample = root / "sample" / "synthetic.json"
        data = sample.read_bytes()
        pack = json.loads(data)
        if (
            pack["schema"] != "ecargo-stdio-pack-v1"
            or pack["principal"] != "local-demo"
        ):
            raise ValueError("Only the bundled synthetic fixture is accepted")
        result = asyncio.run(official_probe(root, sample, pack))
        result["raw_stdout_jsonrpc_messages"] = raw_stdout_probe(
            root, sample, pack["principal"]
        )
        result.update(
            {
                "status": "passed",
                "platform": sys.platform,
                "python": ".".join(map(str, sys.version_info[:3])),
                "mcp": importlib.metadata.version("mcp"),
                "synthetic_sample_sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        print(json.dumps(result, sort_keys=True))
    # SDK transport errors can nest arbitrary failures and payloads in ExceptionGroup.
    # Return a failing exit status and only its type, never protocol text or traceback.
    except Exception as ex:  # noqa: BLE001
        print(
            json.dumps({"status": "failed", "error_type": type(ex).__name__}),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
