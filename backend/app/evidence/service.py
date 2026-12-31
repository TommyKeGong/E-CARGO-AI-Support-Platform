"""Bounded, generation-free retrieval over a snapshot already scoped by caller and rights."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol
from urllib.parse import urlsplit

from .identifiers import (
    Key,
    candidates,
    evidence_keys,
    occurrences,
    validate_candidates,
    winner,
)


class SafeEvidenceError(Exception):
    """Fixed non-sensitive error safe for AI host display."""


@dataclass(frozen=True)
class Evidence:
    source: str
    edition: str
    locator: str
    title: str
    text: str
    url: str
    page: int | None = None  # physical PDF page, not printed page
    doi: str | None = None
    isbn: str | None = None

    attribution: str | None = None
    license_url: str | None = None

    def __post_init__(self) -> None:
        if not all(
            isinstance(v, str) and v.strip()
            for v in (self.source, self.edition, self.locator, self.title, self.text)
        ):
            raise ValueError("Invalid evidence")
        if len(self.text) > 3600 or len(self.title) > 240 or len(self.url) > 2048:
            raise ValueError("Evidence exceeds export bounds")
        addr = urlsplit(self.url)
        if (
            not addr.hostname
            or addr.username is not None
            or addr.password is not None
            or addr.query
            or any(c.isspace() for c in self.url)
            or not (
                addr.scheme == "https" or (addr.scheme == "http" and addr.hostname == "127.0.0.1")
            )
        ):
            raise ValueError("Invalid canonical citation URL")
        if (self.attribution is None) != (self.license_url is None):
            raise ValueError("Attribution and license URL must be provided together")
        if self.attribution is not None and (
            not self.attribution.strip() or len(self.attribution) > 512
        ):
            raise ValueError("Invalid attribution")
        if self.license_url is not None:
            license_addr = urlsplit(self.license_url)
            if (
                license_addr.scheme != "https"
                or not license_addr.hostname
                or license_addr.username is not None
                or license_addr.password is not None
                or license_addr.query
                or len(self.license_url) > 256
            ):
                raise ValueError("Invalid license URL")
        if self.page is not None and (type(self.page) is not int or self.page < 1):
            raise ValueError("Invalid physical page")
        for value in (self.edition, self.locator, self.source, self.doi, self.isbn):
            if value is not None and len(value) > 256:
                raise ValueError("Invalid provenance")

    @cached_property
    def id(self) -> str:
        # Include bibliographic metadata as well as passage material. Reuses across
        # immutable snapshots are fine; reassignment to different material is not.
        key = (
            self.source,
            self.edition,
            self.locator,
            self.title,
            self.text,
            self.page,
            self.doi,
            self.isbn,
        )
        if self.attribution is not None:
            key += (self.attribution, self.license_url, self.url)
        encoded = json.dumps(key, separators=(",", ":"), ensure_ascii=False).encode()
        return "ev1_" + hashlib.sha256(encoded).hexdigest()

    def listing(self) -> dict:
        return {"id": self.id, "title": self.title, "url": self.url}

    def document(self) -> dict:
        meta = {"edition": self.edition, "locator": self.locator}
        for name, value in (
            ("pdf_page", self.page),
            ("doi", self.doi),
            ("isbn", self.isbn),
            ("attribution", self.attribution),
            ("license_url", self.license_url),
        ):
            if value is not None:
                meta[name] = value
        return {**self.listing(), "text": self.text, "metadata": meta}


class ScopedRepository(Protocol):
    def visible(
        self,
        principal: str | None,
        *,
        doi: str | None = None,
        isbn: str | None = None,
        item_id: str | None = None,
        identifiers: tuple[Key, ...] | None = None,
    ) -> tuple[Evidence, ...]:
        """New authorized snapshot on EACH operation, including direct fetch."""


@dataclass(frozen=True)
class Release:
    """Per specific evidence ID, not a blanket approval for an entire paper."""

    evidence: Evidence
    callers: frozenset[str] = field(default_factory=frozenset)
    external_transfer: bool = False


class MemoryRepository:
    """Small in-memory reference store, not the production corpus/DB adapter."""

    def __init__(self, releases: tuple[Release, ...] = ()):
        self.replace(releases)

    def replace(self, releases: tuple[Release, ...]) -> None:
        if len({r.evidence.id for r in releases}) != len(releases):
            raise ValueError("Duplicate evidence ID")
        self._releases = tuple(releases)

    def visible(
        self,
        principal: str | None,
        *,
        doi: str | None = None,
        isbn: str | None = None,
        item_id: str | None = None,
        identifiers: tuple[Key, ...] | None = None,
    ) -> tuple[Evidence, ...]:
        validate_candidates(identifiers)
        if identifiers is not None and any(v is not None for v in (doi, isbn, item_id)):
            raise ValueError("Mixed source selectors")
        if not principal:
            return ()
        keys = set(identifiers or ())
        return tuple(
            r.evidence
            for r in self._releases
            if r.external_transfer is True
            and principal in r.callers
            and (item_id is None or item_id == r.evidence.id)
            and (doi is None or doi == (r.evidence.doi or "").casefold())
            and (isbn is None or isbn == re.sub(r"[\s-]", "", r.evidence.isbn or "").upper())
            and (identifiers is None or bool(keys & evidence_keys(r.evidence.doi, r.evidence.isbn)))
        )


def _tokens(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", s.casefold())


def lexical(query: str, rows: Sequence[Evidence]) -> list[str]:
    """BM25 over authorized items only. No hidden rows in document frequencies."""
    if not rows:
        return []
    terms = set(_tokens(query))
    texts = [Counter(_tokens(f"{r.title} {r.text} {r.doi or ''} {r.isbn or ''}")) for r in rows]
    lengths = [sum(c.values()) for c in texts]
    avg = max(1.0, sum(lengths) / len(rows))
    idfs = {
        t: math.log1p((len(rows) - df + 0.5) / (df + 0.5))
        for t in terms
        if (df := sum(t in c for c in texts))
    }
    ranked = []
    for row, freq, length in zip(rows, texts, lengths):
        score = sum(
            idf * 2.2 * freq[t] / (freq[t] + 1.2 * (0.25 + 0.75 * length / avg))
            for t, idf in idfs.items()
            if t in freq
        )
        if score:
            ranked.append((-score, row.id))
    return [i for _, i in sorted(ranked)]


# A deployment can inject its existing LOCAL embedding ranker, but must not use
# an all-corpus search here. The ranker gets only this call's authorized items.
DenseRanker = Callable[[str, Sequence[Evidence]], Sequence[str]]


class EvidenceService:
    def __init__(
        self,
        repository: ScopedRepository,
        dense: DenseRanker | None = None,
        *,
        scoped_dense: Callable[[str | None, str, Sequence[Evidence]], Sequence[str]] | None = None,
        retrieval_mode: str = "hybrid",
        lexical_ranker=None,
    ):
        # Configuration chosen by the operator for comparable evaluation; never a tool argument.
        if retrieval_mode not in {"bm25", "dense", "hybrid"} or (
            retrieval_mode == "dense" and dense is None and scoped_dense is None
        ):
            raise ValueError("Invalid retrieval mode or missing dense ranker")
        self.retrieval_mode = retrieval_mode
        self.lexical_ranker = lexical_ranker or lexical
        if dense is not None and scoped_dense is not None:
            raise ValueError("Supply only one dense ranker")
        self.scoped_dense = scoped_dense
        self.repository = repository
        self.dense = dense

    def search(self, principal: str | None, query: str) -> dict:
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 512 or len(query) > 512:
            raise ValueError("Query must contain 1 to 512 characters")
        explicit = occurrences(query)
        if explicit:
            choices = candidates(explicit)
            if not choices:
                return {"results": []}
            # One candidate-scoped authorized read; no global existence oracle and
            # no per-punctuation SQL round trips. Decode/verify before choosing a literal.
            authorized = self.repository.visible(principal, identifiers=choices)
            available = set().union(*(evidence_keys(r.doi, r.isbn) for r in authorized))
            selected = winner(explicit, available)
            rows = (
                tuple(r for r in authorized if selected in evidence_keys(r.doi, r.isbn))
                if selected
                else ()
            )
        else:
            rows = self.repository.visible(principal)
        by_id = {r.id: r for r in rows}
        if not rows:
            return {"results": []}
        rankings = [] if self.retrieval_mode == "dense" else [self.lexical_ranker(query, rows)]
        if self.retrieval_mode != "bm25" and self.dense is not None:
            rankings.append(list(self.dense(query, rows)))
        if self.retrieval_mode != "bm25" and self.scoped_dense is not None:
            rankings.append(list(self.scoped_dense(principal, query, rows)))
        totals: dict[str, float] = {}
        for ranking in rankings:
            for rank, key in enumerate(dict.fromkeys(k for k in ranking if k in by_id), 1):
                totals[key] = totals.get(key, 0.0) + 1.0 / (60 + rank)
        if explicit and not totals:
            totals = dict.fromkeys(by_id, 0.0)
        winners = sorted(totals, key=lambda key: (-totals[key], key))[:5]
        return {"results": [by_id[k].listing() for k in winners]}

    def fetch(self, principal: str | None, item_id: str) -> dict:
        if isinstance(item_id, str) and re.fullmatch(r"ev1_[0-9a-f]{64}", item_id):
            for row in self.repository.visible(principal, item_id=item_id):
                if row.id == item_id:
                    return row.document()
        raise LookupError("Evidence unavailable")
