"""Independent M2 native PG reader/export + official stdio test; no private corpus."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from copy import deepcopy
from pathlib import Path

from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.operator_input import canonical, sha
from app.evidence.operator_runtime import operator_metadata, state
from app.evidence.service import Evidence
from app.evidence.sql_repository import (
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from mcp import Client, StdioServerParameters
from sqlalchemy import create_engine, delete, insert, select, text, update
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]
PURPOSE = "single-reader-local-mcp-snapshot"
WARNING = "once-copied-cannot-be-remotely-revoked"
DENIED = {"status": "unavailable-or-unapproved", "snapshot_written": False}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pg = load("isolated_m2_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py")
j3 = load("approved_j3_exact", ROOT / "evaluation/mcp_stdio_pack/run.py")


def write(path, obj):
    path.write_bytes(canonical(obj) + b"\n")
    path.chmod(0o600)


def synth(key, url=None, license_ok=True):
    return Evidence(
        key,
        sha(key.encode()),
        "fictional page one",
        "Invented fixture " + key,
        "Imaginary export-only verification passage " + key + ".",
        url or f"https://example.invalid/{key}#page=1",
        1,
        f"10.5555/{key}",
        None,
        "Fictional test fixture" if license_ok else None,
        "https://example.invalid/synthetic-license" if license_ok else None,
    )


def add(conn, item, caller, cleared=True, bad_version=False, partial=False):
    # Exact item content and IDs, including licensed J3 identity; private suffix
    # stays outside the manifest-approved slice.
    doc_id = sha(item.source.encode())[:32]
    chunk = sha((item.source + "-m2").encode())
    conn.execute(
        insert(papers),
        {
            "document_id": doc_id,
            "title": item.title,
            "source_filename": item.source + ".fixture",
            "content_hash": item.edition,
            "page_count": max(1, item.page),
        },
    )
    raw = (
        ("UNAPPROVED_NEIGHBOR_PREFIX " + item.text + " UNAPPROVED_NEIGHBOR_SUFFIX")
        if partial
        else item.text
    )
    offset = len("UNAPPROVED_NEIGHBOR_PREFIX ") if partial else 0
    conn.execute(
        insert(chunks),
        {
            "chunk_id": chunk,
            "document_id": doc_id,
            "chunk_index": 0,
            "chunk_text": raw,
            "pdf_page_index": item.page - 1,
            "pdf_page_number": item.page,
        },
    )
    conn.execute(
        insert(exports),
        {
            "item_id": item.id,
            "document_id": doc_id,
            "document_hash": "f" * 64 if bad_version else item.edition,
            "chunk_id": chunk,
            "start_char": offset,
            "char_count": len(item.text),
            "source_key": item.source,
            "edition": item.edition,
            "locator": item.locator,
            "title": item.title,
            "canonical_url": item.url,
            "doi": item.doi,
            "isbn": item.isbn,
            "attribution": item.attribution or "",
            "license_url": item.license_url or "",
            "external_transfer": cleared,
        },
    )
    conn.execute(insert(grants), {"principal": caller, "item_id": item.id})
    return chunk


def descriptor(item):
    return {
        "id": item.id,
        "source": item.source,
        "edition": item.edition,
        "locator": item.locator,
        "pdf_page": item.page,
        "text_sha256": sha(item.text.encode()),
    }


async def sdk_pack(path, expected, principal, wrong=False):
    args = [
        "-B",
        "-m",
        "app.evidence.stdio_pack",
        "--pack",
        str(path),
        "--principal",
        principal,
    ]
    params = StdioServerParameters(
        command=sys.executable,
        args=args,
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "backend"), "PYTHONUTF8": "1"},
    )
    calls = 0
    receipts = []
    async with Client(params, read_timeout_seconds=20) as c:
        tools = await c.list_tools()
        calls += 1
        assert {t.name for t in tools.tools} == {"search", "fetch"}
        for item in expected:
            found = await c.call_tool("search", {"query": item.doi})
            calls += 1
            if wrong:
                assert not found.is_error and found.structured_content == {
                    "results": []
                }
            else:
                assert not found.is_error and found.structured_content == {
                    "results": [item.listing()]
                }
            doc = await c.call_tool("fetch", {"id": item.id})
            calls += 1
            if wrong:
                assert doc.is_error
            else:
                assert not doc.is_error and doc.structured_content == item.document()
                assert "UNAPPROVED_NEIGHBOR_" not in doc.structured_content["text"]
                receipts.append(
                    {
                        "evidence_id": item.id,
                        "edition_sha256": item.edition,
                        "text_sha256": sha(doc.structured_content["text"].encode()),
                        "page": item.page,
                        "citation_url_sha256": sha(item.url.encode()),
                    }
                )
        deny = await c.call_tool("fetch", {"id": "ev1_" + "a" * 64})
        calls += 1
        assert deny.is_error
    return calls, receipts


def run(args):
    result = {"checks": {}, "cli_calls": 0, "sdk_calls": 0, "generation_calls": 0}
    licensed = j3.make_licensed(args.licensed_folder)
    real = [
        j3.expected_entry(s, i)
        for s, i in zip(licensed["sources"], licensed["items"], strict=True)
    ]
    assert len(real) == 2
    eligible = [*real, synth("portable-synthetic")]
    private = synth("other-reader")
    withheld = synth("withheld-release")
    stale = synth("stale-edition")
    no_license = synth("missing-license", license_ok=False)
    legacy = synth("legacy-loopback", "http://127.0.0.1:6912/fictional")
    no_anchor = synth(
        "missing-page-anchor", "https://example.invalid/missing-page-anchor"
    )
    every = [*eligible, private, withheld, stale, no_license, legacy, no_anchor]
    with (
        tempfile.TemporaryDirectory(prefix="m2-export-", dir=args.scratch) as directory,
        pg.private_cluster(args.pg_bin, args.scratch) as admin,
    ):
        root = Path(directory)
        # Temp root is private; all files scoped here, never a published pack.
        root.chmod(0o700)
        deployment = str(uuid.uuid4())
        suffix = deployment.replace("-", "")[:12]
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
        db = "mcp_candidate_" + deployment.replace("-", "")
        op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"CREATE ROLE {op} LOGIN PASSWORD '{op_pw}'")
            conn.exec_driver_sql(f"CREATE ROLE {reader} LOGIN PASSWORD '{reader_pw}'")
            conn.exec_driver_sql(f"CREATE DATABASE {db} OWNER {op}")
            conn.exec_driver_sql(
                f"ALTER ROLE {reader} SET default_transaction_read_only=on"
            )

        def engine(user, password):
            return create_engine(
                URL.create(
                    "postgresql+psycopg",
                    username=user,
                    password=password,
                    host="127.0.0.1",
                    port=admin.url.port,
                    database=db,
                ),
                hide_parameters=True,
            )

        bootstrap = engine(admin.url.username, admin.url.password)
        owner = engine(op, op_pw)
        client_engine = engine(reader, reader_pw)
        try:
            with bootstrap.begin() as conn:
                conn.exec_driver_sql("CREATE EXTENSION vector")
                conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {reader}")
                conn.exec_driver_sql(f"REVOKE ALL ON DATABASE {db} FROM PUBLIC")
                conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {db} TO {reader}")
                result["pg"] = conn.scalar(text("SHOW server_version"))
                result["pgvector"] = conn.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                )
            Base.metadata.create_all(owner)
            manifest_metadata.create_all(owner)
            provision_excerpt_store(owner)
            operator_metadata.create_all(owner)
            policy = sha(canonical(["operator-policy-v1", ["one", "two"]]))
            with owner.begin() as conn:
                conn.execute(
                    insert(state),
                    {
                        "singleton": 1,
                        "deployment": deployment,
                        "policy_sha": policy,
                        "generation": 0,
                    },
                )
                conn.exec_driver_sql(
                    f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors,mcp_operator_state TO {reader}"
                )
                chunk_by_id = {
                    item.id: add(
                        conn,
                        item,
                        "two" if item == private else "one",
                        cleared=item != withheld,
                        bad_version=item == stale,
                        partial=item == eligible[-1],
                    )
                    for item in every
                }
            with client_engine.connect() as conn:
                assert conn.scalar(text("SHOW transaction_read_only")) == "on"
                assert not conn.scalar(
                    text(
                        "SELECT has_table_privilege(current_user,'mcp_operator_state','UPDATE')"
                    )
                )
                assert conn.scalar(
                    text(
                        "SELECT has_table_privilege(current_user,'mcp_operator_state','SELECT')"
                    )
                )
            result["checks"]["native_reader_read_only_state_select"] = True
            target = root / "target.json"
            write(
                target,
                {
                    "format": 1,
                    "deployment": deployment,
                    "host": "127.0.0.1",
                    "port": admin.url.port,
                    "database": db,
                    "operator": op,
                    "reader": reader,
                    "allowed_principals": ["one", "two"],
                },
            )
            request = root / "request.json"
            payload = {
                "format": 1,
                "purpose": PURPOSE,
                "deployment": deployment,
                "recipient": "one",
                "consumer": "local-demo",
                "items": [descriptor(i) for i in eligible],
            }
            write(request, payload)
            plan = root / "plan.json"
            out = root / "pack.json"
            secrets_set = [op_pw, reader_pw]
            contents = [item.text for item in every]

            def cli(
                mode,
                req=request,
                pl=plan,
                dest=out,
                approval=None,
                ack=False,
                ok=True,
                env_extra=None,
                target_file=target,
            ):
                result["cli_calls"] += 1
                command = [
                    sys.executable,
                    "-B",
                    "-m",
                    "app.evidence.pack_export",
                    mode,
                    "--target",
                    str(target_file),
                    "--request",
                    str(req),
                    "--plan",
                    str(pl),
                    "--output",
                    str(dest),
                ]
                if approval is not None:
                    command += ["--approved-plan-sha", approval]
                if ack:
                    command += ["--acknowledge-copy"]
                env = {
                    k: v
                    for k, v in os.environ.items()
                    if k in {"PATH", "HOME", "LANG", "LC_ALL", "TERM"}
                }
                env.update(
                    PYTHONPATH=str(ROOT / "backend"),
                    ECARGO_MCP_DATABASE_URL=client_engine.url.render_as_string(
                        hide_password=False
                    ),
                )
                if env_extra:
                    env.update(env_extra)
                proc = subprocess.run(
                    command,
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    check=False,
                    text=True,
                    timeout=25,
                )
                assert not proc.stderr
                assert not any(x in proc.stdout for x in secrets_set + contents)
                observed = json.loads(proc.stdout)
                if ok:
                    assert (
                        proc.returncode == 0
                        and observed["warning"] == WARNING
                        and observed["mode"] == mode
                    )
                else:
                    assert proc.returncode != 0 and observed == DENIED
                return observed

            def bad_request(label, obj, **kw):
                r = root / (label + "-request.json")
                p = root / (label + "-plan.json")
                o = root / (label + "-pack.json")
                write(r, obj)
                cli("dry-run", r, p, o, ok=False, **kw)
                assert not p.exists() and not o.exists()
                result["checks"][label] = True

            def reject(label, **kw):
                cli("export", ok=False, **kw)
                result["checks"][label] = True

            dry = cli("dry-run")
            assert (
                dry["approved_items"] == len(eligible)
                and not dry["snapshot_written"]
                and not out.exists()
            )
            plan_body = json.loads(plan.read_bytes())
            assert (
                sha(canonical(plan_body)) == dry["plan_sha256"]
                and plan_body["request_sha256"] == sha(request.read_bytes())
                and plan_body["target_sha256"] == sha(target.read_bytes())
                and plan_body["recipient"] == "one"
                and plan_body["consumer"] == "local-demo"
                and plan_body["generation"] == 0
                and plan_body["output_path_sha256"] == sha(os.fsencode(str(out)))
                and plan_body["expires"] - plan_body["created"] == 300
                and plan_body["output_sha256"] == dry["output_sha256"]
                and all(
                    x["id"] == i.id
                    and x["text_sha256"] == sha(i.text.encode())
                    and x["url"] == i.url
                    for x, i in zip(plan_body["entries"], eligible, strict=True)
                )
                and not any(x in plan.read_text() for x in contents)
                and plan.stat().st_mode & 0o777 == 0o600
            )
            assert (
                str(uuid.UUID(plan_body["plan_id"])) == plan_body["plan_id"]
                and uuid.UUID(plan_body["plan_id"]).version == 4
            )
            result["checks"]["dry_run_exact_hash_binding_no_payload"] = True
            second = root / "second-plan.json"
            d2 = cli("dry-run", pl=second)
            second_body = json.loads(second.read_bytes())
            assert (
                d2["plan_sha256"] != dry["plan_sha256"]
                and second_body["plan_id"] != plan_body["plan_id"]
            )
            result["checks"]["fresh_uuid_plan_same_request_destination"] = True
            reject(
                "swapped_plan_digest", pl=second, approval=dry["plan_sha256"], ack=True
            )
            reject("missing_ack", approval=dry["plan_sha256"])
            reject("missing_approval", ack=True)
            reject("wrong_digest", approval="0" * 64, ack=True)
            reject(
                "different_destination",
                dest=root / "different-output.json",
                approval=dry["plan_sha256"],
                ack=True,
            )
            changed = deepcopy(payload)
            changed["consumer"] = "different-consumer"
            changed_file = root / "changed.json"
            write(changed_file, changed)
            reject(
                "changed_request_digest",
                req=changed_file,
                approval=dry["plan_sha256"],
                ack=True,
            )
            modified_target = root / "reordered-target.json"
            target_body = json.loads(target.read_bytes())
            modified_target.write_text(json.dumps(target_body, indent=2))
            modified_target.chmod(0o600)
            reject(
                "changed_target_digest",
                target_file=modified_target,
                approval=dry["plan_sha256"],
                ack=True,
            )
            expired = deepcopy(plan_body)
            expired["created"] = int(time.time()) - 301
            expired["expires"] = expired["created"] + 300
            expired_file = root / "expired.json"
            write(expired_file, expired)
            reject(
                "expired_approval",
                pl=expired_file,
                approval=sha(canonical(expired)),
                ack=True,
            )
            assert not out.exists()

            for label, item in [
                ("mixed_ungranted", private),
                ("mixed_withheld", withheld),
                ("mixed_stale", stale),
                ("mixed_unlicensed", no_license),
                ("legacy_loopback_not_rewritten", legacy),
                ("https_missing_page_anchor_not_rewritten", no_anchor),
            ]:
                changed = deepcopy(payload)
                changed["items"].append(descriptor(item))
                bad_request(label, changed)
            for label, field, value in [
                ("wrong_edition", "edition", "f" * 64),
                ("wrong_hash", "text_sha256", "f" * 64),
                ("wrong_source", "source", "different-source"),
                ("wrong_locator", "locator", "different locator"),
                ("wrong_page", "pdf_page", 99999),
                ("unknown_id", "id", "ev1_" + "f" * 64),
            ]:
                changed = deepcopy(payload)
                changed["items"][0][field] = value
                bad_request(label, changed)
            changed = deepcopy(payload)
            changed["recipient"] = "two"
            bad_request("wrong_recipient", changed)
            changed = deepcopy(payload)
            changed["recipient"] = ["one", "two"]
            bad_request("multiple_recipients", changed)
            changed = deepcopy(payload)
            changed["items"] = [descriptor(eligible[-1])] * 33
            bad_request("over_32_items", changed)
            changed = deepcopy(payload)
            changed["consumer"] = "x" * 66000
            bad_request("oversize_request", changed)
            changed = deepcopy(payload)
            changed["items"].append(descriptor(eligible[0]))
            bad_request("duplicate_id", changed)

            # A plan is a private, new path (no symlink or existing file); no partial output.
            existing = root / "existing.json"
            existing.write_bytes(b"fixture-preserve")
            existing.chmod(0o600)
            symlink = root / "link.json"
            symlink.symlink_to(existing)
            for name, pl, dest in [
                ("existing_plan", existing, root / "new-a.json"),
                ("existing_output", root / "new-plan-a.json", existing),
                ("symlink_plan", symlink, root / "new-b.json"),
                ("symlink_output", root / "new-plan-b.json", symlink),
                ("same_plan_and_output", root / "same.json", root / "same.json"),
            ]:
                cli("dry-run", pl=pl, dest=dest, ok=False)
                assert (
                    existing.read_bytes() == b"fixture-preserve"
                    and symlink.is_symlink()
                )
                result["checks"][name] = True
            not_private = root / "public"
            not_private.mkdir(mode=0o755)
            cli(
                "dry-run",
                pl=root / "bad-dir-plan.json",
                dest=not_private / "bad.json",
                ok=False,
            )
            result["checks"]["nonprivate_destination"] = True
            cli(
                "dry-run",
                pl=root / "credential-plan.json",
                dest=root / "credential-out.json",
                ok=False,
                env_extra={
                    "MCP_OPERATOR_PASSWORD": "synthetic-prohibited-operator-secret"
                },
            )
            result["checks"]["operator_password_presence_refused"] = True
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"REVOKE SELECT ON mcp_operator_state FROM {reader}"
                )
            cli(
                "dry-run",
                pl=root / "no-state-plan.json",
                dest=root / "no-state-out.json",
                ok=False,
            )
            with owner.begin() as conn:
                conn.exec_driver_sql(f"GRANT SELECT ON mcp_operator_state TO {reader}")
                conn.exec_driver_sql(f"GRANT UPDATE ON mcp_operator_state TO {reader}")
            cli(
                "dry-run",
                pl=root / "write-state-plan.json",
                dest=root / "write-state-out.json",
                ok=False,
            )
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"REVOKE UPDATE ON mcp_operator_state FROM {reader}"
                )
            result["checks"]["state_select_required_and_write_privilege_refused"] = True
            with owner.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
                cli(
                    "dry-run",
                    pl=root / "locked-plan.json",
                    dest=root / "locked-out.json",
                    ok=False,
                )
            result["checks"]["operator_exclusive_lock_blocks_reader"] = True

            # A content mutation without generation change still invalidates exact item decode.
            chunk = chunk_by_id[eligible[0].id]
            with owner.begin() as conn:
                original = conn.scalar(
                    select(chunks.c.chunk_text).where(chunks.c.chunk_id == chunk)
                )
                replacement = ("x" if original[0] != "x" else "y") + original[1:]
                conn.execute(
                    update(chunks)
                    .where(chunks.c.chunk_id == chunk)
                    .values(chunk_text=replacement)
                )
            try:
                reject(
                    "content_changed_without_generation",
                    approval=dry["plan_sha256"],
                    ack=True,
                )
            finally:
                with owner.begin() as conn:
                    conn.execute(
                        update(chunks)
                        .where(chunks.c.chunk_id == chunk)
                        .values(chunk_text=original)
                    )
            # Initial checked plan can still export until TTL if no changes remain.
            approved = cli("export", approval=dry["plan_sha256"], ack=True)
            assert approved["snapshot_written"] and out.stat().st_mode & 0o777 == 0o600
            assert (
                sha(out.read_bytes())
                == dry["output_sha256"]
                == approved["output_sha256"]
            )
            copy = out.read_bytes()
            assert b"UNAPPROVED_NEIGHBOR_" not in copy
            result["checks"]["exact_export_owner_private_no_hidden_neighbor"] = True
            reject(
                "cannot_overwrite_existing_export",
                approval=dry["plan_sha256"],
                ack=True,
            )
            assert out.read_bytes() == copy
            calls, receipts = asyncio.run(sdk_pack(out, eligible, "one"))
            result["sdk_calls"] += calls
            assert len(receipts) == 3
            calls, _ = asyncio.run(sdk_pack(out, eligible, "two", wrong=True))
            result["sdk_calls"] += calls
            result["checks"]["official_stdio_exact_citations_hash_scope"] = True
            # Plan prepared while valid, then an exclusive H1 mutation increments generation.
            stale_plan = root / "generation-plan.json"
            stale_out = root / "generation-pack.json"
            old = cli("dry-run", pl=stale_plan, dest=stale_out)
            with owner.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
                conn.execute(
                    update(state).where(state.c.singleton == 1).values(generation=1)
                )
            reject(
                "generation_changed_even_same_content",
                pl=stale_plan,
                dest=stale_out,
                approval=old["plan_sha256"],
                ack=True,
            )
            assert not stale_out.exists()
            # Dry-run fresh, then withdraw one grant under same mutation lock.
            revoked_plan = root / "revoked-plan.json"
            revoked_out = root / "revoked-pack.json"
            revoke = cli("dry-run", pl=revoked_plan, dest=revoked_out)
            with owner.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
                conn.execute(
                    delete(grants).where(
                        grants.c.principal == "one", grants.c.item_id == eligible[0].id
                    )
                )
                conn.execute(
                    update(state).where(state.c.singleton == 1).values(generation=2)
                )
            reject(
                "grant_revoked_between_review_export",
                pl=revoked_plan,
                dest=revoked_out,
                approval=revoke["plan_sha256"],
                ack=True,
            )
            assert not revoked_out.exists()
            bad_request("new_dry_run_after_revocation", payload)
            calls, after = asyncio.run(sdk_pack(out, eligible, "one"))
            result["sdk_calls"] += calls
            assert after == receipts
            result["checks"]["previous_local_copy_not_remotely_recalled"] = True
            result["exported_item_receipts"] = receipts
            result["output_sha256"] = sha(copy)
            result["exported_items"] = len(eligible)
            result["approved_cc_by_items"] = len(real)
            result["synthetic_items"] = 1
            result["db_generation_at_end"] = 2
            assert all(result["checks"].values())
        finally:
            client_engine.dispose()
            owner.dispose()
            bootstrap.dispose()
    result["private_pack_and_db_destroyed"] = True
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--licensed-folder", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    a = p.parse_args()
    result = run(a)
    a.receipt.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "checks": len(result["checks"]),
                "cli_calls": result["cli_calls"],
                "sdk_calls": result["sdk_calls"],
            }
        )
    )


if __name__ == "__main__":
    main()
