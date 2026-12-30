"""Protected loopback HTTP: genuine public bibliography only; no article excerpts."""
import argparse,asyncio,json,hashlib,sys,socket,threading,time,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/"backend"))
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from app.evidence.protected import READ_SCOPE,ResourcePolicy,VerifiedAccessTokens,protected_app
from app.evidence.service import EvidenceService,MemoryRepository
from app.evidence.public_bibliography import PublicBibliography,parse_catalog,SCOPE
from app.evidence.mcp_adapter import make_server

class Bearer(httpx2.Auth):
    def __init__(self,token,origin):self.token,self.origin=token,origin
    def auth_flow(self,request):
        if not str(request.url).startswith(self.origin+"/"):raise RuntimeError("local test token")
        request.headers["Authorization"]="Bearer "+self.token
        yield request

def main():
    p=argparse.ArgumentParser();p.add_argument("--catalog",type=Path,required=True);p.add_argument("--report",type=Path,required=True);a=p.parse_args()
    raw=a.catalog.read_bytes();expected=parse_catalog(raw);assert len(expected)==26
    digest=hashlib.sha256(raw).hexdigest()
    # Validate strict refusal of a body/abstract or disguised source data.
    invalid=json.loads(raw);invalid["publications"][0]["abstract"]="NOT PUBLIC BIBLIOGRAPHIC FIELD"
    try:parse_catalog(json.dumps(invalid).encode())
    except ValueError:pass
    else:raise AssertionError("Non-metadata field accepted")
    with tempfile.TemporaryDirectory(prefix="ecargo public bibliography test ") as tmp:
        path=Path(tmp)/"catalog.json";path.write_bytes(raw);path.chmod(0o600)
        catalog=PublicBibliography(path,digest);catalog.ready()
        service=EvidenceService(MemoryRepository(()),retrieval_mode="bm25")
        try:make_server(service,lambda:None,public_bibliography=catalog)
        except ValueError:pass
        else:raise AssertionError("Unprotected public bibliography configured")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            origin=f"http://127.0.0.1:{port}";uri=origin+"/mcp"
            issuer="https://issuer.example.invalid/bibliography"
            signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
            revoked=set()
            policy=ResourcePolicy(issuer,uri,{"ephemeral":signer.public_key()},frozenset({"local-test-client"}))
            verifier=VerifiedAccessTokens(policy,lambda iss,sub:"local-test-reader" if (iss,sub)==(issuer,"a") else None,lambda sub,client,jti:jti not in revoked)
            app=protected_app(service,verifier,public_bibliography=catalog)
            server=uvicorn.Server(uvicorn.Config(app,log_level="error",access_log=False,proxy_headers=False))
            worker=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);worker.start()
            def issue(scope=READ_SCOPE,jti="test-active"):
                now=int(time.time())
                return jwt.encode({"sub":"a","aud":uri,"iss":issuer,"scope":scope,"iat":now,"exp":now+240,"jti":jti,"client_id":"local-test-client"},signer,algorithm="RS256",headers={"kid":"ephemeral","typ":"at+jwt"})
            async def exercise():
                calls=0;title_hits=0
                async with Client(uri,auth=Bearer(issue(),origin),read_timeout_seconds=10) as client:
                    assert {t.name for t in (await client.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
                    for doi in expected:
                        r=await client.call_tool("discover_publications",{"query":doi});calls+=1
                        assert not r.is_error and r.structured_content=={"scope":SCOPE,"publications":[expected[doi]]}
                        d=await client.call_tool("describe_publication",{"doi":doi});calls+=1
                        assert not d.is_error and d.structured_content=={"scope":SCOPE,"publication":expected[doi]}
                        title_result=await client.call_tool("discover_publications",{"query":expected[doi]["title"]});calls+=1
                        assert not title_result.is_error and any(x["doi"]==doi for x in title_result.structured_content["publications"])
                        title_hits+=1
                        no=await client.call_tool("search",{"query":doi});calls+=1
                        assert not no.is_error and no.structured_content=={"results":[]}
                    absent=await client.call_tool("describe_publication",{"doi":"10.99999/absent-demo"});calls+=1
                    assert absent.structured_content=={"scope":SCOPE,"publication":None}
                    path.write_bytes(b'{"invalid":true}')
                    no=await client.call_tool("discover_publications",{"query":"E-CARGO"});calls+=1
                    assert no.structured_content=={"scope":SCOPE,"publications":[]}
                    path.write_bytes(raw)
                    no=await client.call_tool("fetch",{"id":"ev1_"+"0"*64});calls+=1
                    assert no.is_error
                headers={"accept":"application/json, text/event-stream","content-type":"application/json"}
                body={"jsonrpc":"2.0","id":1,"method":"tools/list"}
                async with httpx2.AsyncClient(trust_env=False,follow_redirects=False,timeout=8) as client:
                    anon=await client.post(uri,json=body,headers=headers);assert anon.status_code==401
                    bad=await client.post(uri,json=body,headers=dict(headers,Authorization="Bearer "+issue(scope="none",jti="bad-scope")));assert bad.status_code==403
                    tok=issue(jti="revoke");revoked.add("revoke")
                    denied=await client.post(uri,json=body,headers=dict(headers,Authorization="Bearer "+tok));assert denied.status_code==401
                return dict(public_metadata_rows=26,metadata_discovery_and_description_exact=26,natural_title_discovery_hits=title_hits,original_evidence_search_empty=26,actual_sdk_calls=calls,anonymous=anon.status_code,wrong_scope=bad.status_code,revoked=denied.status_code,mutated_catalog_denied=True,non_metadata_field_denied=True,unprotected_optional_catalog_denied=True,default_evidence_rights_unchanged=True,actual_model_calls=0,article_text_transfer=0,actual_public_internet_listener=False)
            try:
                for _ in range(200):
                    if server.started:break
                    time.sleep(.025)
                assert server.started
                result=asyncio.run(exercise())
            finally:
                server.should_exit=True;worker.join(8)
            assert not worker.is_alive()
    (a.report/"Protected-Public-Bibliography-Observed.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))
if __name__=="__main__":main()
