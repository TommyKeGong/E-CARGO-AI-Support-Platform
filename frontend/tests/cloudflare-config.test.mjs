import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { parseJsonc, validateConfig } from '../../scripts/check_cloudflare_worker_config.mjs'

const configPath = fileURLToPath(new URL('../wrangler.dev.jsonc', import.meta.url))
const configText = readFileSync(configPath, 'utf8')

test('Wrangler development config keeps the private frontend and required secret names', () => {
  const config = parseJsonc(configText)
  assert.deepEqual(validateConfig(config), [])
})

test('preflight rejects plaintext Service Token variables without reading their values', () => {
  const config = parseJsonc(configText)
  config.vars.ECARGO_API_ACCESS_CLIENT_ID = 'test-only-placeholder'
  const problems = validateConfig(config)
  assert.ok(problems.some((problem) => problem.includes('ECARGO_API_ACCESS_CLIENT_ID')))
})

test('preflight also rejects plaintext secrets in a named Wrangler environment', () => {
  const config = parseJsonc(configText)
  config.env = { production: { vars: { ECARGO_API_ACCESS_CLIENT_SECRET: 'test-only-placeholder' } } }
  const problems = validateConfig(config)
  assert.ok(problems.some((problem) => problem.includes('ECARGO_API_ACCESS_CLIENT_SECRET')))
})

test('JSONC parser preserves URL strings and strips comments and trailing commas', () => {
  assert.deepEqual(parseJsonc('{"url":"https://example.test", // note\n "list":[1,],}'), {
    url: 'https://example.test',
    list: [1],
  })
})
