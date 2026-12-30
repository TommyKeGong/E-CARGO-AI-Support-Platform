"""Installed Linux operator/runtime smoke using one fictional index; no real papers."""
import asyncio,base64,json,os,secrets,socket,ssl,subprocess,sys,tempfile,threading,time,sqlite3,hashlib
from pathlib import Path
from datetime import datetime,timedelta,timezone
from ipaddress import ip_address
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import parse_qs
import anyio,httpx2,uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from ecargo_owner_remote.owner_private_remote import read_settings,assemble,config_for,PROFILE
from ecargo_owner_remote.owner_corpus import DDL,SCHEMA,PROFILE as EXTRACT,evidence,file_digest
from ecargo_owner_remote.mcp_adapter import _software_version
from ecargo_owner_remote.public_bibliography import SCHEMA as BIB_SCHEMA,SCOPE
HOST="mcp-fixture.example.invalid";ISSUER_HOST="issuer-fixture.example.invalid"
RESOURCE=f"https://{HOST}/mcp";ISSUER=f"https://{ISSUER_HOST}/academic";ENDPOINT=f"https://{ISSUER_HOST}/introspect"
def write(path,data):
    path.write_bytes(data);path.chmod(0o600)
def certs(root):
    now=datetime.now(timezone.utc);key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Fictional fixture CA")])
    ca=x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=20)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256())
    write(root/"ca.pem",ca.public_bytes(serialization.Encoding.PEM))
    for label,san in (("resource",x509.IPAddress(ip_address("127.0.0.1"))),("issuer",x509.DNSName(ISSUER_HOST))):
        k=rsa.generate_private_key(public_exponent=65537,key_size=2048);sub=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,label)])
        cert=x509.CertificateBuilder().subject_name(sub).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=20)).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName([san]),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(key,hashes.SHA256())
        write(root/(label+".pem"),cert.public_bytes(serialization.Encoding.PEM))
        write(root/(label+"-key.pem"),k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
@contextmanager
def listener(server,sock):
    t=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);t.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.025)
        assert server.started;yield
    finally:server.should_exit=True;t.join(10);assert not t.is_alive()
