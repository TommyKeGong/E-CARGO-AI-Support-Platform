"""Build metadata-only catalog from separately verified public DOI lookup records."""
import argparse,json,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.public_bibliography import SCHEMA,SCOPE,parse_catalog

def main():
    p=argparse.ArgumentParser();p.add_argument("--review",type=Path,required=True);p.add_argument("--owner-v2",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    review=json.loads(a.review.read_bytes());owner=json.loads(a.owner_v2.read_bytes())
    accepted={x["document_id"]:x["work_doi"] for x in owner["documents"]}
    rows=[]
    for x in review:
        assert x["metadata_verified"] and accepted[x["document_id"]]==x["doi"]
        vor=[l.get("URL","").lower() for l in x["licenses"] if l.get("content-version")=="vor"]
        if any("creativecommons.org/licenses/by-nc-nd/4.0" in v for v in vor):lic="cc-by-nc-nd-4.0-vor"
        elif any("creativecommons.org/licenses/by/4.0" in v for v in vor):lic="cc-by-4.0-vor-metadata"
        elif vor:lic="publisher-standard-vor"
        elif any(l.get("content-version")=="tdm" for l in x["licenses"]):lic="tdm-record-not-redistribution"
        else:lic="other-or-unverified"
        authors=[" ".join((i.get("given",""),i.get("family",""))).strip() for i in x["authors"] if i.get("family")]
        rows.append(dict(doi=x["doi"],title=x["title"],authors=authors,publisher=x["publisher"],year=x["publication_date_parts"][0][0],license_class=lic))
    raw=json.dumps(dict(schema=SCHEMA,scope=SCOPE,publications=sorted(rows,key=lambda x:x["doi"])),ensure_ascii=True,sort_keys=True,separators=(",",":")).encode()
    assert len(parse_catalog(raw))==26 and not a.output.exists()
    a.output.write_bytes(raw)
    print(json.dumps({"public_metadata_rows":len(rows),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"body_abstract_or_local_identifiers":False,"external_evidence_grants":0}))
if __name__=="__main__":main()
