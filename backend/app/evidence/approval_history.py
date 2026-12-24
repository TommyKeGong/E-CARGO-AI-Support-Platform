"""Metadata-only audited retirement history for reviewed exact-location scope."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from sqlalchemy import select

from .operator_input import hexhash, sha, token


def audit_fingerprints(conn, events_table, dead):
    """All current item/grant tombstones must refer to one committed add receipt."""
    known = {}
    records = conn.execute(select(events_table.c.receipt).limit(10001)).scalars().all()
    if len(records) > 10000:
        raise ValueError("Reviewed history capacity exceeded")
    for record in records:
        diff = json.loads(record)["diff"]
        if not isinstance(diff["add"], list):
            raise ValueError("Invalid audited addition history")
        for addition in diff["add"]:
            item = token(addition["item_id"], r"ev1_[a-f0-9]{64}")
            fingerprint = {
                "source": addition["source"],
                "edition": hexhash(addition["edition"]),
                "location": addition["location"],
                "text_sha256": hexhash(addition["text_sha256"]),
                "callers": addition["callers"],
            }
            if (
                item in known
                or not isinstance(fingerprint["source"], str)
                or not isinstance(fingerprint["location"], str)
                or not isinstance(fingerprint["callers"], list)
            ):
                raise ValueError("Ambiguous historical release")
            known[item] = fingerprint
    retired = {key for kind, key in dead if kind == "item"}
    withdrawn = {tuple(key.split("|", 1)) for kind, key in dead if kind == "grant"}
    if (
        any(len(pair) != 2 for pair in withdrawn)
        or not (retired | {pair[1] for pair in withdrawn}) <= known.keys()
    ):
        raise ValueError("Missing audited withdrawn release")
    locations = {key for kind, key in dead if kind == "location"}
    expected = {
        known[item]["source"] + "|" + known[item]["edition"] + "|" + known[item]["location"]
        for item in retired
    }
    if locations != expected:
        raise ValueError("Historical item/location tombstones disagree")
    for caller, item in withdrawn:
        if caller not in known[item]["callers"]:
            raise ValueError("Historical grant identity mismatch")
    return known


def scope_key(record):
    return (record["source"], record["edition"])


def exact_location(locator):
    match = re.fullmatch(r"p([1-9]\d*):(\d+)-(\d+)", locator)
    if not match:
        raise ValueError("Cannot prove exact physical page interval")
    page, lo, hi = map(int, match.groups())
    if not 0 <= lo < hi or hi - lo > 3600:
        raise ValueError("Invalid historical physical page interval")
    return page, lo, hi


def overlap(a, b):
    pa, lo, hi = exact_location(a)
    pb, left, right = exact_location(b)
    return pa == pb and lo < right and left < hi


@dataclass
class ScanBudget:
    """Whole operator operation, scoped to audited same-source/edition histories."""

    windows_left: int = 100_000
    characters_left: int = 24_000_000

    def consume(self, windows, characters):
        if windows > self.windows_left or characters > self.characters_left:
            raise ValueError("Exact withdrawal comparison budget exceeds safe limit")
        self.windows_left -= windows
        self.characters_left -= characters


def includes_withdrawn(body, old_rows, budget):
    """Detect complete exact old normalized prose inside a broader disjoint span.

    Group audited old digests by normalized interval length. Bound max span,
    distinct lengths and aggregate operation hash work. No old body retained;
    cannot detect semantic or shorter repeated fragments in distinct intervals.
    """
    if len(body) > 3600 or len(old_rows) > 512:
        raise ValueError("Withdrawal comparison exceeds span/history bound")
    if not old_rows:
        return False
    grouped = {}
    for old in old_rows:
        _, lo, hi = exact_location(old["location"])
        grouped.setdefault(hi - lo, set()).add(old["text_sha256"])
    if len(grouped) > 32:
        raise ValueError("Too many distinct withdrawn interval lengths")
    if sha(body.encode()) in grouped.get(len(body), ()):
        return True
    work = {length: len(body) - length + 1 for length in grouped if length < len(body)}
    budget.consume(sum(work.values()), sum(length * windows for length, windows in work.items()))
    return any(
        sha(body[i : i + length].encode()) in grouped[length]
        for length, windows in work.items()
        for i in range(windows)
    )


def reject_duplicate_withdrawn(edit, known, dead, retire, revoke, budget):
    """A different location/ID cannot reissue exact withdrawn normalized text."""
    e = edit.evidence
    match = (e.source, e.edition)
    retired = {key for kind, key in dead if kind == "item"} | set(retire)
    withdrawn = {tuple(key.split("|", 1)) for kind, key in dead if kind == "grant"} | set(revoke)
    checks = []
    for item in retired:
        old = known.get(item)
        if old is None:
            raise ValueError("Missing history for planned retirement")
        if scope_key(old) == match:
            checks.append(old)
    for caller, item in withdrawn:
        old = known.get(item)
        if old is None:
            raise ValueError("Missing history for planned revocation")
        if caller in edit.callers and scope_key(old) == match:
            checks.append(old)
    if len(checks) > 512:
        raise ValueError("Reviewed duplicate-history scan exceeds safe bound")
    if includes_withdrawn(e.text, checks, budget):
        raise ValueError("Identical or embedded complete withdrawn content")
