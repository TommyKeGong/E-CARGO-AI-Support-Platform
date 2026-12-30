"""Requalify the old managed-local entrypoint from the new installed remote wheel."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import run as managed
from installed_requalification import VERSION, verify


def exercise(args):
    venv = args.venv.absolute()
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir())
    assert args.out.parent.is_dir() and not args.out.exists()
    env = {
        "PATH": str(venv / "bin") + os.pathsep + os.defpath,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    with tempfile.TemporaryDirectory(
        dir=scratch.parent, prefix="installed-legacy-empty-"
    ) as tmp:
        empty = Path(tmp)
        info = verify(venv, empty, args.wheel.resolve(strict=True), env)
        entry = venv / "bin/ecargo-evidence-managed-local"

        def command(config):
            return [str(entry), "--enable-managed-local", "--config", str(config)]

        def isolated_env(dsn, secret):
            return {
                **env,
                managed.runtime.DATABASE_ENV: dsn,
                managed.runtime.SECRET_ENV: secret,
            }

        with (
            patch.object(managed, "command", command),
            patch.object(managed, "isolated_env", isolated_env),
            patch.object(managed, "launch_cwd", lambda _cfg: empty),
            patch.object(managed, "EXPECTED_SOFTWARE_VERSION", VERSION),
        ):
            out = managed.run(managed.exact_binaries(args.pg_bin), scratch)
        assert not any(empty.iterdir()) and not any(scratch.iterdir())
        out.update(info)
        out.update(
            {
                "installed_legacy_console_entrypoint": True,
                "wire_version_matches": True,
                "empty_execution_directory_unchanged": True,
            }
        )
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("venv", "wheel", "pg-bin", "scratch", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    exercise(parser.parse_args())
    print("Actual installed managed-local legacy entrypoint passed")
