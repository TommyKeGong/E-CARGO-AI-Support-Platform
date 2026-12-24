"""Build reviewed candidate snapshot as standard wheel; never publish."""

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import subprocess
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

COMMIT = "07a4d71bce096bdbacd92e439f0ae219bb5ee0aa"
M1_COMMIT = "9bf5f803c9b5c86e9c5014e9ac72f06369f23e4e"
VSTAMP1_COMMIT = "73cf201762f61ac0df4193b637dc128cb47ecd4e"
PACKAGE = "ecargo_evidence_server"
FILES = {
    **{
        f"backend/app/evidence/{name}.py": f"{name}.py"
        for name in (
            "__init__",
            "candidate_runtime",
            "protected",
            "mcp_adapter",
            "service",
            "identifiers",
            "sql_repository",
            "excerpt_embeddings",
            "onnx_encoder",
            "receipts",
            "available_sources",
            "operator_input",
            "recipient_access",
        )
    },
    "backend/app/models.py": "models.py",
    "backend/app/ingestion/sections.py": "sections.py",
}
# Exactly two runtime absolute imports and one type-only annotation import are relocated.
RELOCATIONS = {
    "models.py": [(b"from app.ingestion.sections import", b"from .sections import")],
    "sql_repository.py": [(b"from app.models import", b"from .models import")],
    "sections.py": [(b"from app.ingestion.pdf import", b"from .pdf import")],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(repo, out, python, *, m1=False, vstamp1=False):
    if m1 and vstamp1:
        raise ValueError("Select exactly one snapshot profile")
    commit = VSTAMP1_COMMIT if vstamp1 else M1_COMMIT if m1 else COMMIT
    if vstamp1 and out.exists() and any(out.iterdir()):
        raise ValueError("VSTAMP1 requires an empty output directory")
    files = dict(FILES)
    if m1 or vstamp1:
        files["backend/app/evidence/listing_locations.py"] = "listing_locations.py"

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(repo), *args]
        )

    assert git("cat-file", "-t", commit).strip() == b"commit"
    tool_versions = (
        subprocess.check_output(
            [
                str(python),
                "-c",
                "from importlib.metadata import version; print(version('setuptools'),version('wheel'))",
            ]
        )
        .decode()
        .strip()
    )
    if tool_versions != "80.9.0 0.45.1":
        raise ValueError("Use the pinned setuptools/wheel build environment")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="server-wheel-") as tmp:
        root = Path(tmp)
        pkg = root / PACKAGE
        pkg.mkdir()
        entries = {}
        template = Path(__file__).with_name("pyproject.toml").read_bytes()
        (root / "pyproject.toml").write_bytes(template)
        for source, dest in files.items():
            fields = git("ls-tree", commit, "--", source).strip().split()
            assert fields[0] in (b"100644", b"100755") and fields[1] == b"blob"
            data = git("cat-file", "blob", fields[2].decode())
            original = sha(data)
            for old, new in RELOCATIONS.get(dest, []):
                assert data.count(old) == 1
                data = data.replace(old, new)
            (pkg / dest).write_bytes(data)
            entries[dest] = {"git_blob_sha256": original, "packaged_sha256": sha(data)}
        (pkg / "_version.py").write_text(f"__version__ = '1.0.0+git.{commit[:12]}'\n")
        manifest = {
            "source_commit": commit,
            "files": entries,
            "template_sha256": sha(template),
        }
        (pkg / "SOURCE_MANIFEST.json").write_text(
            json.dumps(manifest, sort_keys=True) + "\n"
        )
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "wheel",
                "--no-index",
                "--no-deps",
                "--no-build-isolation",
                "--wheel-dir",
                str(out),
                str(root),
            ],
            check=True,
            env={**os.environ, "SOURCE_DATE_EPOCH": "315532800"},
        )
        wheel = next(out.glob(f"{PACKAGE}-1.0.0+git.{commit[:12]}-*.whl"))
        with zipfile.ZipFile(wheel) as z:
            names = z.namelist()
            assert len(names) == len(set(names))
            assert {n for n in names if n.startswith(PACKAGE + "/")} == {
                PACKAGE + "/" + n
                for n in (*entries, "_version.py", "SOURCE_MANIFEST.json")
            }
            assert all(
                n.startswith(PACKAGE + "/") or n.split("/")[0].endswith(".dist-info")
                for n in names
            )
            for dest, item in entries.items():
                assert sha(z.read(PACKAGE + "/" + dest)) == item["packaged_sha256"]
            dist = next(
                n.split("/")[0] for n in names if n.endswith(".dist-info/METADATA")
            )
            info = BytesParser().parsebytes(z.read(dist + "/METADATA"))
            assert info["Name"] == "ecargo-evidence-server"
            assert info["Provides-Extra"] == "dense"
            assert z.read(dist + "/top_level.txt").decode().strip() == PACKAGE
            assert z.read(dist + "/entry_points.txt").decode().strip() == (
                "[console_scripts]\necargo-evidence-server = ecargo_evidence_server.candidate_runtime:main"
            )
            assert (
                BytesParser().parsebytes(z.read(dist + "/WHEEL"))["Root-Is-Purelib"]
                == "true"
            )
            record = list(csv.reader(io.StringIO(z.read(dist + "/RECORD").decode())))
            assert {row[0] for row in record} == set(names)
            for name, checksum, size in record:
                if name == dist + "/RECORD":
                    assert not checksum and not size
                else:
                    body = z.read(name)
                    expected = (
                        base64.urlsafe_b64encode(hashlib.sha256(body).digest())
                        .decode()
                        .rstrip("=")
                    )
                    assert checksum == "sha256=" + expected and size == str(len(body))
        print(
            json.dumps(
                {"wheel": wheel.name, "sha256": sha(wheel.read_bytes()), **manifest}
            )
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--build-python", required=True, type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--m1", action="store_true")
    mode.add_argument("--vstamp1", action="store_true")
    a = p.parse_args()
    build(
        a.repo.resolve(),
        a.out.resolve(),
        a.build_python.absolute(),
        m1=a.m1,
        vstamp1=a.vstamp1,
    )
