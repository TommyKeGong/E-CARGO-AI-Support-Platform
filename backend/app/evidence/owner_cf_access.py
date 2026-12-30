"""Explicit Cloudflare managed OAuth origin candidate, independent of RFC7662.

Verified edge JWT plus separate per-answer secret capability. The assertion
does not contain a proven OAuth client ID, so this never treats owner email
alone as Codex identity. No public socket, no source access in empty mode.
"""
from __future__ import annotations
import argparse,asyncio,contextvars,hmac,json,os,re,ssl,stat,subprocess,sys,time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx2,jwt
from mcp.server.auth.provider import AccessToken
from starlette.responses import JSONResponse
from .owner_private_remote import Admission,digest,safe_filename,strict_pairs
from .owner_private_scope import BoundedService,RECIPIENT,canonical,sha
from .protected import protected_app
from .public_bibliography import PublicBibliography
from .remote_transport import _dns_https,RemoteOriginGuard,server_config
from .service import EvidenceService,MemoryRepository

PROFILE="owner-cloudflare-managed-oauth-v1"
CAP_HEADER=b"x-ecargo-owner-lease"
COMMON={"profile","mode","resource","issuer","audience","owner_email","owner_subject","capability_sha256","capability_expires_at","listen_port","catalog","catalog_sha256","server_certificate","server_private_key","probe_receipt"}
PRIVATE={"index","index_sha256","grant","grant_sha256","receipt"}
REQUEST_AUTH=contextvars.ContextVar("verified_access_request",default=None)

def secure_path(path,directory=False):
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):raise ValueError("Private non-link path required")
    s=path.stat()
    if directory and not stat.S_ISDIR(s.st_mode):raise ValueError("Private directory required")
    if not directory and not stat.S_ISREG(s.st_mode):raise ValueError("Private file required")
    if os.name=="posix":
        if s.st_uid!=os.getuid() or s.st_mode&0o077:raise ValueError("Private owner DAC required")
    elif os.name=="nt":
        # Read the actual Windows owner and DACL, no credential or source read.
        exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        script=r"""$ErrorActionPreference='Stop';$a=Get-Acl -LiteralPath $env:ECARGO_ACL_PATH;$u=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value;$o=$a.GetOwner([Security.Principal.SecurityIdentifier]).Value;$allow=@($a.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])|Where-Object {$_.AccessControlType -eq 'Allow'}|ForEach-Object {$_.IdentityReference.Value});[PSCustomObject]@{current=$u;owner=$o;allow=$allow}|ConvertTo-Json -Compress"""
        env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","PATH","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA"}}
        env["ECARGO_ACL_PATH"]=str(path)
        r=subprocess.run([str(exe),"-NoLogo","-NoProfile","-NonInteractive","-Command",script],env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=8)
        if r.returncode:raise ValueError("ACL unavailable")
        a=json.loads(r.stdout)
        if a["owner"]!=a["current"] or not set(a["allow"])<={a["current"],"S-1-5-18","S-1-5-32-544"} or a["current"] not in a["allow"]:raise ValueError("Owner-only Windows ACL required")
    else:raise ValueError("Unsupported operator OS")
    return path.resolve(strict=True)

@dataclass(frozen=True)
class Settings:
    mode:str;resource:str;issuer:str;audience:str;owner_email:str;owner_subject:str;capability_sha256:str;capability_expires_at:int;listen_port:int
    catalog:Path;catalog_sha256:str;server_certificate:Path;server_private_key:Path;probe_receipt:Path
    index:Path|None=None;index_sha256:str|None=None;grant:Path|None=None;grant_sha256:str|None=None;receipt:Path|None=None
    @property
    def authority_sha(self):
        return sha(canonical(dict(profile=PROFILE,resource=self.resource,issuer=self.issuer,audience=self.audience,owner_email=self.owner_email,owner_subject=self.owner_subject,capability_sha256=self.capability_sha256,capability_expires_at=self.capability_expires_at,receipt=self.receipt.name if self.receipt else "")))

