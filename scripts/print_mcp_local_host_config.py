"""Print a fictional-only client-specific fragment for the reviewed 73cf201 wheel."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from importlib import metadata
from pathlib import Path
from types import ModuleType

SERVER = "ecargo-evidence-local"
VERSION = "1.0.0+git.73cf201762f6"
CCD2_SHA = "ae1c7f9ae9bd479c4e943625edadb94a4c8aceccc4645bd4e8943ddc55371531"
FORMATS = ("codex", "copilot", "vscode-editor-legacy")
STATIC_ARGS = ["-I", "-B", "-m", "ecargo_evidence_local.stdio_pack", "--pack"]


def core_config():
    if sys.prefix == sys.base_prefix or not sys.flags.isolated:
        raise ValueError("A reviewed isolated venv is required")
    if metadata.version(SERVER) != VERSION:
        raise ValueError("Only the reviewed latest fictional trial is supported")
    path = Path(__file__).with_name("print_mcp_local_config_v2.py")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("Reviewed CCD2 helper unavailable")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CCD2_SHA:
        raise ValueError("Reviewed CCD2 helper mismatch")
    helper = ModuleType("reviewed_ccd2")
    helper.__file__ = str(path)
    # CCD2 itself checks its original CCD1 sibling and exact wheel contents,
    # installer RECORD, interpreter and built-in fixture. No corpus override.
    exec(compile(raw, "<reviewed-ccd2>", "exec"), helper.__dict__)  # noqa: S102
    return helper.config()


def literal(value):
    # Reject variable expansion, controls or surrogates rather than emit
    # a fragment whose later interpretation might differ from literal argv.
    return (
        isinstance(value, str)
        and bool(value)
        and "$" + "{" not in value
        and not any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)
    )


def toml_string(value):
    # ASCII escapes for portable terminals; TOML has scalar escapes, not
    # JSON's UTF-16 surrogate pairs.
    out = []
    for c in value:
        cp = ord(c)
        if c in {'"', "\\"}:
            out.append("\\" + c)
        elif cp > 0xFFFF:
            out.append(f"\\U{cp:08X}")
        elif cp >= 0x7F:
            out.append(f"\\u{cp:04X}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def render(core, target):
    if (
        not isinstance(core, dict)
        or set(core) != {"command", "args"}
        or not isinstance(core["args"], list)
        or len(core["args"]) != 8
        or core["args"][:5] != STATIC_ARGS
        or core["args"][6:] != ["--principal", "local-demo"]
        or not all(literal(value) for value in [core["command"], *core["args"]])
    ):
        raise ValueError("Unsafe or unsupported literal argv")
    if target == "codex":
        return (
            f"[mcp_servers.{SERVER}]\n"
            f"command = {toml_string(core['command'])}\n"
            f"args = [{', '.join(toml_string(a) for a in core['args'])}]\n"
        )
    entry = {"type": "stdio", **core}
    if target == "copilot":
        # Native Copilot harness, not the deprecated editor-managed schema.
        return json.dumps(
            {"mcpServers": {SERVER: {**entry, "tools": ["search", "fetch"]}}},
            ensure_ascii=True,
            indent=2,
        ) + "\n"
    if target == "vscode-editor-legacy":
        return json.dumps(
            {"servers": {SERVER: entry}}, ensure_ascii=True, indent=2
        ) + "\n"
    raise ValueError("Unknown client config format")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid local host config options; see --help.\n")


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("--format", choices=FORMATS, required=True)
    args = parser.parse_args()
    try:
        fragment = render(core_config(), args.format)
    except Exception:  # noqa: BLE001 - never output local verification failures
        print(
            "Reviewed 73cf201 installation or literal path mismatch; no configuration emitted.",
            file=sys.stderr,
        )
        return 1
    sys.stdout.write(fragment)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
