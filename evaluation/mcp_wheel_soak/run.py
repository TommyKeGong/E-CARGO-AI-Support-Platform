"""SOAK1 foreground installed-wheel trial, synthetic local recipients only."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import httpx2
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from ecargo_evidence_server.excerpt_embeddings import provision_excerpt_store
from ecargo_evidence_server.models import Base
from ecargo_evidence_server.recipient_access import (
    BINDING_BASIS,
    TRANSFER_PERMISSION,
    bindings,
    provision_recipient_store,
    transfers,
)
from ecargo_evidence_server.service import Evidence
from ecargo_evidence_server.sql_repository import (
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import delete, text

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "wheel_fixture", ROOT / "evaluation/mcp_server_wheel/run.py"
)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
VERSION = "1.0.0+git.73cf201762f6"
WHEEL_SHA = "fa31ab5730b0edecae16a1c1e3b818652d426b10b1eee8c9b225b80f24ca3f15"
PROTOCOL_SHA = "df938a4e2563e9e83ec737435089f91371b7fe5ca3c2e5b84b0ad53ea9b01d6f"
CUTOFF = datetime(2026, 12, 24, 15, 41, 30, tzinfo=UTC).timestamp()
HARD = datetime(2026, 12, 24, 15, 44, 0, tzinfo=UTC).timestamp()
ISSUER = "https://test-issuer.example.invalid"
ROLE = "soak_fixture_reader"
SUBJECTS = {"subject-a": "reader-a", "subject-b": "reader-b"}
CLIENTS = {"subject-a": "client-a", "subject-b": "client-b"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc():
    return datetime.now(UTC).isoformat()


def private_atomic(path, obj):
    # Only metadata. Replace a file this invocation explicitly owns; no source path/raw response.
    data = json.dumps(obj, indent=2, sort_keys=True) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, prefix=".soak-progress-", delete=False
    ) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()


def fixture(owner, origin, end):
    password = secrets.token_hex(24)
    role = ROLE
    Base.metadata.create_all(owner)
    manifest_metadata.create_all(owner)
    provision_excerpt_store(owner)
    provision_recipient_store(owner)
    items = {}
    now = int(time.time())
    with owner.begin() as conn:
        assert conn.scalar(text("SHOW server_version")).startswith("16.16")
        assert conn.scalar(text("SHOW listen_addresses")) == "127.0.0.1"
        conn.exec_driver_sql("REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC")
        conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.exec_driver_sql(
            f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'"
        )
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        conn.exec_driver_sql(f"ALTER ROLE {role} SET default_transaction_read_only=on")
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {role}")
        conn.exec_driver_sql(
            "GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors,mcp_recipient_bindings,mcp_recipient_transfers TO "
            + role
        )
        for sub, principal in SUBJECTS.items():
            tag = sub[-1]
            item = Evidence(
                f"fixture-{tag}",
                w.digest("edition-" + tag),
                "p1",
                f"Synthetic fixture {tag}",
                f"Fictional amber soak evidence {tag}.",
                f"https://example.invalid/fixture-{tag}",
                1,
                f"10.5555/soak-{tag}",
                None,
                "Fictional owner test",
                "https://example.invalid/license",
            )
            items[sub] = item
            dh = w.digest("doc-" + tag)
            conn.execute(
                papers.insert().values(
                    document_id=tag,
                    title=item.title,
                    source_filename="fixture",
                    content_hash=dh,
                    page_count=1,
                )
            )
            conn.execute(
                chunks.insert().values(
                    chunk_id=tag,
                    document_id=tag,
                    chunk_index=0,
                    chunk_text=item.text,
                    pdf_page_index=0,
                    pdf_page_number=1,
                )
            )
            conn.execute(
                exports.insert().values(
                    item_id=item.id,
                    document_id=tag,
                    document_hash=dh,
                    chunk_id=tag,
                    start_char=0,
                    char_count=len(item.text),
                    source_key=item.source,
                    edition=item.edition,
                    locator=item.locator,
                    title=item.title,
                    canonical_url=item.url,
                    doi=item.doi,
                    attribution=item.attribution,
                    license_url=item.license_url,
                    external_transfer=True,
                )
            )
            conn.execute(grants.insert().values(principal=principal, item_id=item.id))
            binding = {
                "binding_id": w.digest("binding-" + tag),
                "issuer": ISSUER,
                "audience": origin + "/mcp",
                "client_id": CLIENTS[sub],
                "recipient_id": "fictional-" + tag,
                "basis": BINDING_BASIS,
                "attestation_sha256": w.digest("fixture-attestation-" + tag),
                "active": True,
                "starts_at": now - 5,
                "expires_at": int(end) + 300,
            }
            conn.execute(bindings.insert().values(**binding))
            transfer = {
                k: binding[k]
                for k in (
                    "binding_id",
                    "issuer",
                    "audience",
                    "client_id",
                    "recipient_id",
                    "active",
                    "starts_at",
                    "expires_at",
                )
            }
            conn.execute(
                transfers.insert().values(
                    **transfer,
                    principal=principal,
                    item_id=item.id,
                    edition=item.edition,
                    document_hash=dh,
                    locator=item.locator,
                    excerpt_sha256=w.digest(item.text),
                    authority_sha256=w.digest("fixture-authority-" + tag),
                    permission=TRANSFER_PERMISSION,
                )
            )
    return items, owner.url.set(username=role, password=password).render_as_string(
        hide_password=False
    )


class Bearer(httpx2.Auth):
    def __init__(self, origin, token):
        self.origin, self.token = origin, token

    def auth_flow(self, request):
        if not str(request.url).startswith(self.origin + "/"):
            raise ValueError("Fixture origin mismatch")
        request.headers["Authorization"] = "Bearer " + self.token
        yield request


def issue(root, key, origin):
    now = int(time.time())
    rows = []
    tokens = {}
    for sub in SUBJECTS:
        jti = secrets.token_hex(20)
        rows.append(
            {
                "subject": sub,
                "client_id": CLIENTS[sub],
                "jti": jti,
                "expires_at": now + 1800,
            }
        )
        tokens[sub] = jwt.encode(
            {
                "iss": ISSUER,
                "aud": origin + "/mcp",
                "sub": sub,
                "client_id": CLIENTS[sub],
                "jti": jti,
                "iat": now,
                "exp": now + 1800,
                "scope": "evidence:read",
            },
            key,
            algorithm="RS256",
            headers={"kid": "fixture", "typ": "at+jwt"},
        )
    private_atomic(
        root / "registry.json", {"subjects": SUBJECTS, "active_tokens": rows}
    )
    return tokens, now + 1800


def mem(pid):
    out = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(("VmRSS:", "VmHWM:")):
            k, v = line.split(":", 1)
            out[k.lower() + "_kib"] = int(v.split()[0])
    return out


def quantile(vals):
    return {
        "n": len(vals),
        "p50_ms": round(median(vals), 3) if vals else None,
        "p95_ms": round(sorted(vals)[math.ceil(0.95 * len(vals)) - 1], 3)
        if vals
        else None,
    }


def summarize(report):
    vals = [c["ms"] for s in report["samples"] for c in s["calls"]]
    successes = [s for s in report["samples"] if s["status"] == "ok"]
    report["summary"] = {
        "attempted_samples": len(report["samples"]),
        "successful_samples": len(successes),
        "failed_samples": len(report["samples"]) - len(successes),
        "requests": sum(len(s["calls"]) for s in report["samples"]),
        "expected_denials": sum(
            c["expected_denial"] for s in report["samples"] for c in s["calls"]
        ),
        "successful_denials": sum(
            c["expected_denial"] and c["ok"]
            for s in report["samples"]
            for c in s["calls"]
        ),
        "unexpected_call_errors": sum(
            not c["ok"] for s in report["samples"] for c in s["calls"]
        ),
        "latency": quantile(vals),
        "first_sample_latency": quantile(
            [c["ms"] for c in report["samples"][0]["calls"]]
        )
        if report["samples"]
        else quantile([]),
        "last_sample_latency": quantile(
            [c["ms"] for c in report["samples"][-1]["calls"]]
        )
        if report["samples"]
        else quantile([]),
        "first_rss_kib": successes[0].get("vmrss_kib") if successes else None,
        "last_rss_kib": successes[-1].get("vmrss_kib") if successes else None,
        "peak_server_hwm_kib": max(
            (s.get("vmhwm_kib", 0) for s in report["samples"]), default=0
        ),
        "observed_success_span_seconds": round(
            successes[-1]["elapsed_s"] - successes[0]["elapsed_s"], 3
        )
        if successes
        else 0,
    }


async def soak(
    root,
    key,
    origin,
    tokens,
    expiry,
    items,
    owner,
    proc,
    report,
    out,
    interval,
    count,
    deadline,
):
    stack = AsyncExitStack()
    clients = {}
    start = time.monotonic()
    consecutive = 0
    revoked = False

    def stamp():
        summarize(report)
        private_atomic(out, report)

    async def close():
        nonlocal stack, clients
        try:
            async with asyncio.timeout(15):
                await stack.aclose()
        finally:
            stack = AsyncExitStack()
            clients = {}

    async def open_clients():
        for sub in SUBJECTS:
            if sub not in clients:
                http = await stack.enter_async_context(
                    httpx2.AsyncClient(
                        trust_env=False, timeout=10, auth=Bearer(origin, tokens[sub])
                    )
                )
                c = await stack.enter_async_context(
                    Client(
                        streamable_http_client(origin + "/mcp", http_client=http),
                        read_timeout_seconds=10,
                        cache=None,
                    )
                )
                clients[sub] = c

    try:
        for index in range(1, count + 1):
            target = start + (index - 1) * interval
            wait = max(0, target - time.monotonic())
            if time.time() + wait > deadline:
                break
            await asyncio.sleep(wait)
            if time.time() > deadline:
                break
            sample = {
                "index": index,
                "utc": utc(),
                "elapsed_s": round(time.monotonic() - start, 3),
                "pid": proc.pid,
                "calls": [],
                "status": "pending",
            }
            report["samples"].append(sample)
            try:
                if proc.poll() is not None:
                    report["unexpected_exit"] = True
                    raise RuntimeError("server exited")
                async with asyncio.timeout(45):
                    if index > 1 and (
                        (index - 1) % 5 == 0 or expiry - time.time() < interval + 60
                    ):
                        await close()
                        tokens, expiry = issue(root, key, origin)
                        report["token_rotations"] += 1
                        sample["rotated"] = True
                    await open_clients()
                    if index == 5:
                        with owner.begin() as conn:
                            conn.execute(
                                delete(grants).where(
                                    grants.c.principal == SUBJECTS["subject-a"],
                                    grants.c.item_id == items["subject-a"].id,
                                )
                            )
                        revoked = True
                        report["revocation_committed_at_sample"] = index

                    async def call(
                        kind,
                        operation,
                        expected_denial=False,
                        check=None,
                        sample=sample,
                    ):
                        t = time.perf_counter()
                        ok = False
                        try:
                            r = await operation()
                            if check:
                                check(r)
                            ok = True
                            return r
                        finally:
                            sample["calls"].append(
                                {
                                    "kind": kind,
                                    "ms": round((time.perf_counter() - t) * 1000, 3),
                                    "expected_denial": expected_denial,
                                    "ok": ok,
                                }
                            )

                    async with httpx2.AsyncClient(trust_env=False, timeout=8) as http:

                        def health(r):
                            assert r.status_code == 200 and r.json() == {
                                "status": "ready"
                            }

                        await call(
                            "health",
                            lambda: http.get(origin + "/healthz"),
                            check=health,
                        )

                    async def subject(client, sub, kind, revoked=revoked):
                        item = items[sub]
                        denied = revoked and sub == "subject-a"

                        def sr(r):
                            assert not r.is_error and r.structured_content == {
                                "results": [] if denied else [item.listing()]
                            }

                        await call(
                            kind + "-search",
                            lambda: client.call_tool(
                                "search", {"query": "amber soak evidence"}
                            ),
                            check=sr,
                        )

                        def fr(r):
                            if denied:
                                assert r.is_error and r.structured_content is None
                            else:
                                want = item.document()
                                want["metadata"]["receipt_url"] = (
                                    origin + "/mcp/receipts/" + item.id
                                )
                                assert not r.is_error and r.structured_content == want

                        await call(
                            kind + "-fetch",
                            lambda: client.call_tool("fetch", {"id": item.id}),
                            expected_denial=denied,
                            check=fr,
                        )

                    for sub, c in clients.items():
                        await subject(c, sub, "existing-" + sub[-1])
                    sample["negotiated_protocols"] = {
                        sub: c.protocol_version for sub, c in clients.items()
                    }
                    if index == 5:
                        for sub in SUBJECTS:
                            async with (
                                httpx2.AsyncClient(
                                    trust_env=False,
                                    timeout=10,
                                    auth=Bearer(origin, tokens[sub]),
                                ) as fresh_http,
                                Client(
                                    streamable_http_client(
                                        origin + "/mcp", http_client=fresh_http
                                    ),
                                    read_timeout_seconds=10,
                                    cache=None,
                                ) as fresh,
                            ):
                                await subject(fresh, sub, "fresh-" + sub[-1])
                        report["revocation_old_and_fresh_clients_pass"] = True
                    sample.update(mem(proc.pid))
                    sample["status"] = "ok"
                    consecutive = 0
            except Exception as exc:  # noqa: BLE001 - only redact error type in receipt
                sample["status"] = "failed"
                sample["error_type"] = type(exc).__name__
                import traceback

                loc = traceback.extract_tb(exc.__traceback__)[-1]
                sample["error_location"] = {
                    "file_basename": Path(loc.filename).name,
                    "line": loc.lineno,
                }
                consecutive += 1
                if proc.poll() is not None:
                    report["unexpected_exit"] = True
                if report["unexpected_exit"] or consecutive >= 2:
                    report["status"] = "aborted"
                    stamp()
                    break
                try:
                    await close()
                except Exception as close_error:  # noqa: BLE001
                    sample["client_close_error_type"] = type(close_error).__name__
                    report["status"] = "aborted"
                    stamp()
                    break
            stamp()
            print(
                f"SOAK1 sample={index} status={sample['status']} elapsed_s={sample['elapsed_s']} calls={len(sample['calls'])} rotations={report['token_rotations']}",
                flush=True,
            )
        if report["status"] == "running":
            report["status"] = "sampling_complete"
    finally:
        await close()
        report["sample_loop_finished_utc"] = utc()
        stamp()


def run(args):
    assert sha((HERE / "PROTOCOL.md").read_bytes()) == PROTOCOL_SHA
    assert not os.environ.get("PYTHONPATH") and importlib.util.find_spec("app") is None
    assert all(
        importlib.util.find_spec(x) is None
        for x in ("onnxruntime", "tokenizers", "torch", "numpy")
    )
    assert importlib.metadata.version("ecargo-evidence-server") == VERSION
    wheel = (
        ROOT.parent
        / "vstamp1-artifacts/server-a"
        / f"ecargo_evidence_server-{VERSION}-py3-none-any.whl"
    )
    assert wheel.stat().st_size == 54110 and sha(wheel.read_bytes()) == WHEEL_SHA
    assert (
        Path(sys.executable).parent.resolve()
        == (ROOT.parent / "vstamp1-artifacts/server-installed/bin").resolve()
    )
    assert (
        args.out.is_absolute() and not args.out.exists() and not args.out.is_symlink()
    )
    deadline = time.time() + 30 if args.fast else CUTOFF
    interval = 1 if args.fast else 300
    count = 6 if args.fast else 68
    hard = time.time() + 180 if args.fast else HARD
    assert time.time() < deadline < hard
    report = {
        "status": "starting",
        "technical_fast": args.fast,
        "version": VERSION,
        "wheel_sha256": WHEEL_SHA,
        "protocol_sha256": PROTOCOL_SHA,
        "started_utc": utc(),
        "sampling_deadline_utc": datetime.fromtimestamp(deadline, UTC).isoformat(),
        "interval_s": interval,
        "max_samples": count,
        "samples": [],
        "token_rotations": 0,
        "unexpected_exit": False,
        "unexpected_restarts": 0,
        "model_calls": 0,
        "external_hosts": 0,
        "listener_loopback_only": True,
        "reader_default_read_only": True,
        "server_stopped": False,
        "cluster_stopped": False,
    }
    private_atomic(args.out, report)
    begin = time.monotonic()

    def interrupt(_signum, _frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGALRM, interrupt)
    signal.alarm(max(1, int(hard - time.time())))
    proc = None
    try:
        with (
            tempfile.TemporaryDirectory(prefix="soak1-", dir=args.scratch) as temp,
            w.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner,
        ):
            root = Path(temp)
            with socket.socket() as reserve:
                reserve.bind(("127.0.0.1", 0))
                origin = f"http://127.0.0.1:{reserve.getsockname()[1]}"
            items, dsn = fixture(owner, origin, hard)
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            (root / "key.pem").write_bytes(
                key.public_key().public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            (root / "key.pem").chmod(0o600)
            cfg = {
                "issuer": ISSUER,
                "resource": origin + "/mcp",
                "public_keys": {"fixture": "key.pem"},
                "clients": list(CLIENTS.values()),
                "registry": "registry.json",
                "db_role": ROLE,
                "retrieval_mode": "bm25",
                "recipient_profile": "recipient-bound-v1",
            }
            w.write(root / "config.json", cfg)
            tokens, expiry = issue(root, key, origin)
            empty = root / "empty"
            empty.mkdir()
            env = {
                "PATH": os.environ.get("PATH", os.defpath),
                "LANG": "C.UTF-8",
                "ECARGO_MCP_DATABASE_URL": dsn,
            }
            with subprocess.Popen(
                [
                    str(Path(sys.executable).parent / "ecargo-evidence-server"),
                    "--config",
                    str(root / "config.json"),
                ],
                cwd=empty,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ) as proc:
                report["server_pid"] = proc.pid
                server_start = time.monotonic()
                try:
                    with httpx2.Client(trust_env=False, timeout=3) as http:
                        for _ in range(100):
                            if proc.poll() is not None:
                                raise RuntimeError("server startup exited")
                            try:
                                if http.get(origin + "/healthz").status_code == 200:
                                    break
                            except httpx2.HTTPError:
                                pass
                            time.sleep(0.2)
                        else:
                            raise RuntimeError("server startup timeout")
                        anon = http.post(
                            origin + "/mcp",
                            headers={"accept": "application/json,text/event-stream"},
                            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        )
                        assert anon.status_code == 401
                    report["startup_anonymous_denied"] = True
                    report["server_ready_utc"] = utc()
                    report["status"] = "running"
                    private_atomic(args.out, report)
                    asyncio.run(
                        soak(
                            root,
                            key,
                            origin,
                            tokens,
                            expiry,
                            items,
                            owner,
                            proc,
                            report,
                            args.out,
                            interval,
                            count,
                            deadline,
                        )
                    )
                finally:
                    report["server_observed_uptime_seconds"] = round(
                        time.monotonic() - server_start, 3
                    )
                    if proc.poll() is not None:
                        report["unexpected_exit"] = True
                    else:
                        proc.terminate()
                        try:
                            proc.wait(timeout=15)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=5)
                            report["forced_server_kill"] = True
                    report["server_stopped"] = proc.poll() is not None
                    report["server_exit_code"] = proc.returncode
        report["cluster_stopped"] = True
        if report["status"] == "sampling_complete":
            report["status"] = "complete"
    except KeyboardInterrupt:
        report["status"] = "interrupted"
    except Exception as exc:  # noqa: BLE001 - do not log SQL, keys, or source data
        report["status"] = "failed"
        report["fatal_error_type"] = type(exc).__name__
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        report["fatal_location"] = {
            "file_basename": Path(loc.filename).name,
            "line": loc.lineno,
        }
    finally:
        signal.alarm(0)
        report["finished_utc"] = utc()
        report["actual_total_elapsed_seconds"] = round(time.monotonic() - begin, 3)
        summarize(report)
        private_atomic(args.out, report)
        print(
            f"SOAK1 finished status={report['status']} samples={len(report['samples'])} elapsed_s={report['actual_total_elapsed_seconds']} server_stopped={report['server_stopped']} cluster_stopped={report['cluster_stopped']}",
            flush=True,
        )
    return (
        0
        if report["status"] == "complete"
        and report["cluster_stopped"]
        and report["server_stopped"]
        else 1
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fast", action="store_true")
    raise SystemExit(run(p.parse_args()))
