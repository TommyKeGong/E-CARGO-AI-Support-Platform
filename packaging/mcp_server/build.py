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
MR_RUNTIME1_COMMIT = "e407699ef3db483ab311fa16e3da1ebb7819562d"
MR_ADMISSION1_COMMIT = "09e46d787781fd713616ff5308bc1e2f6920fdb5"
MR_REMOTE1_COMMIT = "c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f"
MR_REMOTE_BIB1_COMMIT = "8ef9546de5ea2164e1ed509c208865a0d27f0803"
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


def build(repo, out, python, *, m1=False, vstamp1=False, mr_runtime1=False,
          mr_admission1=False, mr_remote1=False, mr_remote_bibliography1=False):
    if sum((m1, vstamp1, mr_runtime1, mr_admission1, mr_remote1, mr_remote_bibliography1)) > 1:
        raise ValueError("Select exactly one snapshot profile")
    managed = mr_runtime1 or mr_admission1 or mr_remote1 or mr_remote_bibliography1
    commit = (
        MR_REMOTE_BIB1_COMMIT if mr_remote_bibliography1
        else MR_REMOTE1_COMMIT if mr_remote1
        else MR_ADMISSION1_COMMIT if mr_admission1
        else MR_RUNTIME1_COMMIT if mr_runtime1
        else VSTAMP1_COMMIT if vstamp1
        else M1_COMMIT if m1 else COMMIT
    )
    if (vstamp1 or managed) and out.exists() and any(out.iterdir()):
        raise ValueError("Versioned profile requires an empty output directory")
    files = dict(FILES)
    if m1 or vstamp1 or managed:
        files["backend/app/evidence/listing_locations.py"] = "listing_locations.py"
    if managed:
        files["backend/app/evidence/issuer_introspection.py"] = "issuer_introspection.py"
        files["backend/app/evidence/managed_runtime.py"] = "managed_runtime.py"
    if mr_remote1 or mr_remote_bibliography1:
        files["backend/app/evidence/remote_pilot_runtime.py"] = "remote_pilot_runtime.py"
    if mr_remote_bibliography1:
        for module in ("public_bibliography", "remote_bibliography_runtime"):
            files[f"backend/app/evidence/{module}.py"] = module + ".py"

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
        template = Path(__file__).with_name(
            "pyproject-managed-bibliography.toml" if mr_remote_bibliography1 else
            "pyproject-managed-remote.toml" if mr_remote1 else
            "pyproject-managed-local.toml" if managed else "pyproject.toml"
        ).read_bytes()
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
            expected_entrypoints = (
                "[console_scripts]\n"
                + ("ecargo-evidence-managed-local = ecargo_evidence_server.managed_runtime:main\n"
                   if managed else "")
                + ("ecargo-evidence-remote-bibliography = ecargo_evidence_server.remote_bibliography_runtime:main\n"
                   if mr_remote_bibliography1 else "")
                + ("ecargo-evidence-remote-pilot = ecargo_evidence_server.remote_pilot_runtime:main\n"
                   if mr_remote1 or mr_remote_bibliography1 else "")
                + "ecargo-evidence-server = ecargo_evidence_server.candidate_runtime:main"
            )
            assert z.read(dist + "/entry_points.txt").decode().strip() == expected_entrypoints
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
    mode.add_argument("--mr-runtime1", action="store_true")
    mode.add_argument("--mr-admission1", action="store_true")
    mode.add_argument("--mr-remote1", action="store_true")
    mode.add_argument("--mr-remote-bibliography1", action="store_true")
    a = p.parse_args()
    build(
        a.repo.resolve(),
        a.out.resolve(),
        a.build_python.absolute(),
        m1=a.m1,
        vstamp1=a.vstamp1,
        mr_runtime1=a.mr_runtime1,
        mr_admission1=a.mr_admission1,
        mr_remote1=a.mr_remote1,
        mr_remote_bibliography1=a.mr_remote_bibliography1,
    )
