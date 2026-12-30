"""Actual on-device owner index plus two TLS loopback listeners, no article export."""
from __future__ import annotations
import argparse,asyncio,base64,hashlib,json,secrets,socket,ssl,sys,tempfile,threading,time
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import anyio,httpx2,uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from ipaddress import ip_address
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_private_remote import Settings,assemble,config_for
from app.evidence.owner_private_scope import REMOTE_SCHEMA,RECIPIENT,canonical,sha
from app.evidence.public_bibliography import parse_catalog

HOST="mcp-owner.example.invalid";ISSUER_HOST="issuer-owner.example.invalid"
RESOURCE=f"https://{HOST}/mcp";ISSUER=f"https://{ISSUER_HOST}/academic";ENDPOINT=f"https://{ISSUER_HOST}/introspect"
CLIENT="owner-receiver-fixture";SUBJECT="owner-subject-fixture";VERIFIER="resource-verifier-fixture"

def certs(root):
    now=datetime.now(timezone.utc);key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Local temporary owner CA")])
    ca=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=20)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256())
    ca_path=root/"ca.pem";ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    def leaf(label,san):
        k=rsa.generate_private_key(public_exponent=65537,key_size=2048);n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,label)])
        cert=x509.CertificateBuilder().subject_name(n).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=20)).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName([san]),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(key,hashes.SHA256())
        cp=root/(label+".pem");kp=root/(label+"-key.pem");cp.write_bytes(cert.public_bytes(serialization.Encoding.PEM));kp.write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));return cp,kp
    return ca_path,leaf("resource",x509.IPAddress(ip_address("127.0.0.1"))),leaf("issuer",x509.DNSName(ISSUER_HOST))

@contextmanager
def listener(server,sock):
    t=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);t.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.025)
        assert server.started
        yield
    finally:
        server.should_exit=True;t.join(10);assert not t.is_alive()

