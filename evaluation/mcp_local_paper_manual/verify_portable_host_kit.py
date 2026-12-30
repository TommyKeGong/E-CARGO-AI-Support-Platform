"""Validate the immutable reviewed fictional host source bundle before setup."""
import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path

SCHEMA = "ecargo-reviewed-fictional-host-kit-v1"
FIXED_SCHEMA = "ecargo-reviewed-fictional-host-kit-pypdf72-v1"
WHEEL = "ecargo_evidence_local-1.0.0+git.d2b119bb1884-py3-none-any.whl"
WHEEL_SHA = "dd54b84586a0339809e411a28b7b6e9aa3f90e311e1753e1bd87679c44f4e06e"
FILES = frozenset({
    "README.md", "CONNECTION.md", "constraints-py312.txt", "requirements.txt",
    "reviewed_host_stdio.py", "reviewed_manifest.py", "reviewed_grants.py",
    "reviewed_starter.py", "fictional_pdf.py", "verify_portable_host_kit.py",
    "print_portable_host_config.py", "core/" + WHEEL,
})
FIXED_FILES = FILES | {"wheelhouse-manifest.json", "portable_wheelhouse.py", "parser_compatibility.py",
                       "wheelhouse-requirements.txt"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_bytes(root, relative, maximum):
    path = root / relative
    require(not path.is_symlink() and path.is_file() and
            path.resolve().is_relative_to(root), "Unsafe bundle path")
    if path.parent != root:
        require(not path.parent.is_symlink(), "Unsafe bundle directory")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and 0 < first.st_size <= maximum,
                "Invalid bundle file")
        data = stream.read(maximum + 1)
        last = os.fstat(stream.fileno())
        at_path = path.stat(follow_symlinks=False)
        stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        require(len(data) == first.st_size and stamp(first) == stamp(last) == stamp(at_path),
                "Bundle file changed")
        return data


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate manifest field")
        result[key] = value
    return result


def verify(root, manifest_sha):
    root = Path(root)
    require(root.is_absolute() and root.is_dir() and not root.is_symlink(),
            "Absolute bundle directory required")
    root = root.resolve()
    require(isinstance(manifest_sha, str) and re.fullmatch("[0-9a-f]{64}", manifest_sha),
            "Use independently supplied manifest SHA-256")
    raw = file_bytes(root, "MANIFEST.json", 128 * 1024)
    require(sha(raw) == manifest_sha, "Independent manifest digest mismatch")
    manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    require(isinstance(manifest, dict), "Unexpected bundle manifest")
    fixed = manifest.get("schema") == FIXED_SCHEMA
    files = FIXED_FILES if fixed else FILES
    require(set(manifest) == {
        "schema", "source_commit", "files", "core_wheel_sha256"
    } and manifest["schema"] in {SCHEMA, FIXED_SCHEMA} and
        isinstance(manifest["source_commit"], str) and
        re.fullmatch("[0-9a-f]{40}", manifest["source_commit"]) and
        manifest["core_wheel_sha256"] == WHEEL_SHA and
        isinstance(manifest["files"], dict) and set(manifest["files"]) == files,
        "Unexpected bundle manifest")
    allowed_top = {p.split("/")[0] for p in files} | {"MANIFEST.json"}
    require({p.name for p in root.iterdir()} == allowed_top, "Unexpected bundle entries")
    require(not (root / "core").is_symlink() and
            {p.name for p in (root / "core").iterdir()} == {WHEEL},
            "Unexpected core directory entries")
    for name, item in manifest["files"].items():
        require(isinstance(item, dict) and set(item) == {"bytes", "sha256"} and
                type(item["bytes"]) is int and 0 < item["bytes"] <= 1024 * 1024 and
                isinstance(item["sha256"], str) and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
                "Invalid manifest record")
        data = file_bytes(root, name, item["bytes"])
        require(len(data) == item["bytes"] and sha(data) == item["sha256"], "File digest mismatch")
    require(manifest["files"]["core/" + WHEEL]["sha256"] == WHEEL_SHA, "Core wheel not pinned")
    return {"status": "verified", "files": len(files),
            "extraction_profile": ("pypdf-7.2.0-nfkc-v1" if fixed else "pypdf-6.21.4-nfkc-v1"), "manifest_sha256": manifest_sha,
            "source_commit": manifest["source_commit"], "core_wheel_sha256": WHEEL_SHA}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--manifest-sha256", required=True)
    args = p.parse_args()
    try:
        print(json.dumps(verify(Path(__file__).resolve().parent, args.manifest_sha256),
                         sort_keys=True))
        return 0
    except Exception:
        print("Bundle verification failed. Do not run or install this bundle.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
