"""Explicit opt-in: test the fixed synthetic local pack in an installed Codex CLI.

Run with the installed trial's Python 3.12 and -I. No corpus can be supplied.
Only boolean observations are printed, never raw model output or user paths.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

SENTENCE = "The imaginary Alder project uses amber index cards."
ID = "ev1_87194db740e00fa4168600890b67dc1a963b1f805918066e7006cd35f7e63b24"
SERVER = "ecargo_evidence"
POSITIVE = ("Use only the ecargo_evidence MCP tools. Search for amber, fetch the "
            "first returned id, and reply with the exact fetched sentence and its "
            "page locator. This is fictional. Do not guess or use other tools.")
NEGATIVE = ("Use only the ecargo_evidence MCP search tool. Search for exactly "
            "'10.5555/fictional-absent'. If the list is empty, say NO_MATCH. "
            "Do not fetch, guess, read files, or use other tools.")
DISABLED = ("apps","plugins","hooks","multi_agent","shell_tool","unified_exec",
            "browser_use","in_app_browser","memories","skill_search","skill_mcp_dependency_install")


def observations(lines, case):
    calls, final, errors, outputs, arguments = [], "", 0, [], []
    unexpected_tools = False
    turn_done = False
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "turn.completed":
            turn_done = True
        if event.get("type") != "item.completed":
            continue
        it = event.get("item") or {}
        kind = it.get("type")
        if kind == "agent_message":
            final = it.get("text","")
        elif kind == "error":
            errors += 1
        elif kind == "mcp_tool_call" and it.get("server") == SERVER:
            calls.append((it.get("tool"), it.get("status")))
            arguments.append(it.get("arguments",{}))
            outputs.append(it.get("result") or {})
        elif kind in ("mcp_tool_call","command_execution","web_search","file_change"):
            unexpected_tools = True
    expected = [("search","completed")]
    if case == "positive":
        expected.append(("fetch","completed"))
    def payload(block):
        structured = block.get("structuredContent") or block.get("structured_content")
        if structured is not None:
            return structured
        for c in block.get("content",[]):
            if c.get("type") == "text":
                try:
                    return json.loads(c.get("text",""))
                except ValueError:
                    continue
        return {}
    def decoded(argument):
        if isinstance(argument, str):
            try:
                return json.loads(argument)
            except ValueError:
                return {}
        return argument
    found = payload(outputs[0]).get("results") if outputs else None
    if case == "positive":
        chain = bool(isinstance(found,list) and found and found[0].get("id") == ID
                     and len(arguments)==2 and decoded(arguments[1]).get("id")==ID
                     and payload(outputs[1]).get("text") == SENTENCE)
        answered = SENTENCE in final and "fictional p1" in final.lower()
    else:
        chain = found == []
        answered = final.strip().strip(".") == "NO_MATCH"
    passed = (turn_done and not unexpected_tools and calls == expected and chain and answered)
    return {"case":case,"completed_calls":calls,"unexpected_tools":unexpected_tools,
            "turn_completed":turn_done,"host_item_notice_count":errors,
            "validated_evidence_chain":chain,"model_answer_validated":answered,"passed":passed}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-over-chatgpt", action="store_true", required=True,
                   help="Use your existing ChatGPT login and its usage allowance.")
    p.add_argument("--case", choices=("positive","no-hit"),default="positive")
    opts=p.parse_args()
    if not sys.flags.isolated:
        p.error("Run the reviewed trial venv's Python with -I -B.")
    helper=Path(__file__).with_name("print_mcp_local_host_config.py")
    conf=subprocess.run([sys.executable,"-I","-B",str(helper),"--format","codex"],
                        capture_output=True,check=True,text=True,encoding="utf-8")
    spec=tomllib.loads(conf.stdout)["mcp_servers"]["ecargo-evidence-local"]
    exe=shutil.which("codex")
    if not exe:
        p.error("Codex CLI not found.")
    env={k:v for k,v in os.environ.items() if k not in
         {"OPENAI_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","OPENAI_ORG_ID","OPENAI_PROJECT_ID","OPENAI_ORGANIZATION"}}
    status=subprocess.run([exe,"login","status"],capture_output=True,text=True,
                          encoding="utf-8",errors="replace",env=env,timeout=15)
    if status.returncode or "logged in using chatgpt" not in (status.stdout+status.stderr).lower():
        p.error("An existing ChatGPT subscription login is required; API-key login is not used.")
    with tempfile.TemporaryDirectory(prefix="ecargo-fictional-codex-") as work:
        cmd=[exe,"exec","--ignore-user-config","--ephemeral","--skip-git-repo-check",
             "--sandbox","read-only","--json","--color","never","-C",work]
        for feature in DISABLED:
            cmd.extend(("--disable",feature))
        cmd.extend(("--enable","skip_host_skill_discovery"))
        for setting in ['web_search="disabled"','model_reasoning_effort="low"','project_doc_max_bytes=0',
                        f'mcp_servers.{SERVER}.command='+json.dumps(spec["command"]),
                        f'mcp_servers.{SERVER}.args='+json.dumps(spec["args"]),
                        f'mcp_servers.{SERVER}.required=true',f'mcp_servers.{SERVER}.enabled_tools=["search","fetch"]']:
            cmd.extend(("-c",setting))
        cmd.append(POSITIVE if opts.case=="positive" else NEGATIVE)
        run=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,
                           encoding="utf-8",errors="replace",env=env,cwd=work,timeout=120)
    result=observations(run.stdout.splitlines(),opts.case)
    result["host_exit"]=run.returncode
    print(json.dumps(result,sort_keys=True))
    return 0 if result["passed"] and run.returncode==0 else 1


if __name__=="__main__":
    raise SystemExit(main())
