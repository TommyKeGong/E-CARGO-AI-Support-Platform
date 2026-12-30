"""Interactive owner-only real remote trial. No global Codex configuration."""
from __future__ import annotations
import argparse,hashlib,json,os,pathlib,queue,secrets,shutil,socket,subprocess,sys,threading,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.evidence.owner_cf_access import PROFILE,Settings,secure_path,sha,canonical,validate,read_settings,assemble,config_for
from app.evidence.owner_private_scope import RECIPIENT,REMOTE_SCHEMA

NAME='ecargo_owner_remote_test'
TOOLS={'search','fetch','discover_publications','describe_publication'}

def read_config(path):
    root=secure_path(path,directory=True)
    for file in ('empty-edge-verified.json','identity-probe.json','private.json','owner-index-v2.sqlite','origin-ca.pem','origin.pem','origin-key.pem','catalog.json'):
        secure_path(root/file)
    cfg=json.loads((root/'empty-edge-verified.json').read_bytes())
    probe=json.loads((root/'identity-probe.json').read_bytes())
    if cfg['profile']!=PROFILE or not probe['verified_owner'] or not probe['signed_assertion_verified'] or not probe['verified_subject']:
        raise ValueError('Missing validated owner identity')
    index=root/'owner-index-v2.sqlite'; index_sha=sha(index.read_bytes())
    prior=json.loads((root/'private.json').read_bytes())
    if index_sha!=prior.get('index_sha256') or prior.get('owner_subject')!=probe['verified_subject'] or prior.get('resource')!=cfg['resource']:
        raise ValueError('Reviewed index changed')
    if sha((root/'catalog.json').read_bytes())!=cfg['catalog_sha256']:raise ValueError('Catalog changed')
    return root,cfg,probe,index_sha

def spawn_origin(root,cfg_path):
    from uvicorn import Server
    s=read_settings(cfg_path,True);app,close=assemble(s);server=Server(config_for(app,s));thread=threading.Thread(target=server.run,daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:return (server,thread,close)
            if not thread.is_alive():raise ValueError('Origin failed to start')
            time.sleep(.05)
        raise TimeoutError('Origin did not become ready')
    except BaseException:
        stop((server,thread,close));raise

def stop(p):
    if isinstance(p,tuple):
        server,thread,close=p;server.should_exit=True;thread.join(8)
        if thread.is_alive():server.force_exit=True;thread.join(3)
        if not thread.is_alive():close()
    elif p and p.poll() is None:
        p.terminate()
        try:p.wait(timeout=8)
        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=8)

def enough_memory():
    if os.name!='nt':return False
    import ctypes
    class State(ctypes.Structure):
        _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong),('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
    s=State();s.dwLength=ctypes.sizeof(s)
    return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))) and s.ullAvailPhys>=4*1024**3

def codex_args(codex,resource):
    # The per-session capability remains a process environment variable; no
    # secrets in argv, config files or the question. Do not expose it to shell.
    value='mcp_servers={'+NAME+'={url='+json.dumps(resource)+',env_http_headers={"x-ecargo-owner-lease"="ECARGO_OWNER_CF_LEASE"}}}'
    return [codex,'-c',value,'-c','shell_environment_policy.inherit=none','-c','shell_environment_policy.exclude=["ECARGO_OWNER_CF_LEASE"]']

