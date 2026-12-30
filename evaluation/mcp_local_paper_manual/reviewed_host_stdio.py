"""Separate, exact fictional manifest for cloud-capable local MCP hosts.

No real/local-only corpus is accepted. Operator explicitly grants only
fixture rows with two external-transfer flags. The stdio service performs
retrieval only; a host may send these deliberately fictional results to AI.
"""
import argparse
import asyncio
import hmac
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from ecargo_evidence_local.mcp_adapter import make_server
from ecargo_evidence_local.service import Evidence, EvidenceService, MemoryRepository
from ecargo_evidence_local.stdio_pack import parse_pack

from fictional_pdf import pdf_bytes
from reviewed_grants import canonical, proposed_ids, writer_lock
from reviewed_manifest import (
    MAX_METADATA, MAX_SOURCE, EXTRACTION_PROFILE_ENV, LEGACY_EXTRACTION_PROFILE,
    decode, evidence_id, grant_profile_valid, normalized_page, profiled_grants,
    read_local, require, require_runtime, sha,
)
from reviewed_starter import local_root, write_new

import io
import pypdf

FORMAT = "ecargo-fictional-host-manifest-v1"
GRANTS = "ecargo-fictional-host-grants-v1"
PRINCIPAL = "fictional-host"
FIXTURE = (
    ("maple", "The fictional Maple record uses copper clips.", True, True),
    ("willow", "The fictional Willow record uses silver tabs.", True, True),
    ("spruce", "The fictional Spruce record uses cobalt rings.", True, True),
    ("larch", "The fictional Larch record uses hidden marbles.", True, False),
    ("pine", "The fictional Pine record uses hidden pebbles.", False, True),
)
# Do not load another product's configuration; only membership is tested.
FORBIDDEN_ENV = {
    "DATABASE_URL", "ECARGO_MCP_DATABASE_URL", "POSTGRES_PASSWORD", "POSTGRES_USER",
    "POSTGRES_DB", "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE",
    "PGSERVICE", "PGPASSFILE", "PGSERVICEFILE", "PGOPTIONS", "OPENAI_API_KEY",
    "CODEX_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY",
}


def fixture():
    files, sources, items, rows = {}, [], [], {}
    for name, text, source_allowed, item_allowed in FIXTURE:
        raw = pdf_bytes((text,))
        files[name + ".pdf"] = raw
        source = {
            "source": name, "edition": sha(raw), "title": "Fictional " + name.title(),
            "url_base": "https://example.invalid/host-fixture/" + name,
            "doi": "10.5555/fictional-host-" + name, "isbn": None,
            "attribution": "Generated fictional example only",
            "license_url": "https://example.invalid/fictional-license",
            "external_transfer": source_allowed,
        }
        locator = f"p1:0-{len(text)}"
        row = Evidence(name, source["edition"], locator, source["title"], text,
                       source["url_base"] + "#page=1", 1, source["doi"], None,
                       source["attribution"], source["license_url"])
        sources.append(source)
        items.append({"source": name, "edition": row.edition, "id": row.id,
                      "locator": locator, "page": 1, "text_sha256": sha(text.encode()),
                      "external_transfer": item_allowed})
        rows[row.id] = row
    manifest = canonical({"schema": FORMAT, "fictional_only": True,
                          "sources": sources, "items": items})
    return files, manifest, rows


def manifest_token(raw):
    profile = os.environ.get(EXTRACTION_PROFILE_ENV, LEGACY_EXTRACTION_PROFILE)
    prefix = "FICTIONAL-HOST-TRANSFER:" if profile == LEGACY_EXTRACTION_PROFILE else (
        "FICTIONAL-HOST-TRANSFER:" + profile + ":"
    )
    return prefix + sha(raw)


def grant_bytes(digest, ids):
    return canonical(profiled_grants({"schema": GRANTS, "manifest_sha256": digest,
                      "external_transfer": True, "ids": sorted(ids)}))


