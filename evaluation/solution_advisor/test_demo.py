from __future__ import annotations

import unittest

from evaluation.solution_advisor.demo import build_demo


class DemoTests(unittest.TestCase):
    def test_complete_demo_is_synthetic_and_never_claims_a_solution(self) -> None:
        result = build_demo()
        summary = result["summary"]
        state = result["state"]
        self.assertEqual(result["demo_kind"], "SYNTHETIC_FIXTURE_ONLY")
        self.assertEqual(summary["agent_count"], 3)
        self.assertEqual(summary["role_count"], 3)
        self.assertEqual(summary["resolved_blocking_clarifications"], 1)
        self.assertEqual(summary["unresolved_blocking_clarifications"], 0)
        self.assertEqual(summary["readiness"], "READY_FOR_HUMAN_REVIEW")
        self.assertEqual(summary["mathematical_feasibility"], "NOT_ESTABLISHED")
        self.assertFalse(summary["mathematical_model_ready"])
        self.assertFalse(summary["solver_ready"])
        self.assertTrue(summary["events_all_synthetic"])
        self.assertEqual(
            summary["explicit_source_spans_exact"],
            9,
        )
        self.assertEqual(summary["correction_source_spans_exact"], 4)
        self.assertTrue(all(event["synthetic_fixture"] for event in state["events"]))


if __name__ == "__main__":
    unittest.main()
