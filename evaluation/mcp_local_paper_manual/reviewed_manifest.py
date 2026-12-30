"""Local-only reviewed PDF manifest prototype. No public/host transport.

The caller explicitly confirms a whole manifest and operates a separate
live grant file. The shared pack parser verifies extracted evidence as
external-transfer-denied releases. Only a process-private capability may
receive those rows through the existing EvidenceService.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import stat
import unicodedata
from collections import defaultdict
from importlib.metadata import version
from pathlib import Path

import pypdf
from ecargo_evidence_local.identifiers import evidence_keys, validate_candidates
from ecargo_evidence_local.service import MemoryRepository
from ecargo_evidence_local.stdio_pack import parse_pack

FORMAT = "ecargo-local-review-manifest-v1"
GRANTS = "ecargo-local-review-grants-v1"
PRINCIPAL = "local-human"
MAX_METADATA = 512 * 1024
MAX_SOURCE = 16 * 1024 * 1024
MAX_TOTAL_SOURCE = 64 * 1024 * 1024
MAX_SOURCES = 32
MAX_ITEMS = 500
MAX_PAGE_CHARS = 100_000
SOURCE_FIELDS = frozenset({
    "source", "edition", "title", "url_base", "doi", "isbn", "attribution",
    "license_url", "external_transfer", "page_count", "local_display",
})
ITEM_FIELDS = frozenset({
    "id", "source", "edition", "locator", "page", "text_sha256",
    "external_transfer", "local_display",
})


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "Duplicate metadata field")
        obj[key] = value
    return obj


def invalid_constant(_value):
    raise ValueError("Invalid metadata JSON constant")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid_constant)


def exact(obj, fields):
    return isinstance(obj, dict) and set(obj) == fields


def hash_value(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)


def evidence_id(value):
    return isinstance(value, str) and re.fullmatch(r"ev1_[0-9a-f]{64}", value)


def label(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value)


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode


def read_local(path, limit):
    require(path.is_absolute() and not path.anchor.startswith(("\\", "//")),
            "Absolute local path required")
    require(not path.is_symlink(), "Symbolic links are not accepted")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and 0 < first.st_size <= limit,
                "Invalid local file or size")
        if os.name == "posix":
            require(first.st_uid == os.getuid() and not first.st_mode & 0o022,
                    "Local file permissions are not trusted")
        data = stream.read(limit + 1)
        last = os.fstat(stream.fileno())
        at_path = path.stat(follow_symlinks=False)
        require(len(data) == first.st_size and len(data) <= limit
                and stamp(first) == stamp(last) == stamp(at_path), "File changed during read")
    return data


def confirmation(raw):
    profile = os.environ.get(EXTRACTION_PROFILE_ENV, LEGACY_EXTRACTION_PROFILE)
    prefix = "LOCAL-MANIFEST-ONLY:" if profile == LEGACY_EXTRACTION_PROFILE else (
        "LOCAL-MANIFEST-ONLY:" + profile + ":"
    )
    return prefix + sha(raw)


def span(item):
    match = re.fullmatch(r"p([1-9][0-9]{0,4}):([0-9]{1,6})-([0-9]{1,6})", item["locator"])
    require(match is not None, "Invalid physical page locator")
    page, start, end = map(int, match.groups())
    require(page == item["page"] and 0 <= start < end <= MAX_PAGE_CHARS
            and end - start <= 3600, "Invalid bounded excerpt span")
    return start, end


def parse_manifest(raw):
    doc = decode(raw)
    require(exact(doc, {"schema", "sources", "items"}) and doc["schema"] == FORMAT,
            "Invalid reviewed manifest")
    require(isinstance(doc["sources"], list) and len(doc["sources"]) <= MAX_SOURCES
            and isinstance(doc["items"], list) and len(doc["items"]) <= MAX_ITEMS,
            "Manifest count exceeded")
    sources, items = {}, {}
    folded_names = set()
    for source in doc["sources"]:
        require(exact(source, SOURCE_FIELDS) and label(source["source"])
                and source["source"].casefold() not in folded_names
                and hash_value(source["edition"])
                and type(source["page_count"]) is int and 1 <= source["page_count"] <= 1000
                and type(source["local_display"]) is bool and source["external_transfer"] is False,
                "Invalid local source record")
        sources[source["source"]] = source
        folded_names.add(source["source"].casefold())
    for item in doc["items"]:
        require(exact(item, ITEM_FIELDS) and evidence_id(item["id"]) and item["id"] not in items
                and label(item["source"]) and item["source"] in sources
                and item["edition"] == sources[item["source"]]["edition"]
                and hash_value(item["text_sha256"]) and type(item["page"]) is int
                and 1 <= item["page"] <= sources[item["source"]]["page_count"]
                and isinstance(item["locator"], str)
                and type(item["local_display"]) is bool and item["external_transfer"] is False,
                "Invalid local evidence record")
        span(item)
        items[item["id"]] = item
    return sources, items


def allowed_ids(sources, items):
    return frozenset(item["id"] for item in items.values()
                     if item["local_display"] and sources[item["source"]]["local_display"])


def parse_grants(raw, manifest_sha, allowed):
    doc = decode(raw)
    require(grant_profile_valid(doc)
            and doc["schema"] == GRANTS and doc["manifest_sha256"] == manifest_sha
            and doc["external_transfer"] is False and isinstance(doc["ids"], list)
            and len(doc["ids"]) <= MAX_ITEMS, "Invalid local grant snapshot")
    require(all(evidence_id(x) for x in doc["ids"]), "Invalid grant ID")
    current = frozenset(doc["ids"])
    require(len(current) == len(doc["ids"]) and current <= allowed,
            "Grant includes duplicate or unapproved ID")
    return current


def normalized_page(pdf, page):
    text = pdf.pages[page - 1].extract_text()
    require(isinstance(text, str), "PDF page text unavailable")
    normalized = " ".join(unicodedata.normalize(
        "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text),
    ).split())
    require(len(normalized) <= MAX_PAGE_CHARS, "Normalized page too large")
    return normalized


def load_releases(directory, sources, items, granted):
    # No filename is taken from model/tool input. Names are bounded ASCII
    # operator labels, resolved only below the fixed trusted local directory.
    batches = defaultdict(list)
    for item_id in sorted(granted):
        item = items[item_id]
        batches[item["source"]].append(item)
    pack_sources, pack_items = [], []
    total_bytes = 0
    for name, entries in batches.items():
        source = sources[name]
        path = directory / (name + ".pdf")
        require(path.resolve().parent == directory, "Source escapes reviewed directory")
        raw = read_local(path, min(MAX_SOURCE, MAX_TOTAL_SOURCE - total_bytes))
        total_bytes += len(raw)
        require(sha(raw) == source["edition"], "Wrong source edition")
        pdf = pypdf.PdfReader(io.BytesIO(raw))
        require(len(pdf.pages) == source["page_count"], "Wrong physical page count")
        page_text = {}
        for item in entries:
            page = item["page"]
            if page not in page_text:
                page_text[page] = normalized_page(pdf, page)
            text = page_text[page]
            start, end = span(item)
            require(end <= len(text), "Excerpt outside physical page")
            excerpt = text[start:end]
            require(sha(excerpt.encode()) == item["text_sha256"], "Wrong excerpt digest")
            pack_items.append({
                **{k: v for k, v in item.items() if k != "local_display"}, "text": excerpt,
            })
        pack_sources.append({
            k: v for k, v in source.items() if k not in {"local_display", "page_count"}
        })
    encoded = json.dumps({
        "schema": "ecargo-stdio-pack-v1", "principal": PRINCIPAL,
        "sources": pack_sources, "items": pack_items,
    }, ensure_ascii=False).encode()
    # The installed shared parser checks source metadata, URL, edition, hashes,
    # exact IDs and bounds. Keep every external transfer flag false.
    releases = parse_pack(encoded, PRINCIPAL)
    require(all(not release.external_transfer for release in releases)
            and not MemoryRepository(releases).visible(PRINCIPAL),
            "Unexpected external visibility")
    return releases


def verify_cached_sources(directory, sources, items, granted):
    # Same selected source/byte budget and full-content digest check as the
    # extraction path. File timestamps alone never establish an edition.
    names = dict.fromkeys(items[key]["source"] for key in sorted(granted))
    total_bytes = 0
    for name in names:
        path = directory / (name + ".pdf")
        require(path.resolve().parent == directory, "Source escapes reviewed directory")
        raw = read_local(path, min(MAX_SOURCE, MAX_TOTAL_SOURCE - total_bytes))
        total_bytes += len(raw)
        require(sha(raw) == sources[name]["edition"], "Wrong source edition")


EXTRACTION_PROFILE_ENV = "ECARGO_LOCAL_EXTRACTION_PROFILE"
LEGACY_EXTRACTION_PROFILE = "pypdf-6.21.4-nfkc-v1"
CANDIDATE_EXTRACTION_PROFILE = "pypdf-7.2.0-nfkc-v1"
EXTRACTION_PROFILES = {
    LEGACY_EXTRACTION_PROFILE: "6.21.4",
    CANDIDATE_EXTRACTION_PROFILE: "7.2.0",
}


def require_runtime():
    # Historical packages retain their default. The new candidate requires
    # an explicit process-local profile and a separately installed exact lock.
    profile = os.environ.get(EXTRACTION_PROFILE_ENV, LEGACY_EXTRACTION_PROFILE)
    require(version("ecargo-evidence-local") == "1.0.0+git.d2b119bb1884"
            and version("mcp") == "2.4.1"
            and EXTRACTION_PROFILES.get(profile) == pypdf.__version__,
            "Pinned local runtime and extraction profile required")
    return profile


def profiled_grants(doc):
    profile = require_runtime()
    if profile != LEGACY_EXTRACTION_PROFILE:
        return {**doc, "extraction_profile": profile}
    return doc


def grant_profile_valid(doc):
    profile = require_runtime()
    fields = {"schema", "manifest_sha256", "ids", "external_transfer"}
    if profile == LEGACY_EXTRACTION_PROFILE:
        return exact(doc, fields)
    return exact(doc, fields | {"extraction_profile"}) and doc.get("extraction_profile") == profile


def trusted_source_directory(source_directory):
    directory = Path(source_directory)
    require(directory.is_absolute() and not directory.anchor.startswith(("\\", "//"))
            and directory.is_dir() and not directory.is_symlink(),
            "Trusted source directory required")
    directory = directory.resolve()
    require(not directory.anchor.startswith(("\\", "//")),
            "Remote source directory is not accepted")
    return directory


class ReviewedManifestRepository:
    """Per-operation local grants; never an external transferable pack."""

    def __init__(self, manifest, source_directory, grants, approved_confirmation,
                 *, cache_validated=True):
        require_runtime()
        self.directory = trusted_source_directory(source_directory)
        self.manifest, self.grants = Path(manifest), Path(grants)
        raw = read_local(self.manifest, MAX_METADATA)
        require(isinstance(approved_confirmation, str)
                and hmac.compare_digest(approved_confirmation, confirmation(raw)),
                "Explicit manifest confirmation required")
        self.manifest_sha = sha(raw)
        self.sources, self.items = parse_manifest(raw)
        self.allowed = allowed_ids(self.sources, self.items)
        # Confirm every local-display eligible row before accepting the reviewed
        # manifest. A later grant operation cannot introduce a different edition.
        load_releases(self.directory, self.sources, self.items, self.allowed)
        self.capability = object()
        self.cache_validated = cache_validated
        # Only exact reviewed excerpts from the current explicit grant
        # snapshot. No full pages, PDF bytes, disk cache or other principals.
        # Replace instead of mutating a published snapshot.
        self._cache = (frozenset(), {})

    def visible(self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None):
        if principal is not self.capability:
            return ()
        validate_candidates(identifiers)
        if identifiers is not None and any(v is not None for v in (doi, isbn, item_id)):
            raise ValueError("Mixed selectors")
        try:
            require(sha(read_local(self.manifest, MAX_METADATA)) == self.manifest_sha,
                    "Reviewed manifest has changed")
            current = parse_grants(read_local(self.grants, MAX_METADATA),
                                   self.manifest_sha, self.allowed)
            snapshot = current
            cache_grants, cached = self._cache
            if cache_grants != snapshot:
                cached = {}
                self._cache = (snapshot, cached)
            # Scoped reads avoid opening unrelated source files for direct
            # fetches and explicit identifiers. Only currently granted rows
            # contribute to retrieval or citation resolution.
            if item_id is not None:
                current &= {item_id}
            if doi is not None or isbn is not None or identifiers is not None:
                current = frozenset(
                    key for key in current
                    if (doi is None or self.sources[self.items[key]["source"]]["doi"] == doi)
                    and (isbn is None or self.sources[self.items[key]["source"]]["isbn"] == isbn)
                    and (identifiers is None or bool(set(identifiers) & evidence_keys(
                        self.sources[self.items[key]["source"]]["doi"],
                        self.sources[self.items[key]["source"]]["isbn"],
                    )))
                )
            if self.cache_validated and current <= cached.keys():
                verify_cached_sources(self.directory, self.sources, self.items, current)
                groups = defaultdict(list)
                for key in sorted(current):
                    groups[self.items[key]["source"]].append(key)
                releases = tuple(cached[key] for keys in groups.values() for key in keys)
            else:
                releases = load_releases(self.directory, self.sources, self.items, current)
                if self.cache_validated:
                    # All stored items have passed the shared pack parser;
                    # only currently granted rows are retained, at most MAX_ITEMS.
                    self._cache = (snapshot, {**cached, **{
                        row.evidence.id: row for row in releases
                    }})
            return tuple(
                row.evidence for row in releases
                if (doi is None or row.evidence.doi == doi)
                and (isbn is None or row.evidence.isbn == isbn)
                and (item_id is None or row.evidence.id == item_id)
                and (identifiers is None or bool(
                    set(identifiers) & evidence_keys(row.evidence.doi, row.evidence.isbn)
                ))
            )
        except (
            ValueError, OSError, TypeError, RecursionError, UnicodeError,
            IndexError, KeyError, AttributeError, pypdf.errors.PyPdfError,
        ):
            self._cache = (frozenset(), {})
            return ()
