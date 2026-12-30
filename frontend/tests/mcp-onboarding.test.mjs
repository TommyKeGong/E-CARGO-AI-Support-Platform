import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const src = (name) => readFileSync(new URL('../src/' + name, import.meta.url), 'utf8')
const built = ts.transpileModule(src('mcp-onboarding/preview.ts'), {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const { mcpOnboardingEnabled, isMcpOnboardingPath } = await import('data:text/javascript;base64,' + Buffer.from(built).toString('base64'))

test('onboarding requires both dedicated mode and exact flag; never enabled in normal/dev/cloudflare build', () => {
  for (const mode of ['production', 'development', 'cloudflare', 'test', '', 'mcp-preview']) {
    for (const flag of [undefined, 'false', 'true', 'TRUE', '', '1']) {
      assert.equal(mcpOnboardingEnabled(mode, flag), mode === 'mcp-preview' && flag === 'true')
    }
  }
})

test('dedicated pathname cannot capture the Advisor, default chat, or unrelated paths', () => {
  for (const path of ['/connect-your-ai', '/connect-your-ai/']) assert.equal(isMcpOnboardingPath(path), true)
  for (const path of ['/', '/advisor-demo', '/advisor-workspace', '/connect-your-ai/x', '/api/health', '/CONNECT-YOUR-AI']) {
    assert.equal(isMcpOnboardingPath(path), false)
  }
})

test('route and sidebar use the same gate and link does not replace the current chat tab', () => {
  const main = src('main.tsx')
  const app = src('App.tsx')
  const gate = 'mcpOnboardingEnabled(import.meta.env.MODE, import.meta.env.VITE_MCP_ONBOARDING_PREVIEW)'
  assert.ok(main.includes(gate + ' && isMcpOnboardingPath(window.location.pathname)'))
  assert.ok(app.includes(gate + ' && ('))
  assert.match(app, /href="\/connect-your-ai" target="_blank" rel="noopener noreferrer"/)
  assert.match(main, /import\.meta\.env\.MODE === 'cloudflare' && import\.meta\.env\.VITE_SYNTHETIC_ADVISOR_DEMO === 'true'/)
})

test('static preview has genuine status language and no form, server target, API call, or raw download', () => {
  const component = src('mcp-onboarding/Onboarding.tsx')
  assert.match(component, /Fictional test verified/)
  assert.match(component, /Not available yet/)
  assert.match(component, /No E-CARGO model API key/)
  assert.match(component, /No public MCP connection or hosted AI login is verified/)
  assert.match(component, /reviewed-fictional-host\.md#portable-reviewed-owner-bundle/)
  assert.doesNotMatch(component, /<form|<input|<textarea|\bfetch\(|\bapi\.|\.zip|mcp\.kegong\.dev|<a[^>]+download\b/)
})
