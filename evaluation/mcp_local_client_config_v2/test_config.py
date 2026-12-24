"""Actual installed CCD2 output/dual SDK stdio; synthetic fixtures only."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/print_mcp_local_config_v2.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cwd, *args):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


def module():
    spec = importlib.util.spec_from_file_location("ccd2_test", SCRIPT)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


async def smoke(core, cwd, expected):
    rows = []
    for kind, mode, protocol in (
        ("initialize", "legacy", "2025-11-25"),
        ("discover", "auto", "2026-07-28"),
    ):
        params = StdioServerParameters(
            command=core["command"], args=core["args"], cwd=str(cwd)
        )
        async with Client(params, mode=mode, read_timeout_seconds=15) as client:
            assert client.protocol_version == protocol
            assert (
                "initialize" if client.session.initialize_result else "discover"
            ) == kind
            assert client.server_info.version == expected
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert {
                name: set(t.input_schema["properties"]) for name, t in tools.items()
            } == {"search": {"query"}, "fetch": {"id"}}
            result = await client.call_tool(
                "search", {"query": "10.5555/fictional-alder"}
            )
            assert (
                not result.is_error and len(result.structured_content["results"]) == 1
            )
            ref = result.structured_content["results"][0]
            got = await client.call_tool("fetch", {"id": ref["id"]})
            assert (
                not got.is_error
                and got.structured_content["id"] == ref["id"]
                and got.structured_content["text"]
            )
            rows.append(
                {
                    "handshake": kind,
                    "protocol": protocol,
                    "server_version": expected,
                    "search_fetch": True,
                }
            )
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    m = module()
    installed = version(m.DIST_NAME)
    expected = m.NEW if installed == m.NEW else "0.1.0"
    assert installed in m.WHEEL_HASHES
    h = m.configured_helper(installed)
    with tempfile.TemporaryDirectory(prefix="ccd2 fixture space ") as loc:
        tmp = Path(loc)
        result = invoke(tmp, "--format", "core")
        assert result.returncode == 0 and not result.stderr
        core = json.loads(result.stdout)
        wrapped = invoke(tmp)
        assert wrapped.returncode == 0 and json.loads(wrapped.stdout) == {
            "mcpServers": {"ecargo-evidence-local": core}
        }
        assert core["args"][:4] == [
            "-I",
            "-B",
            "-m",
            "ecargo_evidence_local.stdio_pack",
        ]
        assert core["args"][-2:] == ["--principal", "local-demo"]
        fixture = Path(core["args"][5])
        assert sha(fixture) == h.PACKAGE_PINS["synthetic.json"]
        observed = asyncio.run(smoke(core, tmp, expected))
        eof = subprocess.run(
            [core["command"], *core["args"]],
            cwd=tmp,
            input=b"",
            capture_output=True,
            timeout=20,
            check=False,
        )
        assert eof.returncode == 0 and not eof.stdout
        unknown = invoke(tmp, "--pack", "/not-opened")
        assert (
            unknown.returncode == 2
            and not unknown.stdout
            and "/not-opened" not in unknown.stderr
        )
        # Disposable exact package/metadata copies only: no installed file mutation.
        site = tmp / "fake"
        actual = fixture.parent.parent
        for folder, pins in (
            (h.PACKAGE, h.PACKAGE_PINS),
            (h.DIST, {**h.DIST_PINS, "INSTALLER": "", "RECORD": ""}),
        ):
            for member in pins:
                target = site / folder / member
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(actual / folder / member, target)
        assert h.verify_installation(site) == site / h.PACKAGE / "synthetic.json"
        rejected = 0

        def reject():
            nonlocal rejected
            try:
                h.verify_installation(site)
            except (ValueError, OSError):
                rejected += 1
            else:
                raise AssertionError("unreviewed installation accepted")

        sample = site / h.PACKAGE / "synthetic.json"
        pristine = sample.read_bytes()
        sample.write_bytes(pristine + b" ")
        reject()
        sample.write_bytes(pristine)
        extra = site / h.PACKAGE / "unexpected.py"
        extra.write_text("# invented")
        reject()
        extra.unlink()
        (site / h.DIST / "RECORD").unlink()
        reject()
        shutil.rmtree(site / h.DIST)
        reject()  # Source-only copy is not a reviewed installed wheel.
        assert rejected == 4
        try:
            m.configured_helper("unknown")
        except ValueError:
            pass
        else:
            raise AssertionError("unknown version accepted")
        receipt = {
            "installed_version": installed,
            "wheel_sha256": m.WHEEL_HASHES[installed],
            "helper_sha256": sha(SCRIPT),
            "legacy_helper_sha256": m.LEGACY_SHA,
            "fixture_sha256": sha(fixture),
            "exact_13_members_record_verified": len(h.PACKAGE_PINS) + len(h.DIST_PINS)
            == 13,
            "formats_equal": True,
            "generated_argv_exact": True,
            "direct_eof_exit": 0,
            "unknown_corpus_option_rejected": True,
            "negative_installations": rejected,
            "unknown_version_rejected": True,
            "sdk_version": version("mcp"),
            "stdio_handshakes": observed,
            "synthetic_only": True,
            "host_config_access": False,
            "network_requests": 0,
            "model_calls": 0,
        }
        with args.out.open("x") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
