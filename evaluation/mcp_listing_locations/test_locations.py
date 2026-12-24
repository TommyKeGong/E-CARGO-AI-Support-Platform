"""Manifest and numeric-coordinate guards, with only synthetic content."""

import json
from hashlib import sha256

import pytest
from app.evidence.listing_locations import (
    PERMISSION,
    ListingLocations,
    _matches_position,
    _position,
)
from app.evidence.service import Evidence


def fixture():
    item = Evidence(
        "fiction",
        "1" * 64,
        "p2:12-15",
        "Demo",
        "a😀b",
        "https://example.invalid#page=2",
        2,
    )
    row = {
        "client_id": "client",
        "principal": "principal",
        "recipient_id": "recipient",
        "binding_id": "2" * 64,
        "item_id": item.id,
        "edition": item.edition,
        "excerpt_sha256": sha256(item.text.encode()).hexdigest(),
        "locator": item.locator,
        "physical_pdf_page": 2,
        "start": 12,
        "end": 15,
        "current": True,
        "expires_at": 100,
        "permission": PERMISSION,
        "review_sha256": "3" * 64,
    }
    return item, row


@pytest.mark.parametrize(
    "changes",
    [
        {"physical_pdf_page": True},
        {"start": False},
        {"end": 15.0},
        {"physical_pdf_page": 0},
        {"locator": "p2:012-15"},
        {"locator": "/private/file"},
        {"locator": "opaque"},
        {"start": -1},
        {"end": 2_000_001},
        {"end": 12},
        {"end": 4000, "locator": "p2:12-4000"},
    ],
)
def test_bad_position(changes):
    _, row = fixture()
    with pytest.raises(ValueError):
        _position(dict(row, **changes))


def test_unicode_exact_and_stale_position():
    item, row = fixture()
    assert _position(row) == (2, 12, 15)
    assert _matches_position(row, item, 2)
    assert not _matches_position(row, item, 1)
    for changes in (
        {"edition": "4" * 64},
        {"excerpt_sha256": "4" * 64},
        {"start": 13, "end": 16, "locator": "p2:13-16"},
        {"physical_pdf_page": 1, "locator": "p1:12-15"},
    ):
        assert not _matches_position(dict(row, **changes), item, 2)


def test_manifest(tmp_path):
    _, row = fixture()
    path = tmp_path / "reviews.json"
    root = {
        "profile": "listing-locations-v1",
        "resource": "resource",
        "issuer": "issuer",
        "rows": [row],
    }
    mgr = ListingLocations(path, "resource", "issuer", frozenset({"client"}))

    def write(doc):
        path.write_text(json.dumps(doc))
        path.chmod(0o600)

    write(root)
    mgr.ready()
    for change in (
        {"rows": [row, row]},
        {"rows": [dict(row, unexpected="secret")]},
        {"rows": [dict(row, client_id="unknown")]},
        {"rows": [dict(row, review_sha256="0" * 64)]},
        {"rows": [dict(row, current=1)]},
        {"rows": [dict(row, expires_at=True)]},
        {"rows": [dict(row, permission="explicit-bibliographic-list")]},
        {"issuer": "other"},
    ):
        write(dict(root, **change))
        with pytest.raises(ValueError):
            mgr.ready()
    write(root)
    path.write_text('{"profile":1,"profile":2}')
    with pytest.raises(ValueError):
        mgr.ready()
    write(root)
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        ListingLocations(link, "resource", "issuer", frozenset({"client"})).ready()
