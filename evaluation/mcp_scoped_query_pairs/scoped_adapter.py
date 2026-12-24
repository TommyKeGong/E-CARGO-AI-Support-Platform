"""R1 research-only ranking-query normalization. Never used by the default service."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.evidence import identifiers
from app.evidence.candidate_runtime import SafeEvidenceService
from app.evidence.service import lexical
from app.evidence.sql_repository import SQLRepository
from mcp.server.mcpserver.exceptions import ToolError

# Source syntax from the actual existing K1 identifier helpers. No DOI-specific
# patterns, prewritten question cores, known-source table or family-ID lookup.
_DOI_LABEL = re.compile(r"\bDOI\s*:?\s*$", re.IGNORECASE)
_NEGATED_REFERENCE = re.compile(
    r"\b(?:do not|don't|never|not|exclude|ignore|without|rather than|instead of)\b[^.!?;\n]{0,48}$",
    re.IGNORECASE,
)
_WRAPS = {
    "(": ")",
    "[": "]",
    "{": "}",
    "<": ">",
    '"': '"',
    "'": "'",
    "“": "”",
    "‘": "’",
}
_GLUE_WORDS = {"and", "or", "vs", "versus", "doi", "isbn", "source", "citation"}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    occurrence: identifiers.Occurrence


def _wrapped_span(query, start, end):
    """Remove a clearly adjacent outer wrapper, not words or internal punctuation."""
    prefix = query[:start]
    label = _DOI_LABEL.search(prefix)
    if label:
        start = label.start()
    before = query[:start].rstrip()
    if before:
        opener = before[-1]
        close = _WRAPS.get(opener)
        if close:
            closer = re.escape(close)
            # A recognized DOI/URL token may include its closing wrapper.
            if re.search(closer + r"[.,;:?!]*$", query[start:end]):
                start = len(before) - 1
            # An ISBN token ends before its outer punctuation. Remove a clearly
            # matching closer immediately adjacent outside the selected token.
            elif query[end : end + 1] == close:
                start = len(before) - 1
                end += 1
    return start, end


def source_spans(query):
    """Mirror K1 syntax boundaries and return only actual matched spans.

    The product resolver, not this diagnostic parser, decides the allowed source.
    A mismatch in interpretation is a conservative no-op, never a new scope.
    """
    spans = []
    masked = list(query)
    for match in identifiers._URL.finditer(query):
        item = identifiers._url_doi(match[0], query[: match.start()])
        if item:
            # Query/fragment could contain other user-supplied information.
            # Conservative no-op rather than discarding that URL context.
            try:
                uri = urlsplit(match[0])
            except ValueError:
                return ()
            if uri.query or uri.fragment:
                return ()
            start, end = _wrapped_span(query, *match.span())
            spans.append(Span(start, end, item))
        masked[match.start() : match.end()] = " " * len(match[0])
    remainder = "".join(masked)
    for match in identifiers._DOI.finditer(remainder):
        item = identifiers._doi(match[0], query[: match.start()])
        start, end = _wrapped_span(query, *match.span())
        spans.append(Span(start, end, item))
        masked[match.start() : match.end()] = " " * len(match[0])
    remainder = "".join(masked)
    for match in identifiers._ISBN_LABEL.finditer(remainder):
        after = remainder[match.end() :]
        rest = after.lstrip(" :\t")
        value = identifiers._ISBN_VALUE.match(rest)
        if value is None:
            continue
        raw = value[0].rstrip(" \t-")
        start = match.start()
        end = match.end() + len(after) - len(rest) + len(raw)
        item = identifiers._isbn(raw, match[0].casefold())
        start, end = _wrapped_span(query, start, end)
        spans.append(Span(start, end, item))
    if not spans and identifiers._ISBN_WHOLE.fullmatch(query.strip()):
        raw = query.strip()
        if len(re.sub(r"[ \t-]", "", raw)) in {10, 13}:
            start = len(query) - len(query.lstrip())
            spans.append(Span(start, start + len(raw), identifiers._isbn(raw)))
    return tuple(sorted(spans, key=lambda span: span.start))


def strip_resolved(query, selected):
    """Return (ranking_string, reason). Only after successful raw scope selection."""
    if selected is None:
        return query, "unresolved"
    actual = identifiers.occurrences(query)
    spans = source_spans(query)
    if not actual or not spans or any(selected not in a.choices for a in actual):
        return query, "unsafe_span"
    if any(selected not in span.occurrence.choices for span in spans):
        return query, "unsafe_span"
    # Verify each deduplicated K1 literal was represented by an actual span.
    if {(a.kind, a.raw) for a in actual} != {
        (span.occurrence.kind, span.occurrence.raw) for span in spans
    }:
        return query, "unsafe_span"
    if any(_NEGATED_REFERENCE.search(query[: span.start]) for span in spans):
        return query, "negated_reference"
    out = []
    previous = 0
    for span in spans:
        if span.start < previous:
            return query, "unsafe_span"
        out.append(query[previous : span.start])
        # Avoid concatenating two otherwise unrelated semantic words.
        if (
            span.start > 0
            and span.end < len(query)
            and query[span.start - 1].isalnum()
            and query[span.end].isalnum()
        ):
            out.append(" ")
        previous = span.end
    out.append(query[previous:])
    stripped = "".join(out).strip()
    words = re.findall(r"[^\W_]+", stripped.casefold())
    if not words or all(w in _GLUE_WORDS for w in words):
        return query, "pure_identifier_or_empty"
    return stripped, "stripped"


class TraceRepository(SQLRepository):
    """One request's actual authorized SQL read, used only in serial fixture runs."""

    def __init__(self, engine):
        super().__init__(engine)
        self.last = None

    def visible(self, principal, **kwargs):
        rows = super().visible(principal, **kwargs)
        if kwargs.get("item_id") is None:
            self.last = rows
        return rows


