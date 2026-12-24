"""Installed-wheel subprocess tests; no source imports from the server checkout."""

import importlib.resources
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/try_mcp_local_evidence.py"


def write(path, pack):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(pack), encoding="utf-8")
    if os.name == "posix":
        tmp.chmod(0o600)
    tmp.replace(path)


def built_pack():
    from ecargo_evidence_local import service

    pack = json.loads(
        importlib.resources.files("ecargo_evidence_local")
        .joinpath("synthetic.json")
        .read_text()
    )
    for source, item in zip(pack["sources"], pack["items"]):
        source["title"] = "Same fictional title"
        evidence = service.Evidence(
            item["source"],
            item["edition"],
            item["locator"],
            source["title"],
            item["text"],
            f"{source['url_base']}#page={item['page']}",
            item["page"],
            source["doi"],
            source["isbn"],
            source["attribution"],
            source["license_url"],
        )
        item["id"] = evidence.id
    return pack


class InstalledTest(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        with tempfile.TemporaryDirectory() as cwd:
            env = dict(
                os.environ,
                DATABASE_URL="fictional-test-is-not-a-credential",
                OPENAI_API_KEY="fictional-test-is-not-a-credential",
            )
            return subprocess.run(
                [sys.executable, "-u", str(SCRIPT), *args],
                cwd=cwd,
                env=env,
                input=stdin,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

    def test_default(self):
        p = self.run_cli("--query", "amber")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("Fictional built-in corpus", p.stdout)
        self.assertIn("Fetched exact evidence", p.stdout)
        self.assertIn("The imaginary Alder project uses amber index cards.", p.stdout)
        self.assertNotIn("fictional-test-is-not-a-credential", p.stdout + p.stderr)

    def test_no_hit(self):
        p = self.run_cli("--query", "10.99999/absent")
        self.assertEqual(p.returncode, 0)
        self.assertIn("No approved evidence returned", p.stdout)
        self.assertNotIn("Excerpt:", p.stdout)

    def test_selection(self):
        for selection in ("0", "9", "bad"):
            p = self.run_cli("--query", "amber", "--select", selection)
            self.assertEqual(p.returncode, 0 if selection == "0" else 2)
            self.assertNotIn("Excerpt:", p.stdout)

    def test_duplicate_titles_and_principal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "approved.json"
            pack = built_pack()
            write(path, pack)
            args = (
                "--query",
                "imaginary",
                "--pack",
                str(path),
                "--principal",
                "local-demo",
            )
            p = self.run_cli(*args, "--choose", stdin="2\n")
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertEqual(p.stdout.count("Same fictional title"), 2)
            self.assertEqual(p.stdout.count("Excerpt:"), 1)
            for item in pack["items"]:
                self.assertIn(item["id"], p.stdout)
            choice = next(
                line
                for line in p.stdout.splitlines()
                if line.startswith("Evidence ID: ")
            ).split(": ")[1]
            item = next(i for i in pack["items"] if i["id"] == choice)
            self.assertIn(item["text"], p.stdout)
            p = self.run_cli(
                "--query", "imaginary", "--pack", str(path), "--principal", "other"
            )
            self.assertEqual(p.returncode, 0)
            self.assertIn("No approved evidence returned", p.stdout)
            self.assertNotIn("Excerpt:", p.stdout)

    def test_same_session_withdrawal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "approved.json"
            pack = built_pack()
            write(path, pack)
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    str(SCRIPT),
                    "--query",
                    "amber",
                    "--pack",
                    str(path),
                    "--principal",
                    "local-demo",
                    "--choose",
                ],
                cwd=tmp,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                # Four listing lines precede the selection prompt. The first is an explicit pack warning.
                prefix = b"".join(proc.stdout.readline() for _ in range(4))
                self.assertIn(pack["items"][0]["id"].encode(), prefix)
                pack["items"][0]["external_transfer"] = False
                write(path, pack)
                output, err = proc.communicate(b"1\n", timeout=30)
                self.assertEqual(proc.returncode, 1, prefix + output + err)
                self.assertIn(b"Selected evidence unavailable", output)
                self.assertNotIn(b"Excerpt:", output)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate(timeout=5)

    def test_terminal_escape(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("try_cli", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(
            mod.display("read\x1b[31m\u202e\n中文"), "read\\u001b[31m\\u202e\\u000a中文"
        )


if __name__ == "__main__":
    unittest.main()
