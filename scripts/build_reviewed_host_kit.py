"""Deterministic reviewed host source ZIP, from fixed public Git blobs and pinned core."""
import argparse
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

from build_mcp_local_kit import checked_blob, git

PREFIX = "evaluation/mcp_local_paper_manual/"
WHEEL = "ecargo_evidence_local-1.0.0+git.d2b119bb1884-py3-none-any.whl"
WHEEL_SHA = "dd54b84586a0339809e411a28b7b6e9aa3f90e311e1753e1bd87679c44f4e06e"
SOURCES = {
    PREFIX + "PORTABLE_HOST_README.md": "README.md",
    "docs/mcp-reviewed-fictional-host.md": "CONNECTION.md",
    "evaluation/mcp_local_kit/constraints-py312.txt": "constraints-py312.txt",
    PREFIX + "portable-host-requirements.txt": "requirements.txt",
    **{PREFIX + name: name for name in (
        "reviewed_host_stdio.py", "reviewed_manifest.py", "reviewed_grants.py",
        "reviewed_starter.py", "fictional_pdf.py", "verify_portable_host_kit.py",
        "print_portable_host_config.py",
    )},
}
FIXED_SOURCES = {
    **SOURCES,
    PREFIX + "PORTABLE_HOST_FIXED_README.md": "README.md",
    PREFIX + "PORTABLE_HOST_FIXED_CONNECTION.md": "CONNECTION.md",
    PREFIX + "portable-win-amd64-pypdf72-requirements.txt": "requirements.txt",
    PREFIX + "portable-wheelhouse-win-amd64-pypdf72.json": "wheelhouse-manifest.json",
    PREFIX + "portable_wheelhouse.py": "portable_wheelhouse.py",
    PREFIX + "portable-wheelhouse-win-amd64-pypdf72.txt": "wheelhouse-requirements.txt",
    PREFIX + "parser_compatibility.py": "parser_compatibility.py",
}
# Override rather than duplicate destinations in the committed allowlist.
FIXED_SOURCES = {source: dest for source, dest in FIXED_SOURCES.items()
                 if source not in {
                     PREFIX + "PORTABLE_HOST_README.md",
                     "docs/mcp-reviewed-fictional-host.md",
                     PREFIX + "portable-host-requirements.txt",
                 }}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(repo, commit, wheel, fixed=False):
    if not re.fullmatch("[0-9a-f]{40}", commit) or git(repo, "cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Reviewed full commit required")
    if checked_blob(repo, commit, "scripts/build_reviewed_host_kit.py") != Path(__file__).read_bytes().replace(bytes((13,10)), bytes((10,))):
        raise ValueError("Builder differs from reviewed commit")
    if checked_blob(repo, commit, "scripts/build_mcp_local_kit.py") != Path(__file__).with_name(
        "build_mcp_local_kit.py"
    ).read_bytes().replace(bytes((13,10)), bytes((10,))):
        raise ValueError("Shared blob-reader differs from reviewed commit")
    if wheel.name != WHEEL or wheel.is_symlink() or not wheel.is_file() or wheel.stat().st_size > 1024 * 1024:
        raise ValueError("Exact reviewed core wheel required")
    contents = wheel.read_bytes()
    if sha(contents) != WHEEL_SHA:
        raise ValueError("Pinned core wheel digest mismatch")
    sources = FIXED_SOURCES if fixed else SOURCES
    data = {dest: checked_blob(repo, commit, source) for source, dest in sources.items()}
    data["core/" + WHEEL] = contents
    manifest = {"schema": ("ecargo-reviewed-fictional-host-kit-pypdf72-v1" if fixed else
                           "ecargo-reviewed-fictional-host-kit-v1"), "source_commit": commit,
                "core_wheel_sha256": WHEEL_SHA, "files": {
                    key: {"bytes": len(value), "sha256": sha(value)}
                    for key, value in sorted(data.items())
                }}
    manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2) + chr(10)).encode()
    data["MANIFEST.json"] = manifest_bytes
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as out:
        for name, content in sorted(data.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = zipfile.ZIP_STORED
            out.writestr(entry, content)
    return buf.getvalue(), sha(manifest_bytes)


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--commit", required=True)
    p.add_argument("--core-wheel", required=True, type=Path)
    p.add_argument("--output-dir", required=True, type=Path)
    p.add_argument("--fixed-pypdf72", action="store_true")
    a = p.parse_args()
    try:
        repo = Path(__file__).resolve().parents[1]
        payload, manifest_sha = build(repo, a.commit, a.core_wheel, a.fixed_pypdf72)
        name = ("ecargo-reviewed-fictional-host-pypdf72-v1-" if a.fixed_pypdf72 else
                "ecargo-reviewed-fictional-host-v1-") + a.commit[:12] + ".zip"
        with (a.output_dir / name).open("xb") as stream:
            stream.write(payload)
        print(json.dumps({"archive": name, "source_commit": a.commit, "bytes": len(payload),
                          "sha256": sha(payload), "manifest_sha256": manifest_sha,
                          "core_wheel_sha256": WHEEL_SHA}, sort_keys=True))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Bundle build refused; check reviewed commit, fixed wheel and unused output path.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