class ScopedPairService(SafeEvidenceService):
    """Baseline uses real original search; candidate changes only post-scope rank query."""

    def __init__(self, repository, *, condition, **kwargs):
        super().__init__(repository, **kwargs)
        if condition not in {"raw", "stripped"}:
            raise ValueError("Unsupported diagnostic condition")
        self.condition = condition
        self.last_trace = None

    def _record(self, query, ranking_query, selected, rows, reason):
        keys = sorted(r.id for r in rows)
        self.last_trace = {
            "original_query_sha256": sha(query),
            "ranking_query_sha256": sha(ranking_query),
            "normalization": reason,
            "selected_key_sha256": None
            if selected is None
            else sha(json.dumps(selected, separators=(",", ":"))),
            "selected_type": None if selected is None else selected[0],
            "scope_count": len(keys),
            "scope_ids_sha256": sha(json.dumps(keys, separators=(",", ":"))),
            "scope_sources": sorted({r.source for r in rows}),
        }

    @staticmethod
    def _select(query, authorized):
        explicit = identifiers.occurrences(query)
        if not explicit:
            return None, authorized
        available = set().union(
            *(identifiers.evidence_keys(r.doi, r.isbn) for r in authorized)
        )
        selected = identifiers.winner(explicit, available)
        rows = (
            tuple(
                r
                for r in authorized
                if selected in identifiers.evidence_keys(r.doi, r.isbn)
            )
            if selected
            else ()
        )
        return selected, rows

    def _rank(self, principal, query, rows, explicit):
        """Same post-scope ranking, fallback, tie break and limit as EvidenceService."""
        by_id = {r.id: r for r in rows}
        if not rows:
            return {"results": []}
        rankings = [] if self.retrieval_mode == "dense" else [lexical(query, rows)]
        if self.retrieval_mode != "bm25" and self.dense is not None:
            rankings.append(list(self.dense(query, rows)))
        if self.retrieval_mode != "bm25" and self.scoped_dense is not None:
            rankings.append(list(self.scoped_dense(principal, query, rows)))
        totals = {}
        for ranking in rankings:
            for rank, key in enumerate(
                dict.fromkeys(k for k in ranking if k in by_id), 1
            ):
                totals[key] = totals.get(key, 0.0) + 1.0 / (60 + rank)
        if explicit and not totals:
            totals = dict.fromkeys(by_id, 0.0)
        winners = sorted(totals, key=lambda key: (-totals[key], key))[:5]
        return {"results": [by_id[k].listing() for k in winners]}

    def search(self, principal, query):
        self.repository.last = None
        self.last_trace = None
        if self.condition == "raw":
            # The baseline is the actual candidate service, not a reimplementation.
            try:
                out = super().search(principal, query)
                authorized = self.repository.last or ()
                selected, rows = self._select(query, authorized)
                self._record(query, query, selected, rows, "baseline_raw")
                return out
            except Exception:
                self._record(query, query, None, (), "original_error")
                raise
        try:
            if (
                not isinstance(query, str)
                or not 1 <= len(query.strip()) <= 512
                or len(query) > 512
            ):
                raise ValueError("Invalid query")
            explicit = identifiers.occurrences(query)
            if not explicit:
                out = super().search(principal, query)
                self._record(
                    query, query, None, self.repository.last or (), "no_explicit_source"
                )
                return out
            choices = identifiers.candidates(explicit)
            if not choices:
                self._record(query, query, None, (), "unresolved")
                return {"results": []}
            authorized = self.repository.visible(principal, identifiers=choices)
            selected, rows = self._select(query, authorized)
            if selected is None or not rows:
                self._record(query, query, None, (), "unresolved")
                return {"results": []}
            ranking_query, reason = strip_resolved(query, selected)
            self._record(query, ranking_query, selected, rows, reason)
            return self._rank(principal, ranking_query, rows, True)
        except identifiers.IdentifierGuidance:
            self._record(query, query, None, (), "original_error")
            raise
        except ValueError:
            self._record(query, query, None, (), "original_error")
            raise ToolError("Invalid input or unavailable") from None
        except Exception:  # noqa: BLE001 - candidate-safe generic boundary
            self._record(query, query, None, (), "original_error")
            raise ToolError("Service unavailable") from None
