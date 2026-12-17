from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.benchmarks.run_contract import (
    Eligibility,
    artifact_digest,
    parse_result_artifact,
    sha,
    validate_manifest_v1,
    validate_result_identity,
)
from evaluation.solution_advisor.score import (
    aggregate_v1_case_scores,
    evaluate,
    phase31a_case_gold,
    score_case,
    score_fields,
    score_v1_case,
)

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

    def test_phase31a_cases_are_synthetic_and_quote_anchored(self) -> None:
        path = ROOT / "evaluation" / "solution_advisor" / "phase31a_cases.json"
        dataset = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(dataset["schema_version"], 1)
        self.assertEqual(
            [case["case_id"] for case in dataset["cases"]],
            ["sa-01", "sa-02", "sa-03", "sa-04", "sa-05", "sa-06"],
        )
        for case in dataset["cases"]:
            self.assertTrue(case["description"])
            self.assertTrue(case["oracle"])
            if "model_ready" in case["expected"]:
                self.assertIs(case["expected"]["model_ready"], False)
            if "readiness" in case["expected"]:
                self.assertEqual(case["expected"]["readiness"], "INCOMPLETE")
            self.assertEqual(
                case["expected"].get("feasibility", "NOT_ESTABLISHED"), "NOT_ESTABLISHED"
            )
            for quote in case["quotes"].values():
                self.assertIn(quote, case["description"])
            gold = phase31a_case_gold(case)
            self.assertEqual(gold["case_id"], case["case_id"])
            self.assertIsNone(gold["expected_families"]["qualifications"])

    def test_fixture_never_counts_as_model(self) -> None:
        run_id = "25a8b29e-449b-4516-90cc-12dccba405fe"
        manifest_value = {
            "schema_version": 1,
            "lane": "ADVISOR",
            "run_id": run_id,
            "intent": "DIAGNOSTIC",
            "git_commit": "7ed46b81f33b0b0fe85f1e44ced72b4bed57bb31",
            "dataset_sha256": sha({"cases": []}),
            "conditions": [
                {
                    "condition_id": "fixture",
                    "kind": "FIXTURE",
                    "provider": "synthetic-fixture",
                    "model_id": "synthetic-fixture-v1",
                    "execution_location": "local",
                }
            ],
            "cases": [
                {
                    "case_id": "sa-01",
                    "condition_id": "fixture",
                    "input_sha256": sha({"description": "synthetic", "title": "Synthetic"}),
                }
            ],
        }
        manifest = validate_manifest_v1(manifest_value)

        def artifact_for(kind: str) -> dict:
            record = {
                "schema_version": 1,
                "identity": {
                    "run_id": run_id,
                    "case_id": "sa-01",
                    "condition_id": "fixture",
                    "attempt": 1,
                },
                "capture_status": "COMPLETED",
                "input_sha256": sha({"description": "synthetic", "title": "Synthetic"}),
                "dataset_sha256": sha({"cases": []}),
                "observed": {
                    "source": "CLI_RESULT",
                    "kind": "FIXTURE",
                    "provider": "synthetic-fixture",
                    "model_id": "synthetic-fixture-v1",
                    "execution_location": "local",
                },
                "outcome": "DRAFT_EXTRACTED",
                "answer_sha256": None,
                "evidence": {
                    "status": "UNAVAILABLE",
                    "model_visible": None,
                    "model_visible_sha256": None,
                    "ui_displayed": None,
                    "ui_displayed_sha256": None,
                },
                "identity_status": "UNVERIFIED",
                "eligibility": "NONE",
                "reasons": [],
                "state": {
                    "specification": {
                        "agents": [],
                        "roles": [],
                        "qualifications": [],
                        "objectives": [],
                        "constraints": [],
                    }
                },
            }
            if kind != "FIXTURE":
                record["observed"]["kind"] = kind
            record["artifact_sha256"] = artifact_digest(record)
            return record

        valid = parse_result_artifact(artifact_for("FIXTURE"))
        valid_decision = validate_result_identity(manifest, valid)
        self.assertEqual(
            (valid_decision.identity_status, valid_decision.eligibility),
            ("VERIFIED", Eligibility.ENGINEERING_FIXTURE),
        )
        fixture_score = score_v1_case(
            {"case_id": "sa-01", "expected_families": {}}, valid, valid_decision
        )
        fixture_aggregate = aggregate_v1_case_scores([fixture_score])
        self.assertEqual(
            (fixture_aggregate["fixture_rows"], fixture_aggregate["model_rows"]), (1, 0)
        )
        model_manifest_value = dict(manifest_value)
        model_manifest_value["conditions"] = [{**manifest_value["conditions"][0], "kind": "MODEL"}]
        model_manifest = validate_manifest_v1(model_manifest_value)
        mismatch = validate_result_identity(
            model_manifest, parse_result_artifact(artifact_for("FIXTURE"))
        )
        self.assertEqual(
            (mismatch.identity_status, mismatch.eligibility), ("CONFIG_MISMATCH", Eligibility.NONE)
        )
        self.assertIn("RUN_KIND_MISMATCH", mismatch.reasons)

    def test_unknown_explicit_zero_and_absent_are_distinct(self) -> None:
        gold = {
            "case_id": "sa-02",
            "aliases": {"role": {"r-night": ["Night"], "r-day": ["Day"]}},
            "expected_families": {"roles": [["ROLE", "r-night"], ["ROLE", "r-day"]]},
            "unknown_checks": [
                {
                    "family": "role",
                    "key": "r-night",
                    "field": "minimum_staff",
                    "expected": "KNOWN_ZERO",
                },
                {"family": "role", "key": "r-day", "field": "minimum_staff", "expected": "UNKNOWN"},
            ],
        }

        def make_state(reverse=False, include_day=True, day_value=None):
            night = {
                "entity_id": "role-1",
                "name": "Night",
                "minimum_staff": {"state": "KNOWN", "value": 0, "unit": "person"},
                "provenance": {},
            }
            day = {
                "entity_id": "role-2",
                "name": "Day",
                "minimum_staff": {"state": "UNKNOWN", "value": None},
                "provenance": {},
            }
            if day_value is not None:
                day["minimum_staff"] = {"state": "KNOWN", "value": day_value, "unit": "person"}
            roles = [night, day] if include_day else [night]
            if reverse:
                roles.reverse()
            return {
                "specification": {
                    "original_description": "synthetic",
                    "roles": roles,
                    "agents": [],
                    "groups": [],
                    "resources": [],
                    "qualifications": [],
                    "objectives": [],
                    "constraints": [],
                    "readiness": {"status": "INCOMPLETE"},
                }
            }

        artifact = SimpleNamespace(
            capture_status="COMPLETED", state=make_state(), answer_sha256=None
        )
        decision = SimpleNamespace(
            eligibility=Eligibility.ENGINEERING_FIXTURE, identity_status="VERIFIED", reasons=()
        )
        first = score_v1_case(gold, artifact, decision)["unknown_value_preservation"]
        reversed_result = score_v1_case(
            gold,
            SimpleNamespace(
                capture_status="COMPLETED", state=make_state(reverse=True), answer_sha256=None
            ),
            decision,
        )["unknown_value_preservation"]
        missing = score_v1_case(
            gold,
            SimpleNamespace(
                capture_status="COMPLETED", state=make_state(include_day=False), answer_sha256=None
            ),
            decision,
        )["unknown_value_preservation"]
        zero_day = score_v1_case(
            gold,
            SimpleNamespace(
                capture_status="COMPLETED", state=make_state(day_value=0), answer_sha256=None
            ),
            decision,
        )["unknown_value_preservation"]
        self.assertEqual((first["passed"], first["checked"]), (2, 2))
        self.assertEqual((reversed_result["passed"], reversed_result["checked"]), (2, 2))
        self.assertEqual((missing["passed"], missing["checked"]), (1, 2))
        self.assertEqual(missing["classifications"]["MISSING_RECORD"], 1)
        self.assertEqual((zero_day["passed"], zero_day["checked"]), (1, 2))
        self.assertEqual(zero_day["classifications"]["WRONG_VALUE"], 1)

    def test_exact_tuple_and_empty_denominators(self) -> None:
        agents = score_fields(
            [["AGENT", "a-ava"], ["AGENT", "a-ben"]],
            [["AGENT", "a-ava"], ["AGENT", "a-ava"], ["AGENT", "__INVALID__"]],
        )
        self.assertEqual(
            (agents["true_positive"], agents["false_positive"], agents["false_negative"]), (1, 2, 1)
        )
        self.assertAlmostEqual(agents["precision"], 1 / 3)
        self.assertAlmostEqual(agents["recall"], 1 / 2)
        self.assertAlmostEqual(agents["f1"], 2 / 5)
        constraints = score_fields(
            [["C", ["a"], "GLOBAL"], ["C", ["b"], "SAME_ROLE"]],
            [["C", ["a"], "GLOBAL"], ["C", ["b"], "GLOBAL"]],
        )
        self.assertEqual(
            (
                constraints["true_positive"],
                constraints["false_positive"],
                constraints["false_negative"],
            ),
            (1, 1, 1),
        )
        first = score_fields([["x"], ["y"]], [["x"], ["x"], ["z"]])
        second = score_fields([["a"], ["b"]], [["a"], ["c"]])
        aggregate = aggregate_v1_case_scores(
            [
                {"status": "SCORED", "families": {"entities": first}},
                {"status": "SCORED", "families": {"entities": second}},
            ]
        )
        self.assertAlmostEqual(aggregate["families"]["entities"]["micro"]["f1"], 4 / 9)
        self.assertAlmostEqual(aggregate["families"]["entities"]["macro_f1"], 0.45)
        self.assertEqual(score_fields([], [])["status"], "NO_ITEMS")
        self.assertIsNone(score_fields([], [])["f1"])
        self.assertEqual(score_fields(None, [["ignored"]])["status"], "UNJUDGED")
        self.assertIsNone(score_fields(None, [["ignored"]])["f1"])
        not_run = SimpleNamespace(capture_status="NOT_RUN", state=None, answer_sha256=None)
        decision = SimpleNamespace(
            eligibility=Eligibility.NONE, identity_status="UNVERIFIED", reasons=("NOT_RUN",)
        )
        self.assertIsNone(score_v1_case({"case_id": "not-run"}, not_run, decision)["score"])
        anchored_gold = {
            "case_id": "span-case",
            "aliases": {"agent": {"a-ava": ["Ava"]}},
            "expected_families": {"agents": [["AGENT", "a-ava"]]},
            "required_anchors": [
                {"source": "description", "quote": "Ava is available."},
                {"source": "description", "quote": "QA is required."},
            ],
        }
        span_state = {
            "specification": {
                "original_description": "Ava is available. QA is required.",
                "agents": [
                    {
                        "entity_id": "agent-1",
                        "name": "Ava",
                        "provenance": {
                            "source_span": {"start": 0, "end": 17, "quote": "Ava is available."}
                        },
                    }
                ],
                "roles": [],
                "groups": [],
                "resources": [],
                "qualifications": [],
                "objectives": [],
                "constraints": [],
                "readiness": {"status": "INCOMPLETE"},
            }
        }
        span_result = score_v1_case(
            anchored_gold,
            SimpleNamespace(capture_status="COMPLETED", state=span_state, answer_sha256=None),
            SimpleNamespace(
                eligibility=Eligibility.ENGINEERING_FIXTURE, identity_status="VERIFIED", reasons=()
            ),
        )
        self.assertEqual(
            (
                span_result["source_spans"]["required_anchors_matched"],
                span_result["source_spans"]["labeled_required_anchors"],
            ),
            (1, 2),
        )

    @unittest.skipUnless(importlib.util.find_spec("pydantic"), "Project backend dependency pydantic is unavailable in this host Python")
    def test_explicit_run_writes_without_overwrite(self) -> None:
        import app.solution_advisor.cli as cli

        run_id = "25a8b29e-449b-4516-90cc-12dccba405fe"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = io.StringIO()
            error = io.StringIO()
            args = [
                "--case",
                "software-team",
                "--provider",
                "fixture",
                "--run-id",
                run_id,
                "--condition-id",
                "fixture",
                "--attempt",
                "1",
            ]
            with (
                patch.object(cli, "PRIVATE_RUN_ROOT", root),
                redirect_stdout(output),
                redirect_stderr(error),
            ):
                first_status = cli.main(args)
            artifacts = list(root.rglob("result-*.json"))
            self.assertEqual(first_status, 0, error.getvalue())
            self.assertEqual(len(artifacts), 1)
            original = artifacts[0].read_bytes()
            record = json.loads(original)
            self.assertEqual(record["identity"]["run_id"], run_id)
            self.assertEqual(record["observed"]["kind"], "FIXTURE")
            self.assertEqual(record["identity_status"], "UNVERIFIED")
            with (
                patch.object(cli, "PRIVATE_RUN_ROOT", root),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                second_status = cli.main(args)
            self.assertEqual(second_status, 2)
            self.assertEqual(artifacts[0].read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
