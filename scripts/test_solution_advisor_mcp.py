"""Exact independent brute-force oracle and native HTTPS SDK integration."""
import asyncio, itertools, json, random, socket, ssl, tempfile, time
from pathlib import Path
from types import SimpleNamespace
from dataclasses import asdict
import httpx2, jwt, uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs, listener
from test_invited_cf_access import private_dir,write,HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,RELEASE_SCHEMA,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.service import Evidence
from app.evidence.solution_advisor_mcp import Draft,Confirmation,assess,solve,digest

def base(**kw):
    x=dict(schema_version="assignment-v1",data_basis="fictional_test",agents=3,roles=2,agent_role_caps=[1,1,1],exact_role_demands=[1,1],objective="maximize_total_qualification",q_units=[[9000,8000],[7000,1000],[0,6000]],other_constraints="explicitly_none",domain="civilian_business_assignment")
    x.update(kw)
    return Draft.model_validate(x)

def oracle(d):
    best=None
    for binary in itertools.product((0,1),repeat=d.agents*d.roles):
        t=[binary[i*d.roles:(i+1)*d.roles] for i in range(d.agents)]
        if any(sum(t[i])>d.agent_role_caps[i] for i in range(d.agents)):continue
        if any(sum(t[i][j] for i in range(d.agents))!=d.exact_role_demands[j] for j in range(d.roles)):continue
        val=sum(t[i][j]*d.q_units[i][j]*(d.role_weights[j] if d.role_weights else 1) for i in range(d.agents) for j in range(d.roles))
        best=val if best is None else max(best,val)
    return best

def brute():
    rng=random.Random(981); counts={}
    for model in ("GRA","WGRA","GMRA"):
        counts[model]={"optimal":0,"infeasible":0}
        for case in range(100):
            caps=[rng.randrange(0,4 if model=="GMRA" else 2) for _ in range(3)]
            if model=="GMRA":caps[0]=3
            demands=[rng.randrange(4) for _ in range(3)]
            if case%2==0:
                demands=[0,0,0]
                for cap in caps:
                    for j in rng.sample(range(3),rng.randrange(cap+1)):demands[j]+=1
            d=base(roles=3,agent_role_caps=caps,exact_role_demands=demands,q_units=[[rng.randrange(10)*1000 for _ in range(3)] for _ in range(3)],objective="maximize_weighted_qualification" if model=="WGRA" else "maximize_total_qualification",role_weights=[rng.randrange(1,5) for _ in range(3)] if model=="WGRA" else None)
            ref=oracle(d);a=assess(d); r=solve(d,Confirmation(input_digest=digest(d),user_confirmed=True))
            assert r.candidate==model
            if ref is None:assert r.status=="infeasible";counts[model]["infeasible"]+=1
            else:assert r.status=="optimal" and r.verified_feasible and (r.weighted_sum_units if model=="WGRA" else r.qualification_sum_units)==ref;counts[model]["optimal"]+=1
    d=base(agents=50,roles=20,agent_role_caps=[2]*50,exact_role_demands=[5]*20,q_units=[[rng.randrange(10001) for _ in range(20)] for _ in range(50)])
    t=time.perf_counter();r=solve(d,Confirmation(input_digest=digest(d),user_confirmed=True));elapsed=time.perf_counter()-t
    assert r.status=="optimal" and len(r.assignments)==100
    return counts,round(elapsed*1000,2)

