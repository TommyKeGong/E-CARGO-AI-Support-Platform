"""CLI integration and transaction controls using generated fictional PDFs only."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ecargo_evidence_local.service import EvidenceService

import reviewed_grants as cli
from reviewed_manifest import confirmation, sha
from test_reviewed_manifest import Fixture, write_pdf

SCRIPT = Path(__file__).with_name("reviewed_grants.py")


class GrantCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo-fictional-operator-")
        self.addCleanup(self.temp.cleanup)
        self.fx = Fixture(self.temp.name)
        self.confirm = confirmation(self.fx.manifest.read_bytes())
        self.ids = self.fx.approved_ids

    def args(self, command, *, action="set", ids=(), clear=False, token=None, target=None,
             manifest_confirmation=None):
        args = [sys.executable, "-B", str(SCRIPT), command, "--manifest", str(self.fx.manifest)]
        if command == "inspect":
            return args
        args += [
            "--source-directory", str(self.fx.directory),
            "--grants", str(target or self.fx.grants),
            "--manifest-confirmation", manifest_confirmation or self.confirm,
            "--action", action,
        ]
        for item_id in ids:
            args += ["--id", item_id]
        if clear:
            args.append("--clear")
        if token is not None:
            args += ["--confirm-plan", token]
        return args

    def call(self, command, *, ok=True, **kwargs):
        process = subprocess.run(
            self.args(command, **kwargs), capture_output=True, text=True, timeout=30,
        )
        if ok:
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertFalse(process.stderr)
            result = json.loads(process.stdout)
            self.assertNotIn("Fictional amber index cards", process.stdout)
            self.assertNotIn(str(self.fx.root), process.stdout)
            return result
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(process.stdout, "")
        self.assertNotIn(str(self.fx.root), process.stderr)
        return process

    def grants(self):
        return json.loads(self.fx.grants.read_bytes())["ids"]

    def assert_no_artifacts(self):
        self.assertFalse(self.fx.grants.with_name(self.fx.grants.name + ".lock").exists())
        self.assertEqual(list(self.fx.root.glob(".ecargo-grant-*.tmp")), [])

    def test_inspect_metadata_only_with_missing_pdfs(self):
        expected = self.fx.grants.read_bytes()
        for file in self.fx.directory.glob("*.pdf"):
            file.unlink()
        result = self.call("inspect")
        self.assertEqual(result["status"], "metadata_only_not_approved")
        self.assertEqual(result["manifest_confirmation"], self.confirm)
        self.assertEqual(len(result["local_display_candidates"]), 3)
        self.assertEqual(self.fx.grants.read_bytes(), expected)

    def test_plan_no_write_then_apply_and_live_repo(self):
        repo = self.fx.repo()
        service = EvidenceService(repo, retrieval_mode="bm25")
        before = self.fx.grants.read_bytes()
        self.assertIn("amber", service.fetch(repo.capability, self.ids[0])["text"])
        plan = self.call("plan", ids=[self.ids[-1]])
        self.assertEqual(plan["status"], "dry_run")
        self.assertEqual(plan["previous_grants_sha256"], sha(before))
        self.assertEqual(plan["desired_count"], 1)
        self.assertEqual(len(plan["validated_source_editions"]), 1)
        self.assertEqual(set(plan["validated_excerpt_digests"]), {self.ids[-1]})
        self.assertFalse(plan["external_transfer"])
        self.assertEqual(self.fx.grants.read_bytes(), before)
        result = self.call("apply", ids=[self.ids[-1]], token=plan["plan_confirmation"])
        self.assertEqual(result["status"], "applied")
        self.assertEqual(sha(self.fx.grants.read_bytes()), plan["next_grants_sha256"])
        self.assertEqual(self.grants(), [self.ids[-1]])
        self.assertEqual(service.search(repo.capability, "amber"), {"results": []})
        self.assertIn("violet", service.fetch(repo.capability, self.ids[-1])["text"])
        self.assert_no_artifacts()

    def test_missing_grant_can_be_created_only_after_explicit_plan(self):
        self.fx.grants.unlink()
        plan = self.call("plan", ids=[self.ids[0]])
        self.assertIsNone(plan["previous_grants_sha256"])
        self.assertFalse(self.fx.grants.exists())
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"])
        self.assertEqual(self.grants(), [self.ids[0]])
        self.assert_no_artifacts()

    def test_stale_previous_snapshot_and_changed_paths_refuse_without_write(self):
        plan = self.call("plan", ids=[self.ids[0]])
        target = self.fx.root / "other.json"
        target.write_bytes(self.fx.grants.read_bytes())
        other_before = target.read_bytes()
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"],
                  target=target, ok=False)
        self.assertEqual(target.read_bytes(), other_before)
        self.fx.grant([self.ids[1]])
        before = self.fx.grants.read_bytes()
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"], ok=False)
        self.assertEqual(self.fx.grants.read_bytes(), before)
        self.assert_no_artifacts()

    def test_changed_source_refused_but_withdrawal_can_remove_damaged_source(self):
        repo = self.fx.repo()
        service = EvidenceService(repo, retrieval_mode="bm25")
        plan = self.call("plan", ids=[self.ids[0]])
        write_pdf(self.fx.directory / "alder.pdf", ["Changed fictional source."])
        before = self.fx.grants.read_bytes()
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"], ok=False)
        self.assertEqual(self.fx.grants.read_bytes(), before)
        revoke = self.call("plan", action="withdraw", ids=self.ids[:2])
        self.assertEqual(set(revoke["withdrawn_ids"]), set(self.ids[:2]))
        self.call("apply", action="withdraw", ids=self.ids[:2], token=revoke["plan_confirmation"])
        self.assertEqual(self.grants(), [self.ids[-1]])
        self.assertIn("violet", service.fetch(repo.capability, self.ids[-1])["text"])

    def test_manifest_changed_after_plan_refuses(self):
        plan = self.call("plan", ids=[self.ids[0]])
        old = self.fx.grants.read_bytes()
        self.fx.manifest.write_bytes(self.fx.manifest.read_bytes() + b" ")
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"], ok=False)
        self.assertEqual(self.fx.grants.read_bytes(), old)
        self.assert_no_artifacts()

    def test_invalid_or_ambiguous_selection_and_confirmation(self):
        before = self.fx.grants.read_bytes()
        for options in (
            {"ids": []},
            {"ids": [self.ids[0]], "clear": True},
            {"ids": [self.ids[0], self.ids[0]]},
            {"ids": ["ev1_" + "f" * 64]},
            {"ids": [self.fx.doc["items"][-1]["id"]]},
            {"action": "withdraw", "clear": True},
            {"ids": [self.ids[0]], "manifest_confirmation": "wrong"},
            {"ids": [self.ids[0]], "target": self.fx.manifest},
        ):
            with self.subTest(options=options):
                self.call("plan", ok=False, **options)
                self.assertEqual(self.fx.grants.read_bytes(), before)
        self.call("apply", ids=[self.ids[0]], token="wrong", ok=False)
        self.assertEqual(self.fx.grants.read_bytes(), before)
        self.assert_no_artifacts()

    def test_ambiguous_repeated_cli_options_rejected(self):
        before = self.fx.grants.read_bytes()
        for extra in (["--action", "withdraw"], ["--manifest=" + str(self.fx.manifest)]):
            rival = subprocess.run(
                self.args("plan", ids=[self.ids[0]]) + extra,
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(rival.returncode, 2)
            self.assertEqual(rival.stdout, "")
            self.assertEqual(self.fx.grants.read_bytes(), before)

    def test_clear_explicit_and_withdraw_only_current(self):
        plan = self.call("plan", clear=True)
        self.call("apply", clear=True, token=plan["plan_confirmation"])
        self.assertEqual(self.grants(), [])
        before = self.fx.grants.read_bytes()
        self.call("plan", action="withdraw", ids=[self.ids[0]], ok=False)
        self.assertEqual(self.fx.grants.read_bytes(), before)

    def test_existing_writer_lock_never_auto_removed(self):
        plan = self.call("plan", ids=[self.ids[0]])
        lock = self.fx.grants.with_name(self.fx.grants.name + ".lock")
        lock.write_bytes(b"another cooperating writer")
        before = self.fx.grants.read_bytes()
        self.call("apply", ids=[self.ids[0]], token=plan["plan_confirmation"], ok=False)
        self.assertEqual(lock.read_bytes(), b"another cooperating writer")
        self.assertEqual(self.fx.grants.read_bytes(), before)

    def test_concurrent_plans_only_one_writer_wins(self):
        first = self.call("plan", ids=[self.ids[0]])
        second = self.call("plan", ids=[self.ids[-1]])
        a = subprocess.Popen(
            self.args("apply", ids=[self.ids[0]], token=first["plan_confirmation"]),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        b = subprocess.Popen(
            self.args("apply", ids=[self.ids[-1]], token=second["plan_confirmation"]),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        a.communicate(timeout=30)
        b.communicate(timeout=30)
        self.assertEqual(sorted((a.returncode, b.returncode)), [0, 1])
        winner = self.ids[0] if a.returncode == 0 else self.ids[-1]
        self.assertEqual(self.grants(), [winner])
        self.assert_no_artifacts()

    def test_failed_atomic_replace_preserves_existing_bytes(self):
        before = self.fx.grants.read_bytes()
        plan_args = cli.make_plan(
            self.fx.manifest, self.fx.directory, self.fx.grants, self.confirm,
            "set", [self.ids[0]], False,
        )
        with patch.object(cli.os, "replace", side_effect=OSError("fictional fault")):
            with cli.writer_lock(self.fx.grants), self.assertRaises(OSError):
                cli.install(*plan_args, approved_plan=plan_args[1])
        self.assertEqual(self.fx.grants.read_bytes(), before)
        self.assert_no_artifacts()

    def test_post_replace_readback_failure_is_not_reported_as_unchanged(self):
        args = cli.make_plan(
            self.fx.manifest, self.fx.directory, self.fx.grants, self.confirm,
            "set", [self.ids[0]], False,
        )
        original_read = cli.read_local

        def read_with_fault(path, limit):
            if path == self.fx.grants and sha(path.read_bytes()) == args[0]["next_grants_sha256"]:
                raise OSError("fictional post-commit verification fault")
            return original_read(path, limit)

        with patch.object(cli, "read_local", side_effect=read_with_fault):
            with cli.writer_lock(self.fx.grants), self.assertRaises(cli.CommitUncertain):
                cli.install(*args, approved_plan=args[1])
        self.assertEqual(self.grants(), [self.ids[0]])
        self.assert_no_artifacts()

    def test_file_changes_between_plan_recompute_and_install_fail_closed(self):
        before = self.fx.grants.read_bytes()
        args = cli.make_plan(
            self.fx.manifest, self.fx.directory, self.fx.grants, self.confirm,
            "set", [self.ids[0]], False,
        )
        write_pdf(self.fx.directory / "alder.pdf", ["Changed before atomic replacement."])
        with cli.writer_lock(self.fx.grants), self.assertRaises(ValueError):
            cli.install(*args, approved_plan=args[1])
        self.assertEqual(self.fx.grants.read_bytes(), before)
        self.assert_no_artifacts()


if __name__ == "__main__":
    unittest.main()