def validate(s):
    _dns_https(s.resource,resource=True)
    if not isinstance(s.issuer,str) or not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.cloudflareaccess\.com",s.issuer):raise ValueError("Exact Cloudflare team issuer required")
    if not digest(s.audience) or not digest(s.capability_sha256) or not digest(s.catalog_sha256):raise ValueError("Pinned audience and hashes required")
    if not isinstance(s.owner_email,str) or not re.fullmatch(r"[^\s@]{1,128}@[^\s@]{1,128}",s.owner_email) or s.owner_email!=s.owner_email.casefold():raise ValueError("Exact verified owner email required")
    if not isinstance(s.owner_subject,str) or (s.owner_subject and (len(s.owner_subject)>128 or not s.owner_subject.isascii() or not s.owner_subject.isprintable() or s.owner_subject=="*")):raise ValueError("Exact subject required")
    if type(s.capability_expires_at) is not int or not time.time()<s.capability_expires_at<=time.time()+900:raise ValueError("Short-lived capability required")
    if type(s.listen_port) is not int or not 1024<=s.listen_port<=65535:raise ValueError("Private port required")
    related=(s.index,s.grant,s.receipt,s.index_sha256,s.grant_sha256)
    if s.mode=="empty":
        if any(x is not None for x in related):raise ValueError("No source configuration in empty mode")
    elif s.mode=="private":
        if not s.owner_subject or not all(x is not None for x in related) or not digest(s.index_sha256) or not digest(s.grant_sha256):raise ValueError("Private exact owner subject and lease required")
    else:raise ValueError("Explicit mode required")
    paths=[s.catalog,s.server_certificate,s.server_private_key,s.probe_receipt,*[x for x in (s.index,s.grant,s.receipt) if x is not None]]
    if len(paths)!=len(set(paths)):raise ValueError("Distinct operator files required")
    return s

def read_settings(path,enabled=False):
    if not enabled:raise ValueError("Explicit opt-in required")
    root=secure_path(path.parent,directory=True);secure_path(path)
    if path.stat().st_size>16384:raise ValueError("Config too large")
    doc=json.loads(path.read_bytes(),object_pairs_hook=strict_pairs)
    if set(doc)!=(COMMON if doc.get("mode")=="empty" else COMMON|PRIVATE) or doc["profile"]!=PROFILE:raise ValueError("Exact profile required")
    del doc["profile"]
    for k in ("catalog","server_certificate","server_private_key","probe_receipt",*(("index","grant","receipt") if doc["mode"]=="private" else ())):
        if not safe_filename(doc[k]):raise ValueError("Private filename required")
        p=root/doc[k]
        if k in ("receipt","probe_receipt"):
            if p.exists() or p.is_symlink():raise ValueError("Fresh receipt path required")
        else:secure_path(p)
        doc[k]=p
    return validate(Settings(**doc))

class Keys:
    """Trusted HTTPS endpoint, bounded cache, no auth tokens sent to key server."""
    def __init__(self,issuer):self.url=issuer+"/cdn-cgi/access/certs";self.keys={};self.until=0;self.lock=asyncio.Lock()
    async def __call__(self,kid):
        async with self.lock:
            now=time.monotonic()
            if now>=self.until:
                async with httpx2.AsyncClient(timeout=5,trust_env=False,follow_redirects=False) as http:
                    async with http.stream("GET",self.url) as response:
                        if response.status_code!=200:raise ValueError("Key endpoint unavailable")
                        body=bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body)>65536:raise ValueError("JWKS too large")
                doc=json.loads(body,object_pairs_hook=strict_pairs);keys=doc.get("keys")
                if not isinstance(keys,list) or not 1<=len(keys)<=16:raise ValueError("Invalid keys")
                parsed={}
                for k in keys:
                    if not isinstance(k,dict) or k.get("kty")!="RSA" or not isinstance(k.get("kid"),str) or k["kid"] in parsed:raise ValueError("Invalid key identity")
                    if k.get("alg","RS256")!="RS256" or k.get("use","sig")!="sig":raise ValueError("Invalid key type")
                    parsed[k["kid"]]=jwt.algorithms.RSAAlgorithm.from_jwk(k)
                self.keys=parsed;self.until=now+60
            if kid not in self.keys:raise ValueError("Unknown signing key")
            return self.keys[kid]

