import json
import unittest

from retrieval_experiments import (
    binary_rank_metrics,
    classify_intent,
    diversify_by_source,
    expand_domain_query,
    phrase_match_score,
    reciprocal_rank_fusion,
)

from app.rag.evidence import Evidence
from app.rag.providers import OllamaProvider, ProviderOutputError


class RetrievalExperimentTests(unittest.TestCase):
    def test_intent_classifier_has_specific_and_safe_fallbacks(self) -> None:
        self.assertEqual(classify_intent("What is the E-CARGO model?").name, "definition")
        self.assertEqual(
            classify_intent("Which papers discuss E-CARGO applications?").name, "publication"
        )
        self.assertEqual(
            classify_intent("How many roles may an agent take in GMRA?").name, "mathematical"
        )
        self.assertEqual(
            classify_intent("How does robust collaborative filtering use trust records?").name,
            "general",
        )
        self.assertEqual(classify_intent("Unclear wording with no research cue").name, "general")

    def test_abbreviation_expansion_preserves_gra_and_gmra(self) -> None:
        expanded = expand_domain_query("Compare GRA and GMRA role assignment")
        self.assertIn("group multi-role assignment", expanded)
        self.assertIn("group role assignment", expanded)
        self.assertNotEqual("group role assignment", "group multi-role assignment")

    def test_ambiguous_ct_is_not_expanded(self) -> None:
        self.assertEqual(expand_domain_query("How is CT used?"), "How is CT used?")

    def test_expansion_limit_is_enforced(self) -> None:
        expanded = expand_domain_query("E-CARGO RBC GRA GMRA", max_expansions=1)
        self.assertLessEqual(len(expanded.split()) - len("E-CARGO RBC GRA GMRA".split()), 6)

    def test_phrase_score_is_bounded_and_rewards_verified_phrase(self) -> None:
        exact = phrase_match_score(
            "group role assignment", "The group role assignment is constrained."
        )
        unrelated = phrase_match_score("group role assignment", "A service handles user data.")
        self.assertGreaterEqual(exact, 0.0)
        self.assertLessEqual(exact, 1.0)
        self.assertGreater(exact, unrelated)

    def test_rrf_uses_rank_and_deduplicates_per_list(self) -> None:
        self.assertEqual(reciprocal_rank_fusion([["a", "a", "b"], ["b", "c"]], k=1)[0], "b")
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion([["a"]], k=0)

    def test_source_diversity_round_robins_without_dropping_candidates(self) -> None:
        ranked = ["a1", "a2", "b1", "c1"]
        result = diversify_by_source(ranked, {"a1": "A", "a2": "A", "b1": "B", "c1": "C"})
        self.assertEqual(result, ["a1", "b1", "c1", "a2"])
        self.assertEqual(set(result), set(ranked))

    def test_binary_metrics_have_expected_reciprocal_rank_and_ndcg(self) -> None:
        metrics = binary_rank_metrics(["a", "b", "c"], {"c"}, cutoff=3)
        self.assertAlmostEqual(metrics["recall"], 1.0)
        self.assertAlmostEqual(metrics["reciprocal_rank"], 1 / 3)
        self.assertAlmostEqual(metrics["ndcg"], 1 / 2)

    def test_provider_maps_evidence_reference_to_real_record_and_rejects_out_of_range(self) -> None:
        evidence = [
            Evidence(
                document_id="DOC-123",
                source_filename="paper.pdf",
                chunk_id="DOC-123-C0001-example",
                pdf_page_number=2,
                chunk_text="An evidence statement.",
                similarity_score=0.8,
            )
        ]
        valid = json.dumps(
            {"response": json.dumps({"answer": "Claim.", "citations": [{"evidence_ref": 1}]})}
        ).encode()
        output = OllamaProvider._parse_response(valid, evidence)
        self.assertEqual(output.citations[0].document_id, evidence[0].document_id)
        self.assertEqual(output.citations[0].chunk_id, evidence[0].chunk_id)

        invalid = json.dumps(
            {"response": json.dumps({"answer": "Claim.", "citations": [{"evidence_ref": 2}]})}
        ).encode()
        with self.assertRaises(ProviderOutputError):
            OllamaProvider._parse_response(invalid, evidence)


if __name__ == "__main__":
    unittest.main()
