import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const source = readFileSync(new URL('../src/worker.ts', import.meta.url), 'utf8')
const compiled = ts.transpile(source, { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 })
const workerModule = { exports: {} }
new Function('module', 'exports', compiled)(workerModule, workerModule.exports)
const worker = workerModule.exports.default

const testClientId = 'test-client-id'
const testClientSecret = 'test-only-service-secret'
const originalFetch = globalThis.fetch

test.afterEach(() => {
  globalThis.fetch = originalFetch
})

function createEnv(overrides = {}) {
  return {
    ASSETS: { fetch: async () => new Response('asset') },
    API_ORIGIN: 'https://ecargo-api-dev.kegong.dev',
    API_ACCESS_READY: 'false',
    API_RATE_LIMITER: { limit: async () => ({ success: true }) },
    ECARGO_API_ACCESS_CLIENT_ID: testClientId,
    ECARGO_API_ACCESS_CLIENT_SECRET: testClientSecret,
    ...overrides,
  }
}

function makeRequest(path, init = {}) {
  return new Request(`https://ecargoragdev.kegong.dev${path}`, init)
}

test('health probe reaches the FastAPI origin with Worker Secrets while readiness is false', async () => {
  let forwardedUrl
  let forwardedHeaders
  globalThis.fetch = async (input, init) => {
    forwardedUrl = new URL(input)
    forwardedHeaders = new Headers(init.headers)
    return new Response(JSON.stringify({ status: 'healthy', internal: 'must not be forwarded' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  }

  const response = await worker.fetch(makeRequest('/api/health', {
    headers: {
      Cookie: 'browser-session=not-forwarded',
      Authorization: 'Bearer not-forwarded',
      'CF-Access-Client-Secret': 'attacker-supplied-value',
      'X-Request-ID': 'attacker-id',
    },
  }), createEnv())

  assert.equal(response.status, 200)
  assert.equal(forwardedUrl.origin, 'https://ecargo-api-dev.kegong.dev')
  assert.equal(forwardedUrl.pathname, '/health')
  assert.match(forwardedUrl.searchParams.get('_ecargo_probe'), /^[0-9a-f-]{36}$/i)
  assert.equal(forwardedHeaders.get('CF-Access-Client-Id'), testClientId)
  assert.equal(forwardedHeaders.get('CF-Access-Client-Secret'), testClientSecret)
  assert.equal(forwardedHeaders.get('Cookie'), null)
  assert.equal(forwardedHeaders.get('Authorization'), null)
  assert.equal(forwardedHeaders.get('X-Request-ID'), forwardedUrl.searchParams.get('_ecargo_probe'))
  assert.equal(forwardedHeaders.get('CF-Access-Jwt-Assertion'), null)

  const body = await response.json()
  assert.deepEqual(Object.keys(body).sort(), ['request_id', 'status'])
  assert.equal(body.status, 'healthy')
  assert.equal(body.request_id, forwardedUrl.searchParams.get('_ecargo_probe'))
  assert.equal(response.headers.get('X-Request-ID'), body.request_id)
  assert.equal(JSON.stringify(body).includes(testClientSecret), false)
})

test('health probe fails closed when either Worker Secret is missing', async () => {
  let fetchCalled = false
  globalThis.fetch = async () => { fetchCalled = true; return new Response('{}') }
  const response = await worker.fetch(makeRequest('/api/health'), createEnv({ ECARGO_API_ACCESS_CLIENT_SECRET: undefined }))
  assert.equal(response.status, 503)
  assert.equal(fetchCalled, false)
})

test('health probe fails closed when backend Service Auth rejects the Worker Secrets', async () => {
  globalThis.fetch = async () => new Response('do not expose upstream body', { status: 401 })
  const response = await worker.fetch(makeRequest('/api/health'), createEnv())
  const body = await response.text()
  assert.equal(response.status, 502)
  assert.match(body, /health check failed/i)
  assert.equal(body.includes(testClientId), false)
  assert.equal(body.includes(testClientSecret), false)
  assert.equal(body.includes('do not expose upstream body'), false)
})

test('every non-health API route stays disabled while API_ACCESS_READY is false', async () => {
  let fetchCalled = false
  globalThis.fetch = async () => { fetchCalled = true; return new Response('{}') }
  const response = await worker.fetch(makeRequest('/api/v1/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question: 'test' }),
  }), createEnv())
  assert.equal(response.status, 503)
  assert.equal(fetchCalled, false)
})

test('RAG routes proxy only after API readiness is true', async () => {
  let forwardedUrl
  let forwardedHeaders
  globalThis.fetch = async (input, init) => {
    forwardedUrl = new URL(input)
    forwardedHeaders = new Headers(init.headers)
    return new Response(JSON.stringify({ status: 'answered' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  }

  const response = await worker.fetch(makeRequest('/api/v1/ask?top_k=5', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Cookie: 'browser-session=not-forwarded',
      Authorization: 'Bearer not-forwarded',
    },
    body: JSON.stringify({ question: 'What is the E-CARGO model?' }),
  }), createEnv({ API_ACCESS_READY: 'true' }))

  assert.equal(response.status, 200)
  assert.equal(forwardedUrl.pathname, '/api/v1/ask')
  assert.equal(forwardedUrl.search, '?top_k=5')
  assert.equal(forwardedHeaders.get('CF-Access-Client-Id'), testClientId)
  assert.equal(forwardedHeaders.get('CF-Access-Client-Secret'), testClientSecret)
  assert.equal(forwardedHeaders.get('Cookie'), null)
  assert.equal(forwardedHeaders.get('Authorization'), null)
})

test('unknown API routes are not forwarded', async () => {
  let fetchCalled = false
  globalThis.fetch = async () => { fetchCalled = true; return new Response('{}') }
  const response = await worker.fetch(makeRequest('/api/admin'), createEnv({ API_ACCESS_READY: 'true' }))
  assert.equal(response.status, 404)
  assert.equal(fetchCalled, false)
})
