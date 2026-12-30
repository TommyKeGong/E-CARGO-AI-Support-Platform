"""One actual existing-account Codex host turn; fixed reviewed fictional kit only."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import guided_fixed_trial as guide

SERVER = guide.SERVER
DISABLED = ("apps", "plugins", "hooks", "multi_agent", "multi_agent_v2", "shell_tool",
            "unified_exec", "browser_use", "browser_use_external",
            "browser_use_full_cdp_access", "in_app_browser", "memories",
            "skill_mcp_dependency_install")
PROMPT = (
    "This is a fictional MCP integration test. Use ONLY the "
    + SERVER + " MCP server. In sequence search exact DOI "
    "10.5555/fictional-host-maple, 10.5555/fictional-host-willow, "
    "10.5555/fictional-host-spruce. For each search, fetch its returned evidence ID. "
    "Then search exactly 10.5555/fictional-host-absent; if empty, do not fetch. "
    "Return ONLY JSON with keys sources (array of three records with keys doi, id, "
    "page, text; exact fetched text and physical PDF page, no paraphrase) and "
    "absent (value NO_MATCH if empty). Do not guess, read files, or use other tools."
)


def host_env():
    # Existing authenticated CLI account only, without reading account data,
    # inheriting arbitrary API keys, model endpoints or database URLs.
    allowed = {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE",
               "HOME", "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
               "PROGRAMDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "COMSPEC",
               "PROCESSOR_ARCHITECTURE", "CODEX_HOME", "PATHEXT"}
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def exact_final(text, expected):
    value = text.strip()
    fence = chr(96) * 3
    if value.startswith(fence + "json") and value.endswith(fence):
        value = value[7:-3].strip()
    elif value.startswith(fence) and value.endswith(fence):
        value = value[3:-3].strip()
    try:
        doc = json.loads(value)
        if set(doc) != {"sources", "absent"} or doc["absent"] != "NO_MATCH":
            return False, 0
        rows = doc["sources"]
        if not isinstance(rows, list) or len(rows) != 3:
            return False, 0
        seen = set()
        for item in rows:
            row = expected.get(item.get("doi"))
            if (row is None or row.doi in seen or set(item) != {"doi", "id", "page", "text"}
                    or item["id"] != row.id or type(item["page"]) is not int
                    or item["page"] != row.page or item["text"] != row.text):
                return False, len(seen)
            seen.add(row.doi)
        return True, len(seen)
    except (ValueError, TypeError, AttributeError):
        return False, 0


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
    calls, bad, final, completed = [], False, "", False
    found, fetched = set(), set()
    no_hit, notices, failures = False, 0, 0
    for line in lines:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("type") == "turn.completed":
            completed = True
        if msg.get("type") in ("error", "turn.failed"):
            failures += 1
        if msg.get("type") != "item.completed":
            continue
        item = msg.get("item") or {}
        kind = item.get("type")
        if kind == "agent_message":
            final = item.get("text", "")
        elif kind == "error":
            notices += 1
        elif kind == "mcp_tool_call" and item.get("server") == SERVER:
            tool, args = item.get("tool"), item.get("arguments", {})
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
                    if [x.get("id") for x in out.get("results", [])] == [row.id]:
                        found.add(row.id)
                    else:
                        bad = True
                else:
                    bad = True
            elif tool == "fetch":
                key = args.get("id")
                row = next((r for r in expected.values() if r.id == key), None)
                metadata = out.get("metadata", {})
                if (row is not None and key in found and out.get("id") == row.id
                        and out.get("text") == row.text and out.get("url") == row.url
                        and metadata.get("pdf_page") == row.page
                        and metadata.get("edition") == row.edition
                        and metadata.get("locator") == row.locator
                        and metadata.get("doi") == row.doi):
                    fetched.add(key)
                else:
                    bad = True
            else:
                bad = True
        elif kind in ("mcp_tool_call", "command_execution", "web_search", "file_change",
                      "collab_tool_call", "image_view", "dynamic_tool_call"):
            bad = True
    final_ok, final_count = exact_final(final, expected)
    passed = (completed and not bad and len(found) == len(fetched) == 3 and no_hit
              and calls == ["search", "fetch"] * 3 + ["search"]
              and final_ok and failures == 0)
    return {"turn_completed": completed, "host_notices": notices, "host_failure_events": failures,
            "tool_calls": calls, "verified_searches": len(found),
            "verified_fetches_exact_id_text_page_edition_locator_url": len(fetched),
            "empty_no_hit": no_hit, "exact_final_json": final_ok,
            "verified_final_sources": final_count, "unexpected_or_invalid_tool": bad,
            "passed": passed}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--codex", required=True, type=Path)
    p.add_argument("--bundle", required=True, type=Path)
    p.add_argument("--kit", required=True, type=Path)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--run-over-chatgpt", required=True, action="store_true")
    p.add_argument("--fictional-host-transfer", required=True, action="store_true")
    a = p.parse_args()
    guide.runtime()
    bundle = guide.verify_bundle(a.bundle)
    kit = guide.local_path(a.kit, existing=True)
    info = guide.call(bundle, "reviewed_host_stdio.py", "inspect", "--kit", kit)
    assert info["fictional_only"] and info["grant_count"] == 3
    confirm = info["manifest_confirmation"]
    generated = guide.call(bundle, "print_portable_host_config.py", "--format", "codex",
                           "--kit", kit, "--manifest-confirmation", confirm,
                           "--manifest-sha256", guide.MANIFEST_SHA, as_json=False).encode()
    raw = a.config.read_bytes()
    assert generated == raw
    config = tomllib.loads(raw.decode())
    assert set(config) == {"mcp_servers"} and set(config["mcp_servers"]) == {SERVER}
    spec = config["mcp_servers"][SERVER]
    assert spec["env"] == {guide.PROFILE_ENV: guide.PROFILE}
    assert spec["enabled_tools"] == ["search", "fetch"]
    # Only import after independent exact artifact check.
    sys.path.insert(0, str(bundle))
    from reviewed_host_stdio import ReviewedHostRepository
    repo = ReviewedHostRepository(kit, confirm)
    _, keys = repo.current()
    assert keys == repo.allowed
    expected = {r.evidence.doi: r.evidence for r in repo.releases(keys)}
    assert len(expected) == 3
    hashes = {row.id: hashlib.sha256(row.text.encode()).hexdigest()
              for row in expected.values()}
    env = host_env()
    status = subprocess.run([str(a.codex), "login", "status"], env=env,
                            capture_output=True, encoding="utf-8", errors="replace", timeout=15)
    if status.returncode or "logged in using chatgpt" not in (status.stdout + status.stderr).lower():
        print(json.dumps({"status": "existing_account_unavailable", "actual_host_attempt": 0}))
        return 1
    # Ephemeral flags only. No --trust, global registration or bypass.
    with tempfile.TemporaryDirectory(prefix="ecargo fixed fictional codex ") as work:
        cmd = [str(a.codex), "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "--json", "--color", "never", "--no-subagents",
               "--no-read-memories", "--web-search", "disabled", "--reasoning-summary", "none",
               "--effort", "low", "--verbosity", "low", "-C", work]
        for feature in DISABLED:
            cmd.extend(("--disable", feature))
        cmd.extend(("--enable", "skip_host_skill_discovery"))
        settings = ["project_doc_max_bytes=0", "analytics.enabled=false",
                    'otel.exporter="none"', 'otel.trace_exporter="none"',
                    'otel.metrics_exporter="none"', "otel.tool_result.max_bytes=0"]
        # Translate the actual generated TOML fields, without replacing the
        # child command, args, enabled tools, environment or server name.
        for key in ("command", "args", "enabled_tools"):
            settings.append(f"mcp_servers.{SERVER}.{key}=" + json.dumps(spec[key]))
        for key, value in spec["env"].items():
            settings.append(f"mcp_servers.{SERVER}.env.{key}=" + json.dumps(value))
        for setting in settings:
            cmd.extend(("-c", setting))
        cmd.append(PROMPT)
        try:
            run = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                 encoding="utf-8", errors="replace", env=env, cwd=work, timeout=120)
        except subprocess.TimeoutExpired:
            print(json.dumps({"passed": False, "status": "host_timeout", "actual_host_attempt": 1}))
            return 1
    result = observations(run.stdout.splitlines(), expected)
    result.update({"host_exit": run.returncode, "actual_host_attempt": 1, "fictional_only": True,
                   "guided_config_sha256": hashlib.sha256(raw).hexdigest(),
                   "source_receipts": hashes,
                   "global_config_changes": 0, "real_source_transfer": 0,
                   "paid_api_key_used": False})
    # Never write raw transcripts or stderr; only aggregate and fictional hashes.
    print(json.dumps(result, sort_keys=True))
    return 0 if result["passed"] and run.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