class ReviewedHostRepository:
    def __init__(self, root, confirm):
        require_runtime()
        self.root = local_root(root)
        self.files, expected, self.rows = fixture()
        self.digest = sha(expected)
        self.token = manifest_token(expected)
        require(isinstance(confirm, str) and hmac.compare_digest(confirm, self.token),
                "Explicit fictional host transfer confirmation required")
        self.check_manifest()
        doc = decode(expected)
        self.sources = {r["source"]: r for r in doc["sources"]}
        self.items = {r["id"]: r for r in doc["items"]}
        self.allowed = frozenset(k for k, item in self.items.items()
                                 if item["external_transfer"] and
                                 self.sources[item["source"]]["external_transfer"])

    def check_manifest(self):
        require(sha(read_local(self.root / "host-manifest.json", MAX_METADATA)) == self.digest,
                "Exact fictional host manifest required")

    def current(self):
        raw = read_local(self.root / "host-grants.json", MAX_METADATA)
        doc = decode(raw)
        require(grant_profile_valid(doc)
                and doc["schema"] == GRANTS and doc["manifest_sha256"] == self.digest
                and doc["external_transfer"] is True and isinstance(doc["ids"], list)
                and len(doc["ids"]) <= len(self.allowed)
                and all(evidence_id(k) for k in doc["ids"]),
                "Invalid fictional host grants")
        ids = frozenset(doc["ids"])
        require(ids <= self.allowed and len(ids) == len(doc["ids"]),
                "Unapproved or duplicate transfer grant")
        return sha(raw), ids

    def releases(self, keys):
        directory = self.root / "documents"
        require(not directory.is_symlink() and directory.resolve().parent == self.root,
                "Fictional documents directory unavailable")
        sources, items = [], []
        for key in sorted(keys):
            require(key in self.allowed, "Host transfer denied")
            item, row = self.items[key], self.rows[key]
            source = self.sources[item["source"]]
            file = directory / (row.source + ".pdf")
            raw = read_local(file, MAX_SOURCE)
            require(sha(raw) == row.edition, "Fictional source edition changed")
            pdf = pypdf.PdfReader(io.BytesIO(raw))
            require(len(pdf.pages) == 1 and normalized_page(pdf, 1) == row.text,
                    "Fictional physical page changed")
            sources.append(source)
            items.append({**item, "text": row.text})
        pack = canonical({"schema": "ecargo-stdio-pack-v1", "principal": PRINCIPAL,
                          "sources": sources, "items": items})
        result = parse_pack(pack, PRINCIPAL)
        require(all(x.external_transfer is True for x in result),
                "Transfer grant did not validate")
        return result

    def visible(self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None):
        if principal != PRINCIPAL:
            return ()
        try:
            self.check_manifest()
            _, keys = self.current()
            # The fixed fixture has only three eligible rows. Validate all
            # active authorized sources, then use shared exact scoping/ranking.
            return MemoryRepository(self.releases(keys)).visible(
                principal, doi=doi, isbn=isbn, item_id=item_id, identifiers=identifiers,
            )
        except (OSError, ValueError, TypeError, KeyError, RecursionError,
                UnicodeError, pypdf.errors.PyPdfError):
            return ()


def create(root):
    require_runtime()
    root = local_root(root, create=True)
    files, manifest, _ = fixture()
    root.mkdir(mode=0o700)
    (root / "documents").mkdir(mode=0o700)
    for name, data in files.items():
        write_new(root / "documents" / name, data)
    write_new(root / "host-manifest.json", manifest)
    write_new(root / "host-grants.json", grant_bytes(sha(manifest), ()))
    return {"status": "created", "source_count": len(files), "grant_count": 0,
            "fictional_only": True, "manifest_sha256": sha(manifest)}


def inspect(root):
    _, expected, _ = fixture()
    repo = ReviewedHostRepository(root, manifest_token(expected))
    _, current = repo.current()
    return {"status": "metadata_only", "fictional_only": True,
            "manifest_confirmation": repo.token, "grant_count": len(current),
            "candidates": [{**v, "eligible": k in repo.allowed, "granted": k in current}
                           for k, v in sorted(repo.items.items())]}


