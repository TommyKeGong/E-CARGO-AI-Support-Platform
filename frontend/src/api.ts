import type {
  AgentAskResponse,
  AskResponse,
  ConversationMessage,
  DocumentChunkPage,
  DocumentDetail,
  DocumentListResponse,
  ErrorCategory,
  PageContext,
} from './types'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
const RESEARCH_REQUEST_TIMEOUT_MS = 100_000

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly errorCategory?: ErrorCategory,
    readonly requestId?: string,
  ) {
    super(message)
  }
}

const errorCategories = new Set<ErrorCategory>([
  'RETRIEVAL_ERROR',
  'TOOL_ARGUMENT_ERROR',
  'DOCUMENT_RESOLUTION_ERROR',
  'PROVIDER_UNAVAILABLE',
  'PROVIDER_AUTHENTICATION_ERROR',
  'PROVIDER_RATE_LIMITED',
  'PROVIDER_TIMEOUT',
  'CONTEXT_LIMIT_EXCEEDED',
  'UNSUPPORTED_CAPABILITY',
  'INVALID_PROVIDER_REQUEST',
  'SAFETY_REFUSAL',
  'EXTERNAL_DATA_BLOCKED',
  'UNKNOWN_PROVIDER_ERROR',
  'AGENT_DEADLINE_EXCEEDED',
  'AGENT_LIMIT_EXCEEDED',
  'OUTPUT_TRUNCATED',
  'PROVIDER_OUTPUT_ERROR',
  'CITATION_VALIDATION_ERROR',
  'INSUFFICIENT_EVIDENCE',
  'DATABASE_UNAVAILABLE',
  'INTERNAL_ERROR',
])

async function request<T>(path: string, init?: RequestInit, timeoutMs?: number): Promise<T> {
  const controller = timeoutMs === undefined ? undefined : new AbortController()
  const timeoutId = controller && timeoutMs !== undefined
    ? window.setTimeout(() => controller.abort(), timeoutMs)
    : undefined
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      ...(controller ? { signal: controller.signal } : {}),
    })
    if (!response.ok) {
      let message = `Request failed (${response.status})`
      try {
        const body: unknown = await response.json()
        if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') {
          message = body.detail
        }
      } catch {
        // The API may return an empty proxy or network error body.
      }
      const category = response.headers.get('X-Error-Category')
      throw new ApiError(
        message,
        response.status,
        category && errorCategories.has(category as ErrorCategory)
          ? (category as ErrorCategory)
          : undefined,
        response.headers.get('X-Request-ID') ?? undefined,
      )
    }
    return response.json() as Promise<T>
  } catch (error) {
    if (controller?.signal.aborted) {
      throw new ApiError(
        'The browser stopped waiting for this research request; server-side cancellation is unconfirmed.',
        408,
        'AGENT_DEADLINE_EXCEEDED',
      )
    }
    throw error
  } finally {
    if (timeoutId !== undefined) window.clearTimeout(timeoutId)
  }
}

export const api = {
  health(): Promise<{ status: string }> {
    return request('/api/health')
  },
  ask(
    question: string,
    mode: 'rag' | 'agent',
    history: ConversationMessage[] = [],
  ): Promise<AskResponse | AgentAskResponse> {
    return request<AskResponse | AgentAskResponse>(
      mode === 'agent' ? '/api/v1/agent/ask' : '/api/v1/ask',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(
          mode === 'agent'
            ? { question, max_tool_calls: 5, debug_trace: true, history }
            : { question, top_k: 5, debug_retrieval: false, history },
        ),
      },
      RESEARCH_REQUEST_TIMEOUT_MS,
    )
  },
  listDocuments(offset = 0, limit = 20): Promise<DocumentListResponse> {
    return request(`/api/v1/documents?offset=${offset}&limit=${limit}`)
  },
  getDocument(documentId: string): Promise<DocumentDetail> {
    return request(`/api/v1/documents/${encodeURIComponent(documentId)}`)
  },
  getChunks(documentId: string, offset = 0, limit = 20, page?: number): Promise<DocumentChunkPage> {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) })
    if (page !== undefined) params.set('pdf_page_number', String(page))
    return request(`/api/v1/documents/${encodeURIComponent(documentId)}/chunks?${params}`)
  },
  getPageContext(documentId: string, page: number): Promise<PageContext> {
    return request(`/api/v1/documents/${encodeURIComponent(documentId)}/pages/${page}/context`)
  },
  async uploadDocument(file: File): Promise<DocumentDetail> {
    const form = new FormData()
    form.append('file', file)
    return request('/api/v1/documents', { method: 'POST', body: form })
  },
  deleteDocument(documentId: string): Promise<{ document_id: string; status: 'deleted' }> {
    return request(`/api/v1/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' })
  },
}
