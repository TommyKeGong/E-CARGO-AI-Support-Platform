"""Print a read-only local MCP client config for the reviewed fictional wheel."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import importlib.util
import io
import json
import os
import sys
import sysconfig
from pathlib import Path

VERSION = "1.0.0+git.d2b119bb1884"
WHEEL_SHA256 = "f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36"
PACKAGE = "ecargo_evidence_local"
DIST = f"{PACKAGE}-{VERSION}.dist-info"
# Exact member content in the independently verified wheel, excluding RECORD
# (installer rewrites RECORD). No artifact downloads or source imports.
PACKAGE_PINS = {
    "SOURCE_MANIFEST.json": "eb0f0d07c83322f78194117fb158ef7065b0c8bd66cf50a7ca54015d88c453ad",
    "__init__.py": "5fbf9a20738196925002bb68003fe2409164d3239e05b32b9822d4a38778f478",
    "_version.py": "640d22ff1e80959a0e7150001fc2d0ab2180b6b77b7259c1664ae8a6a82477f0",
    "identifiers.py": "a23c90071596351046fac2372956cfea3446af5646fd74f5ca07b24db448cc1e",
    "mcp_adapter.py": "a4bf33010047980fdcd3e29b0268a43ede6012801be4a7ffc130731df17e7b4a",
    "service.py": "c8e5338643a33e4ca2896fbe150f1616ddaefdcabd72034a4a000779c174973c",
    "stdio_pack.py": "9bf6114a90a173f552651abe1d07682acb1cd90c1399beaba04bd38fa025ecf0",
    "synthetic.json": "e0ab9a5cb3d80620b3097e929574a3a9b3f7d7215d57d24ae0aa9d5293b08973",
}
DIST_PINS = {
    "licenses/NOTICE.md": "0d702fec38f72b58c5df1a1e44dc3b2b5bf4fb4a1f3bdc76fa434f0a69e5d466",
    "METADATA": "14ddf4805e1ddc51c8be87040bf49b04562e1cf6653221d17a28f420947f07f3",
    "WHEEL": "ff309ddcdd65ebd02bc724dbf2bcc4a0ff53a5b61792a44548d383e4ebb19d3b",
    "entry_points.txt": "e60355d7d6dfcd38b8e3845078d430a9114f36099c3625793aa5a35baa0467ab",
    "top_level.txt": "91af03bf035b6c3b38b3a1fddab978853ebc5490e31eb6224df82a370a0da513",
}


def member(root, relative):
    """Only read pinned, nonsymlink paths under the installed venv directory."""
    path = root / relative
    if any(
        p.is_symlink()
        for p in [path, *path.parents]
        if p != root and p.is_relative_to(root)
    ):
        raise ValueError("Unexpected linked package member")
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Required wheel member unavailable")
    if path.stat().st_size > 131072:
        raise ValueError("Unexpected wheel member size")
    return path.read_bytes()


def verify_installation(root):
    root = root.resolve()
    pkg = root / PACKAGE
    dist = root / DIST
    if pkg.is_symlink() or dist.is_symlink() or not pkg.is_dir() or not dist.is_dir():
        raise ValueError("Reviewed installed wheel required")
    if {p.name for p in pkg.iterdir() if p.name != "__pycache__"} != set(PACKAGE_PINS):
        raise ValueError("Unexpected or missing package module")
    if member(root, f"{DIST}/INSTALLER").strip() != b"pip":
        raise ValueError("A normal pip wheel installation is required")
    record = {}
    for row in csv.reader(
        io.StringIO(member(root, f"{DIST}/RECORD").decode("utf-8"), newline="")
    ):
        if len(row) != 3 or row[0] in record:
            raise ValueError("Invalid installer record")
        record[row[0]] = row[1:]
    for directory, pins in ((PACKAGE, PACKAGE_PINS), (DIST, DIST_PINS)):
        for name, expected in pins.items():
            relative = f"{directory}/{name}"
            raw = member(root, relative)
            digest = hashlib.sha256(raw)
            if digest.hexdigest() != expected:
                raise ValueError("Installed content differs from reviewed wheel")
            encoded = base64.urlsafe_b64encode(digest.digest()).decode().rstrip("=")
            if record.get(relative) != ["sha256=" + encoded, str(len(raw))]:
                raise ValueError("Incomplete or inconsistent installation record")
    # No caller-supplied corpus path; the reviewed built-in sample is exact.
    return pkg / "synthetic.json"


def config():
    if sys.prefix == sys.base_prefix or not sys.flags.isolated:
        raise ValueError("Run with the reviewed isolated virtual environment using -I")
    prefix = Path(sys.prefix).resolve()
    root = Path(sysconfig.get_path("purelib")).resolve()
    if not root.is_relative_to(prefix) or not root.is_dir():
        raise ValueError("Installed wheel is not in the selected venv")
    command = Path(os.path.abspath(sys.executable))
    if not command.parent.resolve().is_relative_to(prefix) or not command.is_file():
        raise ValueError("Unexpected venv interpreter")
    fixture = verify_installation(root)
    spec = importlib.util.find_spec(PACKAGE)
    if (
        spec is None
        or spec.origin is None
        or Path(spec.origin).resolve() != (root / PACKAGE / "__init__.py").resolve()
    ):
        raise ValueError("Source checkout or wrong package selected")
    return {
        "command": str(command),
        "args": [
            "-I",
            "-B",
            "-m",
            f"{PACKAGE}.stdio_pack",
            "--pack",
            str(fixture),
            "--principal",
            "local-demo",
        ],
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid local config options; see --help.\n")


def main():
    parser = Parser(description=__doc__)
    parser.add_argument(
        "--format",
        choices=("core", "mcpServers"),
        default="mcpServers",
        help="JSON fragment only; client-specific JSON schemas differ",
    )
    args = parser.parse_args()
    try:
        value = config()
    except (OSError, ValueError, UnicodeError):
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
