"""Planned local TLS rotation and outage acceptance using actual F1 / isolated PG."""
from __future__ import annotations
import argparse
import asyncio
import json
import importlib.util
import os
from pathlib import Path
import secrets
import socket
import ssl
import tempfile
import time

import httpx2
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from app.evidence.candidate_runtime import build_candidate, DSN_ENV
spec=importlib.util.spec_from_file_location("n2_run",Path(__file__).with_name("run.py"))
runner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
e2,f1,f3,validate_fixture,sdk_session=(runner.e2,runner.f1,runner.f3,runner.validate_fixture,runner.sdk_session)
from mtls import credentials
from proxy import frontend,trusted_upstream,PRM


def bind(port=0):
    s=socket.socket()
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",port))
    return s

def sslcontext(ca,cert=None,key=None):
    ctx=ssl.create_default_context(cafile=str(ca))
    if cert is not None:ctx.load_cert_chain(str(cert),str(key))
    assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
    return ctx

def make_keys(path):
    path.mkdir(mode=0o700)
    ca,cert,key=f3.tls_assets(path)
    upstream_ca,upstream_cert,upstream_key,client_cert,client_key=credentials(path)
    return (ca,cert,key,upstream_ca,upstream_cert,upstream_key,client_cert,client_key)

def reject_get(url,ctx):
    with httpx2.Client(verify=ctx,trust_env=False,timeout=5) as client:
        try:client.get(url)
        except httpx2.TransportError:return True
        raise AssertionError("Retired or untrusted TLS credential accepted unexpectedly")

