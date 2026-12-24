"""Real PG/official SDK same-edition scope continuation and anti-resurrection."""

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
from app.evidence.approval_history import ScanBudget, includes_withdrawn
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
    }

    def check(name, ok):
        assert ok, name
        results["checks"].append(name)

    # Pure bounded comparison guard controls, separate from the real DB test.
    controls = [
        {"location": f"p1:0-{n}", "text_sha256": sha(("z" * n).encode())}
        for n in range(1, 34)
    ]
    try:
        includes_withdrawn("a" * 100, controls, ScanBudget())
    except ValueError:
        check("bounded_distinct_retired_lengths_fail_closed", True)
    else:
        raise AssertionError("Distinct-length cap missing")
    try:
        includes_withdrawn(
            "a" * 100, controls[:1], ScanBudget(windows_left=1, characters_left=1)
        )
    except ValueError:
        check("bounded_comparison_work_fail_closed", True)
    else:
        raise AssertionError("Comparison budget missing")
    metadata = args.metadata.read_bytes()
    assert sha(metadata) == E3_META_SHA
    rows = [json.loads(line) for line in metadata.splitlines()]
    chosen = [r for r in rows if r["paper"] == "privacy"][:3]
    assert len(chosen) == 3 and all(r["edition"] == PDF_SHA for r in chosen)
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    with (
        tempfile.TemporaryDirectory(
            prefix="continuation-", dir=args.scratch
        ) as directory,
        fixture.private_cluster(args.pg_bin, args.scratch) as admin,
    ):
        root = Path(directory)
        source = root / "sources"
        source.mkdir()
        shutil.copyfile(args.pdf, source / "approved.pdf")
        assert sha((source / "approved.pdf").read_bytes()) == PDF_SHA
        a = "Old retired fictional prose."
        b = "Previously shared fictional prose."
        c = "Fresh independent fictional prose."
        synth = f"{a} {b} {a} {b} {c}"
        (source / "fixture.txt").write_bytes(synth.encode())
        a1 = 0
        b1 = len(a) + 1
        a2 = b1 + len(b) + 1
        b2 = a2 + len(a) + 1
        c1 = b2 + len(b) + 1
        deployment = str(uuid.uuid4())
        suffix = deployment.replace("-", "")[:12]
        op, reader = "mcp_op_" + suffix, "mcp_read_" + suffix
        database = "mcp_candidate_" + deployment.replace("-", "")
        op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
        people = ["one", "two"]

        def span(meta, recipients):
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

        paper = {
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
            "excerpts": [span(chosen[0], ["one"])],
        }

        def ss(name, lo, hi, recipients):
            return {
                "excerpt_id": name,
                "page": 1,
                "start": lo,
                "end": hi,
                "text_sha": sha(synth[lo:hi].encode()),
                "external_transfer": True,
                "recipients": recipients,
                "scope": "reviewed-synthetic-prose",
            }

        sa = ss("historical", a1, a1 + len(a), ["one"])
        sb = ss("shared", b1, b1 + len(b), people)
        da = ss("duplicate-historical", a2, a2 + len(a), ["one"])
        db = ss("duplicate-shared", b2, b2 + len(b), people)
        sc = ss("independent", c1, c1 + len(c), ["one"])
        overlap = ss("broader-overlap", b1 - 2, b1 + len(b) + 2, ["one"])
        synthetic = {
            "approval_id": "fiction-review",
            "source_type": "synthetic-text",
            "source_identity": "synthetic-continuation",
            "doi": None,
            "title": "Synthetic continuation fixture",
            "authors": "Operator fixture",
            "year": 2026,
            "publisher": "http://127.0.0.1/synthetic/reviewed-synthetic-continuation",
            "citation_base": "http://127.0.0.1/synthetic/reviewed-synthetic-continuation",
            "license_url": CC0,
            "rights_basis": "operator-authored-synthetic-CC0",
            "license_evidence": "operator-authored-fixture",
            "artifact": "fixture.txt",
            "artifact_sha": sha(synth.encode()),
            "page_count": 1,
            "normalization": SYNTH_NORMALIZER,
            "external_transfer": True,
            "recipients": people,
            "excerpts": [sa, sb, db],
        }
        catalog = {
            "format": 1,
            "catalog_id": str(uuid.uuid4()),
            "revision": 1,
            "deployment": deployment,
            "reviewed_at": "2026-12-24T00:00:00Z",
            "reviewer": "fixture-reviewer",
            "purpose": "reviewed-excerpt-external-transfer",
            "sources": [paper, synthetic],
        }
        target_doc = {
            "format": 2,
            "deployment": deployment,
            "host": "127.0.0.1",
            "port": admin.url.port,
            "database": database,
            "operator": op,
            "reader": reader,
            "allowed_principals": people,
        }

        def bundle(name, doc):
            path = root / (name + "-catalog.json")
            digest = write(path, doc)
            target = root / (name + "-target.json")
            write(target, dict(target_doc, review_catalog_sha=digest))
            return {
                "file": path,
                "sha": digest,
                "target": target,
                "policy": sha(canonical(["operator-policy-v2", people, digest])),
                "doc": doc,
            }

        old = bundle("old", catalog)
        future = copy.deepcopy(catalog)
        future["revision"] = 2
        future["sources"][0]["excerpts"] = [span(chosen[1], people)]
        future["sources"][1]["excerpts"] = [sc]
        new = bundle("new", future)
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
                    policy_sha=old["policy"],
                    generation=0,
                )
            )
            conn.exec_driver_sql(
                f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}"
            )

        def call(module, mode, m, p, extra, digest=None, success=True):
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
            if digest:
                cmd += ["--plan-sha", digest]
            results["cli_calls"] += 1
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                env={
                    **os.environ,
                    "PYTHONPATH": str(ROOT / "backend"),
                    "MCP_OPERATOR_PASSWORD": op_pw,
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

        def ops(mode, m, p, profile, digest=None, success=True):
            return call(
                "operator_cli",
                mode,
                m,
                p,
                [
                    "--target",
                    str(profile["target"]),
                    "--review-catalog",
                    str(profile["file"]),
                    "--review-catalog-sha",
                    profile["sha"],
                    "--pdf-dir",
                    str(source),
                ],
                digest,
                success,
            )

        def rotate(mode, m, p, prior, next_, digest=None, success=True):
            return call(
                "approval_rotation_cli",
                mode,
                m,
                p,
                [
                    "--target",
                    str(prior["target"]),
                    "--new-target",
                    str(next_["target"]),
                    "--old-catalog",
                    str(prior["file"]),
                    "--new-catalog",
                    str(next_["file"]),
                    "--old-source-dir",
                    str(source),
                    "--new-source-dir",
                    str(source),
                    "--approved-catalog-sha",
                    next_["sha"],
                ],
                digest,
                success,
            )

        def manifest(name, generation, profile, add=(), revoke=(), retire=()):
            doc = {
                "format": 1,
                "operation": str(uuid.uuid4()),
                "expected_generation": generation,
                "policy_sha": profile["policy"],
                "add": list(add),
                "revoke": list(revoke),
                "retire": list(retire),
                "replace": [],
            }
            m, p = root / (name + ".json"), root / (name + ".plan")
            write(m, doc)
            return m, p, doc

        def rmanifest(name, generation, prior, next_, retire=()):
            doc = {
                "format": 1,
                "operation": str(uuid.uuid4()),
                "expected_generation": generation,
                "old_catalog_sha": prior["sha"],
                "new_catalog_sha": next_["sha"],
                "retire": list(retire),
                "revoke": [],
            }
            m, p = root / (name + ".json"), root / (name + ".plan")
            write(m, doc)
            return m, p, doc

        def edit(s, ex, profile, recipients):
            return {
                "kind": "reviewed",
                "catalog_sha": profile["sha"],
                "approval_id": s["approval_id"],
                "excerpt_id": ex["excerpt_id"],
                "edition": s["artifact_sha"],
                "excerpt_sha": ex["text_sha"],
                "principals": recipients,
            }

        def expected(man, profile):
            loader = ReviewedLoader(
                ApprovalCatalog(
                    profile["file"],
                    source,
                    profile["sha"],
                    deployment,
                    frozenset(people),
                )
            )
            return [
                x.evidence
                for x in parse_request(
                    man[2], frozenset(people), reviewed_loader=loader
                ).edits
            ]

        def install(man, profile):
            digest = ops("dry-run", *man[:2], profile)["plan_sha"]
            return ops("apply", *man[:2], profile, digest)

        def counts():
            with owner.connect() as conn:
                return [
                    len(conn.execute(select(t)).all())
                    for t in (papers, chunks, exports, grants, vectors, events, tombs)
                ] + [conn.scalar(select(state.c.generation))]

        def markers():
            with owner.connect() as conn:
                return {(r.kind, r.key) for r in conn.execute(select(tombs))}

        try:
            initial = manifest(
                "initial",
                0,
                old,
                [
                    edit(paper, paper["excerpts"][0], old, ["one"]),
                    edit(synthetic, sa, old, ["one"]),
                    edit(synthetic, sb, old, people),
                ],
            )
            install(initial, old)
            real_old, ea, eb = expected(initial, old)
            older = manifest("retire_historical", 1, old, retire=[ea.id])
            install(older, old)
            revoke = manifest(
                "withdraw_shared",
                2,
                old,
                revoke=[{"principal": "two", "item_id": eb.id}],
            )
            install(revoke, old)
            check(
                "historical_partial_retirement_and_legal_recipient_withdrawal",
                counts() == [2, 2, 2, 2, 0, 3, 3, 3],
            )
            duplicate_legal = manifest(
                "duplicate-legal", 3, old, [edit(synthetic, db, old, ["two"])]
            )
            ops("dry-run", *duplicate_legal[:2], old, success=False)
            check(
                "previously_revoked_principal_cannot_reacquire_same_text_disjoint_id",
                counts() == [2, 2, 2, 2, 0, 3, 3, 3],
            )
            profile = EncoderProfile("synthetic-map", "r1", 2)
            for item in (real_old, eb):
                assert index_approved_excerpt(
                    owner, "one", item.id, profile, lambda _: [1.0, 0.0]
                )
            original = counts()
            old_tombs = markers()
            retirement = [real_old.id, eb.id]
            for label, ex in (
                ("historical-identical-disjoint", da),
                (
                    "historical-embedded-disjoint",
                    ss("embedded-duplicate", a2 - 1, a2 + len(a) + 1, ["one"]),
                ),
                ("broader-overlap", overlap),
                (
                    "renamed-original-location",
                    dict(sb, excerpt_id="renamed", recipients=["one"]),
                ),
                ("current-identical-disjoint", db),
            ):
                invalid = copy.deepcopy(future)
                invalid["sources"][1]["excerpts"] = [ex]
                bad = bundle(label, invalid)
                rm = rmanifest(label, 3, old, bad, retirement)
                rotate("dry-run", *rm[:2], old, bad, success=False)
                check(
                    "reject_" + label, counts() == original and markers() == old_tombs
                )
            # Missing historical audit for a retired exact interval is fail closed.
            with owner.begin() as conn:
                initial_event = (
                    conn.execute(select(events).where(events.c.generation == 1))
                    .mappings()
                    .one()
                )
                broken = json.loads(initial_event["receipt"])
                broken["diff"]["add"] = [
                    x for x in broken["diff"]["add"] if x["item_id"] != ea.id
                ]
                conn.execute(
                    events.update()
                    .where(events.c.generation == 1)
                    .values(receipt=canonical(broken).decode())
                )
            audit_fail = rmanifest("missing-history", 3, old, new, retirement)
            rotate("dry-run", *audit_fail[:2], old, new, success=False)
            with owner.begin() as conn:
                conn.execute(
                    events.update()
                    .where(events.c.generation == 1)
                    .values(receipt=initial_event["receipt"])
                )
            check("missing_historical_provenance_denied", counts() == original)
            # Prove rollback after extra content and grant tombstones are staged.
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE mcp_operator_state ADD CONSTRAINT fixture_failure CHECK(policy_sha='{old['policy']}')"
                )
            failure = rmanifest("late-failure", 3, old, new, retirement)
            fail_sha = rotate("dry-run", *failure[:2], old, new)["plan_sha"]
            rotate("apply", *failure[:2], old, new, fail_sha, success=False)
            check(
                "late_failure_rolls_back_all_continuation_tombs_vectors_acl",
                counts() == original
                and markers() == old_tombs
                and bool(SQLRepository(client_engine).visible("one", item_id=eb.id)),
            )
            with owner.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE mcp_operator_state DROP CONSTRAINT fixture_failure"
                )
            advance = rmanifest("continuation", 3, old, new, retirement)
            advance_sha = rotate("dry-run", *advance[:2], old, new)["plan_sha"]
            private_plan = json.loads(advance[1].read_text())
            check(
                "exact_spans_proven_in_dry_run",
                len(private_plan["diff"]["continuations"]) == 2
                and not private_plan["diff"]["retire_versions"]
                and len(private_plan["diff"]["continuation_tombstones"]) == 6
                and counts() == original,
            )
            next_add = manifest(
                "new-independent",
                4,
                new,
                [
                    edit(
                        future["sources"][0],
                        future["sources"][0]["excerpts"][0],
                        new,
                        ["one"],
                    ),
                    edit(future["sources"][1], sc, new, ["one"]),
                ],
            )
            real_new, ec = expected(next_add, new)

            async def wire_checks():
                with (
                    fixture.wire(
                        EvidenceService(SQLRepository(client_engine)), "one"
                    ) as aurl,
                    fixture.wire(
                        EvidenceService(SQLRepository(client_engine)), "two"
                    ) as burl,
                ):
                    async with Client(aurl) as ca, Client(burl) as cb:

                        async def fetch(client, item, expected_ok):
                            got = await client.call_tool("fetch", {"id": item.id})
                            results["sdk_tool_calls"] += 1
                            if expected_ok:
                                check(
                                    "sdk_exact_allowed",
                                    not got.is_error
                                    and got.structured_content == item.document(),
                                )
                            else:
                                missing = await client.call_tool(
                                    "fetch", {"id": "ev1_" + "f" * 64}
                                )
                                results["sdk_tool_calls"] += 1
                                check(
                                    "sdk_hidden_equals_unknown",
                                    got.is_error
                                    and missing.is_error
                                    and got.content == missing.content,
                                )

                        await fetch(ca, real_old, True)
                        await fetch(ca, eb, True)
                        await fetch(cb, eb, False)
                        rotate("apply", *advance[:2], old, new, advance_sha)
                        check(
                            "continuation_withdraws_all_old_no_auto_grant",
                            counts() == [0, 0, 0, 0, 0, 4, 14, 4],
                        )
                        tombset = markers()
                        check(
                            "all_prior_item_location_grant_content_tombs_preserved",
                            old_tombs <= tombset
                            and all(
                                ("item", e.id) in tombset
                                and (
                                    "location",
                                    e.source + "|" + e.edition + "|" + e.locator,
                                )
                                in tombset
                                and ("grant", "one|" + e.id) in tombset
                                and (
                                    "content",
                                    e.source
                                    + "|"
                                    + e.edition
                                    + "|"
                                    + sha(e.text.encode()),
                                )
                                in tombset
                                and ("version", e.source + "|" + e.edition)
                                not in tombset
                                for e in (real_old, ea, eb)
                            ),
                        )
                        await fetch(ca, real_old, False)
                        await fetch(ca, eb, False)
                        await fetch(ca, real_new, False)
                        await fetch(ca, ec, False)
                        install(next_add, new)
                        check(
                            "same_version_new_disjoint_explicit_import",
                            counts() == [2, 2, 2, 2, 0, 5, 14, 5],
                        )
                        await fetch(ca, real_new, True)
                        await fetch(ca, ec, True)
                        await fetch(cb, real_new, False)
                        await fetch(cb, ec, False)
                        # Full edition removal still permanently retires it.
                        v3 = copy.deepcopy(future)
                        v3["revision"] = 3
                        v3["sources"] = v3["sources"][1:]
                        # The catalog may review identical previously retired content
                        # at a different range, but import itself must fail closed.
                        v3["sources"][0]["excerpts"] = [sc, da]
                        third = bundle("full-withdrawal", v3)
                        rm3 = rmanifest("full-edition", 5, new, third, [real_new.id])
                        rsha = rotate("dry-run", *rm3[:2], new, third)["plan_sha"]
                        rotate("apply", *rm3[:2], new, third, rsha)
                        check(
                            "whole_edition_absent_permanently_tombstoned",
                            ("version", real_new.source + "|" + real_new.edition)
                            in markers(),
                        )
                        dup = manifest(
                            "duplicate-after-continuation",
                            6,
                            third,
                            [edit(v3["sources"][0], da, third, ["one"])],
                        )
                        ops("dry-run", *dup[:2], third, success=False)
                        check(
                            "durable_content_tombstone_blocks_disjoint_reissued_body",
                            counts() == [1, 1, 1, 1, 0, 6, 18, 6],
                        )
                        await fetch(ca, real_new, False)
                        v4 = copy.deepcopy(v3)
                        v4["revision"] = 4
                        restored = copy.deepcopy(paper)
                        restored["excerpts"] = [span(chosen[2], ["one"])]
                        v4["sources"].append(restored)
                        fourth = bundle("attempt-reapprove-retired-edition", v4)
                        rm4 = rmanifest("reapprove-retired-edition", 6, third, fourth)
                        rsha = rotate("dry-run", *rm4[:2], third, fourth)["plan_sha"]
                        rotate("apply", *rm4[:2], third, fourth, rsha)
                        bad_add = manifest(
                            "version-blocks-disjoint",
                            7,
                            fourth,
                            [edit(restored, restored["excerpts"][0], fourth, ["one"])],
                        )
                        ops("dry-run", *bad_add[:2], fourth, success=False)
                        check(
                            "new_catalog_cannot_restore_fully_withdrawn_edition",
                            counts() == [1, 1, 1, 1, 0, 7, 19, 7],
                        )
                        await fetch(ca, ec, True)
                        await fetch(ca, real_old, False)

            asyncio.run(wire_checks())
            results["final_counts"] = counts()
            with owner.connect() as conn:
                results["postgres"] = conn.scalar(text("SHOW server_version"))
                results["pgvector"] = conn.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                )
                stored = set(conn.execute(select(chunks.c.chunk_text)).scalars())
                check(
                    "only_new_explicitly_approved_synthetic_excerpt_persisted",
                    stored == {ec.text},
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
