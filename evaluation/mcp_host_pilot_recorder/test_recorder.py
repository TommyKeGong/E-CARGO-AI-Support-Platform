import copy
import json
import unittest
from pathlib import Path

from recorder import report

HERE = Path(__file__).parent


class Tests(unittest.TestCase):
    def fixture(self):
        return json.loads((HERE / "fictional-example.json").read_text())

    def test_blank(self):
        r = report(json.loads((HERE / "blank-template.json").read_text()))
        self.assertEqual(r["paired_questions"], 0)
        self.assertEqual(r["quality"]["mcp"]["scores"]["correctness"]["denominator"], 0)

    def test_matched_and_blocked(self):
        r = report(self.fixture())
        self.assertEqual(r["paired_questions"], 1)
        self.assertEqual(r["counts"]["mcp"]["blocked_rights"], 1)
        self.assertEqual(
            r["quality"]["no_material"]["scores"]["citation_exactness"]["denominator"],
            0,
        )
        self.assertEqual(
            r["quality"]["direct_material"]["scores"]["citation_exactness"]["fail"], 1
        )
        self.assertEqual(r["quality"]["mcp"]["scores"]["citation_exactness"]["pass"], 1)
        self.assertEqual(r["observations"]["mcp"]["fetch_calls"], 2)
        self.assertEqual(r["observations"]["mcp"]["revocation"]["denied"], 1)

    def test_mismatch(self):
        f = self.fixture()
        f["runs"][1]["contract"]["version"] = "different"
        r = report(f)
        self.assertEqual(r["paired_questions"], 0)
        self.assertIn(
            "direct_material:contract_mismatch", r["comparability"][0]["reasons"]
        )

    def test_unobservable(self):
        f = self.fixture()
        f["runs"][2]["tool_trace"] = None
        r = report(f)
        self.assertEqual(r["paired_questions"], 0)
        self.assertIn("mcp:tool_use_unobservable", r["comparability"][0]["reasons"])

    def test_invalid(self):
        for mutation in ("duplicate", "enum", "evidence", "blocked_score"):
            f = self.fixture()
            if mutation == "duplicate":
                f["runs"].append(copy.deepcopy(f["runs"][0]))
            elif mutation == "enum":
                f["runs"][0]["status"] = "wrong"
            elif mutation == "evidence":
                f["runs"][2]["tool_trace"]["receipts"][0]["page"] = 99
            else:
                f["runs"][-1]["review"] = f["runs"][0]["review"]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                report(f)

    def test_unsupported_host_and_unobservable(self):
        f = self.fixture()
        f["runs"][-1]["status"] = "unsupported_host"
        f["runs"][-2]["status"] = "unobservable"
        r = report(f)
        self.assertEqual(r["counts"]["mcp"]["unsupported_host"], 1)
        self.assertEqual(r["counts"]["direct_material"]["unobservable"], 1)
        self.assertEqual(r["paired_questions"], 1)

    def test_incomplete_material(self):
        f = self.fixture()
        f["runs"][1]["actual_evidence"]["seen"] = []
        f["runs"][1]["actual_evidence"]["visible_chars"] = 0
        r = report(f)
        self.assertEqual(r["paired_questions"], 0)
        self.assertIn(
            "direct_material:direct_material_incomplete",
            r["comparability"][0]["reasons"],
        )

    def test_complete_trace_and_exposure_consistency(self):
        for case in (
            "receipt_wrong_item",
            "receipt_wrong_edition",
            "fetch_not_seen",
            "zero_chars",
            "empty_seen_chars",
            "direct_fetch",
            "no_material_fetch",
            "extra_private_field",
        ):
            f = self.fixture()
            mcp = f["runs"][2]
            other = copy.deepcopy(f["preregistered"]["evidence"][0])
            other["id"] = "fictional-card-b"
            f["preregistered"]["evidence"].append(other)
            f["preregistered"]["contract"]["pool"].append(other["id"])
            if case == "receipt_wrong_item":
                mcp["tool_trace"]["receipts"] = [other]
            elif case == "receipt_wrong_edition":
                mcp["tool_trace"]["receipts"][0]["edition"] = "0" * 64
            elif case == "fetch_not_seen":
                mcp["actual_evidence"]["seen"] = [other]
            elif case == "zero_chars":
                mcp["actual_evidence"]["visible_chars"] = 0
            elif case == "empty_seen_chars":
                mcp["actual_evidence"]["seen"] = []
                mcp["actual_evidence"]["fetched"] = []
            elif case == "direct_fetch":
                f["runs"][1]["actual_evidence"]["fetched"] = [
                    f["preregistered"]["evidence"][0]
                ]
            elif case == "no_material_fetch":
                f["runs"][0]["actual_evidence"] = {
                    "seen": [other],
                    "fetched": [other],
                    "visible_chars": 3,
                }
            else:
                mcp["tool_trace"]["raw_token"] = "fictional-not-a-secret"
            with self.subTest(case=case), self.assertRaises(ValueError):
                report(f)

    def test_observed_zero_and_search_only_included(self):
        for calls in (0, 1):
            f = self.fixture()
            mcp = f["runs"][2]
            mcp["actual_evidence"] = {"seen": [], "fetched": [], "visible_chars": 0}
            mcp["tool_trace"] = {
                "search_calls": calls,
                "fetch_calls": 0,
                "receipts": [],
            }
            mcp["review"]["correctness"] = "fail"
            mcp["review"]["points"]["color"] = "missing"
            mcp["review"]["claim_support"] = "fail"
            mcp["review"]["point_support"]["color"] = "unsupported"
            result = report(f)
            self.assertEqual(result["paired_questions"], 1)
            self.assertEqual(result["observations"]["mcp"]["search_calls"], calls)
            self.assertEqual(
                result["quality"]["mcp"]["scores"]["correctness"]["fail"], 1
            )
            self.assertEqual(result["arm_denominators"]["mcp"]["completed"], 1)

    def test_no_imputed_zero(self):
        f = self.fixture()
        f["runs"][2]["review"]["claim_support"] = "not_assessed"
        r = report(f)
        self.assertEqual(
            r["quality"]["mcp"]["scores"]["claim_support"]["denominator"], 0
        )
        self.assertEqual(r["quality"]["mcp"]["scores"]["claim_support"]["fail"], 0)


if __name__ == "__main__":
    unittest.main()
