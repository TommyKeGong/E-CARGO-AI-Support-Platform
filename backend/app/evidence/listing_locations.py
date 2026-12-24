"""Optional private reviewed listing positions, not a search or fetch authorization."""

from __future__ import annotations

import json
import os
import re
import stat
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

from sqlalchemy import and_, or_, select
from sqlalchemy.engine import Engine

from .operator_input import exact_dict, hexhash, unique_pairs
from .recipient_access import (
    RecipientContext,
    RecipientSQLRepository,
    bindings,
    recipient_permitted_select,
)
from .service import Evidence
from .sql_repository import decoded, exports, papers

META_KEY = "dev.kegong.ecargo/locations"
MAX_ROWS = 256
MAX_PER_CONTEXT = 128
MAX_FILE = 262144
PERMISSION = "explicit-listing-location"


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


def _nonfinite(_):
    raise ValueError("Invalid metadata manifest")


def _private_manifest(path: Path):
    # Owner-controlled local snapshot. Never follow final symlinks, wait on FIFOs,
    # or retain a previously parsed manifest after revocation/damage.
    if path.is_symlink():
        raise ValueError("Invalid location manifest")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        first = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(first.st_mode)
            or first.st_size > MAX_FILE
            or (os.name == "posix" and (first.st_uid != os.getuid() or first.st_mode & 0o077))
        ):
            raise ValueError("Invalid location manifest")
        raw = handle.read(MAX_FILE + 1)
        last = os.fstat(handle.fileno())
        at_path = path.stat(follow_symlinks=False)
        if (
            len(raw) != first.st_size
            or len(raw) > MAX_FILE
            or not stat.S_ISREG(at_path.st_mode)
            or _stamp(first) != _stamp(last)
            or _stamp(last) != _stamp(at_path)
        ):
            raise ValueError("Location manifest changed")
    return json.loads(
        raw.decode("utf-8"), object_pairs_hook=unique_pairs, parse_constant=_nonfinite
    )


def _identity(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and value != "*"
        and value.isprintable()
        and not any(c.isspace() for c in value)
    )


def _position(row):
    page, start, end = row["physical_pdf_page"], row["start"], row["end"]
    if (
        any(type(v) is not int for v in (page, start, end))
        or not 1 <= page <= 100000
        or not 0 <= start < end <= 2_000_000
        or end - start > 3600
        or row["locator"] != f"p{page}:{start}-{end}"
    ):
        raise ValueError("Only a reviewed normalized physical page range is supported")
    return page, start, end


def _matches_position(row, item: Evidence, page_count: int):
    # Compare actual authorized immutable content and locator, not an owner
    # supplied range alone. A locator may be opaque or nonnumeric; never echo it.
    page, start, end = _position(row)
    return (
        type(page_count) is int
        and page <= page_count
        and item.id == row["item_id"]
        and item.edition == row["edition"]
        and item.page == page
        and item.locator == row["locator"]
        and len(item.text) == end - start
        and sha256(item.text.encode()).hexdigest() == row["excerpt_sha256"]
    )


