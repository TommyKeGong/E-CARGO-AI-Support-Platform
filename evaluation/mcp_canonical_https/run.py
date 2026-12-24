"""Actual F1 runtime / disposable native PG / local TLS to private mutual-TLS upstream."""
from __future__ import annotations
import argparse
import asyncio
from contextlib import asynccontextmanager
from hashlib import sha256
from importlib.metadata import version
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import stat
import tempfile
import time
import unicodedata

import httpx2
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pypdf import PdfReader
from sqlalchemy import delete,insert,text
from app.evidence.candidate_runtime import build_candidate, read_settings, DSN_ENV
from app.evidence.sql_repository import grants
from proxy import frontend,trusted_upstream,PRM
from mtls import credentials

ROOT=Path(__file__).resolve().parents[2]

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
f1=module("f1n2","evaluation/mcp_candidate_smoke/run.py")
f3=module("f3n2","evaluation/mcp_https_proxy/run.py")
e2=f1.e2

def validate_fixture(folder):
    # Existing frozen source bytes/spans only; do not load its old query/qrels file.
    corpus_path=folder/"corpus.jsonl"
    assert sha256(corpus_path.read_bytes()).hexdigest()=="cacf45f2c9d2446391256ed60949fc89b076bc6879c6c61df1c61684cdd7ed6d"
    rows=e2.read_jsonl(corpus_path)
    # One previously approved span from each paper by fixed lexicographic ID,
    # not a query-dependent selection. Other excerpt reader is distinct.
    chosen=[min((r for r in rows if r["paper"]==k),key=lambda r:r["id"]) for k in sorted(e2.ARTS)]
    for row in chosen:
        s=e2.ARTS[row["paper"]]; source=folder/(row["paper"]+".pdf")
        assert sha256(source.read_bytes()).hexdigest()==s["sha256"]==row["edition"]
        pdf=PdfReader(source);assert len(pdf.pages)==s["pages"] and row["doi"]==s["doi"]
        raw=pdf.pages[row["page"]-1].extract_text()
        p=" ".join(unicodedata.normalize("NFKC",re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",raw)).split())
        assert p[row["start_char"]:row["end_char"]]==row["text"]
        assert sha256(row["text"].encode()).hexdigest()==row["sha256"]
    return chosen

def expect_bad(config,profile="loopback"):
    try:read_settings(config,transport_profile=profile)
    except (ValueError,TypeError):return
    raise AssertionError("Unexpected profile acceptance")

@asynccontextmanager
async def sdk_session(resource,origin,token,ctx,mode):
    async with httpx2.AsyncClient(verify=ctx,trust_env=False,follow_redirects=False,
                                  timeout=10,auth=f1.LocalBearer(origin,token)) as http:
        async with streamable_http_client(resource,http_client=http) as (reader,writer):
            async with ClientSession(reader,writer,read_timeout_seconds=20) as client:
                init=await (client.initialize() if mode=="legacy" else client.discover())
                assert init.instructions and client.server_info.name=="E-CARGO Evidence"
                yield client

async def exercise(origin,issuer,registry,snapshot,tokens,stored,owner,ctx,trace):
    resource=origin+"/mcp"
    a,b=(next(x for _,x in stored.values() if x.source==k) for k in ("agra","training"))
    headers={"accept":"application/json, text/event-stream","content-type":"application/json"}
    req={"jsonrpc":"2.0","id":1,"method":"tools/list"}
    async with httpx2.AsyncClient(verify=ctx,trust_env=False,follow_redirects=False,timeout=10) as http:
        ready=await http.get(origin+"/healthz");assert ready.status_code==200 and ready.json()=={"status":"ready"}
        assert "no-store" in ready.headers["cache-control"]
        prm=await http.get(origin+PRM)
        assert prm.status_code==200 and prm.json()["resource"]==resource
        assert prm.json()["authorization_servers"]==[issuer] and "evidence:read" in prm.json()["scopes_supported"]
        peer=prm.extensions["network_stream"].get_extra_info("ssl_object")
        assert peer and peer.version() in {"TLSv1.2","TLSv1.3"}
        trace.update(health=200,metadata=200,canonical_resource_exact=True,issuer_exact=True,tls=peer.version())
        anon=await http.post(resource,json=req,headers=headers)
        assert anon.status_code==401 and "location" not in anon.headers
        assert origin+PRM in anon.headers["www-authenticate"]
        trace["anonymous_challenge"]=401
        for label,expected in (("expired",401),("no_scope",403),("other_resource",401)):
            res=await http.post(resource,json=req,headers={**headers,"Authorization":"Bearer "+tokens[label]})
            assert res.status_code==expected
            trace[label]=res.status_code
        # Ordinary deployment forwarding metadata does not determine the configured URL.
        met2=await http.get(origin+PRM,headers={"X-Forwarded-Proto":"https","X-Forwarded-Host":"127.0.0.1","Origin":origin})
        assert met2.status_code==200 and met2.json()==prm.json()
        trace["ordinary_forwarding_metadata_ignored"]=True
        for mode in ("legacy","modern"):
            async with sdk_session(resource,origin,tokens["one"],ctx,mode) as c:
                assert {t.name for t in (await c.list_tools()).tools}=={"search","fetch"}
                search=await c.call_tool("search",{"query":a.doi})
                assert not search.is_error and search.structured_content=={"results":[a.listing()]}
                got=await c.call_tool("fetch",{"id":a.id})
                assert not got.is_error
                receipt=f1.assert_doc(got.structured_content,a,resource)
                assert receipt.startswith(resource+"/receipts/")
                auth={"Authorization":"Bearer "+tokens["one"]}
                page=await http.get(receipt,headers=auth)
                assert page.status_code==200 and "no-store" in page.headers["cache-control"]
                assert "default-src 'none'" in page.headers["content-security-policy"] and page.headers["referrer-policy"]=="no-referrer"
                parsed=f1.QuoteReader();parsed.feed(page.text);parsed.close();parsed.verify(got.structured_content)
                assert (await http.get(receipt)).status_code==401
                no=await c.call_tool("search",{"query":b.doi})
                assert not no.is_error and no.structured_content=={"results":[]}
                denied=await c.call_tool("fetch",{"id":b.id})
                unknown=await c.call_tool("fetch",{"id":"ev1_"+"f"*64})
                assert denied.is_error and unknown.is_error and denied.content==unknown.content
                trace[mode]={"protocol":c.protocol_version,"tool_calls":5,"exact_excerpt_sha256":sha256(a.text.encode()).hexdigest(),"receipt_exact":True,"cross_reader_denied_same_as_unknown":True}
        async with sdk_session(resource,origin,tokens["two"],ctx,"legacy") as c:
            own=await c.call_tool("search",{"query":b.doi})
            assert not own.is_error and own.structured_content=={"results":[b.listing()]}
            doc=await c.call_tool("fetch",{"id":b.id})
            assert not doc.is_error
            rb=f1.assert_doc(doc.structured_content,b,resource)
            with owner.begin() as conn:
                conn.execute(delete(grants).where(grants.c.principal=="n2-reader-b",grants.c.item_id==b.id))
            revoked=await c.call_tool("fetch",{"id":b.id})
            assert revoked.is_error and (await http.get(rb,headers={"Authorization":"Bearer "+tokens["two"]})).status_code==404
            trace["pg_grant_revoked_active_sdk_session"]=True
            trace["second_reader_calls"]=3
        updated={**snapshot,"active_tokens":[]}
        f1.save(registry,updated)
        rejected=await http.post(resource,json=req,headers={**headers,"Authorization":"Bearer "+tokens["one"]})
        assert rejected.status_code==401 and (await http.get(receipt,headers=auth)).status_code==401
        trace["token_registry_revocation"]=401
        f1.save(registry,{"invalid":True})
        assert (await http.get(origin+"/healthz")).status_code==503
        f1.save(registry,updated)
        assert (await http.get(origin+"/healthz")).json()=={"status":"ready"}
        trace["readiness_registry_failure_recovery"]=True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("fixture-dir","pg-bin","scratch","out"):p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    chosen=validate_fixture(args.fixture_dir)
    trace={"scope":"isolated F1 candidate native PG, two pinned public CC BY excerpts, TLS loopback / private mutually authenticated TLS upstream",
           "front_forwarded":0,"upstream_accepted":0}
    with tempfile.TemporaryDirectory(prefix="n2-") as temp, e2.private_cluster(args.pg_bin.resolve(),args.scratch.resolve()) as owner, socket.socket() as front, socket.socket() as back:
        work=Path(temp);assert stat.S_IMODE(work.stat().st_mode)==0o700
        stored=e2.index(owner,chosen,None)
        b=next(x for _,x in stored.values() if x.source=="training")
        with owner.begin() as conn:
            conn.execute(delete(grants).where(grants.c.principal==e2.READER,grants.c.item_id==b.id))
            conn.execute(insert(grants),{"principal":"n2-reader-b","item_id":b.id})
            assert conn.scalar(text("SELECT count(*) FROM mcp_excerpt_vectors"))==0
        dsn=f1.authorize_connection(owner)
        front.bind(("127.0.0.1",0)); endpoint=f"https://127.0.0.1:{front.getsockname()[1]}"
        canonical=endpoint+"/mcp"
        back.bind(("127.0.0.1",0)); backend=f"https://127.0.0.1:{back.getsockname()[1]}"
        ca,cert,key=f3.tls_assets(work)
        up_ca,up_cert,up_key,client_cert,client_key=credentials(work)
        upstream_context=ssl.create_default_context(cafile=str(up_ca))
        upstream_context.load_cert_chain(str(client_cert),str(client_key))
        assert upstream_context.check_hostname and upstream_context.verify_mode==ssl.CERT_REQUIRED
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        (work/"public.pem").write_bytes(signer.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        issuer="https://issuer.example.invalid/n2-fixture"
        conf={"issuer":issuer,"resource":canonical,"public_keys":{"fixture":"public.pem"},"clients":["local-test"],
              "registry":"registry.json","db_role":f1.ROLE,"retrieval_mode":"bm25"}
        cfg=work/"candidate.json";registry=work/"registry.json";f1.save(cfg,conf)
        now=int(time.time());subjects={"one":e2.READER,"two":"n2-reader-b"}
        rows=[{"subject":k,"client_id":"local-test","jti":secrets.token_hex(16),"expires_at":now+300} for k in subjects]
        snapshot={"subjects":subjects,"active_tokens":rows};f1.save(registry,snapshot)
        expect_bad(cfg) # Existing loopback profile must still reject HTTPS config.
        assert read_settings(cfg,transport_profile="local_https").resource==canonical
        # Ordinary operator misconfiguration checks; no live exploit attempts.
        for value in ("https://example.invalid/mcp","http://127.0.0.1:8000/mcp","https://127.0.0.1/mcp","https://127.0.0.1:8000/mcp/"):
            f1.save(cfg,{**conf,"resource":value});expect_bad(cfg,"local_https")
        f1.save(cfg,{**conf,"issuer":"http://127.0.0.1:9000/issuer"});expect_bad(cfg,"local_https")
        f1.save(cfg,conf)
        assert read_settings(cfg,transport_profile="local_https").resource==canonical
        f1.save(cfg,{**conf,"resource":"http://127.0.0.1:8000/mcp"})
        assert read_settings(cfg).resource=="http://127.0.0.1:8000/mcp"
        f1.save(cfg,conf)
        trace["config_validation_and_legacy_unchanged"]=True
        def sign(i=0,exp=None,aud=canonical,scope="evidence:read"):
            r=rows[i]
            return jwt.encode({"iss":issuer,"aud":aud,"sub":r["subject"],"iat":now-1,"exp":exp or now+240,
                               "jti":r["jti"],"client_id":r["client_id"],"scope":scope},signer,
                              algorithm="RS256",headers={"kid":"fixture","typ":"at+jwt"})
        tokens={"one":sign(),"two":sign(1),"expired":sign(exp=now-1),"no_scope":sign(scope=""),
                "other_resource":sign(aud="http://127.0.0.1:8000/mcp")}
        previous=os.environ.get(DSN_ENV)
        os.environ[DSN_ENV]=dsn
        try: app=build_candidate(cfg,transport_profile="local_https")
        finally:
            if previous is None:os.environ.pop(DSN_ENV,None)
            else:os.environ[DSN_ENV]=previous
        marker=secrets.token_urlsafe(32).encode()
        wrapped=trusted_upstream(app,canonical,marker,trace)
        proxied=frontend(canonical,backend,upstream_context,marker,trace)
        with f3.serving(wrapped,back,ssl_certfile=str(up_cert),ssl_keyfile=str(up_key),ssl_cert_reqs=ssl.CERT_REQUIRED,ssl_ca_certs=str(up_ca)), f3.serving(proxied,front,ssl_certfile=str(cert),ssl_keyfile=str(key)):
            # Verify ordinary certificate trust and hostname checks, no trust-store change.
            with httpx2.Client(trust_env=False,timeout=5) as system:
                try:system.get(endpoint+PRM)
                except httpx2.ConnectError as e:assert "CERTIFICATE_VERIFY_FAILED" in str(e).upper()
                else:raise AssertionError("Unexpected default trust")
            ctx=ssl.create_default_context(cafile=str(ca));assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
            trace["default_trust_rejects_fixture_leaf"]=True
            # Ordinary TLS client trusts the upstream CA but has no client identity.
            bare=ssl.create_default_context(cafile=str(up_ca))
            with httpx2.Client(verify=bare,trust_env=False,timeout=5) as direct:
                try:direct.get(backend+PRM)
                except httpx2.TransportError:pass
                else:raise AssertionError("Upstream accepted unauthenticated TLS client")
            trace["upstream_without_client_certificate_refused"]=True
            asyncio.run(exercise(endpoint,issuer,registry,snapshot,tokens,stored,owner,ctx,trace))
            assert trace["front_forwarded"]==trace["upstream_accepted"]
        trace.update(private_dir_mode="0700",upstream_mutual_tls=True,upstream_loopback=True,frontend_loopback=True,
                     fixture_excerpt_vectors=0,official_sdk=version("mcp"),model_calls=0,external_host_calls=0)
    trace.update(listeners_stopped=True,ephemeral_config_keys_and_pg_removed=True)
    with args.out.open("x") as f:json.dump(trace,f,indent=2);f.write("\n")
    print(json.dumps(trace,indent=2))

if __name__=="__main__":main()
