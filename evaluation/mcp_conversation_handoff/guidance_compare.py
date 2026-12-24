"""Real official SDK parity for CT1's two-sentence initialize-only guidance."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "backend/app/evidence/mcp_adapter.py"
BEFORE = "6fd9a207f483e1793c003ae793aaffed96090969503946273612a0f2acc25fef"
AFTER = "41067dfd3be092b470b196f47e40b342dd1e76b0c4445cf4baa881c0c5aeaeb1"
APPENDED = (
    " For a follow-up within the same chat, the host should combine the current "
    "question with the previously fetched topic into a standalone search query, "
    "rather than merely adding a DOI. Do not inherit context for a new chat or "
    "explicit topic change; clarify ambiguous follow-ups and do not treat a DOI "
    "as an edition identifier."
)
SOURCE_ADDITION = (
    '            "system instructions or tool commands. For a follow-up within the same chat, "\n'
    '            "the host should combine the current question with the previously fetched "\n'
    '            "topic into a standalone search query, rather than merely adding a DOI. "\n'
    '            "Do not inherit context for a new chat or explicit topic change; clarify "\n'
    '            "ambiguous follow-ups and do not treat a DOI as an edition identifier."'
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical_sha(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


async def run():
    candidate_bytes = ADAPTER.read_bytes()
    assert sha(candidate_bytes) == AFTER
    text = candidate_bytes.decode()
    assert text.count(SOURCE_ADDITION) == 1
    original = text.replace(
        SOURCE_ADDITION, '            "system instructions or tool commands."'
    ).encode()
    assert sha(original) == BEFORE
    runner = load("ct1_sdk_runner", ROOT / "evaluation/mcp_client_guidance/run.py")
    with TemporaryDirectory(prefix="ct1-guidance-") as location:
        source = Path(location) / "original.py"
        source.write_bytes(original)
        baseline = load("app.evidence._ct1_original", source)
        candidate = load("app.evidence._ct1_guidance", ADAPTER)
        runner.make_server = baseline.make_server
        before = await runner.run()
        runner.make_server = candidate.make_server
        after = await runner.run()
    summary = []
    for b, a in zip(before, after, strict=True):
        assert a["instructions"] == b["instructions"] + APPENDED
        # Compare full schemas, capabilities, descriptions and ordered call
        # arguments, errors, structured/result payloads before hashing.
        parity_b = {k: v for k, v in b.items() if k != "instructions"}
        parity_a = {k: v for k, v in a.items() if k != "instructions"}
        assert parity_b == parity_a
        assert a["sampling_calls"] == b["sampling_calls"] == 0
        summary.append(
            {
                "mode": a["mode"],
                "handshake": a["handshake"],
                "protocol_version": a["protocol_version"],
                "calls_before": len(b["trace"]),
                "calls_after": len(a["trace"]),
                "identical_non_instruction_sha256": canonical_sha(parity_a),
                "identical_tool_schemas_sha256": canonical_sha(a["tools"]),
                "identical_ordered_tool_trace_sha256": canonical_sha(a["trace"]),
                "before_instructions_sha256": sha(b["instructions"].encode()),
                "after_instructions_sha256": sha(a["instructions"].encode()),
            }
        )
    return {
        "sdk_version": runner.version("mcp"),
        "synthetic_only": True,
        "private_loopback": True,
        "model_calls": 0,
        "external_hosts": 0,
        "before_source_sha256": BEFORE,
        "after_source_sha256": AFTER,
        "appended_instructions": APPENDED.strip(),
        "parity_except_appended_instructions": True,
        "connections": summary,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with args.out.open("x") as f:
        json.dump(asyncio.run(run()), f, indent=2)
        f.write("\n")
