"""Reproducible private-cluster CLI/SDK smoke (no external DB or model)."""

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
import uuid
from pathlib import Path

from app.evidence.excerpt_embeddings import (
    EncoderProfile,
    index_approved_excerpt,
    provision_excerpt_store,
    vectors,
)
from app.evidence.operator_input import canonical, parse_request, sha
from app.evidence.operator_licensed import METADATA_SHA, LicensedLoader
from app.evidence.operator_runtime import (
    events,
    operator_metadata,
    plan_digest,
    state,
    tombs,
)
from app.evidence.service import EvidenceService
from app.evidence.sql_repository import (
    SQLRepository,
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from app.models import Base
from mcp import Client
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "operator_private_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def write(path, value):
    path.write_bytes(canonical(value) + b"\n")
    path.chmod(0o600)


def run(args):
    results = {
        "checks": [],
        "sdk_tool_calls": 0,
        "generation_calls": 0,
        "data": "synthetic",
        "cli_calls": 0,
    }
    with (
        tempfile.TemporaryDirectory(
            prefix="operator-runs-", dir=args.scratch
        ) as directory,
        fixture.private_cluster(args.pg_bin, args.scratch) as admin,
    ):
        root = Path(directory)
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

        def engine(username, password):
            return create_engine(
                URL.create(
                    "postgresql+psycopg",
                    username=username,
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
        operator_metadata.create_all(owner)
        policy = sha(canonical(["operator-policy-v1", ["one", "two"]]))
        with owner.begin() as conn:
            conn.execute(
                state.insert().values(
                    singleton=1, deployment=deployment, policy_sha=policy, generation=0
                )
            )
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}"
            )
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
                "allowed_principals": ["one", "two"],
            },
        )

        def cli(
            mode,
            manifest,
            plan,
            approved=None,
            success=True,
            target_override=None,
            licensed=False,
            pdf_override=None,
        ):
            results["cli_calls"] += 1
            command = [
                sys.executable,
                "-m",
                "app.evidence.operator_cli",
                mode,
                "--target",
                str(target_override or target),
                "--manifest",
                str(manifest),
                "--plan",
                str(plan),
            ]
            if approved is not None:
                command += ["--plan-sha", approved]
            if licensed:
                command += [
                    "--license-metadata",
                    str(args.license_metadata),
                    "--pdf-dir",
                    str(pdf_override or args.pdf_dir),
                ]
            env = {
                **os.environ,
                "MCP_OPERATOR_PASSWORD": op_pw,
                "PYTHONPATH": str(ROOT / "backend"),
            }
            proc = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                capture_output=True,
                check=False,
                text=True,
                timeout=90,
            )
            if (proc.returncode == 0) != success:
                raise AssertionError((mode, proc.returncode, proc.stdout, proc.stderr))
            return json.loads(proc.stdout if success else proc.stderr)

        def row(version, location, body, callers):
            return {
                "kind": "synthetic",
                "source": "synthetic-demo",
                "version": version,
                "location": location,
                "text": body,
                "text_sha256": sha(body.encode()),
                "principals": callers,
                "rights": "operator-authored-synthetic-CC0-explicit-transfer",
            }

        def manifest(name, generation, add=(), revoke=(), retire=(), replace=()):
            value = {
                "format": 1,
                "operation": str(uuid.uuid4()),
                "expected_generation": generation,
                "policy_sha": policy,
                "add": list(add),
                "revoke": list(revoke),
                "retire": list(retire),
                "replace": list(replace),
            }
            m, p = root / (name + ".json"), root / (name + ".plan.json")
            write(m, value)
            return m, p, value

        def plan(m, p):
            return cli("dry-run", m, p)["plan_sha"]

        def install(m, p):
            return cli("apply", m, p, plan(m, p))

        def counts():
            with owner.connect() as conn:
                return [
                    len(conn.execute(select(t)).all())
                    for t in (papers, chunks, exports, grants, vectors, events, tombs)
                ] + [conn.scalar(select(state.c.generation))]

        def check(name, condition):
            assert condition, name
            results["checks"].append(name)

        async def fetch_one(actor, id_value, allowed):
            with fixture.wire(
                EvidenceService(SQLRepository(client_engine)), actor
            ) as url:
                async with Client(url) as client:
                    tools = await client.list_tools()
                    check(
                        "sdk_tools_read_only_" + actor,
                        {t.name for t in tools.tools} == {"search", "fetch"},
                    )
                    result = await client.call_tool("fetch", {"id": id_value})
                    results["sdk_tool_calls"] += 1
                    check(
                        "sdk_fetch_" + actor,
                        not result.is_error if allowed else result.is_error,
                    )

        try:
            # Markers/roles are provisioned by harness only. CLI cannot create any.
            check("empty", counts() == [0, 0, 0, 0, 0, 0, 0, 0])
            first = manifest(
                "first",
                0,
                [
                    row(
                        "v1",
                        "intro",
                        "A local fictional role assignment system.",
                        ["one", "two"],
                    )
                ],
            )
            m, p, d = first
            item = parse_request(d, {"one", "two"}).edits[0].evidence
            plan_sha = plan(m, p)
            check("dry_run_zero_write", counts() == [0, 0, 0, 0, 0, 0, 0, 0])
            bad = root / "bad-target.json"
            invalid = json.loads(target.read_text())
            invalid["deployment"] = str(uuid.uuid4())
            write(bad, invalid)
            cli("dry-run", m, root / "bad-plan", success=False, target_override=bad)
            cli("apply", m, p, "0" * 64, success=False)
            expired = root / "expired-plan.json"
            old_plan = json.loads(p.read_text())
            old_plan["created"] = 1
            old_plan["expires"] = 2
            write(expired, old_plan)
            cli("apply", m, expired, plan_digest(old_plan), success=False)
            check("expired_plan_rejected", counts() == [0, 0, 0, 0, 0, 0, 0, 0])
            check("bad_target_plan_rejected", counts() == [0, 0, 0, 0, 0, 0, 0, 0])
            # Preflight denial checks target exact column privileges independently of
            # whole-table ACL, TEMP, and unexpected application schemas.
            for privilege, activate, deactivate in (
                (
                    "column_update",
                    f"GRANT UPDATE(title) ON papers TO {reader}",
                    f"REVOKE UPDATE(title) ON papers FROM {reader}",
                ),
                (
                    "temp",
                    f"GRANT TEMP ON DATABASE {database} TO {reader}",
                    f"REVOKE TEMP ON DATABASE {database} FROM {reader}",
                ),
                (
                    "create_schema",
                    f"CREATE SCHEMA fixture_extra AUTHORIZATION {reader}",
                    "DROP SCHEMA fixture_extra",
                ),
            ):
                with bootstrap.begin() as conn:
                    conn.exec_driver_sql(activate)
                cli("dry-run", m, root / (privilege + ".plan"), success=False)
                with bootstrap.begin() as conn:
                    conn.exec_driver_sql(deactivate)
                check(
                    "unsafe_reader_" + privilege, counts() == [0, 0, 0, 0, 0, 0, 0, 0]
                )
            second = manifest(
                "second", 0, [row("v1", "another", "Another fictional piece.", ["one"])]
            )
            second_sha = plan(*second[:2])
            check(
                "initial_commit",
                cli("apply", m, p, plan_sha)["generation"] == 1
                and counts() == [1, 1, 1, 2, 0, 1, 0, 1],
            )
            check(
                "exact_replay_noop",
                cli("apply", m, p, plan_sha)["status"] == "historical_noop"
                and counts() == [1, 1, 1, 2, 0, 1, 0, 1],
            )
            cli("apply", *second[:2], second_sha, success=False)
            check("stale_concurrent_plan_denied", counts() == [1, 1, 1, 2, 0, 1, 0, 1])
            badm = manifest(
                "unknown-rights",
                1,
                [dict(row("v1", "unclear", "Opaque.", ["one"]), rights="unknown")],
            )
            cli("dry-run", *badm[:2], success=False)
            badm = manifest(
                "unknown-user", 1, [row("v1", "unclear", "Opaque.", ["nobody"])]
            )
            cli("dry-run", *badm[:2], success=False)
            check("unknown_rights_principal_deny", counts() == [1, 1, 1, 2, 0, 1, 0, 1])
            profile = EncoderProfile("synthetic-map", "r1", 2)
            for caller in ("one", "two"):
                assert index_approved_excerpt(
                    owner, caller, item.id, profile, lambda t: [1.0, 0.0]
                )
            check("preexisting_vectors", counts()[4] == 2)
            rev = manifest(
                "revoke", 1, revoke=[{"principal": "one", "item_id": item.id}]
            )
            install(*rev[:2])
            check(
                "revoke_and_purge",
                counts() == [1, 1, 1, 1, 1, 2, 1, 2]
                and not SQLRepository(client_engine).visible("one", item_id=item.id)
                and bool(SQLRepository(client_engine).visible("two", item_id=item.id)),
            )
            check(
                "old_replay_cannot_regrant",
                cli("apply", m, p, plan_sha)["status"] == "historical_noop"
                and counts() == [1, 1, 1, 1, 1, 2, 1, 2],
            )
            regrant = manifest(
                "regrant",
                2,
                [
                    row(
                        "v1",
                        "intro",
                        "A local fictional role assignment system.",
                        ["one"],
                    )
                ],
            )
            cli("dry-run", *regrant[:2], success=False)
            conflict = manifest(
                "same-locator-new-text",
                2,
                [row("v1", "intro", "Conflicting excerpt.", ["two"])],
            )
            cli("dry-run", *conflict[:2], success=False)
            check(
                "same_edition_location_conflict", counts() == [1, 1, 1, 1, 1, 2, 1, 2]
            )
            # Separate injected database constraint causes error on second addition;
            # no test-only fault argument added to operator CLI.
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE paper_chunks ADD CONSTRAINT fixture_failure CHECK (length(chunk_text)<70)"
                )
            fail = manifest(
                "rollback",
                2,
                [
                    row("v1", "valid", "Short addition.", ["two"]),
                    row(
                        "v1",
                        "long",
                        "Fictional long passage exceeds the fixture test constraint intentionally during the second insertion.",
                        ["two"],
                    ),
                ],
            )
            failure_sha = plan(*fail[:2])
            cli("apply", *fail[:2], failure_sha, success=False)
            check(
                "second_mutation_rolls_back_first_and_audit",
                counts() == [1, 1, 1, 1, 1, 2, 1, 2],
            )
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE paper_chunks DROP CONSTRAINT fixture_failure"
                )
            incremental = manifest(
                "incremental", 2, [row("v1", "fresh", "Fresh prose.", ["two"])]
            )
            incr_sha = plan(*incremental[:2])
            # Same generation, direct metadata mutation matters.
            with owner.begin() as conn:
                conn.execute(papers.update().values(rights_status="tampered"))
            cli("apply", *incremental[:2], incr_sha, success=False)
            with owner.begin() as conn:
                conn.execute(
                    papers.update().values(rights_status="approved_excerpt_only")
                )
            check("snapshot_mutation_denied", counts() == [1, 1, 1, 1, 1, 2, 1, 2])
            incremental = manifest(
                "incremental-fresh", 2, [row("v1", "fresh", "Fresh prose.", ["two"])]
            )
            install(*incremental[:2])
            check("incremental_keeps_old_vector", counts() == [1, 2, 2, 2, 1, 3, 1, 3])
            replace = manifest(
                "replace",
                3,
                [row("v2", "new", "New fictional edition.", ["one"])],
                replace=[{"source": item.source, "old_edition": item.edition}],
            )
            install(*replace[:2])
            check(
                "version_atomic_replacement",
                counts() == [1, 1, 1, 1, 0, 4, 6, 4]
                and not SQLRepository(client_engine).visible("two", item_id=item.id),
            )
            old = manifest(
                "old-version",
                4,
                [row("v1", "unseen", "Old edition never indexed.", ["two"])],
            )
            cli("dry-run", *old[:2], success=False)
            check(
                "permanent_old_edition_tombstone", counts() == [1, 1, 1, 1, 0, 4, 6, 4]
            )
            new = parse_request(replace[2], {"one", "two"}).edits[0].evidence
            asyncio.run(fetch_one("one", new.id, True))
            asyncio.run(fetch_one("two", new.id, False))
            asyncio.run(fetch_one("one", item.id, False))
            with client_engine.connect() as conn:
                try:
                    conn.exec_driver_sql("DELETE FROM mcp_evidence_grants")
                except DBAPIError:
                    results["checks"].append("reader_cannot_write")
                else:
                    raise AssertionError("Reader writes")
            if args.pdf_dir:
                # Two independently verified real publisher editions. No source
                # prose is placed in the manifest or the emitted test receipt.
                loader = LicensedLoader(args.license_metadata, args.pdf_dir)
                by_paper = {
                    k: [r for r in loader.rows.values() if r["paper"] == k]
                    for k in ("agra", "training")
                }

                def licensed_row(meta, allowed):
                    return {
                        "kind": "licensed",
                        "frozen_id": meta["id"],
                        "edition": meta["edition"],
                        "excerpt_sha": meta["sha256"],
                        "metadata_sha": METADATA_SHA,
                        "principals": allowed,
                        "rights": "reviewed-CC-BY-4.0-exact-excerpt-explicit-transfer",
                    }

                initial = [
                    licensed_row(by_paper["agra"][0], ["one"]),
                    licensed_row(by_paper["training"][0], ["two"]),
                ]
                lp = manifest("licensed", 4, initial)
                bad_edition = manifest(
                    "bad-edition", 4, [dict(initial[0], edition="f" * 64)]
                )
                cli("dry-run", *bad_edition[:2], success=False, licensed=True)
                bad_span = manifest(
                    "bad-span", 4, [dict(initial[0], excerpt_sha="f" * 64)]
                )
                cli("dry-run", *bad_span[:2], success=False, licensed=True)
                wrong_dir = root / "wrong-pdf"
                wrong_dir.mkdir()
                (wrong_dir / "agra.pdf").write_bytes(
                    b"not the approved publisher edition"
                )
                cli(
                    "dry-run",
                    *lp[:2],
                    success=False,
                    licensed=True,
                    pdf_override=wrong_dir,
                )
                check(
                    "licensed_reject_wrong_edition_hash_and_span",
                    counts() == [1, 1, 1, 1, 0, 4, 6, 4],
                )
                lsha = cli("dry-run", *lp[:2], licensed=True)["plan_sha"]
                check(
                    "licensed_dry_run_zero_write", counts() == [1, 1, 1, 1, 0, 4, 6, 4]
                )
                cli("apply", *lp[:2], lsha, licensed=True)
                approved = parse_request(lp[2], {"one", "two"}, loader).edits
                check(
                    "licensed_exact_two_edition_import",
                    counts() == [3, 3, 3, 3, 0, 5, 6, 5],
                )

                # Multi-principal exact scoped query and direct fetch use real SDK TCP.
                async def licensed_wire(actor, own, foreign):
                    with fixture.wire(
                        EvidenceService(SQLRepository(client_engine)), actor
                    ) as url:
                        async with Client(url) as client:
                            found = await client.call_tool(
                                "search", {"query": "doi:" + own.evidence.doi}
                            )
                            got = await client.call_tool(
                                "fetch", {"id": own.evidence.id}
                            )
                            denied = await client.call_tool(
                                "fetch", {"id": foreign.evidence.id}
                            )
                            unknown = await client.call_tool(
                                "fetch", {"id": "ev1_" + "f" * 64}
                            )
                            results["sdk_tool_calls"] += 4
                            check(
                                "licensed_exact_search_" + actor,
                                not found.is_error
                                and found.structured_content
                                == {"results": [own.evidence.listing()]},
                            )
                            check(
                                "licensed_fetch_roundtrip_" + actor,
                                not got.is_error
                                and got.structured_content == own.evidence.document(),
                            )
                            check(
                                "licensed_cross_matches_unknown_" + actor,
                                denied.is_error
                                and unknown.is_error
                                and denied.content == unknown.content,
                            )

                asyncio.run(licensed_wire("one", approved[0], approved[1]))
                asyncio.run(licensed_wire("two", approved[1], approved[0]))
                added = manifest(
                    "licensed-incremental",
                    5,
                    [licensed_row(by_paper["agra"][1], ["one", "two"])],
                )
                added_sha = cli("dry-run", *added[:2], licensed=True)["plan_sha"]
                cli("apply", *added[:2], added_sha, licensed=True)
                fresh = parse_request(added[2], {"one", "two"}, loader).edits[0]
                check(
                    "licensed_incremental_exact_ids",
                    counts() == [3, 4, 4, 5, 0, 6, 6, 6]
                    and SQLRepository(client_engine).visible(
                        "one", item_id=approved[0].evidence.id
                    )
                    == (approved[0].evidence,)
                    and SQLRepository(client_engine).visible(
                        "two", item_id=fresh.evidence.id
                    )
                    == (fresh.evidence,),
                )
                revoke_licensed = manifest(
                    "licensed-revoke",
                    6,
                    revoke=[{"principal": "two", "item_id": fresh.evidence.id}],
                )
                install(*revoke_licensed[:2])
                check("licensed_revocation", counts() == [3, 4, 4, 4, 0, 7, 7, 7])
                asyncio.run(fetch_one("one", fresh.evidence.id, True))
                asyncio.run(fetch_one("two", fresh.evidence.id, False))
                check(
                    "licensed_old_replay_noop",
                    cli("apply", *added[:2], added_sha, licensed=True)["status"]
                    == "historical_noop"
                    and not SQLRepository(client_engine).visible(
                        "two", item_id=fresh.evidence.id
                    ),
                )
                # Check entire text-bearing storage matches precisely the approved
                # synthetic replacement and 3 selected licensed excerpts.
                with owner.connect() as conn:
                    saved = set(conn.execute(select(chunks.c.chunk_text)).scalars())
                    check(
                        "only_approved_excerpt_text_persisted",
                        saved
                        == {
                            new.text,
                            approved[0].evidence.text,
                            approved[1].evidence.text,
                            fresh.evidence.text,
                        },
                    )
                results["data"] = "synthetic_and_3_ccby_exact_excerpts"
                results["licensed_versions"] = sorted(
                    {x.document_hash for x in approved}
                )
                results["licensed_excerpt_ids"] = sorted(
                    [x.evidence.id for x in (*approved, fresh)]
                )
            generation = counts()[-1]
            partial = manifest(
                "partial-retire-add",
                generation,
                [row("v2", "retired-loc", "A separate fictional location.", ["one"])],
            )
            install(*partial[:2])
            partial_id = parse_request(partial[2], {"one", "two"}).edits[0].evidence.id
            retirement = manifest(
                "partial-retirement", generation + 1, retire=[partial_id]
            )
            install(*retirement[:2])
            conflict = manifest(
                "retired-locator-conflict",
                generation + 2,
                [
                    row(
                        "v2",
                        "retired-loc",
                        "Changed text at the old location.",
                        ["one"],
                    )
                ],
            )
            cli("dry-run", *conflict[:2], success=False)
            check(
                "retired_locator_cannot_be_reassigned",
                not SQLRepository(client_engine).visible("one", item_id=partial_id),
            )
            with owner.connect() as conn:
                results["postgres"] = conn.scalar(text("SHOW server_version"))
                results["pgvector"] = conn.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                )
            results["final_counts"] = counts()
        finally:
            for eng in (client_engine, owner, bootstrap):
                eng.dispose()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--license-metadata", type=Path)

    args = parser.parse_args()
    assert bool(args.pdf_dir) == bool(args.license_metadata)
    result = run(args)
    write(args.out, result)
    print(json.dumps(result, indent=2))
