"""Manual portable clean-install smoke, no admin access or implicit network."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

sys.dont_write_bytecode = True
from verify import verify


def run(cmd, cwd, timeout):
    return subprocess.run(
        cmd,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=timeout,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument(
        "--wheel-dir",
        type=Path,
        help="Pre-authorized local wheel directory; no network",
    )
    g.add_argument(
        "--online",
        action="store_true",
        help="Explicitly allow official public PyPI installation",
    )
    a = p.parse_args()
    phase = "verify"
    try:
        if sys.version_info[:2] != (3, 12):
            raise ValueError("Python 3.12 required")
        root = Path(__file__).resolve().parent
        manifest = verify(root)
        with tempfile.TemporaryDirectory(prefix="mcp-local-kit-") as td:
            clean = Path(td) / "portable kit"
            shutil.copytree(root, clean)
            assert verify(clean) == manifest
            envdir = Path(td) / "clean environment"
            phase = "venv"
            venv.EnvBuilder(
                with_pip=True, clear=False, system_site_packages=False
            ).create(envdir)
            py = envdir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            install = [
                str(py),
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "--no-cache-dir",
                "install",
                "--only-binary=:all:",
                "--require-virtualenv",
                "-r",
                "requirements.txt",
                "-c",
                "constraints-py312.txt",
            ]
            if a.wheel_dir:
                wheel = a.wheel_dir.resolve()
                if not wheel.is_dir():
                    raise ValueError("Missing wheel directory")
                install += ["--no-index", "--find-links", str(wheel)]
            else:
                install += [
                    "--index-url",
                    "https://pypi.org/simple",
                    "--retries",
                    "1",
                    "--timeout",
                    "20",
                ]
            phase = "install"
            run(install, clean, 300)
            phase = "dependency-check"
            run([str(py), "-m", "pip", "check"], clean, 60)
            frozen = run([str(py), "-m", "pip", "freeze", "--all"], clean, 60).stdout
            # Local wheel install may record platform variations. Report hash only.
            dep_hash = hashlib.sha256(
                ("\n".join(sorted(frozen.splitlines())) + "\n").encode()
            ).hexdigest()
            phase = "stdio-smoke"
            result = json.loads(run([str(py), "-B", "smoke.py"], clean, 180).stdout)
            if result["status"] != "passed":
                raise ValueError("Smoke not passed")
            phase = "reverify"
            assert verify(clean) == manifest
            print(
                json.dumps(
                    {
                        "status": "passed",
                        "clean_venv": True,
                        "system_site_packages": False,
                        "package": manifest,
                        "dependency_freeze_sha256": dep_hash,
                        "install_mode": "offline-wheel-directory"
                        if a.wheel_dir
                        else "explicit-pypi",
                        "smoke": result,
                    },
                    sort_keys=True,
                )
            )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AssertionError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as ex:
        print(
            json.dumps(
                {"status": "failed", "phase": phase, "error_type": type(ex).__name__}
            ),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
