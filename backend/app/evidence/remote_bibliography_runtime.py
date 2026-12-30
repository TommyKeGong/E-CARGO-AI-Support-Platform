"""Explicit canonical HTTPS remote bibliography candidate, no public listener.

Metadata-only mode never reads a database DSN. Evidence mode is a separate
operator-pinned recipient SQL allowlist; catalog entries cannot grant passages.
The original exactly-two remote pilot and its frozen packages stay unchanged.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import managed_runtime as local
from .issuer_introspection import IntrospectionPolicy, IntrospectionVerifier
from .protected import protected_app
from .public_bibliography import PublicBibliography
from .recipient_access import context_from_verified
from .remote_pilot_runtime import RemoteOriginGuard, _dns_https, server_config
from .service import EvidenceService, MemoryRepository

PROFILE="managed-issuer-remote-bibliography-v1"
SECRET_ENV="ECARGO_MCP_REMOTE_BIBLIOGRAPHY_INTROSPECTION_SECRET"
DATABASE_ENV="ECARGO_MCP_REMOTE_BIBLIOGRAPHY_DATABASE_URL"
MAX_APPROVED=500
COMMON=(local._FIELDS-{"db_role","db_name"})|{"listen_port","approved_item_ids","public_bibliography_manifest","public_bibliography_sha256"}

@dataclass(frozen=True)
class BibliographySettings:
    managed: local.ManagedSettings
    listen_port: int
    approved_item_ids: frozenset[str]
    catalog_path: Path
    catalog_sha256: str


def read_settings(config_path,*,enabled=False):
    if enabled is not True:raise ValueError("Explicit bibliography profile enablement required")
    path=Path(config_path);root=local._private_directory(path.parent)
    if path.is_symlink() or not path.is_file():raise ValueError("Invalid private configuration")
    doc=local._object(path)
    ids=doc.get("approved_item_ids")
    if (not isinstance(ids,list) or len(ids)>MAX_APPROVED or not all(isinstance(i,str) and re.fullmatch(r"ev1_[0-9a-f]{64}",i) for i in ids)
            or len(ids)!=len(set(ids))):
        raise ValueError("Explicit bounded reviewed evidence IDs required")
    expected=COMMON|({"db_role","db_name"} if ids else set())
    if (set(doc)!=expected or doc["profile"]!=PROFILE or doc["recipient_profile"]!=local.RECIPIENT
            or doc["retrieval_mode"]!="bm25"):
        raise ValueError("Exact bibliography profile required; no DB settings in metadata-only mode")
    resource=_dns_https(doc["resource"],resource=True)
    issuer=_dns_https(doc["issuer"]);endpoint=_dns_https(doc["introspection_endpoint"])
    if issuer.netloc!=endpoint.netloc or issuer.netloc==resource.netloc or not endpoint.path:
        raise ValueError("Separate pinned issuer required")
    port=doc["listen_port"]
    if type(port) is not int or not 1024<=port<=65535:raise ValueError("Explicit loopback port required")
    clients=doc["clients"];resource_id=doc["introspection_client_id"]
    if (not isinstance(clients,list) or not 1<=len(clients)<=local.MAX_CLIENTS or not all(local._id(c) for c in clients) or len(set(clients))!=len(clients) or not local._id(resource_id) or resource_id in clients):
        raise ValueError("Explicit distinct clients required")
    role=name=""
    if ids:
        role=doc["db_role"];name=doc["db_name"]
        if (not isinstance(role,str) or not re.fullmatch(r"mcp_managed_reader_remote_catalog_[a-z0-9_]{1,28}",role)
                or not isinstance(name,str) or not re.fullmatch(r"mcp_managed_pilot_remote_catalog_[a-z0-9_]{1,29}",name)):
            raise ValueError("Dedicated reviewed catalog database required")
    files=tuple(local._local_file(root,doc[k]) for k in ("reader_map","issuer_ca","server_certificate","server_private_key","public_bibliography_manifest"))
    if len(set(files))!=len(files) or path.resolve() in files:raise ValueError("Distinct private operator files required")
    sha=doc["public_bibliography_sha256"]
    if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{64}",sha):raise ValueError("Exact public metadata digest required")
    managed=local.ManagedSettings(doc["resource"],doc["issuer"],doc["introspection_endpoint"],frozenset(clients),resource_id,*files[:4],role,name)
    return BibliographySettings(managed,port,frozenset(ids),files[4],sha)


def validate_files(settings):
    trust=local.validate_files(settings.managed)
    catalog=PublicBibliography(settings.catalog_path,settings.catalog_sha256)
    catalog.ready()
    return trust,catalog


def build_candidate(config_path,*,enabled=False):
    try:
        settings=read_settings(config_path,enabled=enabled)
        trust,catalog=validate_files(settings)
        secret=local._issuer_secret(env_name=SECRET_ENV)
        if settings.approved_item_ids:
            # Independent exact reviewed grant IDs + existing recipient SQL policy.
            # This path never derives grants from the bibliographic catalog.
            prepared=local._prepare_managed(settings.managed,trust,secret,database_env=DATABASE_ENV,
                                            approved_item_ids=settings.approved_item_ids,public_bibliography=catalog)
            app=prepared.app
        else:
            # Explicit zero passage mode: no SQL engine, DSN lookup, or corpus access.
            m=settings.managed
            policy=IntrospectionPolicy(m.issuer,m.resource,m.endpoint,m.clients)
            verifier=IntrospectionVerifier(policy,m.introspection_client_id,secret,
                lambda iss,subject,client:local.read_reader_map(m).get((iss,subject,client)),
                enabled=True,ssl_context=trust)
            resolver=partial(context_from_verified,policy=policy)
            service=EvidenceService(MemoryRepository(()),retrieval_mode="bm25")
            app=protected_app(service,verifier,access_context=resolver,public_bibliography=catalog)
            app.add_middleware(local.ManagedRequestAdmission)
        return RemoteOriginGuard(app,settings.managed.resource),settings
    except Exception:
        raise RuntimeError("Remote bibliography candidate unavailable") from None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    parser.add_argument("--enable-remote-bibliography",action="store_true")
    parser.add_argument("--validate-config-only",action="store_true")
    args=parser.parse_args()
    try:
        if args.validate_config_only:
            settings=read_settings(args.config,enabled=args.enable_remote_bibliography)
            validate_files(settings)
            print(json.dumps({"status":"reviewed_configuration_not_started","metadata_only":not settings.approved_item_ids}))
            return 0
        app,settings=build_candidate(args.config,enabled=args.enable_remote_bibliography)
        config=server_config(app,settings)
    except Exception:
        parser.exit(1,"Remote bibliography unavailable; review local operator configuration.\n")
    from uvicorn import Server
    Server(config).run()
    return 0

if __name__=="__main__":
    raise SystemExit(main())