def plan(repo, action, selected, clear):
    repo.check_manifest()
    previous, current = repo.current()
    next_ids = proposed_ids(action, selected, clear, current, repo.allowed)
    releases = repo.releases(next_ids)
    payload = grant_bytes(repo.digest, next_ids)
    receipt = {
        "status": "plan_only", "fictional_only": True, "external_transfer": True,
        "manifest_sha256": repo.digest,
        "path_binding_sha256": sha(canonical(os.path.normcase(str(repo.root)))),
        "previous_grants_sha256": previous, "desired_ids": sorted(next_ids),
        "action": action, "selected_ids": sorted(selected), "clear": clear,
        "source_editions": {r.evidence.id: r.evidence.edition for r in releases},
        "next_grants_sha256": sha(payload),
    }
    profile = require_runtime()
    if profile != LEGACY_EXTRACTION_PROFILE:
        receipt["extraction_profile"] = profile
    return receipt, "FICTIONAL-HOST-GRANT:" + sha(canonical(receipt)), payload


def apply(repo, action, selected, clear, token):
    grants = repo.root / "host-grants.json"
    with writer_lock(grants):
        receipt, expected, payload = plan(repo, action, selected, clear)
        require(isinstance(token, str) and hmac.compare_digest(token, expected),
                "Stale or unconfirmed fictional host grant plan")
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=repo.root, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            require(read_local(temp, MAX_METADATA) == payload, "Staging changed")
            repeated = plan(repo, action, selected, clear)
            require(repeated == (receipt, expected, payload), "Grant plan changed")
            os.replace(temp, grants)
            temp = None
            # A post-replacement failure does not imply rollback.
            require(read_local(grants, MAX_METADATA) == payload, "Grant readback uncertain")
            return {**receipt, "status": "applied"}
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid fictional host command. No real sources accepted.\\n")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for command in ("create", "inspect", "plan", "apply", "serve"):
        child = commands.add_parser(command, allow_abbrev=False)
        child.add_argument("--kit", required=True, type=Path)
        if command in ("plan", "apply", "serve"):
            child.add_argument("--manifest-confirmation", required=True)
            child.add_argument("--fictional-host-transfer", required=True, action="store_true")
        if command in ("plan", "apply"):
            child.add_argument("--action", choices=("set", "withdraw"), required=True)
            child.add_argument("--id", action="append", default=[])
            child.add_argument("--clear", action="store_true")
        if command == "apply":
            child.add_argument("--confirm-plan", required=True)
    argv = list(sys.argv[1:] if argv is None else argv)
    single = {"--kit", "--manifest-confirmation", "--fictional-host-transfer",
              "--action", "--clear", "--confirm-plan"}
    seen = set()
    for arg in argv:
        option = arg.split("=", 1)[0]
        if option in single:
            if option in seen:
                parser.error("Repeated option")
            seen.add(option)
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        if args.command == "create":
            result = create(args.kit)
        elif args.command == "inspect":
            result = inspect(args.kit)
        else:
            repo = ReviewedHostRepository(args.kit, args.manifest_confirmation)
            if args.command == "serve":
                require(not any(name in os.environ for name in FORBIDDEN_ENV),
                        "Credential-configured environment refused")
                server = make_server(EvidenceService(repo, retrieval_mode="bm25"),
                                     lambda: PRINCIPAL)
                asyncio.run(server.run_stdio_async())
                return 0
            if args.command == "plan":
                result, token, _ = plan(repo, args.action, args.id, args.clear)
                result["plan_confirmation"] = token
            else:
                result = apply(repo, args.action, args.id, args.clear, args.confirm_plan)
        print(json.dumps(result, sort_keys=True))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("Fictional host operation unavailable. Inspect exact kit and current grants; "
              "no real source or automatic transfer was enabled.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
