"""Validation-only live-copy equivalence; synthetic metadata, no live rank access."""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
from pathlib import Path


def load(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(filename)
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


original = load("frozen_original", "score.py")
live = load("real_schema_adapter", "score_live.py")
fixture = load("test_fixture", "test_score.py")


def test_only_receipt_validator_differs():
    changed = []
    for name, fn in inspect.getmembers(original, inspect.isfunction):
        if fn.__module__ != original.__name__:
            continue
        if inspect.getsource(fn) != inspect.getsource(getattr(live, name)):
            changed.append(name)
    assert changed == ["verify_receipt"]
    assert hashlib.sha256(Path(original.__file__).read_bytes()).hexdigest() == (
        "798b077bf9d5fcaf90e1b49cf283ccb6d3d50c01420d9b52dd96e26eeb0188cd"
    )


def test_identical_synthetic_quality_and_cost_scores():
    raw, _, bank = fixture.row_fixture()
    for row in bank.values():
        row["paper"] = "fictional"
    aliases = {r["excerpt_id"]: r for r in bank.values()}
    q = {
        "id": "Q",
        "family": "invented",
        "paper": "fictional",
        "planned_category": "source-answerable-candidate",
    }
    label = {
        "groups": fixture.groups((("a0", "a6"), ("a1", "a3")), (("a2",),)),
        "source_status": "complete",
        "pool_status_reported": "complete",
    }
    left = original.score_cell(raw, q, label, aliases, bank)
    right = live.score_cell(raw, q, label, aliases, bank)
    assert left == right
    assert original.summarize([left]) == live.summarize([right])
    assert original.cost([raw]) == live.cost([raw])
