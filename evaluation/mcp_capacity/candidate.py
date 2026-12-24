"""Experimental owner-materialized lexical projection. Not imported by runtime."""
from collections import Counter
import re

from sqlalchemy import text
from app.evidence.service import EvidenceService, _tokens
from app.evidence.sql_repository import permitted_select, decoded, SQLRepository

LIMIT = 3000

def projection(record):
    item = decoded(record)
    if item is None:
        return None
    freq = Counter(_tokens(f"{item.title} {item.text} {item.doi or ''} {item.isbn or ''}"))
    return {"item_id": item.id, "record": dict(record), "freq": dict(freq), "doclen": sum(freq.values())}

def create_projection(owner):
    with owner.begin() as conn:
        conn.exec_driver_sql("""CREATE TABLE capacity_terms (
            item_id varchar(68) PRIMARY KEY, record jsonb NOT NULL,
            freq jsonb NOT NULL, doclen int NOT NULL CHECK (doclen>=0))""")

def index_principal(owner, principal):
    from psycopg.types.json import Jsonb
    with owner.begin() as conn:
        rows = conn.execute(permitted_select(principal)).mappings()
        payload = [p for r in rows if (p:=projection(r)) is not None]
        for p in payload:
            p["record"] = Jsonb(p["record"])
            p["freq"] = Jsonb(p["freq"])
        if payload:
            conn.exec_driver_sql("""INSERT INTO capacity_terms VALUES
              (%(item_id)s, %(record)s, %(freq)s, %(doclen)s)
              ON CONFLICT(item_id) DO NOTHING""", payload)

class SQLCandidate(EvidenceService):
    def __init__(self, engine):
        super().__init__(SQLRepository(engine), retrieval_mode="bm25")
        self.engine = engine

    def search(self, principal, query):
        if not isinstance(query,str) or not 1 <= len(query.strip()) <= 512 or len(query)>512:
            raise ValueError("Query must contain 1 to 512 characters")
        doi = re.search(r"\b10\.\d{4,9}/[^\s]+", query, re.I)
        isbn = re.search(r"\bISBN(?:-1[03])?[\s:]+([0-9X][0-9X -]{8,20}[0-9X])", query,re.I)
        scope = dict(doi=doi.group().rstrip(".,;").casefold() if doi else None,
                     isbn=re.sub(r"[\s-]", "", isbn[1]).upper() if isbn else None)
        id_match = re.search(r"\bev1_[0-9a-f]{64}\b",query)
        if id_match:
            scope["item_id"]=id_match.group()
        if not principal:
            return {"results":[]}
        # A trusted owner pre-validates projection using Python Evidence.id and tokenization.
        # Exact current record equality prevents stale or altered indexed text/metadata serving.
        # MATERIALIZED enforces membership prior to aggregate stats and match scoring.
        stmt = permitted_select(principal, **scope).limit(LIMIT+1)
        comp = stmt.compile(dialect=self.engine.dialect)
        sql = f"""
        WITH visible AS MATERIALIZED ({comp.string}),
        eligible AS MATERIALIZED (
          SELECT v.item_id,t.freq,t.doclen
          FROM visible v JOIN capacity_terms t ON t.item_id=v.item_id AND t.record=to_jsonb(v)
        ), totals AS (
          SELECT count(*) AS n, greatest(1.0,avg(doclen))::float8 AS avglen FROM eligible
        ), terms AS (SELECT q,ord FROM unnest(%(terms)s::text[]) WITH ORDINALITY AS u(q,ord)),
        hits AS MATERIALIZED (
           SELECT e.item_id,e.doclen,t.q,t.ord,(e.freq->>t.q)::int AS tf
           FROM eligible e CROSS JOIN terms t WHERE e.freq ? t.q
        ), idf AS (
           SELECT q,ln(1.0+(totals.n-count(*)+0.5)/(count(*)+0.5))::float8 AS w
           FROM hits CROSS JOIN totals GROUP BY q,totals.n
        ), scores AS (
           SELECT item_id, sum(w*2.2*tf/(tf+1.2*(0.25+0.75*doclen/totals.avglen)) ORDER BY ord) AS score
           FROM hits JOIN idf USING(q) CROSS JOIN totals GROUP BY item_id
        ), winners AS (
           SELECT e.item_id,coalesce(s.score,0) AS score FROM eligible e LEFT JOIN scores s USING(item_id)
           WHERE s.score>0 OR (%(targeted)s AND NOT EXISTS (SELECT 1 FROM scores))
           ORDER BY score DESC,e.item_id COLLATE "C" LIMIT 5
        )
        SELECT (SELECT count(*) FROM visible), (SELECT count(*) FROM eligible),
          coalesce(array(SELECT item_id FROM winners ORDER BY score DESC,item_id COLLATE "C"), ARRAY[]::varchar[])
        """
        params = dict(comp.params, terms=list(set(_tokens(query))), targeted=bool(doi or isbn or id_match))
        with self.engine.connect() as conn:
            visible, eligible, ids=conn.exec_driver_sql(sql, params).one()
            if visible>LIMIT or visible!=eligible:
                raise RuntimeError("Scoped lexical projection unavailable")
            # Recheck each ranked ID and current exact provenance before returning even listing.
            rows = {}
            for key in ids:
                scoped = dict(scope,item_id=key)
                row=conn.execute(permitted_select(principal,**scoped)).mappings().one_or_none()
                if row is None or (item:=decoded(row)) is None:
                    raise RuntimeError("Scoped lexical projection changed")
                rows[key]=item
            return {"results":[rows[key].listing() for key in ids]}
