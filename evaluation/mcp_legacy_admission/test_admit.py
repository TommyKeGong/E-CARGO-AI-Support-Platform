"""Standard-library CLI acceptance using invented ORM identifiers; metadata-only public examples."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from admit import FORMAT, PROFILE, classify, sha

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NOW = 1_800_000_000
SCOPE = sha(b"fictional local review scope")


def fixture():
    doc = {
        "document_id": "DOC-" + "b" * 20,
        "content_hash": "b" * 64,
        "rights_status": "cc_by",
        "page_count": 4,
    }
    chunk = {
        "chunk_id": doc["document_id"] + "-C0000-" + "c" * 16,
        "document_id": doc["document_id"],
        "chunk_index": 0,
        "pdf_page_index": 1,
        "pdf_page_number": 2,
    }
    obs = {
        "chunk_id": chunk["chunk_id"],
        "artifact_sha256": doc["content_hash"],
        "physical_page": 2,
        "start": 10,
        "end": 110,
        "normalized_page_sha256": sha(b"fictional normalized page"),
        "excerpt_sha256": sha(b"fictional excerpt"),
        "profile": PROFILE,
        "edition_review_sha256": sha(b"fictional edition review"),
        "attribution_review_sha256": sha(b"fictional attribution review"),
        "rights_review_sha256": sha(b"fictional rights review"),
        "scope_review_sha256": sha(b"fictional scope review"),
        "reviewed_scope_sha256": SCOPE,
        "review_status": "independent_local_verified",
        "reviewed_at": NOW - 10,
        "expires_at": NOW + 10,
        "rights_finding": "local_review_allowed",
    }
    return {
        "format": FORMAT,
        "candidate_scope_sha256": SCOPE,
        "papers": [doc],
        "paper_chunks": [chunk],
        "observations": [obs],
    }


class Tests(unittest.TestCase):
    def test_positive_and_no_authority(self):
        result = classify(fixture(), NOW)
        self.assertEqual(result["candidate_count"], 1)
        self.assertFalse(result["external_transfer_authorized"])
        self.assertFalse(result["grant_created"])
        self.assertFalse(result["recipient_authorized"])
        self.assertFalse(result["catalog_created"])

    def test_holds(self):
        fields = [
            ("artifact_sha256", "e" * 64),
            ("artifact_sha256", None),
            ("physical_page", 3),
            ("excerpt_sha256", None),
            ("profile", None),
            ("edition_review_sha256", None),
            ("attribution_review_sha256", None),
            ("rights_review_sha256", None),
            ("scope_review_sha256", None),
            ("reviewed_scope_sha256", "e" * 64),
            ("review_status", "pending"),
            ("review_status", "withdrawn"),
            ("expires_at", NOW - 1),
            ("rights_finding", "no_transfer"),
            ("rights_finding", "unknown"),
        ]
        for field, value in fields:
            with self.subTest(field=field, value=value):
                obj = fixture()
                obj["observations"][0][field] = value
                self.assertEqual(classify(obj, NOW)["hold_count"], 1)
        for status in ("unknown", "restricted", "local_only", "no_transfer"):
            obj = fixture()
            obj["papers"][0]["rights_status"] = status
            self.assertEqual(classify(obj, NOW)["hold_count"], 1)
        obj = fixture()
        obj["papers"][0]["content_hash"] = None
        self.assertEqual(classify(obj, NOW)["hold_count"], 1)
        obj = fixture()
        obj["observations"] = []
        self.assertEqual(classify(obj, NOW)["hold_count"], 1)

    def test_fail_closed_duplicates_overlap_and_extra_fields(self):
        for section in ("papers", "paper_chunks", "observations"):
            obj = fixture()
            obj[section] *= 2
            with self.assertRaises(ValueError):
                classify(obj, NOW)
        for field in (
            "grant",
            "source_filename",
            "chunk_text",
            "embedding",
            "dsn",
            "author",
            "email",
        ):
            obj = fixture()
            obj["papers"][0][field] = "never read or echo"
            with self.assertRaises(ValueError):
                classify(obj, NOW)
        obj = fixture()
        c = dict(
            obj["paper_chunks"][0],
            chunk_id=obj["papers"][0]["document_id"] + "-C0001-" + "d" * 16,
            chunk_index=1,
        )
        o = dict(obj["observations"][0], chunk_id=c["chunk_id"], start=30, end=50)
        obj["paper_chunks"].append(c)
        obj["observations"].append(o)
        with self.assertRaises(ValueError):
            classify(obj, NOW)
        obj = fixture()
        obj["paper_chunks"][0]["pdf_page_number"] = 3
        with self.assertRaises(ValueError):
            classify(obj, NOW)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.json"
            obj = fixture()
            obj["observations"][0].update(
                reviewed_at=int(time.time()) - 30, expires_at=int(time.time()) + 300
            )
            path.write_text(json.dumps(obj))
            path.chmod(0o600)
            cmd = [sys.executable, str(HERE / "admit.py"), "--manifest", str(path)]
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(res.stdout)["candidate_count"], 1)
            self.assertEqual(res.stderr, "")
            path.chmod(0o644)
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(json.loads(res.stdout)["status"], "invalid-metadata")
            path.chmod(0o600)
            path.write_text('{"format":"legacy", "format":"duplicate"}')
            self.assertEqual(
                subprocess.run(cmd, capture_output=True, check=False).returncode, 2
            )
            link = Path(tmp) / "link"
            link.symlink_to(path)
            self.assertEqual(
                subprocess.run(
                    [*cmd[:-1], str(link)], capture_output=True, check=False
                ).returncode,
                2,
            )


def demo_real_metadata():
    # Existing exact verified public excerpt metadata, not actual legacy DB records.
    b = (ROOT / "evaluation/mcp_external_source_pairs/bank-verified.json").read_bytes()
    assert sha(b) == "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
    m = (ROOT / "evaluation/mcp_licensed_smoke/manifest.json").read_bytes()
    assert sha(m) == "1ea158b1bbcaf8f03808b064efceef5d2ed6210b5d3e94e0dba56a3a74640e6a"
    meta = json.loads(b)["bank"]
    papers = {r["key"]: r for r in json.loads(m)["articles"]}
    f = fixture()
    f.update(papers=[], paper_chunks=[], observations=[])
    for i, k in enumerate(("agra", "training")):
        r = next(row for row in meta if row["paper"] == k)
        source = papers[k]
        assert source["sha256"] == r["edition"]
        d = {
            "document_id": "DOC-" + r["edition"][:20],
            "content_hash": r["edition"],
            "rights_status": "cc_by",
            "page_count": source["pages"],
        }
        c = {
            "chunk_id": d["document_id"]
            + "-C0000-"
            + sha(f"mock-legacy-chunk-{i}".encode())[:16],
            "document_id": d["document_id"],
            "chunk_index": 0,
            "pdf_page_number": r["physical_page"],
            "pdf_page_index": r["physical_page"] - 1,
        }
        o = copy.deepcopy(fixture()["observations"][0])
        o.update(
            chunk_id=c["chunk_id"],
            artifact_sha256=r["edition"],
            physical_page=r["physical_page"],
            start=r["start_char"],
            end=r["end_char"],
            normalized_page_sha256=r["normalized_page_sha256"],
            excerpt_sha256=r["excerpt_sha256"],
            edition_review_sha256=sha(b),
            attribution_review_sha256=None,
            rights_review_sha256=None,
            scope_review_sha256=None,
            reviewed_scope_sha256=None,
            review_status="pending",
            reviewed_at=int(time.time()) - 30,
            expires_at=int(time.time()) + 300,
            rights_finding="unknown",
        )
        f["papers"].append(d)
        f["paper_chunks"].append(c)
        f["observations"].append(o)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "demo.json"
        path.write_text(json.dumps(f))
        path.chmod(0o600)
        r = subprocess.run(
            [sys.executable, str(HERE / "admit.py"), "--manifest", str(path)],
            capture_output=True,
            text=True,
            check=True,
        )
        actual = json.loads(r.stdout)
        assert (
            actual["hold_count"] == 2
            and actual["candidate_count"] == 0
            and not actual["grant_created"]
        )
    return {
        "sources": 2,
        "exact_geometry_metadata_pinned": True,
        "mock_legacy_ids": True,
        "held": actual["hold_count"],
        "candidate_count": actual["candidate_count"],
        "gaps": [row["gaps"] for row in actual["rows"]],
        "no_source_body_access": True,
    }


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    report = {
        "standard_library_test_methods": result.testsRun,
        "fictional_positive_candidate_only": True,
        "real_metadata_demo": demo_real_metadata(),
        "database_calls": 0,
        "network_calls": 0,
        "grant_created": False,
        "catalog_created": False,
    }
    (HERE / "observed.json").write_text(json.dumps(report, indent=2) + "\n")
