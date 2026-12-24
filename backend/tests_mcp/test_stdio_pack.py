"""Strict local release-pack validation; no model, database or external host."""

import json
import os
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from app.evidence.service import Evidence, EvidenceService
from app.evidence.stdio_pack import MAX_BYTES, MAX_ITEMS, PackRepository, parse_pack

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "evaluation/mcp_stdio_pack/sample.json"


@pytest.fixture
def fixture(tmp_path):
    source = json.loads(SAMPLE.read_text(encoding="utf-8"))
    path = tmp_path / "local.json"

    def install(doc):
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(doc), encoding="utf-8")
        if os.name == "posix":
            temp.chmod(0o600)
        temp.replace(path)

    install(source)
    service = EvidenceService(PackRepository(path, "local-demo"), retrieval_mode="bm25")
    return source, path, install, service


def test_exact_source_and_fetch(fixture):
    pack, _, _, svc = fixture
    item = pack["items"][0]
    doc = svc.fetch("local-demo", item["id"])
    assert doc["text"] == item["text"]
    assert doc["metadata"]["edition"] == item["edition"]
    assert svc.search("local-demo", "10.5555/fictional-alder")["results"][0]["id"] == item["id"]
    assert svc.search("another", "amber") == {"results": []}
    assert svc.search("local-demo", "10.5555/unlisted") == {"results": []}
    with pytest.raises(LookupError, match="^Evidence unavailable$"):
        svc.fetch("another", item["id"])


def test_permission_and_source_revocation_live(fixture):
    pack, _, put, svc = fixture
    revoked = deepcopy(pack)
    revoked["items"][0]["external_transfer"] = False
    put(revoked)
    assert svc.search("local-demo", "10.5555/fictional-alder") == {"results": []}
    assert svc.search("local-demo", "10.5555/fictional-birch")["results"]
    with pytest.raises(LookupError):
        svc.fetch("local-demo", pack["items"][0]["id"])
    revoked = deepcopy(pack)
    revoked["sources"][0]["external_transfer"] = False
    put(revoked)
    assert svc.search("local-demo", "10.5555/fictional-alder") == {"results": []}
    put(pack)
    assert svc.fetch("local-demo", pack["items"][0]["id"])["text"] == pack["items"][0]["text"]


def test_version_and_identity_changes(fixture):
    pack, _, put, svc = fixture
    altered = deepcopy(pack)
    source = altered["sources"][0]
    item = altered["items"][0]
    old = item["id"]
    item["text"] = "A changed fictional excerpt."
    item["text_sha256"] = sha256(item["text"].encode()).hexdigest()
    put(altered)  # Even updated text SHA is insufficient to keep the old ID.
    assert svc.search("local-demo", "changed") == {"results": []}
    with pytest.raises(LookupError):
        svc.fetch("local-demo", old)
    source["edition"] = sha256(b"new explicitly approved fictional edition").hexdigest()
    item["edition"] = source["edition"]
    replacement = Evidence(
        item["source"],
        item["edition"],
        item["locator"],
        source["title"],
        item["text"],
        f"{source['url_base']}#page={item['page']}",
        item["page"],
        source["doi"],
        source["isbn"],
        source["attribution"],
        source["license_url"],
    )
    item["id"] = replacement.id
    assert item["id"] != old
    put(altered)
    with pytest.raises(LookupError):
        svc.fetch("local-demo", old)
    assert svc.fetch("local-demo", item["id"])["text"] == replacement.text


def test_missing_wrong_principal_and_malformed_files(fixture):
    pack, path, put, svc = fixture
    path.unlink()
    assert svc.search("local-demo", "amber") == {"results": []}
    path.write_text("{", encoding="utf-8")
    assert svc.search("local-demo", "amber") == {"results": []}
    put({**pack, "principal": "someone-else"})
    assert svc.search("local-demo", "amber") == {"results": []}
    put(pack)
    assert svc.search("local-demo", "amber")["results"]
    assert EvidenceService(PackRepository(None, None)).search(None, "amber") == {"results": []}
    with pytest.raises(ValueError):
        PackRepository(Path("relative.json"), "local-demo")


def test_reject_unknown_fields_sources_hashes_duplicates_and_bounds(fixture):
    pack, _, put, svc = fixture
    variations = []
    for change in ({"extra": True}, {"principal": "*"}, {"items": pack["items"] * (MAX_ITEMS + 1)}):
        variations.append({**pack, **change})
    for key, value in (
        ("source", "unknown"),
        ("edition", "d" * 64),
        ("external_transfer", 1),
        ("page", True),
        ("locator", "x" * 257),
        ("text", "x" * 3601),
        ("text_sha256", "f" * 64),
        ("id", "ev1_" + "a" * 64),
    ):
        changed = deepcopy(pack)
        changed["items"][0][key] = value
        variations.append(changed)
    for key, value in (
        ("source", "*"),
        ("edition", "v1"),
        ("external_transfer", "yes"),
        ("license_url", ""),
        ("url_base", "http://example.invalid/"),
        ("url_base", "https://example.invalid:bad/"),
        ("doi", "10.5555/not\x00valid"),
    ):
        changed = deepcopy(pack)
        changed["sources"][0][key] = value
        variations.append(changed)
    variations.append({**pack, "items": pack["items"] + [pack["items"][0]]})
    variations.append({**pack, "sources": pack["sources"] + [pack["sources"][0]]})
    for invalid in variations:
        put(invalid)
        assert svc.search("local-demo", "amber") == {"results": []}
    with pytest.raises(ValueError):
        parse_pack(b"{" + b" " * MAX_BYTES + b"}", "local-demo")
    with pytest.raises(ValueError):
        parse_pack(b'{"schema":"x","schema":"y"}', "local-demo")


def test_posix_permissions_and_final_symlink(fixture):
    if os.name != "posix":
        pytest.skip("POSIX-only file rights assertions")
    pack, path, put, svc = fixture
    path.chmod(0o666)
    assert svc.search("local-demo", "amber") == {"results": []}
    put(pack)
    new = path.with_name("link.json")
    new.symlink_to(path)
    other = EvidenceService(PackRepository(new, "local-demo"))
    assert other.search("local-demo", "amber") == {"results": []}
