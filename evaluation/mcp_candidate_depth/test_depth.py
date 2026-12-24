"""Lightweight depth AST/authorization/loader tests; no encoder simulation."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release
from diagnostic import diagnostic_candidates, rank_depth, validate_rank_copy
from run import load_queries, sha


def service():
    items = []
    for i in range(25):
        item = Evidence(
            "fictional",
            "version",
            f"loc-{i}",
            "Fictional common fixture",
            f"Invented project assignment common {i}.",
            "https://example.invalid/fictional",
            1,
            "10.5555/fictional",
            None,
            "Invented",
            "https://example.invalid/license",
        )
        items.append(Release(item, frozenset({"one"}), True))
    hidden = Evidence(
        "hidden",
        "v1",
        "loc",
        "Hidden fixture",
        "Common project assignment hidden",
        "https://example.invalid/hidden",
        1,
        None,
        None,
        "Invented",
        "https://example.invalid/license",
    )
    items.append(Release(hidden, frozenset({"two"}), True))
    return EvidenceService(
        MemoryRepository(tuple(items)), retrieval_mode="bm25"
    ), hidden.id


class FakeVerifier:
    policy = SimpleNamespace(resource="https://example.invalid/mcp")

    async def verify_token(self, bearer):
        if bearer == "valid":
            return SimpleNamespace(
                scopes=["evidence:read"],
                resource=self.policy.resource,
                claims={"evidence_principal": "one"},
            )
        if bearer == "no-scope":
            return SimpleNamespace(
                scopes=[],
                resource=self.policy.resource,
                claims={"evidence_principal": "one"},
            )
        return None


def test_copy_ast_and_prefix_exact():
    assert len(validate_rank_copy()) == 64
    svc, hidden = service()
    q = "common project assignment"
    diagnostic = rank_depth(svc, "one", q)["results"]
    ordinary = svc.search("one", q)["results"]
    assert len(diagnostic) == 20 and diagnostic[:5] == ordinary
    assert hidden not in [row["id"] for row in diagnostic]
    assert len(svc.search("one", q)["results"]) == 5


def test_id_rechecks_and_prefixes():
    svc, _ = service()
    prefixes, n = asyncio.run(
        diagnostic_candidates(svc, FakeVerifier(), "valid", "common project")
    )
    assert (
        n == 20
        and prefixes["5"] == prefixes["20"][:5]
        and prefixes["10"] == prefixes["20"][:10]
    )


@pytest.mark.parametrize("token", ["invalid", "no-scope"])
def test_auth_fails_before_rank(token):
    svc, _ = service()

    class Forbidden:
        def visible(self, *_, **__):
            raise AssertionError("Read before verification")

    svc.repository = Forbidden()
    with pytest.raises(PermissionError):
        asyncio.run(diagnostic_candidates(svc, FakeVerifier(), token, "common"))


def test_changed_candidate_fails_closed():
    svc, _ = service()
    backing = svc.repository

    class Changed:
        def visible(self, principal, **kwargs):
            if kwargs.get("item_id"):
                return ()
            return backing.visible(principal, **kwargs)

    svc.repository = Changed()
    with pytest.raises(PermissionError):
        asyncio.run(diagnostic_candidates(svc, FakeVerifier(), "valid", "common"))


def test_query_only_loader_and_sha(tmp_path):
    path = tmp_path / "query.jsonl"
    raw = (
        json.dumps({"id": "Q1", "question": "A fictional question?"}) + "\n"
    ).encode()
    path.write_bytes(raw)
    assert load_queries(path, sha(raw)) == [
        {"id": "Q1", "question": "A fictional question?"}
    ]
    with pytest.raises(ValueError):
        load_queries(path, "f" * 64)
    for row in [
        {"id": "Q1", "question": "x", "answer": "prohibited"},
        {"id": "Q1", "question": "x", "source": "prior"},
    ]:
        raw = (json.dumps(row) + "\n").encode()
        path.write_bytes(raw)
        with pytest.raises(ValueError):
            load_queries(path, sha(raw))