def run():
    with tempfile.TemporaryDirectory(prefix="owner-remote-installed-") as td:
        root=Path(td);root.chmod(0o700);certs(root)
        txt="Fictional fixture: cedar trains are painted amber."
        doi="10.99999/fixture-cedar";edition=hashlib.sha256(b"fictional edition").hexdigest()
        idx=root/"index.sqlite";db=sqlite3.connect(idx);db.executescript(DDL)
        db.executemany("INSERT INTO meta VALUES (?,?)",[("schema",SCHEMA),("profile",EXTRACT),("external_transfer","false")])
        db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)",("fixture",edition,"fictional.pdf","Fictional Cedar",1,"[]",doi,None,1,0))
        db.execute("INSERT INTO pages VALUES (?,?,?,?,?,?,?)",("fixture",1,hashlib.sha256(txt.encode()).hexdigest(),len(txt),"ok",1,0))
        ev=evidence("fixture",edition,1,0,len(txt),"Fictional Cedar",txt,doi)
        db.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,?)",(ev.id,"fixture",1,0,len(txt),txt,hashlib.sha256(txt.encode()).hexdigest(),0));db.commit();db.close();idx.chmod(0o600)
        bib=dict(schema=BIB_SCHEMA,scope=SCOPE,publications=[dict(doi=doi,title="Fictional Cedar",authors=["Fixture Author"],publisher="Fixture Publisher",year=2026,license_class="other-or-unverified")])
        raw=json.dumps(bib).encode();write(root/"catalog.json",raw);write(root/"question.txt",b"Explain the fictional cedar train.")
        bindir=Path(sys.executable).parent;checks=0
        def cli(name,*args,ok=True):
            nonlocal checks
            result=subprocess.run([str(bindir/name),*map(str,args)],cwd=root,env={"PATH":os.defpath},capture_output=True,text=True,timeout=20)
            assert (result.returncode==0)==ok,(name,result.returncode,result.stderr);checks+=1
            return json.loads(result.stdout) if ok else None
        with socket.socket() as authsock,socket.socket() as srv:
            authsock.bind(("127.0.0.1",0));authsock.listen(16);srv.bind(("127.0.0.1",0));srv.listen(16);port=srv.getsockname()[1]
            cfg=dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,endpoint=ENDPOINT,client="fixture-client",subject="fixture-subject",verifier_client="fixture-verifier",listen_port=port,index=idx.name,index_sha256=file_digest(idx),catalog="catalog.json",catalog_sha256=hashlib.sha256(raw).hexdigest(),issuer_ca="ca.pem",server_certificate="resource.pem",server_private_key="resource-key.pem")
            template=root/"template.json";write(template,json.dumps(cfg).encode())
            args=["--template",template,"--question-file",root/"question.txt","--prefix","reviewed","--approval","fictional smoke only"]
            cli("ecargo-owner-private-lease",*args,ok=False)
            assert not (root/"reviewed-grant.json").exists()
            r=cli("ecargo-owner-private-lease",*args,"--approve-private-remote");assert r["status"]=="reviewed_lease_created_not_started"
            config=root/r["config"];cli("ecargo-owner-private-lease",*args,"--approve-private-remote",ok=False)
            cli("ecargo-owner-private-remote","--config",config,"--validate-config-only",ok=False)
            assert cli("ecargo-owner-private-remote","--config",config,"--validate-config-only","--enable-owner-private-remote")["lease_consumed"] is False
            s=read_settings(config,enabled=True);secret=secrets.token_hex(32);token=secrets.token_urlsafe(32)
            async def introspect(req):
                assert req.headers["host"]==ISSUER_HOST
                basic="Basic "+base64.b64encode(("fixture-verifier:"+secret).encode()).decode()
                assert req.headers["authorization"]==basic
                p=parse_qs((await req.body()).decode());assert p["token"]==[token]
                return JSONResponse(dict(active=True,iss=ISSUER,aud=RESOURCE,sub="fixture-subject",client_id="fixture-client",scope="evidence:read",exp=int(time.time())+120,iat=int(time.time()),token_type="Bearer"))
            auth_app=Starlette(routes=[Route("/introspect",introspect,methods=["POST"])])
            issuer_server=uvicorn.Server(uvicorn.Config(auth_app,host="127.0.0.1",ssl_certfile=str(root/"issuer.pem"),ssl_keyfile=str(root/"issuer-key.pem"),log_level="error",access_log=False,proxy_headers=False))
            original=anyio.connect_tcp
            async def connect(remote_host,remote_port,**kw):
                if remote_host==ISSUER_HOST and remote_port==443:return await original("127.0.0.1",authsock.getsockname()[1],**kw)
                if remote_host=="127.0.0.1":return await original(remote_host,remote_port,**kw)
                raise RuntimeError("No external fixture transport")
            trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(root/"ca.pem"))
            app,service=assemble(s,secret)
            async def exercise():
                async with httpx2.AsyncClient(verify=trust,trust_env=False,headers={"Host":HOST,"Authorization":"Bearer "+token}) as http:
                    async with Client(streamable_http_client(f"https://127.0.0.1:{port}/mcp",http_client=http)) as cl:
                        a=await cl.call_tool("search",{"query":"cedar train"});assert not a.is_error
                        b=await cl.call_tool("fetch",{"id":a.structured_content["results"][0]["id"]});assert not b.is_error and b.structured_content["text"]==txt
                        c=await cl.call_tool("describe_publication",{"doi":doi});assert c.structured_content["publication"]["passage_access"]=="not_conveyed_by_catalog"
                        cli("ecargo-owner-private-lease","--revoke-config",config)
                        d=await cl.call_tool("search",{"query":"cedar"});assert d.structured_content=={"results":[]}
            with patch.object(anyio,"connect_tcp",connect),listener(issuer_server,authsock),listener(uvicorn.Server(config_for(app,s)),srv):asyncio.run(exercise())
            service.close()
            assert cli("ecargo-owner-private-lease","--revoke-config",config)["status"]=="already_revoked"
            assert _software_version()=="1.0.0+git.091253c388d1"
            return dict(installed_wheel=True,operator_cli_controls=checks,real_fixture_sdk_calls=4,consented_create_and_revoke=True,revocation_live=True,raw_private_source_transfer=0,model_calls=0,fictional_sources=1,public_listener=False)
if __name__=="__main__":print(json.dumps(run()))
