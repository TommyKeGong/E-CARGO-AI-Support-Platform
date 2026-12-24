"""Invented metadata; no native retrieval or labels."""

import unittest

from preflight import assess

PIN = {
    "fiction": {
        "pdf_sha256": "a" * 64,
        "doi": "10.1234/invented",
        "physical_pages": 1,
        "a0_count": 1,
        "a0_characters": 100,
        "a0_max": 100,
    }
}
BASE = {
    "source": "fiction",
    "doi": "10.1234/invented",
    "edition_sha256": "a" * 64,
    "physical_page": 1,
    "start": 0,
    "end": 100,
    "unicode_chars": 100,
    "utf8_bytes": 100,
    "text_sha256": "b" * 64,
    "release_authority": False,
    "production_id": False,
}
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
A0 = {**BASE, "original_metadata_id": "invented", "license_url": LICENSE}
A1 = {
    **BASE,
    "geometry_id": "invented-a1",
    "license_url": LICENSE,
    "components": [
        {
            k: A0[k]
            for k in (
                "original_metadata_id",
                "physical_page",
                "start",
                "end",
                "text_sha256",
                "unicode_chars",
                "utf8_bytes",
            )
        }
    ],
}


class GateTests(unittest.TestCase):
    def test_identity_no_duplicate(self):
        r = assess([A0], [A1], [], PIN)
        self.assertEqual(r["decision"], "NO_REAL_MATRIX")
        self.assertIn("identical", r["A1"])
        self.assertIn("below minimum", r["B"])
        self.assertEqual(r["real_search_calls"], 0)

    def test_wrong_hash_and_extra_label_fail(self):
        for row in ({**A0, "edition_sha256": "c" * 64}, {**A0, "label": 1}):
            with self.assertRaises(ValueError):
                assess([row], [A1], [], PIN)

    def test_wrong_identity_component_fails(self):
        with self.assertRaises(ValueError):
            assess([A0], [{**A1, "components": []}], [], PIN)

    def test_overlap_fails(self):
        with self.assertRaises(ValueError):
            assess([A0, {**A0, "original_metadata_id": "overlap"}], [A1], [], PIN)


if __name__ == "__main__":
    unittest.main()