def list_tools(args,env,cwd):
    q=queue.Queue();p=subprocess.Popen(args+['app-server','--stdio'],cwd=str(cwd),env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8')
    def collect():
        for line in p.stdout:
            try:q.put(json.loads(line))
            except ValueError:pass
    threading.Thread(target=collect,daemon=True).start()
    def send(d):p.stdin.write(json.dumps(d)+'\n');p.stdin.flush()
    def wait(i):
        end=time.monotonic()+35
        while time.monotonic()<end:
            try:d=q.get(timeout=1)
            except queue.Empty:continue
            if d.get('id')==i:return d
        return {}
    try:
        send(dict(id=1,method='initialize',params={'clientInfo':{'name':'ecargo-own-remote-trial','version':'1.0'}}));assert 'result' in wait(1);send(dict(method='initialized'));send(dict(id=2,method='mcpServerStatus/list',params={'serverName':NAME}));rows=wait(2).get('result',{}).get('data',[])
        if len(rows)!=1 or rows[0].get('name')!=NAME or rows[0].get('authStatus')!='oAuth':return False
        return set(rows[0].get('tools',{}))==TOOLS
    except (OSError,AssertionError,ValueError):return False
    finally:stop(p)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--state',type=pathlib.Path,required=True);ap.add_argument('--check',action='store_true');ns=ap.parse_args()
    root,base,probe,index_sha=read_config(ns.state); codex=shutil.which('codex.exe') or shutil.which('codex');
    if not codex:raise ValueError('Codex CLI unavailable')
    # Confirm that this user already uses the subscription login; never use API key.
    env=os.environ.copy();env.pop('OPENAI_API_KEY',None);env.pop('CODEX_API_KEY',None)
    status=subprocess.run([codex,'login','status'],env=env,capture_output=True,text=True,timeout=20)
    if status.returncode or 'chatgpt' not in (status.stdout+status.stderr).casefold():raise ValueError('Sign in to Codex with your ChatGPT account first')
    print('Verified owner scope: 26 documents / 1,650 passages, one limited answer only. Remote: '+base['resource'])
    if ns.check:print('Prerequisites checked; no grant, server, model or login opened.');return 0
    if input('Type APPROVE REMOTE to authorize this one-answer research test: ').strip()!='APPROVE REMOTE':print('Cancelled; no evidence grant made.');return 0
    question=input('Your English research question (one line): ').strip()
    if not question or len(question)>500:raise ValueError('Enter a question of 1-500 characters')
    with socket.socket() as sock:sock.bind(('127.0.0.1',base['listen_port']))
    session=secrets.token_hex(8);cap=secrets.token_hex(32);env['ECARGO_OWNER_CF_LEASE']=cap
    cfg=base|dict(mode='empty',owner_subject=probe['verified_subject'],capability_sha256=sha(cap.encode()),capability_expires_at=int(time.time())+840,probe_receipt=f'{session}-empty-probe.json')
    args=codex_args(codex,cfg['resource']);empty=root/f'{session}-empty.json';empty.write_bytes(canonical(cfg));secure_path(empty)
    work=root/f'{session}-empty-work';work.mkdir();secure_path(work,True)
    origin=None;grant_path=None
    try:
        origin=spawn_origin(root,empty)
        if not list_tools(args,env,work):
            print('Complete the Cloudflare owner login and approve this Codex client in your browser, then return here.')
            if subprocess.run(args+['mcp','login',NAME,'--oauth-client-registration','dcr'],env=env,cwd=str(work)).returncode:raise ValueError('OAuth login failed')
        if not list_tools(args,env,work):raise ValueError('Protected empty tool discovery failed; evidence not activated')
        if not (root/cfg['probe_receipt']).is_file():raise ValueError('No authenticated empty receipt')
        verified=json.loads((root/cfg['probe_receipt']).read_bytes());assert verified['verified_subject']==probe['verified_subject'] and verified['signed_assertion_verified']
        stop(origin);origin=None
        cfg|=dict(mode='private',probe_receipt=f'{session}-private-probe.json',index='owner-index-v2.sqlite',index_sha256=index_sha,grant=f'{session}-grant.json',grant_sha256='0'*64,receipt=f'{session}-receipt.jsonl')
        if cfg['capability_expires_at']<=time.time()+215:raise ValueError('Capability too close to expiry; rerun')
        settings={k:v for k,v in cfg.items() if k!='profile'}
        for k in ('catalog','server_certificate','server_private_key','probe_receipt','index','grant','receipt'):settings[k]=root/settings[k]
        s=validate(Settings(**settings));grant=dict(schema=REMOTE_SCHEMA,recipient=RECIPIENT,index_sha256=index_sha,approval='local-owner-explicit-one-answer-remote',question_sha256=sha(question.encode()),nonce=secrets.token_hex(32),expires_at=int(time.time())+205,authority_sha256=s.authority_sha);g=canonical(grant);grant_path=root/cfg['grant'];grant_path.write_bytes(g);secure_path(grant_path);cfg['grant_sha256']=sha(g);private=root/f'{session}-private.json';private.write_bytes(canonical(cfg));secure_path(private)
        if not enough_memory():raise ValueError('Available Windows memory below 4 GiB; no model started')
        origin=spawn_origin(root,private)
        prompt='Answer one E-CARGO research question. Use ONLY the authorized MCP server '+NAME+' search/fetch tools for scholarly evidence. Never use shell, files, other tools, internet or private data. Cite exact DOI/page based on fetched evidence. If missing, say what is unsupported. Question: '+question
        print('Now asking your own signed-in Codex account. One-answer lease expires in about 3 minutes.')
        p=subprocess.Popen(args+['exec','--ephemeral','--skip-git-repo-check','--sandbox','read-only','-'],cwd=str(work),env=env,stdin=subprocess.PIPE,text=True,encoding='utf-8')
        try:p.communicate(prompt,timeout=175)
        except subprocess.TimeoutExpired:stop(p);raise ValueError('Time limit expired')
        finally:stop(p)
        return p.returncode or 0
    finally:
        if grant_path:grant_path.write_bytes(b'{}')
        stop(origin)
        # Lease is explicitly withdrawn even on cancellation; no persistent
        # private origin is left and no global MCP registration was changed.
        print('Remote evidence lease withdrawn; independent private origin stopped.')

if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,TimeoutError,AssertionError,subprocess.SubprocessError,KeyboardInterrupt): print('Trial refused or interrupted; private evidence grant is withdrawn.');raise SystemExit(1)
