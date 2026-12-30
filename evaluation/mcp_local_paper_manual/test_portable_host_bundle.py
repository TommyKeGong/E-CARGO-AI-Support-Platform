"""Acceptance runner against a built archive in a fresh space-containing workspace."""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = "ecargo_fictional_reviewed"
FIXED_SERVER = "ecargo_fictional_reviewed_pypdf72"
PROFILE_ENV = "ECARGO_LOCAL_EXTRACTION_PROFILE"
FIXED_PROFILE = "pypdf-7.2.0-nfkc-v1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Acceptance:
    def __init__(self, root, receipt, fixed=False):
        self.bundle = root / "Extracted Host Bundle"
        self.kit = root / "Reviewed Fictional Evidence"
        self.bundle.mkdir()
        self.receipt = receipt
        self.fixed = fixed
        self.calls = 0
        self.commands = 0
        self.controls = 0
        self.sessions = []

    def command(self, script, *args, ok=True, profile=None):
        self.commands += 1
        env = dict(os.environ)
        if self.fixed:
            env[PROFILE_ENV] = profile or FIXED_PROFILE
        proc = subprocess.run([sys.executable, "-E", "-s", "-B",
                               str(self.bundle / script), *args],
                              cwd=self.bundle, env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=20)
        assert (proc.returncode == 0) == ok, ("Unexpected CLI status", script, proc.returncode)
        if not ok:
            self.controls += 1
        return proc.stdout

    def run_setup(self):
        verify_args = ["--manifest-sha256", self.receipt["manifest_sha256"]]
        report = json.loads(self.command("verify_portable_host_kit.py", *verify_args))
        assert report["status"] == "verified" and report["files"] == (16 if self.fixed else 12)

        self.command("verify_portable_host_kit.py", "--manifest-sha256", "f" * 64, ok=False)
        code = self.bundle / "reviewed_host_stdio.py"
        original = code.read_bytes()
        code.write_bytes(original + b"# changed")
        self.command("verify_portable_host_kit.py", *verify_args, ok=False)
        code.write_bytes(original)
        bogus = self.bundle / "unexpected.txt"
        bogus.write_text("unexpected", encoding="utf-8")
        self.command("verify_portable_host_kit.py", *verify_args, ok=False)
        bogus.unlink()
        wheel, = (self.bundle / "core").glob("*.whl")
        original_wheel = wheel.read_bytes()
        wheel.write_bytes(original_wheel[:-1] + bytes([original_wheel[-1] ^ 1]))
        self.command("verify_portable_host_kit.py", *verify_args, ok=False)
        wheel.write_bytes(original_wheel)
        self.command("verify_portable_host_kit.py", *verify_args)

        created = json.loads(self.command("reviewed_host_stdio.py", "create", "--kit", str(self.kit)))
        assert created["grant_count"] == 0 and created["source_count"] == 5
        meta = json.loads(self.command("reviewed_host_stdio.py", "inspect", "--kit", str(self.kit)))
        assert meta["grant_count"] == 0
        self.ids = {r["source"]: r["id"] for r in meta["candidates"]}
        self.active = [r["id"] for r in meta["candidates"] if r["eligible"]]
        assert len(self.active) == 3
        self.confirm = meta["manifest_confirmation"]
        if self.fixed:
            assert FIXED_PROFILE in self.confirm
            self.command("reviewed_host_stdio.py", "inspect", "--kit", str(self.kit),
                         profile="pypdf-6.21.4-nfkc-v1", ok=False)

        args = ["--kit", str(self.kit), "--manifest-confirmation", self.confirm,
                "--manifest-sha256", self.receipt["manifest_sha256"]]
        toml = self.command("print_portable_host_config.py", "--format", "codex", *args)
        server = FIXED_SERVER if self.fixed else SERVER
        config = tomllib.loads(toml)["mcp_servers"][server]
        generic = json.loads(self.command("print_portable_host_config.py", "--format", "json", *args))
        entry = generic["mcpServers"][server]
        assert entry["type"] == "stdio"
        assert config["command"] == entry["command"] and config["args"] == entry["args"]
        assert config["enabled_tools"] == ["search", "fetch"] and " " in config["args"][3]
        assert config["args"][:3] == ["-E", "-s", "-B"]
        if self.fixed:
            assert config["env"] == entry["env"] == {PROFILE_ENV: FIXED_PROFILE}
        self.spec = config
        # Changed code invalidates the printed config, not just standalone verify.
        code.write_bytes(original + b"# changed")
        self.command("print_portable_host_config.py", "--format", "codex", *args, ok=False)
        code.write_bytes(original)
        self.command("verify_portable_host_kit.py", *verify_args)

    def grant(self, action, ids):
        args = ["--kit", str(self.kit), "--manifest-confirmation", self.confirm,
                "--fictional-host-transfer", "--action", action,
                *(flag for key in ids for flag in ("--id", key))]
        receipt = json.loads(self.command("reviewed_host_stdio.py", "plan", *args))
        self.command("reviewed_host_stdio.py", "apply", *args, "--confirm-plan",
                     receipt["plan_confirmation"])

    async def call(self, client, name, args, error=False):
        result = await client.call_tool(name, args)
        self.calls += 1
        assert result.is_error == error
        return result.structured_content

    async def search(self, client, name):
        return (await self.call(client, "search",
                                {"query": "10.5555/fictional-host-" + name}))["results"]

    async def check_session(self, mode):
        env = {name: os.environ[name] for name in ("SYSTEMROOT", "PATH", "TEMP", "TMP")
               if name in os.environ}
        if self.fixed:
            env.update(self.spec["env"])
        params = StdioServerParameters(command=self.spec["command"], args=self.spec["args"],
                                      cwd=self.kit, env=env)
        async with Client(params, mode=mode, cache=None, read_timeout_seconds=15) as c:
            tools = (await c.list_tools()).tools
            assert {t.name for t in tools} == {"search", "fetch"}
            assert all(t.annotations.read_only_hint for t in tools)
            self.sessions.append({"mode": mode, "protocol": c.protocol_version,
                                  "server_version": c.server_info.version})
            assert await self.search(c, "maple") == []
            self.grant("set", self.active)
            if self.fixed:
                grants = self.kit / "host-grants.json"
                original = grants.read_bytes()
                legacy = json.loads(original)
                assert legacy.pop("extraction_profile") == FIXED_PROFILE
                grants.write_text(json.dumps(legacy), encoding="utf-8")
                assert await self.search(c, "maple") == []
                await self.call(c, "fetch", {"id": self.ids["maple"]}, error=True)
                grants.write_bytes(original)
                self.controls += 1
            for name in ("maple", "willow", "spruce"):
                found = await self.search(c, name)
                assert [x["id"] for x in found] == [self.ids[name]]
                got = await self.call(c, "fetch", {"id": self.ids[name]})
                assert got["metadata"]["doi"] == "10.5555/fictional-host-" + name
                assert got["metadata"]["pdf_page"] == 1 and got["text"].startswith("The fictional")
            assert await self.search(c, "absent") == []
            for name in ("pine", "larch"):
                assert await self.search(c, name) == []
                await self.call(c, "fetch", {"id": self.ids[name]}, error=True)
            self.grant("withdraw", [self.ids["willow"]])
            await self.call(c, "fetch", {"id": self.ids["willow"]}, error=True)
            assert await self.search(c, "willow") == []
            assert await self.search(c, "maple")
            self.grant("withdraw", [self.ids["maple"], self.ids["spruce"]])
            assert await self.search(c, "maple") == []

    def receipt_data(self):
        return {"status": "passed", "sdk_tool_calls": self.calls, "cli_commands": self.commands,
                "negative_integrity_controls": self.controls, "sessions": self.sessions,
                "cloud_model_calls": 0, "fresh_workspace": True,
                "existing_pinned_venv": not self.fixed, "fixed_profile": self.fixed, "manifest_sha256": self.receipt["manifest_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--fixed-pypdf72", action="store_true")
    a = parser.parse_args()
    raw = a.archive.read_bytes()
    assert sha(raw) == a.archive_sha256
    with tempfile.TemporaryDirectory(prefix="ecargo portable acceptance ") as folder:
        run = Acceptance(Path(folder), {"manifest_sha256": a.manifest_sha256}, a.fixed_pypdf72)
        # Verify names before extracting this trusted, fixed archive.
        with zipfile.ZipFile(a.archive) as z:
            names = z.namelist()
            assert len(names) == len(set(names)) == (17 if a.fixed_pypdf72 else 13)
            assert all(not Path(n).is_absolute() and ".." not in Path(n).parts
                       and not chr(92) in n for n in names)
            assert sha(z.read("MANIFEST.json")) == a.manifest_sha256
            z.extractall(run.bundle)
        run.run_setup()
        for mode in ("legacy", "auto"):
            asyncio.run(run.check_session(mode))
        print(json.dumps(run.receipt_data(), sort_keys=True))


if __name__ == "__main__":
    main()
