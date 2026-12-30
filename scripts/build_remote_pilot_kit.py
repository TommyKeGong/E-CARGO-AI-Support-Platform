"""Assemble an exact reviewed source-only remote pilot operator kit; no release."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "packaging/mcp_server"
COMMIT = "c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f"
WHEEL = "ecargo_evidence_server-1.0.0+git.c1ad0f9de026-py3-none-any.whl"
WHEEL_SHA = "bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78"
FILES = {
    **{
        name: PKG / "remote_kit" / name
        for name in (
            "README.md",
            "config.example.json",
            "readers.empty.example.json",
            "readers.fictional.example.json",
            "environment.example.txt",
            "verify_kit.py",
        )
    },
    "requirements.txt": PKG / "remote-linux-py312-requirements.txt",
    "wheel-inventory.json": PKG / "remote-linux-py312-wheel-inventory.json",
    "wheel-build-receipt.json": PKG / "mr-remote1-wheel-build-receipt.json",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def payload(wheel):
    assert wheel.name == WHEEL and wheel.is_file() and not wheel.is_symlink()
    data = wheel.read_bytes()
    assert len(data) == 66873 and sha(data) == WHEEL_SHA
    bundle = {WHEEL: data}
    for name, path in FILES.items():
        assert path.is_file() and not path.is_symlink() and path.stat().st_size < 65536
        bundle[name] = path.read_bytes()
    inventory = json.loads(bundle["wheel-inventory.json"])
    assert len(inventory["public_wheels"]) == 32
    assert inventory["exact_local_remote_wheel"]["sha256"] == WHEEL_SHA
    receipt = json.loads(bundle["wheel-build-receipt.json"])
    assert receipt["sha256"] == WHEEL_SHA and receipt["source_commit"] == COMMIT
    assert WHEEL_SHA.encode() in bundle["requirements.txt"]
    assert json.loads(bundle["readers.empty.example.json"]) == {"bindings": []}
    assert (
        json.loads(bundle["config.example.json"])["resource"]
        == "https://mcp.example.invalid/mcp"
    )
    assert bundle["environment.example.txt"].splitlines()[-2:] == [
        b"ECARGO_MCP_REMOTE_PILOT_DATABASE_URL=",
        b"ECARGO_MCP_REMOTE_PILOT_INTROSPECTION_SECRET=",
    ]
    manifest = {
        "schema": "ecargo-remote-operator-kit-v1",
        "source_commit": COMMIT,
        "files": {
            name: {"sha256": sha(raw), "bytes": len(raw)}
            for name, raw in sorted(bundle.items())
        },
    }
    mbytes = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    bundle["MANIFEST.json"] = mbytes
    out = io.BytesIO()
    with zipfile.ZipFile(
        out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as z:
        for name, raw in sorted(bundle.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            z.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return out.getvalue(), sha(mbytes), len(manifest["files"])


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--wheel", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Do not run builder with optimization")
    try:
        if a.out.exists() or not a.out.parent.is_dir():
            raise ValueError("Output path must be new")
        raw, manifest_sha, files = payload(a.wheel)
        with a.out.open("xb") as f:
            f.write(raw)
    except (AssertionError, OSError, ValueError, KeyError, TypeError):
        raise SystemExit("Remote kit build refused")
    print(
        json.dumps(
            {
                "archive": a.out.name,
                "bytes": len(raw),
                "sha256": sha(raw),
                "manifest_sha256": manifest_sha,
                "files": files,
                "wheel_sha256": WHEEL_SHA,
                "source_commit": COMMIT,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
