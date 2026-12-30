"""On-device Cloudflare JWT/capability origin tests; no external Cloudflare or model."""
import argparse,asyncio,json,secrets,socket,ssl,sys,tempfile,time
from pathlib import Path
import jwt,httpx2,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener,sha,canonical
from app.evidence.owner_cf_access import Settings,assemble,config_for,secure_path
from app.evidence.owner_private_scope import REMOTE_SCHEMA,RECIPIENT
from app.evidence.public_bibliography import parse_catalog

HOST="mcp-owner-probe.example.invalid";RESOURCE="https://"+HOST+"/mcp";ISSUER="https://fixture.cloudflareaccess.com"
OWNER="owner@example.invalid";SUBJECT="fixture-owner-subject";AUD="a"*64

def run(a):
    rows=parse_catalog(a.catalog.read_bytes());assert len(rows)==26
    with tempfile.TemporaryDirectory(prefix="owner-cf-ondevice-") as td:
        root=Path(td);ca,res,_=certs(root)
        cat=root/"catalog.json";cat.write_bytes(a.catalog.read_bytes())
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("Unknown signing key")
            return signer.public_key()
        def assertion(**changes):
            now=int(time.time());doc=dict(iss=ISSUER,aud=[AUD],email=OWNER,sub=SUBJECT,type="app",iat=now,nbf=now-1,exp=now+120)|changes
            return jwt.encode(doc,signer,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        calls=0
        for mode in ("empty","private"):
            cap=secrets.token_hex(32);probe=root/(mode+"-probe.json")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));sock.listen(16);port=sock.getsockname()[1]
                common=dict(mode=mode,resource=RESOURCE,issuer=ISSUER,audience=AUD,owner_email=OWNER,owner_subject=SUBJECT if mode=="private" else "",capability_sha256=sha(cap.encode()),capability_expires_at=int(time.time())+180,listen_port=port,catalog=cat,catalog_sha256=sha(cat.read_bytes()),server_certificate=res[0],server_private_key=res[1],probe_receipt=probe)
                if mode=="private":
                    grant=root/"grant.json";receipt=root/"receipt.jsonl"
                    s=Settings(**common,index=a.index,index_sha256=a.index_sha,grant=grant,grant_sha256="0"*64,receipt=receipt)
                    value=dict(schema=REMOTE_SCHEMA,recipient=RECIPIENT,index_sha256=a.index_sha,approval="on-device-no-external-fixture",question_sha256="b"*64,nonce=secrets.token_hex(32),expires_at=int(time.time())+180,authority_sha256=s.authority_sha)
                    raw=canonical(value);grant.write_bytes(raw);s=Settings(**(s.__dict__|{"grant_sha256":sha(raw)}))
                else:s=Settings(**common)
                app,close=assemble(s,key_loader=getkey)
                url=f"https://127.0.0.1:{port}/mcp"
                def headers(token=None,capability=cap,bearer=None):
                    h={"Host":HOST,"Accept":"application/json, text/event-stream"}
                    if token:h["Cf-Access-Jwt-Assertion"]=token
                    if capability:h["X-Ecargo-Owner-Lease"]=capability
                    if bearer:h["Authorization"]=bearer
                    return h
                async def exercise():
                    nonlocal calls
                    body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,follow_redirects=False) as http:
                        invalid=[headers(),headers(assertion(),capability="0"*64),headers(assertion(email="other@example.invalid")),headers(assertion(aud=["c"*64])),headers(assertion(exp=int(time.time())-10)),headers(assertion(),bearer="Bearer browser-cookie-not-oauth")]
                        if mode=="private":invalid.append(headers(assertion(sub="other")))
                        for h in invalid:
                            result=await http.post(url,json=body,headers=h);assert result.status_code==401
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers=headers(assertion())) as http:
                        async with Client(streamable_http_client(url,http_client=http)) as cl:
                            assert {t.name for t in (await cl.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
                            doi="10.1002/9781119693123"
                            d=await cl.call_tool("describe_publication",{"doi":doi});calls+=1
                            assert d.structured_content["publication"]==rows[doi]
                            found=await cl.call_tool("search",{"query":doi});calls+=1
                            if mode=="empty":
                                assert found.structured_content=={"results":[]}
                                wrong=await cl.call_tool("fetch",{"id":"ev1_"+"0"*64});calls+=1;assert wrong.is_error
                            else:
                                assert found.structured_content["results"]
                                fr=await cl.call_tool("fetch",{"id":found.structured_content["results"][0]["id"]});calls+=1;assert not fr.is_error
                                d=fr.structured_content;assert d["metadata"]["doi"]==doi and len(d["text"])<=520
                                h=sha(d["text"].encode());rec=json.loads(receipt.read_text().splitlines()[-1]);assert h==rec["excerpt_sha256"] and rec["locator"]==d["metadata"]["locator"]
                                grant.write_bytes(b"{}")
                                rr=await cl.call_tool("search",{"query":doi});calls+=1;assert rr.structured_content=={"results":[]}
                    return len(invalid)
                try:
                    with listener(uvicorn.Server(config_for(app,s)),sock):n=asyncio.run(exercise())
                finally:close()
                if mode=="empty":
                    assert json.loads(probe.read_text())=={"verified_subject":SUBJECT,"verified_owner":True,"edge_bearer_forwarded":False,"signed_assertion_verified":True}
                    empty=n
                else:private=n
        print(json.dumps(dict(empty_no_index=True,empty_auth_denials=empty,private_auth_denials=private,sdk_calls=calls,exact_actual_local_excerpt=1,private_revoke_passed=True,external_transfer=0,model_calls=0,public_listener=False)))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha",required=True);p.add_argument("--catalog",type=Path,required=True);run(p.parse_args())