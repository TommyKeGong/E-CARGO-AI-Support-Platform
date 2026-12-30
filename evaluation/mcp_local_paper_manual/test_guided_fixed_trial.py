"""Actual subprocess acceptance for the fixed guided fictional Windows trial."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GUIDE = Path(__file__).with_name("guided_fixed_trial.py").resolve()
PROFILE = "pypdf-7.2.0-nfkc-v1"
SERVER_TEXT = "ecargo_fictional_reviewed_pypdf72"


def run(bundle):
    commands = 0
    checks = []
    with tempfile.TemporaryDirectory(prefix="E-CARGO guided trial ") as temp:
        root = Path(temp)
        kit = root / "Generated Fictional Fixture"
        config = root / "Copyable Configuration.toml"
        grantfile = kit / "host-grants.json"

        def command(stdin, *, good=True, action="setup", b=bundle, k=kit, c=config,
                    profile=PROFILE):
            nonlocal commands
            commands += 1
            env = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP")
                   if name in os.environ}
            env["ECARGO_LOCAL_EXTRACTION_PROFILE"] = profile
            proc = subprocess.run([sys.executable, "-E", "-s", "-B", str(GUIDE),
                                   "--bundle", str(b), "--kit", str(k),
                                   "--config-output", str(c), "--action", action],
                                  env=env, cwd=root, input=stdin, encoding="utf-8",
                                  capture_output=True, timeout=80)
            assert (proc.returncode == 0) == good, (proc.returncode, proc.stdout, proc.stderr)
            return proc.stdout + proc.stderr

        def count():
            return len(json.loads(grantfile.read_bytes())["ids"])

        assert "Canceled" in command("\n")
        assert count() == 0 and not config.exists()
        checks.append("initial no-consent: zero grants and no config")
        original_empty = grantfile.read_bytes()
        # An unrelated existing config must be refused before changing grants.
        config.write_bytes(b"unrelated")
        assert "not overwritten" in command("APPROVE FICTIONAL\n", good=False)
        assert count() == 0 and grantfile.read_bytes() == original_empty
        assert config.read_bytes() == b"unrelated"
        config.unlink()
        checks.append("existing unrelated config preserved and no grant write")
        text = command("APPROVE FICTIONAL\nRUN SMOKE\n")
        assert "Local SDK smoke passed: 7 actual search/fetch calls." in text
        assert count() == 3 and config.exists()
        assert "ecargo_fictional_reviewed_pypdf72" in config.read_text()
        assert PROFILE in config.read_text()
        grant_before, config_before = grantfile.read_bytes(), config.read_bytes()
        stamp = grantfile.stat().st_mtime_ns
        checks.append("explicit approval, config export and actual 7-call SDK smoke")
        assert "Canceled" in command("\n")
        assert grantfile.read_bytes() == grant_before and config.read_bytes() == config_before
        checks.append("resume without consent unchanged")
        assert "no grant rewrite" in command("APPROVE FICTIONAL\n\n")
        assert grantfile.read_bytes() == grant_before and grantfile.stat().st_mtime_ns == stamp
        assert config.read_bytes() == config_before
        checks.append("resume approval idempotent and config identical")
        assert "Canceled" in command("\n", action="clear")
        assert grantfile.read_bytes() == grant_before
        checks.append("withdrawal canceled unchanged")
        assert "withdrawn" in command("WITHDRAW ALL\n", action="clear")
        assert count() == 0
        checks.append("explicit withdrawal verified")
        stamp = grantfile.stat().st_mtime_ns
        assert "Already empty" in command("", action="clear")
        assert grantfile.stat().st_mtime_ns == stamp
        checks.append("empty withdrawal idempotent")
        assert "Wrong extraction profile" in command("", good=False, profile="pypdf-6.21.4-nfkc-v1")
        checks.append("wrong extraction profile refused")
        assert "absolute local" in command("", good=False, k=Path("relative"))
        assert "separate" in command("", good=False, k=bundle / "illegal")
        checks.append("relative and bundle-inside fixture paths refused")
        # Separate copy only; never alter the real candidate archive or source.
        altered = root / "Altered Bundle"
        shutil.copytree(bundle, altered)
        (altered / "reviewed_host_stdio.py").write_bytes(b"fictional changed bytes")
        absent = root / "Never Created Fixture"
        assert "changed" in command("", good=False, b=altered, k=absent)
        assert not absent.exists()
        checks.append("tampered code rejected before fixture")
        foreign = root / "Unrelated Directory"
        foreign.mkdir()
        marker = foreign / "unrelated.txt"
        marker.write_text("do not overwrite")
        assert "refused" in command("", good=False, k=foreign)
        assert marker.read_text() == "do not overwrite"
        checks.append("foreign directory unchanged")
    with tempfile.TemporaryDirectory(prefix="E-CARGO launcher menu ") as temp:
        folder = Path(temp)
        launcher = folder / "Start-Fictional-MCP.cmd"
        template = GUIDE.with_name("Start-Fictional-MCP.cmd.in").read_text(encoding="ascii")
        for value in (sys.executable, str(bundle)):
            assert not any(c in value for c in '%!&"')
        launcher.write_text(template.replace("@PYTHON@", sys.executable)
                            .replace("@BUNDLE@", str(bundle)), encoding="ascii")
        shutil.copyfile(GUIDE, folder / GUIDE.name)
        cmd = Path(os.environ["SYSTEMROOT"]) / "System32" / "cmd.exe"
        fixture = folder / "Guided Fictional Fixture"
        exported = folder / "Codex-Fictional-MCP.toml"

        def menu(stdin):
            proc = subprocess.run([str(cmd), "/d", "/c", str(launcher)],
                                  input=stdin, encoding="utf-8", capture_output=True,
                                  cwd=folder, timeout=80)
            assert proc.returncode == 0, (proc.stdout, proc.stderr, proc.returncode)
            return proc.stdout

        assert "Exited; no changes." in menu("Q\n") and not fixture.exists()
        assert "Canceled" in menu("1\n\n") and not exported.exists()
        grants = fixture / "host-grants.json"
        assert not json.loads(grants.read_bytes())["ids"]
        assert SERVER_TEXT in menu("1\nAPPROVE FICTIONAL\n\n")
        assert len(json.loads(grants.read_bytes())["ids"]) == 3 and exported.exists()
        assert "withdrawn" in menu("2\nWITHDRAW ALL\n")
        assert not json.loads(grants.read_bytes())["ids"]
        checks.append("actual double-click launcher menu quit/setup/approval/withdraw")
    return {"status": "passed", "actual_guide_cli_processes": commands,
            "actual_cmd_menu_processes": 4,
            "controls": checks, "control_count": len(checks), "actual_sdk_tool_calls": 7,
            "real_model_calls": 0, "real_pdf_reads": 0, "host_registration": 0,
            "production_changes": 0}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", required=True, type=Path)
    print(json.dumps(run(p.parse_args().bundle), sort_keys=True))
