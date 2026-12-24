"""Installed managed wheel acceptance from an empty cwd; no source imports in server."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import run as integration
from app.evidence import managed_runtime as runtime
from fixtures import setup

EXPECTED_COMMIT = "e407699ef3db483ab311fa16e3da1ebb7819562d"
EXPECTED_VERSION = "1.0.0+git.e407699ef3db"
EXPECTED_WHEEL = "81bc2b2013c65e3a91a589cc938666d692ac25be73d666b665022ab3ae095dd2"
WHEEL_BYTES = 62276


def verify_installation(venv, empty, wheel):
    wheel_bytes = wheel.read_bytes()
    assert len(wheel_bytes) == WHEEL_BYTES
    assert hashlib.sha256(wheel_bytes).hexdigest() == EXPECTED_WHEEL
    with zipfile.ZipFile(wheel) as z:
        raw = z.read("ecargo_evidence_server/SOURCE_MANIFEST.json")
        manifest = json.loads(raw)
        assert manifest["source_commit"] == EXPECTED_COMMIT
        manifest_sha = hashlib.sha256(raw).hexdigest()
    python = venv / "bin/python"
    entry = venv / "bin/ecargo-evidence-managed-local"
    assert python.is_file() and entry.is_file()
    minimal_env = {
        "PATH": str(venv / "bin") + os.pathsep + os.defpath,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    program = """
import hashlib,json,sys,importlib.util
from importlib.metadata import distribution,version
from pathlib import Path
from ecargo_evidence_server import managed_runtime
venv=Path(sys.argv[1]).resolve()
assert Path(sys.prefix).resolve()==venv and sys.prefix!=sys.base_prefix
package=Path(managed_runtime.__file__).resolve().parent
assert package.is_relative_to(venv) and package.name=="ecargo_evidence_server"
dist=distribution("ecargo-evidence-server")
assert dist.version==sys.argv[2]
assert version("mcp")=="2.4.1"
assert {e.name:e.value for e in dist.entry_points if e.group=="console_scripts"}=={
 "ecargo-evidence-managed-local":"ecargo_evidence_server.managed_runtime:main",
 "ecargo-evidence-server":"ecargo_evidence_server.candidate_runtime:main",
}
raw=(package/"SOURCE_MANIFEST.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()==sys.argv[3]
manifest=json.loads(raw)
assert manifest["source_commit"]==sys.argv[4]
files=manifest["files"]
assert {"managed_runtime.py","issuer_introspection.py"}<=set(files)
for filename,entry in files.items():
 assert (package/filename).is_file()
 assert hashlib.sha256((package/filename).read_bytes()).hexdigest()==entry["packaged_sha256"]
for name in ("torch","onnxruntime","tokenizers","openai","fastapi","app"):
 assert importlib.util.find_spec(name) is None, name
print(json.dumps({"installed_version":dist.version,"package_manifest_files":len(files),
 "source_manifest_sha256":hashlib.sha256(raw).hexdigest(),"manifest_entries_exact":True,
 "source_imports_absent":True,"model_dependencies_absent":True,"sdk":version("mcp")},sort_keys=True))
"""
    proc = subprocess.run(
        [str(python), "-I", "-B", "-c", program, str(venv),
         EXPECTED_VERSION, manifest_sha, EXPECTED_COMMIT],
        cwd=empty, env=minimal_env, capture_output=True, text=True, timeout=20,
        check=True,
    )
    info = json.loads(proc.stdout)
    return entry, minimal_env, info


def exercise(args):
    venv = args.venv.absolute()
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir())
    assert args.out.parent.is_dir() and not args.out.exists()
    with tempfile.TemporaryDirectory(dir=scratch.parent, prefix="managed-installed-empty-") as empty_text:
        empty = Path(empty_text)
        assert not any(empty.iterdir())
        entry, minimal_env, info = verify_installation(venv, empty, args.wheel.resolve(strict=True))
        with tempfile.TemporaryDirectory(dir=scratch.parent, prefix="managed-installed-config-") as tmp:
            cfg, _, _, _ = setup(Path(tmp) / "configuration")
            config_only = subprocess.run(
                [str(entry), "--enable-managed-local", "--config", str(cfg), "--validate-config-only"],
                cwd=empty, env=minimal_env, capture_output=True, text=True, timeout=20,
                check=True
            )
            assert json.loads(config_only.stdout) == {
                "status": "local_configuration_reviewed_not_started"
            }
            assert not any(empty.iterdir())

        def installed_command(config):
            return [str(entry), "--enable-managed-local", "--config", str(config)]

        def isolated_env(dsn, secret):
            return dict(minimal_env, **{runtime.DATABASE_ENV: dsn,
                                       runtime.SECRET_ENV: secret})

        # The test harness only provisions new synthetic DB/authority fixtures.
        # All managed server processes are the exact installed console entry
        # point, new empty cwd and no source imports or inherited service env.
        with (
            patch.object(integration, "command", installed_command),
            patch.object(integration, "isolated_env", isolated_env),
            patch.object(integration, "launch_cwd", lambda _cfg: empty),
            patch.object(integration, "EXPECTED_SOFTWARE_VERSION", EXPECTED_VERSION),
        ):
            out = integration.run(integration.exact_binaries(args.pg_bin), scratch)
        assert not any(empty.iterdir()) and not any(scratch.iterdir())
        out.update(info)
        out.update({
            "wheel_sha256": EXPECTED_WHEEL,
            "wheel_bytes": WHEEL_BYTES,
            "exact_source_commit": EXPECTED_COMMIT,
            "installed_config_review_pass": True,
            "actual_console_entrypoint": True,
            "installed_metadata_version_seen_on_sdk_wire": True,
            "empty_cwd_before_after_unchanged": True,
            "source_pythonpath": False,
        })
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(out, stream, sort_keys=True, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("venv", "wheel", "pg-bin", "scratch", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    exercise(parser.parse_args())
    print("Installed managed operator wheel verified through native short lifecycle")
