"""Optional separately approved bibliography view, never a corpus inventory.

Every read rereads the operator manifest and checks each immutable anchor with
the existing fresh scoped fetch service. No lookup/ranking/network/cache.
"""

from __future__ import annotations

import json
import os
import re
import stat
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .identifiers import evidence_keys, occurrences
from .operator_input import exact_dict, hexhash, unique_pairs

URI = "ecargo://available-sources"
MAX_ROWS = 64
MAX_PER_CONTEXT = 16
MAX_FILE = 65536
_LEGACY_CONTEXT = object()


class CatalogUnavailable(Exception):
    pass


def _stamp(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_mode,
        info.st_uid,
    )


def _invalid_constant(_):
    raise ValueError("Nonfinite value")


def _private_manifest(path: Path):
    # Same stable-read strategy as stdio packs, but catalog files require
    # stronger private modes. Do not follow a final symlink or wait on a pipe.
    if path.is_symlink():
        raise ValueError("Invalid private catalog file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        first = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(first.st_mode)
            or first.st_size > MAX_FILE
            or (os.name == "posix" and (first.st_uid != os.getuid() or first.st_mode & 0o077))
        ):
            raise ValueError("Invalid private catalog file")
        data = stream.read(MAX_FILE + 1)
        last = os.fstat(stream.fileno())
        at_path = path.stat(follow_symlinks=False)
        if (
            len(data) != first.st_size
            or len(data) > MAX_FILE
            or not stat.S_ISREG(at_path.st_mode)
            or _stamp(first) != _stamp(last)
            or _stamp(last) != _stamp(at_path)
        ):
            raise ValueError("Catalog changed during read")
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique_pairs,
        parse_constant=_invalid_constant,
    )


def _binding(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and value != "*"
        and value.isprintable()
        and all(33 <= ord(c) != 127 and not c.isspace() for c in value)
    )


def _identifier(row):
    doi, isbn = row["doi"], row["isbn"]
    if (doi is None) == (isbn is None):
        raise ValueError("Explicit DOI or ISBN required")
    if doi is not None:
        if (
            not isinstance(doi, str)
            or not re.fullmatch(r"10\.\d{4,9}/[^\s]+", doi)
            or not doi.isprintable()
            or len(doi) > 256
        ):
            raise ValueError("Invalid identifier")
        return ("doi", doi.casefold())
    if not isinstance(isbn, str) or not re.fullmatch(r"[0-9]{9}[0-9X]|(?:978|979)[0-9]{10}", isbn):
        raise ValueError("Invalid identifier")
    found = occurrences("ISBN " + isbn)
    if len(found) != 1 or ("isbn", isbn) not in found[0].choices:
        raise ValueError("Invalid identifier")
    return ("isbn", isbn)


class AvailableSources:
    def __init__(self, manifest: Path, resource: str, issuer: str, clients: frozenset[str]):
        self.manifest, self.resource, self.issuer, self.clients = (
            manifest,
            resource,
            issuer,
            clients,
        )

    def _snapshot(self):
        snapshot = _private_manifest(self.manifest)
        exact_dict(snapshot, "resource issuer rows")
        if snapshot["resource"] != self.resource or snapshot["issuer"] != self.issuer:
            raise ValueError("Wrong catalog binding")
        rows = snapshot["rows"]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError("Invalid catalog size")
        contexts = Counter()
        seen = set()
        for row in rows:
            exact_dict(
                row,
                "client_id principal anchor_id edition excerpt_sha256 title doi isbn "
                "current expires_at permission",
            )
            if (
                not _binding(row["client_id"])
                or row["client_id"] not in self.clients
                or not _binding(row["principal"])
                or not isinstance(row["anchor_id"], str)
                or not re.fullmatch(r"ev1_[0-9a-f]{64}", row["anchor_id"])
                or not isinstance(row["title"], str)
                or not 1 <= len(row["title"]) <= 240
                or not row["title"].strip()
                or not row["title"].isprintable()
                or type(row["current"]) is not bool
                or type(row["expires_at"]) is not int
                or row["expires_at"] <= 0
                or row["permission"] != "explicit-bibliographic-list"
            ):
                raise ValueError("Invalid catalog row")
            hexhash(row["edition"])
            hexhash(row["excerpt_sha256"])
            key = _identifier(row)
            context = (row["client_id"], row["principal"])
            contexts[context] += 1
            if contexts[context] > MAX_PER_CONTEXT or (context, key) in seen:
                raise ValueError("Duplicate or oversized catalog context")
            seen.add((context, key))
        return rows

    def ready(self):
        self._snapshot()

    def read(self, service, principal, client_id, resource, *, access_context=_LEGACY_CONTEXT):
        empty = {"sources": []}
        if (
            access_context is None
            or resource != self.resource
            or client_id not in self.clients
            or not _binding(principal)
        ):
            return empty
        try:
            rows = self._snapshot()
            now = int(time.time())
            cards = []
            for row in rows:
                if (
                    row["client_id"] != client_id
                    or row["principal"] != principal
                    or not row["current"]
                    or row["expires_at"] <= now
                ):
                    continue
                try:
                    fetch_context = (
                        principal if access_context is _LEGACY_CONTEXT else access_context
                    )
                    doc = service.fetch(fetch_context, row["anchor_id"])
                except LookupError:
                    continue
                # Fetch confirms current grant/external-transfer and immutable evidence
                # identity through SQLRepository. Compare against separately approved card.
                metadata = doc["metadata"]
                if (
                    doc["id"] != row["anchor_id"]
                    or doc["title"] != row["title"]
                    or metadata["edition"] != row["edition"]
                    or sha256(doc["text"].encode()).hexdigest() != row["excerpt_sha256"]
                    or _identifier(row)
                    not in evidence_keys(metadata.get("doi"), metadata.get("isbn"))
                ):
                    continue
                card = {"title": row["title"], "edition": row["edition"], "current": True}
                if row["doi"] is not None:
                    card["doi"] = row["doi"]
                else:
                    card["isbn"] = row["isbn"]
                cards.append(card)
            return {"sources": cards}
        except Exception:  # noqa: BLE001 - fail closed on any service or input fault
            # Operational failure is not a scoped empty catalog. No partial
            # inventory or driver/filesystem detail may escape.
            raise CatalogUnavailable("Available sources unavailable") from None
