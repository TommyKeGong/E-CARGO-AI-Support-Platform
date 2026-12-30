"""Prepare a dedicated, metadata-only invited pilot from public Crossref DOI records.

Never reads any private PDF/index, never creates an invitation or Cloudflare
route. Output directory must already be owner-only and contain no target file.
"""
from __future__ import annotations
import argparse,csv,html,json,os,re,ssl,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import quote,urlsplit
from urllib.request import Request,urlopen

from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID

from app.evidence.invited_cf_access import PROFILE,RELEASE_SCHEMA,read_config,read_release
from app.evidence.owner_cf_access import secure_path
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import parse_catalog
from app.evidence.remote_transport import _dns_https

def clean(x):
    return " ".join(html.unescape(re.sub(r"<[^>]*>","",str(x))).split())

def public_record(doi):
    url="https://api.crossref.org/works/"+quote(doi,safe="")
    with urlopen(Request(url,headers={"User-Agent":"E-CARGO independent public bibliography pilot (metadata only)","Accept":"application/json"}),timeout=12,context=ssl.create_default_context()) as r:
        if r.status!=200 or urlsplit(r.url).hostname!="api.crossref.org":raise ValueError("Unexpected public record endpoint")
        raw=r.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("Public response exceeds bounds")
    m=json.loads(raw)["message"]
    if m["DOI"].casefold()!=doi:raise ValueError("Public DOI mismatch")
    authors=[clean(" ".join(str(a.get(k,"")) for k in ("given","family"))) or clean(a.get("name","")) for a in m.get("author",[])]
    date=m.get("published") or m.get("issued")
    year=date["date-parts"][0][0]
    license_class="other-or-unverified"
    ls=m.get("license",[])
    vor=[x.get("URL","").lower() for x in ls if x.get("content-version")=="vor"]
    if any(re.fullmatch(r"https?://creativecommons\.org/licenses/by/4\.0/?",l) for l in vor):license_class="cc-by-4.0-vor-metadata"
    elif any(re.fullmatch(r"https?://creativecommons\.org/licenses/by-nc-nd/4\.0/?",l) for l in vor):license_class="cc-by-nc-nd-4.0-vor"
    elif any("ieee.html" in l for l in vor):license_class="publisher-standard-vor"
    elif not vor and any(x.get("content-version")=="tdm" for x in ls):license_class="tdm-record-not-redistribution"
    return dict(doi=doi,title=clean(m["title"][0]),authors=authors,publisher=clean(m["publisher"]),year=year,license_class=license_class)

def write(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
    secure_path(path);return sha(raw)

def certificates(host):
    now=datetime.now(timezone.utc);until=now+timedelta(days=8)
    ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    ca_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Dedicated E-CARGO metadata pilot origin CA")])
    ca=x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(until).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True).sign(ca_key,hashes.SHA256())
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    leaf=x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,host)])).issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(until).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(ca_key,hashes.SHA256())
    return ca.public_bytes(serialization.Encoding.PEM),leaf.public_bytes(serialization.Encoding.PEM),key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()),until.isoformat()

def main():
    p=argparse.ArgumentParser(allow_abbrev=False);p.add_argument("--state",type=Path,required=True);p.add_argument("--public-doi-csv",type=Path,required=True);p.add_argument("--resource",required=True);p.add_argument("--issuer",required=True);p.add_argument("--audience",required=True);p.add_argument("--port",type=int,required=True);p.add_argument("--guide-assets",type=Path,required=True);a=p.parse_args()
    root=secure_path(a.state,directory=True)
    host=_dns_https(a.resource,resource=True).hostname
    if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.cloudflareaccess\.com",a.issuer) or not re.fullmatch(r"[0-9a-f]{64}",a.audience) or not 1024<=a.port<=65535:raise ValueError("Exact application binding required")
    names=("catalog.json","release.json","ca.pem","origin.pem","origin-key.pem","Connect.html","Connect-QR.svg","config.json","invites.sqlite")
    if any((root/n).exists() or (root/n).is_symlink() for n in names):raise ValueError("Fresh per-pilot output files required")
    with a.public_doi_csv.open(encoding="utf-8-sig",newline="") as f:
        dois=[r["doi"].strip().casefold() for r in csv.DictReader(f)]
    if not 1<=len(dois)<=128 or len(dois)!=len(set(dois)) or not all(re.fullmatch(r"10\.\d{4,9}/[a-z0-9._;()/:\-]+",x) for x in dois):raise ValueError("Public DOI list invalid")
    # This read-only step queries public registry identifiers only; the exact
    # prior literature-plan row's private review fields never leave the machine.
    rows=[public_record(doi) for doi in dois]
    raw=canonical(dict(schema="ecargo-public-bibliography-v1",scope="public_metadata_only",publications=rows))
    parse_catalog(raw)
    receipt=json.loads((a.guide_assets/"Guide-Receipt.json").read_bytes())
    if receipt.get("preview") is not False or receipt.get("mcp_url")!=a.resource or receipt.get("guide_url")!=f"https://{host}/connect" or receipt.get("qr_payload")!="guide_url_only":raise ValueError("Wrong guide binding")
    doc=dict(profile=PROFILE,resource=a.resource,issuer=a.issuer,audience=a.audience,listen_port=a.port,catalog="catalog.json",catalog_sha256=write(root/"catalog.json",raw),release="release.json",release_sha256=write(root/"release.json",canonical(dict(schema=RELEASE_SCHEMA,review_reference="metadata-only-no-excerpt-transfer",excerpts=[]))),database="invites.sqlite",server_certificate="origin.pem",server_private_key="origin-key.pem",guide="Connect.html",guide_sha256=write(root/"Connect.html",(a.guide_assets/"Connect.html").read_bytes()),guide_qr="Connect-QR.svg",guide_qr_sha256=write(root/"Connect-QR.svg",(a.guide_assets/"Connect-QR.svg").read_bytes()))
    ca,cert,key,expires=certificates(host)
    write(root/"ca.pem",ca);write(root/"origin.pem",cert);write(root/"origin-key.pem",key)
    write(root/"config.json",canonical(doc));s=read_config(root/"config.json");assert read_release(s.release,s.release_sha256)=={}
    print(json.dumps(dict(public_catalog_records=len(rows),released_excerpts=0,certificate_expires_utc=expires,scope="public_metadata_only",invitation_created=False,remote_changed=False,raw_private_index_read=False)))
if __name__=="__main__":main()
