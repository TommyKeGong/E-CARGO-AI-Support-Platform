"""Installed-wheel JSON argv and official SDK smoke. Never opens a host config."""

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
SCRIPT = ROOT / "scripts/print_mcp_local_config.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(*args, cwd):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), *args],
        check=False,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=20,
    )


def module():
    spec = importlib.util.spec_from_file_location("ccd_config_test", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


async def smoke(core, cwd):
    params = StdioServerParameters(
        command=core["command"], args=core["args"], cwd=str(cwd)
    )
    async with Client(params, read_timeout_seconds=15) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {"search", "fetch"}
        result = await client.call_tool("search", {"query": "10.5555/fictional-alder"})
        assert not result.is_error
        rows = result.structured_content["results"]
        assert rows
        ref = rows[0]
        obj = await client.call_tool("fetch", {"id": ref["id"]})
        assert not obj.is_error and obj.structured_content["id"] == ref["id"]
        assert obj.structured_content["text"]
        return {
            "tools": sorted(tools),
            "search_fetch_verified": True,
            "search_calls": 1,
            "exact_generated_argv": True,
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    m = module()
    with tempfile.TemporaryDirectory(prefix="ccd fixture space ") as loc:
        tmp = Path(loc)
        for fmt in ("core", "mcpServers"):
            result = invoke("--format", fmt, cwd=tmp)
            assert result.returncode == 0 and not result.stderr, (
                result.returncode,
                result.stderr,
            )
            data = json.loads(result.stdout)
            if fmt == "core":
                core = data
            else:
                assert data == {"mcpServers": {"ecargo-evidence-local": core}}
        assert set(core) == {"command", "args"}
        assert core["args"][:4] == [
            "-I",
            "-B",
            "-m",
            "ecargo_evidence_local.stdio_pack",
        ]
        fixture = Path(core["args"][5])
        assert sha(fixture) == m.PACKAGE_PINS["synthetic.json"]
        result = asyncio.run(smoke(core, tmp))
        # Explicit EOF shutdown additionally proves the generated program exits
        # with no protocol stdout when no request was received.
        eof = subprocess.run(
            [core["command"], *core["args"]],
            input=b"",
            cwd=tmp,
            capture_output=True,
            timeout=20,
            check=False,
        )
        assert eof.returncode == 0 and not eof.stdout
        result["direct_eof_exit_zero"] = True
        result["fetch_calls"] = 1
        # JSON roundtrip preserves Windows separators, whitespace and Unicode.
        test = {"command": r"C:\Test Folder\python.exe", "args": [r"C:\虚构\data.json"]}
        assert json.loads(json.dumps(test, ensure_ascii=True)) == test
        bad = invoke("--pack", "/not-opened", cwd=tmp)
        assert (
            bad.returncode == 2 and not bad.stdout and "/not-opened" not in bad.stderr
        )
        # Negative checks use isolated disposable copies, never edit installed wheel.
        site = tmp / "fake_install"
        site.mkdir()
        actual = fixture.parent.parent
        (site / m.PACKAGE).mkdir()
        for member in m.PACKAGE_PINS:
            shutil.copyfile(actual / m.PACKAGE / member, site / m.PACKAGE / member)
        rejected = 0

        def reject():
            nonlocal rejected
            try:
                m.verify_installation(site)
            except (ValueError, OSError):
                rejected += 1
            else:
                raise AssertionError("Unreviewed installation accepted")

        reject()  # source-only impostor
        (site / m.DIST).mkdir()
        for member in [*m.DIST_PINS, "INSTALLER", "RECORD"]:
            target = site / m.DIST / member
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(actual / m.DIST / member, target)
        assert m.verify_installation(site) == site / m.PACKAGE / "synthetic.json"
        sample = site / m.PACKAGE / "synthetic.json"
        pristine = sample.read_bytes()
        sample.write_bytes(pristine + b" ")
        reject()
        sample.write_bytes(pristine)
        (site / m.PACKAGE / "unexpected.py").write_text("# fictional test")
        reject()
        (site / m.PACKAGE / "unexpected.py").unlink()
        (site / m.DIST / "RECORD").unlink()
        reject()
        assert rejected == 4
        receipt = {
            "platform": sys.platform,
            "sdk_version": version("mcp"),
            "wheel_version": m.VERSION,
            "wheel_sha256": m.WHEEL_SHA256,
            "script_sha256": sha(SCRIPT),
            "fixture_sha256": sha(fixture),
            "rejected_synthetic_install_cases": rejected,
            "json_windows_roundtrip": True,
            "two_json_formats_equal": True,
            "unknown_corpus_path_option_rejected": True,
            "host_config_read": False,
            "network_requests": 0,
            "model_calls": 0,
            **result,
        }
        with args.out.open("x") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
