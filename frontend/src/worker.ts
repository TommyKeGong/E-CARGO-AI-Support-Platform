interface RateLimiter {
  limit(options: { key: string }): Promise<{ success: boolean }>
}

interface Env {
  ASSETS: { fetch(request: Request): Promise<Response> }
  API_ORIGIN: string
  API_ACCESS_READY?: string
  API_RATE_LIMITER: RateLimiter
  ECARGO_API_ACCESS_CLIENT_ID?: string
  ECARGO_API_ACCESS_CLIENT_SECRET?: string
}

const BODY_LIMIT_BYTES = 27 * 1024 * 1024
const UPSTREAM_TIMEOUT_MS = 130_000

const PATH_METHODS: Array<{ path: RegExp; methods: string[] }> = [
  { path: /^\/api\/health$/, methods: ['GET'] },
  { path: /^\/api\/v1\/(?:ask|agent\/ask)$/, methods: ['POST'] },
  { path: /^\/api\/v1\/documents$/, methods: ['GET', 'POST'] },
  { path: /^\/api\/v1\/documents\/[^/]+$/, methods: ['GET', 'DELETE'] },
  { path: /^\/api\/v1\/documents\/[^/]+\/chunks$/, methods: ['GET'] },
  { path: /^\/api\/v1\/documents\/[^/]+\/pages\/\d+\/context$/, methods: ['GET'] },
  { path: /^\/api\/v1\/papers$/, methods: ['GET'] },
  { path: /^\/api\/v1\/papers\/(?:search|semantic-search)$/, methods: ['GET'] },
  { path: /^\/api\/v1\/papers\/[^/]+$/, methods: ['GET'] },
  { path: /^\/api\/v1\/papers\/[^/]+\/chunks$/, methods: ['GET'] },
]

function jsonError(status: number, detail: string, extraHeaders?: HeadersInit): Response {
  const headers = new Headers(extraHeaders)
  headers.set('Content-Type', 'application/json; charset=utf-8')
  headers.set('Cache-Control', 'no-store')
  return new Response(JSON.stringify({ detail }), { status, headers })
}

function jsonResponse(status: number, value: Record<string, string>, extraHeaders?: HeadersInit): Response {
  const headers = new Headers(extraHeaders)
  headers.set('Content-Type', 'application/json; charset=utf-8')
  headers.set('Cache-Control', 'no-store')
  return new Response(JSON.stringify(value), { status, headers })
}

function allowedMethods(path: string): string[] | undefined {
  return PATH_METHODS.find((route) => route.path.test(path))?.methods
}

function apiPath(path: string): string {
  return path === '/api/health' ? '/health' : path
}

async function readBoundedBody(request: Request): Promise<ArrayBuffer | null> {
  if (!request.body) return new ArrayBuffer(0)

  const reader = request.body.getReader()
  const chunks: Uint8Array[] = []
  let totalBytes = 0
  let result = await reader.read()
  while (!result.done) {
    totalBytes += result.value.byteLength
    if (totalBytes > BODY_LIMIT_BYTES) {
      await reader.cancel()
      return null
    }
    chunks.push(result.value)
    result = await reader.read()
  }

  const body = new Uint8Array(totalBytes)
  let offset = 0
  for (const chunk of chunks) {
    body.set(chunk, offset)
    offset += chunk.byteLength
  }
  return body.buffer
}

async function readBoundedResponseText(response: Response, maxBytes: number): Promise<string | null> {
  const declaredLength = Number(response.headers.get('content-length') ?? 0)
  if (declaredLength > maxBytes) return null
  if (!response.body) return ''

  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let totalBytes = 0
  try {
    let result = await reader.read()
    while (!result.done) {
      totalBytes += result.value.byteLength
      if (totalBytes > maxBytes) {
        await reader.cancel()
        return null
      }
      chunks.push(result.value)
      result = await reader.read()
    }
  } finally {
    reader.releaseLock()
  }

  const body = new Uint8Array(totalBytes)
  let offset = 0
  for (const chunk of chunks) {
    body.set(chunk, offset)
    offset += chunk.byteLength
  }
  return new TextDecoder().decode(body)
}

