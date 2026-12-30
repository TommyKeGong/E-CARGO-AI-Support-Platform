"""Verify exact extracted kit bytes; no install, credentials or service."""

import argparse
import hashlib
import json
from pathlib import Path

EXPECTED = frozenset(
    {
        "README.md",
        "config.example.json",
        "readers.empty.example.json",
        "readers.fictional.example.json",
        "environment.example.txt",
        "verify_kit.py",
        "requirements.txt",
        "wheel-inventory.json",
        "wheel-build-receipt.json",
        "ecargo_evidence_server-1.0.0+git.c1ad0f9de026-py3-none-any.whl",
    }
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(root, expected_sha):
    manifest = root / "MANIFEST.json"
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError("Manifest missing")
    raw = manifest.read_bytes()
    if sha(raw) != expected_sha:
        raise ValueError("Wrong manifest digest")
    doc = json.loads(raw)
    assert doc["schema"] == "ecargo-remote-operator-kit-v1"
    assert doc["source_commit"] == "c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f"
    assert set(doc["files"]) == EXPECTED
    assert {p.name for p in root.iterdir()} == EXPECTED | {"MANIFEST.json"}
    for name, row in doc["files"].items():
        p = root / name
        assert p.is_file() and not p.is_symlink()
        data = p.read_bytes()
        assert len(data) == row["bytes"] and sha(data) == row["sha256"], name
    print(
        json.dumps(
            {
                "status": "verified",
                "files": len(EXPECTED),
                "source_commit": doc["source_commit"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--manifest-sha", required=True)
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Do not run verifier with optimization")
    try:
        verify(Path(__file__).resolve().parent, args.manifest_sha)
    except (AssertionError, ValueError, OSError, KeyError, TypeError):
        raise SystemExit("Kit verification refused")
