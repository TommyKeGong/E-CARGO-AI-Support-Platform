"""Explicit evaluation-only depth copy of production ranking, no dynamic execution."""

from __future__ import annotations

import ast
import hashlib
import inspect
import textwrap

from app.evidence.identifiers import candidates, evidence_keys, occurrences, winner
from app.evidence.protected import READ_SCOPE
from app.evidence.service import EvidenceService, lexical

SEARCH_SOURCE_SHA = "bab7b8ea57678acbd2e4808386c16d65b4a8ec35fb3c588b5882b9ab2b09f695"
DEPTHS = (5, 10, 20)


def rank_depth(self, principal: str | None, query: str) -> dict:
    if (
        not isinstance(query, str)
        or not 1 <= len(query.strip()) <= 512
        or len(query) > 512
    ):
        raise ValueError("Query must contain 1 to 512 characters")
    explicit = occurrences(query)
    if explicit:
        choices = candidates(explicit)
        if not choices:
            return {"results": []}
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
    rankings = [] if self.retrieval_mode == "dense" else [lexical(query, rows)]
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
    winners = sorted(totals, key=lambda key: (-totals[key], key))[:20]
    return {"results": [by_id[k].listing() for k in winners]}


def _source(fn):
    return inspect.getsource(fn)


def validate_rank_copy():
    """Fail before ranking if production differs from the pinned exact method."""
    prod = _source(EvidenceService.search)
    if hashlib.sha256(prod.encode()).hexdigest() != SEARCH_SOURCE_SHA:
        raise ValueError("Production search source pin changed")
    original = ast.parse(textwrap.dedent(prod))
    candidate = ast.parse(textwrap.dedent(_source(rank_depth)))
    fn = candidate.body[0]
    if not isinstance(fn, ast.FunctionDef) or fn.name != "rank_depth":
        raise ValueError("Unexpected diagnostic source")
    fn.name = "search"
    found = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and any(
            isinstance(x, ast.Name) and x.id == "winners" for x in node.targets
        ):
            if (
                not isinstance(node.value, ast.Subscript)
                or not isinstance(node.value.slice, ast.Slice)
                or node.value.slice.lower is not None
                or node.value.slice.step is not None
                or not isinstance(node.value.slice.upper, ast.Constant)
                or node.value.slice.upper.value != 20
            ):
                raise ValueError(
                    "Diagnostic limit not the final/top-level ranking slice"
                )
            found.append(node.value.slice.upper)
    if len(found) != 1:
        raise ValueError("Unexpected diagnostic winners count")
    found[0].value = 5
    if ast.dump(original, include_attributes=False) != ast.dump(
        candidate, include_attributes=False
    ):
        raise ValueError("Diagnostic AST diverges beyond final slice")
    return SEARCH_SOURCE_SHA


async def _authorized(verifier, bearer):
    verified = await verifier.verify_token(bearer)
    if (
        verified is None
        or READ_SCOPE not in verified.scopes
        or verified.resource != verifier.policy.resource
    ):
        raise PermissionError("Diagnostic authorization unavailable")
    principal = (verified.claims or {}).get("evidence_principal")
    if not isinstance(principal, str) or not principal:
        raise PermissionError("Diagnostic principal unavailable")
    return principal


async def diagnostic_candidates(service, verifier, bearer, query):
    """One internal ranking, prefixes only; fresh identity and every winner rechecked."""
    validate_rank_copy()
    principal = await _authorized(verifier, bearer)
    listings = rank_depth(service, principal, query)["results"]
    ids = [row["id"] for row in listings]
    if len(ids) != len(set(ids)) or len(ids) > 20:
        raise ValueError("Invalid diagnostic candidate ranking")
    # Fail closed on change; no refill or partial exposure.
    for listing in listings:
        rows = service.repository.visible(principal, item_id=listing["id"])
        if (
            len(rows) != 1
            or rows[0].id != listing["id"]
            or rows[0].listing() != listing
        ):
            raise PermissionError("Diagnostic candidate unavailable")
    if await _authorized(verifier, bearer) != principal:
        raise PermissionError("Diagnostic principal changed")
    return {str(depth): ids[:depth] for depth in DEPTHS}, len(ids)
