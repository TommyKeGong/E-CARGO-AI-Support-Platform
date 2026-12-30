import { useEffect, useState } from 'react'
import './onboarding.css'

const DOCS = 'https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/blob/work/mcp-offline-qa-hardening-20261230/docs/'
const LOCAL_GUIDE = DOCS + 'mcp-reviewed-fictional-host.md#portable-reviewed-owner-bundle-december-30'
const REMOTE_GUIDE = DOCS + 'mcp-first-connection.md#before-inviting-someone-in-chatgpt-or-claude'

function initialTheme(): 'light' | 'dark' {
  try {
    return window.localStorage.getItem('ecargo-theme') === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

function ExternalArrow() {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M7 17 17 7M8 7h9v9" /></svg>
}

export default function Onboarding() {
  const [theme, setTheme] = useState(initialTheme)
  useEffect(() => {
    try {
      window.localStorage.setItem('ecargo-theme', theme)
    } catch {
      // A blocked theme preference must not prevent viewing the guide.
    }
  }, [theme])

  return (
    <main className="app-shell mcp-onboarding-shell" data-theme={theme}>
      <header className="mcp-onboarding-top">
        <a className="brand" href="/" aria-label="Back to Research Copilot">
          <span className="brand-mark"><img src="/e-cargo-graph-avatar.png?v=2" alt="" /></span>
          <span className="brand-name"><strong>E-CARGO</strong><small>Research Copilot</small></span>
        </a>
        <div className="mcp-onboarding-top-actions">
          <span className="mcp-preview-tag">Setup preview</span>
          <button className="icon-button" type="button" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} aria-pressed={theme === 'dark'} onClick={() => setTheme((value) => value === 'dark' ? 'light' : 'dark')}>
            <svg aria-hidden="true" className="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              {theme === 'dark' ? <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4m11.4-11.4 1.4-1.4" /></> : <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />}
            </svg>
          </button>
        </div>
      </header>
      <div className="mcp-onboarding-content">
        <section className="mcp-hero" aria-labelledby="mcp-title">
          <span className="mcp-eyebrow">Model Context Protocol</span>
          <h1 id="mcp-title">Connect your AI</h1>
          <p>Use your own AI to find and cite approved E-CARGO research. Your AI generates the answer; E-CARGO supplies evidence.</p>
          <div className="mcp-evidence-flow" aria-label="Your AI sends a search request, E-CARGO MCP searches approved evidence, then your AI receives cited passages.">
            <div><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M20 11a8 8 0 0 1-8 8H6l-3 2v-7a8 8 0 0 1 8-8h1a8 8 0 0 1 8 5Z"/><path d="M8 11h8m-8 4h5"/></svg><strong>Your AI</strong><small>Ask a question</small></div>
            <span aria-hidden="true" className="mcp-flow-arrow">→</span>
            <div><svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><circle cx="5" cy="5" r="2"/><circle cx="19" cy="5" r="2"/><circle cx="19" cy="19" r="2"/><circle cx="5" cy="19" r="2"/><path d="m7 7 3 3m4 4 3 3m0-10-3 3m-4 4-3 3"/></svg><strong>E-CARGO MCP</strong><small>Search and fetch</small></div>
            <span aria-hidden="true" className="mcp-flow-arrow">→</span>
            <div><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M6 3h9l3 3v15H6zM15 3v5h4M9 12h6M9 16h6"/></svg><strong>Evidence</strong><small>Source and page</small></div>
          </div>
        </section>
        <section className="mcp-options" aria-label="Connection options">
          <article className="mcp-option mcp-option-local">
            <div className="mcp-option-heading">
              <span className="mcp-option-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4m-5-12 2 2-2 2m5 0h5"/></svg></span>
              <span className="mcp-status mcp-status-reviewed">Fictional test verified</span>
            </div>
            <h2>Local AI host</h2>
            <p>The Windows Codex CLI successfully searched and fetched fictional evidence using a signed-in ChatGPT account.</p>
            <ol className="mcp-steps">
              <li>Obtain the reviewed portable kit from the project owner.</li>
              <li>Review the setup guide and explicitly approve fictional sources.</li>
              <li>Add the generated config to your compatible local host for the trial.</li>
            </ol>
            <a className="mcp-primary-link" href={LOCAL_GUIDE} target="_blank" rel="noreferrer">Read local setup guide <ExternalArrow /></a>
            <small className="mcp-option-foot">The portable kit was tested separately with the official MCP SDK. No real papers are included.</small>
          </article>
          <article className="mcp-option">
            <div className="mcp-option-heading">
              <span className="mcp-option-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18m0-18a15 15 0 0 0 0 18"/></svg></span>
              <span className="mcp-status mcp-status-pending">Not available yet</span>
            </div>
            <h2>ChatGPT web and other hosted AI</h2>
            <p>A protected remote MCP candidate has been tested locally. No public MCP connection or hosted AI login is verified.</p>
            <ul className="mcp-checklist">
              <li>Eligible AI host and account</li>
              <li>Protected HTTPS endpoint and real sign-in</li>
              <li>Explicit permission for each source and receiving client</li>
            </ul>
            <a className="mcp-secondary-link" href={REMOTE_GUIDE} target="_blank" rel="noreferrer">View remote requirements <ExternalArrow /></a>
            <small className="mcp-option-foot">Your website login is separate. There is no remote URL to connect today.</small>
          </article>
        </section>
        <aside className="mcp-data-note" aria-label="Model key and source permissions">
          <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3"/></svg>
          <div><strong>No E-CARGO model API key</strong><p>For signed-in Codex, use your existing account; host usage and policies still apply. Only explicitly approved evidence can be shared with a host.</p></div>
        </aside>
        <p className="mcp-onboarding-back"><a href="/">← Back to Research Copilot</a></p>
      </div>
    </main>
  )
}
