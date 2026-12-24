"""Version metadata linkage, synthetic package records only."""

import base64
import hashlib
import unittest
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from app.evidence import mcp_adapter as adapter


class VersionStamp(unittest.TestCase):
    def fake(self, package, root, **updates):
        module = root / package / "mcp_adapter.py"
        module.parent.mkdir(exist_ok=True)
        raw = b"# synthetic module bytes"
        module.write_bytes(raw)
        record = SimpleNamespace(
            hash=SimpleNamespace(
                mode="sha256",
                value=base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("="),
            ),
            size=len(raw),
        )

        class Entry:
            hash = record.hash
            size = record.size

            def __str__(self):
                return f"{package}/mcp_adapter.py"

        info = Message()
        info["Name"] = package.replace("_", "-")
        info["Version"] = "1.0.0+git.0123456789ab"
        result = SimpleNamespace(metadata=info, files=[Entry()], locate_file=lambda _: module)
        for k, v in updates.items():
            setattr(result, k, v)
        return module, result

    def test_source_never_consults_installed_metadata(self):
        with patch.object(adapter.metadata, "distribution", side_effect=AssertionError):
            self.assertEqual(adapter._software_version(), "0.1.0")

    def test_two_exact_namespaces(self):
        for name in ("ecargo_evidence_local", "ecargo_evidence_server"):
            with TemporaryDirectory() as tmp:
                path, dist = self.fake(name, Path(tmp))
                with (
                    patch.object(adapter, "__package__", name),
                    patch.object(adapter, "__file__", str(path)),
                    patch.object(adapter.metadata, "distribution", return_value=dist) as lookup,
                ):
                    self.assertEqual(adapter._software_version(), "1.0.0+git.0123456789ab")
                    lookup.assert_called_once_with(name.replace("_", "-"))

    def test_bad_package_metadata_or_record_fails_closed(self):
        name = "ecargo_evidence_local"
        faults = (
            "wrong_name",
            "duplicate_version",
            "bad_version",
            "missing_file",
            "duplicate_record",
            "wrong_type_size",
            "modified_module",
            "wrong_location",
            "unexpected_exception",
        )
        for fault in faults:
            with self.subTest(fault=fault), TemporaryDirectory() as tmp:
                path, dist = self.fake(name, Path(tmp))
                if fault == "wrong_name":
                    dist.metadata.replace_header("Name", "ecargo-evidence-server")
                elif fault == "duplicate_version":
                    dist.metadata["Version"] = "1.2.3"
                elif fault == "bad_version":
                    dist.metadata.replace_header("Version", "1.0.0+workstation.username")
                elif fault == "missing_file":
                    dist.files = []
                elif fault == "duplicate_record":
                    dist.files *= 2
                elif fault == "wrong_type_size":
                    dist.files[0].size = True
                elif fault == "modified_module":
                    path.write_bytes(b"# changed bytes")
                elif fault == "wrong_location":
                    dist.locate_file = lambda _: Path(tmp) / "not-current-module.py"
                elif fault == "unexpected_exception":
                    dist.locate_file = lambda _: (_ for _ in ()).throw(
                        RuntimeError("/private/user")
                    )
                with (
                    patch.object(adapter, "__package__", name),
                    patch.object(adapter, "__file__", str(path)),
                    patch.object(adapter.metadata, "distribution", return_value=dist),
                ):
                    with self.assertRaisesRegex(
                        ValueError, "^Software version unavailable$"
                    ) as raised:
                        adapter._software_version()
                    self.assertIsNone(raised.exception.__cause__)

    def test_unknown_namespace_fails_without_lookup(self):
        with (
            patch.object(adapter, "__package__", "unrelated"),
            patch.object(adapter.metadata, "distribution", side_effect=AssertionError),
        ):
            with self.assertRaisesRegex(ValueError, "^Software version unavailable$"):
                adapter._software_version()
