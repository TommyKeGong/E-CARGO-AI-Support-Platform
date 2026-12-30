"""Metadata-only synthetic fixtures; no source PDFs or network."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import triage


def fixture():
    doi = "10.5555/fictional"
    return {
        "key": "fictional", "doi": doi, "title": "Fictional metadata test",
        "authors": ["Fictional researcher"], "venue": "Fictional Journal",
        "year": 2026, "online_date": "2026-01-01",
        "publisher_url": "https://fictional.example.invalid/article",
        "publisher_metadata_status": "verified", "publisher_access": "open_access",
        "publisher_license_url": triage.CC_BY, "publisher_display_pages": 3,
        "version_notes_status": "checked",
        "version_notes_url": "https://fictional.example.invalid/article/notes",
        "crossref_url": "https://api.crossref.org/works/" + doi,
        "crossref_status": "verified",
        "crossref_license_records": [{"url": triage.CC_BY, "content_version": "vor",
                                      "start_date": "2026-01-01"}],
        "prior_edition": {"sha256": "a" * 64, "physical_pages": 3,
                          "historical_span_count": 4, "version": "fictional",
                          "record_ref": "synthetic_fixture"},
        "kind": "journal_article", "topic": "assignment_example",
    }


def document(rows):
    return {"schema": triage.SCHEMA, "observed_date": "2026-12-30",
            "metadata_only": True, "sources": rows}


class TriageTests(unittest.TestCase):
    def assert_no_authority(self, row):
        for key in ("local_display_authorized", "external_transfer_authorized",
                    "operator_approval_present", "current_pdf_bytes_reverified",
                    "current_span_review_completed"):
            self.assertIs(row[key], False)
        self.assertEqual(row["current_grants"], 0)

    def test_eligible_is_never_authorized_and_no_network(self):
        with patch("socket.socket", side_effect=AssertionError("network forbidden")):
            row = triage.triage(fixture())
        self.assertEqual(row["status"], "ELIGIBLE_FOR_METADATA_REVIEW")
        self.assertEqual(row["historical_span_count_not_current_grants"], 4)
        self.assert_no_authority(row)

    def test_oa_alone_tdm_only_and_missing_pin_hold(self):
        for change, reason in (
            ({"publisher_license_url": None}, "publisher_cc_by_4_not_established"),
            ({"prior_edition": None}, "no_prior_exact_edition_pin"),
            ({"crossref_license_records": [{"url": "http://example.invalid/tdm",
               "content_version": "tdm", "start_date": "2026-01-01"}]},
             "tdm_only_not_host_redistribution"),
            ({"publisher_access": "unverified"}, "open_access_not_established"),
        ):
            row = triage.triage({**fixture(), **change})
            self.assertEqual(row["status"], "HOLD")
            self.assertIn(reason, row["hold_reasons"])
            self.assert_no_authority(row)

    def test_version_mismatch_and_license_conflict(self):
        for change, reason in (
            ({"publisher_display_pages": 4}, "publisher_display_vs_pinned_page_count_differs"),
            ({"crossref_license_records": [{"url": "https://example.invalid/closed",
                "content_version": "vor", "start_date": "2026-01-01"}]}, "crossref_vor_license_conflict"),
            ({"crossref_status": "unavailable"}, "crossref_metadata_not_verified"),
        ):
            row = triage.triage({**fixture(), **change})
            self.assertIn(reason, row["hold_reasons"])
            self.assertEqual(row["status"], "HOLD")
            self.assert_no_authority(row)

    def test_missing_crossref_license_is_explicit_caution_not_proof_of_denial(self):
        row = triage.triage({**fixture(), "crossref_license_records": [],
                             "publisher_display_pages": None, "version_notes_status": "unavailable"})
        self.assertEqual(row["status"], "ELIGIBLE_FOR_METADATA_REVIEW")
        self.assertEqual(set(row["cautions"]), {
            "crossref_license_not_deposited", "publisher_physical_pdf_count_not_observed",
            "publisher_version_notes_not_rechecked",
        })
        self.assert_no_authority(row)

    def test_unknown_approval_fields_and_bad_identity_reject(self):
        for change in (
            {"external_transfer": True}, {"text": "fictional passage"},
            {"prior_edition": {**fixture()["prior_edition"], "sha256": "not-a-hash"}},
            {"publisher_url": "https://private.example.invalid/article?token=not-accepted"},
            {"doi": "not-an-id"}, {"current_grants": 1},
        ):
            with self.assertRaises(ValueError):
                triage.triage({**fixture(), **change})

    def test_sort_duplicate_and_zero_transfer(self):
        a = fixture()
        b = copy.deepcopy(a)
        b.update(key="alpha", doi="10.5555/alpha", crossref_url="https://api.crossref.org/works/10.5555/alpha")
        left = triage.assess(document([a, b]))
        right = triage.assess(document([b, a]))
        self.assertEqual(left, right)
        self.assertEqual(left["current_grants_created"], 0)
        self.assertEqual(left["external_transfers"], 0)
        self.assertEqual(left["historical_spans_not_current_grants"], 8)
        with self.assertRaises(ValueError):
            triage.assess(document([a, copy.deepcopy(a)]))

    def test_actual_cli_bounded_inventory_and_repeat(self):
        script = Path(triage.__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="ecargo public review ") as tmp:
            path = Path(tmp) / "metadata.json"
            path.write_text(json.dumps(document([fixture()])), encoding="utf-8")
            command = [sys.executable, "-B", str(script), "--inventory", str(path)]
            runs = [subprocess.run(command, capture_output=True, check=True) for _ in range(2)]
            self.assertEqual(runs[0].stdout, runs[1].stdout)
            self.assertEqual(json.loads(runs[0].stdout)["current_grants_created"], 0)
            path.write_text('{"metadata_only":true,"metadata_only":false}', encoding="utf-8")
            denied = subprocess.run(command, capture_output=True)
            self.assertEqual(denied.returncode, 1)
            self.assertEqual(json.loads(denied.stdout)["status"], "invalid_inventory")


if __name__ == "__main__":
    unittest.main()
