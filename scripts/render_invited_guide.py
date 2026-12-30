"""Render a static, secret-free invitation guide + QR. Never configures a service."""
from __future__ import annotations
import argparse,html,json,re
from pathlib import Path
from urllib.parse import urlsplit

def public_url(value,*,preview=False,mcp=False):
    u=urlsplit(value)
    if (u.scheme!="https" or not u.hostname or u.netloc!=u.hostname or u.query or u.fragment
        or u.username or u.password or any(c.isspace() for c in value)
        or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z0-9-]+",u.hostname)
        or (mcp and u.path!="/mcp") or not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)+",u.path)
        or any(x in (".","..") for x in u.path.split("/"))
        or preview!=u.hostname.endswith(".invalid")):
        raise ValueError("Canonical non-secret guide and MCP URLs required; preview uses .invalid")
    return value

def render(guide,endpoint,out,*,preview=False):
    guide=public_url(guide,preview=preview);endpoint=public_url(endpoint,preview=preview,mcp=True)
    if guide==endpoint:raise ValueError("Guide must be separate from MCP endpoint")
    import segno
    if segno.__version__!="1.6.6":raise ValueError("Reviewed QR encoder version required")
    out.mkdir(parents=True,exist_ok=False)
    qr=segno.make_qr(guide,error="m")
    qr.save(out/"Connect-QR.svg",scale=8,border=4,dark="#101c2f",light="#ffffff")
    url=html.escape(endpoint)
    guide_url=html.escape(guide)
    label="PREVIEW ONLY — not a live service" if preview else "Invite-only connection guide — activate your invitation first"
    doc=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Connect E-CARGO</title>
<style>body{{font:16px/1.6 system-ui,sans-serif;background:#f5f7fb;color:#101c2f;margin:0}}main{{max-width:780px;margin:auto;padding:30px 20px}}section{{background:white;border:1px solid #dfe6ef;border-radius:18px;padding:24px;margin:20px 0}}h1{{font-size:2.4rem;margin:.2em 0}}h2{{font-size:1.3rem}}pre,code{{background:#eef3f9;border-radius:6px;padding:4px;overflow-wrap:anywhere;white-space:pre-wrap}}.badge{{font-weight:600;color:#155e75}}.qr{{width:180px;height:180px}}a{{color:#155e75}}</style></head><body><main>
<p class="badge">{label}</p><h1>E-CARGO Evidence</h1><p>Use your own AI account to search E-CARGO publications and read evidence that your invitation explicitly permits. No E-CARGO model API key is required.</p>
<section><h2>1. Connection address</h2><p>After your own invitation is active, copy the MCP address:</p><p><code>{url}</code></p>
<p>Sign in with the exact email your invitation uses. The address alone is not an invitation or a credential.</p></section>
<section><h2>2. Choose your AI</h2><h3>Codex CLI / desktop</h3><pre>codex mcp add ecargo-invited --url {url}
codex mcp login ecargo-invited
codex mcp list</pre><p>Complete the browser sign-in if prompted, then open a new Codex chat. <a href="https://developers.openai.com/learn/docs-mcp">Official connection guide</a>.</p>
<h3>Claude web / desktop</h3><p>Open Customize → Connectors → Add custom connector; enter the URL above and use the OAuth method offered by the approved configuration. Sign in with your own identity. <a href="https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp">Official guide</a>.</p>
<h3>ChatGPT web</h3><p>If your workspace/account supports custom MCP servers, its authorized administrator or developer can add the URL and complete app authorization. <a href="https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt">Official guide</a>. Personal account availability must be checked; it is not guaranteed.</p></section>
<section><h2>3. First question</h2><p><code>Use E-CARGO Evidence to discover publications about group role assignment. If authorized excerpts are available, search and fetch the relevant passages; cite their DOI and page. State when evidence is unavailable.</code></p><p>Initial metadata-only access returns publication records, not paper text. Your own AI provider processes any query and eligible results; verify its policies and plan. Revocation blocks future tool access, but cannot delete prior chats or copies.</p></section>
<section><h2>Share the connection guide</h2><img class="qr" src="Connect-QR.svg" alt="QR code for the connection guide"><p><a href="{guide_url}">{guide_url}</a></p><p>The QR contains only this guide URL, never an OAuth token, API key, email or corpus permission. It does not install the connector automatically.</p></section>
<p>Invite-only research pilot. Connection instructions are not a statement that a particular host or source grant is live.</p></main></body></html>"""
    (out/"Connect.html").write_text(doc,encoding="utf-8")
    row={"guide_url":guide,"mcp_url":endpoint,"qr_payload":"guide_url_only","qr_encoder":segno.__version__,"qr_designator":qr.designator,"preview":preview,"live_endpoint_verified":False}
    (out/"Guide-Receipt.json").write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8")
    return row

if __name__=="__main__":
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--guide-url",required=True);p.add_argument("--mcp-url",required=True);p.add_argument("--output",required=True,type=Path);p.add_argument("--preview",action="store_true")
    a=p.parse_args()
    print(json.dumps(render(a.guide_url,a.mcp_url,a.output,preview=a.preview)))