def run(a):
    raw=a.catalog.read_bytes();rows=parse_catalog(raw);assert len(rows)==26
    with tempfile.TemporaryDirectory(prefix="ecargo local owner https test ") as td:
        root=Path(td);ca,res,issuer=certs(root)
        # Copy only already independently verified public metadata into this
        # local fixture, never the private source index.
        catalog=root/"catalog.json";catalog.write_bytes(raw)
        secret=secrets.token_hex(32);basic="Basic "+base64.b64encode((VERIFIER+":"+secret).encode()).decode()
        active={};issuer_calls=0
        def issue(**kw):
            t=secrets.token_urlsafe(32);active[t]=dict(active=True,iss=ISSUER,aud=RESOURCE,sub=SUBJECT,client_id=CLIENT,scope="evidence:read",token_type="Bearer",exp=int(time.time())+180,iat=int(time.time()),**{})|kw;return t
        async def introspect(request):
            nonlocal issuer_calls
            issuer_calls+=1
            assert request.headers.get("host")==ISSUER_HOST
            if request.headers.get("authorization")!=basic:return JSONResponse({"active":False},status_code=401)
            q=parse_qs((await request.body()).decode("ascii"),strict_parsing=True)
            return JSONResponse(active.get(q.get("token",[""])[0],{"active":False}),headers={"Cache-Control":"no-store"})
        with socket.socket() as ins,socket.socket() as srv:
            ins.bind(("127.0.0.1",0));ins.listen(16);srv.bind(("127.0.0.1",0));srv.listen(16)
            port=srv.getsockname()[1]
            grant=root/"grant.json";receipt=root/"receipt.jsonl"
            s=Settings(RESOURCE,ISSUER,ENDPOINT,CLIENT,SUBJECT,VERIFIER,port,a.index,a.index_sha,grant,"0"*64,receipt,catalog,sha(raw),ca,res[0],res[1])
            obj=dict(schema=REMOTE_SCHEMA,recipient=RECIPIENT,index_sha256=a.index_sha,approval="local-only-test-no-external-host",question_sha256="1"*64,nonce=secrets.token_hex(32),expires_at=int(time.time())+200,authority_sha256=s.authority_sha)
            g=canonical(obj);grant.write_bytes(g);s=Settings(**(s.__dict__|{"grant_sha256":sha(g)}))
            # A plain previous stdio grant cannot activate a remote transport.
            bad=canonical({k:v for k,v in obj.items() if k!="authority_sha256"}|{"schema":"owner-codex-one-answer-v1"})
            grant.write_bytes(bad)
            try:assemble(Settings(**(s.__dict__|{"grant_sha256":sha(bad)})),secret)
            except ValueError:pass
            else:raise AssertionError("STDIO grant wrongly accepted")
            grant.write_bytes(g)
            original=anyio.connect_tcp
            async def connect(remote_host,remote_port,**kw):
                if remote_host==ISSUER_HOST and remote_port==443:return await original("127.0.0.1",ins.getsockname()[1],**kw)
                if remote_host=="127.0.0.1":return await original(remote_host,remote_port,**kw)
                raise AssertionError("Nonfixture network blocked")
            issuer_app=Starlette(routes=[Route("/introspect",introspect,methods=["POST"])])
            iss=uvicorn.Server(uvicorn.Config(issuer_app,host="127.0.0.1",ssl_certfile=str(issuer[0]),ssl_keyfile=str(issuer[1]),log_level="error",access_log=False,proxy_headers=False))
            trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.minimum_version=ssl.TLSVersion.TLSv1_2;trust.load_verify_locations(cafile=str(ca))
            async def exercise():
                url=f"https://127.0.0.1:{port}/mcp";calls=0;total=0;seen=set();client_receipts={};unused=None;tokens=[issue(),issue()]
                async def call(cl,tool,args):
                    nonlocal calls
                    calls+=1;return await cl.call_tool(tool,args)
                async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers={"Host":HOST,"Authorization":"Bearer "+tokens[0]}) as h1,httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers={"Host":HOST,"Authorization":"Bearer "+tokens[1]}) as h2:
                    async with Client(streamable_http_client(url,http_client=h1)) as c1,Client(streamable_http_client(url,http_client=h2)) as c2:
                        assert {t.name for t in (await c1.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
                        # Metadata-only catalog independently covers all 26, never grants a body.
                        for doi,row in rows.items():
                            rr=await call(c1,"describe_publication",{"doi":doi})
                            assert not rr.is_error and rr.structured_content["publication"]==row
                        unknown=await call(c2,"fetch",{"id":"ev1_"+"0"*64});assert unknown.is_error
                        # Four actual studies (book + three papers), two independent
                        # authenticated sessions sharing the one budget.
                        for i,doi in enumerate(["10.1002/9781119693123","10.1109/tcss.2022.3153364","10.1109/tase.2019.2908762","10.1016/j.future.2021.08.010"]):
                            c=c1 if i%2==0 else c2
                            rr=await call(c,"search",{"query":doi});assert not rr.is_error and rr.structured_content["results"]
                            item=rr.structured_content["results"][0]["id"];seen.add(item)
                            if i==0:unused=rr.structured_content["results"][1]["id"]
                            fr=await call(c,"fetch",{"id":item});assert not fr.is_error
                            d=fr.structured_content;assert d["metadata"]["doi"]==doi and len(d["text"])<=520
                            total+=len(d["text"]);client_receipts[item]={"excerpt_sha256":sha(d["text"].encode()),"page":d["metadata"]["pdf_page"],"locator":d["metadata"]["locator"],"edition":d["metadata"]["edition"],"doi":d["metadata"]["doi"]}
                        assert len(seen)==4 and total<=2080
                        extra=await call(c2,"fetch",{"id":unused});assert extra.is_error
                        assert service.calls==9 and service.active()
                        grant.write_bytes(b"{}");assert not service.active()
                        rr=await call(c1,"search",{"query":"role assignment"});assert rr.structured_content=={"results":[]}
                body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
                async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,follow_redirects=False) as http:
                    for token,host,status in [(None,HOST,401),(issue(sub="other"),HOST,401),(issue(client_id="other"),HOST,401),(issue(aud="https://wrong.invalid"),HOST,401),(issue(scope="none"),HOST,401),(tokens[0],"wrong.invalid",400)]:
                        hdr={"Host":host,"Accept":"application/json, text/event-stream"}
                        if token:hdr["Authorization"]="Bearer "+token
                        response=await http.post(url,json=body,headers=hdr);assert response.status_code==status
                    active[tokens[0]]={"active":False}
                    response=await http.post(url,json=body,headers={"Host":HOST,"Accept":"application/json, text/event-stream","Authorization":"Bearer "+tokens[0]});assert response.status_code==401
                    metadata=await http.get(url.replace("/mcp","/.well-known/oauth-protected-resource/mcp"),headers={"Host":HOST});assert metadata.status_code==200 and metadata.json()["resource"]==RESOURCE
                return dict(client_receipts=client_receipts,metadata_works=26,actual_distinct_sources_fetched=4,official_sdk_calls=calls,local_fixture_chars=total,shared_budget_fifth_fetch_denied=True,revoked_search_empty=True,authority_negative_controls=7,metadata_discovery=True,actual_external_article_transfer=0,actual_model_calls=0)
            with patch.object(anyio,"connect_tcp",connect),listener(iss,ins):
                app,service=assemble(s,secret)
                try:
                    with listener(uvicorn.Server(config_for(app,s)),srv):result=asyncio.run(exercise())
                finally:service.close()
            logs=[json.loads(x) for x in receipt.read_text(encoding="utf-8").splitlines()]
            observed={x["id"]:{k:x[k] for k in ("excerpt_sha256","page","locator","edition","doi")} for x in logs if x["tool"]=="fetch"}
            assert observed==result.pop("client_receipts");receipt.unlink()
            grant.write_bytes(g)
            try:assemble(s,secret)
            except FileExistsError:pass
            else:raise AssertionError("Consumed grant replay accepted")
            assert len([x for x in logs if x["tool"]=="fetch"])==4
            assert any(x["tool"]=="fetch_denied" and x["reason"]=="budget" for x in logs)
            assert all("text" not in x for x in logs)
            result.update(exact_client_receipts=4,lease_revoked_before_call_budget_exhaustion=True,issuer_tls_calls=issuer_calls,consumed_grant_replay_denied=True,previous_stdio_grant_denied=True,receipt_has_no_body=True,public_listener=False,database_started=False)
            a.output.write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps(result))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",required=True,type=Path);p.add_argument("--index-sha",required=True);p.add_argument("--catalog",required=True,type=Path);p.add_argument("--output",required=True,type=Path);run(p.parse_args())