"""Verify an extracted source-only kit, without importing third-party dependencies."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

EXPECTED = {
    "backend/app/__init__.py",
    "backend/app/evidence/__init__.py",
    "backend/app/evidence/identifiers.py",
    "backend/app/evidence/service.py",
    "backend/app/evidence/mcp_adapter.py",
    "backend/app/evidence/stdio_pack.py",
    "sample/synthetic.json",
    "requirements.txt",
    "constraints-py312.txt",
    "README.md",
    "LICENSING.md",
    "verify.py",
    "smoke.py",
    "ci_smoke.py",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(root: Path):
    manifest_path = root / "MANIFEST.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("No regular manifest")
    manifest = json.loads(manifest_path.read_bytes())
    if (
        set(manifest) != {"schema", "kit_version", "source_commit", "files"}
        or manifest["schema"] != "ecargo-mcp-local-kit-manifest-v1"
        or manifest["kit_version"] != "2"
        or not re.fullmatch("[0-9a-f]{40}", manifest["source_commit"])
        or set(manifest["files"]) != EXPECTED
    ):
        raise ValueError("Manifest schema or allowlist mismatch")
    files = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Symlinks not allowed")
        if path.is_file():
            files.add(path.relative_to(root).as_posix())
    if files != EXPECTED | {"MANIFEST.json"}:
        raise ValueError("Extracted files differ from reviewed allowlist")
    for name, record in manifest["files"].items():
        data = (root / name).read_bytes()
        if record != {"bytes": len(data), "sha256": digest(data)}:
            raise ValueError("File digest or size mismatch")
    return {
        "manifest_verified": True,
        "file_count": len(EXPECTED),
        "kit_version": manifest["kit_version"],
        "source_commit": manifest["source_commit"],
        "manifest_sha256": digest(manifest_path.read_bytes()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    a = p.parse_args()
    try:
        print(json.dumps(verify(a.root.resolve()), sort_keys=True))
    except (ValueError, OSError, TypeError, KeyError):
        raise SystemExit("Kit verification failed")


if __name__ == "__main__":
    main()
