"""Independent local CLI smoke on fictional inputs and optional exact public licensed PDF."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from copy import deepcopy
from pathlib import Path

from app.evidence.approval_catalog import CC_BY, NORMALIZER, ApprovalCatalog
from app.evidence.operator_input import canonical, parse_request, sha
from app.evidence.review_draft import PURPOSE, REQUEST_FORMAT, normalized_pdf_page
from fixtures import private_write, request, source, synthetic_pdf

ROOT = Path(__file__).resolve().parents[2]
PDF_SHA = "774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167"
PAGE_SHA = "5dd60292d6cfb3583098392bced843983fe55533ed86fbc612c384e8689c4870"
SPAN_SHA = "e85abc9e07b09f7faa168f856f3cd9a4fa09a2c615d0cd33e74af8baece72259"
PDF_URL = "https://www.sciopen.com/article/10.26599/TST.2023.9010145"
BODY = "INVENTED PRIVATE REVIEW MATERIAL. No authorization was granted. An invented second sentence."
BODY_TWO = "Another wholly invented source for deterministic order comparison."
PDF_BODY = "Fictional PDF body for draft review only. No transfer approval."


def run(args):
    result = {
        "checks": {},
        "cli_calls": 0,
        "database_calls": 0,
        "network_calls": 0,
        "approval_grants": 0,
    }
    with tempfile.TemporaryDirectory(prefix="review-draft-", dir=args.scratch) as temp:
        root = Path(temp)
        root.chmod(0o700)
        sources = root / "sources"
        sources.mkdir(mode=0o700)
        queue_dir = root / "queues"
        queue_dir.mkdir(mode=0o700)
        a = sources / "fiction-a.txt"
        b = sources / "fiction-b.txt"
        p = sources / "fiction-pdf.pdf"
        private_write(a, BODY.encode())
        private_write(b, BODY_TWO.encode())
        synthetic_pdf(p, PDF_BODY)
        s = source(a, "a", start=0, end=31)
        s["excerpts"].append(
            {**s["excerpts"][0], "candidate_ref": "part-b", "start": 33, "end": 60}
        )
        t = source(b, "b", start=0, end=23)
        pdf = source(p, "fictional-pdf", pdf=True, start=0, end=18)
        req = request(s, t, pdf)
        sensitive = [BODY, BODY[:31], BODY[33:60], BODY_TWO[:23], PDF_BODY[:18]]

        def invoke(label, obj, directory=sources, *, ok=True, output=None):
            input_file = root / (label + "-request.json")
            private_write(input_file, canonical(obj) + b"\n")
            output = output or queue_dir / (label + ".json")
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "app.evidence.review_draft",
                "--request",
                str(input_file),
                "--source-dir",
                str(directory),
                "--output",
                str(output),
            ]
            # Explicit environment, no inherited DB or credential variables.
            env = {
                k: v
                for k, v in os.environ.items()
                if k in {"PATH", "HOME", "LANG", "LC_ALL", "TERM"}
            }
            env["PYTHONPATH"] = str(ROOT / "backend")
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            result["cli_calls"] += 1
            assert not proc.stderr and all(
                body not in proc.stdout for body in sensitive
            )
            response = json.loads(proc.stdout)
            assert response["release_authority"] is False
            if not ok:
                assert proc.returncode != 0 and response == {
                    "status": "draft-unavailable-or-unconfirmed",
                    "release_authority": False,
                }
                return None, output
            assert proc.returncode == 0 and response["status"] == "draft-created"
            data = output.read_bytes()
            assert (
                sha(data) == response["queue_sha256"]
                and output.stat().st_mode & 0o777 == 0o600
            )
            assert all(body.encode() not in data for body in sensitive)
            q = json.loads(data)
            assert (
                q["release_authority"] is False
                and q["queue_id"] == response["queue_id"]
            )
            return q, output

        q, out = invoke("initial", req)
        baseline = out.read_bytes()
        assert sum(len(x["candidates"]) for x in q["sources"]) == 4
        assert all(
            c["status"] == "pending" for x in q["sources"] for c in x["candidates"]
        )
        result["checks"]["synthetic_text_and_pdf_metadata_only_pending"] = True
        result["original_queue_sha256"] = sha(baseline)
        q2, out2 = invoke("repeat", req)
        reordered = deepcopy(req)
        reordered["sources"].reverse()
        reordered["candidate_recipients"].reverse()
        for x in reordered["sources"]:
            x["candidate_recipients"].reverse()
            x["excerpts"].reverse()
        q3, out3 = invoke("reordered", reordered)
        assert (
            baseline == out2.read_bytes() == out3.read_bytes()
            and q["queue_id"] == q2["queue_id"] == q3["queue_id"]
        )
        result["checks"]["same_and_reordered_request_byte_identical"] = True
        original = q["sources"][0]["candidates"][0]["candidate_id"]
        changed = deepcopy(req)
        changed["sources"][0]["excerpts"][0]["start"] = 1
        qc, _ = invoke("changed-coordinate", changed)
        assert qc["sources"][0]["candidates"][0]["candidate_id"] != original
        changed = deepcopy(req)
        changed["sources"][0]["source_url"] = "https://example.invalid/different-source"
        qd, _ = invoke("changed-source", changed)
        assert qd["sources"][0]["candidates"][0]["candidate_id"] != original
        changed = deepcopy(req)
        changed["sources"][0]["publication_version"] = "different declared version"
        qv, _ = invoke("changed-version-label", changed)
        assert qv["sources"][0]["candidates"][0]["candidate_id"] != original
        changed = deepcopy(req)
        changed["sources"][0]["excerpts"][0]["candidate_recipients"] = ["reviewer-two"]
        qr, _ = invoke("changed-scope", changed)
        assert qr["sources"][0]["candidates"][0]["candidate_id"] != original
        result["checks"]["changed_coordinate_source_version_scope_rebind"] = True
        # Changing exact artifact bytes invalidates extraction under old pin.
        private_write(a, (BODY + " new exact edition").encode())
        old, _ = invoke("changed-artifact-old-pin", req)
        assert all(
            c["status"] == "hold" and c["observed_text_sha"] is None
            for c in old["sources"][0]["candidates"]
        )
        changed = deepcopy(req)
        changed["sources"][0]["expected_artifact_sha"] = sha(a.read_bytes())
        changed["sources"][0]["publication_version"] = "fictional second edition"
        new, _ = invoke("changed-artifact-new-pin", changed)
        assert (
            new["sources"][0]["candidates"][0]["status"] == "pending"
            and new["sources"][0]["candidates"][0]["candidate_id"] != original
        )
        assert out.read_bytes() == baseline
        result["checks"][
            "artifact_update_rejected_until_new_pin_and_no_old_approval"
        ] = True
        private_write(a, BODY.encode())
        unknown = deepcopy(req)
        unknown["sources"][0]["expected_artifact_sha"] = None
        unknown["sources"][0]["declared_license_url"] = None
        unknown["sources"][0]["authors"] = None
        u, _ = invoke("unknown-metadata", unknown)
        assert all(
            c["status"] == "hold" and c["observed_text_sha"] is None
            for c in u["sources"][0]["candidates"]
        )
        result["checks"]["unknown_license_metadata_version_hold"] = True
        mismatch = deepcopy(req)
        mismatch["sources"][0]["excerpts"][0]["expected_text_sha"] = "f" * 64
        m, _ = invoke("wrong-text-hash", mismatch)
        assert m["sources"][0]["candidates"][0]["status"] == "hold"
        result["checks"]["mismatched_expected_excerpt_hash_hold"] = True
        for label, changed in [
            ("duplicate", lambda x: x["sources"].append(deepcopy(x["sources"][0]))),
            (
                "unauthorized-scope",
                lambda x: x["sources"][0]["excerpts"][0].update(
                    candidate_recipients=["unlisted-person"]
                ),
            ),
            (
                "extraneous-approval",
                lambda x: x["sources"][0].update(external_transfer=True),
            ),
            ("missing-field", lambda x: x["sources"][0].pop("title")),
            ("overlap", lambda x: x["sources"][0]["excerpts"][1].update(start=10)),
        ]:
            obj = deepcopy(req)
            changed(obj)
            _, path = invoke(label, obj, ok=False)
            assert not path.exists()
            result["checks"][label] = True
        invoke("existing-output", req, ok=False, output=out)
        link = queue_dir / "queue-link.json"
        link.symlink_to(out)
        invoke("symlink-output", req, ok=False, output=link)
        assert out.read_bytes() == baseline and link.is_symlink()
        result["checks"]["no_overwrite_or_symlink"] = True
        # Exercise actual unchanged L1 parser with exact draft bytes/digest.
        try:
            ApprovalCatalog(
                out,
                sources,
                sha(baseline),
                str(uuid.uuid4()),
                frozenset(["reviewer-one"]),
            )
        except ValueError:
            result["checks"]["L1_catalog_rejects_exact_draft_digest"] = True
        else:
            raise AssertionError("Draft unexpectedly admitted")
        try:
            parse_request(q, frozenset(["reviewer-one"]))
        except ValueError:
            result["checks"]["L1_release_request_rejects_draft"] = True
        else:
            raise AssertionError("Draft unexpectedly admitted")
        if args.licensed_pdf:
            exact = args.licensed_pdf
            assert (
                exact.is_absolute()
                and not exact.is_symlink()
                and exact.name == "gmraccf.pdf"
            )
            raw = exact.read_bytes()
            assert sha(raw) == PDF_SHA and len(raw) == 1603104
            import pypdf

            assert pypdf.__version__ == "6.21.4"
            reader = pypdf.PdfReader(exact)
            assert len(reader.pages) == 15
            page = normalized_pdf_page(reader.pages[1])
            assert (
                sha(page.encode()) == PAGE_SHA and sha(page[:434].encode()) == SPAN_SHA
            )
            sensitive.append(page[:434])
            real = {
                "format": REQUEST_FORMAT,
                "purpose": PURPOSE,
                "candidate_recipients": ["fictional-review-principal"],
                "sources": [
                    {
                        "source_ref": "gmraccf-verified-version",
                        "source_type": "pdf",
                        "artifact": exact.name,
                        "expected_artifact_sha": PDF_SHA,
                        "publication_version": "Publisher version of record, TST 30(1), February 2025, pp247-261; online 2024-09-11",
                        "page_count": 15,
                        "doi": "10.26599/tst.2023.9010145",
                        "title": "Improve GMRACCF Qualifications via Collaborative Filtering in Vehicle Sales Chain",
                        "authors": "Beiteng Yang, Haibin Zhu, Dongning Liu",
                        "year": 2025,
                        "publisher_url": PDF_URL,
                        "source_url": PDF_URL,
                        "declared_license_url": CC_BY,
                        "license_evidence_url": PDF_URL,
                        "normalization": NORMALIZER,
                        "candidate_recipients": ["fictional-review-principal"],
                        "excerpts": [
                            {
                                "candidate_ref": "verified-prose-candidate",
                                "physical_page": 2,
                                "start": 0,
                                "end": 434,
                                "expected_text_sha": SPAN_SHA,
                                "candidate_recipients": ["fictional-review-principal"],
                            }
                        ],
                    }
                ],
            }
            actual, real_output = invoke("licensed-draft", real, exact.parent)
            c = actual["sources"][0]["candidates"][0]
            assert (
                c["status"] == "pending"
                and c["observed_text_sha"] == SPAN_SHA
                and c["holds"] == []
            )
            assert actual["release_authority"] is False
            result["checks"]["real_exact_licensed_candidate_pending_not_release"] = True
            result["licensed_case"] = {
                "artifact_sha256": PDF_SHA,
                "page_count": 15,
                "physical_pdf_page": 2,
                "normalized_page_sha256": PAGE_SHA,
                "start": 0,
                "end": 434,
                "excerpt_sha256": SPAN_SHA,
                "queue_sha256": sha(real_output.read_bytes()),
                "candidate_status": "pending",
                "release_authority": False,
            }
        result["checks"]["all_outputs_no_excerpt_body_or_release_authority"] = True
    result["temporary_queue_artifacts_removed"] = True
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--licensed-pdf", type=Path)
    p.add_argument("--receipt", type=Path, required=True)
    a = p.parse_args()
    result = run(a)
    a.receipt.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "checks": len(result["checks"]),
                "cli_calls": result["cli_calls"],
            }
        )
    )


if __name__ == "__main__":
    main()
