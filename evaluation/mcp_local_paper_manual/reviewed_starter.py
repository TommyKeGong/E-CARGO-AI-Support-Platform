"""Fictional-only local evidence starter: no model, remote host, or real papers."""

from __future__ import annotations

import argparse
import asyncio
import hmac
import json
import os
import sys
from pathlib import Path

from ecargo_evidence_local.mcp_adapter import make_server
from ecargo_evidence_local.service import Evidence, EvidenceService
from mcp import Client

from fictional_pdf import pdf_bytes
from reviewed_grants import canonical
from reviewed_manifest import (
    FORMAT,
    GRANTS,
    MAX_METADATA,
    ReviewedManifestRepository,
    allowed_ids,
    confirmation,
    evidence_id,
    parse_grants,
    profiled_grants,
    parse_manifest,
    read_local,
    require,
    require_runtime,
    sha,
)

# Deliberately fabricated, not derived from any E-CARGO document.
FIXTURE = (
    ("alder", ("Fictional amber index cards.", "Fictional oak folders."), True),
    ("birch", ("Fictional violet bookmarks.", "Fictional yellow pencils."), True),
    ("cedar", ("Fictional prohibited granite.",), False),
)


def build_fixture():
    files, sources, items, evidence = {}, [], [], {}
    for name, pages, source_allowed in FIXTURE:
        raw = pdf_bytes(pages)
        files[name + ".pdf"] = raw
        edition = sha(raw)
        source = {
            "source": name, "edition": edition, "title": f"Fictional {name}",
            "url_base": f"https://example.invalid/{name}",
            "doi": f"10.5555/fictional-{name}", "isbn": None,
            "attribution": "Fictional author, generated fixture only",
            "license_url": "https://example.invalid/fictional-license",
            "external_transfer": False, "local_display": source_allowed,
            "page_count": len(pages),
        }
        sources.append(source)
        for page, text in enumerate(pages, 1):
            locator = f"p{page}:0-{len(text)}"
            row = Evidence(
                name, edition, locator, source["title"], text,
                f"{source['url_base']}#page={page}", page, source["doi"], None,
                source["attribution"], source["license_url"],
            )
            evidence[row.id] = row
            items.append({
                "id": row.id, "source": name, "edition": edition,
                "locator": locator, "page": page, "text_sha256": sha(text.encode()),
                "external_transfer": False, "local_display": page == 1 or name == "alder",
            })
    manifest = canonical({"schema": FORMAT, "sources": sources, "items": items})
    grants = canonical(profiled_grants({
        "schema": GRANTS, "manifest_sha256": sha(manifest), "ids": [],
        "external_transfer": False,
    }))
    return files, manifest, grants, evidence


def local_root(path, create=False):
    require(path.is_absolute() and not path.anchor.startswith(("\\", "//"))
            and not path.is_symlink(), "Use an absolute local kit directory")
    if create:
        parent = path.parent
        require(parent.is_dir() and not parent.is_symlink(), "Use an existing local parent")
        parent = parent.resolve()
        require(not parent.anchor.startswith(("\\", "//")), "Remote kit path refused")
        result = parent / path.name
        require(not result.exists() and not result.is_symlink(), "Choose an unused kit directory")
        return result
    require(path.is_dir(), "Starter kit missing")
    root = path.resolve()
    require(not root.anchor.startswith(("\\", "//")), "Remote kit path refused")
    return root


def write_new(path, data):
    # Exclusive creation; do not overwrite a pre-existing manifest, PDF, or grant.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, 0o600), "wb") as stream:
        stream.write(data)


def create_kit(path):
    require_runtime()
    root = local_root(path, create=True)
    files, manifest, grants, _ = build_fixture()
    root.mkdir(mode=0o700)
    source_dir = root / "documents"
    source_dir.mkdir(mode=0o700)
    for name, raw in files.items():
        write_new(source_dir / name, raw)
    write_new(root / "manifest.json", manifest)
    write_new(root / "grants.json", grants)
    sources, items = parse_manifest(manifest)
    return {
        "status": "created", "fictional_only": True, "external_transfer": False,
        "manifest_sha256": sha(manifest), "initial_grants_sha256": sha(grants),
        "source_count": len(sources), "candidate_count": len(items),
        "locally_eligible_count": len(allowed_ids(sources, items)),
        "grant_count": 0, "mcp_tool_calls": 0,
        "files": {f"documents/{name}": sha(raw) for name, raw in files.items()},
        "message": "Starter created with no grants. Inspect the manifest and explicitly plan/apply "
                   "selected IDs with reviewed_grants.py before searching.",
    }


def unavailable(message, mcp_tool_calls=0):
    return {
        "status": "unavailable", "fictional_only": True, "external_transfer": False,
        "message": message, "mcp_tool_calls": mcp_tool_calls,
    }


class InvalidGrant(ValueError):
    """The local starter grant snapshot is unavailable or invalid."""


def open_reviewed_fixture(path, approved_confirmation):
    """Shared fictional-only gate; never accepts a custom or real corpus."""
    require_runtime()
    root = local_root(path)
    _, expected, _, evidence = build_fixture()
    raw = read_local(root / "manifest.json", MAX_METADATA)
    # This entry is deliberately restricted to the exact generated fixture.
    # An operator's real manifest cannot be passed to it even if they confirm it.
    require(hmac.compare_digest(raw, expected), "Only the exact fictional kit is accepted")
    require(isinstance(approved_confirmation, str)
            and hmac.compare_digest(approved_confirmation, confirmation(raw)),
            "Inspect and explicitly confirm the fictional manifest first")
    sources, items = parse_manifest(raw)
    try:
        current = parse_grants(read_local(root / "grants.json", MAX_METADATA), sha(raw),
                               allowed_ids(sources, items))
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError) as error:
        raise InvalidGrant("Fictional grant unavailable or invalid") from error
    directory = root / "documents"
    require(not directory.is_symlink() and directory.resolve().parent == root,
            "Fictional document directory is not inside the kit")
    repo = ReviewedManifestRepository(root / "manifest.json", directory,
                                      root / "grants.json", approved_confirmation)
    return repo, evidence, current


