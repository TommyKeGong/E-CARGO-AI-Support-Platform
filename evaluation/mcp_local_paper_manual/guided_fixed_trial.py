"""Guided Windows-only local fictional MCP trial. No AI/host registration."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

MANIFEST_SHA = "ec8ba507ebcb9b1f09d50055d31660b43f0883c3a4575f341d72448f5bb86c36"
SOURCE_COMMIT = "b8c847c92c77f7a3afb938568feaa60bc3a3e070"
PROFILE = "pypdf-7.2.0-nfkc-v1"
PROFILE_ENV = "ECARGO_LOCAL_EXTRACTION_PROFILE"
SERVER = "ecargo_fictional_reviewed_pypdf72"
EXPECTED = {
    "README.md", "CONNECTION.md", "constraints-py312.txt", "requirements.txt",
    "reviewed_host_stdio.py", "reviewed_manifest.py", "reviewed_grants.py",
    "reviewed_starter.py", "fictional_pdf.py", "verify_portable_host_kit.py",
    "print_portable_host_config.py", "wheelhouse-manifest.json",
    "wheelhouse-requirements.txt", "portable_wheelhouse.py", "parser_compatibility.py",
    "core/ecargo_evidence_local-1.0.0+git.d2b119bb1884-py3-none-any.whl",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def local_path(path, existing=False):
    require(path.is_absolute() and not str(path).startswith(("\\\\", "//"))
            and not path.is_symlink(), "Use an absolute local, non-symlink path.")
    parent = path.parent
    require(parent.is_dir() and parent.resolve() == parent.absolute(),
            "Use an existing local parent without aliases.")
    if existing:
        require(path.is_dir() and path.resolve() == path.absolute(),
                "Use the exact local directory.")
    return path.absolute()


def runtime():
    require(os.name == "nt" and platform.machine().upper() == "AMD64"
            and sys.version_info[:2] == (3, 12) and sys.prefix != sys.base_prefix,
            "Use the separate Windows AMD64 Python 3.12 candidate environment.")
    require(os.environ.get(PROFILE_ENV, PROFILE) == PROFILE,
            "Wrong extraction profile in this shell.")
    versions = {"pypdf": "7.2.0", "mcp": "2.4.1",
                "ecargo-evidence-local": "1.0.0+git.d2b119bb1884"}
    require(all(importlib.metadata.version(k) == v for k, v in versions.items()),
            "Wrong exact candidate dependencies.")


def verify_bundle(root):
    # Independently establish the committed bundle's exact digest before
    # executing any of its code, and repeat immediately before each call.
    root = local_path(root, existing=True)
    manifest = root / "MANIFEST.json"
    require(not manifest.is_symlink() and manifest.is_file()
            and manifest.stat().st_size <= 128 * 1024, "Missing pinned bundle manifest.")
    raw = manifest.read_bytes()
    require(sha(raw) == MANIFEST_SHA, "Artifact mismatch; use the exact fixed ZIP.")
    doc = json.loads(raw)
    require(doc["source_commit"] == SOURCE_COMMIT and set(doc["files"]) == EXPECTED,
            "Unexpected fixed bundle layout.")
    require({p.name for p in root.iterdir()} ==
            {x.split("/")[0] for x in EXPECTED} | {"MANIFEST.json"},
            "Unexpected bundle entries.")
    core = root / "core"
    require(not core.is_symlink() and core.is_dir()
            and {p.name for p in core.iterdir()} ==
            {Path(n).name for n in EXPECTED if n.startswith("core/")},
            "Unexpected core directory.")
    for n, record in doc["files"].items():
        p = root / n
        require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root)
                and p.stat().st_size == record["bytes"] <= 1024 * 1024,
                "Bundle file missing or changed.")
        require(sha(p.read_bytes()) == record["sha256"], "Bundle file changed.")
    return root


def child_env():
    # Do not pass through arbitrary credentials or provider configuration.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP")
           if k in os.environ}
    env[PROFILE_ENV] = PROFILE
    return env


def call(bundle, script, *args, as_json=True):
    verify_bundle(bundle)
    command = [sys.executable, "-E", "-s", "-B", str(bundle / script), *map(str, args)]
    proc = subprocess.run(command, cwd=bundle, env=child_env(), check=False,
                          capture_output=True, encoding="utf-8", timeout=25)
    require(proc.returncode == 0, "Operation refused; no follow-on step was run.")
    return json.loads(proc.stdout) if as_json else proc.stdout


def options(kit, confirm):
    return ["--kit", str(kit), "--manifest-confirmation", confirm,
            "--fictional-host-transfer"]


def ask(message, exact):
    try:
        return input(message).strip() == exact
    except EOFError:
        return False


def print_config(bundle, kit, confirm, output):
    args = ["--kit", str(kit), "--manifest-confirmation", confirm,
            "--manifest-sha256", MANIFEST_SHA]
    config = call(bundle, "print_portable_host_config.py", "--format", "codex",
                  *args, as_json=False)
    print("\nCopy this Codex configuration only if you choose to register it:")
    print(config, end="")
    if output is not None:
        raw = config.encode("utf-8")
        if output.exists():
            require(not output.is_symlink() and output.is_file()
                    and output.stat().st_size == len(raw)
                    and output.read_bytes() == raw,
                    "Existing config is different; it was not overwritten.")
            print("Existing config is already identical.")
        else:
            with output.open("xb") as f:
                f.write(raw)
            print("Configuration saved. No host settings changed.")
    return config


async def smoke(bundle, kit, confirm, selected):
    # Local official SDK only: never contacts a model or remote host.
    from mcp import Client, StdioServerParameters

    verify_bundle(bundle)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-E", "-s", "-B", str(bundle / "reviewed_host_stdio.py"),
              "serve", *options(kit, confirm)], cwd=kit, env=child_env(),
    )
    async with Client(params, cache=None, read_timeout_seconds=10) as client:
        require({t.name for t in (await client.list_tools()).tools} == {"search", "fetch"},
                "Unexpected tools.")
        for source, evidence_id in selected:
            found = await client.call_tool("search", {"query": "10.5555/fictional-host-" + source})
            require(not found.is_error and [x["id"] for x in found.structured_content["results"]]
                    == [evidence_id], "Search did not find exact fixture.")
            fetched = await client.call_tool("fetch", {"id": evidence_id})
            require(not fetched.is_error and fetched.structured_content["metadata"]["pdf_page"] == 1,
                    "Fixture fetch did not verify.")
        missing = await client.call_tool("search", {"query": "10.5555/fictional-host-absent"})
        require(not missing.is_error and missing.structured_content == {"results": []},
                "Unexpected missing-query result.")
        return 2 * len(selected) + 1


def run(args):
    runtime()
    bundle = verify_bundle(args.bundle)
    kit = local_path(args.kit)
    require(kit != bundle and not kit.is_relative_to(bundle) and not bundle.is_relative_to(kit),
            "Keep the generated fixture separate from the code bundle.")
    output = None
    if args.config_output is not None:
        output = local_path(args.config_output)
        require(not output.is_relative_to(bundle) and not output.is_relative_to(kit),
                "Save configuration outside the bundle and fixture.")
        require(not output.exists() or output.is_file(), "Choose a config file.")
    print("E-CARGO | Local fictional MCP trial")
    print("Nothing is registered automatically. No AI/model, real paper or remote service is used.")
    if kit.exists():
        local_path(kit, existing=True)
        print("Inspecting existing fixture; files are never replaced.")
    else:
        require(args.action == "setup", "No existing fixture to withdraw.")
        created = call(bundle, "reviewed_host_stdio.py", "create", "--kit", kit)
        require(created["grant_count"] == 0 and created["fictional_only"],
                "Expected empty fictional grants.")
        print("Created fictional fixture with zero grants.")
    info = call(bundle, "reviewed_host_stdio.py", "inspect", "--kit", kit)
    require(info["fictional_only"], "Expected fictional fixture.")
    confirm = info["manifest_confirmation"]
    selected = [(r["source"], r["id"]) for r in info["candidates"] if r["eligible"]]
    require({s for s, _ in selected} == {"maple", "spruce", "willow"}
            and len(selected) == 3 and PROFILE in confirm, "Unexpected reviewed fixture.")
    print(f"Grant count: {info['grant_count']} of 3. Only fictional Maple, Spruce, Willow eligible.")
    for row in info["candidates"]:
        status = "granted" if row["granted"] else "eligible, not granted" if row["eligible"] else "denied"
        print(f"  {row['source'].title()}: {status}")
    common = options(kit, confirm)
    if args.action == "clear":
        if not info["grant_count"]:
            print("Already empty; nothing changed.")
            return 0
        plan_args = [*common, "--action", "set", "--clear"]
        plan = call(bundle, "reviewed_host_stdio.py", "plan", *plan_args)
        print(f"Exact plan: revoke {info['grant_count']} current fictional grants.")
        if not ask("Type WITHDRAW ALL to approve, or Enter to cancel: ", "WITHDRAW ALL"):
            print("Canceled; prior grants unchanged.")
            return 0
        call(bundle, "reviewed_host_stdio.py", "apply", *plan_args,
             "--confirm-plan", plan["plan_confirmation"])
        after = call(bundle, "reviewed_host_stdio.py", "inspect", "--kit", kit)
        require(after["grant_count"] == 0, "Withdrawal not verified.")
        print("All current grants withdrawn. Previously delivered data cannot be recalled.")
        return 0
    if output is not None and output.exists():
        expected = call(bundle, "print_portable_host_config.py", "--format", "codex",
                        "--kit", kit, "--manifest-confirmation", confirm,
                        "--manifest-sha256", MANIFEST_SHA, as_json=False).encode("utf-8")
        require(not output.is_symlink() and output.stat().st_size == len(expected)
                and output.read_bytes() == expected,
                "Existing config is different; it was not overwritten.")
    plan_args = [*common, "--action", "set"]
    for _, evidence_id in selected:
        plan_args.extend(("--id", evidence_id))
    plan = call(bundle, "reviewed_host_stdio.py", "plan", *plan_args)
    print("Exact plan: allow only the three generated fictional records.")
    print("A compatible AI host could later read these examples if you manually connect it.")
    if not ask("Type APPROVE FICTIONAL to approve, or Enter to cancel: ", "APPROVE FICTIONAL"):
        print("Canceled; prior grants unchanged. No configuration emitted.")
        return 0
    if info["grant_count"] == len(selected):
        # Still validate the reviewed plan, but avoid rewriting identical grants.
        print("All three already granted; no grant rewrite needed.")
    else:
        call(bundle, "reviewed_host_stdio.py", "apply", *plan_args,
             "--confirm-plan", plan["plan_confirmation"])
    after = call(bundle, "reviewed_host_stdio.py", "inspect", "--kit", kit)
    require(after["grant_count"] == 3, "Grants not verified.")
    print_config(bundle, kit, confirm, output)
    if ask("Optional local SDK test (no AI): type RUN SMOKE, or Enter to finish: ", "RUN SMOKE"):
        count = asyncio.run(smoke(bundle, kit, confirm, selected))
        print(f"Local SDK smoke passed: {count} actual search/fetch calls.")
    else:
        print("Local SDK smoke skipped.")
    print("Finished. Use --action clear later to withdraw these fictional grants.")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--bundle", required=True, type=Path)
    p.add_argument("--kit", required=True, type=Path)
    p.add_argument("--config-output", type=Path)
    p.add_argument("--action", choices=("setup", "clear", "menu"), default="setup")
    try:
        args = p.parse_args()
        if args.action == "menu":
            print("1. Set up / resume fictional MCP trial")
            print("2. Withdraw all fictional grants")
            print("Q. Quit")
            try:
                selection = input("Choose 1, 2, or Q: ").strip().upper()
            except EOFError:
                selection = "Q"
            if selection == "Q":
                print("Exited; no changes.")
                return 0
            require(selection in {"1", "2"}, "Invalid choice; no changes.")
            args.action = "setup" if selection == "1" else "clear"
        return run(args)
    except KeyboardInterrupt:
        print("\nStopped. Re-run with the same fixture to inspect the actual grant state.")
        return 130
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
