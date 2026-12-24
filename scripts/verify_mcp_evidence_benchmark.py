"""Replay published evidence scores offline; this is not a new retrieval run."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

E = "evaluation/"
A = E + "mcp_academic_scope/"
P = E + "mcp_pooled_support/"
R = E + "mcp_scholarly_corpus/"
WIRE = "9e7c380586c95a58d86240523fd2040cfe8bcb7b77c770970dd2a37f895446f2"
# Files from the reviewed, immutable 355f57f evidence snapshot. Neither corpus
# passages nor paper PDFs are needed. Scripts are verified before execution.
PINS = {
    "metadata": (
        A + "approved-315-metadata.jsonl",
        "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906",
    ),
    "questions": (
        A + "questions.jsonl",
        "2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617",
    ),
    "qrels": (
        A + "scoring/qrels.json",
        "cac0afe53d51fe2cc8a13ff8afcbedfb2d16c5594668e32d64001be9ab51ee6b",
    ),
    "p1_script": (
        A + "scoring/score.py",
        "82b8b39c62a30c231bdfd3f7171a53ba2f94392f34af0d9761a1d58223a1a7f0",
    ),
    "p1_result": (
        A + "scoring/observed.json",
        "d28e6c7ae5d3650623e3b0dc9828e9b8fde6dcc22f314a0cacc4b80edee19fdf",
    ),
    "first": (R + "ranking-first.json", WIRE),
    "replay": (R + "ranking-replay.json", WIRE),
    "receipt": (
        P + "pool-receipt.json",
        "7cbdb68986505302d56d07ef12eaa35578edf697e7e8823c3c002ad6a792a9eb",
    ),
    "mapping": (
        P + "unmask-after-review.json",
        "26d4f332628cd3f5926f68060835f5da0ca24baa6d8ee7a0ebc941556c366dfe",
    ),
    "a": (
        P + "grader-A.json",
        "a2f317db05ee280f20eb503ee5b78da6c0b6f41f145c337e45819793d25e40e2",
    ),
    "b": (
        P + "grader-B.json",
        "caa8c23e426c239bd20823d31ece56aef923f70fec169716d1fe7adc42d6f333",
    ),
    "p1s_script": (
        P + "score.py",
        "e31d1819bbb69f3415c7413abb76ca491cfb20dc9f76b426b8f5c5713e661ce4",
    ),
    "p1s_result": (
        P + "observed.json",
        "367aa29f219765ffaea34a77bf63c8f045009163248872f41803d51c743a311a",
    ),
}


def checked(data: bytes, digest: str) -> tuple[bytes, bool]:
    """Allow a Git text checkout's CRLF only when the exact pinned LF bytes result."""
    if hashlib.sha256(data).hexdigest() == digest:
        return data, False
    normalized = data.replace(b"\r\n", b"\n")
    if normalized != data and hashlib.sha256(normalized).hexdigest() == digest:
        return normalized, True
    raise ValueError("Frozen bytes differ from the published snapshot")


def score(root: Path) -> dict:
    with TemporaryDirectory(prefix="ecargo-receipt-") as tmp:
        work = Path(tmp)
        files = {}
        converted = 0
        for label, (relative, digest) in PINS.items():
            src = root / relative
            if not src.is_file() or src.stat().st_size > 2 * 1024 * 1024:
                raise ValueError(f"Missing or oversized frozen input: {relative}")
            raw, changed = checked(src.read_bytes(), digest)
            target = work / (label + src.suffix)
            target.write_bytes(raw)
            files[label] = target
            converted += changed
        expected = [PINS["p1_result"][1], PINS["p1s_result"][1]]
        for run in ("first", "replay"):
            outputs = [work / (run + name + ".json") for name in ("-p1", "-p1s")]
            cmds = [
                [
                    files["p1_script"],
                    "--qrels",
                    files["qrels"],
                    "--metadata",
                    files["metadata"],
                    "--questions",
                    files["questions"],
                    "--wire",
                    files[run],
                    "--output",
                    outputs[0],
                ],
                [
                    files["p1s_script"],
                    "--receipt",
                    files["receipt"],
                    "--mapping",
                    files["mapping"],
                    "--a",
                    files["a"],
                    "--b",
                    files["b"],
                    "--ranking",
                    files[run],
                    "--qrels",
                    files["qrels"],
                    "--out",
                    outputs[1],
                ],
            ]
            for cmd, out, digest in zip(cmds, outputs, expected):
                subprocess.run(
                    [sys.executable, "-I", "-B", "-X", "utf8", *cmd],
                    cwd=work,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    check=True,
                    timeout=60,
                )
                checked(out.read_bytes(), digest)
        original = json.loads(files["p1_result"].read_bytes())["method_summaries"]
        secondary = json.loads(files["p1s_result"].read_bytes())["summaries"]
        wire = json.loads(files["first"].read_bytes())["rows"]
        rows = []
        for name in ("bm25", "dense", "hybrid"):
            p1 = original[name]["source_answerable_complete_top5"]
            top = secondary[f"{name}/top5"]
            pack = secondary[f"{name}/packed"]
            rows.append(
                {
                    "method": name,
                    "denominator": p1["denominator"],
                    "p1_complete_top5": p1["passed"],
                    "p1s_both_complete_top5": top["metrics"]["both"][
                        "complete_answerable_questions"
                    ],
                    "p1s_both_complete_packed": pack["metrics"]["both"][
                        "complete_answerable_questions"
                    ],
                }
            )
        denominators = {r["denominator"] for r in rows}
        if len(denominators) != 1:
            raise ValueError("Benchmark methods have different denominators")
        return {
            "mode": "offline replay of published scores, not a new retrieval or answer test",
            "frozen_input_files_verified": len(PINS),
            "crlf_checkout_files_canonicalized": converted,
            "historical_wire_runs_replayed": 2,
            "score_tables_recomputed": 4,
            "historical_search_calls_per_run": sum(x["search_calls"] for x in wire),
            "historical_fetch_calls_per_run": sum(x["fetch_calls"] for x in wire),
            "source_answerable_questions": rows[0]["denominator"],
            "completed_evidence_sets": rows,
            "score_sha256": {"p1": expected[0], "p1s": expected[1]},
        }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--json", action="store_true", help="emit a machine-readable receipt"
    )
    args = p.parse_args()
    try:
        result = score(Path(__file__).resolve().parent.parent)
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        print(f"Reproduction failed: {err}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            "Verified 13 published files; recomputed four score tables from two recorded retrieval runs."
        )
        print(
            "Method   Full Top5 (exact labels)   Full Top5 (both readers)   Full packed (both readers)"
        )
        for row in result["completed_evidence_sets"]:
            den = row["denominator"]
            vals = [
                f"{row[k]}/{den}"
                for k in (
                    "p1_complete_top5",
                    "p1s_both_complete_top5",
                    "p1s_both_complete_packed",
                )
            ]
            print(f"{row['method']:<8} {vals[0]:<26} {vals[1]:<26} {vals[2]}")
        print(
            "No search, model call, human grading, or commercial-host connection was performed by this replay."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
