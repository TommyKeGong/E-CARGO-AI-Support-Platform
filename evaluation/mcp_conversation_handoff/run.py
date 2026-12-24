"""CT1 manual host handoff vs stateless protected MCP; source membership only."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import resource
import tempfile
import time
from pathlib import Path

from app.evidence.service import Evidence
from app.evidence.sql_repository import (
    chunks,
    exports,
    grants,
    manifest_metadata,
    papers,
)
from mcp import Client
from sqlalchemy import delete

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PROTOCOL = "eae8917b56f509dc8e6695641fd3b0528a53787c4500890ecd78642357de3223"
V3 = "baa040f7dadfc855a41a32578d38aaa996e694c516eed3bf124c080814e9b468"
QUERY_SHA = "39484dfa77eee50e2038f14ee4384a45366fc4c8a2b5f4e9b9cba835f5d68777"
CASES = {"N02": "agra", "N06": "privacy", "N10": "maintenance"}
UNKNOWN = "10.9999/ct1-never-existing-fixture"
MISSING = "ev1_" + "0" * 64


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("CT1 frozen contract mismatch")


def load():
    require(__debug__ and os.environ.get("PYTHONHASHSEED") == "0")
    require(sha((HERE / "PROTOCOL.md").read_bytes()) == PROTOCOL)
    path = ROOT / "evaluation/mcp_natural_boundary/wire/run.py"
    require(sha(path.read_bytes()) == V3)
    spec = importlib.util.spec_from_file_location("ct1_frozen_v3", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    v2 = module.preflight()
    v2.h.PRINCIPAL = "ct1-isolated-study-reader"
    v2.h.OTHER = "ct1-isolated-other"
    raw = (ROOT / "evaluation/mcp_natural_boundary/queries.json").read_bytes()
    require(sha(raw) == QUERY_SHA)
    qs = {x["id"]: x["question"] for x in json.loads(raw)}
    arms, _ = v2.materialize()
    return v2, {key: qs[key] for key in CASES}, arms["a"]


def client(v2, origin, token):
    return Client(
        origin + "/mcp",
        auth=v2.h.LocalBearer(origin, token),
        read_timeout_seconds=30,
        cache=None,
    )


async def fetch(sdk, origin, entries, key):
    result = await sdk.call_tool("fetch", {"id": key})
    require(not result.is_error)
    want = entries[key].evidence.document()
    want["metadata"]["receipt_url"] = origin + "/mcp/receipts/" + key
    require(result.structured_content == want)
    return result.structured_content["metadata"]


async def search(sdk, entries, query):
    result = await sdk.call_tool("search", {"query": query})
    require(not result.is_error and set(result.structured_content) == {"results"})
    out = result.structured_content["results"]
    require(len(out) <= 5)
    ids = [x["id"] for x in out]
    require(
        len(ids) == len(set(ids))
        and all(entries[x["id"]].evidence.listing() == x for x in out)
    )
    return ids


async def anchor(sdk, origin, entries, source):
    dois = {e.evidence.doi for e in entries.values() if e.evidence.source == source}
    require(len(dois) == 1)
    doi = next(iter(dois))
    ids = await search(sdk, entries, doi)
    require(bool(ids) and all(entries[key].evidence.source == source for key in ids))
    metadata = await fetch(sdk, origin, entries, ids[0])
    require(metadata["doi"] == doi)
    return {
        "source": source,
        "doi": metadata["doi"],
        "id": ids[0],
        "edition": metadata["edition"],
        "search_calls": 1,
        "fetch_calls": 1,
    }


async def probe(sdk, origin, entries, query, target):
    ids = await search(sdk, entries, query)
    for key in ids:
        await fetch(sdk, origin, entries, key)
    sources = [entries[key].evidence.source for key in ids]
    return {
        "query_sha256": sha(query.encode()),
        "target_source": target,
        "ranked_ids": ids,
        "fetched_ids": ids,
        "sources": sources,
        "empty": not bool(ids),
        "any_target": target in sources if target else None,
        "all_nonempty_target": bool(ids) and all(s == target for s in sources)
        if target
        else None,
        "wrong_source": any(s != target for s in sources) if target else None,
        "search_calls": 1,
        "fetch_calls": len(ids),
    }


async def real(v2, origin, token, entries, queries, owner):
    rows = []

    async def situation(label, qid, prior, variant, target):
        async with client(v2, origin, token) as sdk:
            previous = await anchor(sdk, origin, entries, prior) if prior else None
            if variant == "bare":
                query = "tell me more"
            elif variant == "substantive":
                query = queries[qid]
            elif variant == "doi-substantive":
                require(previous is not None)
                query = previous["doi"] + " " + queries[qid]
            elif variant == "doi-bare":
                require(previous is not None)
                query = previous["doi"] + " tell me more"
            elif variant == "switch":
                # Explicit newly stated target DOI, not inferred prior source.
                doi = {
                    e.evidence.doi
                    for e in entries.values()
                    if e.evidence.source == target
                }
                require(len(doi) == 1)
                query = next(iter(doi)) + " " + queries[qid]
            elif variant == "unknown":
                query = UNKNOWN + " " + queries[qid]
            else:
                raise ValueError("unknown variant")
            row = {
                "label": label,
                "case": qid,
                "prior": previous,
                "variant": variant,
                "probe": await probe(sdk, origin, entries, query, target),
            }
            if variant == "unknown":
                require(row["probe"]["empty"])
            if variant in ("doi-substantive", "switch"):
                require(not row["probe"]["wrong_source"])
            if variant == "doi-bare":
                require(all(s == prior for s in row["probe"]["sources"]))
            rows.append(row)
            return row["probe"]

    for qid, source in CASES.items():
        for variant in ("bare", "substantive", "doi-substantive", "doi-bare"):
            await situation(
                qid + "-" + variant,
                qid,
                source,
                variant,
                source if variant in ("substantive", "doi-substantive") else None,
            )
    first = next(x["probe"] for x in rows if x["label"] == "N02-substantive")
    second = await situation(
        "N02-after-different-prior", "N02", "privacy", "substantive", "agra"
    )
    fresh = await situation(
        "N02-new-session-no-source-assumption", "N02", None, "substantive", "agra"
    )
    require(first == second == fresh)
    await situation("explicit-switch", "N06", "agra", "switch", "privacy")
    await situation("unknown-explicit-id", "N02", "agra", "unknown", None)
    async with client(v2, origin, token) as sdk:
        previous = await anchor(sdk, origin, entries, "agra")
        with owner.begin() as conn:
            conn.execute(
                delete(grants).where(
                    grants.c.principal == v2.h.PRINCIPAL,
                    grants.c.item_id == previous["id"],
                )
            )
        denied = await sdk.call_tool("fetch", {"id": previous["id"]})
        missing = await sdk.call_tool("fetch", {"id": MISSING})
        require(
            denied.is_error and missing.is_error and denied.content == missing.content
        )
        current = await probe(sdk, origin, entries, previous["doi"], "agra")
        require(previous["id"] not in current["ranked_ids"])
        revoked = {
            "prior": previous,
            "withdrawn_id_denied": True,
            "missing_equal": True,
            "other_same_scope_may_remain": True,
            "probe": current,
            "denial_fetch_calls": 2,
        }
    return {
        "rows": rows,
        "same_input_after_two_priors_and_fresh": True,
        "fresh_ambiguous_host_simulation": {
            "ask_clarification": True,
            "server_calls": 0,
            "intent_or_source_inferred": False,
            "actual_provider_behavior": False,
        },
        "withdrawal": revoked,
    }


def synth(v2, owner):
    v2.h.Base.metadata.create_all(owner)
    manifest_metadata.create_all(owner)
    v2.h.provision_excerpt_store(owner)
    entries = {}
    doi = "10.5555/ct1-two-editions"
    with owner.begin() as conn:
        for i in (1, 2):
            k = f"synthetic-v{i}"
            edition = sha(k.encode())
            item = Evidence(
                k,
                edition,
                "p1:0-40",
                "Owned synthetic editions",
                "Synthetic equipment maintenance resource pricing version " + str(i),
                "https://example.invalid/ct1",
                1,
                doi,
                None,
                "Owned synthetic",
                "https://example.invalid/license",
            )
            entries[item.id] = v2.Entry(item, k, 1)
            # Underlying catalogue DOI intentionally null, permitted release DOI identical.
            conn.execute(
                papers.insert().values(
                    document_id=k,
                    source_filename=k,
                    title=item.title,
                    content_hash=edition,
                    page_count=1,
                )
            )
            conn.execute(
                chunks.insert().values(
                    chunk_id=k,
                    document_id=k,
                    chunk_index=0,
                    chunk_text=item.text,
                    pdf_page_index=0,
                    pdf_page_number=1,
                )
            )
            conn.execute(
                exports.insert().values(
                    item_id=item.id,
                    document_id=k,
                    document_hash=edition,
                    chunk_id=k,
                    start_char=0,
                    char_count=len(item.text),
                    source_key=k,
                    edition=edition,
                    locator=item.locator,
                    title=item.title,
                    canonical_url=item.url,
                    doi=doi,
                    attribution=item.attribution,
                    license_url=item.license_url,
                    external_transfer=True,
                )
            )
            conn.execute(
                grants.insert().values(principal=v2.h.PRINCIPAL, item_id=item.id)
            )
    return entries, doi


async def edition_probe(v2, origin, token, entries, doi):
    async with client(v2, origin, token) as sdk:
        raw = await probe(sdk, origin, entries, doi, None)
        broad = await probe(sdk, origin, entries, doi + " tell me more", None)
        require(
            set(raw["ranked_ids"]) == set(entries)
            and set(broad["ranked_ids"]) == set(entries)
        )
        editions = {entries[key].evidence.edition for key in raw["fetched_ids"]}
        require(len(editions) == 2)
        return {
            "doi_only": raw,
            "doi_plus_bare": broad,
            "distinct_exact_editions": 2,
            "doi_is_not_edition_lock": True,
        }


def write_new(path, obj):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def run(args):
    v2, queries, entries = load()
    start = time.perf_counter()
    results = []
    timing = []
    for _ in (1, 2):
        t0 = time.perf_counter()
        with (
            tempfile.TemporaryDirectory(dir=args.scratch, prefix="ct1-") as tmp,
            v2.h.pg.private_cluster(
                args.pg_bin.resolve(), args.scratch.resolve()
            ) as owner,
        ):
            v2.h.insert_bank(owner, entries, {key: v2.h.PRINCIPAL for key in entries})
            role, dsn = v2.h.reader_dsn(owner)
            with v2.h.protected_wire(Path(tmp), "bm25", role, dsn, None) as (
                origin,
                _service,
                _verifier,
                tokens,
                _registry,
                _build_ms,
            ):
                receipt = asyncio.run(
                    real(v2, origin, tokens["one"], entries, queries, owner)
                )
        with (
            tempfile.TemporaryDirectory(dir=args.scratch, prefix="ct1-") as tmp,
            v2.h.pg.private_cluster(
                args.pg_bin.resolve(), args.scratch.resolve()
            ) as owner,
        ):
            fixture, doi = synth(v2, owner)
            role, dsn = v2.h.reader_dsn(owner)
            with v2.h.protected_wire(Path(tmp), "bm25", role, dsn, None) as (
                origin,
                _service,
                _verifier,
                tokens,
                _registry,
                _build_ms,
            ):
                receipt["synthetic_editions"] = asyncio.run(
                    edition_probe(v2, origin, tokens["one"], fixture, doi)
                )
        results.append(receipt)
        timing.append(round(time.perf_counter() - t0, 3))
    require(results[0] == results[1])
    calls = {"search": 0, "fetch": 0}
    per = results[0]
    components = [row["probe"] for row in per["rows"]] + [
        row["prior"] for row in per["rows"] if row["prior"]
    ]
    components.extend(
        [
            per["withdrawal"]["prior"],
            per["withdrawal"]["probe"],
            per["synthetic_editions"]["doi_only"],
            per["synthetic_editions"]["doi_plus_bare"],
        ]
    )
    for row in components:
        for key in calls:
            calls[key] += row[key + "_calls"]
    calls["fetch"] += per["withdrawal"]["denial_fetch_calls"]
    write_new(
        args.out,
        {
            "protocol_sha256": PROTOCOL,
            "runner_sha256": sha(Path(__file__).read_bytes()),
            "v3_wrapper_sha256": V3,
            "query_sha256": QUERY_SHA,
            "repeat_exact": True,
            "one_run": per,
            "calls_per_repeat": calls,
            "private_clusters_stopped": 4,
            "external_calls": 0,
            "model_calls": 0,
        },
    )
    write_new(
        args.resources,
        {
            "repeat_seconds": timing,
            "wall_seconds": round(time.perf_counter() - start, 3),
            "calls_total": {k: 2 * v for k, v in calls.items()},
            "private_clusters_stopped": 4,
            "exit": 0,
            "self_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "children_maxrss_kib": resource.getrusage(
                resource.RUSAGE_CHILDREN
            ).ru_maxrss,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("pg-bin", "scratch", "out", "resources"):
        p.add_argument("--" + name, type=Path, required=True)
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - sanitized diagnostics only
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"CT1 failed {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
