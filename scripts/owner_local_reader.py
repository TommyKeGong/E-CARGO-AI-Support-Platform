"""Owner-only local document reader, using in-process MCP. Never an export server."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evidence.mcp_adapter import make_server
from app.evidence.owner_corpus import OwnerCorpusRepository, open_readonly
from app.evidence.service import EvidenceService
from mcp import Client


def deny_network(event, args):
    """Process-local defense in depth, not OS sandbox or external grant."""
    if event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto"):
        raise RuntimeError("This local reader does not permit network connections")


def verified_inventory(repository):
    with closing(open_readonly(repository.path)) as con:
        docs = list(con.execute(
            "SELECT doc_id,display_title,doi,page_count FROM documents "
            "WHERE local_display=1 AND external_transfer=0 ORDER BY display_title"
        ))
        spans = con.execute("SELECT COUNT(*) FROM spans WHERE external_transfer=0").fetchone()[0]
        pages = sum(d[3] for d in docs)
    exact = repository.visible(repository.capability)
    if len(exact) != spans or not docs:
        raise ValueError("Local corpus integrity check failed")
    return docs, pages, spans


def safe_display(text):
    # Strip terminal control characters; retain ordinary whitespace and Unicode.
    return "".join(c if c in "\n\t" or c.isprintable() else " " for c in str(text))


def citation(record):
    meta = record["metadata"]
    return [
        record["title"],
        f"DOI: {meta.get('doi', 'unavailable')} | Physical page: {meta.get('pdf_page', '?')}",
        f"Locator: {meta['locator']} | Edition SHA-256: {meta['edition']}",
    ]


async def fetch(client, item_id):
    result = await client.call_tool("fetch", {"id": item_id})
    if result.is_error:
        raise LookupError("No authorized local evidence")
    return result.structured_content


async def search(client, query):
    result = await client.call_tool("search", {"query": query})
    if result.is_error:
        raise ValueError("Invalid or unavailable local query")
    return result.structured_content["results"]


async def audit(client, repo, inventory):
    """Emit only aggregate evidence integrity/retrieval checks, never paper text."""
    docs, pages, spans = inventory
    by_id = {e.id:e for e in repo.visible(repo.capability)}
    count, calls, good, display_controls = 0, 0, 0, 0
    for doc, title, doi, _ in docs:
        if not doi:
            continue
        results = await search(client, doi); calls += 1
        assert results and all(by_id[r["id"]].source == doc for r in results)
        rec = await fetch(client, results[0]["id"]); calls += 1
        assert rec == by_id[results[0]["id"]].document() and rec["metadata"]["doi"] == doi
        assert len(citation(rec)) == 3 and str(rec["metadata"]["pdf_page"]) in citation(rec)[1]
        display_controls += 1
        good += 1
        count += len(results)
    assert await search(client, "10.99999/does-not-exist") == []; calls += 1
    assert not repo.visible("external-principal")
    assert safe_display("a\x1b[31m") == "a [31m"
    import socket
    try:
        socket.getaddrinfo("127.0.0.1", 0)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Network guard did not refuse address resolution")
    repo.revoke()
    assert await search(client, "role assignment") == []; calls += 1
    print(json.dumps({"documents": len(docs), "pages": pages, "spans": spans,
        "exact_doi_sources": good, "sdk_tool_calls": calls, "listings_checked": count,
        "citation_display_checks": display_controls, "absent_doi_denied": True,
        "external_principal_denied": True, "same_process_revocation": True,
        "control_chars_sanitized": True, "network_guard_resolution_denied": True,
        "article_text_exported": 0, "model_calls": 0}))


async def menu(client, inventory):
    docs, pages, spans = inventory
    print(f"\nE-CARGO | Private library reader\n{len(docs)} documents · {pages} physical pages · {spans} retrieval passages")
    print("Local search only. No AI-generated answers, server, or Internet transfer.")
    print("Type a topic or DOI, /list, or /quit. Choose a result number to read it.")
    while True:
        query = input("\nSearch > ").strip()
        if query.casefold() in ("/quit", "/exit"):
            return
        if query.casefold() == "/list":
            for number, (_, title, doi, page_count) in enumerate(docs, 1):
                print(safe_display(f"{number:>2}. {title} | {doi or 'No DOI'} | {page_count} pages"))
            continue
        if not 1 <= len(query) <= 512:
            print("Enter a topic or DOI (1–512 characters).")
            continue
        t = time.perf_counter()
        try:
            results = await search(client, query)
        except ValueError:
            print("No valid result. Try a narrower topic or the exact DOI.")
            continue
        if not results:
            print("No matching evidence in this local snapshot.")
            continue
        print(f"\n{len(results)} matching passages ({(time.perf_counter()-t):.2f}s).")
        fetched = []
        for r in results:
            try:
                rec = await fetch(client, r["id"])
            except LookupError:
                fetched.append(None)
                continue
            fetched.append(rec)
            meta = rec["metadata"]
            print(safe_display(f"{len(fetched)}. {rec['title']} | Physical page {meta.get('pdf_page','?')} | {meta.get('doi','No DOI')}"))
        while True:
            choice = input("Read result [1-5], Enter for new search, /quit: ").strip()
            if choice.casefold() in ("/quit", "/exit"):
                return
            if not choice:
                break
            if not choice.isascii() or not choice.isdigit() or not 1 <= int(choice) <= len(fetched) or not fetched[int(choice)-1]:
                print("Choose an available result.")
                continue
            # Refetch immediately before display so stale authority cannot leak a cached page.
            try:
                rec = await fetch(client, fetched[int(choice)-1]["id"])
            except LookupError:
                print("That local source is no longer available.")
                continue
            print("\n" + "\n".join(safe_display(x) for x in citation(rec)))
            if "winrt-" in rec["metadata"]["locator"]:
                print("Note: local OCR; check the original PDF before relying on exact words or formulas.")
            print("\n" + safe_display(rec["text"]) + "\n")


async def run(args):
    # Start the Windows asyncio event loop before activating the socket audit
    # hook; actual MCP transport is in-process, and no network is used.
    sys.addaudithook(deny_network)
    repository = OwnerCorpusRepository(args.index, args.sha256)
    try:
        inventory = verified_inventory(repository)
        server = make_server(EvidenceService(repository,retrieval_mode="bm25"),lambda:repository.capability)
        async with Client(server, cache=None, read_timeout_seconds=30) as client:
            assert {t.name for t in (await client.list_tools()).tools} == {"search","fetch"}
            if args.self_check:
                await audit(client,repository,inventory)
            else:
                await menu(client,inventory)
    finally:
        repository.revoke()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index",required=True,type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--self-check",action="store_true")
    args=parser.parse_args()
    if not args.self_check:
        # No redirected I/O: private text is only presented to an interactive
        # local console, not piped into a cloud agent or automated host.
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            parser.exit(1,"Interactive local console required. No evidence exported.\n")
        print("This opens the owner's local-only papers. No external transfer is authorized.")
        try:
            if input("Type LOCAL ONLY to continue: ").strip() != "LOCAL ONLY":
                print("Cancelled. No evidence opened.")
                return 0
        except EOFError:
            return 0
    try:
        asyncio.run(run(args))
    except (KeyboardInterrupt, EOFError):
        print("\nLocal session closed.")
        return 0
    except Exception:
        print("Local reader unavailable. Verify the reviewed index and environment.",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())