async def query(endpoint,origin,bearer,ctx,item):
    async with sdk_session(endpoint,origin,bearer,ctx,"legacy") as c:
        assert {t.name for t in (await c.list_tools()).tools}=={"search","fetch"}
        found=await c.call_tool("search",{"query":item.doi})
        assert not found.is_error and [x["id"] for x in found.structured_content["results"]]==[item.id]
        res=await c.call_tool("fetch",{"id":item.id})
        assert not res.is_error
        f1.assert_doc(res.structured_content,item,endpoint)
        return {"protocol":c.protocol_version,"tool_calls":2,"exact":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("fixture-dir","pg-bin","scratch","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    trace={"scope":"planned restart; actual F1, local TLS and mTLS, disposable PG; no active-session continuity tested","external_host_calls":0,"model_calls":0}
    corpus=validate_fixture(a.fixture_dir)
    with tempfile.TemporaryDirectory(prefix="n2-rotation-") as tmp, e2.private_cluster(a.pg_bin.resolve(),a.scratch.resolve()) as owner:
        root=Path(tmp)
        # Reserve initial canonical and private upstream endpoints, reused after each clean stop.
        first_front,first_back=bind(),bind()
        front_port=first_front.getsockname()[1];up_port=first_back.getsockname()[1]
        origin=f"https://127.0.0.1:{front_port}";resource=origin+"/mcp"
        upstream=f"https://127.0.0.1:{up_port}"
        old=make_keys(root/"epoch1");new=make_keys(root/"epoch2")
        assert old[0].read_bytes()!=new[0].read_bytes() and old[3].read_bytes()!=new[3].read_bytes()
        stored=e2.index(owner,corpus,None)
        item=next(x for _,x in stored.values() if x.source=="agra")
        dsn=f1.authorize_connection(owner)
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        (root/"public.pem").write_bytes(signer.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        issuer="https://issuer.example.invalid/n2-rotation"
        cfg=root/"candidate.json";registry=root/"registry.json"
        f1.save(cfg,{"issuer":issuer,"resource":resource,"public_keys":{"fixture":"public.pem"},
                     "clients":["local-test"],"registry":"registry.json","db_role":f1.ROLE,"retrieval_mode":"bm25"})
        now=int(time.time());jti=secrets.token_hex(16)
        snapshot={"subjects":{"reader":e2.READER},"active_tokens":[{"subject":"reader","client_id":"local-test","jti":jti,"expires_at":now+300}]}
        f1.save(registry,snapshot)
        token=jwt.encode({"iss":issuer,"aud":resource,"sub":"reader","iat":now-1,"exp":now+240,"jti":jti,"client_id":"local-test","scope":"evidence:read"},signer,algorithm="RS256",headers={"kid":"fixture","typ":"at+jwt"})
        for idx,keys in enumerate((old,new),1):
            ca,cert,key,up_ca,up_cert,up_key,cl_cert,cl_key=keys
            client_ctx=sslcontext(ca);peer_ctx=sslcontext(up_ca,cl_cert,cl_key)
            previous=os.environ.get(DSN_ENV);os.environ[DSN_ENV]=dsn
            try:app=build_candidate(cfg,transport_profile="local_https")
            finally:
                if previous is None:os.environ.pop(DSN_ENV,None)
                else:os.environ[DSN_ENV]=previous
            marker=secrets.token_urlsafe(32).encode();counters={"front_forwarded":0,"upstream_accepted":0}
            prox=frontend(resource,upstream,peer_ctx,marker,counters)
            wrapped=trusted_upstream(app,resource,marker,counters)
            front=first_front if idx==1 else bind(front_port)
            back=first_back if idx==1 else bind(up_port)
            with front,back,f3.serving(prox,front,ssl_certfile=str(cert),ssl_keyfile=str(key)):
                # The upstream is not yet serving: ordinary health request gets 503,
                # not a successful readiness, an OAuth challenge or a redirect.
                # Close reserved upstream socket temporarily if not listening: OS
                # connection refusal is expected when a socket is bound but not listening.
                with httpx2.Client(verify=client_ctx,trust_env=False,timeout=5) as http:
                    status=http.get(origin+"/healthz")
                    assert status.status_code==503 and "no-store" in status.headers["cache-control"]
                trace[f"epoch{idx}_upstream_unavailable"]=503
                with f3.serving(wrapped,back,ssl_certfile=str(up_cert),ssl_keyfile=str(up_key),
                                ssl_cert_reqs=ssl.CERT_REQUIRED,ssl_ca_certs=str(up_ca)):
                    with httpx2.Client(verify=client_ctx,trust_env=False,timeout=5) as http:
                        assert http.get(origin+"/healthz").json()=={"status":"ready"}
                        prm=http.get(origin+PRM)
                        assert prm.status_code==200 and prm.json()["resource"]==resource and prm.json()["authorization_servers"]==[issuer]
                        f1.save(registry,{"invalid":True})
                        failure=http.get(origin+"/healthz")
                        assert failure.status_code==503 and failure.json()=={"status":"unavailable"}
                        f1.save(registry,snapshot)
                        assert http.get(origin+"/healthz").json()=={"status":"ready"}
                    trace[f"epoch{idx}_registry_failure_and_recovery"]=True
                    trace[f"epoch{idx}_sdk"]=asyncio.run(query(resource,origin,token,client_ctx,item))
                    if idx==2:
                        # Ordinary fresh client with only the retired root has no
                        # valid trust chain for the replacement leaf.
                        assert reject_get(origin+PRM,sslcontext(old[0]))
                        trace["fresh_client_old_front_root_refused"]=True
                        # Client retains old mTLS certificate but trusts new server CA;
                        # new upstream's client trust store should reject it.
                        assert reject_get(upstream+PRM,sslcontext(up_ca,old[6],old[7]))
                        trace["fresh_connection_retired_upstream_client_cert_refused"]=True
                        assert reject_get(upstream+PRM,sslcontext(up_ca))
                        trace["fresh_connection_no_upstream_client_cert_refused"]=True
                    assert counters["front_forwarded"]==counters["upstream_accepted"]
                    trace[f"epoch{idx}_forwarded"]=counters["front_forwarded"]
            # SDK and HTTP clients intentionally closed before restart. No existing
            # session was carried across certificate replacement.
        trace.update(same_canonical_resource=True,distinct_temporary_cas=True,planned_clean_restart=True,
                     in_flight_or_existing_session_behavior="not evaluated; all clients closed before rotation")
    trace.update(ephemeral_keys_and_pg_removed=True,listeners_stopped=True)
    with a.out.open("x") as f:json.dump(trace,f,indent=2);f.write("\n")
    print(json.dumps(trace,indent=2))

if __name__=="__main__":main()
