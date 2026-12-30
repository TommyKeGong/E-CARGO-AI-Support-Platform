"""Actual existing approval catalog and operator request parser, no database."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from app.evidence.approval_catalog import CC0, ApprovalCatalog
from app.evidence.approval_input import ReviewedLoader
from app.evidence.operator_input import WIDE_REVIEW_PROFILE, canonical, parse_request, sha
from app.evidence.service import EvidenceService, MemoryRepository, Release

from reviewed_host_stdio import PRINCIPAL, ReviewedHostRepository, create, fixture, manifest_token, plan, apply
from ecargo_evidence_local.service import EvidenceService as HostEvidenceService
from test_reviewed_manifest import Fixture
from reviewed_manifest import confirmation
from sql_handoff_preflight import crosswalk

ROOT = Path(__file__).resolve().parents[2]
DEPLOYMENT = "b46d0dba-47dc-4d47-98eb-9fd20d4911d6"
ALLOWED = frozenset({"one", "two"})


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.kit = self.root / "host"
        create(self.kit)
        _, raw, rows = fixture()
        self.token = manifest_token(raw)
        self.repo = ReviewedHostRepository(self.kit, self.token)
        self.rows = {row.source: row for row in rows.values()}
        self.ids = [self.rows[name].id for name in ("maple", "willow")]
        receipt, approval, _ = plan(self.repo, "set", self.ids, False)
        self.assertEqual(receipt["status"], "plan_only")
        self.assertEqual(self.repo.current()[1], frozenset())
        apply(self.repo, "set", self.ids, False, approval)
        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir()
        self.catalog = self.root / "catalog.json"
        self.request = self.root / "request.json"
        sources = []
        for name in ("maple", "willow"):
            text = self.rows[name].text
            artifact = name + ".txt"
            (self.artifacts / artifact).write_bytes(text.encode())
            key = "reviewed-synthetic-" + name
            base = "http://127.0.0.1/synthetic/" + key
            sources.append({
                "approval_id": "approve-" + name, "source_type": "synthetic-text",
                "source_identity": "synthetic-" + name, "doi": None,
                "title": "Independently prepared fictional " + name,
                "authors": "Fictional author", "year": 2026,
                "publisher": base, "citation_base": base, "license_url": CC0,
                "rights_basis": "operator-authored-synthetic-CC0",
                "license_evidence": "operator-authored-fixture", "artifact": artifact,
                "artifact_sha": sha(text.encode()), "page_count": 1,
                "normalization": "utf8-exact-v1", "external_transfer": True,
                "recipients": ["one"], "excerpts": [{
                    "excerpt_id": "excerpt-" + name, "page": 1, "start": 0, "end": len(text),
                    "text_sha": sha(text.encode()), "external_transfer": True,
                    "recipients": ["one"], "scope": "reviewed-synthetic-prose",
                }],
            })
        self.doc = {"format": 1, "catalog_id": "4292412a-746c-40f6-a815-6c547238e126",
                    "revision": 1, "deployment": DEPLOYMENT,
                    "reviewed_at": "2026-12-30T08:00:00Z", "reviewer": "fictional-operator",
                    "purpose": "reviewed-excerpt-external-transfer", "sources": sources}
        self.write_catalog()
        self.req = {
            "format": 1, "operation": "c8b4d758-9d48-44e3-97dd-333b6600c35d",
            "expected_generation": 0, "policy_sha": self.policy(), "add": [
                {"kind":"reviewed","catalog_sha":self.catalog_sha,
                 "approval_id":s["approval_id"],"excerpt_id":s["excerpts"][0]["excerpt_id"],
                 "edition":s["artifact_sha"],"excerpt_sha":s["excerpts"][0]["text_sha"],
                 "principals":["one"]} for s in sources],
            "revoke":[], "retire":[], "replace":[],
        }
        self.write_request()

    def policy(self):
        return sha(canonical(["operator-policy-v2", sorted(ALLOWED), self.catalog_sha]))

    def write_catalog(self):
        self.catalog.write_bytes(canonical(self.doc))
        self.catalog_sha = sha(self.catalog.read_bytes())

    def write_request(self):
        self.request.write_bytes(canonical(self.req))
        self.request_sha = sha(self.request.read_bytes())

    def cli(self, args, good=True):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "backend")
        p = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(
            "sql_handoff_preflight.py")), *map(str,args)], env=env, capture_output=True,
            text=True, encoding="utf-8", timeout=20)
        self.assertEqual(p.returncode, 0 if good else 1, p.stdout)
        return json.loads(p.stdout)

    def preflight(self, ids=None, good=True, extras=(), overrides=()):
        args = ["fictional-preflight","--kit",self.kit,"--manifest-confirmation",self.token,
                "--fictional-host-transfer","--catalog",self.catalog,"--catalog-sha",self.catalog_sha,
                "--artifact-dir",self.artifacts,"--deployment",DEPLOYMENT,"--principal","one",
                "--allowed-principal","one","--allowed-principal","two",
                "--request",self.request,"--request-sha",self.request_sha]
        for flag,value in overrides:
            args[args.index(flag)+1]=value
        for item in self.ids if ids is None else ids:
            args += ["--host-id",item]
        return self.cli(args+list(extras),good=good)

    def test_crosswalk_actual_cli_and_reviewed_memory_retrieval_parity(self):
        out = self.preflight()
        self.assertEqual(out["status"],"PREFLIGHT_ONLY")
        self.assertEqual(out["sql_grants_created"],0)
        self.assertFalse(out["release_authority"])
        self.assertEqual(len(out["pairs"]),2)
        cat = ApprovalCatalog(self.catalog,self.artifacts,self.catalog_sha,DEPLOYMENT,ALLOWED)
        parsed = parse_request(self.req,ALLOWED,reviewed_loader=ReviewedLoader(cat))
        svc = EvidenceService(MemoryRepository([Release(x.evidence,frozenset(x.callers),True)
                                                for x in parsed.edits]),retrieval_mode="bm25")
        local = {r.evidence.id:r.evidence for r in self.repo.releases(self.ids)}
        host_svc = HostEvidenceService(self.repo, retrieval_mode="bm25")
        pair = {r["host_evidence_id"]:r["sql_evidence_id"] for r in out["pairs"]}
        for text in ("copper clips","silver tabs"):
            old = next(x for x in local.values() if text in x.text)
            host_results = host_svc.search(PRINCIPAL, text)["results"]
            self.assertEqual(host_results[0]["id"],old.id)
            old_doc = host_svc.fetch(PRINCIPAL,old.id)
            results = svc.search("one",text)["results"]
            self.assertEqual(results[0]["id"],pair[old.id])
            new = svc.fetch("one",results[0]["id"])
            self.assertEqual(new["text"],old_doc["text"])
            self.assertEqual(new["metadata"]["pdf_page"],old.page)
            self.assertEqual(new["metadata"]["locator"],old.locator)
            self.assertEqual(svc.search("two",text)["results"],[])
            with self.assertRaises(LookupError): svc.fetch("one",old.id)
        self.assertEqual(svc.search("one","quartz absence")["results"],[])
        self.assertEqual(host_svc.search(PRINCIPAL,"quartz absence")["results"],[])

    def test_local_hold_no_pdfs_or_grants_export(self):
        path=self.root/"local"
        path.mkdir()
        local=Fixture(path)
        output=self.cli(["local-hold","--manifest",local.manifest,"--grants",local.grants,
                         "--manifest-confirmation",confirmation(local.manifest.read_bytes())])
        self.assertEqual(output["status"],"HOLD_EXTERNAL_TRANSFER")
        self.assertEqual(output["local_grant_count"],3)
        self.assertFalse(output["source_bytes_verified"])
        self.assertTrue(all(x["external_transfer"] is False for x in output["items"]))
        self.assertNotIn("amber",json.dumps(output))
        self.assertEqual(output["sql_grants_created"],0)

    def test_local_kit_cannot_be_external(self):
        path=self.root/"local"
        path.mkdir()
        Fixture(path)
        result=self.preflight(overrides=(("--kit",path),),good=False)
        self.assertEqual(result["sql_grants_created"],0)

    def test_revoked_host_grant_rejects_even_valid_sql_review(self):
        _, approval, _=plan(self.repo,"withdraw",[self.ids[0]],False)
        apply(self.repo,"withdraw",[self.ids[0]],False,approval)
        self.assertEqual(self.preflight(good=False)["status"],"REFUSED")

    def test_unknown_ungranted_or_duplicate_ids(self):
        for ids in ([self.rows["spruce"].id,self.ids[0]],
                    [self.rows["pine"].id,self.ids[0]],
                    ["ev1_"+"f"*64,self.ids[0]],
                    [self.ids[0],self.ids[0]]):
            self.assertEqual(self.preflight(ids,good=False)["status"],"REFUSED")

    def test_repeated_identical_approval_argument_is_refused(self):
        result=self.preflight(good=False,extras=("--request-sha",self.request_sha))
        self.assertEqual(result["status"],"REFUSED")

    def test_wrong_request_and_catalog_digests(self):
        self.assertEqual(self.preflight(good=False,overrides=(("--request-sha","0"*64),))["status"],"REFUSED")
        self.assertEqual(self.preflight(good=False,overrides=(("--catalog-sha","0"*64),))["status"],"REFUSED")

    def test_wrong_recipient_and_policy(self):
        self.req["add"][0]["principals"]=["two"]
        self.write_request()
        self.preflight(good=False)
        self.req["add"][0]["principals"]=["one"]
        self.req["policy_sha"]="f"*64
        self.write_request()
        self.preflight(good=False)

    def test_wrong_exact_artifact_and_source_pdf(self):
        (self.artifacts/"maple.txt").write_bytes(b"wrong fictional text")
        self.preflight(good=False)
        (self.artifacts/"maple.txt").write_bytes(self.rows["maple"].text.encode())
        (self.kit/"documents"/"maple.pdf").write_bytes(b"not the approved fictional PDF")
        self.preflight(good=False)

    def test_wide_profile_cannot_be_misreported_as_legacy_preflight(self):
        doc={**self.doc,"format":2,"review_profile":WIDE_REVIEW_PROFILE}
        self.catalog.write_bytes(canonical(doc))
        digest=sha(self.catalog.read_bytes())
        catalog=ApprovalCatalog(self.catalog,self.artifacts,digest,DEPLOYMENT,ALLOWED,
                                review_profile=WIDE_REVIEW_PROFILE)
        with self.assertRaisesRegex(ValueError,"legacy reviewed profile"):
            crosswalk(self.repo,catalog,DEPLOYMENT,self.request,self.request_sha,
                      "one",ALLOWED,self.ids)

    def test_unknown_catalog_source_and_excerpt(self):
        self.req["add"][0]["approval_id"]="unknown"
        self.write_request()
        self.preflight(good=False)

    def test_no_lifecycle_write_requests(self):
        self.req["retire"]=[self.ids[0]]
        self.write_request()
        self.preflight(good=False)
