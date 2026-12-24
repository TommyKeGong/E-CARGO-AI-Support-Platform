"""Run installed candidate, not checkout code, in private disposable PG."""

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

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
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


@contextmanager
def private_cluster(pg_bin: Path, scratch: Path):
    if os.name != "posix" or os.geteuid() == 0:
        raise ValueError("This disposable harness requires a non-root POSIX user.")
    with tempfile.TemporaryDirectory(prefix="mcp-pg-", dir=scratch) as work:
        root = Path(work)
        data = root / "data"
        pwfile = root / "init.pw"
        password = secrets.token_urlsafe(40)
        with pwfile.open("x", encoding="utf-8") as scratch_pw:
            scratch_pw.write(password + "\n")
        pwfile.chmod(0o600)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]

        def pg(name, *args):
            subprocess.run(
                [str(pg_bin / name), *map(str, args)],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=90,
            )

        pg(
            "initdb",
            "-D",
            data,
            "--no-locale",
            "--encoding=UTF8",
            "--pwfile",
            pwfile,
            "--auth-local=reject",
            "--auth-host=scram-sha-256",
            "--username",
            "mcp_fixture_owner",
        )
        pwfile.unlink()
        # No non-loopback or Unix listener; unique per-run fixture credential.
        args = f"-c listen_addresses=127.0.0.1 -c unix_socket_directories='' -p {port}"
        try:
            pg(
                "pg_ctl",
                "-D",
                data,
                "-l",
                root / "server.log",
                "-o",
                args,
                "-w",
                "start",
            )
        except subprocess.CalledProcessError as exc:
            # This is only our newly-created synthetic cluster, never a shared server log.
            log = root / "server.log"
            diagnostic = (
                log.read_text(errors="replace")[-1200:] if log.is_file() else ""
            )
            raise RuntimeError("Disposable cluster failed: " + diagnostic) from exc
        try:
            engine = create_engine(
                URL.create(
                    "postgresql+psycopg",
                    username="mcp_fixture_owner",
                    database="postgres",
                    host="127.0.0.1",
                    port=port,
                    password=password,
                )
            )
            try:
                with engine.begin() as conn:
                    assert conn.scalar(text("SHOW listen_addresses")) == "127.0.0.1"
                    assert (
                        Path(conn.scalar(text("SHOW data_directory"))).resolve()
                        == data.resolve()
                    )
                    assert (
                        conn.scalar(text("SELECT current_user")) == "mcp_fixture_owner"
                    )
                    conn.exec_driver_sql("CREATE EXTENSION vector")
                yield engine
            finally:
                engine.dispose()
        finally:
            pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj))
    path.chmod(0o600)


async def wire(origin, token, item, owner, *, recipient, m1=False, locations=False):
    async with httpx2.AsyncClient(trust_env=False) as http:
        res = await http.get(origin + "/healthz")
        assert res.status_code == 200 and res.json() == {"status": "ready"}
        res = await http.post(origin + "/mcp", json={})
        assert res.status_code == 401
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": "Bearer " + token}, trust_env=False
        ) as http,
        Client(
            streamable_http_client(origin + "/mcp", http_client=http), cache=None
        ) as sdk,
    ):
        tools = (await sdk.list_tools()).tools
        assert {tool.name for tool in tools} == {"search", "fetch"}
        found = await sdk.call_tool("search", {"query": item.doi})
        assert [r["id"] for r in found.structured_content["results"]] == [item.id]
        fetched = await sdk.call_tool("fetch", {"id": item.id})
        assert fetched.structured_content["text"] == item.text
        meta_key = "dev.kegong.ecargo/locations"
        if locations:
            assert found.meta[meta_key] == {
                "version": 1,
                "offset_unit": "normalized-page-codepoints",
                "locations": [
                    {
                        "id": item.id,
                        "physical_pdf_page": 1,
                        "start": 0,
                        "end": len(item.text),
                    }
                ],
            }
        else:
            assert meta_key not in (found.meta or {})
        assert meta_key not in (fetched.meta or {})
        # Private metadata and schema are never archived; hash only.
        fetch_doc = fetched.structured_content
        receipt = fetch_doc["metadata"]["receipt_url"]
        assert receipt == f"{origin}/mcp/receipts/{item.id}"
        normalized_fetch = {
            **fetch_doc,
            "metadata": {
                **fetch_doc["metadata"],
                "receipt_url": f"<loopback>/mcp/receipts/{item.id}",
            },
        }
        probe = digest(
            json.dumps(
                {
                    "tools": [
                        tool.model_dump(mode="json", by_alias=True) for tool in tools
                    ],
                    "search": found.structured_content,
                    "search_content": [
                        x.model_dump(mode="json", by_alias=True) for x in found.content
                    ],
                    "fetch": normalized_fetch,
                },
                sort_keys=True,
            )
        )
        with owner.begin() as conn:
            if recipient:
                conn.execute(transfers.update().values(active=False))
            else:
                conn.execute(grants.delete())
        found = await sdk.call_tool("search", {"query": item.doi})
        assert found.structured_content["results"] == []
        assert (await sdk.call_tool("fetch", {"id": item.id})).is_error
        assert meta_key not in (found.meta or {})
        return probe if m1 else True


