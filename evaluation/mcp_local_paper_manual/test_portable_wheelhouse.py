import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from portable_wheelhouse import verify, requirements


class OfflineWheelhouseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.wheels = self.root / "wheels"
        self.wheels.mkdir()
        self.wheel = self.wheels / "fictional_package-1.0-py3-none-any.whl"
        self.wheel.write_bytes(b"fictional wheel bytes; not executable")
        self.manifest = self.root / "manifest.json"
        self.item = {"name": "fictional-package", "version": "1.0",
                     "filename": self.wheel.name, "bytes": self.wheel.stat().st_size,
                     "sha256": hashlib.sha256(self.wheel.read_bytes()).hexdigest()}
        self.data = {"schema": "ecargo-portable-wheelhouse-v1", "target": "cp312-win_amd64",
                     "packages": [self.item]}

    def write(self):
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")
        return hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def test_exact(self):
        self.assertEqual(verify(self.wheels, self.manifest, self.write()), self.data)
        self.assertEqual(requirements(self.data), "fictional-package==1.0 --hash=sha256:"
                         + self.item["sha256"] + "\n")

    def test_wrong_digest(self):
        self.write()
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, "0" * 64)

    def test_mutated_wheel(self):
        checksum = self.write()
        self.wheel.write_bytes(b"x" * self.item["bytes"])
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, checksum)

    def test_extra_wheel(self):
        checksum = self.write()
        (self.wheels / "extra.whl").write_bytes(b"extra")
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, checksum)

    def test_missing_wheel(self):
        checksum = self.write()
        self.wheel.unlink()
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, checksum)

    def test_wrong_target(self):
        self.data["target"] = "other"
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, self.write())

    def test_duplicate_item(self):
        self.data["packages"].append(self.item)
        with self.assertRaises(ValueError):
            verify(self.wheels, self.manifest, self.write())


if __name__ == "__main__":
    unittest.main()
