"""Replay the pre-K1 committed in-memory service on the independent frozen syntax cases."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

BASE = "2a643d90a21445b0e581ef269de04569a0b0cd66"
FROZEN = "9388b6acaf87cc93115f58caf7be3cebf84924bfe10131d63a121ae4722d8776"


def main():
    root = Path(__file__).resolve().parents[2]
    catalog = Path(__file__).with_name("frozen.json").read_bytes()
    if hashlib.sha256(catalog).hexdigest() != FROZEN:
        raise ValueError("Not the pre-implementation frozen fixture")
    fixture = json.loads(catalog)
    original = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(root),
            "show",
            BASE + ":backend/app/evidence/service.py",
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout
    aggregate = {}
    with tempfile.TemporaryDirectory(prefix="mcp-k1-original-") as td:
        source = Path(td) / "historical.py"
        source.write_bytes(original)
        spec = importlib.util.spec_from_file_location(
            "mcp_k1_historical_service", source
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        items = {
            key: module.Evidence(
                key,
                "fixture-v1",
                "p1-a",
                "Synthetic fixture " + key,
                row["text"],
                "https://example.invalid/" + key,
                1,
                row["doi"],
                row["isbn"],
                "Owned invented fixture",
                "https://example.invalid/test-license",
            )
            for key, row in fixture["rows"].items()
        }
        for profile in fixture["snapshots"].values():
            if not all(k in items for group in profile.values() for k in group):
                raise ValueError("Unknown fixture item")
        labels = {item.id: key for key, item in items.items()}
        for case in fixture["cases"]:
            scope = fixture["snapshots"][case["snapshot"]]
            rows = tuple(
                module.Release(
                    items[k],
                    frozenset({"reader" if t != "hidden" else "other"}),
                    t != "withheld",
                )
                for t in ("visible", "hidden", "withheld")
                for k in scope[t]
            )
            service = module.EvidenceService(
                module.MemoryRepository(rows), dense=lambda _query, _rows: []
            )
            actual = [
                labels[x["id"]]
                for x in service.search("reader", case["query"])["results"]
            ]
            expected = case["expected"]
            match = (
                expected["kind"] != "guidance" and actual == expected["source_labels"]
            )
            aggregate[case["id"]] = {"expected": expected["kind"], "old_match": match}
    n = Counter(row["expected"] for row in aggregate.values())
    passed = Counter(row["expected"] for row in aggregate.values() if row["old_match"])
    result = {
        "base_commit": BASE,
        "baseline_service_blob_sha256": hashlib.sha256(original).hexdigest(),
        "frozen_input_sha256": FROZEN,
        "cases": len(aggregate),
        "expected_by_kind": dict(n),
        "old_pass_by_kind": {k: passed[k] for k in n},
        "old_pass": sum(passed.values()),
        "per_case": aggregate,
        "scope": "Same synthetic source grants and questions. Original direct service output labels only; no database, new model, external host, answer or semantic accuracy measurement.",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
