import unittest

from app.evidence.local_preview import READER, sample_releases
from app.evidence.service import EvidenceService, MemoryRepository


class ModeTests(unittest.TestCase):
    def test_no_dense_in_lexical_and_legacy_default(self):
        repo = MemoryRepository(sample_releases(8765))
        calls = []

        def dense(_, rows):
            calls.append(True)
            return [r.id for r in reversed(rows)]

        old = EvidenceService(repo)
        lexical = EvidenceService(repo, dense=dense, retrieval_mode="bm25")
        for query in ("irrelevant-word", "assignment"):
            self.assertEqual(lexical.search(READER, query), old.search(READER, query))
        self.assertFalse(calls)
        self.assertTrue(
            EvidenceService(repo, dense=dense, retrieval_mode="dense").search(READER, "zzzzz")[
                "results"
            ]
        )
        self.assertEqual(calls, [True])
        for mode in ("dense", "custom"):
            with self.assertRaises(ValueError):
                EvidenceService(repo, retrieval_mode=mode)
