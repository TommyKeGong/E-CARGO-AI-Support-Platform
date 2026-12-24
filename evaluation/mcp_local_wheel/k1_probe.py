"""Independent post-build K1 installed console probe; synthetic metadata-only receipt."""

from __future__ import annotations

import asyncio
import importlib.resources
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters


async def check():
    if sys.version_info[:2] != (3, 12) or sys.prefix == sys.base_prefix:
        raise ValueError("Independent Python 3.12 venv required")
    if os.environ.get("PYTHONPATH") or os.environ.get("PYTHONHOME"):
        raise ValueError("Source import environment refused")
    sample = importlib.resources.files("ecargo_evidence_local").joinpath(
        "synthetic.json"
    )
    doc = json.loads(sample.read_bytes())
    first, second = [s["doi"] for s in doc["sources"]]
    unknown = "10.99999/portable-absent-probe"
    console = Path(sys.executable).parent / (
        "ecargo-evidence-local.exe" if os.name == "nt" else "ecargo-evidence-local"
    )
    with tempfile.TemporaryDirectory(prefix="k1-wheel-host-") as td:
        cwd = Path(td)
        params = StdioServerParameters(
            command=str(console),
            args=["--pack", str(sample), "--principal", "local-demo"],
            cwd=cwd,
            env={"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        async with Client(params, read_timeout_seconds=20) as c:
            base = await c.call_tool("search", {"query": first})
            trailing = await c.call_tool("search", {"query": f"What about {first}?"})
            mixed = await c.call_tool(
                "search", {"query": f"Compare {first} and {unknown}"}
            )
            both = await c.call_tool(
                "search", {"query": f"Compare {first} and {second}"}
            )
            absent = await c.call_tool("search", {"query": unknown})
            guidance = "Use separate search and fetch calls for each explicit source identifier."
            flags = {
                "literal_first_punctuation": not base.is_error
                and not trailing.is_error
                and base.structured_content == trailing.structured_content
                and [r["id"] for r in base.structured_content["results"]]
                == [doc["items"][0]["id"]],
                "known_plus_unknown_rejected": mixed.is_error
                and any(guidance in getattr(b, "text", "") for b in mixed.content),
                "two_known_rejected": both.is_error
                and any(guidance in getattr(b, "text", "") for b in both.content),
                "unknown_scope_empty": not absent.is_error
                and absent.structured_content == {"results": []},
            }
        if any(cwd.iterdir()) or not all(flags.values()):
            raise ValueError("K1 behavior mismatch")
    return {"status": "passed", "official_sdk_calls": 5, **flags}


if __name__ == "__main__":
    # ExceptionGroup may contain protocol text. Fail without printing payload.
    try:
        print(json.dumps(asyncio.run(check()), sort_keys=True))
    except Exception as ex:  # noqa: BLE001
        print(
            json.dumps({"status": "failed", "error_type": type(ex).__name__}),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
