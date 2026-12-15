from __future__ import annotations

import unittest

from evaluation.benchmarks.source_resolution import _norm, _page_text_match, _source_core


class SourceResolutionTests(unittest.TestCase):
    def test_title_core_normalizes_punctuation_and_subtitle(self) -> None:
        candidate = _source_core("E-CARGO and Role-Based Collaboration: long subtitle")
        filename = _source_core("E‐CARGO and Role‐Based Collaboration")
        self.assertEqual(candidate, filename)

    def test_exact_text_match_is_only_a_string_match_not_gold_support(self) -> None:
        passage = "Role assignment supports a collaboration process."
        self.assertEqual(
            _page_text_match(
                passage, ["Prefix. ROLE assignment supports a collaboration process. Suffix."]
            ),
            "EXACT_NORMALIZED_TEXT_MATCH",
        )
        self.assertEqual(_page_text_match("", ["some content"]), "NO_CANDIDATE_PASSAGE")
        self.assertEqual(_page_text_match("not there", ["some content"]), "PASSAGE_NOT_FOUND")
        self.assertEqual(_norm("Role‐Based"), _norm("Role-Based"))


if __name__ == "__main__":
    unittest.main()
