"""Independent sixth-source and separated previous coverage extension; no grants."""
from __future__ import annotations

import argparse,json,logging
from collections import Counter,defaultdict
from dataclasses import asdict
from pathlib import Path

from build_invited_open_evidence import canonical,sha,normalize,locate,screen,write,extract,PROFILE,LICENSE,PINS,PINS_SHA
from app.evidence.service import Evidence

ROOT=Path(__file__).resolve().parents[1]
V1_SHA="302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63"
V1_RECEIPT="521aec0a9f55fc19d7615a88946a4152a3aa692226d141876a9a9f894e44a64a"
GMR_PIN="evaluation/mcp_invited_open_expansion/gmraccf-source.json"
GMR_ROWS="evaluation/mcp_gmraccf_pool/approved-metadata.jsonl"
CE_ROWS="evaluation/mcp_coverage_expansion/source_editor/expansion-metadata.jsonl"
CE_ADMISSION="evaluation/mcp_coverage_expansion/admission.json"
PINS_EXTRA={GMR_PIN:"737f77ca2d37367513a1b1f24fa6374eca622f061cac8f174c19189748a8e9f5",GMR_ROWS:"97c79744b4fdf3de692421f05435481b6e57e180f46bb1f8f3314534c81855a4",CE_ROWS:"5d81535eeeb7b2fd83f1c6ceffa8517a0bd4403fde76eca59ed01c36b77b36af",CE_ADMISSION:"7e99567e3bd05d265ca6f900fc09fcf313d7a6321ca7bd2848ea65a1bf0ac10e"}

def read_pinned(name):
    raw=(ROOT/name).read_bytes()
    if sha(raw)!=PINS_EXTRA[name]:raise ValueError("Frozen reviewer/source metadata modified")
    return raw

def sciopen_extract(path,source):
    import pypdf
    if pypdf.__version__!="7.2.0":raise ValueError("Patched parser required")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    if path.is_symlink() or not path.is_file() or path.stat().st_size!=source["pdf_bytes"] or sha(path.read_bytes())!=source["pdf_sha256"] or source["crossref_license_deposit"] or source["license_url"]!=LICENSE:raise ValueError("Wrong exact SciOpen source or rights record")
    reader=pypdf.PdfReader(path)
    if len(reader.pages)!=source["pages"] or len(reader.pages)!=15:raise ValueError("Physical page mismatch")
    pages=[normalize(p.extract_text()) for p in reader.pages]
    first=pages[0].casefold();comp="".join(first.split())
    if source["doi"] not in comp or "creativecommons.org/licenses/by/4.0" not in comp or "creative commons attribution 4.0 international license" not in first or ("the author(s)" not in first and "the authors" not in first):raise ValueError("No exact DOI/CC BY 4.0 publisher PDF notice")
    return pages

def read_base(v1):
    pack=(v1/"release.json").read_bytes();receipt=(v1/"release-receipt.json").read_bytes()
    if sha(pack)!=V1_SHA or sha(receipt)!=V1_RECEIPT:raise ValueError("Exact admitted V1 required")
    r=json.loads(receipt);data=json.loads(pack);cat=json.loads((v1/"catalog.json").read_bytes())
    if sha((v1/"catalog.json").read_bytes())!=r["catalog_sha256"] or len(data["excerpts"])!=215:raise ValueError("Wrong base metadata")
    return data["excerpts"],r["crosswalk"],r["held"],cat["publications"]

def add(rows,source,pages,prior,review):
    accepted=[];crosswalk=[];held=[];intervals=defaultdict(list)
    key=source["key"]
    for v in prior:
        if v["source"]==key:intervals[v["physical_page"]].append((v["start_char"],v["end_char"]))
    for r in rows:
        page=r["page"];n=r["end_char"]-r["start_char"]
        if r["source_key"]!=key or r["doi"].casefold()!=source["doi"] or r["edition"]!=source["pdf_sha256"] or r["license_url"]!=LICENSE or not 1<=page<=len(pages):raise ValueError("Source identity mismatch")
        reason=None
        if not 60<=n<=520:reason="length_hold"
        elif not (hit:=locate(pages[page-1],n,r["sha256"])):reason="unmatched_or_ambiguous"
        else:
            a,b=hit;t=pages[page-1][a:b];reason=screen(t)
            if not reason and any(a<y and x<b for x,y in intervals[page]):reason="overlap_hold"
        if reason:
            held.append({"alias":r["id"],"source":key,"reason":reason});continue
        intervals[page].append((a,b))
        attribution="; ".join(["; ".join(source["authors"]),str(source["year"]),source["title"],"DOI "+source["doi"],"CC BY 4.0; Unicode and whitespace normalized from pinned publisher PDF"])
        e=Evidence("oa-"+key,source["pdf_sha256"],f"{PROFILE}:p{page}:{a}-{b}",source["title"],t,source["citation_pdf_url"]+"#page="+str(page),page,source["doi"],None,attribution,LICENSE)
        d=asdict(e);d.pop("isbn")
        accepted.append({"evidence":d,"license_review":review+"-"+key,"transfer_approved":True})
        crosswalk.append({"alias":r["id"],"source":key,"id":e.id,"edition":e.edition,"physical_page":page,"start_char":a,"end_char":b,"text_sha256":sha(t.encode()),"normalized_page_sha256":sha(pages[page-1].encode()),"locator":e.locator,"url":e.url,"old_offset_matched":a==r["start_char"],"characters":len(t)})
    return accepted,crosswalk,held

