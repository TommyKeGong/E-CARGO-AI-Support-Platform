"""Render, never install or start, one dedicated Linux systemd service."""
from __future__ import annotations
import argparse,json,os,re
from pathlib import Path
from hashlib import sha256
PATH=re.compile(r"/[A-Za-z0-9._/-]+")
USER=re.compile(r"[a-z_][a-z0-9_-]{0,30}")
HASH=re.compile(r"[a-f0-9]{64}")
def clean(path):
    s=str(path)
    if not PATH.fullmatch(s) or "//" in s or any(x in (".","..") for x in s.split("/")) or s.endswith("/"):raise ValueError("Simple absolute dedicated path required")
    return s
def render(a):
    root=clean(a.install_root);state=clean(a.state_dir);venv=clean(a.venv)
    if root==state or root.startswith(state+"/") or state.startswith(root+"/") or venv==state or venv.startswith(state+"/"):raise ValueError("Separate immutable runtime and private state")
    if not USER.fullmatch(a.run_user) or a.run_user=="root":raise ValueError("Dedicated unprivileged service account required")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{2,251}",a.origin_tls_name):raise ValueError("Exact TLS origin name required")
    for n in ("config","release","catalog","runtime_lock","origin_ca"):
        if not HASH.fullmatch(getattr(a,n+"_sha256")):raise ValueError("Exact approved digest required")
    cfg=state+"/config.json";lock=state+"/runtime-lock.txt";ca=state+"/origin-ca.pem"
    python=venv+"/bin/python";mod=python+" -B -m app.evidence."
    pre=mod+"invited_linux_preflight --config "+cfg+" --runtime-lock "+lock+" --origin-ca "+ca+" --origin-tls-name "+a.origin_tls_name+" --content-profile "+a.content_profile
    for n in ("config","release","catalog","runtime_lock","origin_ca"):
        pre+=" --"+n.replace("_","-")+"-sha256 "+getattr(a,n+"_sha256")
    serve=mod+"invited_cf_access --config "+cfg+" --enable-invited-origin serve"+(" --enable-bounded-invited-queue" if a.enable_bounded_queue else "")
    return f"""# Draft operator-reviewed unit. No credentials and no live install.
[Unit]
Description=E-CARGO dedicated invited MCP retrieval origin
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={a.run_user}
Group={a.run_user}
WorkingDirectory={root}
Environment=PYTHONPATH={root}/backend
Environment=PYTHONDONTWRITEBYTECODE=1
UMask=0077
ExecStartPre={pre}
ExecStart={serve}
Restart=on-failure
RestartSec=5
TimeoutStopSec=20
NoNewPrivileges=true
CapabilityBoundingSet=
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
RestrictRealtime=true
LockPersonality=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
ReadWritePaths={state}

[Install]
WantedBy=multi-user.target
"""
def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__)
    for n in ("install-root","state-dir","venv","out"):p.add_argument("--"+n,type=Path,required=True)
    for n in ("config","release","catalog","runtime-lock","origin-ca"):p.add_argument("--"+n+"-sha256",required=True)
    p.add_argument("--run-user",required=True);p.add_argument("--origin-tls-name",required=True);p.add_argument("--content-profile",choices=("metadata-only","reviewed-evidence"),required=True)
    p.add_argument("--enable-bounded-queue",action="store_true")
    a=p.parse_args()
    try:
        data=render(a).encode()
        if a.out.exists() or a.out.is_symlink() or a.out.suffix!=".service":raise ValueError("Fresh draft service file required")
        fd=os.open(a.out,os.O_EXCL|os.O_CREAT|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
        with os.fdopen(fd,"wb") as f:f.write(data)
        print(json.dumps({"draft_sha256":sha256(data).hexdigest(),"content_profile":a.content_profile,"bounded_queue":a.enable_bounded_queue,"service_started":False,"aws_provisioned":False},sort_keys=True));return 0
    except Exception:p.exit(1,"Dedicated Linux service draft refused. No service installed or started.\n")
if __name__=="__main__":raise SystemExit(main())
