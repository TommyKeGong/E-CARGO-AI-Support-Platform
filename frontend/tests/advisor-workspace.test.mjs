import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

function load(relative) {
  const source = readFileSync(new URL(`../src/${relative}`, import.meta.url), 'utf8')
  const module = { exports: {} }
  const compiled = ts.transpile(source, { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 })
  new Function('module', 'exports', compiled)(module, module.exports)
  return module.exports
}

const { start, update, draftView } = load('advisor-workspace/workspace.ts')
const { previewRoute } = load('advisor-preview-route.ts')
const record = (state, reply) => update(state, { type: 'RECORD', reply })
const apply = (state) => update(state, { type: 'APPLY' })
const confirm = (state) => update(state, { type: 'CONFIRM' })
const staffingFact = 'Exact QA staffing: 2 people'

test('only exact preview paths match, with optional trailing slash', () => {
  assert.equal(previewRoute('/advisor-demo'), 'demo')
  assert.equal(previewRoute('/advisor-demo/'), 'demo')
  assert.equal(previewRoute('/advisor-workspace'), 'workspace')
  assert.equal(previewRoute('/advisor-workspace/'), 'workspace')
  for (const path of ['/', '/advisor-workspace-extra', '/advisor-workspace/export', '/Advisor-workspace', '//advisor-demo']) {
    assert.equal(previewRoute(path), null)
  }
})

test('record, apply, and explicit confirmation are three distinct states', () => {
  const initial = start()
  const recorded = record(initial, 2)
  const pending = apply(recorded)
  const confirmed = confirm(pending)

  assert.deepEqual([initial.phase, recorded.phase, pending.phase, confirmed.phase],
    ['ASKING', 'REPLY_RECORDED', 'APPLIED_PENDING', 'CONFIRMED'])
  assert.equal(draftView(recorded).confirmed.includes(staffingFact), false)
  assert.match(draftView(recorded).candidates[0], /not applied/)
  assert.ok(draftView(recorded).unknown.includes('Exact QA staffing'))
  assert.equal(draftView(pending).confirmed.includes(staffingFact), false)
  assert.deepEqual(draftView(pending).candidates, [staffingFact + ' (unconfirmed)'])
  assert.ok(draftView(confirmed).confirmed.includes(staffingFact))
  assert.deepEqual(draftView(confirmed).unknown, ['Available people', 'Qualification scores'])
  assert.ok([initial, recorded, pending, confirmed].every(s => draftView(s).modelReady === false))
})

test('confirm cannot skip recording or application', () => {
  const initial = start()
  const recorded = record(initial, 2)
  assert.equal(confirm(initial), initial)
  assert.equal(apply(initial), initial)
  assert.equal(confirm(recorded), recorded)
})

test('source conflict retains both bounds and never exposes a confirmed value', () => {
  const blocked = apply(record(start('conflicting-qa'), 2))
  assert.deepEqual([blocked.phase, blocked.reason], ['BLOCKED', 'source-conflict'])
  assert.equal(confirm(blocked), blocked)
  const draft = draftView(blocked)
  assert.deepEqual(draft.candidates.slice(0, 2), ['Source lower bound: 3 people', 'Source upper bound: 1 person'])
  assert.equal(draft.confirmed.includes(staffingFact), false)
  assert.ok(draft.unknown.includes('Exact QA staffing'))
  assert.equal(draft.modelReady, false)
})

test('an unknown reply is not coerced to zero or made ready', () => {
  const blocked = apply(record(start(), null))
  assert.deepEqual([blocked.phase, blocked.reason, blocked.reply], ['BLOCKED', 'missing-count', null])
  assert.ok(draftView(blocked).unknown.includes('Exact QA staffing'))
  assert.equal(confirm(blocked), blocked)
  assert.equal(draftView(blocked).modelReady, false)
})

test('selecting or restarting a case clears the prior local confirmation', () => {
  const confirmed = confirm(apply(record(start(), 2)))
  const reset = update(confirmed, { type: 'SELECT', caseId: 'open-qa' })
  assert.deepEqual(reset, start())
  assert.equal(draftView(reset).confirmed.includes(staffingFact), false)
})

test('the workspace UI imports only React and its local prototype state', () => {
  const source = readFileSync(new URL('../src/advisor-workspace/WorkspacePrototype.tsx', import.meta.url), 'utf8')
  const ast = ts.createSourceFile('WorkspacePrototype.tsx', source, ts.ScriptTarget.ES2022, true, ts.ScriptKind.TSX)
  const imports = ast.statements.filter(ts.isImportDeclaration).map(n => n.moduleSpecifier.text)
  assert.deepEqual(imports, ['react', './workspace'])
  const names = new Set(['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'sendBeacon', 'localStorage', 'sessionStorage', 'indexedDB', 'cookie'])
  const tags = new Set(['input', 'form', 'textarea', 'iframe', 'script', 'object'])
  function visit(node) {
    if (ts.isIdentifier(node)) assert.ok(!names.has(node.text), node.text)
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      assert.ok(!tags.has(node.tagName.getText(ast)), node.tagName.getText(ast))
    }
    ts.forEachChild(node, visit)
  }
  visit(ast)
})
