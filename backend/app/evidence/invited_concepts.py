"""Optional scoped acronym/term retrieval; no predefined E-CARGO taxonomy."""
from __future__ import annotations
from collections import defaultdict
import re
from .service import lexical,_tokens

def normalize_label(query):
    q=query.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:[-\u2010\u2011\u2013][A-Za-z0-9]+)*(?:\+{1,3})?",q) or len(q)>24:
        return None
    return re.sub(r"[-\u2010\u2011\u2013]","",q).upper()

def label_pattern(label):
    # Distinguish GRA from GRA+ and GRA++, accept hyphen-separated variants.
    chars=[re.escape(x) for x in label.rstrip("+")]
    stem=r"[-\u2010\u2011\u2013]?".join(chars)
    plus=re.escape(label[len(label.rstrip("+")):])
    return re.compile(r"(?<![A-Za-z0-9+])"+stem+plus+r"(?![A-Za-z0-9+])",re.I)

def acronym_lexical(query,rows,ranker=lexical):
    base=ranker(query,rows)
    label=normalize_label(query)
    if label is None:return base
    pattern=label_pattern(label)
    matches={x.id for x in rows if pattern.search(x.text)}
    if not matches:return base
    normalized=base if _tokens(query)==_tokens(label) else ranker(label,rows)
    ranking=list(dict.fromkeys(base+normalized))
    exact=[i for i in ranking if i in matches]
    exact.extend(sorted(matches-set(exact)))
    return exact+[i for i in ranking if i not in matches]

def candidate_terms(anchor,rows,limit=30,*,with_links=False,with_total=False,offset=0):
    if type(offset) is not int or not 0<=offset<=10000 or type(limit) is not int or not 1<=limit<=30:raise ValueError("Invalid bounded candidate page")
    anchor=normalize_label(anchor)
    if not anchor or len(anchor.strip("+"))<2:raise ValueError("Use a short acronym family label")
    # Extract written uppercase tokens only, including suffix/prefix/plus.
    # Repeated candidates are not a certified taxonomy. OCR and abbreviations
    # may produce aliases; host must fetch actual passages to verify meaning.
    pat=re.compile(r"(?<![A-Za-z0-9+])[A-Z][A-Z0-9]{1,17}(?:\+{1,3})?(?![A-Za-z0-9+])")
    stats=defaultdict(lambda:[set(),set(),0,[]])
    for row in rows:
        for term in set(pat.findall(row.text)):
            if anchor not in term:continue
            st=stats[term];st[0].add(row.source);st[1].add((row.source,row.page));st[2]+=1
            if with_links:st[3].append(row)
    candidates=[{"term":term,"sources":len(st[0]),"pages":len(st[1]),"windows":st[2]} for term,st in stats.items() if st[2]>=2 and len(st[1])>=2]
    result=sorted(candidates,key=lambda x:(-x["pages"],-x["windows"],x["term"]))[offset:offset+limit]
    if with_links:
        for candidate in result:
            term=candidate["term"];pattern=label_pattern(term)
            def score(row):
                matches=list(pattern.finditer(row.text));best=0
                for hit in matches:
                    lo=max(0,hit.start()-150);hi=min(len(row.text),hit.end()+150);window=row.text[lo:hi]
                    explicit=bool(re.search(r"\(\s*"+re.escape(term)+r"\s*\)|"+re.escape(term)+r"\s*\(",window,re.I))
                    cue=bool(re.search(r"\b(?:defined|definition|called|stands for|denotes|problem|model|method|approach)\b",window,re.I))
                    best=max(best,4*int(explicit)+2*int(cue))
                return (-best,-int(bool(row.isbn)),row.id)
            # Candidate is an exact issued ID, not verified definition. Prefer
            # nearby scholarly definition cues without assuming semantics.
            row=min(stats[term][3],key=score)
            candidate["evidence_candidate"]=row.listing()|{"physical_page":row.page or 0,"doi":row.doi or "","isbn":row.isbn or ""}
    return (result,len(candidates)) if with_total else result

def diversify(groups,cap=5):
    """Round-robin unique IDs across ranked subqueries; fixed total evidence cap."""
    seen=set();out=[[] for _ in groups]
    for rank in range(max((len(g) for g in groups),default=0)):
        for i,g in enumerate(groups):
            if rank>=len(g) or g[rank]["id"] in seen:continue
            row=g[rank];seen.add(row["id"]);out[i].append(row)
            if len(seen)>=cap:return out
    return out
