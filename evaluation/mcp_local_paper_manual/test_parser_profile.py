"""Profile mismatch and cross-version grant replay tests; no PDF input."""
import json
import os
import unittest
from unittest.mock import patch

from reviewed_manifest import (
    CANDIDATE_EXTRACTION_PROFILE, EXTRACTION_PROFILE_ENV, GRANTS,
    LEGACY_EXTRACTION_PROFILE, confirmation, grant_profile_valid, parse_grants,
    profiled_grants, require_runtime,
)


class ParserProfileTests(unittest.TestCase):
    def test_wrong_installed_profile_denied(self):
        active = require_runtime()
        other = (CANDIDATE_EXTRACTION_PROFILE if active == LEGACY_EXTRACTION_PROFILE
                 else LEGACY_EXTRACTION_PROFILE)
        for profile in (other, "invalid-profile"):
            with patch.dict(os.environ, {EXTRACTION_PROFILE_ENV: profile}):
                with self.assertRaises(ValueError):
                    require_runtime()

    def test_cross_profile_grants_rejected_and_confirmation_version_bound(self):
        active = require_runtime()
        baseline = {"schema": GRANTS, "manifest_sha256": "a" * 64,
                    "ids": [], "external_transfer": False}
        candidate = {**baseline, "extraction_profile": CANDIDATE_EXTRACTION_PROFILE}
        correct, wrong = ((baseline, candidate) if active == LEGACY_EXTRACTION_PROFILE
                          else (candidate, baseline))
        self.assertEqual(profiled_grants(baseline), correct)
        self.assertTrue(grant_profile_valid(correct))
        self.assertEqual(parse_grants(json.dumps(correct).encode(), "a" * 64, set()), set())
        with self.assertRaises(ValueError):
            parse_grants(json.dumps(wrong).encode(), "a" * 64, set())
        wrong["extraction_profile"] = "wrong"
        with self.assertRaises(ValueError):
            parse_grants(json.dumps(wrong).encode(), "a" * 64, set())
        self.assertEqual(CANDIDATE_EXTRACTION_PROFILE in confirmation(b"fixture"),
                         active == CANDIDATE_EXTRACTION_PROFILE)


if __name__ == "__main__":
    unittest.main()
