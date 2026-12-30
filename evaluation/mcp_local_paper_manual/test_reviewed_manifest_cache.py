"""Run existing manifest contract against cache candidate plus warm controls."""
import os
from unittest.mock import patch

from ecargo_evidence_local.service import EvidenceService

import test_reviewed_manifest as original
from reviewed_manifest import ReviewedManifestRepository, confirmation, read_local


class CacheManifestTests(original.ManifestTests):
    def setUp(self):
        super().setUp()
        self.repo = ReviewedManifestRepository(
            self.fx.manifest, self.fx.directory, self.fx.grants,
            confirmation(self.fx.manifest.read_bytes()), cache_validated=True,
        )
        self.svc = EvidenceService(self.repo, retrieval_mode="bm25")
        self.cap = self.repo.capability

    def warm(self):
        out = self.repo.visible(self.cap)
        self.assertEqual(len(out), len(self.fx.approved_ids))
        self.assertEqual(set(self.repo._cache[1]), set(self.fx.approved_ids))
        return out

    def test_warm_exact_order_and_scope_parity(self):
        expected = self.warm()
        self.assertEqual(self.repo.visible(self.cap), expected)
        with patch("reviewed_manifest.read_local", wraps=read_local) as read:
            self.assertIn("amber", self.svc.fetch(self.cap, self.fx.approved_ids[0])["text"])
        pdfs = [call.args[0].name for call in read.call_args_list
                if call.args[0].suffix == ".pdf"]
        self.assertEqual(pdfs, ["alder.pdf"])

    def test_warm_withdrawal_and_regrant(self):
        self.warm()
        revoked = self.fx.approved_ids[0]
        self.fx.grant(self.fx.approved_ids[1:])
        with self.assertRaises(LookupError):
            self.svc.fetch(self.cap, revoked)
        self.assertNotIn(revoked, self.repo._cache[1])
        self.assertNotIn(revoked, {x.id for x in self.repo.visible(self.cap)})
        self.fx.grant(self.fx.approved_ids)
        self.assertIn("amber", self.svc.fetch(self.cap, revoked)["text"])

    def test_warm_same_size_same_mtime_changed_pdf(self):
        self.warm()
        path = self.fx.directory / "alder.pdf"
        before = path.stat()
        old = path.read_bytes()
        changed = old.replace(b"amber", b"sable", 1)
        self.assertNotEqual(changed, old)
        self.assertEqual(len(changed), len(old))
        path.write_bytes(changed)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(self.repo.visible(self.cap), ())
        self.assertEqual(self.repo._cache[1], {})
        with self.assertRaises(LookupError):
            self.svc.fetch(self.cap, self.fx.approved_ids[0])

    def test_warm_capability_isolation_and_corrupt_grants(self):
        self.warm()
        with patch("reviewed_manifest.read_local", wraps=read_local) as read:
            self.assertEqual(self.repo.visible(object()), ())
            self.assertEqual(self.repo.visible("local-human"), ())
        read.assert_not_called()
        self.fx.grant(self.fx.approved_ids, external_transfer=True)
        self.assertEqual(self.repo.visible(self.cap), ())
        self.assertEqual(self.repo._cache[1], {})

    def test_warm_changed_manifest(self):
        self.warm()
        self.fx.write_manifest({**self.fx.doc, "unexpected": True})
        self.assertEqual(self.repo.visible(self.cap), ())
        self.assertEqual(self.repo._cache[1], {})
