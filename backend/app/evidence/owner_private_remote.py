"""Single-recipient opt-in canonical HTTPS private SQLite index runtime.

Deployment only on POSIX private DAC directories; Windows source integration
may use the assembly function in a local isolated TLS test. No public listener,
SQL database, model, or cloud upload. One expiring operator-reviewed answer
lease is permanently consumed on initial startup, shared across all requests.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import ssl
import stat
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore
from types import SimpleNamespace

from starlette.responses import JSONResponse
from .issuer_introspection import IntrospectionPolicy, IntrospectionVerifier, READ_SCOPE
from .owner_private_scope import BoundedService, RECIPIENT, canonical, sha
from .protected import protected_app
from .public_bibliography import PublicBibliography
from .remote_transport import _dns_https, RemoteOriginGuard, server_config

PROFILE="owner-private-index-remote-v1"
SECRET_ENV="ECARGO_OWNER_REMOTE_INTROSPECTION_SECRET"
FIELDS={"profile","resource","issuer","endpoint","client","subject","verifier_client","listen_port","index","index_sha256","grant","grant_sha256","receipt","catalog","catalog_sha256","issuer_ca","server_certificate","server_private_key"}


def identity(s):
    return isinstance(s,str) and 1<=len(s)<=256 and s!="*" and s.isascii() and all(c.isprintable() and not c.isspace() for c in s)
def digest(s):return isinstance(s,str) and bool(re.fullmatch(r"[0-9a-f]{64}",s))
def safe_filename(s):return isinstance(s,str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",s))
def strict_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("Duplicate configuration")
        d[k]=v
    return d

def binding(resource,issuer,endpoint,client,subject,verifier_client,receipt):
    return sha(canonical(dict(profile=PROFILE,resource=resource,issuer=issuer,endpoint=endpoint,client=client,subject=subject,verifier_client=verifier_client,receipt=receipt)))

@dataclass(frozen=True)
class Settings:
    resource:str;issuer:str;endpoint:str;client:str;subject:str;verifier_client:str;listen_port:int
    index:Path;index_sha256:str;grant:Path;grant_sha256:str;receipt:Path;catalog:Path;catalog_sha256:str
    issuer_ca:Path;server_certificate:Path;server_private_key:Path
    @property
    def authority_sha(self):return binding(self.resource,self.issuer,self.endpoint,self.client,self.subject,self.verifier_client,self.receipt.name)

def validate_authority(s):
    resource=_dns_https(s.resource,resource=True);issuer=_dns_https(s.issuer);endpoint=_dns_https(s.endpoint)
    if issuer.netloc!=endpoint.netloc or issuer.netloc==resource.netloc or not endpoint.path:raise ValueError("Separate pinned issuer required")
    if not all(identity(x) for x in (s.client,s.subject,s.verifier_client)) or s.client==s.verifier_client:raise ValueError("Exact receiving client and subject required")
    if type(s.listen_port) is not int or not 1024<=s.listen_port<=65535:raise ValueError("Explicit private port required")
    if not all(digest(x) for x in (s.index_sha256,s.grant_sha256,s.catalog_sha256)):raise ValueError("Exact reviewed digests required")
    if len({s.index,s.grant,s.receipt,s.catalog,s.issuer_ca,s.server_certificate,s.server_private_key})!=7:raise ValueError("Distinct operator files required")
    return s

def private_dir(path):
    if os.name!="posix" or path.is_symlink():raise ValueError("POSIX private operator directory required")
    x=path.stat()
    if not stat.S_ISDIR(x.st_mode) or x.st_uid!=os.getuid() or x.st_mode&0o077:raise ValueError("Private operator directory required")
    return path.resolve(strict=True)
def private_file(path):
    if path.is_symlink():raise ValueError("No symlink")
    x=path.stat()
    if not stat.S_ISREG(x.st_mode) or x.st_uid!=os.getuid() or x.st_mode&0o077:raise ValueError("Private operator file required")
    return path

def read_settings(config,*,enabled=False):
    if enabled is not True:raise ValueError("Explicit opt-in required")
    root=private_dir(config.parent);p=private_file(config)
    if p.stat().st_size>16384:raise ValueError("Configuration too large")
    doc=json.loads(p.read_bytes(),object_pairs_hook=strict_pairs)
    if set(doc)!=FIELDS or doc["profile"]!=PROFILE:raise ValueError("Exact profile required")
    for key in ("index","grant","receipt","catalog","issuer_ca","server_certificate","server_private_key"):
        name=doc[key]
        if not safe_filename(name):raise ValueError("Explicit private filename required")
        candidate=root/name
        if key=="receipt":
            if candidate.exists() or candidate.is_symlink():raise ValueError("Fresh receipt path required")
        else:private_file(candidate)
        doc[key]=candidate
    del doc["profile"]
    s=validate_authority(Settings(**doc))
    if p.resolve() in {s.index,s.grant,s.receipt,s.catalog,s.issuer_ca,s.server_certificate,s.server_private_key}:raise ValueError("Distinct config required")
    return s

class Admission:
    def __init__(self,app):self.app=app;self.slots=BoundedSemaphore(2)
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.app(scope,receive,send)
        if not self.slots.acquire(blocking=False):
            return await JSONResponse({"status":"temporarily_unavailable"},status_code=503,headers={"Cache-Control":"no-store","Retry-After":"1"})(scope,receive,send)
        try:await self.app(scope,receive,send)
        finally:self.slots.release()

def tls_context(settings):
    trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.minimum_version=ssl.TLSVersion.TLSv1_2;trust.load_verify_locations(cafile=str(settings.issuer_ca))
    server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.minimum_version=ssl.TLSVersion.TLSv1_2
    server.load_cert_chain(str(settings.server_certificate),str(settings.server_private_key),password="")
    return trust

def assemble(settings,secret):
    """Same protected runtime core on POSIX and on-device Windows fixture only."""
    s=validate_authority(settings)
    if not isinstance(secret,str) or not 24<=len(secret)<=256 or not secret.isascii() or not secret.isprintable():raise ValueError("Dedicated verifier secret required")
    trust=tls_context(s)
    catalog=PublicBibliography(s.catalog,s.catalog_sha256);catalog.ready()
    service=BoundedService(s.index,s.index_sha256,s.grant,s.grant_sha256,s.receipt,authority_sha=s.authority_sha)
    try:
        # Durable single-use marker and receipt reserved atomically. Restart,
        # another HTTP client or another session cannot reset the lease budget.
        grant_raw=s.grant.read_bytes()
        if sha(grant_raw)!=s.grant_sha256:raise ValueError("Grant changed")
        lease=json.loads(grant_raw)["nonce"]
        if not digest(lease):raise ValueError("Invalid grant nonce")
        marker=s.grant.parent/f"consumed-{lease}.json"
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)
        with os.fdopen(os.open(marker,flags,0o600),"wb") as f:
            f.write(canonical({"grant_sha256":s.grant_sha256,"authority_sha256":s.authority_sha}));f.flush();os.fsync(f.fileno())
        if os.name=="posix":
            directory_fd=os.open(s.grant.parent,os.O_RDONLY | getattr(os,"O_DIRECTORY",0))
            try:os.fsync(directory_fd)
            finally:os.close(directory_fd)
        with os.fdopen(os.open(s.receipt,flags,0o600),"w",encoding="utf-8") as fp:fp.write(json.dumps({"tool":"lease_start","grant_sha256":s.grant_sha256})+"\n")
        policy=IntrospectionPolicy(s.issuer,s.resource,s.endpoint,frozenset({s.client}))
        mapping=lambda issuer,subject,client:RECIPIENT if (issuer,subject,client)==(s.issuer,s.subject,s.client) else None
        verifier=IntrospectionVerifier(policy,s.verifier_client,secret,mapping,enabled=True,ssl_context=trust)
        def resolve(token):
            if token is None or token.client_id!=s.client or token.subject!=s.subject or token.resource!=s.resource or READ_SCOPE not in token.scopes or (token.claims or {}).get("evidence_principal")!=RECIPIENT:return None
            return RECIPIENT
        app=protected_app(service,verifier,access_context=resolve,public_bibliography=catalog)
        app.add_middleware(Admission)
        return RemoteOriginGuard(app,s.resource),service
    except BaseException:
        service.close();raise

def config_for(app,s):
    return server_config(app,SimpleNamespace(managed=s,listen_port=s.listen_port))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--config",required=True,type=Path);p.add_argument("--enable-owner-private-remote",action="store_true");p.add_argument("--validate-config-only",action="store_true")
    a=p.parse_args()
    try:
        s=read_settings(a.config,enabled=a.enable_owner_private_remote)
        tls_context(s);PublicBibliography(s.catalog,s.catalog_sha256).ready()
        if a.validate_config_only:
            check=BoundedService(s.index,s.index_sha256,s.grant,s.grant_sha256,s.receipt,authority_sha=s.authority_sha);check.close()
            print(json.dumps({"status":"configuration_reviewed_not_started","lease_consumed":False}));return 0
        app,service=assemble(s,os.environ.get(SECRET_ENV));conf=config_for(app,s)
    except Exception:p.exit(1,"Private owner remote candidate unavailable.\n")
    from uvicorn import Server
    try:Server(conf).run()
    finally:service.close()
    return 0

if __name__=="__main__":raise SystemExit(main())