def native():
    with tempfile.TemporaryDirectory(prefix="advisor-fixture-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        e=Evidence("fictional","fixture-edition","p1:0-18","Fictional assignment","fictional evidence","https://doi.org/10.9999/fictional",1,"10.9999/fictional",None,"Generated fixture","https://creativecommons.org/licenses/by/4.0/")
        pack=dict(schema=RELEASE_SCHEMA,review_reference="fixture-review",excerpts=[dict(evidence={k:v for k,v in asdict(e).items() if k!="isbn"},license_review="fixture",transfer_approved=True)])
        relsha=write(root/"release.json",canonical(pack))
        catsha=write(root/"catalog.json",canonical(dict(schema="ecargo-public-bibliography-v1",scope="public_metadata_only",publications=[dict(doi=e.doi,title=e.title,authors=["Fictional author"],publisher="Fixture",year=2026,license_class="other-or-unverified")])))
        rows=read_release(root/"release.json",relsha)
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        f=root/"config.json";doc=dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=catsha,release="release.json",release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)
        write(f,canonical(doc));cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        pa=store.invite(A,"fixture-only",int(time.time())+3600)
        store.invite(B,"fixture-only",int(time.time())+3600)
        for email,sub in ((A,SUBA),(B,SUBB)):store.enroll(email,sub);store.set_scope(email,sub,"fixture-review",list(rows))
        doc.update(advisor_principals=[pa],advisor_review="synthetic-advisor-review")
        write(f,canonical(doc));cfg=read_config(f)
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):assert kid=="fixture";return key.public_key()
        def headers(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,inline_receipts=True,bounded_queue=True,stream_compat=True)
        before=store.status(A)["usage"]
        count=0
        async def exercise(url):
            nonlocal count
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(A,SUBA),timeout=15) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(B,SUBB),timeout=15) as hb,httpx2.AsyncClient(verify=trust,trust_env=False,headers={"Host":HOST},timeout=15) as anon:
                assert (await anon.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list"})).status_code==401
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    async def call(c,name,args):
                        nonlocal count
                        count+=1
                        return await c.call_tool(name,args)
                    assess_tool="advisor_assess_assignment";solve_tool="advisor_solve_assignment"
                    # SDK discovers actual tool input shapes, not merely Python callability.
                    listed=await a.list_tools()
                    names={t.name for t in listed.tools} if hasattr(listed,"tools") else {t.name for t in listed}
                    assert {assess_tool,solve_tool,"search","fetch"}<=names
                    other=await b.list_tools()
                    other_names={t.name for t in other.tools} if hasattr(other,"tools") else {t.name for t in other}
                    assert {"search","fetch"}<=other_names and not {assess_tool,solve_tool}&other_names
                    d=base().model_dump(mode="json"); r=await call(a,assess_tool,{"draft":d})
                    assert not r.is_error,r.content
                    assert r.structured_content["status"]=="ready_for_confirmation"
                    dig=r.structured_content["input_digest"]
                    result=await call(a,solve_tool,{"draft":d,"confirmation":{"input_digest":dig,"user_confirmed":True}})
                    assert not result.is_error,result.content
                    assert result.structured_content["qualification_sum_units"]==15000 and result.structured_content["verified_feasible"]
                    for dd, status in ((base(q_units=None),"needs_information"),(base(other_constraints="present"),"unsupported"),(base(data_basis="real_or_uncertain"),"unsupported"),(base(exact_role_demands=[3,3]),"infeasible_count")):
                        r=await call(a,assess_tool,{"draft":dd.model_dump(mode="json")});assert not r.is_error and r.structured_content["status"]==status
                    changed=base(q_units=[[1000,8000],[7000,1000],[0,6000]]).model_dump(mode="json")
                    r=await call(a,solve_tool,{"draft":changed,"confirmation":{"input_digest":dig,"user_confirmed":True}});assert r.structured_content["status"]=="confirmation_required"
                    r=await call(a,solve_tool,{"draft":d,"confirmation":{"input_digest":dig,"user_confirmed":False}});assert r.structured_content["status"]=="confirmation_required"
                    r=await call(b,assess_tool,{"draft":d}); assert r.is_error
                    r=await call(b,solve_tool,{"draft":d,"confirmation":{"input_digest":dig,"user_confirmed":True}});assert r.is_error
                    # Versioned conflict model: conflict workers may share distinct roles,
                    # never the same role. No assumption is converted to a new Q.
                    gd=base(schema_version="assignment-v2",agents=4,roles=2,agent_role_caps=[1]*4,exact_role_demands=[2,2],q_units=[[9000,1000],[8000,1000],[1000,8000],[1000,9000]],same_role_conflicts=[{"agent_a":0,"agent_b":1}]).model_dump(mode="json")
                    g=await call(a,assess_tool,{"draft":gd});assert not g.is_error and g.structured_content["candidate"]=="GRACAR" and g.structured_content["schema_version"]=="assignment-v2"
                    gc={"input_digest":g.structured_content["input_digest"],"user_confirmed":True}
                    x=await call(a,solve_tool,{"draft":gd,"confirmation":gc});assert not x.is_error and x.structured_content["status"]=="optimal" and x.structured_content["qualification_sum_units"]==20000
                    assert x.structured_content["solver"]=="bounded-conflict-role-subset-dp-v2"
                    changed=dict(gd);changed["same_role_conflicts"]=[{"agent_a":0,"agent_b":2}]
                    x=await call(a,solve_tool,{"draft":changed,"confirmation":gc});assert x.structured_content["status"]=="confirmation_required"
                    x=await call(b,solve_tool,{"draft":gd,"confirmation":gc});assert x.is_error
                    assert store.status(A)["usage"]==before
                    r=await call(b,"search",{"query":"fictional evidence"});assert not r.is_error
                    id=r.structured_content["results"][0]["id"]
                    r=await call(b,"fetch",{"id":id});assert r.structured_content["text"]==e.text
                    store.revoke(A)
                    try:r=await call(a,assess_tool,{"draft":d})
                    except Exception as exc:
                        assert type(exc).__name__=="MCPError"
                    else:assert r.is_error
                    assert (await ha.post(url,json={"jsonrpc":"2.0","id":2,"method":"tools/list"})).status_code==401
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port));sock.listen(16)
            with listener(uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port))),sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        return count

if __name__=="__main__":
    counts,elapsed=brute()
    print(json.dumps({"oracle_cases":counts,"max_bound_ms":elapsed,"actual_tls_sdk_calls":native(),"real_users":False,"external_transfer":False}))