async def use_kit(path, approved_confirmation, command, argument):
    if command == "search":
        if (
            not isinstance(argument, str)
            or not 1 <= len(argument.strip()) <= 512
            or len(argument) > 512
        ):
            return unavailable("Enter a search query of 1-512 characters.")
    elif command != "fetch" or not evidence_id(argument):
        return unavailable("Enter an exact evidence ID returned by search.")
    try:
        repo, evidence, _ = open_reviewed_fixture(path, approved_confirmation)
    except InvalidGrant:
        return unavailable(
            "Grant file unavailable or invalid. Inspect the manifest and use "
            "the local operator CLI to prepare a valid grant."
        )
    server = make_server(EvidenceService(repo, retrieval_mode="bm25"), lambda: repo.capability)
    async with Client(server, cache=None, read_timeout_seconds=10) as client:
        if command == "search":
            result = await client.call_tool("search", {"query": argument})
            if result.is_error:
                return unavailable("Search could not be completed. Check the local starter kit.", 1)
            rows = result.structured_content["results"]
            for hit in rows:
                require(hit["id"] in evidence and hit == evidence[hit["id"]].listing(),
                        "Unexpected fictional search result")
            message = (
                "Select an evidence ID and use fetch for the exact fictional excerpt."
                if rows else
                "No approved fictional evidence found. Check local grants or try another query. "
                "An empty result is not proof of absence."
            )
            return {
                "status": "results" if rows else "no_hit", "fictional_only": True,
                "external_transfer": False, "result_count": len(rows), "results": rows,
                "mcp_tool_calls": 1,
                "message": message,
            }
        result = await client.call_tool("fetch", {"id": argument})
        if result.is_error:
            return unavailable("Evidence unavailable or not currently granted. Run search again "
                               "and check the local grant snapshot.", 1)
        doc = result.structured_content
        require(argument in evidence and doc == evidence[argument].document(),
                "Fictional source receipt did not validate")
        return {
            "status": "fetched", "fictional_only": True, "external_transfer": False,
            "mcp_tool_calls": 1,
            "source_receipt": source_receipt(doc),
            "text": doc["text"],
            "message": "Exact fictional excerpt only (not a scholarly claim or generated answer).",
        }



def source_receipt(doc):
    return {
        "id": doc["id"], "title": doc["title"], "url": doc["url"],
        "edition_sha256": doc["metadata"]["edition"],
        "excerpt_sha256": sha(doc["text"].encode()),
        "locator": doc["metadata"]["locator"], "pdf_page": doc["metadata"]["pdf_page"],
        "doi": doc["metadata"]["doi"], "attribution": doc["metadata"]["attribution"],
        "license_url": doc["metadata"]["license_url"],
    }

def render(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return
    print("E-CARGO fictional-only local starter")
    print(result["message"])
    if result["status"] == "created":
        print("New files: manifest.json, grants.json, documents/")
        print(f"Manifest SHA-256: {result['manifest_sha256']}")
    elif result["status"] == "results":
        for number, hit in enumerate(result["results"], 1):
            print(f"{number}. {hit['title']}\n   {hit['id']}\n   {hit['url']}")
    elif result["status"] == "fetched":
        print(result["text"])
        ref = result["source_receipt"]
        print(f"Source: {ref['title']} | DOI {ref['doi']} | PDF p. {ref['pdf_page']}")
        print(f"Locator: {ref['locator']} | Excerpt SHA-256: {ref['excerpt_sha256']}")
        print(f"Edition SHA-256: {ref['edition_sha256']}\n{ref['url']}")
        print(f"Attribution: {ref['attribution']} | Fictional license URL: {ref['license_url']}")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid fictional starter command. Use --help.\n")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for command in ("create", "search", "fetch"):
        child = sub.add_parser(command, allow_abbrev=False)
        child.add_argument("--kit", required=True, type=Path)
        child.add_argument("--json", action="store_true")
        if command != "create":
            child.add_argument("--manifest-confirmation", required=True)
            child.add_argument("--query" if command == "search" else "--id", required=True)
    argv = list(sys.argv[1:] if argv is None else argv)
    seen = set()
    for argument in argv:
        option = argument.split("=", 1)[0]
        if option in {"--kit", "--json", "--query", "--id", "--manifest-confirmation"}:
            if option in seen:
                parser.error("Ambiguous repeated option")
            seen.add(option)
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            result = create_kit(args.kit)
        else:
            value = args.query if args.command == "search" else args.id
            result = asyncio.run(use_kit(args.kit, args.manifest_confirmation, args.command, value))
    except Exception:
        if args.command == "create":
            result = unavailable("Could not create the fictional kit. Choose a new absolute local "
                                 "folder; no existing files will be overwritten.")
        else:
            result = unavailable("Fictional kit or confirmation invalid. Use an intact generated "
                                 "starter and inspect its manifest before granting access.")
    render(result, args.json)
    return 1 if result["status"] == "unavailable" else 0


if __name__ == "__main__":
    raise SystemExit(main())