class Verifier:
    def __init__(self,s):self.s=s;self.policy=SimpleNamespace(issuer=s.resource.rsplit("/mcp",1)[0],resource=s.resource)
    async def verify_token(self,token):
        x=REQUEST_AUTH.get()
        if x is None or not hmac.compare_digest(x["token"],token):return None
        return AccessToken(token=token,client_id="owner-private-capability",subject=x["sub"],scopes=["evidence:read"],resource=self.s.resource,expires_at=x["exp"],claims={"evidence_principal":RECIPIENT})

class EdgeGate:
    def __init__(self,app,settings,key_loader,probe_sink=None):self.app=app;self.s=settings;self.keys=key_loader;self.probe_sink=probe_sink;self.denials=set()
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or scope.get("path")!="/mcp":return await self.app(scope,receive,send)
        h=scope.get("headers",())
        def one(name):
            values=[v for k,v in h if k.lower()==name]
            if len(values)!=1:raise ValueError("Missing or repeated header")
            return values[0].decode("ascii")
        stage="required_headers"
        try:
            assertion=one(b"cf-access-jwt-assertion");cap=one(CAP_HEADER);stage="capability"
            if self.s.capability_expires_at<=time.time() or not re.fullmatch(r"[0-9a-f]{64}",cap) or not hmac.compare_digest(sha(cap.encode()),self.s.capability_sha256):raise ValueError("Capability refused")
            stage="edge_authorization"
            # Managed OAuth consumes the external bearer at the edge. A signed
            # app assertion and independent lease authenticate this private
            # origin. Reject arbitrary externally supplied Authorization.
            external_auth=[v.decode("ascii") for k,v in h if k.lower()==b"authorization"]
            if len(external_auth)>1 or external_auth and not re.fullmatch(r"Bearer oauth:[A-Za-z0-9._~-]{12,2048}",external_auth[0]):raise ValueError("Unexpected external Authorization")
            stage="jwt_header"
            if len(assertion)>16384:raise ValueError("Oversized assertion")
            head=jwt.get_unverified_header(assertion)
            if head.get("alg")!="RS256" or not isinstance(head.get("kid"),str) or not 1<=len(head["kid"])<=128 or set(head)-{"alg","kid","typ"}:raise ValueError("Invalid JWT header")
            stage="public_signing_key"
            key=await self.keys(head["kid"])
            stage="jwt_claims"
            x=jwt.decode(assertion,key,algorithms=["RS256"],audience=self.s.audience,issuer=self.s.issuer,options={"require":["exp","iat","nbf","aud","iss","sub","email","type"]})
            stage="owner_binding"
            if x.get("aud")!=[self.s.audience] or x.get("type")!="app" or x.get("email","").casefold()!=self.s.owner_email or not isinstance(x.get("sub"),str) or not x["sub"] or self.s.owner_subject and x["sub"]!=self.s.owner_subject:raise ValueError("Wrong owner identity")
            if type(x["exp"]) is not int or x["exp"]<=time.time():raise ValueError("Expired assertion")
            if self.probe_sink is not None:self.probe_sink(x["sub"], bool(external_auth))
            # No external bearer is forwarded into the SDK. This value is a
            # per-request in-process credential derived only after verification.
            internal=sha((assertion+":"+cap).encode("ascii"))
            reset=REQUEST_AUTH.set({"token":internal,"sub":x["sub"],"exp":min(x["exp"],self.s.capability_expires_at)})
            scope=dict(scope,headers=[(k,v) for k,v in h if k.lower()!=b"authorization"]+[(b"authorization",("Bearer "+internal).encode("ascii"))])
        except Exception as e:
            if self.s.mode=="empty" and stage not in self.denials:
                self.denials.add(stage)
                print(json.dumps(dict(empty_denial=stage,error_type=type(e).__name__,assertion_present=any(k.lower()==b"cf-access-jwt-assertion" for k,v in h),capability_present=any(k.lower()==CAP_HEADER for k,v in h),authorization_present=any(k.lower()==b"authorization" for k,v in h))),file=sys.stderr,flush=True)
            return await JSONResponse({"status":"unauthorized"},status_code=401,headers={"Cache-Control":"no-store, private"})(scope,receive,send)
        try:await self.app(scope,receive,send)
        finally:REQUEST_AUTH.reset(reset)