async function proxyApi(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url)
  const methods = allowedMethods(url.pathname)
  if (!methods) return jsonError(404, 'API route not available.')
  if (!methods.includes(request.method)) {
    return jsonError(405, 'Method not allowed.', { Allow: methods.join(', ') })
  }

  const healthProbe = url.pathname === '/api/health'
  if (env.API_ACCESS_READY !== 'true' && !healthProbe) {
    return jsonError(503, 'The E-CARGO RAG API is temporarily unavailable. Please try again later.')
  }

  if (env.API_ORIGIN !== 'https://ecargo-api-dev.kegong.dev') {
    return jsonError(503, 'The development API gateway is not configured.')
  }
  const origin = new URL(env.API_ORIGIN)
  if (!env.ECARGO_API_ACCESS_CLIENT_ID || !env.ECARGO_API_ACCESS_CLIENT_SECRET) {
    return jsonError(503, 'The development API gateway is not ready.')
  }

  if (request.method !== 'GET' && request.method !== 'HEAD') {
    const declaredLength = Number(request.headers.get('content-length') ?? 0)
    if (declaredLength > BODY_LIMIT_BYTES) return jsonError(413, 'Request body is too large.')
  }

  const rateKey = request.headers.get('cf-connecting-ip') ?? 'unknown-client'
  const { success } = await env.API_RATE_LIMITER.limit({ key: rateKey })
  if (!success) return jsonError(429, 'Too many requests. Please try again shortly.', { 'Retry-After': '60' })

  let body: ArrayBuffer | undefined
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    try {
      body = await readBoundedBody(request) ?? undefined
    } catch {
      return jsonError(400, 'Invalid request body.')
    }
    if (!body) return jsonError(413, 'Request body is too large.')
  }

  const requestId = healthProbe ? crypto.randomUUID() : undefined
  const target = new URL(apiPath(url.pathname), origin)
  if (healthProbe) {
    // A harmless query value appears in the local Uvicorn access log so the
    // Worker probe can be correlated with the request that reached FastAPI.
    target.searchParams.set('_ecargo_probe', requestId!)
  } else {
    target.search = url.search
  }
  const headers = new Headers()
  for (const name of ['accept', 'content-type']) {
    const value = request.headers.get(name)
    if (value) headers.set(name, value)
  }
  headers.set('CF-Access-Client-Id', env.ECARGO_API_ACCESS_CLIENT_ID)
  headers.set('CF-Access-Client-Secret', env.ECARGO_API_ACCESS_CLIENT_SECRET)
  if (requestId) headers.set('X-Request-ID', requestId)

  let upstream: Response
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      redirect: 'manual',
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    })
  } catch {
    return jsonError(502, 'The development API is unavailable.')
  }

  if (healthProbe) {
    if (upstream.status !== 200 || upstream.status >= 300 && upstream.status < 400) {
      return jsonError(502, 'The development API health check failed.', requestId ? { 'X-Request-ID': requestId } : undefined)
    }

    let healthBody: string | null
    try {
      healthBody = await readBoundedResponseText(upstream, 1024)
    } catch {
      healthBody = null
    }
    if (healthBody === null) {
      return jsonError(502, 'The development API health check failed.', requestId ? { 'X-Request-ID': requestId } : undefined)
    }

    try {
      const payload: unknown = JSON.parse(healthBody)
      if (typeof payload !== 'object' || payload === null || !('status' in payload) || payload.status !== 'healthy') {
        return jsonError(503, 'The development API is not healthy.', requestId ? { 'X-Request-ID': requestId } : undefined)
      }
    } catch {
      return jsonError(502, 'The development API health check failed.', requestId ? { 'X-Request-ID': requestId } : undefined)
    }

    return jsonResponse(200, { status: 'healthy', request_id: requestId! }, { 'X-Request-ID': requestId! })
  }

  if (upstream.status === 401 || upstream.status === 403 || upstream.status >= 500 || upstream.status >= 300 && upstream.status < 400) {
    return jsonError(502, 'The development API could not complete the request.')
  }

  const responseHeaders = new Headers()
  const contentType = upstream.headers.get('content-type')
  if (contentType) responseHeaders.set('Content-Type', contentType)
  const retryAfter = upstream.headers.get('retry-after')
  if (retryAfter) responseHeaders.set('Retry-After', retryAfter)
  responseHeaders.set('Cache-Control', 'no-store')

  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders })
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url)
    if (url.pathname.startsWith('/api/')) return proxyApi(request, env)
    return env.ASSETS.fetch(request)
  },
}
