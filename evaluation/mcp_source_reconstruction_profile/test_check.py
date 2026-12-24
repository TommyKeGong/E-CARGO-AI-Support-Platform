import unittest
from pathlib import Path

from check import (
    EDITION,
    exact_result,
    load_manifest,
    match,
    metadata,
    normalize,
    pin,
    sha,
)


class Integrity(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("a-\nb  ﬁ"), "ab fi")

    def test_page_and_span_are_distinct(self):
        pages = {1: "abc xyz", 2: "def"}
        refs = {1: sha(b"abc xyz"), 2: sha(b"def")}
        spans = [
            {
                "physical_page": 1,
                "start_char": 0,
                "end_char": 3,
                "excerpt_sha256": sha(b"abc"),
            }
        ]
        self.assertEqual(match(pages, refs, spans)["pages_exact"], 2)
        pages[1] = "abc changed"
        self.assertEqual(match(pages, refs, spans)["pages_exact"], 1)
        self.assertEqual(match(pages, refs, spans)["spans_exact"], 1)
        pages[1] = "xxx changed"
        self.assertEqual(match(pages, refs, spans)["spans_exact"], 0)

    def test_manifest_duplicate_key(self):
        with self.assertRaises(ValueError):
            load_manifest(b'{"x":1,"x":2}')

    def test_pin_missing_or_tampered(self):
        with self.assertRaises(FileNotFoundError):
            pin(Path(__file__).with_name("not-a-real-source.pdf"), "0" * 64)
        with self.assertRaises(ValueError):
            pin(Path(__file__), "0" * 64)

    def test_manifest_noninteger_fields(self):
        pages = [
            {
                "edition": EDITION,
                "paper": "gmraccf",
                "physical_pdf_page": p,
                "normalized_chars": 10,
                "normalized_page_sha256": sha(b"0123456789"),
            }
            for p in range(1, 16)
        ]
        spans = [
            {
                "edition": EDITION,
                "physical_page": (i % 12) + 1,
                "start_char": i // 12,
                "end_char": i // 12 + 1,
                "unicode_chars": 1,
                "excerpt_sha256": sha(b"0"),
                "normalized_page_sha256": sha(b"0123456789"),
            }
            for i in range(69)
        ]
        refs, lengths, valid_spans = metadata({"bank": spans}, pages)
        self.assertEqual((len(refs), len(lengths), len(valid_spans)), (15, 15, 69))
        for field, value in (
            ("physical_page", True),
            ("start_char", 0.0),
            ("end_char", "1"),
            ("unicode_chars", True),
        ):
            broken = [dict(x) for x in spans]
            broken[0][field] = value
            with self.assertRaises(ValueError):
                metadata({"bank": broken}, pages)
        for field, value in (("physical_pdf_page", True), ("normalized_chars", 10.0)):
            broken = [dict(x) for x in pages]
            broken[0][field] = value
            with self.assertRaises(ValueError):
                metadata({"bank": spans}, broken)
        with self.assertRaises(ValueError):
            metadata({"bank": spans}, pages + [pages[0]])

    def test_full_exact_gate_not_overridable_by_span_match_only(self):
        result = {
            "pages_exact": 15,
            "pages_total": 15,
            "spans_exact": 69,
            "spans_total": 69,
            "referenced_pages_exact": 12,
            "referenced_pages_total": 12,
        }
        self.assertTrue(exact_result(result, {1: 1}, {1: "x"}))
        self.assertFalse(exact_result({**result, "pages_exact": 14}, {1: 1}, {1: "x"}))
        self.assertFalse(exact_result({**result, "spans_exact": 68}, {1: 1}, {1: "x"}))
        self.assertFalse(exact_result(result, {1: 2}, {1: "x"}))
