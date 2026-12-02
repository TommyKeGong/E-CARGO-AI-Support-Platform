"""Small, deterministic retrieval experiments isolated from the live RAG path."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    name: str
    confidence: float


_INTENT_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "publication",
        (
            "which papers",
            "papers discuss",
            "which publications",
            "paper title",
            "who authored",
            "publication",
        ),
    ),
    ("comparison", ("compare", "difference", "differ", "versus", " vs ", "compared with")),
    (
        "experiment",
        (
            "experiment",
            "experimental result",
            "evaluation result",
            "performance",
            "accuracy",
            "dataset",
            "participants",
            "benchmark result",
        ),
    ),
    (
        "algorithm",
        ("algorithm", "pseudocode", "procedure", "steps", "heuristic", "simulated annealing"),
    ),
    (
        "mathematical",
        (
            "equation",
            "formula",
            "constraint",
            "objective",
            "how many",
            "allocation model",
            "optimization model",
            "mathematical model",
        ),
    ),
    ("definition", ("what is", "what does", "define", "definition", "meaning of")),
)


def classify_intent(query: str) -> Intent:
    """Return one conservative lexical intent; ambiguous queries fall back to general."""
    normalized = f" {query.casefold()} "
    matches: list[tuple[int, str]] = []
    for name, cues in _INTENT_CUES:
        count = sum(1 for cue in cues if cue in normalized)
        if count:
            matches.append((count, name))
    if not matches:
        return Intent("general", 0.0)
    matches.sort(reverse=True)
    if len(matches) > 1 and matches[0][0] == matches[1][0]:
        return Intent("general", 0.0)
    return Intent(matches[0][1], min(1.0, 0.55 + 0.2 * matches[0][0]))


_DOMAIN_EXPANSIONS: tuple[tuple[str, str, str | None], ...] = (
    ("GMRA", "group multi-role assignment", r"\b(?:group|role|assignment|E-CARGO|RBC)\b"),
    ("GRA", "group role assignment", r"\b(?:group|role|assignment|E-CARGO|RBC)\b"),
    ("RBC", "role-based collaboration", r"\b(?:role|collaboration|E-CARGO|GRA|GMRA)\b"),
    ("E-CARGO", "environments classes agents roles groups objects", None),
    ("group multi-role assignment", "GMRA", None),
    ("group role assignment", "GRA", None),
    ("role-based collaboration", "RBC", None),
)


def expand_domain_query(query: str, *, max_expansions: int = 2) -> str:
    """Append only verified acronym/full-form equivalents, preserving GRA/GMRA distinctions."""
    if max_expansions < 0:
        raise ValueError("max_expansions must not be negative")
    if not query.strip() or max_expansions == 0:
        return query
    additions: list[str] = []
    for alias, expansion, context in _DOMAIN_EXPANSIONS:
        if not re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", query, re.IGNORECASE):
            continue
        if context and not re.search(context, query, re.IGNORECASE):
            continue
        if re.search(rf"(?<!\w){re.escape(expansion)}(?!\w)", query, re.IGNORECASE):
            continue
        if expansion.casefold() not in {item.casefold() for item in additions}:
            additions.append(expansion)
        if len(additions) >= max_expansions:
            break
    if not additions:
        return query
    return f"{query.strip()} {' '.join(additions)}"


_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "can",
    "does",
    "do",
    "for",
    "from",
    "how",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "which",
    "who",
    "with",
}
_TECHNICAL_PHRASES = (
    "e-cargo",
    "role-based collaboration",
    "group role assignment",
    "group multi-role assignment",
    "computational thinking",
    "genetic algorithm",
    "integer programming",
    "linear programming",
    "simulated annealing",
    "production scheduling",
    "job scheduling",
    "role assignment",
)


def phrase_match_score(query: str, text: str) -> float:
    """Bounded lexical feature in [0, 1]; this is a rank signal, not relevance confidence."""
    q = query.casefold()
    body = text.casefold()
    technical = [phrase for phrase in _TECHNICAL_PHRASES if phrase in q]
    phrase_coverage = (
        sum(phrase in body for phrase in technical) / len(technical) if technical else 0.0
    )
    tokens = [
        token for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", q) if token not in _STOP_WORDS
    ]
    unique_tokens = list(dict.fromkeys(tokens))
    if not unique_tokens:
        return phrase_coverage
    normalized_body = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", body)
    body_tokens = set(normalized_body)
    token_coverage = sum(token in body_tokens for token in unique_tokens) / len(unique_tokens)
    bigrams = list(zip(unique_tokens, unique_tokens[1:]))
    body_bigrams = set(zip(normalized_body, normalized_body[1:]))
    bigram_coverage = (
        sum(pair in body_bigrams for pair in bigrams) / len(bigrams) if bigrams else 0.0
    )
    lexical = 0.55 * token_coverage + 0.45 * bigram_coverage
    if technical:
        return 0.65 * phrase_coverage + 0.35 * lexical
    return lexical


def reciprocal_rank_fusion(rankings: Sequence[Sequence[str]], *, k: int = 60) -> list[str]:
    """Fuse identifier rankings using RRF; raw dense and lexical scores are never mixed."""
    if k < 1:
        raise ValueError("k must be positive")
    scores: dict[str, float] = {}
    first_seen: dict[str, int] = {}
    sequence = 0
    for ranking in rankings:
        seen_in_ranking: set[str] = set()
        for rank, identifier in enumerate(ranking, start=1):
            if identifier in seen_in_ranking:
                continue
            seen_in_ranking.add(identifier)
            scores[identifier] = scores.get(identifier, 0.0) + 1.0 / (k + rank)
            first_seen.setdefault(identifier, sequence)
            sequence += 1
    return sorted(scores, key=lambda identifier: (-scores[identifier], first_seen[identifier]))


def diversify_by_source(identifiers: Sequence[str], source_by_id: dict[str, str]) -> list[str]:
    """Round-robin sources while preserving order within each source."""
    buckets: dict[str, list[str]] = {}
    for identifier in identifiers:
        buckets.setdefault(source_by_id.get(identifier, identifier), []).append(identifier)
    diversified: list[str] = []
    while any(buckets.values()):
        for values in buckets.values():
            if values:
                diversified.append(values.pop(0))
    return diversified


def binary_rank_metrics(
    ranked_ids: Sequence[str], relevant_ids: Iterable[str], *, cutoff: int
) -> dict[str, float]:
    """Binary chunk retrieval metrics for a single query (labels may still be provisional)."""
    relevant = set(relevant_ids)
    if not relevant:
        return {"recall": 0.0, "reciprocal_rank": 0.0, "ndcg": 0.0}
    hits = [1 if identifier in relevant else 0 for identifier in ranked_ids[:cutoff]]
    recall = sum(hits) / len(relevant)
    first = next((rank for rank, hit in enumerate(hits, 1) if hit), None)
    reciprocal_rank = 1.0 / first if first else 0.0
    dcg = sum(hit / math.log2(rank + 1) for rank, hit in enumerate(hits, 1))
    ideal_count = min(len(relevant), cutoff)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    return {
        "recall": recall,
        "reciprocal_rank": reciprocal_rank,
        "ndcg": dcg / ideal if ideal else 0.0,
    }