def assemble(s,*,key_loader=None):
    validate(s)
    catalog=PublicBibliography(s.catalog,s.catalog_sha256);catalog.ready()
    if s.mode=="empty":
        service=EvidenceService(MemoryRepository(()),retrieval_mode="bm25");close=lambda:None
        def probe(sub, forwarded):
            # Record identity locally once, never emit assertion or OAuth token.
            if not s.probe_receipt.exists():
                try:
                    with s.probe_receipt.open("x",encoding="utf-8") as f:f.write(json.dumps({"verified_subject":sub,"verified_owner":True,"edge_bearer_forwarded":forwarded,"signed_assertion_verified":True}))
                except FileExistsError:pass
    else:
        service=BoundedService(s.index,s.index_sha256,s.grant,s.grant_sha256,s.receipt,authority_sha=s.authority_sha);close=service.close
        probe=None
        raw=s.grant.read_bytes()
        if sha(raw)!=s.grant_sha256:close();raise ValueError("Grant changed")
        nonce=json.loads(raw)["nonce"]
        if not digest(nonce):close();raise ValueError("Invalid lease identity")
        marker=s.grant.parent/f"consumed-{nonce}.json"
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)
        try:
            with os.fdopen(os.open(marker,flags,0o600),"wb") as f:f.write(canonical({"grant_sha256":s.grant_sha256,"authority_sha256":s.authority_sha}));f.flush();os.fsync(f.fileno())
            with os.fdopen(os.open(s.receipt,flags,0o600),"w",encoding="utf-8") as f:f.write(json.dumps({"tool":"lease_start","grant_sha256":s.grant_sha256})+"\n")
        except BaseException:close();raise
    verifier=Verifier(s)
    def resolve(token):
        if token is None or token.resource!=s.resource or token.client_id!="owner-private-capability" or (token.claims or {}).get("evidence_principal")!=RECIPIENT:return None
        return RECIPIENT
    app=protected_app(service,verifier,access_context=resolve,public_bibliography=catalog)
    app.add_middleware(Admission)
    return RemoteOriginGuard(EdgeGate(app,s,key_loader or Keys(s.issuer),probe),s.resource),close

def config_for(app,s):return server_config(app,SimpleNamespace(managed=s,listen_port=s.listen_port))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--config",type=Path,required=True);p.add_argument("--enable-cf-owner-origin",action="store_true");p.add_argument("--validate-config-only",action="store_true")
    a=p.parse_args()
    try:
        s=read_settings(a.config,a.enable_cf_owner_origin)
        PublicBibliography(s.catalog,s.catalog_sha256).ready()
        ssl_ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ssl_ctx.load_cert_chain(str(s.server_certificate),str(s.server_private_key),password="")
        if a.validate_config_only:print(json.dumps({"status":"configuration_reviewed_not_started","mode":s.mode}));return 0
        app,close=assemble(s);conf=config_for(app,s)
    except Exception:p.exit(1,"Cloudflare owner origin unavailable.\n")
    from uvicorn import Server
    try:Server(conf).run()
    finally:close()
if __name__=="__main__":raise SystemExit(main())