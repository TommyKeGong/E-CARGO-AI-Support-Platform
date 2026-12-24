"""Standard PEP 517 pure-Python wheel from an explicit reviewed Git snapshot."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

PACKAGE = "ecargo_evidence_local"
DIST = "ecargo-evidence-local"
BASE_VERSION = "1.0.0"
MAX_BLOB = 4 * 1024 * 1024
PEP517_TOOLS = {"setuptools": "80.9.0", "wheel": "0.45.1"}
REQUIRED = {"mcp==2.4.1", "anyio==4.16.0", "pydantic==2.14.4"}

# Only exact reviewed blobs, remapped without changing any runtime Python bytes.
ALLOWLIST = {
    "packaging/mcp_local/pyproject.toml": "pyproject.toml",
    "packaging/mcp_local/NOTICE.md": "NOTICE.md",
    "packaging/mcp_local/package_init.py": f"{PACKAGE}/__init__.py",
    "backend/app/evidence/service.py": f"{PACKAGE}/service.py",
    "backend/app/evidence/mcp_adapter.py": f"{PACKAGE}/mcp_adapter.py",
    "backend/app/evidence/identifiers.py": f"{PACKAGE}/identifiers.py",
    "backend/app/evidence/stdio_pack.py": f"{PACKAGE}/stdio_pack.py",
    "evaluation/mcp_stdio_pack/sample.json": f"{PACKAGE}/synthetic.json",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    ).stdout


def blob(repo: Path, commit: str, source: str) -> bytes:
    fields = git(repo, "ls-tree", commit, "--", source).rstrip(b"\n").split(b"\t")
    if len(fields) != 2 or fields[1].decode() != source:
        raise ValueError("Not a single reviewed Git blob")
    mode, kind, oid = fields[0].split()
    if mode not in (b"100644", b"100755") or kind != b"blob":
        raise ValueError("Not a regular file")
    data = git(repo, "cat-file", "blob", oid.decode())
    if not data or len(data) > MAX_BLOB:
        raise ValueError("Unexpected source size")
    return data


def stage(repo: Path, commit: str, root: Path) -> dict:
    if (
        not re.fullmatch("[0-9a-f]{40}", commit)
        or git(repo, "cat-file", "-t", commit).strip() != b"commit"
    ):
        raise ValueError("Use a full reviewed Git commit SHA")
    if (
        blob(repo, commit, "scripts/build_mcp_local_wheel.py")
        != Path(__file__).read_bytes()
    ):
        raise ValueError("Executing builder does not match snapshot")
    files = {}
    for source, dest in ALLOWLIST.items():
        data = blob(repo, commit, source)
        path = root / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        files[dest] = {"source_path": source, "sha256": sha(data), "bytes": len(data)}
    version = BASE_VERSION + "+git." + commit[:12]
    (root / PACKAGE / "_version.py").write_text(
        "__version__ = " + repr(version) + "\nSOURCE_COMMIT = " + repr(commit) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    manifest = {
        "schema": "ecargo-local-wheel-source-manifest-v1",
        "source_commit": commit,
        "version": version,
        "files": files,
        "runtime_relocation": "Unchanged Python blobs moved into ecargo_evidence_local namespace; relative imports preserved.",
        "generated": [f"{PACKAGE}/_version.py", f"{PACKAGE}/SOURCE_MANIFEST.json"],
    }
    (root / PACKAGE / "SOURCE_MANIFEST.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def audit(wheel: Path, manifest: dict) -> dict:
    """Audit generated standard wheel contents, not author a wheel ourselves."""
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate wheel member")
        package_names = {n for n in names if n.startswith(PACKAGE + "/")}
        expected = {n for n in manifest["files"] if n.startswith(PACKAGE + "/")} | set(
            manifest["generated"]
        )
        if package_names != expected:
            raise ValueError("Unexpected runtime content")
        for name in expected - set(manifest["generated"]):
            if sha(z.read(name)) != manifest["files"][name]["sha256"]:
                raise ValueError("Relocated source differs from Git")
        if json.loads(z.read(f"{PACKAGE}/SOURCE_MANIFEST.json")) != manifest:
            raise ValueError("Source manifest mismatch")
        version_bytes = (
            "__version__ = "
            + repr(manifest["version"])
            + "\nSOURCE_COMMIT = "
            + repr(manifest["source_commit"])
            + "\n"
        ).encode()
        if z.read(f"{PACKAGE}/_version.py") != version_bytes:
            raise ValueError("Generated version mismatch")
        prefixes = {n.split("/")[0] for n in names if not n.startswith(PACKAGE + "/")}
        if len(prefixes) != 1 or not next(iter(prefixes)).endswith(".dist-info"):
            raise ValueError("Unexpected top-level namespace")
        prefix = next(iter(prefixes))
        dist_files = {n[len(prefix) + 1 :] for n in names if n.startswith(prefix + "/")}
        legal = {
            "METADATA",
            "WHEEL",
            "entry_points.txt",
            "top_level.txt",
            "RECORD",
            "licenses/NOTICE.md",
        }
        if (
            not {"METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD"}
            <= dist_files
            <= legal
        ):
            raise ValueError("Unexpected packaging metadata")
        metadata = BytesParser().parsebytes(z.read(prefix + "/METADATA"))
        if (
            metadata["Name"] != DIST
            or metadata["Version"] != manifest["version"]
            or metadata["Requires-Python"] != "<3.13,>=3.12"
            or set(metadata.get_all("Requires-Dist", [])) != REQUIRED
            or "License-Expression" in metadata
            or "License" in metadata
            or any(
                x.startswith("License ::") for x in metadata.get_all("Classifier", [])
            )
        ):
            raise ValueError("Unexpected distribution metadata")
        if z.read(prefix + "/top_level.txt").decode().strip() != PACKAGE:
            raise ValueError("Top-level namespace not isolated")
        if (
            z.read(prefix + "/entry_points.txt").decode().strip()
            != "[console_scripts]\necargo-evidence-local = ecargo_evidence_local.stdio_pack:main"
        ):
            raise ValueError("Incorrect console entrypoint")
        wheel_meta = BytesParser().parsebytes(z.read(prefix + "/WHEEL"))
        if wheel_meta["Root-Is-Purelib"] != "true" or wheel_meta.get_all("Tag") != [
            "py3-none-any"
        ]:
            raise ValueError("Expected cross-platform pure-Python wheel")
        if (
            "licenses/NOTICE.md" in dist_files
            and sha(z.read(prefix + "/licenses/NOTICE.md"))
            != manifest["files"]["NOTICE.md"]["sha256"]
        ):
            raise ValueError("Notice bytes mismatch")
        record = list(csv.reader(io.StringIO(z.read(prefix + "/RECORD").decode())))
        if {row[0] for row in record} != set(names) or len(record) != len(names):
            raise ValueError("RECORD coverage mismatch")
        import base64

        for name, digest, size in record:
            if name == prefix + "/RECORD":
                if digest or size:
                    raise ValueError("Unexpected self digest")
            else:
                body = z.read(name)
                want = (
                    base64.urlsafe_b64encode(hashlib.sha256(body).digest())
                    .decode()
                    .rstrip("=")
                )
                if digest != "sha256=" + want or size != str(len(body)):
                    raise ValueError("Wheel RECORD integrity mismatch")
    return {
        "file_count": len(names),
        "runtime_files_verified": len(package_names),
        "pure_python": True,
        "wheel_record_verified": True,
        "console_entrypoint": "ecargo-evidence-local",
        "dependencies": sorted(REQUIRED),
        "namespace": PACKAGE,
        "wheel_sha256": sha(wheel.read_bytes()),
        "wheel_bytes": wheel.stat().st_size,
        "wheel_name": wheel.name,
        "source_commit": manifest["source_commit"],
        "version": manifest["version"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--commit", required=True)
    p.add_argument(
        "--build-python",
        type=Path,
        required=True,
        help="Python 3.12 venv with pinned PEP 517 tools",
    )
    p.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args()
    try:
        output = a.output_dir.resolve()
        if not output.is_dir() or any(output.iterdir()):
            raise ValueError("Output directory must be new and empty")
        py = a.build_python.absolute()
        cmd = [
            str(py),
            "-I",
            "-c",
            "import importlib.metadata as m, json, sys; print(json.dumps([sys.version_info[:2],sys.prefix!=sys.base_prefix,{x:m.version(x) for x in ('setuptools','wheel')}]))",
        ]
        r = subprocess.run(cmd, capture_output=True, check=True, timeout=30)
        version, isolated, tools = json.loads(r.stdout)
        if version != [3, 12] or not isolated or tools != PEP517_TOOLS:
            raise ValueError("Pinned clean build tools required")
        with tempfile.TemporaryDirectory(prefix="mcp-wheel-stage-") as tmp:
            root = Path(tmp)
            manifest = stage(a.repo.resolve(), a.commit, root)
            # Standard pip PEP517 frontend and setuptools build backend; isolated
            # separately prepared build venv, no network or dependency download.
            env = {
                **os.environ,
                "SOURCE_DATE_EPOCH": "315532800",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            env.pop("PYTHONPATH", None)
            env.pop("PYTHONHOME", None)
            subprocess.run(
                [
                    str(py),
                    "-I",
                    "-m",
                    "pip",
                    "--isolated",
                    "--disable-pip-version-check",
                    "--no-cache-dir",
                    "wheel",
                    "--no-index",
                    "--no-deps",
                    "--no-build-isolation",
                    "--wheel-dir",
                    str(output),
                    str(root),
                ],
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
                timeout=120,
            )
            wheels = list(output.glob("*.whl"))
            if len(wheels) != 1 or len(list(output.iterdir())) != 1:
                raise ValueError("Unexpected wheel output")
            print(json.dumps(audit(wheels[0], manifest), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit(
            "Build/audit rejected; check commit, pinned build environment and output directory"
        )


if __name__ == "__main__":
    main()
