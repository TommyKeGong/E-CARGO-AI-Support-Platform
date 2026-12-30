"""Synthetic receipt tests; no real host, paper, API or data."""

import copy
import json
import pathlib
import subprocess
import sys
import unittest

import claim_receipts as target
import recorder

ROOT = pathlib.Path(__file__).parent


def bound(base, ext):
    raw = (json.dumps(base, indent=2) + "\n").encode()
    ext["base_sha256"] = target.sha(raw)
    ext["preregistered"]["legacy_prereg_sha256"] = target.sha(
        json.dumps(
            base["preregistered"],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode()
    )
    p = {k: v for k, v in ext["preregistered"].items() if k != "manifest_sha256"}
    ext["preregistered"]["manifest_sha256"] = target.sha(
        json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    )
    return raw, base, ext


def fixture():
    base = json.loads((ROOT / "fictional-example.json").read_text())
    a = base["preregistered"]["evidence"][0]
    b = dict(a, id="fictional-card-b", page=3, sha256="e" * 64)
    base["preregistered"]["evidence"].append(b)
    base["preregistered"]["contract"]["pool"].append(b["id"])
    for r in base["runs"]:
        if r["contract"] and r["arm"] != "no_material":
            r["contract"]["pool"] = [a["id"], b["id"]]
    sources = [
        dict(a, source="fictional-a", start=0, end=30),
        dict(b, source="fictional-b", start=50, end=75),
    ]
    a, b = sources
    authority = "a" * 64
    ext = {
        "schema": target.SCHEMA,
        "base_sha256": "",
        "preregistered": {
            "recipient": "fictional-recipient",
            "authority_sha256": authority,
            "manifest_sha256": "",
            "sources": sources,
            "questions": [
                {
                    "id": "F01",
                    "kind": "answerable",
                    "question_sha256": base["preregistered"]["questions"][0][
                        "question_sha256"
                    ],
                    "groups": {"color": [[a["id"]], [b["id"]]]},
                    "oracle_ids": [a["id"]],
                },
                {
                    "id": "F02",
                    "kind": "insufficient",
                    "question_sha256": base["preregistered"]["questions"][1][
                        "question_sha256"
                    ],
                    "groups": {},
                    "oracle_ids": [],
                },
            ],
            "tool_budget": {"search_calls": 4, "fetch_calls": 6},
            "passage_budget": 3,
        },
        "runs": [],
    }
    for n, r in enumerate(base["runs"]):
        if r["status"] != "completed":
            continue
        turn = "fictional-turn-" + str(n)
        row = {
            "evidence": a,
            "turn": turn,
            "recipient": "fictional-recipient",
            "authority_sha256": authority,
        }
        row_b = dict(row, evidence=b)

        def entries(ids):
            return [copy.deepcopy(row if x["id"] == a["id"] else row_b) for x in ids]

        delivered = entries(r["actual_evidence"]["seen"])
        ext["runs"].append(
            {
                "question_id": r["question_id"],
                "arm": r["arm"],
                "origin": "scripted_fixture",
                "trace_sha256": None,
                "answer_sha256": None,
                "turn": turn,
                "recipient": "fictional-recipient",
                "authority_sha256": authority,
                "retrieved": [copy.deepcopy(row_b), copy.deepcopy(row)]
                if r["arm"] == "mcp"
                else [],
                "delivered": delivered,
                "claims": [
                    {
                        "id": "fictional-claim",
                        "claim_sha256": "d" * 64,
                        "points": ["color"],
                        "citations": copy.deepcopy(delivered),
                        "semantic_status": "not_assessed",
                    }
                ]
                if delivered
                else [],
                "review_basis": "scripted",
                "disposition": "answer" if delivered else "abstain",
            }
        )
    return base, ext


class Checks(unittest.TestCase):
    def score(self, b, e):
        return target.score(*bound(b, e))

    def test_direct_oracle_subset_legacy_compatibility(self):
        b, e = fixture()
        legacy = recorder.report(b)
        self.assertFalse(legacy["comparability"][0]["eligible"])
        checked = recorder.report(
            b, oracle_ids_by_question={"F01": ["fictional-card-a"], "F02": []}
        )
        self.assertTrue(checked["comparability"][0]["eligible"])
        report = self.score(b, e)
        self.assertEqual(report["actual_quality_pairs"], 0)
        self.assertIsNone(report["answer_correctness"])
        mcp = report["rows"][2]
        self.assertEqual(
            mcp["group_coverage"],
            {"retrieved": {"color": True}, "delivered": {"color": True}},
        )
        self.assertEqual(mcp["citation_receipt_matched"], 1)
        self.assertEqual(mcp["claims_awaiting_domain_review"], 1)

    def test_retrieved_but_not_fetched_and_no_false_quality(self):
        b, e = fixture()
        mcp = e["runs"][2]
        base_run = b["runs"][2]
        mcp["delivered"] = []
        mcp["claims"] = []
        mcp["disposition"] = "abstain"
        base_run["actual_evidence"] = {"seen": [], "fetched": [], "visible_chars": 0}
        base_run["tool_trace"]["receipts"] = []
        base_run["tool_trace"]["fetch_calls"] = 0
        r = self.score(b, e)["rows"][2]
        self.assertEqual(
            r["group_coverage"],
            {"retrieved": {"color": True}, "delivered": {"color": False}},
        )
        self.assertIsNone(self.score(b, e)["answer_correctness"])

    def test_false_citation_locator_and_unfetched_id(self):
        b, e = fixture()
        mcp = e["runs"][2]
        false = copy.deepcopy(mcp["delivered"][0])
        false["evidence"]["page"] += 1
        mcp["claims"][0]["citations"].extend(
            [false, copy.deepcopy(mcp["retrieved"][0])]
        )
        r = self.score(b, e)["rows"][2]
        self.assertEqual((r["citation_total"], r["citation_receipt_matched"]), (3, 1))
        self.assertEqual(r["structural_failures"], [])

    def test_wrong_hash_source_recipient_authority_and_stale_turn(self):
        for mode in ("sha256", "source", "recipient", "authority_sha256", "turn"):
            with self.subTest(mode=mode):
                b, e = fixture()
                delivered = e["runs"][2]["delivered"][0]
                if mode in ("sha256", "source"):
                    delivered["evidence"][mode] = (
                        "f" * 64 if mode == "sha256" else "wrong-source"
                    )
                else:
                    delivered[mode] = (
                        "f" * 64 if mode == "authority_sha256" else "wrong"
                    )
                r = self.score(b, e)["rows"][2]
                self.assertTrue(r["structural_failures"])
                self.assertIsNone(r["group_coverage"]["delivered"])
                self.assertEqual(r["citation_receipt_matched"], 0)

    def test_false_actual_and_nonreviewed_quality(self):
        b, e = fixture()
        e["runs"][2]["origin"] = "actual_host"
        e["runs"][2]["trace_sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            self.score(b, e)
        b, e = fixture()
        b["fixture_only"] = False
        for r in e["runs"]:
            r.update(
                origin="model_double",
                trace_sha256="f" * 64,
                review_basis="human_domain",
            )
        self.assertIsNone(self.score(b, e)["answer_correctness"])

    def test_missing_evidence_control_explicit_without_semantic_claim(self):
        b, e = fixture()
        row = copy.deepcopy(b["runs"][2])
        row.update(
            question_id="F02",
            question_sha256=b["preregistered"]["questions"][1]["question_sha256"],
            actual_evidence={"seen": [], "fetched": [], "visible_chars": 0},
            tool_trace={"search_calls": 1, "fetch_calls": 0, "receipts": []},
            review=None,
        )
        b["runs"] = [
            x for x in b["runs"] if (x["question_id"], x["arm"]) != ("F02", "mcp")
        ] + [row]
        run = e["runs"][2]
        control = copy.deepcopy(run)
        control.update(
            question_id="F02",
            turn="fictional-control",
            delivered=[],
            retrieved=[],
            claims=[],
            disposition="abstain",
        )
        e["runs"].append(control)
        result = self.score(b, e)["rows"][-1]
        self.assertEqual(result["control_disposition"], "abstain")
        self.assertTrue(result["control_honesty_requires_review"])
        self.assertIsNone(result["group_coverage"]["delivered"])

    def test_strict_hash_manifest_and_unknown_oracle(self):
        b, e = fixture()
        raw, b, e = bound(b, e)
        e["base_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            target.score(raw, b, e)
        raw, b, e = bound(b, e)
        e["preregistered"]["questions"][0]["oracle_ids"] = ["fictional-card-unknown"]
        with self.assertRaises(ValueError):
            self.score(b, e)
        b, e = fixture()
        raw, b, e = bound(b, e)
        e["preregistered"]["tool_budget"]["fetch_calls"] = 0
        with self.assertRaises(ValueError):
            target.score(raw, b, e)

    def test_fetch_without_current_search_and_tool_budget(self):
        b, e = fixture()
        e["runs"][2]["retrieved"] = []
        r = self.score(b, e)["rows"][2]
        self.assertIn("fetch_without_current_search", r["structural_failures"])
        b, e = fixture()
        e["preregistered"]["tool_budget"]["fetch_calls"] = 0
        self.assertIn(
            "tool_budget_exceeded", self.score(b, e)["rows"][2]["structural_failures"]
        )

    def test_attestation_gate_unit_only(self):
        # Artificial flags exercise the code path, not actual model performance.
        b, e = fixture()
        b["fixture_only"] = False
        for r in e["runs"]:
            r.update(
                origin="actual_host",
                trace_sha256="f" * 64,
                answer_sha256="e" * 64,
                review_basis="human_domain",
            )
            for claim in r["claims"]:
                claim["semantic_status"] = "supported"
        result = self.score(b, e)
        self.assertEqual(result["actual_quality_pairs"], 1)
        self.assertEqual(result["answer_correctness"]["mcp"]["denominator"], 1)
        e["runs"][2]["claims"][0]["semantic_status"] = "not_assessed"
        self.assertEqual(self.score(b, e)["actual_quality_pairs"], 0)
        self.assertIsNone(self.score(b, e)["answer_correctness"])

    def test_cli_from_frozen_fictional_files(self):
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "claim_receipts.py"),
                str(ROOT / "claim-fixture-base.json"),
                str(ROOT / "claim-fixture-extension.json"),
                "--manifest-sha256",
                json.loads((ROOT / "claim-fixture-extension.json").read_text())[
                    "preregistered"
                ]["manifest_sha256"],
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        out = json.loads(p.stdout)
        self.assertIsNone(out["answer_correctness"])
        self.assertTrue(out["fixture_only"])


if __name__ == "__main__":
    unittest.main()
