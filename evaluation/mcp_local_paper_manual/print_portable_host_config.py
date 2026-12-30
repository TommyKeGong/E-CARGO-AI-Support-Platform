"""Print configuration only; no host registration or global settings changed."""
import argparse
import json
import sys
import unicodedata
from pathlib import Path

from verify_portable_host_kit import verify

SERVER = "ecargo_fictional_reviewed"
FIXED_SERVER = "ecargo_fictional_reviewed_pypdf72"


def literal(value):
    return isinstance(value, str) and bool(value) and "$" + "{" not in value and not any(
        unicodedata.category(c) in {"Cc", "Cs"} for c in value
    )


def toml_string(value):
    out = []
    for c in value:
        point = ord(c)
        if c in {'"', chr(92)}:
            out.append(chr(92) + c)
        elif point > 0xffff:
            out.append(chr(92) + f"U{point:08X}")
        elif point >= 0x7f:
            out.append(chr(92) + f"u{point:04X}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def config(root, kit, manifest_sha, confirmation):
    verified = verify(root, manifest_sha)
    if sys.prefix == sys.base_prefix:
        raise ValueError("Dedicated venv required")
    from reviewed_host_stdio import ReviewedHostRepository
    from reviewed_manifest import (CANDIDATE_EXTRACTION_PROFILE, EXTRACTION_PROFILE_ENV,
                                   require_runtime)
    profile = require_runtime()
    if verified["extraction_profile"] != profile:
        raise ValueError("Bundle extraction profile differs from exact runtime")
    repo = ReviewedHostRepository(kit, confirmation)
    repo.current()
    if repo.root == root or repo.root.is_relative_to(root):
        raise ValueError("Place the generated fixture outside the code bundle")
    entry = {"command": str(Path(sys.executable).absolute()),
             "args": ["-E", "-s", "-B", str(root / "reviewed_host_stdio.py"),
                      "serve", "--kit", str(repo.root),
                      "--manifest-confirmation", repo.token, "--fictional-host-transfer"]}
    if profile == CANDIDATE_EXTRACTION_PROFILE:
        entry["env"] = {EXTRACTION_PROFILE_ENV: profile}
    if not all(literal(s) for s in [entry["command"], *entry["args"]]):
        raise ValueError("Unsafe literal argument")
    return entry


def render(core, target):
    server = FIXED_SERVER if "env" in core else SERVER
    if target == "codex":
        rendered = (f"[mcp_servers.{server}]" + chr(10) +
                f"command = {toml_string(core['command'])}" + chr(10) +
                "args = [" + ", ".join(toml_string(a) for a in core["args"]) + "]" + chr(10) +
                'enabled_tools = ["search","fetch"]' + chr(10))
        if "env" in core:
            rendered += f"[mcp_servers.{server}.env]" + chr(10)
            rendered += "".join(f"{name} = {toml_string(value)}" + chr(10)
                                for name, value in core["env"].items())
        return rendered
    if target == "json":
        return json.dumps({"mcpServers": {server: {"type": "stdio", **core}}},
                          ensure_ascii=True, indent=2) + chr(10)
    raise ValueError("Unsupported format")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--format", required=True, choices=("codex", "json"))
    p.add_argument("--kit", required=True, type=Path)
    p.add_argument("--manifest-sha256", required=True)
    p.add_argument("--manifest-confirmation", required=True)
    a = p.parse_args()
    try:
        root = Path(__file__).resolve().parent
        sys.stdout.write(render(config(root, a.kit, a.manifest_sha256,
                                       a.manifest_confirmation), a.format))
        return 0
    except Exception:
        print("No configuration emitted. Verify bundle, isolated runtime and fictional grants.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
