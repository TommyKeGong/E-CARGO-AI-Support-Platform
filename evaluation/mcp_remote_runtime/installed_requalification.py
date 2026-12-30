"""Qualify a fresh remote wheel installation with actual console processes.

The only added process wrapper is a fixture-only in-process TCP mapping
from the reserved canonical issuer DNS to a dynamic loopback TLS port.
The installed console script itself is executed by runpy, with isolated
Python, no checkout import path, no overridden application logic, no TLS
bypass and no external network. The parent provisions fictional PG only.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx2
import native_requalification as native
import run as managed
from app.evidence.recipient_access import (
    RecipientContext,
    RecipientSQLRepository,
    transfers,
)
from fixtures import setup, write
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import insert, select

COMMIT = "c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f"
VERSION = "1.0.0+git.c1ad0f9de026"
WHEEL_SHA = "bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78"
ROOT = Path(__file__).resolve().parents[2]

VERIFY = r"""
import hashlib,importlib.util,json,sys
from pathlib import Path
from importlib.metadata import distribution,version
from ecargo_evidence_server import remote_pilot_runtime
venv=Path(sys.argv[1]).resolve()
assert Path(sys.prefix).resolve()==venv and sys.prefix!=sys.base_prefix
package=Path(remote_pilot_runtime.__file__).resolve().parent
assert package.is_relative_to(venv)
d=distribution("ecargo-evidence-server")
assert d.version==sys.argv[2]
assert {e.name:e.value for e in d.entry_points if e.group=="console_scripts"}=={
 "ecargo-evidence-managed-local":"ecargo_evidence_server.managed_runtime:main",
 "ecargo-evidence-remote-pilot":"ecargo_evidence_server.remote_pilot_runtime:main",
 "ecargo-evidence-server":"ecargo_evidence_server.candidate_runtime:main"}
