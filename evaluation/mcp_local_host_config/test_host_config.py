"""Round-trip exact fictional-only fragments through actual SDK stdio."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SCRIPT = SCRIPTS / "print_mcp_local_host_config.py"
SERVER = "ecargo-evidence-local"
VERSION = "1.0.0+git.73cf201762f6"
FIXTURE_SHA = "e0ab9a5cb3d80620b3097e929574a3a9b3f7d7215d57d24ae0aa9d5293b08973"
ALDER_ID = "ev1_87194db740e00fa4168600890b67dc1a963b1f805918066e7006cd35f7e63b24"
ALDER_SHA = "b4cd270d06075ba116639586ba50d6665309824cbda5f4d86b87a2bc09a73633"
FORMATS = ("codex", "copilot", "vscode-editor-legacy")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cwd, *args, script=SCRIPT):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="ascii",
        timeout=20,
        check=False,
    )


def module():
    spec = importlib.util.spec_from_file_location("host_config_test", SCRIPT)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def parse(target, fragment):
    if target == "codex":
        parsed = tomllib.loads(fragment)
        assert set(parsed) == {"mcp_servers"}
        assert set(parsed["mcp_servers"]) == {SERVER}
        core = parsed["mcp_servers"][SERVER]
    else:
        key = "mcpServers" if target == "copilot" else "servers"
        parsed = json.loads(fragment)
        assert set(parsed) == {key} and set(parsed[key]) == {SERVER}
        core = parsed[key][SERVER]
        assert core.pop("type") == "stdio"
        if target == "copilot":
            assert core.pop("tools") == ["search", "fetch"]
    assert set(core) == {"command", "args"}
    return core


def pure_controls(helper, core):
    roundtrips = 0
    for command, fixture in (
        (r"C:\User Name\虚构 Example😀\.venv\Scripts\python.exe",
         r"C:\User Name\虚构 Example😀\.venv\Lib\site-packages\fixture.json"),
        ('/tmp/fake "quote" \\ fictional/venv/bin/python',
         '/tmp/fake "quote" \\ fictional/fixture.json'),
        ("/tmp/plain/venv/bin/python", "/tmp/plain/fixture.json"),
    ):
        invented = {"command": command, "args": [*core["args"]]}
        invented["args"][5] = fixture
        for target in FORMATS:
            output = helper.render(invented, target)
            assert output.isascii()
            assert parse(target, output) == invented
            roundtrips += 1
    rejected = 0
    for invalid in ("", "$" + "{workspaceFolder}/python", "line\nbreak", "tab\tpath",
                    "del\u007f", "surrogate\ud800"):
        for target in FORMATS:
            try:
                helper.render({**core, "command": invalid}, target)
            except ValueError:
                rejected += 1
            else:
                raise AssertionError("Unsafe path accepted")
    for bad in ({**core, "env": {}}, {**core, "args": [*core["args"], "--foo"]},
                {**core, "args": [*core["args"][:7], "other-principal"]}):
        for target in FORMATS:
            try:
                helper.render(bad, target)
            except ValueError:
                rejected += 1
            else:
                raise AssertionError("Unexpected argv accepted")
    with patch.object(helper.metadata, "version", return_value="1.0.0+git.d2b119bb1884"):
        try:
            helper.core_config()
        except ValueError:
            rejected += 1
        else:
            raise AssertionError("Older release accepted")
    return roundtrips, rejected


async def smoke(target, core, cwd):
    sessions = []
    for kind, mode, protocol in (
        ("initialize", "legacy", "2025-11-25"),
        ("discover", "auto", "2026-07-28"),
    ):
        params = StdioServerParameters(
            command=core["command"], args=core["args"], cwd=str(cwd)
        )
        async with Client(params, mode=mode, read_timeout_seconds=15) as client:
            assert client.protocol_version == protocol
            assert ("initialize" if client.session.initialize_result else "discover") == kind
            assert client.server_info.version == VERSION
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert {
                name: set(t.input_schema["properties"]) for name, t in tools.items()
            } == {"search": {"query"}, "fetch": {"id"}}
            found = await client.call_tool("search", {"query": "amber"})
            assert not found.is_error and len(found.structured_content["results"]) == 1
            item = found.structured_content["results"][0]
            assert item["id"] == ALDER_ID
            got = await client.call_tool("fetch", {"id": item["id"]})
            assert not got.is_error and got.structured_content["id"] == ALDER_ID
            assert hashlib.sha256(got.structured_content["text"].encode("utf-8")).hexdigest() == ALDER_SHA
            unknown = await client.call_tool("search", {"query": "10.5555/fictional-absent"})
            assert not unknown.is_error and unknown.structured_content["results"] == []
            sessions.append(
                {"format": target, "handshake": kind, "protocol": protocol,
                 "server_version": VERSION, "tool_calls": 3,
                 "fixture_fetch_sha256": ALDER_SHA, "unknown_source_empty": True}
            )
    return sessions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    assert version(SERVER) == VERSION and version("mcp") == "2.4.1"
    helper = module()
    core = helper.core_config()
    assert sha(Path(core["args"][5])) == FIXTURE_SHA
    rounds, rejected = pure_controls(helper, core)
    with tempfile.TemporaryDirectory(prefix="host config fixture space ") as loc:
        tmp = Path(loc)
        rows = []
        for target in FORMATS:
            actual = invoke(tmp, "--format", target)
            assert actual.returncode == 0 and not actual.stderr
            parsed = parse(target, actual.stdout)
            assert parsed == core
            rows.extend(asyncio.run(smoke(target, parsed, tmp)))
        assert not list(tmp.iterdir())  # ordinary clients did not write cwd
        controls = 0
        for options in ((), ("--format", "unknown"), ("--format", "codex", "--pack", "not-opened")):
            failed = invoke(tmp, *options)
            assert failed.returncode == 2 and not failed.stdout and "not-opened" not in failed.stderr
            controls += 1
        for file in ("print_mcp_local_host_config.py", "print_mcp_local_config_v2.py",
                     "print_mcp_local_config.py"):
            shutil.copyfile(SCRIPTS / file, tmp / file)
        ccd2 = tmp / "print_mcp_local_config_v2.py"
        ccd2.write_bytes(ccd2.read_bytes() + b"\n")
        failed = invoke(tmp, "--format", "codex", script=tmp / SCRIPT.name)
        assert failed.returncode == 1 and not failed.stdout
        controls += 1
        shutil.copyfile(SCRIPTS / ccd2.name, ccd2)
        ccd1 = tmp / "print_mcp_local_config.py"
        ccd1.write_bytes(ccd1.read_bytes() + b"\n")
        failed = invoke(tmp, "--format", "codex", script=tmp / SCRIPT.name)
        assert failed.returncode == 1 and not failed.stdout
        controls += 1
        receipt = {
            "platform": sys.platform, "python": platform.python_version(),
            "version": VERSION, "mcp_sdk": version("mcp"),
            "wheel_sha256": "4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773",
            "helper_sha256": sha(SCRIPT), "fixture_sha256": FIXTURE_SHA,
            "live_formats": len(FORMATS), "pure_roundtrip_cases": rounds,
            "pure_rejections": rejected, "actual_cli_negative_cases": controls,
            "actual_stdio_sessions": len(rows), "actual_list_tools": len(rows),
            "actual_tool_calls": sum(row["tool_calls"] for row in rows),
            "empty_cwd_unchanged": True, "sessions": rows, "synthetic_only": True,
            "host_configuration_read_or_written": False, "commercial_host_launched": False,
            "model_calls": 0,
        }
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(receipt, out, indent=2)
        out.write("\n")
    print("Verified three literal formats, six real SDK stdio sessions and 18 tools.")


if __name__ == "__main__":
    main()
