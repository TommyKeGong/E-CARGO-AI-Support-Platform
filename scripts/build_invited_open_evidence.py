"""Rebuild a release candidate from separately obtained exact CC BY publisher PDFs.

This never downloads, reads the owner index, changes user configuration,
or grants invitations. It requalifies prior independently screened public
authorial prose by exact normalized SHA using the fixed pypdf 7.2 parser.
Outputs with article text belong in an isolated operator directory, not Git.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import unicodedata

from app.evidence.service import Evidence

ROOT=Path(__file__).resolve().parents[1]
PINS=ROOT/"evaluation/mcp_invited_open_evidence/sources.json"
OLD=ROOT/"evaluation/mcp_academic_scope/approved-315-metadata.jsonl"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
SCHEMA="independently-reviewed-excerpts-v1"
PROFILE="pypdf-7.2.0-nfkc-v1"
REVIEW="oa-20261231-publisher-ccby-exact-author-prose"
LIMIT=520
PINS_SHA="4ea619e72031b82a0053fdfd1474a25d4cdacd5f476584999171ba1eb2ff657a"
OLD_SHA="e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906"

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()

def sha(data):return sha256(data).hexdigest()

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC",re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",text)).split())

def screen(text):
    # The historical range file already excludes headings, references,
    # figures/tables (incl. copyrighted RBC illustration), contact details,
    # math fragments and third-party material. This second conservative
    # screen is intentionally query-blind and may exclude useful prose.
    if not 60<=len(text)<=LIMIT:return "length_hold"
    if text[-1] not in ".?!" or text[0].islower():return "boundary_hold"
    if re.search(r"[@“”\"]|[=≠≤≥∑∈∫√]|\bet al\.|\b(?:copyright|licensee|author contributions|funding:|data availability|conflicts of interest|reproduced|adapted from|reprint|permission)\b",text,re.I):return "content_hold"
    if re.match(r"\s*(?:table\s+\d|figure\s+\d|algorithm\s+\d|references\b|[\d.]+\s+[A-Z])",text,re.I):return "content_hold"
    if any(unicodedata.category(c) in ("Cc","Co","Cs","Cn") or c=="�" for c in text):return "encoding_hold"
    return None

def extract(path,source):
    import pypdf
    if pypdf.__version__!="7.2.0":raise ValueError("Exact patched extraction profile required")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    if path.is_symlink() or not path.is_file() or path.stat().st_size!=source["pdf_bytes"] or sha(path.read_bytes())!=source["pdf_sha256"]:raise ValueError("Exact independently downloaded publisher edition required")
    reader=pypdf.PdfReader(path)
    if len(reader.pages)!=source["pages"]:raise ValueError("Physical page mismatch")
    pages=[normalize(p.extract_text()) for p in reader.pages]
    first=pages[0].casefold()
    compact="".join(first.split())
    if source["doi"] not in compact or not ("creativecommons.org/licenses/by/4.0" in compact or "creative commons attribution (cc by) license" in first) or ("by the authors" not in first and "licensee mdpi" not in first):raise ValueError("PDF does not carry expected DOI and CC BY notice")
    return pages

def locate(page,length,expected):
    # Exact span, no approximate or whitespace-changing substitution.
    # A unique same-page match is required even for unchanged source bytes.
    starts=[0]+[m.end() for m in re.finditer(" ",page)]
    hits=[(i,i+length) for i in starts if i+length<=len(page) and sha(page[i:i+length].encode())==expected]
    return hits[0] if len(hits)==1 else None

def write(path,raw):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw)

def build(pdf_dir,out,pins=PINS,old=OLD):
    if not out.is_dir() or out.is_symlink() or any(out.iterdir()):raise ValueError("Fresh isolated output directory required")
    pins_raw=pins.read_bytes(); raw=old.read_bytes()
    if sha(pins_raw)!=PINS_SHA or sha(raw)!=OLD_SHA:raise ValueError("Pinned public source or historical range metadata changed")
    pinned=json.loads(pins_raw)
    if pinned["schema"]!="open-invited-public-source-pins-v1" or sha(raw)!=pinned["previous_ranges_sha256"] or pinned["original_owner_files_used"] is not False:raise ValueError("Invalid historical range/source pins")
    rows=[json.loads(x) for x in raw.splitlines() if x]
    sources={s["key"]:s for s in pinned["sources"]}
    if len(rows)!=315 or len(sources)!=5 or {r["source_key"] for r in rows}!=set(sources):raise ValueError("Unexpected source bank")
    accepted=[];crosswalk=[];held=[];counts={}; catalog=[]
    for key,source in sorted(sources.items()):
        if source["license_url"]!=LICENSE or not source["license_deposit"] or not all(l["content-version"]=="vor" and l["URL"].replace("http://","https://").rstrip("/")==LICENSE.rstrip("/") for l in source["license_deposit"]):raise ValueError("Exact VoR CC BY source required")
        pages=extract(pdf_dir/(key+".pdf"),source)
        cat={k:source[k] for k in ("doi","title","authors","publisher","year","license_class")};catalog.append(cat)
        count=Counter(); intervals=defaultdict(list)
        for old_row in (r for r in rows if r["source_key"]==key):
            page=old_row["page"];length=old_row["end_char"]-old_row["start_char"]
            if old_row["doi"]!=source["doi"] or old_row["edition"]!=source["pdf_sha256"] or not 1<=page<=len(pages) or old_row["license_url"]!=LICENSE:raise ValueError("Historical geometry or edition mismatch")
            reason=None
            if not 60<=length<=LIMIT:reason="length_hold"
            elif not (hit:=locate(pages[page-1],length,old_row["sha256"])):reason="unmatched_or_ambiguous"
            else:
                lo,hi=hit;text=pages[page-1][lo:hi];reason=screen(text)
                if not reason and any(lo<y and x<hi for x,y in intervals[page]):reason="overlap_hold"
            if reason:
                count[reason]+=1;held.append({"alias":old_row["id"],"source":key,"reason":reason});continue
            intervals[page].append((lo,hi))
            # New profile & stable physical locator; never reuse old evidence IDs.
            attribution="; ".join(["; ".join(source["authors"]),str(source["year"]),source["title"],"DOI "+source["doi"],"CC BY 4.0; Unicode and whitespace normalized from pinned publisher PDF"])
            evidence=Evidence("oa-"+key,source["pdf_sha256"],f"{PROFILE}:p{page}:{lo}-{hi}",source["title"],text,source["citation_pdf_url"]+"#page="+str(page),page,source["doi"],None,attribution,LICENSE)
            v=asdict(evidence);v.pop("isbn")
            accepted.append({"evidence":v,"license_review":REVIEW+"-"+key,"transfer_approved":True})
            crosswalk.append({"alias":old_row["id"],"source":key,"id":evidence.id,"edition":evidence.edition,"physical_page":page,"start_char":lo,"end_char":hi,"text_sha256":sha(text.encode()),"normalized_page_sha256":sha(pages[page-1].encode()),"locator":evidence.locator,"url":evidence.url,"old_offset_matched":lo==old_row["start_char"],"characters":len(text)})
            count["admitted"]+=1
        counts[key]=dict(count)
    if len({x["id"] for x in crosswalk})!=len(crosswalk) or not 1<=len(crosswalk)<=500:raise ValueError("Invalid release size or duplicate ID")
    pack=canonical({"schema":SCHEMA,"review_reference":REVIEW,"excerpts":accepted})
    cat=canonical({"schema":"ecargo-public-bibliography-v1","scope":"public_metadata_only","publications":catalog})
    receipt={"scope":"independent public CC BY candidate; no live recipient grant","source_count":len(sources),"source_pages":sum(s["pages"] for s in sources.values()),"historical_rows":len(rows),"excerpts":len(accepted),"characters":sum(x["characters"] for x in crosswalk),"counts":counts,"release_sha256":sha(pack),"catalog_sha256":sha(cat),"source_pins_sha256":sha(pins.read_bytes()),"all_ids_sha256":sha(canonical(sorted(x["id"] for x in crosswalk))),"profile":PROFILE,"crosswalk":crosswalk,"held":held,"owner_index_read":False,"model_calls":0,"external_transfer":False}
    write(out/"release.json",pack);write(out/"catalog.json",cat);write(out/"release-receipt.json",canonical(receipt))
    return receipt

def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__)
    p.add_argument("--pdf-directory",required=True,type=Path);p.add_argument("--output",required=True,type=Path)
    args=p.parse_args();r=build(args.pdf_directory,args.output)
    print(json.dumps({k:v for k,v in r.items() if k not in ("crosswalk","held")}))
if __name__=="__main__":main()
