"""Offline actual CLI and official SDK smoke; only metadata receipts survive."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("prepare.py")


async def probe(pack, receipts):
    calls = 0
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "app.evidence.stdio_pack",
            "--pack",
            str(pack),
            "--principal",
            "trial",
        ],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "backend")},
    )
    async with Client(params, read_timeout_seconds=10) as client:
        for row in receipts:
            r = await client.call_tool("search", {"query": row["doi"]})
            calls += 1
            assert not r.is_error
            assert [item["id"] for item in r.structured_content["results"]] == [
                row["evidence_id"]
            ]
            r = await client.call_tool("fetch", {"id": row["evidence_id"]})
            calls += 1
            assert not r.is_error
            assert (
                sha256(r.structured_content["text"].encode()).hexdigest()
                == row["excerpt_sha256"]
            )
        r = await client.call_tool("search", {"query": "10.5555/no-such-source"})
        calls += 1
        assert not r.is_error and r.structured_content == {"results": []}
    return calls


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agra-pdf", type=Path, required=True)
    p.add_argument("--training-pdf", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    a = p.parse_args()
    command = [
        sys.executable,
        str(SCRIPT),
        "--agra-pdf",
        str(a.agra_pdf.resolve()),
        "--training-pdf",
        str(a.training_pdf.resolve()),
        "--principal",
        "trial",
    ]

    def call(args, cmd=command):
        return subprocess.run(
            cmd + args,
            capture_output=True,
            text=True,
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": str(ROOT / "backend")},
            check=False,
        )

    with tempfile.TemporaryDirectory(prefix="ecargo-approved-paper-trial-") as tmp:
        folder = Path(tmp)
        dest = folder / "approved.json"
        dry = call(["--dry-run"])
        assert dry.returncode == 0 and not list(folder.iterdir())
        expected = json.loads(dry.stdout)
        assert not expected["external_transfer_reviewed"]
        assert all("text" not in r for r in expected["passages"])
        assert call(["--output", str(dest)]).returncode != 0 and not dest.exists()
        wrong = list(command)
        wrong[wrong.index("--agra-pdf") + 1] = str(a.training_pdf.resolve())
        assert (
            call(
                ["--output", str(dest), "--reviewed-external-transfer"], wrong
            ).returncode
            != 0
        )
        assert not dest.exists()
        written = call(["--output", str(dest), "--reviewed-external-transfer"])
        assert written.returncode == 0
        result = json.loads(written.stdout)
        before = dest.read_bytes()
        assert (
            call(["--output", str(dest), "--reviewed-external-transfer"]).returncode
            != 0
        )
        assert before == dest.read_bytes()
        if os.name == "posix":
            assert dest.stat().st_mode & 0o777 == 0o600
        calls = asyncio.run(probe(dest, result["passages"]))
        dest.unlink()
        assert not list(folder.iterdir())
    receipt = {
        **result,
        "sdk_tool_calls": calls,
        "dry_run_no_write_no_body": True,
        "missing_review_denied": True,
        "wrong_edition_denied": True,
        "existing_output_unchanged": True,
        "temporary_pack_deleted": True,
        "network": False,
        "platform": sys.platform,
    }
    a.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
