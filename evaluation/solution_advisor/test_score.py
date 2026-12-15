from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from evaluation.solution_advisor.score import evaluate, score_case

ROOT = Path(__file__).resolve().parents[2]
CASE_FILE = ROOT / "evaluation" / "solution_advisor" / "cases.json"


class ScoreHarnessTests(unittest.TestCase):
    def test_scores_expected_entities_constraints_and_exact_spans(self) -> None:
        case = {
            "case_id": "synthetic-case",
            "description": "Ava leads design. Do not assign Bo to design.",
            "expected_category": "ASSIGNMENT",
            "expected_agents": ["Ava", "Bo"],
            "expected_roles": ["design"],
            "expected_constraint_categories": ["CONFLICT"],
            "must_remain_unknown_paths": ["agents[0].availability"],
        }
        quote = "Ava leads design"
        state = {
            "specification": {
                "category": "ASSIGNMENT",
                "agents": [
                    {"name": "Ava", "availability": {"state": "UNKNOWN", "value": None}},
                    {"name": "Bo", "availability": {"state": "UNKNOWN", "value": None}},
                ],
                "roles": [{"name": "design"}],
                "constraints": [
                    {
                        "category": "CONFLICT",
                        "provenance": {
                            "source_span": {
                                "start": 0,
                                "end": len(quote),
                                "quote": quote,
                            }
                        },
                    }
                ],
                "validation": {"mathematical_feasibility": "NOT_ESTABLISHED"},
            }
        }
        result = score_case(case, state)
        self.assertTrue(result["category_correct"])
        self.assertEqual(result["agents"]["f1"], 1.0)
        self.assertEqual(result["constraint_categories"]["f1"], 1.0)
        self.assertEqual(result["source_quote_integrity"]["rate"], 1.0)
        self.assertEqual(result["unknown_value_preservation"]["preserved"], 1)

    def test_manifest_reports_unrun_cases_without_scoring_them(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            report = evaluate(CASE_FILE, Path(temporary))
        self.assertEqual(report["evaluation_kind"], "SYNTHETIC_ENGINEERING_CHECK_NOT_HUMAN_GOLD")
        self.assertEqual(report["case_count"], 12)
        self.assertEqual(report["scored_count"], 0)
        self.assertEqual(len(report["not_run_case_ids"]), 12)

    def test_synthetic_targets_do_not_contain_source_passages(self) -> None:
        data = json.loads(CASE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(data["cases"]), 12)
        for case in data["cases"]:
            self.assertIn("expected_category", case)
            self.assertIn("description", case)
            self.assertNotIn("supporting_passage", case)


if __name__ == "__main__":
    unittest.main()
