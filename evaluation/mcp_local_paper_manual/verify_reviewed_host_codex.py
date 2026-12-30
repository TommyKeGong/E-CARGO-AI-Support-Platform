"""One explicitly opted-in ChatGPT-account Codex model turn on fictional-only MCP."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from reviewed_host_stdio import FORBIDDEN_ENV, ReviewedHostRepository

SERVER = "ecargo_fictional_reviewed"
DISABLED = ("apps", "plugins", "hooks", "multi_agent", "shell_tool", "unified_exec",
            "browser_use", "in_app_browser", "memories", "skill_search",
            "skill_mcp_dependency_install")
PROMPT = (
    "This is a fictional MCP integration test. Use ONLY the ecargo_fictional_reviewed "
    "MCP server. In sequence, search with the exact DOI for each fictional source "
    "10.5555/fictional-host-maple, 10.5555/fictional-host-willow, "
    "10.5555/fictional-host-spruce. For each search, fetch its returned evidence ID. "
    "Then search exactly 10.5555/fictional-host-absent and if empty do not fetch. "
    "Return each of the three exact fetched sentences and its physical page number, "
    "then NO_MATCH for absent. Do not guess, read files, or use other tools."
)


def payload(block):
    value = block.get("structuredContent") or block.get("structured_content")
    if isinstance(value, dict):
        return value
    for content in block.get("content", []):
        if content.get("type") == "text":
            try:
                return json.loads(content.get("text", ""))
            except ValueError:
                continue
    return {}


def observations(lines, expected):
    calls, bad, final, notices, completed = [], False, "", 0, False
    found, fetched = set(), set()
    no_hit = False
    for line in lines:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("type") == "turn.completed":
            completed = True
        if msg.get("type") != "item.completed":
            continue
        item = msg.get("item") or {}
        kind = item.get("type")
        if kind == "agent_message":
            final = item.get("text", "")
        elif kind == "error":
            notices += 1
        elif kind == "mcp_tool_call" and item.get("server") == SERVER:
            tool = item.get("tool")
            args = item.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            out = payload(item.get("result") or {})
            calls.append(tool)
            if item.get("status") != "completed":
                bad = True
            if tool == "search":
                query = args.get("query")
                if query == "10.5555/fictional-host-absent":
                    no_hit = out.get("results") == []
                elif query in expected:
                    row = expected[query]
                    results = out.get("results", [])
                    if [x.get("id") for x in results] == [row.id]:
                        found.add(row.id)
                    else:
                        bad = True
                else:
                    bad = True
            elif tool == "fetch":
                key = args.get("id")
                row = next((r for r in expected.values() if r.id == key), None)
                if row is not None and key in found and out.get("text") == row.text:
                    metadata = out.get("metadata", {})
                    if metadata.get("pdf_page") == 1 and metadata.get("edition") == row.edition:
                        fetched.add(key)
                    else:
                        bad = True
                else:
                    bad = True
            else:
                bad = True
        elif kind in ("mcp_tool_call", "command_execution", "web_search", "file_change"):
            bad = True
    sentences = all(row.text in final for row in expected.values())
    page = any(marker in final.casefold() for marker in ("page 1", "p. 1", "p1", "page: 1"))
    no_match = "NO_MATCH" in final
    passed = (completed and not bad and len(found) == len(fetched) == 3 and no_hit
              and len(calls) == 7 and sentences and page and no_match)
    return {"turn_completed": completed, "host_notices": notices,
            "tool_calls": calls, "verified_searches": len(found),
            "verified_fetches": len(fetched), "empty_no_hit": no_hit,
            "exact_sentences": sentences, "page_1_mentioned": page,
            "no_match_answer": no_match, "unexpected_or_invalid_tool": bad, "passed": passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--run-over-chatgpt", required=True, action="store_true")
    parser.add_argument("--fictional-host-transfer", required=True, action="store_true")
    parser.add_argument("--kit", required=True, type=Path)
    parser.add_argument("--manifest-confirmation", required=True)
    args = parser.parse_args()
    repo = ReviewedHostRepository(args.kit, args.manifest_confirmation)
    _, keys = repo.current()
    if keys != repo.allowed:
        parser.error("Explicitly grant all three allowed fictional IDs before this fixed test.")
    releases = repo.releases(keys)
    expected = {r.evidence.doi: r.evidence for r in releases}
    exe = shutil.which("codex")
    if not exe:
        parser.error("Codex CLI unavailable")
    blocked = FORBIDDEN_ENV | {"OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID",
                               "OPENAI_ORGANIZATION"}
    env = {k: v for k, v in os.environ.items() if k.upper() not in blocked}
    status = subprocess.run([exe, "login", "status"], capture_output=True, timeout=15,
                            text=True, encoding="utf-8", errors="replace", env=env)
    if status.returncode or "logged in using chatgpt" not in (status.stdout + status.stderr).lower():
        parser.error("Existing ChatGPT-account login required; no API-key login.")
    script = Path(__file__).with_name("reviewed_host_stdio.py").resolve()
    worker = ["-B", str(script), "serve", "--kit", str(repo.root),
              "--manifest-confirmation", repo.token, "--fictional-host-transfer"]
    with tempfile.TemporaryDirectory(prefix="ecargo-fictional-host-codex-") as work:
        cmd = [exe, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "--json", "--color", "never", "-C", work]
        for feature in DISABLED:
            cmd.extend(("--disable", feature))
        cmd.extend(("--enable", "skip_host_skill_discovery"))
        settings = ['web_search="disabled"', 'model_reasoning_effort="low"',
                    "project_doc_max_bytes=0", "analytics.enabled=false",
                    'otel.exporter="none"', 'otel.trace_exporter="none"',
                    'otel.metrics_exporter="none"', "otel.tool_result.max_bytes=0",
                    f"mcp_servers.{SERVER}.command=" + json.dumps(sys.executable),
                    f"mcp_servers.{SERVER}.args=" + json.dumps(worker),
                    f"mcp_servers.{SERVER}.required=true",
                    f'mcp_servers.{SERVER}.enabled_tools=["search","fetch"]']
        for setting in settings:
            cmd.extend(("-c", setting))
        cmd.append(PROMPT)
        try:
            run = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace",
                                 env=env, cwd=work, timeout=120)
        except subprocess.TimeoutExpired:
            print(json.dumps({"passed": False, "status": "host_timeout", "actual_host_attempt": 1}))
            return 1
    receipt = observations(run.stdout.splitlines(), expected)
    receipt["host_exit"] = run.returncode
    receipt["actual_host_attempt"] = 1
    receipt["fictional_only"] = True
    # No raw transcript, paths, tool result content or credentials are emitted.
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["passed"] and run.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
