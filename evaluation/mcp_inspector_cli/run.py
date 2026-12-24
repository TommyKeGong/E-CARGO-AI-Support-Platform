"""Exercise official Inspector CLI-only against the fictional stdio pack."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SAMPLE = ROOT / "evaluation/mcp_stdio_pack/sample.json"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt", required=True, type=Path)
    a = p.parse_args()
    pkg = HERE / "node_modules/@modelcontextprotocol/inspector/package.json"
    data = json.loads(pkg.read_text())
    assert data["version"] == "2.20.0"
    node = shutil.which("node")
    assert node
    entry = pkg.parent / data["bin"]["mcp-inspector"]
    assert entry.is_file()
    with tempfile.TemporaryDirectory(prefix="ecargo-inspector-cli-") as temp:
        folder = Path(temp)
        pack_path = folder / "fiction.json"
        pack = json.loads(SAMPLE.read_text())
        pack_path.write_text(json.dumps(pack), encoding="utf-8")
        if os.name == "posix":
            pack_path.chmod(0o600)
        config = folder / "config.json"
        config.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "fiction": {
                            "type": "stdio",
                            "command": sys.executable,
                            "args": [
                                "-m",
                                "app.evidence.stdio_pack",
                                "--pack",
                                str(pack_path),
                                "--principal",
                                pack["principal"],
                            ],
                            "env": {"PYTHONPATH": str(ROOT / "backend")},
                            "cwd": str(ROOT),
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        # Temporary home avoids user configuration, authentication or credentials.
        safe = {
            "PATH": os.defpath + os.pathsep + str(Path(node).parent),
            "HOME": temp,
            "USERPROFILE": temp,
            "XDG_CONFIG_HOME": temp,
            "XDG_DATA_HOME": temp,
            "XDG_CACHE_HOME": temp,
            "TMPDIR": temp,
            "CI": "true",
            "NO_COLOR": "1",
        }
        calls = []

        def call(method, era="legacy", tool=None, params=None, error=False):
            outfile = folder / "result.json"
            outfile.unlink(missing_ok=True)
            argv = [
                node,
                str(entry),
                "--cli",
                "--config",
                str(config),
                "--server",
                "fiction",
                "--protocol-era",
                era,
                "--method",
                method,
                "--format",
                "json",
                "--output",
                str(outfile),
            ]
            if tool:
                argv += ["--tool-name", tool, "--tool-args-json", json.dumps(params)]
            run = subprocess.run(
                argv,
                cwd=folder,
                env=safe,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            print("Inspector result", method, era, run.returncode)
            if not outfile.exists():
                # Synthetic fixture only; print diagnostic category without paths or process environment.
                raise RuntimeError(
                    "CLI did not emit output; see Inspector version/setup"
                )
            result = json.loads(outfile.read_text())
            # v2 may enclose payload in .result.
            result = result.get("result", result)
            calls.append(
                {
                    "method": method,
                    "tool": tool,
                    "era": era,
                    "returncode": run.returncode,
                    "is_error": bool(result.get("isError")),
                }
            )
            if error:
                assert result.get("isError") or run.returncode != 0
            else:
                assert run.returncode == 0 and not result.get("isError")
            return result

        listed = call("tools/list")
        assert {row["name"] for row in listed["tools"]} == {"search", "fetch"}
        first, other = pack["items"]
        doi = pack["sources"][0]["doi"]

        def payload(result):
            structured = result.get("structuredContent")
            assert structured is not None
            if result.get("content"):
                assert json.loads(result["content"][0]["text"]) == structured
            return structured

        found = payload(call("tools/call", tool="search", params={"query": doi}))
        assert [r["id"] for r in found["results"]] == [first["id"]]
        fetched = payload(call("tools/call", tool="fetch", params={"id": first["id"]}))
        assert fetched["text"] == first["text"]
        assert payload(
            call("tools/call", tool="search", params={"query": "10.5555/unknown"})
        ) == {"results": []}
        first["external_transfer"] = False
        pack_path.write_text(json.dumps(pack), encoding="utf-8")
        assert payload(call("tools/call", tool="search", params={"query": doi})) == {
            "results": []
        }
        call("tools/call", tool="fetch", params={"id": first["id"]}, error=True)
        assert (
            payload(call("tools/call", tool="fetch", params={"id": other["id"]}))[
                "text"
            ]
            == other["text"]
        )
        modern = call("tools/list", era="modern")
        assert {row["name"] for row in modern["tools"]} == {"search", "fetch"}
        modern_search = payload(
            call(
                "tools/call",
                era="modern",
                tool="search",
                params={"query": pack["sources"][1]["doi"]},
            )
        )
        assert [r["id"] for r in modern_search["results"]] == [other["id"]]
        assert (
            payload(
                call(
                    "tools/call", era="modern", tool="fetch", params={"id": other["id"]}
                )
            )["text"]
            == other["text"]
        )
        receipt = {
            "official_inspector_version": data["version"],
            "transport": "stdio",
            "calls": calls,
            "separate_process_per_call": True,
            "negotiated_numeric_protocol_version": "not exposed by these CLI method outputs",
            "revocation_between_invocations": True,
            "structured_and_text": True,
            "fixture": "fictional-only",
            "model_provider_calls": 0,
            "commercial_host_used": False,
            "gui_launched": False,
            "network_listener_requested": False,
            "platform": sys.platform,
        }
    a.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