raw=(package/"SOURCE_MANIFEST.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()==sys.argv[3]
m=json.loads(raw)
assert m["source_commit"]==sys.argv[4]
assert len(m["files"])==19 and "remote_pilot_runtime.py" in m["files"]
for name,entry in m["files"].items():
 assert hashlib.sha256((package/name).read_bytes()).hexdigest()==entry["packaged_sha256"],name
for name in ("app","torch","onnxruntime","tokenizers","numpy","openai","fastapi","pypdf","ecargo_evidence_local"):
 assert importlib.util.find_spec(name) is None,name
print(json.dumps({"installed_version":d.version,"source_manifest_sha256":sys.argv[3],
 "source_module_count":len(m["files"]),"all_installed_bytes_match":True,
 "source_fallback_absent":True,"model_dependencies_absent":True,"sdk_version":version("mcp")}))
"""

WRAPPER = r"""
import anyio,importlib.util,runpy,sys
from pathlib import Path
from ecargo_evidence_server import remote_pilot_runtime
from importlib.metadata import version
entry=Path(sys.argv[1]).resolve()
issuer_port=int(sys.argv[2])
assert version("ecargo-evidence-server")=="1.0.0+git.c1ad0f9de026"
assert Path(remote_pilot_runtime.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert importlib.util.find_spec("app") is None
real=anyio.connect_tcp
async def fixture_connect(remote_host,remote_port,**kwargs):
 if remote_host=="issuer.example.invalid" and remote_port==443:
  return await real("127.0.0.1",issuer_port,**kwargs)
 if remote_host=="127.0.0.1":
  return await real(remote_host,remote_port,**kwargs)
 raise AssertionError("Non-fixture endpoint refused")
anyio.connect_tcp=fixture_connect
sys.argv=[str(entry),*sys.argv[3:]]
runpy.run_path(str(entry),run_name="__main__")
"""


def verify(venv, empty, wheel, env):
    raw = wheel.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == WHEEL_SHA
    with zipfile.ZipFile(wheel) as z:
        manifest = z.read("ecargo_evidence_server/SOURCE_MANIFEST.json")
    msha = hashlib.sha256(manifest).hexdigest()
    p = subprocess.run(
        [
            str(venv / "bin/python"),
            "-I",
            "-B",
            "-c",
            VERIFY,
            str(venv),
            VERSION,
            msha,
            COMMIT,
        ],
        cwd=empty,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    return json.loads(p.stdout)


class Installed:
    def __init__(self, venv, empty, wrapper, trust, env):
        self.venv = venv
        self.empty = empty
        self.wrapper = wrapper
        self.trust = trust
        self.env = env
        self.entry = venv / "bin/ecargo-evidence-remote-pilot"
        self.cli_count = 0
        self.starts = 0
        self.ready_checks = 0

    def run(self, args, *, allowed, env=None):
        self.cli_count += 1
        p = subprocess.run(
            [str(self.entry), *args],
            cwd=self.empty,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert (p.returncode == 0) is allowed, "Unexpected installed CLI result"
        return p

    @contextmanager
    def launch(self, config, doc, authority_port, env):
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        write(config, dict(doc, listen_port=port))
        # Exactly installed console script, in an isolated fresh interpreter.
        argv = [
            str(self.venv / "bin/python"),
            "-I",
            "-B",
            str(self.wrapper),
            str(self.entry),
            str(authority_port),
            "--enable-remote-pilot",
            "--config",
            str(config),
        ]
        p = subprocess.Popen(
            argv,
            cwd=self.empty,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.starts += 1
        url = f"https://127.0.0.1:{port}/mcp"
        discovery = (
            url.removesuffix("/mcp") + "/.well-known/oauth-protected-resource/mcp"
        )
        try:
            with httpx2.Client(verify=self.trust, trust_env=False, timeout=2) as http:
                for _ in range(300):
                    if p.poll() is not None:
                        raise RuntimeError(
                            "Installed remote process exited before readiness"
                        )
                    try:
                        r = http.get(discovery, headers={"Host": native.HOST})
                        if (
                            r.status_code == 200
                            and r.json()["resource"] == native.RESOURCE
                        ):
                            self.ready_checks += 1
                            break
                    except httpx2.HTTPError:
                        pass
                    time.sleep(0.03)
                else:
                    raise RuntimeError("Installed remote process readiness timeout")
            yield url
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=5)
                    raise RuntimeError("Installed process required forced kill")
            assert p.poll() in (0, -15), "Installed remote process failed shutdown"


async def sdk_version(exercise):
    async with (
        exercise.http(exercise.auth) as http,
        Client(
            streamable_http_client(exercise.url, http_client=http),
            mode="auto",
            cache=None,
            read_timeout_seconds=12,
        ) as client,
    ):
        assert client.server_info.version == VERSION
        assert {x.name for x in (await client.list_tools()).tools} == {
            "search",
            "fetch",
        }


def exercise(args):
    venv = args.venv.absolute()
    scratch = args.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir())
    assert args.out.parent.is_dir() and not args.out.exists()
    pg_bin = managed.exact_binaries(args.pg_bin)
    env = {
        "PATH": str(venv / "bin") + os.pathsep + os.defpath,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    with tempfile.TemporaryDirectory(dir=scratch, prefix="installed-remote-") as tmp:
        folder = Path(tmp)
        empty = folder / "empty"
        empty.mkdir()
        wrapper = folder / "fixture-only-dial.py"
        wrapper.write_text(WRAPPER, encoding="utf-8")
        info = verify(venv, empty, args.wheel.resolve(strict=True), env)
        root = folder / "config"
        config, doc, _, _ = setup(root)
        ca, cert, key = native.issuer_certificate(root)
        doc.update(
            profile=native.remote.PROFILE,
            resource=native.RESOURCE,
            issuer=native.ISSUER,
            introspection_endpoint=native.ENDPOINT,
            clients=["client-a"],
            db_name=native.DB,
            db_role=native.ROLE,
            issuer_ca=ca.name,
            listen_port=28769,
            approved_item_ids=["ev1_" + "a" * 64, "ev1_" + "b" * 64],
        )
        client_trust = native.trust(root / "issuer-ca.pem")
        write(root / "readers.json", {"bindings": [native.READER]})
        secret = secrets.token_hex(32)
        authority = native.CanonicalAuthority(doc, secret)
        installed = Installed(venv, empty, wrapper, client_trust, env)
        # Both previous console paths remain present and callable.
        for entry in ("ecargo-evidence-server", "ecargo-evidence-managed-local"):
            p = subprocess.run(
                [str(venv / "bin" / entry), "--help"],
                cwd=empty,
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert p.returncode == 0 and "usage:" in p.stdout.lower()
        with managed.u1.pg.private_cluster(pg_bin, folder) as admin:
            with (
                patch.object(managed, "DB", native.DB),
                patch.object(managed, "ROLE", native.ROLE),
            ):
                owner, dsn, items, rows = managed.init_managed_db(admin, doc)
            try:
                doc["approved_item_ids"] = [items[x].id for x in ("alpha", "fallback")]
                write(config, doc)
                flags = ["--config", str(config), "--validate-config-only"]
                assert json.loads(
                    installed.run(
                        flags + ["--enable-remote-pilot"], allowed=True
                    ).stdout
                ) == {"status": "remote_pilot_configuration_reviewed_not_started"}
                installed.run(flags, allowed=False)
                for wrong in (
                    {
                        "approved_item_ids": doc["approved_item_ids"]
                        + [items["private"].id]
                    },
                    {"approved_item_ids": [items["alpha"].id] * 2},
                    {"clients": ["client-a", "client-b"]},
                    {"resource": "https://127.0.0.1/mcp"},
                    {"profile": managed.runtime.PROFILE},
                ):
                    write(config, dict(doc, **wrong))
                    installed.run(flags + ["--enable-remote-pilot"], allowed=False)
                write(config, doc)
                with owner.begin() as conn:
                    row = dict(
                        conn.execute(
                            select(transfers).where(
                                transfers.c.binding_id == rows["a"]["binding_id"],
                                transfers.c.item_id == items["alpha"].id,
                            )
                        )
                        .mappings()
                        .one()
                    )
                    item = items["private"]
                    row.update(
                        item_id=item.id,
                        edition=item.edition,
                        locator=item.locator,
                        document_hash=native.sha("fixture-document-private"),
                        excerpt_sha256=native.sha(item.text),
                        authority_sha256=native.sha("third-test-review"),
                    )
                    conn.execute(insert(transfers), row)
                ordinary = {
                    r.id
                    for r in RecipientSQLRepository(owner).visible(
                        RecipientContext(
                            native.ISSUER, native.RESOURCE, "client-a", "reader-a"
                        )
                    )
                }
                assert ordinary == {
                    items[x].id for x in ("alpha", "fallback", "private")
                }
                service_env = {
                    **env,
                    native.remote.DATABASE_ENV: dsn,
                    native.remote.SECRET_ENV: secret,
                }
                installed.run(
                    ["--enable-remote-pilot", "--config", str(config)],
                    allowed=False,
                    env=env,
                )
                with owner.begin() as conn:
                    conn.exec_driver_sql("GRANT UPDATE ON papers TO " + native.ROLE)
                try:
                    installed.run(
                        ["--enable-remote-pilot", "--config", str(config)],
                        allowed=False,
                        env=service_env,
                    )
                finally:
                    with owner.begin() as conn:
                        conn.exec_driver_sql(
                            "REVOKE UPDATE ON papers FROM " + native.ROLE
                        )
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    sock.listen(16)
                    port = sock.getsockname()[1]
                    with managed.authority_server(authority, sock, cert, key):
                        before = authority.calls
                        token = authority.add("alice", "client-a")
                        with installed.launch(
                            config,
                            dict(doc, issuer_ca="wrong-ca.pem"),
                            port,
                            service_env,
                        ) as url:
                            with httpx2.Client(
                                verify=client_trust, trust_env=False, timeout=8
                            ) as http:
                                r = http.post(
                                    url,
                                    json=native.BODY,
                                    headers={
                                        **native.HDR,
                                        "Authorization": "Bearer " + token,
                                    },
                                )
                                assert r.status_code == 401
                        assert authority.calls == before
                        with installed.launch(config, doc, port, service_env) as url:
                            ex = native.Exercise(
                                url, client_trust, authority, owner, items, rows, root
                            )
                            asyncio.run(sdk_version(ex))
                            out = asyncio.run(ex.run())
                        assert (
                            authority.calls == authority.authenticated_calls
                            and authority.calls > 0
                        )
                out.update(info)
                out.update(
                    {
                        "status": "passed",
                        "exact_wheel_sha256": WHEEL_SHA,
                        "exact_source_commit": COMMIT,
                        "actual_installed_entrypoint": True,
                        "actual_console_processes": installed.starts,
                        "actual_direct_remote_cli_calls": installed.cli_count,
                        "legacy_console_help_checks": 2,
                        "anonymous_readiness_probes": installed.ready_checks,
                        "wire_version_matches": True,
                        "legacy_scoped_visible": len(ordinary),
                        "remote_allowlist": 2,
                        "actual_tls_issuer_posts": authority.calls,
                        "wrong_ca_denied_before_issuer_post": True,
                        "writable_reader_start_refused": True,
                        "no_credentials_start_refused": True,
                        "invalid_configuration_cases": 5,
                        "fixture_processes_stopped": True,
                        "external_service_calls": 0,
                        "model_calls": 0,
                        "public_listeners": 0,
                        "real_issuer": False,
                    }
                )
            finally:
                owner.dispose()
        out["cluster_stopped"] = True
        assert not any(empty.iterdir())
        out["empty_execution_directory_unchanged"] = True
    out["private_fixture_removed"] = not folder.exists()
    assert not any(scratch.iterdir())
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=2, sort_keys=True)
        f.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("venv", "wheel", "pg-bin", "scratch", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    exercise(p.parse_args())
    print("Fresh remote package official SDK/native TLS qualification passed")


if __name__ == "__main__":
    main()
