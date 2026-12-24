"""U2 native isolated PostgreSQL operator CLI + official SDK, fixture-only."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from app.evidence import operator_runtime as h
from app.evidence import recipient_operator as ro
from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.operator_input import canonical, sha
from app.evidence.recipient_access import bindings, provision_recipient_store, transfers
from app.evidence.sql_repository import exports, manifest_metadata
from app.models import Base
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "u1_fixture", ROOT / "evaluation/mcp_recipient_access/run.py"
)
u1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u1)


def write(path, data):
    path.write_bytes(canonical(data) + b"\n")
    path.chmod(0o600)
    return sha(path.read_bytes())


def run(args):
    results = {
        "scope": "synthetic recipient operator; one host, two fake readers",
        "checks": [],
        "external_hosts": 0,
        "model_calls": 0,
    }
    with (
        tempfile.TemporaryDirectory(prefix="u2-", dir=args.scratch) as d,
        u1.pg.private_cluster(args.pg_bin, args.scratch) as admin,
        socket.socket() as sock,
    ):
        root = Path(d)
        deployment = str(uuid.uuid4())
        suffix = deployment.replace("-", "")[:12]
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
        database = "mcp_candidate_" + deployment.replace("-", "")
        op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"CREATE ROLE {op} LOGIN PASSWORD '{op_pw}'")
            conn.exec_driver_sql(f"CREATE ROLE {reader} LOGIN PASSWORD '{reader_pw}'")
            conn.exec_driver_sql(f"CREATE DATABASE {database} OWNER {op}")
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
                    database=database,
                ),
                hide_parameters=True,
            )

        bootstrap = engine(admin.url.username, admin.url.password)
        owner = engine(op, op_pw)
        client_engine = engine(reader, reader_pw)
        with bootstrap.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION vector")
            conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {reader}")
            conn.exec_driver_sql(f"REVOKE ALL ON DATABASE {database} FROM PUBLIC")
            conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {database} TO {reader}")
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        provision_recipient_store(owner)
        h.operator_metadata.create_all(owner)
        target = root / "target.json"
        write(
            target,
            {
                "format": 1,
                "deployment": deployment,
                "host": "127.0.0.1",
                "port": admin.url.port,
                "database": database,
                "operator": op,
                "reader": reader,
                "allowed_principals": ["reader-a", "reader-b"],
            },
        )
        target_obj = h.target_from_file(target)
        with owner.begin() as conn:
            conn.execute(
                h.state.insert().values(
                    singleton=1,
                    deployment=deployment,
                    policy_sha=target_obj.policy_sha,
                    generation=0,
                )
            )
            conn.exec_driver_sql(f"GRANT SELECT ON TABLE {u1.TABLES} TO {reader}")
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        items, initial = u1.fixture(owner, origin + "/mcp")
        with owner.begin() as conn:
            base_rows = {
                row["item_id"]: dict(row)
                for row in conn.execute(select(exports)).mappings()
            }
            transfer_rows = {
                row["item_id"]: dict(row)
                for row in conn.execute(
                    select(transfers).where(
                        transfers.c.binding_id == initial["a"]["binding_id"]
                    )
                ).mappings()
            }
            conn.execute(transfers.delete())
            conn.execute(bindings.delete())
        u1.ROLE, u1.CLIENTS = reader, ("client-a",)
        config, issue, _ = u1.prep(root, origin, items, "bm25")
        catalog_path = root / "catalog.json"
        catalog = json.loads(catalog_path.read_text())
        catalog["rows"] = [
            row for row in catalog["rows"] if row["client_id"] == "client-a"
        ]
        write(catalog_path, catalog)
        now = int(time.time())
        binding = {**initial["a"], "starts_at": now - 1, "expires_at": now + 600}
        add_bind = {"kind": "bind", "row": binding}

        def transfer(key):
            eid = items[key].id
            row = {**transfer_rows[eid], "starts_at": now - 1, "expires_at": now + 600}
            return {
                "kind": "transfer",
                "row": row,
                "start_char": base_rows[eid]["start_char"],
                "char_count": base_rows[eid]["char_count"],
            }

        alpha, bob = transfer("alpha"), transfer("bob")
        withdraw_alpha = {**alpha, "kind": "withdraw-transfer"}
        withdraw_binding = {"kind": "withdraw-binding", "row": binding}
        invalid = {
            **bob,
            "row": {**bob["row"], "excerpt_sha256": sha(b"unrelated synthetic body")},
        }
        authority = root / "authority.json"
        auth = {
            "format": 1,
            "deployment": deployment,
            "config_sha": sha(config.read_bytes()),
            "expires": now + 650,
            "authority_reference_sha": sha(b"synthetic operator reviewed reference"),
            "actions": [
                add_bind,
                alpha,
                bob,
                withdraw_alpha,
                withdraw_binding,
                invalid,
            ],
        }
        digest = write(authority, auth)
        ro.provision(owner, deployment, digest)

        def counts():
            with owner.connect() as conn:
                return (
                    conn.scalar(select(ro.state.c.generation)),
                    len(conn.execute(select(bindings)).all()),
                    len(conn.execute(select(transfers)).all()),
                    len(conn.execute(select(ro.audit)).all()),
                )

        def manifest(name, generation, actions, *, authority_digest=digest):
            p = root / (name + ".json")
            write(
                p,
                {
                    "format": 1,
                    "operation": str(uuid.uuid4()),
                    "expected_generation": generation,
                    "authority_sha": authority_digest,
                    "actions": [sha(canonical(a)) for a in actions],
                },
            )
            return p

        def cli(
            mode,
            m,
            p,
            plan_sha=None,
            *,
            ok=True,
            authority_path=authority,
            authority_digest=digest,
            config_path=config,
        ):
            command = [
                sys.executable,
                "-m",
                "app.evidence.recipient_operator_cli",
                mode,
                "--target",
                str(target),
                "--config",
                str(config_path),
                "--authority",
                str(authority_path),
                "--authority-sha",
                authority_digest,
                "--manifest",
                str(m),
                "--plan",
                str(p),
            ]
            if plan_sha:
                command.extend(["--plan-sha", plan_sha])
            proc = subprocess.run(
                command,
                cwd=ROOT,
                check=False,
                env={**os.environ, "MCP_OPERATOR_PASSWORD": op_pw},
                capture_output=True,
                text=True,
                timeout=45,
            )
            assert (proc.returncode == 0) == ok, (mode, proc.stdout, proc.stderr)
            return json.loads(proc.stdout if ok else proc.stderr)

        async def view(sub, expected):
            async with (
                u1.httpx2.AsyncClient(
                    auth=u1.Bearer(origin, issue(sub, "client-a")),
                    trust_env=False,
                    timeout=15,
                ) as http,
                u1.Client(
                    u1.streamable_http_client(origin + "/mcp", http_client=http),
                    read_timeout_seconds=15,
                    cache=None,
                ) as sdk,
            ):
                for key in ("alpha", "bob"):
                    item = items[key]
                    assert await u1.search_ids(sdk, item.doi) == (
                        {item.id} if key in expected else set()
                    )
                    if key in expected:
                        fetched = await sdk.call_tool("fetch", {"id": item.id})
                        assert (
                            not fetched.is_error
                            and fetched.structured_content["text"] == item.text
                        )
                        await u1.receipt(http, origin, item, 200)
                    else:
                        await u1.deny_fetch(sdk, item)
                        await u1.receipt(http, origin, item, 404)
                assert await u1.card_titles(sdk) == {
                    items[key].title for key in expected
                }

        def check(label, callback):
            callback()
            results["checks"].append(label)

        app = u1.candidate(
            config, client_engine.url.render_as_string(hide_password=False)
        )
        with u1.app_server(app, sock):
            check(
                "initial_empty_both_readers",
                lambda: (
                    asyncio.run(view("subject-a", set())),
                    asyncio.run(view("subject-b", set())),
                ),
            )
            m = manifest("grant", 0, [add_bind, alpha, bob])
            p = root / "grant.plan"
            planned = cli("dry-run", m, p)
            approve = planned["plan_sha"]
            assert counts() == (0, 0, 0, 0)
            results["checks"].append("dry_run_read_only")
            cli("apply", m, p, "0" * 64, ok=False)
            cli("apply", m, p, approve, authority_digest="0" * 64, ok=False)
            changed = root / "changed-authority.json"
            altered = {
                **auth,
                "authority_reference_sha": sha(b"changed synthetic review"),
            }
            changed_digest = write(changed, altered)
            cli(
                "apply",
                m,
                p,
                approve,
                authority_path=changed,
                authority_digest=changed_digest,
                ok=False,
            )
            results["checks"].append("wrong_plan_and_wrong_changed_authority_rejected")
            assert all(item.text not in p.read_text() for item in items.values())
            assert issue("subject-a", "client-a") not in p.read_text()
            # Same document digest pinned deliberately by fixture owner still does
            # not justify a binding for the wrong issuer/audience/registered client.
            for field, wrong in (
                ("issuer", "https://another.example.invalid"),
                ("audience", "http://127.0.0.1:1/mcp"),
                ("client_id", "client-unregistered"),
            ):
                wrong_action = {**add_bind, "row": {**binding, field: wrong}}
                wrong_path = root / ("wrong-" + field + ".json")
                wrong_digest = write(wrong_path, {**auth, "actions": [wrong_action]})
                with owner.begin() as conn:
                    conn.execute(ro.state.update().values(authority_sha=wrong_digest))
                cli(
                    "dry-run",
                    manifest(
                        "wrong-" + field,
                        0,
                        [wrong_action],
                        authority_digest=wrong_digest,
                    ),
                    root / ("wrong-" + field + ".plan"),
                    authority_path=wrong_path,
                    authority_digest=wrong_digest,
                    ok=False,
                )
            with owner.begin() as conn:
                conn.execute(ro.state.update().values(authority_sha=digest))
            wrong_config = root / "wrong-config.json"
            config_doc = json.loads(config.read_text())
            write(wrong_config, {**config_doc, "recipient_profile": "not-approved"})
            cli("apply", m, p, approve, config_path=wrong_config, ok=False)
            unapproved = {**alpha, "char_count": alpha["char_count"] + 1}
            cli(
                "dry-run",
                manifest("unapproved", 0, [add_bind, unapproved]),
                root / "unapproved.plan",
                ok=False,
            )
            assert counts() == (0, 0, 0, 0)
            results["checks"].append(
                "pinned_wrong_issuer_audience_client_config_and_unapproved_action_denied"
            )
            results["checks"].append("plan_contains_no_token_or_excerpt_body")
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"GRANT SELECT (generation) ON mcp_recipient_operator_audit TO {reader}"
                )
            cli("dry-run", m, root / "wrong-reader-audit.plan", ok=False)
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"REVOKE SELECT (generation) ON mcp_recipient_operator_audit FROM {reader}"
                )
            assert counts() == (0, 0, 0, 0)
            results["checks"].append("reader_audit_access_misconfiguration_rejected")
            bad = manifest("bad", 0, [add_bind, alpha, invalid])
            cli("dry-run", bad, root / "bad.plan", ok=False)
            assert counts() == (0, 0, 0, 0)
            results["checks"].append(
                "second_invalid_transfer_rejected_without_mutation"
            )
            # Legitimate controlled fixture changes after approval: stale plan.
            with owner.begin() as conn:
                conn.execute(
                    exports.update()
                    .where(exports.c.item_id == items["alpha"].id)
                    .values(external_transfer=False)
                )
            cli("apply", m, p, approve, ok=False)
            with owner.begin() as conn:
                conn.execute(
                    exports.update()
                    .where(exports.c.item_id == items["alpha"].id)
                    .values(external_transfer=True)
                )
            assert counts() == (0, 0, 0, 0)
            results["checks"].append("changed_underlying_grant_state_rejected")
            expired = root / "expired-authority.json"
            expired_digest = write(expired, {**auth, "expires": now - 1})
            with owner.begin() as conn:
                conn.execute(ro.state.update().values(authority_sha=expired_digest))
            cli(
                "dry-run",
                manifest("expired", 0, [add_bind], authority_digest=expired_digest),
                root / "expired.plan",
                authority_path=expired,
                authority_digest=expired_digest,
                ok=False,
            )
            with owner.begin() as conn:
                conn.execute(ro.state.update().values(authority_sha=digest))
            results["checks"].append("expired_authority_rejected_even_when_pinned")
            # Induce an ordinary integrity failure in the second transfer during
            # commit; the trigger is owner installed before plan, not an attack.
            with owner.begin() as conn:
                conn.exec_driver_sql("""CREATE FUNCTION test_reject_second() RETURNS trigger
                    LANGUAGE plpgsql AS $$ BEGIN IF NEW.principal='reader-b' THEN
                    RAISE EXCEPTION 'synthetic acceptance fixture rejection'; END IF;
                    RETURN NEW; END $$""")
                conn.exec_driver_sql("""CREATE TRIGGER test_reject_second BEFORE INSERT ON
                    mcp_recipient_transfers FOR EACH ROW EXECUTE FUNCTION test_reject_second()""")
            fault_plan = root / "fault.plan"
            fault = cli("dry-run", m, fault_plan)
            cli("apply", m, fault_plan, fault["plan_sha"], ok=False)
            assert counts() == (0, 0, 0, 0)
            results["checks"].append("real_second_insert_failure_atomic_rollback")
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    "DROP TRIGGER test_reject_second ON mcp_recipient_transfers"
                )
                conn.exec_driver_sql("DROP FUNCTION test_reject_second()")
            p2 = root / "grant-replanned.plan"
            approve = cli("dry-run", m, p2)["plan_sha"]
            assert cli("apply", m, p2, approve)["generation"] == 1
            assert counts() == (1, 1, 2, 1)
            cli("apply", m, p2, approve, ok=False)
            results["checks"].append("actual_explicit_apply_and_old_plan_rejected")
            check(
                "both_readers_only_independently_approved_excerpt",
                lambda: (
                    asyncio.run(view("subject-a", {"alpha"})),
                    asyncio.run(view("subject-b", {"bob"})),
                ),
            )
            try:
                with client_engine.begin() as conn:
                    conn.execute(transfers.update().values(active=False))
                raise AssertionError("reader unexpectedly wrote")
            except DBAPIError:
                pass
            results["checks"].append("reader_cannot_write")
            m3 = manifest("withdraw-alpha", 1, [withdraw_alpha])
            p3 = root / "withdraw-alpha.plan"
            assert (
                cli("apply", m3, p3, cli("dry-run", m3, p3)["plan_sha"])["generation"]
                == 2
            )
            check(
                "withdrawal_next_real_search_fetch_receipt_directory",
                lambda: (
                    asyncio.run(view("subject-a", set())),
                    asyncio.run(view("subject-b", {"bob"})),
                ),
            )
            m4 = manifest("withdraw-binding", 2, [withdraw_binding])
            p4 = root / "withdraw-binding.plan"
            assert (
                cli("apply", m4, p4, cli("dry-run", m4, p4)["plan_sha"])["generation"]
                == 3
            )
            check(
                "binding_withdrawal_next_real_search_fetch_receipt_directory",
                lambda: (
                    asyncio.run(view("subject-a", set())),
                    asyncio.run(view("subject-b", set())),
                ),
            )
            assert counts() == (3, 1, 2, 3)
            with owner.connect() as conn:
                receipts = conn.execute(select(ro.audit)).mappings().all()
                assert len(receipts) == 3 and {
                    row["generation"] for row in receipts
                } == {1, 2, 3}
            results["checks"].append("atomic_metadata_only_audit")
        for eng in (bootstrap, owner, client_engine):
            eng.dispose()
    results["cluster_stopped"] = True
    args.out.write_text(json.dumps(results, indent=2) + "\n")
    print("U2 synthetic local operator and SDK acceptance passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
