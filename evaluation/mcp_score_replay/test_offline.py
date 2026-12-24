"""Frozen-score reproduction must not silently accept an altered academic record."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "mcp_replay", ROOT / "scripts/verify_mcp_evidence_benchmark.py"
)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class OfflineTest(unittest.TestCase):
    def test_checkout(self):
        result = replay.score(ROOT)
        self.assertEqual(result["frozen_input_files_verified"], 13)
        self.assertEqual(result["historical_wire_runs_replayed"], 2)
        self.assertEqual(result["score_tables_recomputed"], 4)
        self.assertEqual(result["historical_fetch_calls_per_run"], 165)
        self.assertEqual(result["historical_search_calls_per_run"], 36)
        self.assertEqual(
            [x["p1s_both_complete_packed"] for x in result["completed_evidence_sets"]],
            [1, 0, 1],
        )

    def test_lineendings_and_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            staged = Path(temp)
            for relative, wanted in replay.PINS.values():
                src = ROOT / relative
                content, _ = replay.checked(src.read_bytes(), wanted)
                dest = staged / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content.replace(b"\n", b"\r\n"))
            result = replay.score(staged)
            self.assertEqual(
                result["crlf_checkout_files_canonicalized"], len(replay.PINS)
            )
            question = staged / replay.PINS["questions"][0]
            question.write_bytes(question.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "Frozen bytes"):
                replay.score(staged)
            question.unlink()
            with self.assertRaisesRegex(ValueError, "Missing"):
                replay.score(staged)


if __name__ == "__main__":
    unittest.main()
