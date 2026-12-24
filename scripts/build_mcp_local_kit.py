"""Produce a deterministic source-only local MCP kit from one explicit Git commit."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

VERSION = "2"
# Deliberately enumerate the exact reviewed source blobs. Never walk the repo, use
# git archive of a directory, consult untracked files, or include dependency binaries.
ALLOWLIST = {
    "backend/app/__init__.py": "backend/app/__init__.py",
    "backend/app/evidence/__init__.py": "backend/app/evidence/__init__.py",
    "backend/app/evidence/identifiers.py": "backend/app/evidence/identifiers.py",
    "backend/app/evidence/service.py": "backend/app/evidence/service.py",
    "backend/app/evidence/mcp_adapter.py": "backend/app/evidence/mcp_adapter.py",
    "backend/app/evidence/stdio_pack.py": "backend/app/evidence/stdio_pack.py",
    "evaluation/mcp_stdio_pack/sample.json": "sample/synthetic.json",
    "evaluation/mcp_local_kit/requirements.txt": "requirements.txt",
    "evaluation/mcp_local_kit/constraints-py312.txt": "constraints-py312.txt",
    "evaluation/mcp_local_kit/README.md": "README.md",
    "evaluation/mcp_local_kit/LICENSING.md": "LICENSING.md",
    "evaluation/mcp_local_kit/verify.py": "verify.py",
    "evaluation/mcp_local_kit/smoke.py": "smoke.py",
    "evaluation/mcp_local_kit/ci_smoke.py": "ci_smoke.py",
}
MAX_BLOB = 4 * 1024 * 1024


def sha(content):
    return hashlib.sha256(content).hexdigest()


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    ).stdout


def checked_blob(repo: Path, commit: str, source: str) -> bytes:
    line = git(repo, "ls-tree", commit, "--", source)
    fields = line.rstrip(b"\n").split(b"\t")
    if len(fields) != 2 or fields[1].decode("utf-8") != source:
        raise ValueError("Not a single allowlisted Git path")
    mode, kind, oid = fields[0].split()
    if mode not in (b"100644", b"100755") or kind != b"blob":
        raise ValueError("Allowlisted path is not a regular file")
    content = git(repo, "cat-file", "blob", oid.decode("ascii"))
    if not content or len(content) > MAX_BLOB:
        raise ValueError("Allowlisted blob violates size bound")
    return content


def build(repo: Path, commit: str) -> bytes:
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Use a full lowercase 40-hex commit SHA")
    if git(repo, "cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("SHA is not a Git commit")
    # The builder must itself be from this same committed snapshot.
    snapshot_builder = checked_blob(repo, commit, "scripts/build_mcp_local_kit.py")
    if snapshot_builder != Path(__file__).read_bytes():
        raise ValueError("Builder differs from requested commit")
    data = {
        dest: checked_blob(repo, commit, source) for source, dest in ALLOWLIST.items()
    }
    manifest = {
        "schema": "ecargo-mcp-local-kit-manifest-v1",
        "kit_version": VERSION,
        "source_commit": commit,
        "files": {
            dest: {"bytes": len(data[dest]), "sha256": sha(data[dest])}
            for dest in sorted(data)
        },
    }
    data["MANIFEST.json"] = (
        json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    ).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer, "w", compression=zipfile.ZIP_STORED, allowZip64=False
    ) as z:
        for name, content in sorted(data.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = zipfile.ZIP_STORED
            z.writestr(entry, content)
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    a = parser.parse_args()
    try:
        content = build(a.repo.resolve(), a.commit)
        out = a.output_dir / f"ecargo-mcp-local-kit-v{VERSION}-{a.commit[:12]}.zip"
        with out.open("xb") as f:
            f.write(content)
        print(
            json.dumps(
                {
                    "kit_version": VERSION,
                    "source_commit": a.commit,
                    "bytes": len(content),
                    "sha256": sha(content),
                }
            )
        )
    except (ValueError, OSError, subprocess.SubprocessError):
        # Raw Git error text may contain repository paths or unrelated metadata.
        raise SystemExit(
            "Build rejected; verify commit, reviewed allowlist, matching builder and output directory"
        )


if __name__ == "__main__":
    main()
