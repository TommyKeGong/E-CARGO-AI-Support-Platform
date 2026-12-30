"""Explicit offline synthetic MCP regression list for clean POSIX audit venv.

No production DB/provider configuration, dependency download, real paper, native
database, or model. Native SQL harnesses are separate explicitly invoked tests.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = (
    "mcp_capacity", "mcp_ingress_contract", "mcp_legacy_admission",
    "mcp_listing_locations", "mcp_managed_admission", "mcp_managed_issuer",
    "mcp_managed_runtime", "mcp_pack_export", "mcp_review_draft",
    "mcp_public_source_review", "mcp_remote_pilot_audit",
)
LOCAL = (
    "test_codex_qa", "test_model_http", "test_portable_wheelhouse",
    "test_reviewed_grants", "test_reviewed_host_stdio", "test_reviewed_manifest",
    "test_reviewed_manifest_cache", "test_reviewed_qa_candidate",
    "test_reviewed_starter", "test_sql_handoff_preflight",
)


def summary(text, runner):
    if runner == "unittest":
        matches = re.findall(r"Ran (\d+) tests? in .*?s", text)
        if len(matches) != 1:
            raise ValueError("Unrecognized unittest result")
        skipped = re.findall(r"skipped=(\d+)", text)
        return {"tests": int(matches[0]), "skipped": int(skipped[-1]) if skipped else 0,
                "subtests": 0, "warnings": 0}
    last = next((line for line in reversed(text.splitlines())
                 if re.search(r"\b(?:passed|failed|skipped|error[s]?)\b.*\bin \d", line)), "")
    if not last:
        raise ValueError("Unrecognized pytest result")
    counts = {}
    for field, pattern in (
        ("passed", r"(?<!subtests )\b(\d+) passed"),
        ("skipped", r"\b(\d+) skipped"),
        ("subtests", r"\b(\d+) subtests passed"),
        ("warnings", r"\b(\d+) warnings?"),
    ):
        match = re.search(pattern, last)
        counts[field] = int(match.group(1)) if match else 0
    counts["tests"] = counts.pop("passed") + counts["skipped"]
    return counts


def run(scope):
    if os.name != "posix" or sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 12):
        raise ValueError("Dedicated POSIX CPython 3.12 venv required")
    versions = {name: importlib.metadata.version(name) for name in
                ("mcp", "ecargo-evidence-local", "pypdf", "pytest", "ruff", "SQLAlchemy")}
    expected = {"mcp": "2.4.1", "ecargo-evidence-local": "1.0.0+git.d2b119bb1884",
                "pypdf": "6.21.4", "pytest": "9.0.2", "ruff": "0.14.14",
                "SQLAlchemy": "2.1.10"}
    if versions != expected:
        raise ValueError("Exact audited runtime/test versions required")
    groups = [("backend/tests_mcp", "pytest", ROOT, ["backend/tests_mcp"])]
    if scope == "full":
        groups += [(name, "pytest", ROOT, ["evaluation/" + name]) for name in EVAL]
        groups += [("local-nightly", "unittest", ROOT / "evaluation/mcp_local_paper_manual",
                    list(LOCAL))]
    records = []
    with tempfile.TemporaryDirectory(prefix="mcp-regression-home-") as home:
        for group, runner, cwd, arguments in groups:
            # Do not inherit DB URLs, proxies, credentials, model configuration,
            # user HOME or arbitrary pytest plugins from the operator shell.
            path = str(ROOT / "backend")
            if group in EVAL:
                path += os.pathsep + str(ROOT / "evaluation" / group)
            env = {"PATH": os.defpath, "HOME": home, "LC_ALL": "C.UTF-8",
                   "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": path,
                   "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
            opts = ["-q", "-p", "no:cacheprovider"] if runner == "pytest" else ["-v"]
            p = subprocess.run([sys.executable, "-B", "-m", runner, *opts, *arguments],
                               cwd=cwd, env=env, capture_output=True,
                               text=True, encoding="utf-8", timeout=360)
            if p.returncode != 0:
                records.append({"group": group, "status": "failed", "returncode": p.returncode})
                print(f"{group}: failed", flush=True)
                break
            observed = summary(p.stdout + "\n" + p.stderr, runner)
            records.append({"group": group, "status": "passed", **observed})
            print(f"{group}: passed ({observed['tests']} cases)", flush=True)
    return {"status": "passed" if len(records) == len(groups)
            and all(r["status"] == "passed" for r in records) else "failed",
            "groups": records, "runtime": versions, "scope": scope,
            "fictional_only": True, "model_calls": 0, "production_db_calls": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--scope", choices=("core", "full"), default="full")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError("Output file must be new")
    result = run(a.scope)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
