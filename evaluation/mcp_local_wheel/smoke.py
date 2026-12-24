"""Actual installed console-script stdio smoke; compare J2 on common synthetic behavior."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import importlib.resources
import importlib.util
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

PACKAGE = "ecargo_evidence_local"
DIST = "ecargo-evidence-local"
UNKNOWN = "ev1_" + "f" * 64


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic(path: Path, obj: dict) -> None:
    replacement = path.with_suffix(".tmp")
    replacement.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    if os.name == "posix":
        replacement.chmod(0o600)
    replacement.replace(path)


def params(console: Path, empty: Path, sample: Path | None, principal: str | None):
    args = []
    if sample is not None:
        args += ["--pack", str(sample)]
    if principal is not None:
        args += ["--principal", principal]
    return StdioServerParameters(
        command=str(console),
        args=args,
        cwd=empty,
        env={"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
    )


def old_params(j2: Path, empty: Path, sample: Path):
    # This intentionally uses the older source kit's existing launch convention only.
    return StdioServerParameters(
        command=sys.executable,
        args=[
            "-B",
            "-m",
            "app.evidence.stdio_pack",
            "--pack",
            str(sample),
            "--principal",
            "local-demo",
        ],
        cwd=empty,
        env={
            "PYTHONPATH": str(j2 / "backend"),
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )


def raw_probe(console: Path, cwd: Path, sample: Path) -> int:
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
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen(
        [str(console), "--pack", str(sample), "--principal", "local-demo"],
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )
    lines: queue.Queue = queue.Queue()

    def read():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()

    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    count = 0

    def parse(line):
        nonlocal count
        if line is None:
            raise ValueError("Unexpected EOF")
        result = json.loads(line)
        if not isinstance(result, dict) or result.get("jsonrpc") != "2.0":
            raise ValueError("Non JSON-RPC stdout")
        count += 1
        return result

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": LATEST_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "wheel-smoke", "version": "1"},
                },
            }
        )
        init = parse(lines.get(timeout=20))
        if init.get("id") != 1 or "result" not in init:
            raise ValueError("Initialize failed")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        for _ in range(10):
            r = parse(lines.get(timeout=20))
            if r.get("id") == 2:
                if "result" not in r:
                    raise ValueError("Tools discovery failed")
                break
        else:
            raise ValueError("No tool listing")
    finally:
        proc.stdin.close()
        try:
            rc = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise ValueError("Console failed to exit on EOF") from None
        reader.join(timeout=5)
    while not lines.empty():
        line = lines.get_nowait()
        if line is not None:
            parse(line)
    if rc != 0:
        raise ValueError("Console EOF failed")
    return count


async def comparable(p, pack):
    result = []
    async with Client(p, read_timeout_seconds=20) as c:
        toolset = await c.list_tools()
        shape = sorted(
            (t.name, t.input_schema, t.annotations.read_only_hint)
            for t in toolset.tools
        )
        if {t[0] for t in shape} != {"search", "fetch"} or not all(t[2] for t in shape):
            raise ValueError("Unexpected tool surface")
        result.append(shape)
        for query in [
            "amber",
            pack["sources"][0]["doi"],
            "10.99999/wheel-absent-probe",
        ]:
            r = await c.call_tool("search", {"query": query})
            if r.is_error:
                raise ValueError("Comparable search failed")
            result.append(r.structured_content)
        for item in pack["items"]:
            r = await c.call_tool("fetch", {"id": item["id"]})
            if (
                r.is_error
                or digest(r.structured_content["text"].encode()) != item["text_sha256"]
            ):
                raise ValueError("Comparable fetch failed")
            result.append(r.structured_content)
        r = await c.call_tool("fetch", {"id": UNKNOWN})
        if not r.is_error:
            raise ValueError("Unknown fetch exposed")
        result.append({"denied": True})
    # No result text persisted; return in memory only for exact comparison.
    return result


async def main_sdk(console: Path, cwd: Path, sample: Path, pack: dict, j2: Path | None):
    principal = pack["principal"]
    # Six common search/fetch calls plus one tool discovery.
    current = await comparable(params(console, cwd, sample, principal), pack)
    expected = [p["id"] for p in pack["items"]]
    if [r["id"] for r in current[1]["results"]] != [expected[0]] or current[3] != {
        "results": []
    }:
        raise ValueError("Unexpected synthetic search")
    j2_equal = None
    old_calls = 0
    if j2 is not None:
        prior = await comparable(old_params(j2, cwd, sample), pack)
        old_calls = 7
        j2_equal = current == prior
        if not j2_equal:
            raise ValueError("Common J2/J4 contract differs")
    count = 7
    # Same-session authorization mutation, then an explicitly invalid principal and empty mode.
    async with Client(
        params(console, cwd, sample, principal), read_timeout_seconds=20
    ) as c:
        item = pack["items"][0]
        f = await c.call_tool("fetch", {"id": item["id"]})
        count += 1
        if f.is_error:
            raise ValueError("Pre-revocation fetch failed")
        mutated = json.loads(json.dumps(pack))
        mutated["items"][0]["external_transfer"] = False
        atomic(sample, mutated)
        f = await c.call_tool("fetch", {"id": item["id"]})
        count += 1
        r = await c.call_tool("search", {"query": pack["sources"][0]["doi"]})
        count += 1
        remaining = await c.call_tool("fetch", {"id": pack["items"][1]["id"]})
        count += 1
        overlong = await c.call_tool("search", {"query": "x" * 513})
        count += 1
        if (
            not f.is_error
            or r.is_error
            or r.structured_content != {"results": []}
            or remaining.is_error
            or not overlong.is_error
        ):
            raise ValueError("Revocation or input guard failed")
    async with Client(
        params(console, cwd, sample, "not-authorized"), read_timeout_seconds=20
    ) as c:
        r = await c.call_tool("search", {"query": "amber"})
        count += 1
        if r.is_error or r.structured_content != {"results": []}:
            raise ValueError("Incorrect principal saw evidence")
    async with Client(params(console, cwd, None, None), read_timeout_seconds=20) as c:
        r = await c.call_tool("search", {"query": "amber"})
        count += 1
        if r.is_error or r.structured_content != {"results": []}:
            raise ValueError("Empty configuration acquired evidence")
    atomic(sample, pack)
    return {
        "wheel_sdk_calls": count,
        "j2_sdk_calls": old_calls,
        "j2_common_contract_exact": j2_equal,
        "authorized_fetch_hashes_verified": len(pack["items"]),
        "unknown_id_denied": True,
        "unknown_doi_empty": True,
        "revocation_rechecked": True,
        "other_item_preserved": True,
        "incorrect_principal_empty": True,
        "overlong_rejected": True,
        "empty_mode": True,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--j2-kit",
        type=Path,
        help="Optional verified extracted J2 source-only kit comparison",
    )
    a = p.parse_args()
    try:
        if (
            sys.version_info[:2] != (3, 12)
            or sys.prefix == sys.base_prefix
            or os.environ.get("PYTHONPATH")
            or os.environ.get("PYTHONHOME")
        ):
            raise ValueError(
                "Clean Python 3.12 venv without source PYTHONPATH required"
            )
        if importlib.util.find_spec("app") is not None:
            raise ValueError("Generic top-level app namespace unexpectedly visible")
        installed = importlib.resources.files(PACKAGE)
        data = installed.joinpath("synthetic.json").read_bytes()
        manifest = json.loads(installed.joinpath("SOURCE_MANIFEST.json").read_bytes())
        if manifest["version"] != importlib.metadata.version(DIST):
            raise ValueError("Installed metadata/version mismatch")
        for file, record in manifest["files"].items():
            if (
                file.startswith(PACKAGE + "/")
                and digest(installed.joinpath(file.split("/", 1)[1]).read_bytes())
                != record["sha256"]
            ):
                raise ValueError("Installed source differs from manifest")
        pack = json.loads(data)
        if (
            pack["schema"] != "ecargo-stdio-pack-v1"
            or pack["principal"] != "local-demo"
        ):
            raise ValueError("Synthetic sample mismatch")
        console = Path(sys.executable).parent / (
            "ecargo-evidence-local.exe" if os.name == "nt" else "ecargo-evidence-local"
        )
        if not console.is_file():
            raise ValueError("Console script not installed")
        with tempfile.TemporaryDirectory(prefix="wheel-smoke-") as tmp:
            folder = Path(tmp)
            cwd = folder / "empty host working directory"
            cwd.mkdir()
            sample = folder / "synthetic pack.json"
            atomic(sample, pack)
            output = asyncio.run(
                main_sdk(
                    console, cwd, sample, pack, a.j2_kit.resolve() if a.j2_kit else None
                )
            )
            output["raw_stdout_jsonrpc_messages"] = raw_probe(console, cwd, sample)
            if any(cwd.iterdir()):
                raise ValueError("Host cwd mutated")
        output.update(
            status="passed",
            platform=sys.platform,
            python=".".join(map(str, sys.version_info[:3])),
            sdk=importlib.metadata.version("mcp"),
            version=manifest["version"],
            source_commit=manifest["source_commit"],
            no_source_pythonpath=True,
            no_generic_app=True,
            empty_cwd_unchanged=True,
            console_eof=True,
            synthetic_sample_sha256=digest(data),
        )
        print(json.dumps(output, sort_keys=True))
    # An SDK exception may include raw protocol payloads in nested ExceptionGroup.
    # Report failure status and type only instead of exposing payload/traceback.
    except Exception as ex:  # noqa: BLE001
        print(
            json.dumps({"status": "failed", "error_type": type(ex).__name__}),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
