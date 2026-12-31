"""Candidate general lightweight retrieval for already-authorized snapshots.

No deployment switch; experiment only. Uses no question bank, source mapping,
provider, global corpus statistics, or additional dependency.
"""
from __future__ import annotations
import math,re,unicodedata
from collections import Counter
from .service import lexical
from .identifiers import occurrences

STOP=frozenset("a an and are as at be been being but by can could did do does for from had has have how i if in is it its may me might more most no not of on or our s shall she should so than that the their them then there these they this those to was we were what when where which who why will with would you your".split())

def tokens(s):
    return [t for t in re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",s).casefold()) if t not in STOP]

def corpus_fields(rows):
    return [(Counter(tokens(r.text)),Counter(tokens(r.title))) for r in rows]

def field_bm25(query,rows):
    if not rows:return []
    if occurrences(query):return lexical(query,rows)
    terms=sorted(set(tokens(query)));fields=corpus_fields(rows)
    lengths=[(sum(b.values()),sum(t.values())) for b,t in fields]
    avg=[max(1.,sum(v[i] for v in lengths)/len(rows)) for i in (0,1)]
    dfs={q:sum(q in b or q in t for b,t in fields) for q in terms}
    idf={q:math.log1p((len(rows)-df+.5)/(df+.5)) for q,df in dfs.items() if df}
    rank=[]
    for row,(body,title),(lb,lt) in zip(rows,fields,lengths):
        score=0.
        for q,w in idf.items():
            tf=body[q]/(.25+.75*lb/avg[0])+.25*title[q]/(.25+.75*lt/avg[1])
            if tf:score+=w*2.2*tf/(tf+1.2)
        if score:rank.append((-score,row.id))
    return [i for _,i in sorted(rank)]

def grams(words):
    result=Counter()
    for w in words:
        p="^"+w+"$"
        result.update(p[i:i+3] for i in range(len(p)-2))
    return result

def char_tfidf(query,rows):
    if not rows:return []
    if occurrences(query):return lexical(query,rows)
    q=grams(tokens(query))
    if not q:return []
    ds=[];df=Counter()
    for r in rows:
        b=grams(tokens(r.text));t=grams(tokens(r.title));d={x:b[x]+.25*t[x] for x in sorted(set(b)|set(t))}
        ds.append(d);df.update(d.keys())
    # The sublinear transform 1+log(tf) is negative for fractional title-only
    # tf; use log1p to preserve monotone nonnegative weighting for fractional tf.
    idf={x:1.+math.log((1.+len(rows))/(1.+v)) for x,v in df.items()}
    def weighted(d):return {x:math.log1p(d[x])*idf[x] for x in sorted(d) if x in idf}
    v=weighted(q);norm=math.sqrt(math.fsum(x*x for x in v.values()))
    if not norm:return []
    rank=[]
    for row,d in zip(rows,ds):
        w=weighted(d);denom=norm*math.sqrt(math.fsum(x*x for x in w.values()))
        score=math.fsum(v[x]*w.get(x,0.) for x in v)/denom if denom else 0.
        if score>=.12:rank.append((-score,row.id))
    return [i for _,i in sorted(rank)]

def field_char_rrf(query,rows):
    if occurrences(query):return lexical(query,rows)
    total={}
    for r in (field_bm25(query,rows),char_tfidf(query,rows)):
        for pos,i in enumerate(r[:20],1):total[i]=total.get(i,0.)+1./(60+pos)
    return sorted(total,key=lambda i:(-total[i],i))
