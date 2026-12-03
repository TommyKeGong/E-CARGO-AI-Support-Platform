import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8')
const avatar = readFileSync(new URL('../src/AssistantAvatar.tsx', import.meta.url), 'utf8')
const index = readFileSync(new URL('../index.html', import.meta.url), 'utf8')

test('browser identity consistently uses the E-CARGO Research Copilot name', () => {
  assert.match(app, /<strong>E-CARGO<\/strong><small>Research Copilot<\/small>/)
  assert.match(app, /welcome-eyebrow">E-CARGO Research Copilot/)
  assert.match(avatar, /E-CARGO Research Copilot/)
  assert.match(index, /<title>E-CARGO Research Copilot<\/title>/)
  assert.doesNotMatch(app + avatar + index, /Knowledge Agent/)
})

test('onboarding and composer copy explain the research scope and sources', () => {
  assert.match(app, /Explore E-CARGO and RBC research/)
  assert.match(app, /Role-Based Collaboration, then inspect retrieved evidence and source citations/)
  assert.match(app, /Citations are checked against indexed sources/)
})