class ListingLocations:
    """Private, exact per-recipient manifest; not an inventory and no evidence disclosure."""

    def __init__(self, manifest: Path, resource: str, issuer: str, clients: frozenset[str]):
        self.manifest, self.resource, self.issuer, self.clients = (
            manifest,
            resource,
            issuer,
            clients,
        )

    def _snapshot(self):
        root = _private_manifest(self.manifest)
        exact_dict(root, "profile resource issuer rows")
        if (
            root["profile"] != "listing-locations-v1"
            or root["resource"] != self.resource
            or root["issuer"] != self.issuer
        ):
            raise ValueError("Wrong location manifest binding")
        rows = root["rows"]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError("Invalid location manifest size")
        seen = set()
        counts = Counter()
        for row in rows:
            exact_dict(
                row,
                "client_id principal binding_id recipient_id item_id edition excerpt_sha256 "
                "locator physical_pdf_page start end current expires_at permission review_sha256",
            )
            if (
                not _identity(row["client_id"])
                or row["client_id"] not in self.clients
                or not _identity(row["principal"])
                or not _identity(row["recipient_id"])
                or not isinstance(row["item_id"], str)
                or not re.fullmatch(r"ev1_[0-9a-f]{64}", row["item_id"])
                or row["permission"] != PERMISSION
                or type(row["current"]) is not bool
                or type(row["expires_at"]) is not int
                or row["expires_at"] <= 0
                or hexhash(row["review_sha256"]) == "0" * 64
            ):
                raise ValueError("Invalid location manifest row")
            hexhash(row["binding_id"])
            hexhash(row["edition"])
            hexhash(row["excerpt_sha256"])
            _position(row)
            context = (row["client_id"], row["principal"])
            key = (*context, row["item_id"])
            counts[context] += 1
            if key in seen or counts[context] > MAX_PER_CONTEXT:
                raise ValueError("Duplicate or oversized location context")
            seen.add(key)
        return rows

    def ready(self):
        self._snapshot()

    def read(self, repository, context, result):
        """After an independently successful base search, recheck returned IDs in one fresh U1 read.

        Missing, expired, stale or unapproved position entries are omitted. The
        original list is not altered, and malformed metadata never becomes a
        positive existence signal. The caller handles failures without metadata.
        """
        if (
            not isinstance(repository, RecipientSQLRepository)
            or not isinstance(context, RecipientContext)
            or context.issuer != self.issuer
            or context.audience != self.resource
            or context.client_id not in self.clients
        ):
            return []
        listings = result["results"]
        if not isinstance(listings, list) or len(listings) > 5:
            raise ValueError("Invalid listing result")
        ids = {item["id"] for item in listings}
        if len(ids) != len(listings):
            raise ValueError("Invalid listing identity")
        now = int(time.time())
        rows = {
            row["item_id"]: row
            for row in self._snapshot()
            if row["client_id"] == context.client_id
            and row["principal"] == context.principal
            and row["current"]
            and row["expires_at"] > now
            and row["item_id"] in ids
        }
        if not rows:
            return []
        current = self._current(repository.engine, context, rows)
        # Re-read exact manifest after the DB query; if review was withdrawn or
        # changed concurrently, do not publish stale location metadata.
        now = int(time.time())
        latest = {
            row["item_id"]: row
            for row in self._snapshot()
            if row["client_id"] == context.client_id
            and row["principal"] == context.principal
            and row["current"]
            and row["expires_at"] > now
            and row["item_id"] in rows
        }
        locations = []
        for listing in listings:
            key = listing["id"]
            approved = rows.get(key)
            matched = current.get(key)
            if not approved or latest.get(key) != approved or not matched:
                continue
            item, page_count = matched
            if item.listing() != listing or not _matches_position(approved, item, page_count):
                continue
            locations.append(
                {
                    "id": key,
                    "physical_pdf_page": approved["physical_pdf_page"],
                    "start": approved["start"],
                    "end": approved["end"],
                }
            )
        return locations

    @staticmethod
    def _current(engine: Engine, context: RecipientContext, rows):
        # The ordinary U1 predicate enforces fresh personal grant, recipient
        # binding, transfer, version and excerpt digest. Intersect the unique
        # live binding with the explicitly reviewed location recipient too.
        b, r = bindings.c, exports.c
        predicates = []
        for key, row in rows.items():
            binding_exists = (
                select(1)
                .select_from(bindings)
                .where(
                    b.binding_id == row["binding_id"],
                    b.recipient_id == row["recipient_id"],
                    b.issuer == context.issuer,
                    b.audience == context.audience,
                    b.client_id == context.client_id,
                )
                .exists()
            )
            predicates.append(and_(r.item_id == key, binding_exists))
        stmt = (
            recipient_permitted_select(context)
            .where(or_(*predicates))
            .add_columns(papers.c.page_count.label("location_page_count"))
        )
        with engine.connect() as conn:
            records = conn.execute(stmt.limit(6)).mappings().all()
        if len(records) > 5:
            raise ValueError("Unexpected location recheck count")
        current = {}
        for record in records:
            item = decoded(record)
            if item is not None:
                if item.id in current:
                    raise ValueError("Duplicate rechecked evidence")
                current[item.id] = (item, record["location_page_count"])
        return current
