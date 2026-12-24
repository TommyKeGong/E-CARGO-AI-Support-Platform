"""Portable tests use exclusively locally authored synthetic inputs."""

import unittest
from dataclasses import replace

from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.item = Evidence(
            "doc",
            "v1",
            "u1",
            "Sample",
            "One amber river",
            "https://example.invalid/authorized-u1",
            4,
            "10.5555/amber",
        )
        self.row = Release(self.item, frozenset({"Ada"}), True)
        self.locked = replace(self.item, source="locked", text="Hidden thistle", doi="10.5555/hide")
        self.uncleared = replace(self.item, source="pending", text="Pending saffron", doi=None)
        self.repo = MemoryRepository(
            (
                self.row,
                Release(self.locked, frozenset({"Bob"}), True),
                Release(self.uncleared, frozenset({"Ada"})),
            )
        )
        self.svc = EvidenceService(self.repo)

    def test_empty_unmatched_and_bounded(self):
        for p, q in ((None, "amber"), ("missing", "amber"), ("Ada", "zzzzz")):
            self.assertEqual(self.svc.search(p, q), {"results": []})
        for q in ("", " \t ", "a" * 513):
            with self.assertRaises(ValueError):
                self.svc.search("Ada", q)
        with self.assertRaises(ValueError):
            replace(self.item, text="x" * 3601)

    def test_authorization_before_rank_and_fallback(self):
        calls = []

        def dense(q, items):
            calls.append(tuple(i.id for i in items))
            return [self.locked.id, self.uncleared.id, self.item.id, self.item.id]

        svc = EvidenceService(self.repo, dense)
        self.assertEqual(svc.search("Ada", "zzzz")["results"], [self.item.listing()])
        self.assertEqual(calls, [(self.item.id,)])
        self.assertEqual(svc.search("Ada", "10.5555/hide"), {"results": []})
        self.assertEqual(svc.search(None, "amber"), {"results": []})
        self.assertEqual(len(calls), 1)
        self.assertEqual(svc.search("Bob", "10.5555/hide")["results"], [self.locked.listing()])

    def test_fetch_indistinguishable_and_rechecks_grants(self):
        self.assertEqual(self.svc.fetch("Ada", self.item.id)["text"], self.item.text)
        for p, i in (
            ("Bob", self.item.id),
            ("Ada", self.locked.id),
            ("Ada", self.uncleared.id),
            ("Ada", "ev1_" + "0" * 64),
            (None, self.item.id),
        ):
            with self.assertRaisesRegex(LookupError, "^Evidence unavailable$"):
                self.svc.fetch(p, i)
        self.repo.replace((replace(self.row, external_transfer=False),))
        self.assertEqual(self.svc.search("Ada", "amber"), {"results": []})
        with self.assertRaises(LookupError):
            self.svc.fetch("Ada", self.item.id)

    def test_stable_revision_and_packing(self):
        revised = replace(self.item, edition="v2")
        self.assertNotEqual(self.item.id, revised.id)
        self.assertNotEqual(self.item.id, replace(self.item, text="changed").id)
        self.assertEqual(self.item.id, replace(self.item).id)
        self.repo.replace((replace(self.row, evidence=revised),))
        with self.assertRaises(LookupError):
            self.svc.fetch("Ada", self.item.id)
        self.assertEqual(self.svc.fetch("Ada", revised.id)["metadata"]["pdf_page"], 4)

    def test_no_hidden_counts_or_rank_perturbation(self):
        before = self.svc.search("Ada", "amber")
        fillers = [Release(replace(self.item, locator=str(i))) for i in range(55)]
        self.repo.replace((self.row, *fillers))
        self.assertEqual(self.svc.search("Ada", "amber"), before)
        self.repo.replace(
            tuple(replace(self.row, evidence=replace(self.item, locator=str(i))) for i in range(8))
        )
        self.assertEqual(len(self.svc.search("Ada", "amber")["results"]), 5)
