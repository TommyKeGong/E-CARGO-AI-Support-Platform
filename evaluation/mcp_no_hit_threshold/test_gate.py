"""Pure fictional gate checks; no real question, corpus, or rank access."""

import unittest
from types import SimpleNamespace

from app.evidence.service import Evidence, EvidenceService
from run import PRINCIPAL, LocalResearchRepository, gate, observe


def make(source, text, principal=PRINCIPAL):
    item = Evidence(
        source,
        "edition",
        "p1",
        "Fiction",
        text,
        "https://example.invalid/" + source,
        1,
        "10.5555/" + source,
    )
    return SimpleNamespace(evidence=item, recipients=(principal,))


class Tests(unittest.TestCase):
    def fixture(self, hidden=False):
        rows = [
            make("alpha", "common amber"),
            make("beta", "common silver"),
            make("gamma", "common green"),
        ]
        if hidden:
            rows += [
                make("hidden-" + str(i), "common amber", "other") for i in range(6)
            ]
        repo = LocalResearchRepository({x.evidence.id: x for x in rows})
        svc = EvidenceService(repo, retrieval_mode="bm25")
        return svc, repo

    def test_empty_and_no_qualifying_terms(self):
        svc, repo = self.fixture()
        r = observe(svc, PRINCIPAL, "ghost")
        self.assertEqual(r["baseline"], [])
        self.assertEqual(r["candidate"], [])
        self.assertEqual(
            gate(
                "10 2 xy!",
                {"results": [repo.visible(PRINCIPAL)[0].listing()]},
                repo.visible(PRINCIPAL),
            ),
            {"results": []},
        )

    def test_oov_denominator(self):
        svc, _repo = self.fixture()
        r = observe(svc, PRINCIPAL, "amber unicorn nebula")
        self.assertTrue(r["baseline"])
        self.assertEqual(r["candidate"], [])
        hit = observe(svc, PRINCIPAL, "amber")
        self.assertEqual(hit["baseline"], hit["candidate"])

    def test_common_only_and_full_list(self):
        svc, repo = self.fixture()
        r = observe(svc, PRINCIPAL, "common")
        self.assertTrue(r["baseline"])
        self.assertEqual(r["candidate"], [])
        original = svc.search(PRINCIPAL, "common amber")
        self.assertGreater(len(original["results"]), 1)
        self.assertIs(gate("common amber", original, repo.visible(PRINCIPAL)), original)

    def test_hidden_not_in_df(self):
        svc, _repo = self.fixture()
        hidden, hidden_repo = self.fixture(hidden=True)
        self.assertEqual(len(hidden_repo.visible(PRINCIPAL)), 3)
        self.assertEqual(
            observe(svc, PRINCIPAL, "amber"), observe(hidden, PRINCIPAL, "amber")
        )
        self.assertEqual(observe(hidden, "other-unknown", "amber")["candidate"], [])

    def test_identifiers_preserved(self):
        svc, _ = self.fixture(hidden=True)
        for text in (
            "DOI 10.5555/alpha no matching word",
            "DOI 10.5555/hidden-0",
            "DOI 10.5555/unknown",
        ):
            r = observe(svc, PRINCIPAL, text)
            self.assertEqual(r["baseline"], r["candidate"])
        self.assertTrue(observe(svc, PRINCIPAL, "DOI 10.5555/alpha")["candidate"])
        self.assertEqual(
            observe(svc, PRINCIPAL, "DOI 10.5555/hidden-0")["candidate"], []
        )

    def test_fail_closed(self):
        svc, repo = self.fixture()
        original = svc.search(PRINCIPAL, "amber")
        original["results"][0]["id"] = "unapproved"
        with self.assertRaises(ValueError):
            gate("amber", original, repo.visible(PRINCIPAL))
        broken = SimpleNamespace(search=lambda *_: original, repository=repo)
        result = observe(broken, PRINCIPAL, "amber")
        self.assertEqual(result["status"], "candidate_error")
        self.assertIsNone(result["candidate"])


if __name__ == "__main__":
    unittest.main()
