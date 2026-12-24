"""Exact-excerpt vector provenance/lifecycle check, isolated database and invented inputs."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.evidence.excerpt_embeddings import (
    EncoderProfile,
    excerpt_statement,
    index_approved_excerpt,
    provision_excerpt_store,
    scoped_excerpt_ranker,
    vectors,
)
from app.evidence.service import EvidenceService
from app.evidence.sql_repository import SQLRepository, chunks, exports, grants, papers
from mcp import Client
from run import fill, private_cluster, wire
from sqlalchemy import delete, func, insert, select, update


async def exercise(engine):
    items = fill(engine)
    repo = SQLRepository(engine)
    profile = EncoderProfile("synthetic-excerpt", "r1", 2)
    unseen = EncoderProfile("synthetic-excerpt", "r2", 2)
    seen = []

    def encode(txt):
        seen.append(txt)
        return [1.0, 0.0] if txt == items["partial"].text else [0.5, 0.5]

    def put(user, key, enc=encode, mode=profile):
        return index_approved_excerpt(engine, user, items[key].id, mode, enc)

    def ranked(actor, mode=profile):
        with engine.connect() as conn:
            return list(
                conn.execute(
                    excerpt_statement(
                        actor,
                        [i.id for i in items.values()],
                        mode,
                        [1.0, 0.0] if mode.dimension == 2 else [1.0, 0.0, 0.0],
                    )
                ).scalars()
            )

    def mutate(table, cond, **values):
        with engine.begin() as conn:
            conn.execute(update(table).where(cond).values(**values))

    def count(actor, item):
        with engine.connect() as conn:
            return conn.scalar(
                select(func.count())
                .select_from(vectors)
                .where(vectors.c.principal == actor, vectors.c.item_id == item.id)
            )

    try:
        put("one", "partial")
        raise AssertionError("Missing lifecycle controls must fail closed")
    except RuntimeError as exc:
        assert "lifecycle" in str(exc)
    assert seen == []
    provision_excerpt_store(engine)
    for key in ("withheld", "stale", "other"):
        assert not put("one", key)
    assert seen == []
    assert put("one", "near") and put("one", "partial") and put("two", "other")
    assert seen == [items[x].text for x in ("near", "partial", "other")]
    # Only the exact approved text reached the encoder; no hidden neighboring text was read.
    assert all("Extra withheld" not in s for s in seen)
    partial = items["partial"]
    assert ranked("one") == [partial.id, items["near"].id]
    assert ranked("two") == [items["other"].id] and ranked("nobody") == []
    assert ranked("one", unseen) == []
    assert ranked("one", EncoderProfile(profile.model_id, profile.revision, 3)) == []
    for broken in ([1.0], [0.0, 0.0], [float("nan"), 1.0]):
        try:
            put("one", "partial", lambda _, v=broken: v)
            raise AssertionError("Expected invalid vector to be rejected")
        except ValueError as exc:
            assert "embedding" in str(exc)
    # Same ID, but its raw stored bytes, range or source version no longer agree.
    # Never return such evidence; never rank its cache entry. Check on native SQL directly.
    itemsrc = exports.c.item_id == partial.id
    pvec = (vectors.c.item_id == partial.id) & (vectors.c.principal == "one")
    mutate(vectors, pvec, start_char=3)
    assert partial.id not in ranked("one")
    assert put("one", "partial")
    mutate(vectors, pvec, text_sha256="0" * 64)
    assert partial.id not in ranked("one")
    assert put("one", "partial")
    mutate(
        chunks,
        chunks.c.chunk_id == "partial",
        chunk_text="X" + partial.text[1:] + " Extra withheld paragraph.",
    )
    assert partial.id not in ranked("one") and not put("one", "partial")
    mutate(
        chunks,
        chunks.c.chunk_id == "partial",
        chunk_text=partial.text + " NEW_PRIVATE_SUFFIX",
    )
    assert partial.id in ranked("one")
    mutate(papers, papers.c.document_id == "partial", content_hash="e" * 64)
    assert partial.id not in ranked("one") and not put("one", "partial")
    import hashlib

    mutate(
        papers,
        papers.c.document_id == "partial",
        content_hash=hashlib.sha256(b"partial").hexdigest(),
    )
    # Two independent grants for the same item; revoke only one. Regranting does NOT
    # resurrect that reader's old vector. Rights withdrawal purges ALL readers' vectors.
    with engine.begin() as conn:
        conn.execute(insert(grants).values(principal="two", item_id=partial.id))
    assert (
        put("two", "partial")
        and count("one", partial) == 1
        and count("two", partial) == 1
    )
    with engine.begin() as conn:
        conn.execute(
            delete(grants).where(
                grants.c.principal == "one", grants.c.item_id == partial.id
            )
        )
        conn.execute(insert(grants).values(principal="one", item_id=partial.id))
    assert count("one", partial) == 0 and count("two", partial) == 1
    assert partial.id not in ranked("one") and partial.id in ranked("two")
    assert put("one", "partial")
    mutate(exports, itemsrc, external_transfer=False)
    assert (
        not count("one", partial)
        and not count("two", partial)
        and not put("one", "partial")
    )
    mutate(exports, itemsrc, external_transfer=True)
    assert partial.id not in ranked("one") and partial.id not in ranked("two")
    rank = scoped_excerpt_ranker(engine, profile, lambda _: [1.0, 0.0])
    svc = EvidenceService(repo, scoped_dense=rank)
    # Lexical fallback remains available for an authorized but not (re-)embedded excerpt.
    assert partial.id in [r["id"] for r in svc.search("one", "partial")["results"]]
    assert put("one", "partial")
    with wire(svc, "one") as endpoint:
        async with Client(endpoint, read_timeout_seconds=8) as client:
            found = await client.call_tool("search", {"query": "quuxprobe"})
            assert [r["id"] for r in found.structured_content["results"]] == ranked(
                "one"
            )
            got = await client.call_tool("fetch", {"id": partial.id})
            assert got.structured_content["text"] == partial.text
            mutate(exports, itemsrc, external_transfer=False)
            denied = await client.call_tool("fetch", {"id": partial.id})
            unknown = await client.call_tool("fetch", {"id": "ev1_" + "0" * 64})
            assert denied.is_error and denied.content == unknown.content
    # A complete reset of the MCP approval ledger must invalidate cached vectors,
    # not revive them when a new reviewer later reissues identical grants.
    with engine.begin() as conn:
        assert conn.scalar(select(func.count()).select_from(vectors)) > 0
        conn.exec_driver_sql("TRUNCATE TABLE mcp_evidence_grants")
        assert conn.scalar(select(func.count()).select_from(vectors)) == 0
    return {
        "bulk_grant_lifecycle_verified": True,
        "scope": "isolated native PostgreSQL/pgvector, source schema, invented passages and vectors",
        "partial_direct_search_fetch": "true SDK/loopback; released substring only",
        "transport_calls": 4,
        "default_deny_before_encoding": True,
        "grants_rechecked_by_candidate_sql": True,
        "revoke_then_regrant_requires_reindex": True,
        "other_reader_grant_unaffected_by_first_reader_revoke": True,
        "release_withdrawal_purges_all_readers": True,
        "explicit_lexical_fallback": True,
        "wrong_profile_dimension_hash_range_or_version_ignored": True,
        "unchanged_approved_span_ignores_private_suffix": True,
        "invalid_vectors_rejected": 3,
        "generation_calls": 0,
        "external_ai_hosts": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--receipt", type=Path)
    args = p.parse_args()
    with private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as engine:
        out = asyncio.run(exercise(engine))
    out["private_cluster_stopped"] = True
    doc = json.dumps(out, indent=2) + "\n"
    if args.receipt:
        args.receipt.write_text(doc, encoding="utf-8")
    print(doc)


if __name__ == "__main__":
    main()