def emit(out,base,added,cross,held,catalog,stage,previous_sha):
    if not out.is_dir() or out.is_symlink() or any(out.iterdir()):raise ValueError("Fresh output required")
    all_rows=[*base,*added];ids=[r["id"] for r in cross]
    if len(ids)!=len(set(ids)) or len(cross)!=len(all_rows) or len(ids)>500:raise ValueError("Duplicate or excessive release")
    pack=canonical({"schema":"independently-reviewed-excerpts-v1","review_reference":"oa-20261231-independent-expansion-"+stage,"excerpts":all_rows})
    cat=canonical({"schema":"ecargo-public-bibliography-v1","scope":"public_metadata_only","publications":catalog})
    res={"stage":stage,"previous_release_sha256":previous_sha,"release_sha256":sha(pack),"catalog_sha256":sha(cat),"source_count":6,"source_pages":155,"excerpts":len(cross),"source_counts":dict(Counter(x["source"] for x in cross)),"new_excerpts":len(added),"characters":sum(x["characters"] for x in cross),"all_ids_sha256":sha(canonical(sorted(ids))),"crosswalk":cross,"held":held,"external_transfer":False,"actual_invitee_grants":0,"private_corpus_read":False}
    write(out/"release.json",pack);write(out/"catalog.json",cat);write(out/"release-receipt.json",canonical(res))
    print(json.dumps({k:v for k,v in res.items() if k not in ("crosswalk","held")},sort_keys=True))
    return res

def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    for n in ("base","pdf-directory","out-b","out-c"):p.add_argument("--"+n,type=Path,required=True)
    args=p.parse_args()
    old,cross,held,cat=read_base(args.base)
    source=json.loads(read_pinned(GMR_PIN));source.update(key="gmraccf",citation_pdf_url=source["pdf_url"])
    gmr=[json.loads(x) for x in read_pinned(GMR_ROWS).splitlines() if x]
    if len(gmr)!=69:raise ValueError("Wrong historical independent source pool")
    g,s,h=add(gmr,source,sciopen_extract(args.pdf_directory/"gmraccf.pdf",source),cross,"oa-20261231-sciopen-publisher-ccby")
    assert g
    cat.append({k:source[k] for k in ("doi","title","authors","publisher","year","license_class")})
    b=emit(args.out_b,old,g,[*cross,*s],[*held,*h],cat,"B",V1_SHA)
    admission=json.loads(read_pinned(CE_ADMISSION))
    candidates=[json.loads(x) for x in read_pinned(CE_ROWS).splitlines() if x]
    eligible=set(admission["eligible_ids"])
    selected=[row for row in candidates if row["id"] in eligible]
    if len(candidates)!=65 or len(selected)!=58 or len(eligible)!=58:raise ValueError("Wrong independent CE1 admission")
    mdpi=PINS.read_bytes()
    if sha(mdpi)!=PINS_SHA:raise ValueError("Wrong MDPI exact source pins")
    srcs={x["key"]:x for x in json.loads(mdpi)["sources"]}
    extra=[];extra_cross=[];extra_held=[]
    for key in ("offload","training"):
        m=srcs[key]
        x,y,z=add([r for r in selected if r["source_key"]==key],m,extract(args.pdf_directory/(key+".pdf"),m),[*cross,*s],"oa-20261231-ce1-public-author-prose")
        extra.extend(x);extra_cross.extend(y);extra_held.extend(z)
    emit(args.out_c,[*old,*g],extra,[*cross,*s,*extra_cross],[*held,*h,*extra_held],cat,"C",b["release_sha256"])
if __name__=="__main__":main()
