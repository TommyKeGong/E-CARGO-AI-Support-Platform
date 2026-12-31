"""Offline private Linux no-model origin readiness; no network or grants."""
from __future__ import annotations
import argparse,hashlib,importlib.metadata,json,os,platform,re,socket,sqlite3,ssl,sys,time
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime,timezone
from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID
from .invited_cf_access import read_config,read_release,require_not_retired
from .owner_cf_access import secure_path
from .owner_private_remote import digest
from .public_bibliography import PublicBibliography
from .owner_private_scope import sha
PROFILE="invited-linux-offline-preflight-v1"
def checked_bytes(p,expected,cap):
    secure_path(p)
    if not digest(expected) or p.stat().st_size>cap:raise ValueError("Exact checked file required")
    b=p.read_bytes()
    if sha(b)!=expected:raise ValueError("File digest mismatch")
    return b
def dependency_versions(path,expected):
    b=checked_bytes(path,expected,32768);count=0;seen=set()
    for line in b.decode("ascii").splitlines():
        if not line.strip() or line.startswith("#"):continue
        m=re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9A-Za-z.+_-]+) --hash=sha256:[a-f0-9]{64}",line)
        if not m:raise ValueError("Exact runtime lock form required")
        name,ver=m.groups();norm=re.sub(r"[-_.]+","-",name).casefold()
        if norm in seen or importlib.metadata.version(name)!=ver:raise ValueError("Installed runtime version mismatch")
        seen.add(norm);count+=1
    if count<20:raise ValueError("Complete runtime lock required")
    return count
def tls_check(cfg,ca_path,ca_sha,tls_name):
    b=checked_bytes(ca_path,ca_sha,65536)
    if cfg.server_certificate.stat().st_size>65536 or cfg.server_private_key.stat().st_size>65536:raise ValueError("Bounded TLS inputs required")
    cert=x509.load_pem_x509_certificate(cfg.server_certificate.read_bytes());ca=x509.load_pem_x509_certificate(b)
    now=datetime.now(timezone.utc)
    if not (cert.not_valid_before_utc<=now<cert.not_valid_after_utc and ca.not_valid_before_utc<=now<ca.not_valid_after_utc):raise ValueError("Expired or future TLS certificate")
    if not ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:raise ValueError("Dedicated trust CA required")
    cert.verify_directly_issued_by(ca)
    try:
        if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:raise ValueError("Leaf certificate expected")
    except x509.ExtensionNotFound:pass
    eku=cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    if ExtendedKeyUsageOID.SERVER_AUTH not in eku:raise ValueError("TLS server certificate required")
    san=cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if tls_name=="127.0.0.1":
        if tls_name not in {str(x) for x in san.get_values_for_type(x509.IPAddress)}:raise ValueError("Loopback certificate SAN mismatch")
    elif not re.fullmatch(r"[a-z0-9][a-z0-9.-]{2,251}",tls_name) or tls_name not in san.get_values_for_type(x509.DNSName):raise ValueError("Exact DNS origin certificate SAN mismatch")
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(str(cfg.server_certificate),str(cfg.server_private_key))
    return round((cert.not_valid_after_utc-now).total_seconds()/86400,2)
def db_check(cfg,rows):
    secure_path(cfg.database)
    c=sqlite3.connect(cfg.database.resolve().as_uri()+"?mode=ro",uri=True,timeout=2,isolation_level=None)
    try:
        c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
        if c.execute("PRAGMA quick_check").fetchall()!=[("ok",)] or c.execute("PRAGMA foreign_key_check").fetchone() is not None:raise ValueError("Invalid state integrity")
        if c.execute("SELECT authority FROM deployment").fetchall()!=[(cfg.authority,)]:raise ValueError("Wrong invitation state authority")
        granted=c.execute("SELECT DISTINCT evidence FROM released").fetchall()
        if not {x[0] for x in granted}<=set(rows):raise ValueError("Scope references unknown current evidence")
        total,bound,active=c.execute("SELECT COUNT(*),COALESCE(SUM(subject IS NOT NULL),0),COALESCE(SUM(subject IS NOT NULL AND enabled=1 AND expires>?),0) FROM invitations",(time.time(),)).fetchone()
        rel=c.execute("SELECT COUNT(*) FROM released").fetchone()[0]
        fetched=c.execute("SELECT COUNT(*) FROM discovered WHERE fetched=1").fetchone()[0]
        if c.execute("SELECT COUNT(*) FROM discovered WHERE fetched NOT IN (0,1)").fetchone()[0]:raise ValueError("Invalid replay history")
        return {"invitation_total":total,"bound":bound,"bound_active":active,"scope_rows":rel,"fetched_history_rows":fetched}
    finally:c.close()
def preflight(a):
    if platform.system()!="Linux" or platform.machine().lower() not in ("x86_64","amd64") or platform.python_implementation()!="CPython" or sys.version_info[:2]!=(3,12):raise ValueError("Qualified Linux x86_64 CPython3.12 only")
    checked_bytes(a.config,a.config_sha256,16384);cfg=read_config(a.config);require_not_retired(a.config)
    if urlsplit(cfg.issuer).hostname==urlsplit(cfg.resource).hostname:raise ValueError("Distinct resource and identity issuer required")
    if cfg.release_sha256!=a.release_sha256 or cfg.catalog_sha256!=a.catalog_sha256:raise ValueError("Config authority differs from reviewed deployment")
    rows=read_release(cfg.release,cfg.release_sha256);catalog=PublicBibliography(cfg.catalog,cfg.catalog_sha256);catalog.ready()
    if (a.content_profile=="metadata-only")!=(len(rows)==0):raise ValueError("Expected metadata-only/evidence profile does not match release")
    ver=dependency_versions(a.runtime_lock,a.runtime_lock_sha256)
    expires=tls_check(cfg,a.origin_ca,a.origin_ca_sha256,a.origin_tls_name)
    stats=db_check(cfg,rows)
    if a.content_profile=="metadata-only" and stats["scope_rows"]:raise ValueError("Metadata pilot cannot grant body scope")
    # Fresh origin preflight only: no listening socket, no requests, no DNS.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:s.bind(("127.0.0.1",cfg.listen_port))
        except OSError:raise ValueError("Dedicated origin endpoint is not stopped") from None
    return {"schema":PROFILE,"offline_ready":True,"content_profile":a.content_profile,"resource_and_issuer_distinct":True,"loopback_port_available":True,"runtime_versions":ver,"tls_chain_key_san_verified":True,"leaf_days_remaining":expires,"reviewed_excerpts":len(rows),"release_sha256":cfg.release_sha256,"catalog_sha256":cfg.catalog_sha256,"aggregate_state":stats,"external_issuer_dns_access_host_verified":False,"actual_grants_created":False,"network_requests":0}
def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__)
    for n in ("config","runtime-lock","origin-ca"):p.add_argument("--"+n,type=Path,required=True)
    for n in ("config","release","catalog","runtime-lock","origin-ca"):p.add_argument("--"+n+"-sha256",required=True)
    p.add_argument("--origin-tls-name",required=True);p.add_argument("--content-profile",choices=("metadata-only","reviewed-evidence"),required=True)
    a=p.parse_args()
    try:print(json.dumps(preflight(a),sort_keys=True));return 0
    except Exception:p.exit(1,"Offline invited Linux readiness refused; no external service or grant changed.\n")
if __name__=="__main__":raise SystemExit(main())
