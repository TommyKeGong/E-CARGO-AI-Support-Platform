"""Actual profile-2 CLI + loopback SDK on a fresh disposable private PG."""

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
from app.evidence.excerpt_embeddings import provision_excerpt_store, vectors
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
        "data": "one new confirmed CC BY edition and one synthetic fixture",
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
            prefix="approval-catalog-", dir=args.scratch
        ) as directory,
        fixture.private_cluster(args.pg_bin, args.scratch) as admin,
    ):
        root = Path(directory)
        source = root / "sources"
        source.mkdir()
        shutil.copyfile(args.pdf, source / "approved.pdf")
        assert sha((source / "approved.pdf").read_bytes()) == PDF_SHA
        synth = "A fictional example of organized work. This adjacent text is not approved and must not persist."
        syntext = synth.split(".")[0] + "."
        (source / "fixture.txt").write_bytes(synth.encode())
        deployment = str(uuid.uuid4())
        suffix = deployment.replace("-", "")[:12]
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
        database = "mcp_candidate_" + deployment.replace("-", "")
        op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
        reviewers = ["one", "two"]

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
            "recipients": reviewers,
            "excerpts": [
                excerpt(chosen[0], ["one"]),
                excerpt(chosen[1], ["two"]),
                excerpt(chosen[2], reviewers),
            ],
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
                {
                    "excerpt_id": "fiction-one",
                    "page": 1,
                    "start": 0,
                    "end": len(syntext),
                    "text_sha": sha(syntext.encode()),
                    "external_transfer": True,
                    "recipients": ["one"],
                    "scope": "reviewed-synthetic-prose",
                }
            ],
        }
        review = {
            "format": 1,
            "catalog_id": str(uuid.uuid4()),
            "revision": 1,
            "deployment": deployment,
            "reviewed_at": "2026-12-24T00:00:00Z",
            "reviewer": "fixture-reviewer",
            "purpose": "reviewed-excerpt-external-transfer",
            "sources": [published, synthetic],
        }
        cat = root / "catalog.json"
        cat_sha = write(cat, review)
        policy = sha(canonical(["operator-policy-v2", reviewers, cat_sha]))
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
                    singleton=1, deployment=deployment, policy_sha=policy, generation=0
                )
            )
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}"
            )
        target = root / "target.json"
        target_doc = {
            "format": 2,
            "deployment": deployment,
            "host": "127.0.0.1",
            "port": admin.url.port,
            "database": database,
            "operator": op,
            "reader": reader,
            "allowed_principals": reviewers,
            "review_catalog_sha": cat_sha,
        }
        write(target, target_doc)

        def cli(
            mode,
            m,
            p,
            approved=None,
            success=True,
            *,
            catalog=cat,
            catalog_sha=cat_sha,
            target_path=target,
            credential=op_pw,
            profile=True,
            pdf_dir=source,
        ):
            cmd = [
                sys.executable,
                "-m",
                "app.evidence.operator_cli",
                mode,
                "--target",
                str(target_path),
                "--manifest",
                str(m),
                "--plan",
                str(p),
            ]
            if profile:
                cmd += [
                    "--review-catalog",
                    str(catalog),
                    "--review-catalog-sha",
                    catalog_sha,
                    "--pdf-dir",
                    str(pdf_dir),
                ]
            if approved is not None:
                cmd += ["--plan-sha", approved]
            results["cli_calls"] += 1
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                env={
                    **os.environ,
                    "PYTHONPATH": str(ROOT / "backend"),
                    "MCP_OPERATOR_PASSWORD": credential,
                },
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if (proc.returncode == 0) != success:
                raise AssertionError((mode, proc.returncode, proc.stdout, proc.stderr))
            return json.loads(proc.stdout if success else proc.stderr)

        def manifest(name, generation, add=(), revoke=(), retire=(), replace=()):
            obj = {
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
            write(m, obj)
            return m, p, obj

        def edit(s, index, callers):
            ex = s["excerpts"][index]
            return {
                "kind": "reviewed",
                "catalog_sha": cat_sha,
                "approval_id": s["approval_id"],
                "excerpt_id": ex["excerpt_id"],
                "edition": s["artifact_sha"],
                "excerpt_sha": ex["text_sha"],
                "principals": callers,
            }

        def counts():
            with owner.connect() as conn:
                return [
                    len(conn.execute(select(t)).all())
                    for t in (papers, chunks, exports, grants, vectors, events, tombs)
                ] + [conn.scalar(select(state.c.generation))]

        def dry(m, p):
            return cli("dry-run", m, p)["plan_sha"]

        def apply(m, p, digest):
            return cli("apply", m, p, digest)

        def install(m, p):
            return apply(m, p, dry(m, p))

        try:
            init = manifest(
                "init",
                0,
                [
                    edit(published, 0, ["one"]),
                    edit(published, 1, ["two"]),
                    edit(synthetic, 0, ["one"]),
                ],
            )
            m, p, d = init
            baseline = counts()
            # A caller can choose arbitrary content and calculate its SHA, but it
            # cannot change the independently preprovisioned marker policy.
            fake = copy.deepcopy(review)
            fake["sources"][0]["excerpts"][0]["recipients"] = reviewers
            forged = root / "forged.json"
            forged_sha = write(forged, fake)
            bad_target = root / "forged-target.json"
            write(bad_target, dict(target_doc, review_catalog_sha=forged_sha))
            cli(
                "dry-run",
                m,
                root / "faked.plan",
                success=False,
                catalog=forged,
                catalog_sha=forged_sha,
                target_path=bad_target,
            )
            cli("dry-run", m, root / "caller.plan", success=False, credential=reader_pw)
            cli(
                "dry-run", m, root / "wrong-catalog.plan", success=False, catalog=forged
            )
            cli(
                "dry-run",
                m,
                root / "missing-catalog.plan",
                success=False,
                profile=False,
            )
            downgrade = root / "downgrade.json"
            downgrade_doc = dict(target_doc, format=1)
            downgrade_doc.pop("review_catalog_sha")
            write(downgrade, downgrade_doc)
            cli(
                "dry-run",
                m,
                root / "downgraded.plan",
                success=False,
                target_path=downgrade,
                profile=False,
            )
            check(
                "self_approval_wrong_catalog_and_profile_downgrade_denied",
                counts() == baseline,
            )
            for key, mutated in (
                (
                    "unreviewed-span",
                    dict(edit(published, 0, ["one"]), excerpt_id="unknown"),
                ),
                ("wrong-version", dict(edit(published, 0, ["one"]), edition="f" * 64)),
                (
                    "wrong-digest",
                    dict(edit(published, 0, ["one"]), excerpt_sha="f" * 64),
                ),
                ("unauthorized-recipient", edit(published, 0, ["two"])),
                ("source-scope-deny", edit(synthetic, 0, ["two"])),
                ("inline-bypass", {"kind": "synthetic", "text": "no"}),
            ):
                neg = manifest(key, 0, [mutated])
                cli("dry-run", *neg[:2], success=False)
            check(
                "exact_span_recipient_rights_and_inline_bypass_denied",
                counts() == baseline,
            )
            # Catalog validation rejects structurally bad proposals as such; this
            # direct offline validation is separate from locked-marker CLI denial.
            for key, change in (
                ("unknown-license", {"license_url": "https://example.invalid/unknown"}),
                ("wrong-rights", {"rights_basis": "unreviewed"}),
                ("source-transfer-false", {"external_transfer": False}),
                (
                    "legacy-alias",
                    {
                        "doi": "10.3390/app162010298",
                        "source_identity": "10.3390/app162010298",
                    },
                ),
                ("path-escape", {"artifact": "../approved.pdf"}),
                ("source-unknown-principal", {"recipients": ["nobody"]}),
            ):
                bad = copy.deepcopy(review)
                bad["sources"][0].update(change)
                bp = root / (key + ".json")
                bsha = write(bp, bad)
                try:
                    ApprovalCatalog(bp, source, bsha, deployment, frozenset(reviewers))
                except ValueError:
                    check("catalog_validator_" + key, True)
                else:
                    raise AssertionError(key)
            bogus = source / "approved.pdf"
            bogus.rename(source / "approved-backup.pdf")
            bogus.write_bytes(b"wrong artifact")
            cli("dry-run", m, root / "wrong-pdf.plan", success=False)
            bogus.unlink()
            (source / "approved-backup.pdf").rename(bogus)
            check("actual_pdf_hash_checked", counts() == baseline)
            digest = dry(m, p)
            check("dry_run_zero_writes", counts() == baseline)
            write(cat, fake)
            cli("apply", m, p, digest, success=False)
            write(cat, review)
            original = source / "approved.pdf"
            original.rename(source / "approved-backup.pdf")
            original.write_bytes(b"artifact changed after plan")
            cli("apply", m, p, digest, success=False)
            original.unlink()
            (source / "approved-backup.pdf").rename(original)
            check(
                "catalog_and_artifact_mutation_after_plan_no_writes",
                counts() == baseline,
            )
            pending = manifest("pending", 0, [edit(published, 2, reviewers)])
            pending_sha = dry(*pending[:2])
            saved = copy.deepcopy(d)
            saved["add"][0]["principals"] = ["two"]
            write(m, saved)
            cli("apply", m, p, digest, success=False)
            write(m, d)
            check("manifest_mutation_no_writes", counts() == baseline)
            apply(m, p, digest)
            check("actual_catalog_release", counts() == [2, 3, 3, 3, 0, 1, 0, 1])
            cli("apply", *pending[:2], pending_sha, success=False)
            check("stale_base_denied", counts() == [2, 3, 3, 3, 0, 1, 0, 1])
            loader = ReviewedLoader(
                ApprovalCatalog(cat, source, cat_sha, deployment, frozenset(reviewers))
            )
            selected = parse_request(
                d, frozenset(reviewers), reviewed_loader=loader
            ).edits
            with owner.connect() as conn:
                persisted = set(conn.execute(select(chunks.c.chunk_text)).scalars())
                check(
                    "stored_exact_approved_only",
                    persisted == {e.evidence.text for e in selected}
                    and not any("adjacent text" in x for x in persisted),
                )
                receipt = json.loads(conn.scalar(select(events.c.receipt)))
                check(
                    "audit_binds_catalog_and_approval",
                    all(
                        x["approval"]["catalog_sha"] == cat_sha
                        and len(x["approval"]["authority_sha"]) == 64
                        for x in receipt["diff"]["add"]
                    )
                    and all(
                        e.evidence.text not in json.dumps(receipt) for e in selected
                    ),
                )

            async def sdk(actor, own, foreign, expect=True):
                with fixture.wire(
                    EvidenceService(SQLRepository(client_engine)), actor
                ) as url:
                    async with Client(url) as client:
                        found = await client.call_tool(
                            "search", {"query": "doi:" + own.evidence.doi}
                        )
                        good = await client.call_tool("fetch", {"id": own.evidence.id})
                        hidden = await client.call_tool(
                            "fetch", {"id": foreign.evidence.id}
                        )
                        unknown = await client.call_tool(
                            "fetch", {"id": "ev1_" + "f" * 64}
                        )
                        results["sdk_tool_calls"] += 4
                        check(
                            "sdk_scoped_source_search_" + actor,
                            not found.is_error
                            and (
                                (
                                    own.evidence.listing()
                                    in found.structured_content["results"]
                                )
                                == expect
                            )
                            and foreign.evidence.listing()
                            not in found.structured_content["results"],
                        )
                        check(
                            "sdk_exact_fetch_" + actor,
                            (
                                not good.is_error
                                and good.structured_content == own.evidence.document()
                            )
                            if expect
                            else good.is_error and good.content == unknown.content,
                        )
                        check(
                            "sdk_hidden_indistinguishable_unknown_" + actor,
                            hidden.is_error
                            and unknown.is_error
                            and hidden.content == unknown.content,
                        )
                        tools = await client.list_tools()
                        check(
                            "sdk_no_management_tools",
                            {t.name for t in tools.tools} == {"search", "fetch"},
                        )

            asyncio.run(sdk("one", selected[0], selected[1]))
            asyncio.run(sdk("two", selected[1], selected[0]))
            increment = manifest(
                "new-reviewed-span", 1, [edit(published, 2, reviewers)]
            )
            ins_sha = dry(*increment[:2])
            apply(*increment[:2], ins_sha)
            third = parse_request(
                increment[2], frozenset(reviewers), reviewed_loader=loader
            ).edits[0]
            check(
                "incremental_exact_item",
                counts() == [2, 4, 4, 5, 0, 2, 0, 2]
                and SQLRepository(client_engine).visible(
                    "one", item_id=selected[0].evidence.id
                )
                == (selected[0].evidence,),
            )
            rev = manifest(
                "revoke",
                2,
                revoke=[{"principal": "one", "item_id": selected[0].evidence.id}],
            )
            install(*rev[:2])
            check("current_revoke", counts() == [2, 4, 4, 4, 0, 3, 1, 3])
            asyncio.run(sdk("one", selected[0], selected[1], False))
            check(
                "old_catalog_and_plan_replay_noop",
                apply(m, p, digest)["status"] == "historical_noop"
                and not SQLRepository(client_engine).visible(
                    "one", item_id=selected[0].evidence.id
                ),
            )
            resurrect = manifest("resurrect", 3, [edit(published, 0, ["one"])])
            cli("dry-run", *resurrect[:2], success=False)
            rotation = copy.deepcopy(review)
            rotation["revision"] = 2
            rotation["sources"][0]["excerpts"].pop(0)
            newcat = root / "rotation.json"
            newsha = write(newcat, rotation)
            rotate_target = root / "rotate-target.json"
            write(rotate_target, dict(target_doc, review_catalog_sha=newsha))
            cli(
                "dry-run",
                *resurrect[:2],
                success=False,
                catalog=newcat,
                catalog_sha=newsha,
                target_path=rotate_target,
            )
            check(
                "catalog_rotation_rejected_at_marker_and_revived_grant_denied",
                counts() == [2, 4, 4, 4, 0, 3, 1, 3],
            )
            results["final_counts"] = counts()
            results["approved_paper_excerpt_ids"] = [
                selected[0].evidence.id,
                selected[1].evidence.id,
                third.evidence.id,
            ]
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
