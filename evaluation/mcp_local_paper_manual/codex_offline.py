"""Verify two approved local excerpts through Codex App Server on loopback-only Linux."""

import argparse
import asyncio
import json
import logging
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from manual import LICENSE, LocalDisplayRepository, approval, load, sha

NAME = "ecargo-local-reviewed"
QUERIES = (
    "How does adaptive group role assignment reduce project makespan?",
    "How does training support construction personnel growth?",
)


def serve(paths, receipts, confirmation):
    from ecargo_evidence_local.mcp_adapter import make_server
    from ecargo_evidence_local.service import EvidenceService

    repo = LocalDisplayRepository(paths, receipts, confirmation)
    server = make_server(
        EvidenceService(repo, retrieval_mode="bm25"), lambda: repo.capability
    )
    server.run(transport="stdio")


async def verify(codex, paths, evidence, receipts, directory):
    script = Path(__file__).resolve()
    worker = [
        "-B", str(script),
        "--agra-pdf", str(paths["agra"]), "--training-pdf", str(paths["training"]),
        "--stdio-worker", approval(receipts),
    ]
    proc = await asyncio.create_subprocess_exec(
        codex, "app-server", "--stdio",
        "-c", f"mcp_servers.{NAME}.command={json.dumps(sys.executable)}",
        "-c", f"mcp_servers.{NAME}.args={json.dumps(worker)}",
        "-c", f"mcp_servers.{NAME}.required=true",
        "-c", f'mcp_servers.{NAME}.enabled_tools=["search","fetch"]',
        "-c", "analytics.enabled=false",
        "-c", 'otel.exporter="none"',
        "-c", 'otel.trace_exporter="none"',
        "-c", 'otel.metrics_exporter="none"',
        "-c", "otel.tool_result.max_bytes=0",
        "-c", 'web_search="disabled"',
        "--disable", "apps", "--disable", "plugins", "--disable", "hooks",
        cwd=directory,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    request_id = 0

    async def send(message):
        proc.stdin.write((json.dumps(message) + "\n").encode())
        await proc.stdin.drain()

    async def call(method, params):
        nonlocal request_id
        request_id += 1
        await send({"id": request_id, "method": method, "params": params})
        while line := await proc.stdout.readline():
            event = json.loads(line)
            if event.get("id") == request_id:
                if "error" in event:
                    raise ValueError(f"{method} rejected by local App Server")
                return event["result"]
        raise ValueError(f"Local App Server closed during {method}")

    try:
        async with asyncio.timeout(50):
            await call("initialize", {
                "clientInfo": {"name": "ecargo_offline_paper_check", "version": "1"},
                "capabilities": {"experimentalApi": True},
            })
            await send({"method": "initialized"})
            thread = await call("thread/start", {
                "cwd": directory, "ephemeral": True,
                "sandbox": "read-only", "approvalPolicy": "never",
            })
            thread_id = thread["thread"]["id"]
            status = await call("mcpServerStatus/list", {"threadId": thread_id})
            server, = status["data"]
            assert server["name"] == NAME and server["runtimeStatus"] == "connected"
            tools = server["tools"]
            assert set(tools) == {"search", "fetch"}
            assert all(tool["annotations"]["readOnlyHint"] for tool in tools.values())

            async def tool(name, arguments):
                return await call("mcpServer/tool/call", {
                    "threadId": thread_id, "server": NAME, "tool": name, "arguments": arguments,
                })

            def data(result):
                assert not result.get("isError")
                return result["structuredContent"]

            for question, item, ref in zip(QUERIES, evidence, receipts, strict=True):
                hit = data(await tool("search", {"query": question}))["results"][0]
                assert (hit["id"], hit["title"], hit["url"]) == (item.id, item.title, item.url)
                fetched = data(await tool("fetch", {"id": hit["id"]}))
                meta = fetched["metadata"]
                assert all(fetched[key] == hit[key] for key in ("id", "title", "url"))
                assert sha(fetched["text"].encode()) == ref["excerpt_sha256"]
                assert meta["edition"] == ref["edition_sha256"]
                assert meta["locator"] == ref["locator"] and meta["pdf_page"] == 1
                assert meta["doi"] == ref["doi"] and meta["license_url"] == LICENSE
                assert meta["attribution"] == item.attribution
                ref["publisher_pdf"] = item.url
            missing = data(await tool("search", {"query": "10.5555/fictional-absent"}))
            assert missing["results"] == []
            denied = await tool("fetch", {"id": "ev1_" + "0" * 64})
            assert denied["isError"]
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except TimeoutError:
            proc.terminate()
            await proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agra-pdf", type=Path, required=True)
    parser.add_argument("--training-pdf", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--approve-local-only", action="store_true")
    mode.add_argument("--stdio-worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux" or {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.error("Run only inside an isolated Linux container with --network none.")
    if not __debug__:
        parser.error("The trial checks must be enabled.")
    logging.disable(logging.CRITICAL)
    paths = {"agra": args.agra_pdf, "training": args.training_pdf}
    try:
        evidence, receipts = load(paths)
        if args.stdio_worker is not None:
            serve(paths, receipts, args.stdio_worker)
            return 0
        codex = shutil.which("codex")
        if codex is None:
            raise ValueError("Codex CLI unavailable")
        version = subprocess.check_output([codex, "--version"], text=True, timeout=10).strip()
        with tempfile.TemporaryDirectory(prefix="ecargo-codex-offline-") as directory:
            asyncio.run(verify(codex, paths, evidence, receipts, directory))
        print(json.dumps({
            "codex": version,
            "only_loopback_interface": True,
            "tools": ["search", "fetch"],
            "tool_calls": 6,
            "unknown_doi_empty": True,
            "unknown_id_denied": True,
            "model_turns_started": 0,
            "passages": receipts,
        }, indent=2))
        return 0
    except (OSError, ValueError, AssertionError, KeyError, IndexError, subprocess.SubprocessError):
        print("Local Codex paper check failed; no excerpt displayed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
