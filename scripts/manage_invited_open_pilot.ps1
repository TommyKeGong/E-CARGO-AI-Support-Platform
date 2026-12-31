param(
 [Parameter(Mandatory=$true)][string]$StateDir,
 [Parameter(Mandatory=$true)][string]$RepoRoot,
 [Parameter(Mandatory=$true)][string]$PythonExe,
 [ValidateSet('Check','Start','Stop')][string]$Action='Check',
 [switch]$DisableStreamCompat,
 [ValidatePattern("^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")][string]$ConfigName="config-open-D-connect.json",
 [ValidatePattern("^[a-f0-9]{64}$")][string]$ExpectedRelease="5b34ccc81ce74eb14e82410a1b33abe4fde310f887e58345a60b4cfb5348d5a8"
)
$ErrorActionPreference='Stop'
$state=(Resolve-Path -LiteralPath $StateDir).Path
$repo=(Resolve-Path -LiteralPath $RepoRoot).Path
if(-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)){throw 'Pinned Python missing'}
$config=Join-Path $state $ConfigName
if($Action -eq 'Start' -and (Test-Path -LiteralPath (Join-Path $state 'retired-origin.json'))){throw 'Retired origin state; refuse start'}
$token=Join-Path $state 'tunnel-token.txt'
$env:PYTHONDONTWRITEBYTECODE='1'; $env:PYTHONPATH=Join-Path $repo 'backend'
$inspect=@'
import json,sys,sqlite3,time
from pathlib import Path
from datetime import datetime,timezone
from cryptography import x509
from app.evidence.invited_cf_access import read_config, read_release
from app.evidence.owner_cf_access import secure_path
from app.evidence.public_bibliography import PublicBibliography
p=Path(sys.argv[1]);s=read_config(p/sys.argv[2]);secure_path(p/"tunnel-token.txt")
rows=read_release(s.release,s.release_sha256)
if not rows or s.release_sha256!=sys.argv[3]:raise SystemExit("Expected exact explicitly approved release")
PublicBibliography(s.catalog,s.catalog_sha256).ready()
c=sqlite3.connect(s.database.resolve().as_uri()+"?mode=ro",uri=True)
if c.execute("SELECT authority FROM deployment").fetchall()!=[(s.authority,)]:raise SystemExit("Wrong deployment")
n=c.execute("SELECT count(*) FROM invitations WHERE enabled=1 AND expires>?",(int(time.time()),)).fetchone()[0]
cert=x509.load_pem_x509_certificate(s.server_certificate.read_bytes())
print(json.dumps(dict(resource=s.resource,port=s.listen_port,active_invites=n,certificate_expiry=cert.not_valid_after_utc.isoformat(),certificate_valid=cert.not_valid_after_utc>datetime.now(timezone.utc))))
'@
$raw=& $PythonExe -B -c $inspect $state $ConfigName $ExpectedRelease
if($LASTEXITCODE -ne 0){throw 'Exact public evidence state refused'}
$info=$raw | ConvertFrom-Json
if($Action -eq 'Start' -and $info.active_invites -lt 1){throw 'All invitations expired or revoked'}
if($Action -ne 'Stop' -and -not $info.certificate_valid){throw 'Certificate expired; renew before restarting'}
function VerifiedProcess([string]$role) {
 $file=Join-Path $state "$role-process.json"
 if(-not(Test-Path -LiteralPath $file)){return $null}
 $saved=Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
 $p=Get-Process -Id ([int]$saved.pid) -ErrorAction SilentlyContinue
 if(-not $p){return $null}
 if($p.StartTime.ToUniversalTime().Ticks -ne [long]$saved.started_ticks -or $p.Path -ne $saved.path){throw "$role PID no longer matches; inspect manually"}
 return $p
}
function SaveProcess([string]$role,$p){
 # Start-Process can return before Windows exposes the executable Path.
 # Obtain a fresh Process object and require the identical start ticks; never
 # persist an empty path or accept a reused PID as a dedicated process.
 $id=$p.Id; $ticks=$p.StartTime.ToUniversalTime().Ticks
 $fresh=$null
 for($i=0;$i -lt 30;$i++){
  $fresh=Get-Process -Id $id -ErrorAction SilentlyContinue
  if(-not $fresh -or $fresh.StartTime.ToUniversalTime().Ticks -ne $ticks){throw "$role exited or PID changed before identity was recorded"}
  if(-not [string]::IsNullOrWhiteSpace($fresh.Path)){break}
  Start-Sleep -Milliseconds 100
 }
 if(-not $fresh -or [string]::IsNullOrWhiteSpace($fresh.Path)){throw "$role executable identity unavailable; inspect manually"}
 $o=[ordered]@{pid=$id;started_ticks=$ticks;path=$fresh.Path}
 [IO.File]::WriteAllText((Join-Path $state "$role-process.json"),($o|ConvertTo-Json -Compress),[Text.UTF8Encoding]::new($false))
}
$origin=VerifiedProcess 'origin'; $tunnel=VerifiedProcess 'tunnel'; $worker=VerifiedProcess 'origin-worker'
function ListenerProcess {
 $listeners=@(Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 -LocalPort ([int]$info.port) -ErrorAction SilentlyContinue)
 if($listeners.Count -gt 1){throw 'Unexpected multiple listeners'}
 if($listeners.Count -eq 1){return Get-Process -Id $listeners[0].OwningProcess -ErrorAction Stop}
 return $null
}
if($Action -eq 'Stop'){
 $live=ListenerProcess
 if($live -and (-not $worker -or $live.Id -ne $worker.Id)){throw 'Listener identity mismatch; refuse stop'}
 if($worker){Stop-Process -Id $worker.Id -ErrorAction Stop}
 if($origin -and -not $origin.HasExited){$check=VerifiedProcess 'origin'; if($check){Stop-Process -Id $check.Id -ErrorAction Stop}}
 if($tunnel){Stop-Process -Id $tunnel.Id -ErrorAction Stop}
 Write-Output 'Dedicated public evidence pilot stopped; no other service touched.'
 exit 0
}
$startedOrigin=$false
if($Action -eq 'Start'){
 if(-not $origin){
  if($worker){throw 'Prior worker still running; inspect manually'}
  $startedOrigin=$true
  $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,[int]$info.port)
  try{$listener.Start()}finally{$listener.Stop()}
  $originArgs=@('-B','-m','app.evidence.invited_cf_access','--config',('"'+$config+'"'),'--enable-invited-origin','serve','--enable-inline-receipts','--enable-bounded-invited-queue')
  if(-not $DisableStreamCompat){$originArgs+='--enable-stream-compat'}
  $origin=Start-Process -FilePath $PythonExe -WorkingDirectory $repo -ArgumentList $originArgs -WindowStyle Hidden -PassThru
  SaveProcess 'origin' $origin
 }
 if(-not $tunnel){
  $cloudflared=(Get-Command cloudflared.exe -ErrorAction Stop).Source
  $tunnel=Start-Process -FilePath $cloudflared -ArgumentList @('tunnel','--no-autoupdate','run','--token-file',('"'+$token+'"')) -WindowStyle Hidden -PassThru
  SaveProcess 'tunnel' $tunnel
 }
}
if(-not $origin -or -not $tunnel){throw 'Dedicated processes are not both running; use Start after checking'}
$probe=@'
import json,socket,ssl,sys,time
from pathlib import Path
from urllib.parse import urlsplit
cfg=json.loads(Path(sys.argv[1]).read_bytes());host=urlsplit(cfg["resource"]).hostname
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);ctx.load_verify_locations(cafile=str(Path(sys.argv[1]).parent/"ca.pem"));ctx.minimum_version=ssl.TLSVersion.TLSv1_2
for i in range(30):
 try:
  with socket.create_connection(("127.0.0.1",cfg["listen_port"]),timeout=3) as raw,ctx.wrap_socket(raw,server_hostname=host) as s:
   s.sendall(("GET /mcp HTTP/1.1\r\nHost: "+host+"\r\nConnection: close\r\n\r\n").encode());status=int(s.recv(4096).split(b"\r\n",1)[0].split()[1]);assert status==401
   print("Origin TLS and anonymous denial verified.");break
 except (OSError,ValueError):time.sleep(1)
else:raise SystemExit("Origin readiness failed")
'@
& $PythonExe -B -c $probe $config
if($LASTEXITCODE -ne 0){throw 'Origin readiness not verified'}
$live=ListenerProcess
if(-not $live){throw 'Dedicated listener PID missing'}
if($startedOrigin){SaveProcess 'origin-worker' $live}
elseif(-not $worker -or $live.Id -ne $worker.Id){throw 'Dedicated listener no longer matches recorded worker'}
[pscustomobject]@{Action=$Action;DedicatedProcessesRunning=$true;ActiveInvitations=$info.active_invites;CertificateExpiryUTC=([datetimeoffset]$info.certificate_expiry).UtcDateTime.ToString('o');Endpoint=$info.resource;AutoStartChanged=$false}|ConvertTo-Json -Compress
