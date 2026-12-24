"""CCD2: print fixture-only config for either exact reviewed local wheel."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import sysconfig
from importlib import metadata
from pathlib import Path
from types import ModuleType

LEGACY_SHA = "e978f5de86860b4fdc695897e94bf0aa2ad48c729bdae180866f16708794ba17"
PACKAGE = "ecargo_evidence_local"
DIST_NAME = "ecargo-evidence-local"
OLD = "1.0.0+git.d2b119bb1884"
NEW = "1.0.0+git.73cf201762f6"
WHEEL_HASHES = {
    OLD: "f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36",
    NEW: "4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773",
}
NEW_PACKAGE_PINS = {
    "SOURCE_MANIFEST.json": "fabc4a1a24401885007fdf472a61bb7bcfc392288ac6854d28baa067d4cfd389",
    "_version.py": "6dc4902106496af68daa21c52d0d04b7c5155d2718dee91a86eefa5b22024afb",
    "mcp_adapter.py": "26879630eaeac005ca5d84712bcad2387f389d826e2a88462fd8fc4f4240cb29",
}
NEW_DIST_PINS = {
    "METADATA": "380ae79582a3e131ed4f2e7851e1b0f4777ca1202ca3b7f483ed62e79793a1f6",
}


def reviewed_helper():
    # Execute only the byte-exact, locally reviewed sibling CCD1 helper, never
    # installed package code or an arbitrary path. Its original standalone
    # CLI and old pins remain unmodified for historical reproducibility.
    path = Path(__file__).with_name("print_mcp_local_config.py")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("Reviewed helper unavailable")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LEGACY_SHA:
        raise ValueError("Reviewed helper mismatch")
    helper = ModuleType("ccd2_reviewed_ccd1")
    exec(compile(raw, "<reviewed-ccd1>", "exec"), helper.__dict__)  # noqa: S102
    return helper


def selected_version(root):
    dist = metadata.distribution(DIST_NAME)
    names = dist.metadata.get_all("Name")
    versions = dist.metadata.get_all("Version")
    if names != [DIST_NAME] or versions is None or len(versions) != 1:
        raise ValueError("Invalid distribution metadata")
    version = versions[0]
    if version not in WHEEL_HASHES:
        raise ValueError("Unreviewed installed release")
    expected = f"{PACKAGE}-{version}.dist-info"
    # Ambiguous stale metadata directories are not silently accepted.
    if {p.name for p in root.glob(f"{PACKAGE}-*.dist-info")} != {expected}:
        raise ValueError("Ambiguous installed release")
    for relative in (f"{expected}/METADATA", f"{PACKAGE}/mcp_adapter.py"):
        entries = [entry for entry in dist.files or () if str(entry) == relative]
        if len(entries) != 1 or Path(dist.locate_file(entries[0])).resolve(
            strict=True
        ) != (root / relative).resolve(strict=True):
            raise ValueError(
                "Selected distribution does not identify the selected venv"
            )
    return version


def configured_helper(version):
    if version not in WHEEL_HASHES:
        raise ValueError("Unreviewed installed release")
    helper = reviewed_helper()
    if version == NEW:
        helper.VERSION = NEW
        helper.DIST = f"{PACKAGE}-{NEW}.dist-info"
        helper.WHEEL_SHA256 = WHEEL_HASHES[NEW]
        helper.PACKAGE_PINS = {**helper.PACKAGE_PINS, **NEW_PACKAGE_PINS}
        helper.DIST_PINS = {**helper.DIST_PINS, **NEW_DIST_PINS}
    return helper


def config():
    if sys.prefix == sys.base_prefix or not sys.flags.isolated:
        raise ValueError("Isolated venv required")
    root = Path(sysconfig.get_path("purelib")).resolve()
    if not root.is_relative_to(Path(sys.prefix).resolve()) or not root.is_dir():
        raise ValueError("Wrong installed venv")
    chosen = selected_version(root)
    # Original exact 13-member, RECORD, package shape, interpreter and
    # built-in synthetic fixture checks are applied to the chosen pin set.
    return configured_helper(chosen).config()


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid local config options; see --help.\n")


def main():
    parser = Parser(description=__doc__)
    parser.add_argument(
        "--format", choices=("core", "mcpServers"), default="mcpServers"
    )
    args = parser.parse_args()
    try:
        value = config()
    except Exception:  # noqa: BLE001 - installed metadata errors must not leak paths
        print(
            "Reviewed local wheel unavailable or mismatched; no configuration emitted.",
            file=sys.stderr,
        )
        return 1
    if args.format == "mcpServers":
        value = {"mcpServers": {"ecargo-evidence-local": value}}
    print(json.dumps(value, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
