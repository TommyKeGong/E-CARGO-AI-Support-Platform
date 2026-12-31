"""Build B plus qualified adjacent RBC interface design excerpts; no grants."""
from __future__ import annotations
import argparse,json
from collections import Counter
from pathlib import Path
from build_invited_open_evidence import LICENSE,SCHEMA,canonical,sha,write,extract
from extend_invited_open_evidence import add
ROOT=Path(__file__).resolve().parents[1]/"evaluation/mcp_invited_adjacent"
B="62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c"
BRECEIPT="0789b4596f11a19533cf3a487da91f7e17bbca72afbded2533da2ee9997f63bc"
PINS={"interface-source.json":"ccc33718ac4f99d07792f3022fb91a06b8fa53da8e42e228627278275b77d2a5","interface-candidates.jsonl":"2fab6be0919fb2b27c7f7ae3072830ffe3f9ed1340176a4a447f755cff6b7c3a","interface-review-pin.json":"2171d31d36114e164e0507b23ecbe30de57a39f1c27ae33fc87a50560275f82c","interface-second-review.json":"2a613f1b60263acf553155f9f70e772dd9331204cd989d4e0f3d564d90c0ef0d"}
def read(name):
    raw=(ROOT/name).read_bytes()
    if sha(raw)!=PINS[name]:raise ValueError("Frozen source review changed")
    return raw
def build(base,pdf,out):
    if not out.is_dir() or out.is_symlink() or any(out.iterdir()):raise ValueError("Fresh local operator directory required")
    raw=(base/"release.json").read_bytes();receipt=(base/"release-receipt.json").read_bytes()
    assert sha(raw)==B and sha(receipt)==BRECEIPT
    old=json.loads(raw)["excerpts"];meta=json.loads(receipt);cross=meta["crosswalk"]
    cat_raw=(base/"catalog.json").read_bytes();assert sha(cat_raw)==meta["catalog_sha256"]
    catalog=json.loads(cat_raw)["publications"];assert len(catalog)==6 and len(old)==len(cross)==284
    s=json.loads(read("interface-source.json"));pin=json.loads(read("interface-review-pin.json"));review=json.loads(read("interface-second-review.json"))
    assert s["pdf_sha256"]==pin["pdf_sha256"]==review["pdf_sha256"] and s["license_url"]==LICENSE and s["pages"]==30
    assert all(x["content-version"]=="vor" and x["URL"]==LICENSE for x in s["crossref_license_deposit"])
    rows=[json.loads(x) for x in read("interface-candidates.jsonl").splitlines()]
    accepted_ids=set(review["approved_aliases"]);assert len(accepted_ids)==33 and {r["id"] for r in rows}==accepted_ids
    g,c,h=add(rows,s,extract(pdf,s),cross,"oa-20261231-independent-two-reviewers-adjacent")
    if h or len(g)!=33:raise ValueError("Second reviewed span pool differs")
    assert all(x["old_offset_matched"] for x in c)
    allrows=[*old,*g];allcross=[*cross,*c];ids=[x["id"] for x in allcross];assert len(ids)==len(set(ids))==317
    catalog.append({k:s[k] for k in ("doi","title","authors","publisher","year","license_class")})
    pack=canonical({"schema":SCHEMA,"review_reference":"oa-20261231-D-adjacent-role-task-design","excerpts":allrows})
    cat=canonical({"schema":"ecargo-public-bibliography-v1","scope":"public_metadata_only","publications":catalog})
    res={"stage":"D","scope":"six B sources + adjacent interface method, not foundational/solver authority","previous_release_sha256":B,"release_sha256":sha(pack),"catalog_sha256":sha(cat),"source_count":7,"source_pages":185,"excerpts":len(ids),"new_excerpts":len(g),"characters":sum(x["characters"] for x in allcross),"source_counts":dict(Counter(x["source"] for x in allcross)),"all_ids_sha256":sha(canonical(sorted(ids))),"source_review_pins":PINS,"held":[*meta["held"],*review["held_reasons"]],"crosswalk":allcross,"external_transfer":False,"actual_invitee_grants":0,"private_corpus_read":False}
    write(out/"release.json",pack);write(out/"catalog.json",cat);write(out/"release-receipt.json",canonical(res))
    print(json.dumps({k:v for k,v in res.items() if k not in ("crosswalk","held")},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser(allow_abbrev=False)
    for n in ("base","pdf","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();build(a.base,a.pdf,a.out)
