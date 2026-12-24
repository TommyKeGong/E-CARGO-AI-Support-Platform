"""Bounded, local explicit-source syntax; no catalogue or resolver network calls."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

MAX_CANDIDATES = 32
MAX_IDENTIFIER_LENGTH = 256
GUIDANCE = "Use separate search and fetch calls for each explicit source identifier."

_DOI = re.compile(r"\b10\.\d{4,9}/[^\s]*", re.IGNORECASE)
_DOI_FULL = re.compile(r"10\.\d{4,9}/[^\s]+", re.IGNORECASE)
_URL = re.compile(r"https?://[^\s]+", re.IGNORECASE)
_ISBN_LABEL = re.compile(r"\bISBN(?:-1[03])?\b", re.IGNORECASE)
_ISBN_VALUE = re.compile(r"[0-9Xx][0-9Xx \t-]*")
_ISBN_WHOLE = re.compile(r"[0-9Xx][0-9Xx \t-]*")
_BAD_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
_CLOSERS = {")": "(", "]": "[", "}": "{", ">": "<"}
_QUOTES = {'"': '"', "'": "'", "”": "“", "’": "‘"}
_PUNCT = frozenset(".,;:?!")

Key = tuple[str, str]


class IdentifierGuidance(Exception):
    """Caller may split explicit sources; do not disclose authorization/existence."""


@dataclass(frozen=True)
class Occurrence:
    kind: str
    raw: str  # canonical literal identity for deduplication; never emitted
    choices: tuple[Key, ...]


def validate_candidates(candidates: tuple[Key, ...] | None) -> None:
    if candidates is None:
        return
    if not 1 <= len(candidates) <= MAX_CANDIDATES or any(
        kind not in {"doi", "isbn"}
        or not isinstance(value, str)
        or not 1 <= len(value) <= MAX_IDENTIFIER_LENGTH
        for kind, value in candidates
    ):
        raise ValueError("Invalid source selector")


def _decode(raw: str, uri: bool) -> str | None:
    if not uri:
        return raw
    if _BAD_ESCAPE.search(raw):
        return None
    try:
        return unquote(raw, errors="strict")
    except UnicodeError:
        return None


def _peelable(raw: str, decoded: str, preceding: str, *, uri: bool) -> bool:
    # An encoded terminal character belongs to the URI's literal DOI path.
    if not raw or not decoded or (uri and raw[-1] != decoded[-1]):
        return False
    tail = decoded[-1]
    if tail in _PUNCT:
        return True
    if tail in _CLOSERS:
        opener = _CLOSERS[tail]
        # Preserve balanced internal suffix punctuation.
        return decoded.count(tail) > decoded.count(opener)
    return tail in _QUOTES and preceding.endswith(_QUOTES[tail])


def _doi(raw: str, preceding: str, *, uri: bool = False) -> Occurrence:
    decoded = _decode(raw, uri)
    identity = (decoded if decoded is not None else raw).casefold()
    choices = []
    for _ in range(MAX_CANDIDATES):
        decoded = _decode(raw, uri)
        if decoded is None or not decoded.isprintable() or not _DOI_FULL.fullmatch(decoded):
            break
        canonical = decoded.casefold()
        if len(canonical) <= MAX_IDENTIFIER_LENGTH:
            choices.append(("doi", canonical))
        if not _peelable(raw, decoded, preceding, uri=uri):
            break
        raw = raw[:-1]
    else:
        raise ValueError("Source selector exceeds bounded layers")
    return Occurrence("doi", identity, tuple(choices))


def _isbn(raw: str, label: str = "") -> Occurrence:
    value = re.sub(r"[ \t-]", "", raw).upper()
    valid = False
    if re.fullmatch(r"[0-9]{9}[0-9X]", value) and label != "isbn-13":
        valid = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(value)) % 11 == 0
    elif re.fullmatch(r"(978|979)[0-9]{10}", value) and label != "isbn-10":
        valid = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(value)) % 10 == 0
    return Occurrence("isbn", value, (("isbn", value),) if valid else ())


def _url_doi(value: str, preceding: str) -> Occurrence | None:
    try:
        url = urlsplit(value)
        if url.hostname not in {"doi.org", "dx.doi.org"}:
            # Do not infer a canonical DOI from arbitrary website paths.
            return Occurrence("doi", value.casefold(), ()) if _DOI.search(value) else None
        if url.username is not None or url.password is not None or url.port is not None:
            return Occurrence("doi", value.casefold(), ())
        path = url.path.removeprefix("/")
        return _doi(path, preceding, uri=True)
    except ValueError:
        return Occurrence("doi", value.casefold(), ()) if _DOI.search(value) else None


def occurrences(query: str) -> tuple[Occurrence, ...]:
    found: list[Occurrence] = []
    masked = list(query)
    for match in _URL.finditer(query):
        item = _url_doi(match[0], query[: match.start()])
        if item:
            found.append(item)
        masked[match.start() : match.end()] = " " * len(match[0])
    remainder = "".join(masked)
    for match in _DOI.finditer(remainder):
        found.append(_doi(match[0], query[: match.start()]))
        masked[match.start() : match.end()] = " " * len(match[0])
    remainder = "".join(masked)
    for match in _ISBN_LABEL.finditer(remainder):
        after_label = remainder[match.end() :]
        rest = after_label.lstrip(" :\t")
        value = _ISBN_VALUE.match(rest)
        if (
            value is None
            and ":" not in after_label[: len(after_label) - len(rest)]
            and match[0].casefold() == "isbn"
        ):
            # Merely discussing the acronym is not a source assertion.
            continue
        raw = value[0].rstrip(" \t-") if value else ""
        if value and value.end() == len(raw) and rest[value.end() : value.end() + 1].isalnum():
            # A malformed contiguous suffix is not a valid ISBN prefix.
            found.append(Occurrence("isbn", rest[: value.end() + 1].upper(), ()))
        else:
            found.append(_isbn(raw, match[0].casefold()))
    if not found and _ISBN_WHOLE.fullmatch(query.strip()):
        raw = query.strip()
        if len(re.sub(r"[ \t-]", "", raw)) in {10, 13}:
            found.append(_isbn(raw))

    # Equivalent representations with the same literal must not broaden a stricter
    # occurrence (e.g., explicit URI-escaped punctuation vs an ambiguous bare DOI).
    unique: dict[Key, Occurrence] = {}
    for item in found:
        key = (item.kind, item.raw)
        if key in unique:
            first = unique[key]
            choices = tuple(c for c in first.choices if c in item.choices)
            unique[key] = Occurrence(item.kind, item.raw, choices)
        else:
            unique[key] = item
    return tuple(unique.values())


def candidates(items: Sequence[Occurrence]) -> tuple[Key, ...]:
    if not items:
        return ()
    if len(items) > 1:
        # Potentially distinct assertions with no common authorized interpretation
        # can be rejected without any repository access, independent of visibility.
        common = set(items[0].choices).intersection(*(set(item.choices) for item in items[1:]))
        if not common:
            raise IdentifierGuidance(GUIDANCE)
    choices = tuple(dict.fromkeys(key for item in items for key in item.choices))
    if len(choices) > MAX_CANDIDATES:
        # Do not perform unbounded comparisons or silently discard other assertions.
        if len(items) > 1:
            raise IdentifierGuidance(GUIDANCE)
        raise ValueError("Source selector exceeds bounded candidates")
    return choices


def winner(items: Sequence[Occurrence], visible: set[Key]) -> Key | None:
    resolved = [next((key for key in item.choices if key in visible), None) for item in items]
    if len(items) > 1 and (None in resolved or len(set(resolved)) != 1):
        raise IdentifierGuidance(GUIDANCE)
    return resolved[0] if resolved else None


def evidence_keys(doi: str | None, isbn: str | None) -> set[Key]:
    keys = set()
    if doi:
        keys.add(("doi", doi.casefold()))
    if isbn:
        keys.add(("isbn", re.sub(r"[\s-]", "", isbn).upper()))
    return keys
