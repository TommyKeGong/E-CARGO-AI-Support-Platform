"""Actual local PDF extraction and MCP SDK calls on fictional documents only."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from ecargo_evidence_local.mcp_adapter import make_server
from ecargo_evidence_local.service import Evidence, EvidenceService, MemoryRepository
from mcp import Client
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from reviewed_manifest import (
    FORMAT,
    GRANTS,
    PRINCIPAL,
    ReviewedManifestRepository,
    confirmation,
    load_releases,
    read_local,
    sha,
)


def write_pdf(path, pages):
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 30 250 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as file:
        writer.write(file)


class Fixture:
    def __init__(self, location):
        self.root = Path(location)
        self.directory = self.root / "documents"
        self.directory.mkdir()
        self.manifest = self.root / "manifest.json"
        self.grants = self.root / "grants.json"
        self.doc = {"schema": FORMAT, "sources": [], "items": []}
        for name, pages, approved in (
            ("alder", ["Fictional amber index cards.", "Fictional oak folders."], True),
            ("birch", ["Fictional violet bookmarks.", "Fictional yellow pencils."], True),
            ("cedar", ["Fictional prohibited granite."], False),
        ):
            path = self.directory / (name + ".pdf")
            write_pdf(path, pages)
            edition = sha(path.read_bytes())
            source = {
                "source": name, "edition": edition, "title": f"Fictional {name}",
                "url_base": f"https://example.invalid/{name}", "doi": f"10.5555/fictional-{name}",
                "isbn": None, "attribution": "Fictional author",
                "license_url": "https://example.invalid/license",
                "external_transfer": False, "local_display": approved,
                "page_count": len(pages),
            }
            self.doc["sources"].append(source)
            for page, text in enumerate(pages, 1):
                locator = f"p{page}:0-{len(text)}"
                evidence = Evidence(
                    name, edition, locator, source["title"], text,
                    source["url_base"] + f"#page={page}", page,
                    source["doi"], None, source["attribution"], source["license_url"],
                )
                self.doc["items"].append({
                    "id": evidence.id, "source": name, "edition": edition,
                    "locator": locator, "page": page, "text_sha256": sha(text.encode()),
                    "external_transfer": False, "local_display": page != 2 or name == "alder",
                })
        self.write_manifest(self.doc)
        self.approved_ids = [x["id"] for x in self.doc["items"]
                             if x["source"] != "cedar" and x["local_display"]]
        self.grant(self.approved_ids)

    def write_manifest(self, doc):
        self.manifest.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")

    def grant(self, ids, **changes):
        grant = {
            "schema": GRANTS, "manifest_sha256": sha(self.manifest.read_bytes()),
            "ids": ids, "external_transfer": False, **changes,
        }
        tmp = self.grants.with_suffix(".tmp")
        tmp.write_text(json.dumps(grant), encoding="utf-8")
        tmp.replace(self.grants)

    def repo(self, confirm=None):
        return ReviewedManifestRepository(
            self.manifest, self.directory, self.grants,
            confirmation(self.manifest.read_bytes()) if confirm is None else confirm,
        )


class ManifestTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo-fictional-review-")
        self.addCleanup(self.temp.cleanup)
        self.fx = Fixture(self.temp.name)
        self.repo = self.fx.repo()
        self.svc = EvidenceService(self.repo, retrieval_mode="bm25")
        self.cap = self.repo.capability

    async def test_actual_sdk_multi_source_and_physical_second_page(self):
        server = make_server(self.svc, lambda: self.cap)
        async with Client(server, cache=None, read_timeout_seconds=10) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual({tool.name for tool in tools}, {"search", "fetch"})
            for term, item_id, page in zip(
                ("amber", "oak", "violet"), self.fx.approved_ids, (1, 2, 1), strict=True,
            ):
                search = await client.call_tool("search", {"query": term})
                self.assertFalse(search.is_error)
                self.assertEqual(search.structured_content["results"][0]["id"], item_id)
                fetch = await client.call_tool("fetch", {"id": item_id})
                self.assertFalse(fetch.is_error)
                doc = fetch.structured_content
                self.assertEqual(doc["metadata"]["pdf_page"], page)
                self.assertIn(term, doc["text"])
                self.assertTrue(doc["url"].endswith(f"#page={page}"))
            for term in ("10.5555/fictional-absent", "10.5555/fictional-cedar", "yellow pencils"):
                missing = await client.call_tool("search", {"query": term})
                self.assertFalse(missing.is_error)
                self.assertEqual(missing.structured_content, {"results": []})
            revoked_id = self.fx.approved_ids[0]
            self.fx.grant(self.fx.approved_ids[1:])
            missing = await client.call_tool("search", {"query": "amber"})
            self.assertEqual(missing.structured_content, {"results": []})
            denied = await client.call_tool("fetch", {"id": revoked_id})
            self.assertTrue(denied.is_error)
            self.assertIsNone(denied.structured_content)
            still = await client.call_tool("fetch", {"id": self.fx.approved_ids[1]})
            self.assertFalse(still.is_error)

    def test_wrong_capability_has_no_access_and_external_releases_remain_denied(self):
        self.assertEqual(self.svc.search("local-human", "amber"), {"results": []})
        with self.assertRaises(LookupError):
            self.svc.fetch(object(), self.fx.approved_ids[0])
        releases = load_releases(
            self.repo.directory, self.repo.sources, self.repo.items, self.repo.allowed
        )
        self.assertEqual(len(releases), 3)
        self.assertTrue(all(release.external_transfer is False for release in releases))
        self.assertEqual(MemoryRepository(releases).visible(PRINCIPAL), ())

    def test_grants_are_not_implicit_and_unknown_ids_fail_closed(self):
        self.fx.grant([])
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        for bad in (self.fx.doc["items"][-1]["id"], self.fx.doc["items"][-2]["id"],
                    "ev1_" + "f" * 64, self.fx.approved_ids[0]):
            ids = [self.fx.approved_ids[0], bad]
            self.fx.grant(ids)
            self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        self.fx.grant(self.fx.approved_ids, external_transfer=True)
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        self.fx.grants.unlink()
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})

    def test_direct_fetch_reads_only_its_currently_granted_source(self):
        with patch("reviewed_manifest.read_local", wraps=read_local) as read:
            self.svc.fetch(self.cap, self.fx.approved_ids[0])
        pdfs = [call.args[0].name for call in read.call_args_list
                if call.args[0].suffix == ".pdf"]
        self.assertEqual(pdfs, ["alder.pdf"])
        with patch("reviewed_manifest.read_local", wraps=read_local) as read:
            with self.assertRaises(LookupError):
                self.svc.fetch(self.cap, "ev1_" + "f" * 64)
        self.assertFalse(any(call.args[0].suffix == ".pdf" for call in read.call_args_list))

    def test_manifest_digest_and_wrong_confirmation(self):
        with self.assertRaises(ValueError):
            self.fx.repo("LOCAL-MANIFEST-ONLY:" + "a" * 64)
        self.fx.write_manifest({**self.fx.doc, "unknown": True})
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        with self.assertRaises(ValueError):
            self.fx.repo()

    def test_source_change_invalidates_old_evidence_and_requires_new_review(self):
        path = self.fx.directory / "alder.pdf"
        write_pdf(path, ["Changed amber fictional sample.", "Fictional oak folders."])
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        with self.assertRaises(LookupError):
            self.svc.fetch(self.cap, self.fx.approved_ids[0])
        with self.assertRaises(ValueError):
            self.fx.repo()
        self.fx.grant([self.fx.approved_ids[-1]])
        self.assertIn("violet", self.svc.fetch(self.cap, self.fx.approved_ids[-1])["text"])

    def test_changed_edition_requires_new_manifest_and_never_reuses_old_id(self):
        text = "Fictional revised crimson ledger."
        path = self.fx.directory / "alder.pdf"
        write_pdf(path, [text])
        doc = deepcopy(self.fx.doc)
        source = doc["sources"][0]
        source["edition"] = sha(path.read_bytes())
        source["page_count"] = 1
        item = doc["items"][0]
        item["edition"] = source["edition"]
        item["locator"] = f"p1:0-{len(text)}"
        item["text_sha256"] = sha(text.encode())
        current = Evidence(
            "alder", source["edition"], item["locator"], source["title"], text,
            source["url_base"] + "#page=1", 1, source["doi"], None,
            source["attribution"], source["license_url"],
        )
        old_id = item["id"]
        item["id"] = current.id
        self.assertNotEqual(old_id, current.id)
        doc["items"] = [item] + [row for row in doc["items"] if row["source"] != "alder"]
        self.fx.write_manifest(doc)
        self.fx.grant([current.id])
        self.assertEqual(self.svc.search(self.cap, "crimson"), {"results": []})
        new_repo = self.fx.repo()
        new_svc = EvidenceService(new_repo, retrieval_mode="bm25")
        self.assertEqual(new_svc.fetch(new_repo.capability, current.id)["text"], text)
        with self.assertRaises(LookupError):
            new_svc.fetch(new_repo.capability, old_id)

    def test_casefold_source_collision_is_rejected(self):
        doc = deepcopy(self.fx.doc)
        alias = {**doc["sources"][0], "source": "ALDER"}
        doc["sources"].append(alias)
        self.fx.write_manifest(doc)
        with self.assertRaises(ValueError):
            self.fx.repo()

    def test_manifest_provenance_and_permissions_are_strict(self):
        for field, value in (
            ("edition", "a" * 64), ("text_sha256", "a" * 64),
            ("id", "ev1_" + "a" * 64), ("locator", "p2:0-5"),
            ("page", 2), ("external_transfer", True), ("local_display", 1),
            ("source", "../alder"), ("page", True),
        ):
            doc = deepcopy(self.fx.doc)
            doc["items"][0][field] = value
            self.fx.write_manifest(doc)
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.fx.repo()
        doc = deepcopy(self.fx.doc)
        doc["sources"][0]["external_transfer"] = True
        self.fx.write_manifest(doc)
        with self.assertRaises(ValueError):
            self.fx.repo()

    def test_twelve_source_forty_eight_excerpt_synthetic_pack(self):
        doc = {"schema": FORMAT, "sources": [], "items": []}
        ids = []
        for n in range(12):
            name = f"fixture{n}"
            pages = [f"Fictional source {n} evidence page {p}." for p in range(1, 5)]
            file = self.fx.directory / (name + ".pdf")
            write_pdf(file, pages)
            edition = sha(file.read_bytes())
            src = {
                **self.fx.doc["sources"][0],
                "source": name, "edition": edition, "title": name,
                "url_base": f"https://example.invalid/{name}",
                "doi": f"10.5555/fictional-{name}", "page_count": 4,
            }
            doc["sources"].append(src)
            for page, text in enumerate(pages, 1):
                locator = f"p{page}:0-{len(text)}"
                evidence = Evidence(
                    name, edition, locator, src["title"], text,
                    src["url_base"] + f"#page={page}", page, src["doi"], None,
                    src["attribution"], src["license_url"],
                )
                ids.append(evidence.id)
                doc["items"].append({
                    "id": evidence.id, "source": name, "edition": edition,
                    "locator": locator, "page": page, "text_sha256": sha(text.encode()),
                    "external_transfer": False, "local_display": True,
                })
        self.fx.write_manifest(doc)
        self.fx.grant(ids)
        repo = self.fx.repo()
        svc = EvidenceService(repo, retrieval_mode="bm25")
        self.assertEqual(len(repo.allowed), 48)
        for n in range(12):
            result = svc.search(repo.capability, f"10.5555/fictional-fixture{n}")["results"]
            self.assertEqual({row["id"] for row in result}, set(ids[n * 4:n * 4 + 4]))
        self.fx.grant(ids[4:])
        self.assertEqual(svc.search(repo.capability, "10.5555/fictional-fixture0"), {"results": []})
        self.assertIn("source 11", svc.fetch(repo.capability, ids[-1])["text"])

    def test_duplicate_json_field_and_grant_manifest_mismatch(self):
        self.fx.grant(self.fx.approved_ids, manifest_sha256="d" * 64)
        self.assertEqual(self.svc.search(self.cap, "amber"), {"results": []})
        self.fx.grants.write_text('{"schema":"a","schema":"b"}', encoding="utf-8")
        with self.assertRaises(LookupError):
            self.svc.fetch(self.cap, self.fx.approved_ids[0])


if __name__ == "__main__":
    unittest.main()
