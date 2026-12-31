"""Pinned local article-outline/layout metadata; existing evidence scope only."""
from __future__ import annotations
from collections import defaultdict
import json,re,unicodedata
from .owner_private_scope import sha,canonical
from .owner_cf_access import secure_path
from .owner_private_remote import digest,strict_pairs
from .invited_sections import Section

SCHEMA="invited-exact-article-layout-sections-v1"
ROMAN={"I":1,"II":2,"III":3,"IV":4,"V":5,"VI":6,"VII":7,"VIII":8,"IX":9,"X":10,"XI":11,"XII":12,"XIII":13,"XIV":14,"XV":15}

def normalize(t):
    return " "+" ".join(re.findall(r"[\w+\-]+",unicodedata.normalize("NFKC",t).casefold()))+" "

def key(number):
    if number in ROMAN:return ("roman",(ROMAN[number],))
    if re.fullmatch(r"\d{1,2}(?:\.\d{1,2}){0,3}",number):return ("decimal",tuple(map(int,number.split("."))))
    raise ValueError("Invalid numbered heading")

def validated(doc,rows,release_sha):
    if set(doc)!={"schema","release_sha256","records"} or doc["schema"]!=SCHEMA or doc["release_sha256"]!=release_sha or not isinstance(doc["records"],list) or len(doc["records"])>500:
        raise ValueError("Exact pinned article structure schema required")
    result=[];seen=set();groups=defaultdict(list)
    for item in doc["records"]:
        if set(item)!={"number","title","source","edition","page","evidence_id","verification"} or item["verification"]!="numbered_layout_exact_body":
            raise ValueError("Invalid article structure record")
        r=rows.get(item["evidence_id"])
        if r is None or r.id not in getattr(rows,"limited_ids",()) or r.isbn or r.source!=item["source"] or r.edition!=item["edition"] or r.page!=item["page"]:
            raise ValueError("Article evidence identity mismatch")
        n=item["number"];title=item["title"];style,order=key(n)
        if not isinstance(title,str) or not 3<=len(title)<=120 or normalize(n+" "+title) not in normalize(r.text):
            raise ValueError("Heading not exactly present in current eligible passage")
        slot=(r.source,r.edition,style,order)
        if slot in seen:raise ValueError("Duplicate section number")
        seen.add(slot)
        groups[(r.source,r.edition,style)].append((order,r.page))
        result.append(Section(n,title,None,None,r,"numbered_layout_exact_body"))
    for values in groups.values():
        top={x[0][0] for x in values if len(x[0])==1}
        if not {1,2,3}<=top:raise ValueError("No corroborating top-level numbering sequence")
        ordered=sorted(values)
        if any(ordered[i][1]>ordered[i+1][1] for i in range(len(ordered)-1)):raise ValueError("Nonmonotonic structure")
        if any(len(o)>1 and o[0] not in top for o,_ in values):raise ValueError("Subsection parent unavailable")
    return tuple(result)

def read_article_structure(path,expected,rows,release_sha):
    secure_path(path)
    if not digest(expected) or path.stat().st_size>512*1024:raise ValueError("Invalid structure bounds")
    raw=path.read_bytes()
    if sha(raw)!=expected:raise ValueError("Pinned article structure changed")
    return validated(json.loads(raw,object_pairs_hook=strict_pairs),rows,release_sha)