def serve(root, owner, *, recipient, m1=False, locations=False):
    role = "fixture_reader"
    password = secrets.token_hex(24)
    with owner.begin() as conn:
        # Reuse the same isolated reader across both launches.
        if not conn.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='fixture_reader')"
            )
        ):
            conn.exec_driver_sql(
                "REVOKE CREATE,TEMPORARY ON DATABASE postgres FROM PUBLIC"
            )
            conn.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            conn.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}'")
            conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
            conn.exec_driver_sql(
                f"ALTER ROLE {role} SET default_transaction_read_only=on"
            )
            conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE postgres TO {role}")
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,"
                f"mcp_evidence_grants,mcp_excerpt_vectors,mcp_recipient_bindings,"
                f"mcp_recipient_transfers TO {role}"
            )
        else:
            conn.exec_driver_sql(f"ALTER ROLE {role} PASSWORD '{password}'")
    item = Evidence(
        "synthetic",
        digest("v1") if m1 else "v1",
        f"p1:0-{len('Owned synthetic evidence about amber.')}" if m1 else "p1",
        "Synthetic",
        "Owned synthetic evidence about amber.",
        "https://example.invalid/synthetic",
        1,
        "10.5555/synthetic",
        None,
        "Owned synthetic test",
        "https://example.invalid/license",
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    issuer = "https://test-issuer.example.invalid"
    now = int(time.time())
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (root / "key.pem").write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    jti = secrets.token_hex(20)
    write(
        root / "registry.json",
        {
            "subjects": {"subject": "reader"},
            "active_tokens": [
                {
                    "subject": "subject",
                    "client_id": "registered",
                    "jti": jti,
                    "expires_at": now + 600,
                }
            ],
        },
    )
    config = {
        "issuer": issuer,
        "resource": origin + "/mcp",
        "public_keys": {"fixture": "key.pem"},
        "clients": ["registered"],
        "registry": "registry.json",
        "db_role": role,
        "retrieval_mode": "bm25",
    }
    if recipient:
        config["recipient_profile"] = "recipient-bound-v1"
    write(root / "config.json", config)
    binding = {
        "binding_id": digest("binding"),
        "issuer": issuer,
        "audience": origin + "/mcp",
        "client_id": "registered",
        "recipient_id": "fixture",
        "basis": BINDING_BASIS,
        "attestation_sha256": digest("fixture attestation"),
        "active": True,
        "starts_at": now - 1,
        "expires_at": now + 600,
    }
    if locations:
        assert recipient and m1
        config["listing_locations_manifest"] = "locations.json"
        write(root / "config.json", config)
        write(
            root / "locations.json",
            {
                "profile": "listing-locations-v1",
                "resource": origin + "/mcp",
                "issuer": issuer,
                "rows": [
                    {
                        "client_id": "registered",
                        "principal": "reader",
                        "binding_id": binding["binding_id"],
                        "recipient_id": binding["recipient_id"],
                        "item_id": item.id,
                        "edition": item.edition,
                        "excerpt_sha256": digest(item.text),
                        "locator": item.locator,
                        "physical_pdf_page": 1,
                        "start": 0,
                        "end": len(item.text),
                        "current": True,
                        "expires_at": now + 300,
                        "permission": "explicit-listing-location",
                        "review_sha256": digest("synthetic position review"),
                    }
                ],
            },
        )
    dh = digest("synthetic doc")
    with owner.begin() as conn:
        for table in (transfers, bindings, grants, exports, chunks, papers):
            conn.execute(table.delete())
        conn.execute(
            papers.insert().values(
                document_id="d",
                title=item.title,
                source_filename="synthetic",
                content_hash=dh,
                page_count=1,
            )
        )
        conn.execute(
            chunks.insert().values(
                chunk_id="c",
                document_id="d",
                chunk_index=0,
                chunk_text=item.text,
                pdf_page_index=0,
                pdf_page_number=1,
            )
        )
        conn.execute(
            exports.insert().values(
                item_id=item.id,
                document_id="d",
                document_hash=dh,
                chunk_id="c",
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
        conn.execute(grants.insert().values(principal="reader", item_id=item.id))
        if recipient:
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
                    principal="reader",
                    item_id=item.id,
                    edition=item.edition,
                    document_hash=dh,
                    locator=item.locator,
                    excerpt_sha256=digest(item.text),
                    authority_sha256=digest("fixture authority"),
                    permission=TRANSFER_PERMISSION,
                )
            )
    token = jwt.encode(
        {
            "iss": issuer,
            "aud": origin + "/mcp",
            "sub": "subject",
            "client_id": "registered",
            "jti": jti,
            "iat": now,
            "exp": now + 600,
            "scope": "evidence:read",
        },
        key,
        algorithm="RS256",
        headers={"kid": "fixture", "typ": "at+jwt"},
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["ECARGO_MCP_DATABASE_URL"] = owner.url.set(
        username=role, password=password
    ).render_as_string(hide_password=False)
    executable = Path(sys.executable).parent / "ecargo-evidence-server"
    cwd = root / "empty"
    cwd.mkdir()
    with subprocess.Popen(
        [str(executable), "--config", str(root / "config.json")],
        cwd=cwd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("Installed candidate exited")
                try:
                    with httpx2.Client(trust_env=False) as http:
                        if http.get(origin + "/healthz").status_code == 200:
                            break
                except httpx2.TransportError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Candidate startup timeout")
            probe = asyncio.run(
                wire(
                    origin,
                    token,
                    item,
                    owner,
                    recipient=recipient,
                    m1=m1,
                    locations=locations,
                )
            )
        finally:
            process.terminate()
            process.wait(timeout=15)
        assert process.returncode in (0, -15)
    return probe


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--m1", action="store_true")
    a = p.parse_args()
    assert not os.environ.get("PYTHONPATH")
    assert importlib.util.find_spec("app") is None
    assert all(
        importlib.util.find_spec(name) is None
        for name in ("onnxruntime", "tokenizers", "torch", "numpy")
    )
    with (
        tempfile.TemporaryDirectory(dir=a.scratch) as directory,
        private_cluster(a.pg_bin, a.scratch) as owner,
    ):
        root = Path(directory)
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        provision_recipient_store(owner)
        first, second = root / "legacy", root / "recipient"
        first.mkdir()
        second.mkdir()
        result = {
            "legacy": serve(first, owner, recipient=False),
            "recipient": serve(second, owner, recipient=True),
        }
        if a.m1:
            baseline, opted = root / "m1-off", root / "m1-on"
            baseline.mkdir()
            opted.mkdir()
            before = serve(baseline, owner, recipient=True, m1=True)
            after = serve(opted, owner, recipient=True, m1=True, locations=True)
            assert before == after
            result.update(
                {
                    "m1_location_metadata_verified": True,
                    "m1_schema_and_content_hash_unchanged": before,
                    "m1_revoked_metadata_absent": True,
                }
            )
    result.update(
        {
            "native_pg": True,
            "no_model_dependencies": True,
            "no_source_path": True,
            "cluster_stopped": True,
            "external_hosts": 0,
            "model_calls": 0,
        }
    )
    a.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
