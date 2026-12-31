"""Synthetic native TLS exact TOC/body-heading navigation regression."""
import argparse,asyncio,json,os,socket,ssl,tempfile,time
from pathlib import Path
from types import SimpleNamespace
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write,HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,Store,assemble,read_config,read_release
from app.evidence.invited_limited_release import SCHEMA
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.invited_sections import build_sections,rank_sections
from app.evidence.invited_article_structure import SCHEMA as ARTICLE_SCHEMA,validated

def run(candidate):
    with tempfile.TemporaryDirectory(prefix="sections-fixture-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        texts={1:"Contents "+ " ".join(f"1.{i} Alpha topic letter {chr(64+i)} {i+2}" for i in range(1,6)),
               2:"Contents "+ " ".join(f"1.{i} Alpha topic letter {chr(64+i)} {i+2}" for i in range(6,11))}
        for i in range(1,11):texts[i+2]=f"1.{i} Alpha topic letter {chr(64+i)}. Synthetic precise section body for verification."
        for pg in (13,14,15):texts[pg]="Synthetic filler page, no section title."
        def row(pg,t):return dict(source="fictional-section-source",edition="fixture-edition",locator=f"p{pg}:0-{len(t)}",title="Fictional Section Navigation",text=t,url=f"https://owner-local.invalid/document/fictional-section-source#page={pg}",page=pg,doi="10.99999/fictional-sections",isbn=None)
        public=json.loads((candidate/"release.json").read_bytes())
        article_titles=["Fictional Introduction","Fictional Methods","Fictional Results"]
        article_rows=[]
        for pg,title in enumerate(article_titles,1):
            t=f"{pg}. {title}. Synthetic verification text."
            article_rows.append(dict(source="fictional-article-source",edition="fixture-article-edition",locator=f"p{pg}:0-{len(t)}",title="Fictional Article",text=t,url=f"https://owner-local.invalid/document/fictional-article-source#page={pg}",page=pg,doi="10.99999/fictional-article",isbn=None))
        pack=dict(schema=SCHEMA,review_reference="fixture-review",recipient_emails=[A,B],owner_index_sha256="1"*64,public_release_sha256=sha(canonical(public)),public_release=public,limited_excerpts=[row(pg,t) for pg,t in texts.items()]+article_rows)
        catsha=write(root/"catalog.json",(candidate/"catalog.json").read_bytes());relsha=write(root/"release.json",canonical(pack))
        rows=read_release(root/"release.json",relsha)
        verified=build_sections([rows[i] for i in rows.limited_ids]);assert len(verified)==10,len(verified)
        article=[r for r in rows.values() if r.source=="fictional-article-source"]
        meta=dict(schema=ARTICLE_SCHEMA,release_sha256=relsha,records=[dict(number=str(r.page),title=article_titles[r.page-1],source=r.source,edition=r.edition,page=r.page,evidence_id=r.id,verification="numbered_layout_exact_body") for r in article])
        assert len(validated(meta,rows,relsha))==3
        bad=json.loads(canonical(meta));bad["records"][0]["title"]="Invented heading"
        try:validated(bad,rows,relsha)
        except ValueError:pass
        else:raise AssertionError("Invented structural heading accepted")
        article_sha=write(root/"article.json",canonical(meta))
        # Partial grants must not expose source navigation metadata from a
        # section unless both TOC and body evidence IDs are currently granted.
        x,n,v=rank_sections(verified,"Alpha",{verified[0].target.id});assert not x and n==v==0
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=catsha,release="release.json",release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name,article_navigation="article.json",article_navigation_sha256=article_sha)))
        cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        for email,sub in ((A,SUBA),(B,SUBB)):store.invite(email,"fixture-only",int(time.time())+3600);store.enroll(email,sub)
        store.set_scope(A,SUBA,"fixture-review",list(rows))
        store.set_scope(B,SUBB,"fixture-review",[verified[0].target.id])
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):assert kid=="fixture";return key.public_key()
        def header(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,bounded_queue=True,inline_receipts=True,stream_compat=True)
        async def exercise(url):
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(A,SUBA),timeout=15) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(B,SUBB),timeout=15) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a, Client(streamable_http_client(url,http_client=hb)) as b:
                    r=await a.call_tool("navigate_sections",{"query":"Alpha","source_identifier":"10.99999/fictional-sections"})
                    assert not r.is_error,r.content
                    result=r.structured_content;assert len(result["sections"])==10 and result["accessible_verified_sections"]==10
                    item=result["sections"][0];assert item["printed_page"]==item["physical_page"]==3
                    for field in ("toc_evidence","heading_evidence"):
                        ref=item[field];assert ref["url"]==RESOURCE+"/receipts/"+ref["id"]
                        q=await a.call_tool("fetch",{"id":ref["id"]});assert not q.is_error and q.structured_content["text"]==rows[ref["id"]].text
                    r=await b.call_tool("navigate_sections",{"query":"Alpha"});assert r.structured_content["sections"]==[] and r.structured_content["accessible_verified_sections"]==0
                    r=await a.call_tool("navigate_sections",{"query":"Alpha","source_identifier":"10.99999/other"});assert r.structured_content["sections"]==[]
                    r=await a.call_tool("navigate_sections",{"query":"Alpha","offset":10});assert r.structured_content["sections"]==[]
                    ar=await a.call_tool("navigate_sections",{"query":"Fictional","source_identifier":"10.99999/fictional-article"})
                    assert not ar.is_error and len(ar.structured_content["sections"])==3
                    v=ar.structured_content["sections"][0];assert v["verification"]=="numbered_layout_exact_body" and v["toc_evidence"] is None and v["printed_page"] is None
                    x=await a.call_tool("fetch",{"id":v["heading_evidence"]["id"]});assert not x.is_error and x.structured_content["text"]==rows[v["heading_evidence"]["id"]].text
                    assert store.status(A)["usage"]["used"]["searches"]==4 and store.status(A)["usage"]["used"]["fetches"]==3
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port));sock.listen(16);server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        return {"verified_synthetic_sections":len(verified)+3,"actual_sdk_calls":8,"direct_exact_toc_and_heading_fetches":3,"layout_title_mismatch_rejected":True,"partial_scope_denied":True,"wrong_identifier_empty":True,"terminal_page_empty":True,"real_invitees":False,"external_transfers":0}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);a=p.parse_args();print(json.dumps(run(a.candidate)))
