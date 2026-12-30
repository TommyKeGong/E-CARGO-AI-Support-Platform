import { useEffect, useRef, useState, type ReactNode } from 'react'
import { AssistantAvatar } from './AssistantAvatar'
import { mcpOnboardingEnabled } from './mcp-onboarding/preview'
import { ApiError, api } from './api'
import type {
  AgentAskResponse,
  AgentTraceEntry,
  AskResponse,
  Citation,
  ConversationMessage,
  DocumentChunk,
  DocumentDetail,
  DocumentListItem,
  Evidence,
  ErrorCategory,
  PageContext,
} from './types'

type View = 'chat' | 'library' | 'sources'
type Mode = 'rag' | 'agent'
type Theme = 'light' | 'dark'
type ResearchResponse = AskResponse | AgentAskResponse

function readThemePreference(): Theme {
  try {
    return window.localStorage.getItem('ecargo-theme') === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

interface SourceTarget {
  documentId: string
  page: number
}

interface ChatTurn {
  id: string
  question: string
  mode: Mode
  state: 'pending' | 'complete' | 'error'
  response?: ResearchResponse
  error?: string
}

interface ChatSession {
  id: string
  title: string
  turns: ChatTurn[]
}

function createChatSession(): ChatSession {
  return {
    id: 'chat-' + Date.now() + '-' + Math.random().toString(36).slice(2),
    title: 'New chat',
    turns: [],
  }
}

function chatTitle(question: string): string {
  const title = question.trim().replace(/\\s+/g, ' ')
  return title.length > 32 ? title.slice(0, 32) + '…' : title
}

function isAgentResponse(response: ResearchResponse): response is AgentAskResponse {
  return 'tool_call_count' in response
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const categoryMessage = categoryLabel(error.errorCategory)
    return categoryMessage ?? error.message
  }
  return 'The E-CARGO RAG service is temporarily unavailable. Please try again later.'
}

function categoryLabel(category: ErrorCategory | null | undefined): string | undefined {
  if (!category) return undefined
  const labels: Record<ErrorCategory, string> = {
    RETRIEVAL_ERROR: 'Retrieval unavailable',
    TOOL_ARGUMENT_ERROR: 'Research tool request was invalid',
    DOCUMENT_RESOLUTION_ERROR: 'A referenced paper could not be resolved',
    PROVIDER_UNAVAILABLE: 'Model provider unavailable',
    PROVIDER_AUTHENTICATION_ERROR: 'Provider authentication failed',
    PROVIDER_RATE_LIMITED: 'Model provider is rate limiting requests',
    PROVIDER_TIMEOUT: 'Model provider timed out',
    CONTEXT_LIMIT_EXCEEDED: 'The request exceeds the model context limit',
    UNSUPPORTED_CAPABILITY: 'The selected model cannot run this request mode',
    INVALID_PROVIDER_REQUEST: 'The model request was rejected',
    SAFETY_REFUSAL: 'The provider declined this request',
    EXTERNAL_DATA_BLOCKED: 'External processing is not authorized for this evidence',
    UNKNOWN_PROVIDER_ERROR: 'Model provider failed',
    AGENT_DEADLINE_EXCEEDED: 'Research request timed out',
    AGENT_LIMIT_EXCEEDED: 'Research Agent limit reached',
    OUTPUT_TRUNCATED: 'Model output was incomplete',
    PROVIDER_OUTPUT_ERROR: 'Model returned an invalid response',
    CITATION_VALIDATION_ERROR: 'Citation validation failed',
    INSUFFICIENT_EVIDENCE: 'Insufficient evidence',
    DATABASE_UNAVAILABLE: 'Research database unavailable',
    INTERNAL_ERROR: 'Internal service error',
  }
  return labels[category]
}

function statusLabel(response: ResearchResponse): string {
  if (response.status === 'provider_error') {
    return categoryLabel(response.error_category) ?? 'Research request failed'
  }
  if (response.error_category) return categoryLabel(response.error_category) ?? 'Research response'
  const labels: Record<ResearchResponse['status'], string> = {
    answered: 'Answer ready',
    evidence_retrieved: 'Evidence retrieved',
    insufficient_evidence: 'Insufficient evidence',
    provider_error: 'Research request failed',
  }
  return labels[response.status]
}

function responseModeLabel(response: ResearchResponse): string {
  switch (response.intent) {
    case 'greeting': return 'Conversation'
    case 'system_help': return 'Research help'
    case 'general_chat': return 'General chat'
    case 'follow_up': return 'Research follow-up'
    default: return response.response_mode === 'conversation' ? 'Conversation' : 'Paper-grounded'
  }
}

function requestHistory(turns: ChatTurn[]): ConversationMessage[] {
  const history: ConversationMessage[] = []
  for (const turn of turns.filter((item) => item.state === 'complete').slice(-6)) {
    history.push({ role: 'user', content: turn.question.slice(0, 500) })
  }
  return history.slice(-12)
}

export default function App() {
  const [view, setView] = useState<View>('chat')
  const [theme, setTheme] = useState<Theme>(readThemePreference)
  const [apiAvailable, setApiAvailable] = useState<boolean | null>(null)
  const [sourceTarget, setSourceTarget] = useState<SourceTarget | null>(null)
  const [sessions, setSessions] = useState<ChatSession[]>(() => [createChatSession()])
  const [activeChatId, setActiveChatId] = useState(() => sessions[0].id)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const activeSession = sessions.find((session) => session.id === activeChatId) ?? sessions[0]
  const recentSessions = sessions.filter((session) => session.turns.length > 0)

  useEffect(() => {
    try {
      window.localStorage.setItem('ecargo-theme', theme)
    } catch {
      // Keep theme switching available when browser storage is disabled.
    }
  }, [theme])

  useEffect(() => {
    let mounted = true
    api.health().then(({ status }) => {
      if (mounted) setApiAvailable(status === 'healthy')
    }).catch(() => {
      if (mounted) setApiAvailable(false)
    })
    return () => { mounted = false }
  }, [])

  function openSource(documentId: string, page: number) {
    setSourceTarget({ documentId, page })
    setView('sources')
    setSidebarOpen(false)
  }

  function startNewChat() {
    const session = createChatSession()
    setSessions((current) => [...current.filter((item) => item.turns.length > 0), session])
    setActiveChatId(session.id)
    setView('chat')
    setSidebarOpen(false)
  }

  function addTurn(sessionId: string, turn: ChatTurn) {
    setSessions((current) => current.map((session) => {
      if (session.id !== sessionId) return session
      return {
        ...session,
        title: session.turns.length === 0 ? chatTitle(turn.question) : session.title,
        turns: [...session.turns, turn],
      }
    }))
  }

  function updateTurn(sessionId: string, turnId: string, update: Partial<ChatTurn>) {
    setSessions((current) => current.map((session) => session.id !== sessionId ? session : {
      ...session,
      turns: session.turns.map((turn) => turn.id === turnId ? { ...turn, ...update } : turn),
    }))
  }

  const viewTitle = view === 'chat' ? activeSession.title : view === 'library' ? 'Document library' : 'Source chunks'

  return (
    <main className={sidebarCollapsed ? 'app-shell app-shell-collapsed' : 'app-shell'} data-theme={theme}>
      {sidebarOpen && <button aria-label="Close navigation" className="sidebar-backdrop" onClick={() => setSidebarOpen(false)} type="button" />}
      <aside aria-label="Main navigation" className={'sidebar' + (sidebarOpen ? ' sidebar-open' : '')}>
        <div className="sidebar-brand-row">
          <a className="brand" href="#chat" onClick={(event) => { event.preventDefault(); setView('chat') }}>
            <span className="brand-mark"><ECargoMark /></span>
            <span className="brand-name"><strong>E-CARGO</strong><small>Research Copilot</small></span>
          </a>
          <button aria-label="Collapse sidebar" className="icon-button sidebar-collapse" onClick={() => { setSidebarCollapsed(true); setSidebarOpen(false) }} type="button"><Icon name="panel" /></button>
        </div>

        <button className="new-chat-button" onClick={startNewChat} type="button">
          <Icon name="plus" /><span>New chat</span>
        </button>

        <nav aria-label="Workspace navigation" className="sidebar-nav">
          <button className={view === 'chat' ? 'nav-item nav-item-active' : 'nav-item'} onClick={() => { setView('chat'); setSidebarOpen(false) }} type="button"><Icon name="chat" /><span>Research chat</span></button>
          <button className={view === 'library' ? 'nav-item nav-item-active' : 'nav-item'} onClick={() => { setView('library'); setSidebarOpen(false) }} type="button"><Icon name="library" /><span>Document library</span></button>
          <button className={view === 'sources' ? 'nav-item nav-item-active' : 'nav-item'} onClick={() => { setView('sources'); setSidebarOpen(false) }} type="button"><Icon name="sources" /><span>Source chunks</span></button>
          {mcpOnboardingEnabled(import.meta.env.MODE, import.meta.env.VITE_MCP_ONBOARDING_PREVIEW) && (
            <a className="nav-item" href="/connect-your-ai" target="_blank" rel="noopener noreferrer" aria-label="Connect your AI (opens setup preview in a new tab)"><Icon name="arrow-up-right" /><span>Connect your AI</span></a>
          )}
        </nav>

        <div className="sidebar-section-title">Recent chats</div>
        <div className="chat-history-list">
          {recentSessions.length === 0 ? (
            <p className="sidebar-empty">Your chats from this session will appear here.</p>
          ) : recentSessions.map((session) => (
            <button className={activeChatId === session.id && view === 'chat' ? 'history-item history-item-active' : 'history-item'} key={session.id} onClick={() => { setActiveChatId(session.id); setView('chat'); setSidebarOpen(false) }} type="button">
              <span className="history-item-title">{session.title}</span>
            </button>
          ))}
        </div>

        <div className="sidebar-bottom">
          <div className="local-workspace-icon"><Icon name="lock" /></div>
          <div><strong>Research workspace</strong><span>Chats last for this browser session.</span></div>
        </div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          {sidebarCollapsed && <button aria-label="Expand sidebar" className="icon-button desktop-sidebar-button" onClick={() => setSidebarCollapsed(false)} type="button"><Icon name="panel" /></button>}
          <button aria-label="Open navigation" className="icon-button mobile-menu-button" onClick={() => setSidebarOpen(true)} type="button"><Icon name="menu" /></button>
          <div className="topbar-heading"><span className="topbar-title">{viewTitle}</span><span className="topbar-subtitle">Evidence-grounded E-CARGO research</span></div>
          <div className="topbar-actions">
            <button
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              aria-pressed={theme === 'dark'}
              className="icon-button theme-toggle"
              onClick={() => setTheme((current) => current === 'dark' ? 'light' : 'dark')}
              title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              type="button"
            >
              <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
            </button>
            <div className="topbar-right"><span className={apiAvailable === false ? 'connection-dot connection-dot-unavailable' : 'connection-dot'} /><span>{apiAvailable === false ? 'Research service unavailable' : apiAvailable === null ? 'Checking research service' : 'Research service ready'}</span><span className="topbar-divider" /><span className="topbar-safe">Evidence first</span></div>
          </div>
        </header>

        {apiAvailable === false && (
          <div className="service-unavailable-banner" role="status">
            The research workspace is available, but answers are temporarily unavailable. Please try again later.
          </div>
        )}

        <div className={view === 'chat' ? 'workspace-body workspace-body-chat' : 'workspace-body'}>
          {view === 'chat' && <ChatView key={activeSession.id} session={activeSession} onAddTurn={addTurn} onUpdateTurn={updateTurn} onOpenSource={openSource} />}
          {view === 'library' && <div className="view-page"><LibraryView onOpenSource={openSource} /></div>}
          {view === 'sources' && <div className="view-page"><SourcesView target={sourceTarget} onOpenSource={openSource} /></div>}
        </div>
      </section>
    </main>
  )
}

function ChatView({
  session,
  onAddTurn,
  onUpdateTurn,
  onOpenSource,
}: {
  session: ChatSession
  onAddTurn: (sessionId: string, turn: ChatTurn) => void
  onUpdateTurn: (sessionId: string, turnId: string, update: Partial<ChatTurn>) => void
  onOpenSource: (documentId: string, page: number) => void
}) {
  const [mode, setMode] = useState<Mode>('rag')
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const chatScrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const scrollArea = chatScrollRef.current
    if (!scrollArea) return
    scrollArea.scrollTo({ top: scrollArea.scrollHeight, behavior: 'smooth' })
  }, [session.turns])

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = question.trim()
    if (!trimmed || loading) return
    const turn: ChatTurn = {
      id: 'turn-' + Date.now() + '-' + Math.random().toString(36).slice(2),
      question: trimmed,
      mode,
      state: 'pending',
    }
    onAddTurn(session.id, turn)
    setQuestion('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    setLoading(true)
    try {
      const response = await api.ask(trimmed, mode, requestHistory(session.turns))
      onUpdateTurn(session.id, turn.id, { state: 'complete', response })
    } catch (requestError) {
      onUpdateTurn(session.id, turn.id, { state: 'error', error: errorMessage(requestError) })
    } finally {
      setLoading(false)
    }
  }

  const suggestions = [
    { icon: '◌', title: 'Understand E-CARGO', detail: 'How the model describes collaboration', question: 'How does the E-CARGO model describe a collaborative environment?' },
    { icon: '⌘', title: 'Explore role assignment', detail: 'Search the relationship between tasks and roles', question: 'How does role assignment help teams complete tasks?' },
    { icon: '◇', title: 'Find conflict resolution', detail: 'Review evidence about collaboration constraints', question: 'How does the literature address conflict in collaboration?' },
    { icon: '⌕', title: 'Browse application research', detail: 'Search the indexed literature', question: 'Which papers discuss applications of E-CARGO?' },
  ]

  return (
    <section className="chat-view">
      <div className="chat-scroll-area" ref={chatScrollRef}>
        {session.turns.length === 0 ? (
          <div className="welcome-screen">
            <div className="welcome-symbol"><ECargoMark /></div>
            <p className="welcome-eyebrow">E-CARGO Research Copilot</p>
            <h1>Explore E-CARGO and RBC research</h1>
            <p className="welcome-copy">Ask about E-CARGO and Role-Based Collaboration, then inspect retrieved evidence and source citations.</p>
            {import.meta.env.MODE === 'cloudflare' &&
              import.meta.env.VITE_SYNTHETIC_ADVISOR_DEMO === 'true' &&
              window.location.pathname === '/' && (
                <nav aria-label="Solution Advisor preview" className="mb-4 flex flex-wrap gap-2">
                  <a className="button-primary flex min-h-11 items-center text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700" href="/advisor-workspace">
                    Solution Advisor
                  </a>
                  <a className="button-quiet flex min-h-11 items-center text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700" href="/advisor-demo">
                    View examples
                  </a>
                </nav>
              )}
            <div className="suggestion-grid">
              {suggestions.map((item) => (
                <button key={item.title} onClick={() => { setQuestion(item.question); textareaRef.current?.focus() }} type="button">
                  <span className="suggestion-icon">{item.icon}</span>
                  <span><strong>{item.title}</strong><small>{item.detail}</small></span>
                  <Icon name="arrow-up-right" />
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="message-list">
            {session.turns.map((turn) => <ConversationItem key={turn.id} turn={turn} onOpenSource={onOpenSource} />)}
          </div>
        )}
      </div>

      <div className="composer-dock">
        <form className="composer-wrap" onSubmit={submit}>
          <label className="sr-only" htmlFor="question">Enter a research question</label>
          <textarea
            autoComplete="off"
            className="composer-input"
            id="question"
            maxLength={500}
            onChange={(event) => setQuestion(event.target.value)}
            onInput={(event) => {
              event.currentTarget.style.height = 'auto'
              event.currentTarget.style.height = Math.min(event.currentTarget.scrollHeight, 180) + 'px'
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
            placeholder="Ask a question about E-CARGO research…"
            ref={textareaRef}
            rows={1}
            value={question}
          />
          <div className="composer-toolbar">
            <div aria-label="Answer mode" className="mode-switch" role="group">
              <button aria-pressed={mode === 'rag'} className={mode === 'rag' ? 'mode-button mode-button-active' : 'mode-button'} onClick={() => setMode('rag')} type="button"><Icon name="sparkle" />Literature Q&amp;A</button>
              <button aria-pressed={mode === 'agent'} className={mode === 'agent' ? 'mode-button mode-button-active' : 'mode-button'} onClick={() => setMode('agent')} type="button"><Icon name="agent" />Research Agent</button>
            </div>
            <div className="composer-actions">
              <span className="input-hint">{question.length}/500</span>
              <button aria-label="Send question" className="send-button" disabled={loading || question.trim().length === 0} type="submit"><Icon name="arrow-up" /></button>
            </div>
          </div>
        </form>
        <p className="composer-disclaimer">Answers use retrieved literature. Citations are checked against indexed sources · Shift + Enter for a new line</p>
      </div>
    </section>
  )
}

function ConversationItem({ turn, onOpenSource }: { turn: ChatTurn; onOpenSource: (documentId: string, page: number) => void }) {
  return (
    <article className="conversation-turn">
      <div className="user-message-row">
        <div className="user-message-bubble">{turn.question}</div>
      </div>
      <div className="assistant-message-row">
        <AssistantAvatar isThinking={turn.state === 'pending'} />
        <div className="assistant-message-content">
          {turn.state === 'pending' ? (
            <PendingAnswer />
          ) : turn.state === 'error' ? (
            <div className="request-error" role="alert"><strong>Request failed</strong><p>{turn.error}</p></div>
          ) : turn.response ? (
            <>
              <div className="answer-meta">
                <span className="answer-author">E-CARGO</span>
                <span className="provider-label">{turn.response.provider === 'intent-router' ? 'Quick response' : turn.response.provider}</span>
                {turn.response.model_id && <span className="provider-label">{turn.response.model_id}</span>}
                {turn.response.execution_location && turn.response.execution_location !== 'unknown' && <span className="provider-label">{turn.response.execution_location === 'local' ? 'Local' : 'External'}</span>}
                <span className="response-mode-label">{responseModeLabel(turn.response)}</span>
                <span className={'status-label status-' + turn.response.status}>{statusLabel(turn.response)}</span>
                {isAgentResponse(turn.response) && <span className="agent-meta">{turn.response.tool_call_count} tool calls · {(turn.response.execution_time_ms / 1000).toFixed(1)} sec</span>}
                {!isAgentResponse(turn.response) && turn.response.provider_latency_ms !== undefined && turn.response.provider_latency_ms > 0 && <span className="agent-meta">Model {(turn.response.provider_latency_ms / 1000).toFixed(1)} sec</span>}
                {turn.response.usage?.source === 'provider_reported' && <span className="agent-meta">{turn.response.usage.input_tokens ?? '?'} in · {turn.response.usage.output_tokens ?? '?'} out</span>}
                {turn.response.request_id && <span className="agent-meta" title={'Request ID: ' + turn.response.request_id}>Request {turn.response.request_id.slice(0, 8)}</span>}
              </div>
              <div className="answer-text">{turn.response.answer ?? 'Evidence was retrieved, but this mode did not generate an answer. Expand the evidence below or revise your question and try again.'}</div>
              {turn.response.invalid_citation_count > 0 && <p className="citation-warning" role="status">{turn.response.invalid_citation_count} citation(s) failed validation and were excluded from the answer.</p>}
              <CitationList citations={turn.response.citations} onOpenSource={onOpenSource} />
              <EvidenceList evidence={turn.response.evidence} onOpenSource={onOpenSource} />
              {isAgentResponse(turn.response) && turn.response.debug_trace && <AgentTrace trace={turn.response.debug_trace} />}
            </>
          ) : null}
        </div>
      </div>
    </article>
  )
}

function PendingAnswer() {
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const message = elapsedSeconds < 5 ? 'Preparing a response…' : 'Still working on your response…'
  const elapsedLabel = elapsedSeconds < 60
    ? `${elapsedSeconds}s`
    : `${Math.floor(elapsedSeconds / 60)}m ${elapsedSeconds % 60}s`

  useEffect(() => {
    const timer = window.setInterval(() => setElapsedSeconds((elapsed) => elapsed + 1), 1000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <div aria-live="polite" className="pending-answer" role="status">
      <span aria-hidden="true" className="loading-indicator" />
      <span className="pending-copy">
        <span className="pending-stage" key={message}>{message}</span>
        <span aria-hidden="true" className="pending-elapsed">{elapsedLabel}</span>
      </span>
    </div>
  )
}

function CitationList({ citations, onOpenSource }: { citations: Citation[]; onOpenSource: (documentId: string, page: number) => void }) {
  if (!citations.length) return null
  return (
    <div className="citation-section">
      <p className="section-kicker">Citations</p>
      <ul className="citation-list">
        {citations.map((citation) => (
          <li key={citation.document_id + '-' + citation.chunk_id}>
            <button className="citation-chip" onClick={() => onOpenSource(citation.document_id, citation.pdf_page_number)} type="button">
              <Icon name="file" /><span>{citation.source_filename}</span><small>Page {citation.pdf_page_number}</small>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function EvidenceList({ evidence, onOpenSource }: { evidence: Evidence[]; onOpenSource: (documentId: string, page: number) => void }) {
  if (!evidence.length) return null
  return (
    <details className="evidence-details">
      <summary><span>Retrieved evidence</span><span className="evidence-count">{evidence.length}</span></summary>
      <div className="evidence-list">
        {evidence.map((item) => (
          <article className="evidence-item" key={item.chunk_id}>
            <button className="evidence-source" onClick={() => onOpenSource(item.document_id, item.pdf_page_number)} type="button">
              <Icon name="file" /><span>{item.source_filename} · Page {item.pdf_page_number}</span><span className="evidence-open-label">View source</span>
            </button>
            <div className="evidence-item-meta"><code>{item.chunk_id}</code>{item.similarity_score !== null && <span>Similarity {item.similarity_score.toFixed(3)}</span>}</div>
            <p className="evidence-text">{item.text}</p>
          </article>
        ))}
      </div>
    </details>
  )
}

function AgentTrace({ trace }: { trace: AgentTraceEntry[] }) {
  return (
    <details className="agent-trace">
      <summary>Agent trace</summary>
      <ol>
        {trace.map((item) => <li key={item.step + '-' + item.event}>{'Step ' + item.step + ': ' + item.event}{item.tool_name ? ' · ' + item.tool_name : ''}{item.result_item_count !== null ? ' · ' + item.result_item_count + ' evidence items' : ''}{item.message ? ' · ' + item.message : ''}</li>)}
      </ol>
    </details>
  )
}

function Icon({ name }: { name: 'chat' | 'library' | 'sources' | 'plus' | 'panel' | 'menu' | 'arrow-up' | 'arrow-up-right' | 'sparkle' | 'agent' | 'file' | 'lock' | 'moon' | 'sun' }) {
  const paths: Record<string, ReactNode> = {
    chat: <><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l-2 2v-7.5A7.5 7.5 0 0 1 10.5 6H12a8 8 0 0 1 8 5.5Z" /><path d="M8 11h8M8 14h5" /></>,
    library: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21V5.5Z" /><path d="M4 17.5A2.5 2.5 0 0 1 6.5 15H20M8 7h8" /></>,
    sources: <><path d="M7 3h8l4 4v14H7z" /><path d="M15 3v5h4M10 12h6M10 16h6" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    panel: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></>,
    menu: <><path d="M4 7h16M4 12h16M4 17h16" /></>,
    'arrow-up': <><path d="M12 19V5M5 12l7-7 7 7" /></>,
    'arrow-up-right': <><path d="M7 17 17 7M8 7h9v9" /></>,
    sparkle: <><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z" /><path d="m19 14 .8 2.2L22 17l-2.2.8L19 20l-.8-2.2L16 17l2.2-.8L19 14Z" /></>,
    agent: <><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2M4 4l2 2M20 4l-2 2" /></>,
    file: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></>,
    lock: <><rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" /></>,
    moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" /></>,
  }
  return <svg aria-hidden="true" className="ui-icon" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" viewBox="0 0 24 24">{paths[name]}</svg>
}

function ECargoMark() {
  return <img alt="" aria-hidden="true" className="ecargo-mark-image" src="/e-cargo-graph-avatar.png?v=2" />
}

function LibraryView({ onOpenSource }: { onOpenSource: (documentId: string, page: number) => void }) {
  const [documents, setDocuments] = useState<DocumentListItem[]>([])
  const [selected, setSelected] = useState<DocumentDetail | null>(null)
  const [chunks, setChunks] = useState<DocumentChunk[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)

  async function loadDocuments() {
    setLoading(true)
    setError(null)
    try {
      const response = await api.listDocuments()
      setDocuments(response.items)
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void loadDocuments() }, [])

  async function selectDocument(documentId: string) {
    setError(null)
    try {
      const [detail, page] = await Promise.all([api.getDocument(documentId), api.getChunks(documentId)])
      setSelected(detail)
      setChunks(page.items)
    } catch (requestError) {
      setError(errorMessage(requestError))
    }
  }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      await api.uploadDocument(file)
      await loadDocuments()
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setUploading(false)
    }
  }

  async function deleteSelected() {
    if (!selected || !window.confirm(`Delete ${selected.source_filename} and its indexed chunks? This cannot restore the uploaded original.`)) return
    try {
      await api.deleteDocument(selected.document_id)
      setSelected(null)
      setChunks([])
      await loadDocuments()
    } catch (requestError) {
      setError(errorMessage(requestError))
    }
  }

  return (
    <section className="grid gap-5 lg:grid-cols-[22rem_minmax(0,1fr)]">
      <aside className="panel p-5">
        <div className="flex items-center justify-between gap-2"><div><p className="eyebrow">Library</p><h2 className="font-semibold">Indexed documents</h2></div><button className="button-quiet text-sm" onClick={() => void loadDocuments()} type="button">Refresh</button></div>
        <label className="button-primary mt-5 block cursor-pointer text-center text-sm">
          {uploading ? 'Uploading…' : 'Upload PDF'}
          <input accept="application/pdf,.pdf" className="sr-only" disabled={uploading} onChange={(event) => void upload(event)} type="file" />
        </label>
        <p className="mt-2 text-xs text-ink/55">The API validates PDF content and its configured size limit.</p>
        <div className="mt-5 space-y-2">
          {loading && <p className="text-sm text-ink/60">Loading local index…</p>}
          {!loading && documents.length === 0 && <p className="text-sm text-ink/60">No documents are indexed.</p>}
          {documents.map((document) => <button className={`w-full rounded-lg border p-3 text-left text-sm ${selected?.document_id === document.document_id ? 'border-signal bg-signal/5' : 'border-ink/10 hover:bg-ink/5'}`} key={document.document_id} onClick={() => void selectDocument(document.document_id)} type="button"><span className="block truncate font-medium">{document.title ?? document.source_filename}</span><span className="mt-1 block text-xs text-ink/55">{document.page_count} pages · {document.chunk_count} chunks</span></button>)}
        </div>
      </aside>
      <div className="panel min-h-[32rem] p-5 sm:p-7">
        {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p>}
        {!selected ? <div className="text-sm text-ink/60">Select an indexed document to inspect its safe metadata and persisted chunks.</div> : <><div className="flex flex-wrap justify-between gap-4"><div><p className="eyebrow">Document detail</p><h2 className="text-xl font-semibold">{selected.title ?? selected.source_filename}</h2><p className="mt-1 text-sm text-ink/60">{selected.document_id} · {selected.indexing_status} · {selected.embedding_count} embeddings</p></div><button className="button border border-red-200 text-sm text-red-700 hover:bg-red-50" onClick={() => void deleteSelected()} type="button">Delete document</button></div><dl className="mt-6 grid gap-4 text-sm sm:grid-cols-3"><Fact label="Pages" value={selected.page_count} /><Fact label="Chunks" value={selected.chunk_count} /><Fact label="Rights" value={selected.rights_status} /><Fact label="Authors" value={selected.authors?.join(', ') ?? 'Not indexed'} /><Fact label="Venue" value={selected.publication_venue ?? 'Not indexed'} /><Fact label="DOI" value={selected.doi ?? 'Not indexed'} /></dl><div className="mt-7"><p className="eyebrow">Persisted chunks</p><div className="mt-3 space-y-3">{chunks.map((chunk) => <article className="rounded-lg border border-ink/10 p-3" key={chunk.chunk_id}><button className="text-xs font-semibold text-signal hover:underline" onClick={() => onOpenSource(selected.document_id, chunk.pdf_page_number)} type="button">Page {chunk.pdf_page_number} · {chunk.chunk_id}</button><p className="mt-1 line-clamp-4 whitespace-pre-wrap text-sm leading-6 text-ink/75">{chunk.chunk_text}</p></article>)}</div></div></>}
      </div>
    </section>
  )
}

function Fact({ label, value }: { label: string; value: string | number }) { return <div><dt className="text-xs uppercase tracking-wide text-ink/50">{label}</dt><dd className="mt-1 break-words text-ink/80">{value}</dd></div> }

function SourcesView({ target, onOpenSource }: { target: SourceTarget | null; onOpenSource: (documentId: string, page: number) => void }) {
  const [documentId, setDocumentId] = useState(target?.documentId ?? '')
  const [page, setPage] = useState(String(target?.page ?? ''))
  const [context, setContext] = useState<PageContext | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (target) { setDocumentId(target.documentId); setPage(String(target.page)) }
  }, [target])

  async function inspect(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const pageNumber = Number(page)
    if (!documentId.trim() || !Number.isInteger(pageNumber) || pageNumber < 1) { setError('Enter a document ID and a positive physical PDF page number.'); return }
    setLoading(true); setError(null)
    try { setContext(await api.getPageContext(documentId.trim(), pageNumber)) } catch (requestError) { setContext(null); setError(errorMessage(requestError)) } finally { setLoading(false) }
  }

  return <section className="grid gap-5 lg:grid-cols-[21rem_minmax(0,1fr)]"><aside className="panel h-fit p-5"><p className="eyebrow">Evidence inspector</p><h2 className="mt-1 font-semibold">Indexed page context</h2><p className="mt-3 text-sm text-ink/65">Inspect persisted chunks only. This does not reconstruct the original PDF page.</p><form className="mt-5 space-y-3" onSubmit={inspect}><label className="block text-sm font-medium">Document ID<input className="control mt-1 w-full" onChange={(event) => setDocumentId(event.target.value)} value={documentId} /></label><label className="block text-sm font-medium">PDF page number<input className="control mt-1 w-full" inputMode="numeric" min="1" onChange={(event) => setPage(event.target.value)} type="number" value={page} /></label><button className="button-primary w-full" disabled={loading} type="submit">{loading ? 'Loading…' : 'Inspect context'}</button></form></aside><div className="panel min-h-[32rem] p-5 sm:p-7">{error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p>}{!context && !error && <p className="text-sm text-ink/60">Choose a citation from chat or enter a document ID and page.</p>}{context && <><p className="eyebrow">{context.document_id} · physical page {context.pdf_page_number}</p><h2 className="mt-1 text-xl font-semibold">Available indexed text</h2><p className="mt-3 rounded-lg bg-amber/10 p-3 text-sm text-ink/75">{context.context_note}</p>{!context.indexed_text_available ? <p className="mt-5 text-sm text-ink/60">No indexed text is available for this physical page.</p> : <div className="mt-5 space-y-4">{context.chunks.map((chunk) => <article className="rounded-lg border border-ink/10 p-4" key={chunk.chunk_id}><button className="text-xs font-semibold text-signal hover:underline" onClick={() => onOpenSource(chunk.document_id, chunk.pdf_page_number)} type="button">{chunk.source_filename} · {chunk.chunk_id}</button><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-ink/80">{chunk.chunk_text}</p></article>)}</div>}</>}</div></section>
}
