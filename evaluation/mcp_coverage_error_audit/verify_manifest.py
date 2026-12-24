"""Metadata-only source prereq verification, never opens PDF bytes or text."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from audit import load

PINS={
 "evaluation/mcp_academic_scope/approved-315-metadata.jsonl":"e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906",
 "evaluation/mcp_gmraccf_pool/approved-metadata.jsonl":"97c79744b4fdf3de692421f05435481b6e57e180f46bb1f8f3314534c81855a4",
 "evaluation/mcp_licensed_smoke/manifest.json":"1ea158b1bbcaf8f03808b064efceef5d2ed6210b5d3e94e0dba56a3a74640e6a",
 "evaluation/mcp_multisource_retrieval/frozen/sources.json":"eb0d737f98382f74e33fa2a86ba0ed817c930832f1ee282925d1b44a21387cf1",
 "evaluation/mcp_gmraccf_pool/approved-receipt.json":"f1ee99edbf74e9d79119e9d3af0bd43ecf2c2c19240e0752cb3400d39c6a7faf",
 "evaluation/mcp_source_reconstruction_profile/strict-receipt.json":"295701d7c0eb3758e30683affeebc9663efec23947a295c14f9cc2e36333df21",
 "evaluation/mcp_source_reconstruction_profile/check.py":"763bb6109a1a6af8630f021d9deee70a761703c7289517e6117258fcb3df1f11",
 "evaluation/mcp_candidate_depth/bank.py":"42305ae79d0dd6d60205bfced104f56b18d1244f48524b37baa60589a0df5fa8",
 "evaluation/mcp_licensed_retrieval/encoder/model-file-manifest.json":"8da9a057b6b30d68455b174660d3c9a7612e1bc00f29d9d016beed5f9042cc7f",
 "evaluation/mcp_licensed_retrieval/encoder/requirements.txt":"f566db434cfa08422837a505c4538e56d1afc1a5f155b7ffa670c1fb1a80bf4f",
 "evaluation/mcp_capacity_profile/verified-installed-linux-py312.txt":"848f6442ba9e5be021ea5cab89b896c5f190995aeb9742d1ab5e4e425f5e6576",
}
PDFS={
 "agra":"https://www.mdpi.com/2076-3417/16/20/10298/pdf",
 "training":"https://www.mdpi.com/2075-5309/13/2/482/pdf",
 "privacy":"https://mdpi-res.com/d_attachment/mathematics/mathematics-10-01675/article_deploy/mathematics-10-01675.pdf",
 "maintenance":"https://mdpi-res.com/d_attachment/applsci/applsci-13-12483/article_deploy/applsci-13-12483.pdf",
 "offload":"https://mdpi-res.com/d_attachment/electronics/electronics-13-00313/article_deploy/electronics-13-00313-v2.pdf",
 "gmraccf":"https://www.sciopen.com/local/article_pdf/10.26599/TST.2023.9010145.pdf",
}


def verify(root):
    bank=load(root,"bank");scopes=load(root,"scopes")
    blobs={}
    for path,digest in PINS.items():
        b=(root/path).read_bytes();assert hashlib.sha256(b).hexdigest()==digest
        blobs[path]=b
    meta=[json.loads(l) for path in PINS if path.endswith("metadata.jsonl") for l in blobs[path].splitlines()]
    entries={r["excerpt_id"]:r for r in bank["bank"]}
    assert len(meta)==len(entries)==384
    assert {r["id"] for r in meta}==set(entries)
    sources={r["key"]:r for r in scopes["sources"]}
    sources["gmraccf"]={"key":"gmraccf","title":"Improve GMRACCF Qualifications via Collaborative Filtering in Vehicle Sales Chain","doi":"10.26599/TST.2023.9010145","publisher":"https://www.sciopen.com/article/10.26599/TST.2023.9010145","license_url":"https://creativecommons.org/licenses/by/4.0/","edition":"774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167","pages":15,"pdf_path":"../p1-approved/gmraccf.pdf","version":"TST 30(1), 2025 pp247–261, published online 2024-09-11; pinned 1,603,104-byte publisher PDF"}
    counts=Counter()
    ranges=defaultdict(list)
    page_hashes={}
    for r in meta:
        b=entries[r["id"]];s=sources[r["paper"]];p=r["page"];lo=r["start_char"];hi=r["end_char"]
        assert r["source_key"]==r["paper"]==b["source"]==b["paper"]
        assert r["edition"]==s["edition"]==b["edition"]
        assert r["doi"].casefold()==s["doi"].casefold() and r["license_url"]==s["license_url"]
        assert p==r["pdf_page"]==b["physical_page"] and 1<=p<=s["pages"]
        assert (lo,hi)==(b["start_char"],b["end_char"]) and 0<=lo<hi and hi-lo==b["unicode_chars"]
        assert r["sha256"]==b["excerpt_sha256"] and r["locator"]==b["locator"]==f"p{p}:{lo}-{hi}"
        key=(r["paper"],p)
        assert not any(lo<y and x<hi for x,y in ranges[key]);ranges[key].append((lo,hi))
        if key in page_hashes: assert page_hashes[key]==b["normalized_page_sha256"]
        page_hashes[key]=b["normalized_page_sha256"]
        counts[r["paper"]]+=1
    ids=sorted(r["evidence_id"] for r in entries.values());assert len(set(ids))==384
    assert hashlib.sha256(json.dumps(ids,separators=(",",":")).encode()).hexdigest()==bank["all_ids_sha256"]
    assert dict(counts)==bank["source_counts"]
    result=[]
    for key,s in sources.items():
        path=root/s["pdf_path"]
        result.append(dict(key=key,title=s["title"],doi=s["doi"],publisher_article=s["publisher"],official_pdf_entry=PDFS[key],license="CC BY 4.0 (publisher article notice rechecked; exact PDF bytes not fetched/reverified)",edition_sha256=s["edition"],physical_pages=s["pages"],version=s["version"],expected_relative_pdf_path=s["pdf_path"],exact_path_exists=path.is_file(),approved_spans=counts[key],referenced_page_count=sum(k[0]==key for k in page_hashes)))
    return {"metadata_only":True,"verified_metadata_rows":len(meta),"aggregate_stored_ids_sha256":bank["all_ids_sha256"],"per_source":result,
      "metadata_pin_set":PINS,"bank_sha256":"075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c","excluded_editions":scopes["exclude_editions"],
      "reconstruction_profile":{"python":"3.12.16","PYTHONHASHSEED":"0","pypdf":"6.21.4","cryptography":"51.0.1","fonttools":None,"pillow":None,"charset-normalizer":None,"normalization":"pypdf extract_text() default; lowercase line-break hyphen join; NFKC; whitespace split and join ASCII single space; no casefold, no trimming of approved offset slice","coordinates":"1-based physical PDF page, zero-based half-open Unicode codepoints, UTF-8 digest, exact full normalized page SHA, exact excerpt SHA and evidence identity","strict_sixth_reference":"X1 check.py --require-exact, 15/15 page hashes,12/12 referenced pages,69/69 spans; no optimized assertion bypass"},
      "dense_retrieval_separate":{"model_id":"sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2","revision":"e8f8c211226b894fcb81acc59f3b34ba3efd5f42","official_url":"https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42","profile":"FP32 ONNX, CPUExecutionProvider, 384D,128 tokens, mean pooling+L2; exact model-file-manifest verification before use","onnxruntime":"1.24.2","tokenizers":"0.22.2","numpy":"2.2.6","postgresql":"16.16","pgvector":"0.8.7","MCP":"2.4.1"},
      "reconstruction_currently_not_run":True,"no_pdf_bytes_read_or_downloaded":True,
      "scope_warning":"Stored evidence ID digest checked from metadata only; content-derived IDs cannot be verified until exact local PDF bytes independently re-acquired and bank.py run. Publisher page reachable does not imply its current PDF hash matches. Any different byte digest is hold/new edition, never substitute. Local study only; no external transfer or production grant."}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    with a.out.open("x") as f:json.dump(verify(a.repo),f,indent=2);f.write("\n")
