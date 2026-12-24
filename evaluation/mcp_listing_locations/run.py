"""Synthetic protected listing metadata: actual candidate runtime and native PG."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import socket
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx2
from app.evidence.excerpt_embeddings import provision_excerpt_store
from app.evidence.listing_locations import META_KEY, PERMISSION, ListingLocations
from app.evidence.recipient_access import provision_recipient_store, transfers
from app.evidence.service import Evidence
from app.evidence.sql_repository import manifest_metadata
from app.models import Base
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import update

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "u1", ROOT / "evaluation/mcp_recipient_access/run.py"
)
u1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u1)


def make_evidence(*args):
    vals = list(args)
    if vals[0] in {"alpha", "fallback"}:
        start = 0 if vals[0] == "alpha" else 50
        vals[2] = f"p1:{start}-{start + len(vals[4])}"
        vals[3] = "Synthetic same title"
        vals[5] = "https://example.invalid/same#page=1"
    return Evidence(*vals)


def row(item, binding, *, client="client-a", principal="reader-a"):
    # Valid numeric declaration must be independently matched against evidence.
    start = 50 if item.source == "fallback" else 0
    return {
        "client_id": client,
        "principal": principal,
        "binding_id": binding["binding_id"],
        "recipient_id": binding["recipient_id"],
        "item_id": item.id,
        "edition": item.edition,
        "excerpt_sha256": u1.sha(item.text),
        "locator": f"p1:{start}-{start + len(item.text)}",
        "physical_pdf_page": 1,
        "start": start,
        "end": start + len(item.text),
        "current": True,
        "expires_at": int(time.time()) + 300,
        "permission": PERMISSION,
        "review_sha256": u1.sha("invented review of a synthetic fixture"),
    }


@contextmanager
def listener():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield sock, f"http://127.0.0.1:{sock.getsockname()[1]}"


async def snapshot(
    origin, issue, items, mode, *, subject="subject-a", client="client-a", fetch=True
):
    async with (
        httpx2.AsyncClient(
            auth=u1.Bearer(origin, issue(subject, client)), trust_env=False, timeout=15
        ) as http,
        Client(
            streamable_http_client(origin + "/mcp", http_client=http),
            mode=mode,
            read_timeout_seconds=15,
            cache=None,
        ) as sdk,
    ):
        tools = (await sdk.list_tools()).tools
        got = await sdk.call_tool("search", {"query": "amber"})
        assert not got.is_error
        assert set(got.structured_content) == {"results"}
        listing = got.structured_content["results"]
        assert all(set(r) == {"id", "title", "url"} for r in listing)
        canonical = []
        if fetch:
            for r in listing:
                f = await sdk.call_tool("fetch", {"id": r["id"]})
                assert not f.is_error
                assert (
                    f.structured_content["title"] == r["title"]
                    and f.structured_content["url"] == r["url"]
                )
                canonical.append(
                    (f.structured_content["title"], f.structured_content["url"])
                )
        health = (await http.get(origin + "/healthz")).status_code
        return tools, got, canonical, sdk.protocol_version, health


def run(args):
    receipt = {
        "scope": "invented fixture; read-only candidate; no generation, real native PostgreSQL and official MCP SDK",
        "protocols": [],
    }
    with (
        tempfile.TemporaryDirectory(dir=args.scratch) as tmp,
        u1.pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as owner,
    ):
        root = Path(tmp)
        Base.metadata.create_all(owner)
        manifest_metadata.create_all(owner)
        provision_excerpt_store(owner)
        provision_recipient_store(owner)
        dsn = u1.setup_reader(owner)
        # Reserve one endpoint per profile; fixture reinitializes all U1 bindings.
        baseline = {}
        for opt in (False, True):
            with listener() as (sock, origin):
                with patch.object(u1, "Evidence", make_evidence):
                    items, b = u1.fixture(owner, origin + "/mcp")
                path, issue, _ = u1.prep(root, origin, items, "bm25")
                cfg = json.loads(path.read_text())
                mf = root / "positions.json"
                rows = [
                    row(items[key], b["a"])
                    for key in ("alpha", "fallback", "private", "bob", "beta")
                ]
                # Bob is private to another principal, beta to another client.
                # Only alpha/fallback have independently matching exact locators.
                manifest = {
                    "profile": "listing-locations-v1",
                    "resource": origin + "/mcp",
                    "issuer": u1.ISSUER,
                    "rows": rows,
                }
                if opt:
                    u1.write(mf, manifest)
                    cfg["listing_locations_manifest"] = mf.name
                    u1.write(path, cfg)
                app = u1.candidate(path, dsn)
                with u1.app_server(app, sock):
                    for mode in ("legacy", "auto"):
                        result = asyncio.run(snapshot(origin, issue, items, mode))
                        schema, got, fetched, protocol, health = result
                        assert health == 200
                        ids = [r["id"] for r in got.structured_content["results"]]
                        assert set(ids) == {items[k].id for k in ("alpha", "fallback")}
                        if not opt:
                            assert META_KEY not in (got.meta or {})
                            baseline[mode] = result
                            continue
                        previous = baseline[mode]
                        assert (
                            schema == previous[0] and got.content == previous[1].content
                        )
                        assert (
                            got.structured_content == previous[1].structured_content
                            and fetched == previous[2]
                        )
                        locations = got.meta[META_KEY]["locations"]
                        assert [r["id"] for r in locations] == ids
                        assert all(
                            set(r) == {"id", "physical_pdf_page", "start", "end"}
                            for r in locations
                        )
                        assert (
                            next(r["id"] for r in locations if r["start"] == 50)
                            == items["fallback"].id
                        )
                        assert (
                            len(
                                {
                                    (r["title"], r["url"])
                                    for r in got.structured_content["results"]
                                }
                            )
                            == 1
                        )
                        receipt["protocols"].append(
                            {
                                "protocol": protocol,
                                "mode": mode,
                                "standard_exact": True,
                                "approved_positions": len(locations),
                                "ambiguous_title_url_candidates": 2,
                                "deterministic_location_candidates": 1,
                                "serialized_default_bytes": len(
                                    previous[1].model_dump_json(by_alias=True).encode()
                                ),
                                "serialized_extended_bytes": len(
                                    got.model_dump_json(by_alias=True).encode()
                                ),
                            }
                        )
                    if not opt:
                        continue

                    def search(issue=issue, items=items):
                        return asyncio.run(
                            snapshot(origin, issue, items, "auto", fetch=False)
                        )[1]

                    # Exact structurally valid stale edition, bogus normalized position,
                    # wrong recipient, wrong digest, expired approval, inactive review.
                    for mutation in (
                        {"edition": u1.sha("stale")},
                        {"excerpt_sha256": u1.sha("wrong")},
                        {
                            "locator": f"p1:1-{1 + len(items['alpha'].text)}",
                            "start": 1,
                            "end": 1 + len(items["alpha"].text),
                        },
                        {
                            "physical_pdf_page": 2,
                            "locator": f"p2:0-{len(items['alpha'].text)}",
                        },
                        {"recipient_id": "wrong"},
                        {"binding_id": u1.sha("wrong")},
                        {"expires_at": int(time.time()) - 1},
                        {"current": False},
                    ):
                        changed = [dict(rows[0], **mutation), *rows[1:]]
                        u1.write(mf, dict(manifest, rows=changed))
                        meta = search().meta[META_KEY]["locations"]
                        assert [r["id"] for r in meta] == [items["fallback"].id]
                    u1.write(mf, dict(manifest, rows=rows[1:]))
                    got = search()
                    assert (
                        got.structured_content == baseline["auto"][1].structured_content
                    )
                    assert [r["id"] for r in got.meta[META_KEY]["locations"]] == [
                        items["fallback"].id
                    ]
                    u1.write(mf, manifest)
                    for sub, client in (
                        ("subject-a", "client-b"),
                        ("subject-b", "client-a"),
                        ("subject-a", "client-unbound"),
                    ):
                        got = asyncio.run(
                            snapshot(
                                origin,
                                issue,
                                items,
                                "auto",
                                subject=sub,
                                client=client,
                                fetch=False,
                            )
                        )[1]
                        assert META_KEY not in (got.meta or {})
                    # Runtime malformed or nonnumeric manifest fails metadata closed;
                    # canonical base still succeeds and health becomes 503.
                    u1.write(
                        mf,
                        dict(manifest, rows=[dict(rows[0], locator="/private/path")]),
                    )
                    got = asyncio.run(
                        snapshot(origin, issue, items, "auto", fetch=False)
                    )
                    assert got[4] == 503 and META_KEY not in (got[1].meta or {})
                    assert (
                        got[1].structured_content
                        == baseline["auto"][1].structured_content
                    )
                    u1.write(mf, manifest)
                    # Simulate owner withdrawing authority precisely after base search.
                    original = ListingLocations.read

                    def withdraw(
                        manager, repo, context, result, items=items, original=original
                    ):
                        with owner.begin() as conn:
                            conn.execute(
                                update(transfers)
                                .where(transfers.c.item_id == items["alpha"].id)
                                .values(active=False)
                            )
                        return original(manager, repo, context, result)

                    with patch.object(ListingLocations, "read", withdraw):
                        got = search()
                    assert items["alpha"].id in {
                        r["id"] for r in got.structured_content["results"]
                    }
                    assert [r["id"] for r in got.meta[META_KEY]["locations"]] == [
                        items["fallback"].id
                    ]
                    got = search()
                    assert [r["id"] for r in got.structured_content["results"]] == [
                        items["fallback"].id
                    ]

                    async def base_fault(issue=issue):
                        async with (
                            httpx2.AsyncClient(
                                auth=u1.Bearer(origin, issue("subject-a", "client-a")),
                                trust_env=False,
                                timeout=15,
                            ) as http,
                            Client(
                                streamable_http_client(
                                    origin + "/mcp", http_client=http
                                ),
                                mode="auto",
                                read_timeout_seconds=15,
                                cache=None,
                            ) as sdk,
                        ):
                            failed = await sdk.call_tool("search", {"query": "amber"})
                            assert failed.is_error and "Service unavailable" in str(
                                failed.content
                            )
                            assert META_KEY not in (failed.meta or {})
                            assert (
                                await http.get(origin + "/healthz")
                            ).status_code == 503

                    with owner.begin() as conn:
                        conn.exec_driver_sql(
                            f"REVOKE SELECT ON mcp_recipient_transfers FROM {u1.ROLE}"
                        )
                    try:
                        asyncio.run(base_fault())
                    finally:
                        with owner.begin() as conn:
                            conn.exec_driver_sql(
                                f"GRANT SELECT ON mcp_recipient_transfers TO {u1.ROLE}"
                            )
                    # Explicit malformed config must not start.
                u1.write(
                    mf, dict(manifest, rows=[dict(rows[0], locator="/private/path")])
                )
                try:
                    u1.candidate(path, dsn)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError("Malformed location profile accepted")
    receipt.update(
        stale_manifest_checks=8,
        wrong_context_checks=3,
        unapproved_location_omitted=True,
        base_authorization_db_fault_remains_error=True,
        malformed_runtime_health503=True,
        malformed_startup_refused=True,
        withdrawn_between_search_and_metadata=True,
        subsequent_search_rechecks=True,
        private_cluster_stopped=True,
        model_calls=0,
        external_hosts=0,
    )
    args.out.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("pg-bin", "scratch", "out"):
        p.add_argument("--" + flag, type=Path, required=True)
    try:
        run(p.parse_args())
    except Exception as exc:  # noqa: BLE001 - redact fixture credentials and internal payloads
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"Location fixture failed: {type(exc).__name__} at {Path(loc.filename).name}:{loc.lineno}"
        ) from None
