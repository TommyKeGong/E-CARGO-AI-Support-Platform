"""Private real PostgreSQL rotation/rollback and same SDK service continuity."""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.util
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from app.evidence.approval_catalog import (
    CC0,
    CC_BY,
    NORMALIZER,
    SYNTH_NORMALIZER,
    ApprovalCatalog,
)
from app.evidence.approval_input import ReviewedLoader
from app.evidence.excerpt_embeddings import (
    EncoderProfile,
    index_approved_excerpt,
    provision_excerpt_store,
    vectors,
)
from app.evidence.operator_input import canonical, parse_request, sha
from app.evidence.operator_runtime import events, operator_metadata, state, tombs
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

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "operator_private_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py"
)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
E3_META_SHA = "757e7ff5158016ed678fe01f21f51c40359ca534f14d69bb22af11b059dbd6c8"
PDF_SHA = "aa97a57e7f6bd7002dace816e49303ed0a7b436fc73f06f593dc4fe14384625a"


def write(path, value):
    path.write_bytes(canonical(value) + b"\n")
    path.chmod(0o600)
    return sha(path.read_bytes())


def run(args):
    results = {
        "checks": [],
        "cli_calls": 0,
        "sdk_tool_calls": 0,
        "generation_calls": 0,
        "source_sha": PDF_SHA,
        "data": "one verified CC BY edition and one synthetic source",
    }

    def check(name, ok):
        assert ok, name
        results["checks"].append(name)

    metadata = args.metadata.read_bytes()
    assert sha(metadata) == E3_META_SHA
    rows = [json.loads(line) for line in metadata.splitlines()]
    chosen = [r for r in rows if r["paper"] == "privacy"][:3]
    assert len(chosen) == 3 and all(r["edition"] == PDF_SHA for r in chosen)
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    with (
        tempfile.TemporaryDirectory(
            prefix="catalog-rotation-", dir=args.scratch
        ) as directory,
        fixture.private_cluster(args.pg_bin, args.scratch) as admin,
    ):
        root = Path(directory)
        source = root / "sources"
        source.mkdir()
        shutil.copyfile(args.pdf, source / "approved.pdf")
        assert sha((source / "approved.pdf").read_bytes()) == PDF_SHA
        synth1 = "A fictional example of organized work."
        synth2 = "A second authorized fictional excerpt."
        synth = synth1 + " " + synth2 + " This adjacent text is not approved."
        (source / "fixture.txt").write_bytes(synth.encode())
        deployment = str(uuid.uuid4())
        suffix = deployment.replace("-", "")[:12]
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
        database = "mcp_candidate_" + deployment.replace("-", "")
        op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
        people = ["one", "two"]

        def excerpt(meta, recipients):
            return {
                "excerpt_id": meta["id"],
                "page": meta["page"],
                "start": meta["start_char"],
                "end": meta["end_char"],
                "text_sha": meta["sha256"],
                "external_transfer": True,
                "recipients": recipients,
                "scope": "reviewed-authorial-prose",
            }

        published = {
            "approval_id": "paper-review",
            "source_type": "cc-by-pdf",
            "source_identity": "10.3390/math10101675",
            "doi": "10.3390/math10101675",
            "title": chosen[0]["title"],
            "authors": "Linyuan Liu, Haibin Zhu & Shenglei Chen",
            "year": 2022,
            "publisher": chosen[0]["publisher"],
            "citation_base": chosen[0]["publisher"] + "/pdf",
            "license_url": CC_BY,
            "rights_basis": "human-reviewed-CC-BY-4.0-authorial-prose",
            "license_evidence": chosen[0]["publisher"],
            "artifact": "approved.pdf",
            "artifact_sha": PDF_SHA,
            "page_count": 33,
            "normalization": NORMALIZER,
            "external_transfer": True,
            "recipients": people,
            "excerpts": [excerpt(chosen[0], people), excerpt(chosen[1], ["two"])],
        }
        synth_ex = lambda name, start, body: {
            "excerpt_id": name,
            "page": 1,
            "start": start,
            "end": start + len(body),
            "text_sha": sha(body.encode()),
            "external_transfer": True,
            "recipients": ["one"],
            "scope": "reviewed-synthetic-prose",
        }
        synthetic = {
            "approval_id": "fiction-review",
            "source_type": "synthetic-text",
            "source_identity": "synthetic-approval-fixture",
            "doi": None,
            "title": "Synthetic approval fixture",
            "authors": "Operator fixture",
            "year": 2026,
            "publisher": "http://127.0.0.1/synthetic/reviewed-synthetic-approval-fixture",
            "citation_base": "http://127.0.0.1/synthetic/reviewed-synthetic-approval-fixture",
            "license_url": CC0,
            "rights_basis": "operator-authored-synthetic-CC0",
            "license_evidence": "operator-authored-fixture",
            "artifact": "fixture.txt",
            "artifact_sha": sha(synth.encode()),
            "page_count": 1,
            "normalization": SYNTH_NORMALIZER,
            "external_transfer": True,
            "recipients": ["one"],
            "excerpts": [
                synth_ex("fiction-one", 0, synth1),
                synth_ex("fiction-two", len(synth1) + 1, synth2),
            ],
        }
        old = {
            "format": 1,
            "catalog_id": str(uuid.uuid4()),
            "revision": 1,
            "deployment": deployment,
            "reviewed_at": "2026-12-24T00:00:00Z",
            "reviewer": "fixture-reviewer",
            "purpose": "reviewed-excerpt-external-transfer",
            "sources": [published, synthetic],
        }
        new = copy.deepcopy(old)
        new["revision"] = 2
        new["sources"][0]["excerpts"] = [
            excerpt(chosen[0], ["one"]),
            excerpt(chosen[2], people),
        ]
        old_file = root / "old-catalog.json"
        old_sha = write(old_file, old)
        new_file = root / "new-catalog.json"
        new_sha = write(new_file, new)
        old_policy = sha(canonical(["operator-policy-v2", people, old_sha]))
        new_policy = sha(canonical(["operator-policy-v2", people, new_sha]))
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
        with owner.begin() as conn:
            conn.execute(
                state.insert().values(
                    singleton=1,
                    deployment=deployment,
                    policy_sha=old_policy,
                    generation=0,
                )
            )
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}"
            )
        old_target = root / "old-target.json"
        new_target = root / "new-target.json"
        target_doc = {
            "format": 2,
            "deployment": deployment,
            "host": "127.0.0.1",
            "port": admin.url.port,
            "database": database,
            "operator": op,
            "reader": reader,
            "allowed_principals": people,
            "review_catalog_sha": old_sha,
        }
        write(old_target, target_doc)
        write(new_target, dict(target_doc, review_catalog_sha=new_sha))

        def invoke(
            module, mode, m, p, extra, digest=None, success=True, password=op_pw
        ):
            cmd = [
                sys.executable,
                "-m",
                "app.evidence." + module,
                mode,
                "--manifest",
                str(m),
                "--plan",
                str(p),
                *extra,
            ]
            if digest is not None:
                cmd += ["--plan-sha", digest]
            results["cli_calls"] += 1
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                env={
                    **os.environ,
                    "PYTHONPATH": str(ROOT / "backend"),
                    "MCP_OPERATOR_PASSWORD": password,
                },
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if (proc.returncode == 0) != success:
                raise AssertionError(
                    (module, mode, proc.returncode, proc.stdout, proc.stderr)
                )
            return json.loads(proc.stdout if success else proc.stderr)

        def cli(mode, m, p, digest=None, *, success=True, use_new=False):
            target, catalog, catsha = (
                (new_target, new_file, new_sha)
                if use_new
                else (old_target, old_file, old_sha)
            )
            return invoke(
                "operator_cli",
                mode,
                m,
                p,
                [
                    "--target",
                    str(target),
                    "--review-catalog",
                    str(catalog),
                    "--review-catalog-sha",
                    catsha,
                    "--pdf-dir",
                    str(source),
                ],
                digest,
                success,
            )

        def rotation_cli(
            mode,
            m,
            p,
            digest=None,
            *,
            success=True,
            approved=new_sha,
            password=op_pw,
            next_target=new_target,
            next_cat=new_file,
            prior_target=old_target,
            prior_cat=old_file,
        ):
            return invoke(
                "approval_rotation_cli",
                mode,
                m,
                p,
                [
                    "--target",
                    str(prior_target),
                    "--new-target",
                    str(next_target),
                    "--old-catalog",
                    str(prior_cat),
                    "--new-catalog",
                    str(next_cat),
                    "--old-source-dir",
                    str(source),
                    "--new-source-dir",
                    str(source),
                    "--approved-catalog-sha",
                    approved,
                ],
                digest,
                success,
                password,
            )

        def manifest(name, generation, add=(), *, new_profile=False):
            obj = {
                "format": 1,
                "operation": str(uuid.uuid4()),
                "expected_generation": generation,
                "policy_sha": new_policy if new_profile else old_policy,
                "add": list(add),
                "revoke": [],
                "retire": [],
                "replace": [],
            }
            m, p = root / (name + ".json"), root / (name + ".plan.json")
            write(m, obj)
            return m, p, obj

        def edit(s, index, callers, catsha=old_sha):
            ex = s["excerpts"][index]
            return {
                "kind": "reviewed",
                "catalog_sha": catsha,
                "approval_id": s["approval_id"],
                "excerpt_id": ex["excerpt_id"],
                "edition": s["artifact_sha"],
                "excerpt_sha": ex["text_sha"],
                "principals": callers,
            }

        def rotate_manifest(
            name, generation, revoke, retire, *, prior_sha=old_sha, next_sha=new_sha
        ):
            obj = {
                "format": 1,
                "operation": str(uuid.uuid4()),
                "expected_generation": generation,
                "old_catalog_sha": prior_sha,
                "new_catalog_sha": next_sha,
                "revoke": list(revoke),
                "retire": list(retire),
            }
            m, p = root / (name + ".json"), root / (name + ".plan.json")
            write(m, obj)
            return m, p, obj

        def counts():
            with owner.connect() as conn:
                return [
                    len(conn.execute(select(t)).all())
                    for t in (papers, chunks, exports, grants, vectors, events, tombs)
                ] + [conn.scalar(select(state.c.generation))]

        try:
            initial = manifest(
                "initial",
                0,
                [
                    edit(published, 0, people),
                    edit(published, 1, ["two"]),
                    edit(synthetic, 0, ["one"]),
                ],
            )
            digest = cli("dry-run", *initial[:2])["plan_sha"]
            cli("apply", *initial[:2], digest)
            loader = ReviewedLoader(
                ApprovalCatalog(
                    old_file, source, old_sha, deployment, frozenset(people)
                )
            )
            e1, e2, fiction = [
                x.evidence
                for x in parse_request(
                    initial[2], frozenset(people), reviewed_loader=loader
                ).edits
            ]
            profile = EncoderProfile("synthetic-map", "r1", 2)
            for actor, item in (("one", e1), ("two", e1), ("two", e2)):
                assert index_approved_excerpt(
                    owner, actor, item.id, profile, lambda _: [1.0, 0.0]
                )
            check(
                "initial_approved_and_test_vectors",
                counts() == [2, 3, 3, 4, 3, 1, 0, 1],
            )
            pending = manifest("old-pending", 1, [edit(synthetic, 1, ["one"])])
            pending_sha = cli("dry-run", *pending[:2])["plan_sha"]
            next_add = manifest(
                "new-explicit-grant",
                2,
                [edit(new["sources"][0], 1, ["two"], new_sha)],
                new_profile=True,
            )
            next_loader = ReviewedLoader(
                ApprovalCatalog(
                    new_file, source, new_sha, deployment, frozenset(people)
                )
            )
            e3 = (
                parse_request(
                    next_add[2], frozenset(people), reviewed_loader=next_loader
                )
                .edits[0]
                .evidence
            )
            revoked = [{"principal": "two", "item_id": e1.id}]
            retired = [e2.id]
            before_counts = counts()
            incomplete = rotate_manifest("missing-revoke", 1, [], retired)
            rotation_cli("dry-run", *incomplete[:2], success=False)
            incomplete2 = rotate_manifest("missing-retire", 1, revoked, [])
            rotation_cli("dry-run", *incomplete2[:2], success=False)
            extra = rotate_manifest(
                "extra-revoke",
                1,
                revoked + [{"principal": "one", "item_id": e1.id}],
                retired,
            )
            rotation_cli("dry-run", *extra[:2], success=False)
            check(
                "scope_reduction_requires_exact_explicit_withdrawals",
                counts() == before_counts,
            )
            rotate = rotate_manifest("rotate", 1, revoked, retired)
            rotation_cli("dry-run", *rotate[:2], success=False, approved="0" * 64)
            rotation_cli("dry-run", *rotate[:2], success=False, password=reader_pw)
            mismatched = root / "mismatch-target.json"
            write(
                mismatched,
                dict(
                    target_doc, review_catalog_sha=new_sha, allowed_principals=["one"]
                ),
            )
            rotation_cli("dry-run", *rotate[:2], success=False, next_target=mismatched)
            # An independently SHA-checked but older lineage revision is denied.
            stale = copy.deepcopy(new)
            stale["revision"] = 1
            stale_file = root / "stale-catalog.json"
            stale_sha = write(stale_file, stale)
            stale_target = root / "stale-target.json"
            write(stale_target, dict(target_doc, review_catalog_sha=stale_sha))
            stale_m = rotate_manifest(
                "stale-lineage", 1, revoked, retired, next_sha=stale_sha
            )
            rotation_cli(
                "dry-run",
                *stale_m[:2],
                success=False,
                approved=stale_sha,
                next_target=stale_target,
                next_cat=stale_file,
            )
            check(
                "independent_sha_reader_role_target_and_lineage_denied",
                counts() == before_counts,
            )
            # A SQL constraint deliberately blocks the final marker update after
            # withdrawal/vector purge and audit DML. Whole transaction must roll back.
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE mcp_operator_state ADD CONSTRAINT fixture_marker_failure CHECK (policy_sha='{old_policy}')"
                )
            fail = rotate_manifest("fail", 1, revoked, retired)
            fail_sha = rotation_cli("dry-run", *fail[:2])["plan_sha"]
            check("dry_run_zero_writes", counts() == before_counts)

            async def check_sdk(
                client, actor, phase, expected_ids, allowed_items, hidden_items
            ):
                found = await client.call_tool("search", {"query": "doi:" + e1.doi})
                unknown = await client.call_tool("fetch", {"id": "ev1_" + "f" * 64})
                results["sdk_tool_calls"] += 2
                check(
                    "sdk_search_" + actor + "_" + phase,
                    not found.is_error
                    and {r["id"] for r in found.structured_content["results"]}
                    == set(expected_ids),
                )
                for item in allowed_items:
                    got = await client.call_tool("fetch", {"id": item.id})
                    results["sdk_tool_calls"] += 1
                    check(
                        "sdk_allowed_" + actor + "_" + phase,
                        not got.is_error and got.structured_content == item.document(),
                    )
                for item in hidden_items:
                    got = await client.call_tool("fetch", {"id": item.id})
                    results["sdk_tool_calls"] += 1
                    check(
                        "sdk_hidden_" + actor + "_" + phase,
                        got.is_error
                        and unknown.is_error
                        and got.content == unknown.content,
                    )

            async def live_rotation():
                # Keep both actual SDK HTTP services and client sessions running
                # across the failed and successful rotations. No service restart.
                with (
                    fixture.wire(
                        EvidenceService(SQLRepository(client_engine)), "one"
                    ) as url1,
                    fixture.wire(
                        EvidenceService(SQLRepository(client_engine)), "two"
                    ) as url2,
                ):
                    async with Client(url1) as a, Client(url2) as b:
                        check(
                            "only_readonly_mcp_tools",
                            all(
                                [
                                    {t.name for t in (await client.list_tools()).tools}
                                    == {"search", "fetch"}
                                    for client in (a, b)
                                ]
                            ),
                        )
                        await check_sdk(
                            a, "one", "before", [e1.id], [e1, fiction], [e2, e3]
                        )
                        await check_sdk(
                            b, "two", "before", [e1.id, e2.id], [e1, e2], [e3]
                        )
                        rotation_cli("apply", *fail[:2], fail_sha, success=False)
                        check(
                            "late_marker_constraint_full_rollback",
                            counts() == before_counts,
                        )
                        await check_sdk(
                            b,
                            "two",
                            "after_failed_rotation",
                            [e1.id, e2.id],
                            [e1, e2],
                            [e3],
                        )
                        with owner.begin() as conn:
                            conn.exec_driver_sql(
                                "ALTER TABLE mcp_operator_state DROP CONSTRAINT fixture_marker_failure"
                            )
                        rsha = rotation_cli("dry-run", *rotate[:2])["plan_sha"]
                        changed = copy.deepcopy(new)
                        changed["revision"] = 3
                        write(new_file, changed)
                        rotation_cli("apply", *rotate[:2], rsha, success=False)
                        write(new_file, new)
                        check(
                            "catalog_bytes_after_plan_tamper_denied",
                            counts() == before_counts,
                        )
                        # Direct metadata mutation at same generation must also be rejected.
                        with owner.begin() as conn:
                            conn.execute(
                                papers.update().values(rights_status="fixture_changed")
                            )
                        rotation_cli("apply", *rotate[:2], rsha, success=False)
                        with owner.begin() as conn:
                            conn.execute(
                                papers.update().values(
                                    rights_status="approved_excerpt_only"
                                )
                            )
                        check("snapshot_mutation_denied", counts() == before_counts)
                        result = rotation_cli("apply", *rotate[:2], rsha)
                        check(
                            "rotation_atomic_commit",
                            result["generation"] == 2
                            and counts() == [2, 2, 2, 2, 1, 2, 4, 2],
                        )
                        await check_sdk(
                            a, "one", "after_rotation", [e1.id], [e1, fiction], [e2, e3]
                        )
                        await check_sdk(
                            b, "two", "after_rotation", [], [], [e1, e2, e3]
                        )
                        cli("apply", *pending[:2], pending_sha, success=False)
                        rotation_cli("apply", *rotate[:2], rsha, success=False)
                        check(
                            "old_catalog_and_old_plan_no_restore",
                            counts() == [2, 2, 2, 2, 1, 2, 4, 2],
                        )
                        ns = cli("dry-run", *next_add[:2], use_new=True)["plan_sha"]
                        cli("apply", *next_add[:2], ns, use_new=True)
                        check(
                            "expanded_catalog_requires_separate_explicit_grant",
                            counts() == [2, 3, 3, 3, 1, 3, 4, 3],
                        )
                        await check_sdk(
                            a, "one", "after_new_grant", [e1.id], [e1], [e2, e3]
                        )
                        await check_sdk(
                            b, "two", "after_new_grant", [e3.id], [e3], [e1, e2]
                        )
                        # Even the once-approved old digest is not a valid next revision.
                        back = rotate_manifest(
                            "rotate_back",
                            3,
                            [],
                            [],
                            prior_sha=new_sha,
                            next_sha=old_sha,
                        )
                        rotation_cli(
                            "dry-run",
                            *back[:2],
                            success=False,
                            approved=old_sha,
                            prior_target=new_target,
                            prior_cat=new_file,
                            next_target=old_target,
                            next_cat=old_file,
                        )
                        with owner.connect() as conn:
                            marker = conn.execute(select(state)).mappings().one()
                            check(
                                "marker_and_catalog_tombstone",
                                marker["policy_sha"] == new_policy
                                and conn.scalar(
                                    select(tombs.c.key).where(tombs.c.kind == "catalog")
                                )
                                == old_sha,
                            )
                            rows = (
                                conn.execute(
                                    select(events.c.receipt).order_by(
                                        events.c.generation
                                    )
                                )
                                .scalars()
                                .all()
                            )
                            audit = json.loads(rows[1])
                            check(
                                "rotation_audit_metadata_only",
                                audit["transition"]["old_catalog_sha"] == old_sha
                                and audit["transition"]["new_catalog_sha"] == new_sha
                                and not any(
                                    e.text in rows[1] for e in (e1, e2, e3, fiction)
                                ),
                            )
                            persisted = set(
                                conn.execute(select(chunks.c.chunk_text)).scalars()
                            )
                            check(
                                "retired_and_unapproved_text_removed",
                                persisted == {e1.text, e3.text, fiction.text},
                            )

            asyncio.run(live_rotation())
            results["final_counts"] = counts()
            results["approved_paper_excerpt_ids"] = [e1.id, e2.id, e3.id]
            results["same_sdk_sessions_during_rotation"] = True
            with owner.connect() as conn:
                results["postgres"] = conn.scalar(text("SHOW server_version"))
                results["pgvector"] = conn.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                )
        finally:
            for eng in (owner, client_engine, bootstrap):
                eng.dispose()
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("pg-bin", "scratch", "out", "pdf", "metadata"):
        p.add_argument("--" + name, required=True, type=Path)
    args = p.parse_args()
    result = run(args)
    write(args.out, result)
    print(json.dumps(result, indent=2))
