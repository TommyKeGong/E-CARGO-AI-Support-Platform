"""Single-principal, local stdio MCP with operator-approved excerpt packs.

No database, network listener, issuer, embeddings, external calls or generation.
An invalid/missing pack is an empty snapshot; each call rereads the fixed path.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import re
import stat
from pathlib import Path
from urllib.parse import urlsplit

from .mcp_adapter import make_server
from .service import Evidence, EvidenceService, MemoryRepository, Release

FORMAT = "ecargo-stdio-pack-v1"
MAX_BYTES = 4 * 1024 * 1024
MAX_ITEMS = 500
MAX_SOURCES = 128
_SOURCE_FIELDS = {
    "source",
    "edition",
    "title",
    "url_base",
    "doi",
    "isbn",
    "attribution",
    "license_url",
    "external_transfer",
}
_ITEM_FIELDS = {
    "id",
    "source",
    "edition",
    "locator",
    "page",
    "text",
    "text_sha256",
    "external_transfer",
}
# This runtime must not be launched with database connection configuration from
# the other product. Only membership is checked; values are never read/printed.
_DB_ENV = frozenset(
    {
        "DATABASE_URL",
        "ECARGO_MCP_DATABASE_URL",
        "POSTGRES_PASSWORD",
        "POSTGRES_USER",
        "POSTGRES_DB",
        "PGHOST",
        "PGPORT",
        "PGUSER",
        "PGPASSWORD",
        "PGDATABASE",
        "PGSERVICE",
        "PGPASSFILE",
        "PGSERVICEFILE",
        "PGOPTIONS",
    }
)


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value)


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)


def _string(value, limit, multiline=False):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= limit
        and bool(value.strip())
        and not any(
            (ord(c) < 32 and (not multiline or c not in "\n\r\t"))
            or ord(c) == 127
            or 0xD800 <= ord(c) <= 0xDFFF
            for c in value
        )
    )


def _base_url(value, limit):
    if not _string(value, limit) or any(c.isspace() for c in value):
        raise ValueError("Invalid source URL")
    parsed = urlsplit(value)
    # Accessing port validates its syntax/range even when optional.
    _ = parsed.port
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Invalid source URL")
    return value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError("Unsupported JSON constant")


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)


def _read_file(path: Path):
    # Fixed operator-selected path only. Do not follow final symlink or wait on
    # an accidental named pipe on POSIX. The containing directory is trusted.
    if path.is_symlink():
        raise ValueError("Invalid pack file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as fd:
        first = os.fstat(fd.fileno())
        if (
            not stat.S_ISREG(first.st_mode)
            or first.st_size > MAX_BYTES
            or (os.name == "posix" and (first.st_uid != os.getuid() or first.st_mode & 0o022))
        ):
            raise ValueError("Invalid pack permissions or size")
        data = fd.read(MAX_BYTES + 1)
        last = os.fstat(fd.fileno())
        # Reject a torn in-place write or a replaced file during this read.
        # A caller which already received valid data cannot have it recalled.
        at_path = path.stat(follow_symlinks=False)
        if (
            len(data) != first.st_size
            or len(data) > MAX_BYTES
            or _stamp(first) != _stamp(last)
            or _stamp(last) != _stamp(at_path)
        ):
            raise ValueError("Pack changed during read")
    return data


def parse_pack(data: bytes, principal: str) -> tuple[Release, ...]:
    """Validate all fields and IDs before authorizing any row."""
    if not _id(principal) or not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("Invalid local evidence pack")
    doc = json.loads(
        data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_constant
    )
    if (
        not isinstance(doc, dict)
        or set(doc) != {"schema", "principal", "sources", "items"}
        or doc["schema"] != FORMAT
        or doc["principal"] != principal
        or not isinstance(doc["sources"], list)
        or len(doc["sources"]) > MAX_SOURCES
        or not isinstance(doc["items"], list)
        or len(doc["items"]) > MAX_ITEMS
    ):
        raise ValueError("Invalid local evidence pack")
    sources = {}
    for entry in doc["sources"]:
        if (
            not isinstance(entry, dict)
            or set(entry) != _SOURCE_FIELDS
            or not _id(entry["source"])
            or not _digest(entry["edition"])
            or not _string(entry["title"], 240)
            or not _string(entry["attribution"], 512)
            or type(entry["external_transfer"]) is not bool
            or (
                entry["doi"] is not None
                and (
                    not _string(entry["doi"], 256)
                    or entry["doi"] != entry["doi"].casefold()
                    or not re.fullmatch(r"10\.\d{4,9}/[^\s]+", entry["doi"])
                )
            )
            or (
                entry["isbn"] is not None
                and (
                    not isinstance(entry["isbn"], str)
                    or not re.fullmatch(r"(?:[0-9]{9}[0-9X]|[0-9]{13})", entry["isbn"])
                )
            )
            or entry["source"] in sources
        ):
            raise ValueError("Invalid registered source")
        _base_url(entry["url_base"], 2030)
        _base_url(entry["license_url"], 256)
        sources[entry["source"]] = entry
    output = []
    known = set()
    for item in doc["items"]:
        if (
            not isinstance(item, dict)
            or set(item) != _ITEM_FIELDS
            or not isinstance(item["id"], str)
            or not re.fullmatch(r"ev1_[0-9a-f]{64}", item["id"])
            or not _id(item["source"])
            or item["source"] not in sources
            or not _digest(item["edition"])
            or not _string(item["locator"], 256)
            or type(item["page"]) is not int
            or not 1 <= item["page"] <= 100_000
            or not _string(item["text"], 3600, multiline=True)
            or not _digest(item["text_sha256"])
            or type(item["external_transfer"]) is not bool
            or item["id"] in known
        ):
            raise ValueError("Invalid evidence record")
        source = sources[item["source"]]
        if (
            item["edition"] != source["edition"]
            or hashlib.sha256(item["text"].encode()).hexdigest() != item["text_sha256"]
        ):
            raise ValueError("Invalid evidence version or hash")
        evidence = Evidence(
            item["source"],
            item["edition"],
            item["locator"],
            source["title"],
            item["text"],
            f"{source['url_base']}#page={item['page']}",
            item["page"],
            source["doi"],
            source["isbn"],
            source["attribution"],
            source["license_url"],
        )
        if evidence.id != item["id"]:
            raise ValueError("Invalid evidence identity")
        known.add(item["id"])
        output.append(
            Release(
                evidence,
                frozenset({principal}),
                source["external_transfer"] and item["external_transfer"],
            )
        )
    return tuple(output)


class PackRepository:
    """A fresh file-backed authorization snapshot per operation."""

    def __init__(self, path: Path | None, principal: str | None):
        if (path is None) != (principal is None) or (principal is not None and not _id(principal)):
            raise ValueError("Invalid local evidence binding")
        if path is not None and not path.is_absolute():
            raise ValueError("Absolute operator path required")
        self.path, self.principal = path, principal

    def visible(self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None):
        if self.path is None or not principal or principal != self.principal:
            return ()
        try:
            releases = parse_pack(_read_file(self.path), principal)
            return MemoryRepository(releases).visible(
                principal, doi=doi, isbn=isbn, item_id=item_id, identifiers=identifiers
            )
        except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
            return ()


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Local evidence configuration unavailable.\n")


def main():
    parser = _Parser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--principal")
    args = parser.parse_args()
    # Stdout is exclusively the SDK protocol. Do not log request/pack data.
    logging.disable(logging.CRITICAL)
    try:
        if any(name in os.environ for name in _DB_ENV):
            raise ValueError("Database-configured environment refused")
        repo = PackRepository(args.pack, args.principal)
        srv = make_server(EvidenceService(repo, retrieval_mode="bm25"), lambda: args.principal)
        asyncio.run(srv.run_stdio_async())
    except KeyboardInterrupt:
        return
    except Exception:
        parser.exit(1, "Local evidence service unavailable.\n")


if __name__ == "__main__":
    main()
