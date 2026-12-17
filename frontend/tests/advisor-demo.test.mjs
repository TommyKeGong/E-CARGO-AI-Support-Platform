import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const source = (name) => readFileSync(new URL(`../src/advisor-demo/${name}`, import.meta.url), 'utf8')
const module = { exports: {} }
const compiled = ts.transpile(source('fixtures.ts'), {
  module: ts.ModuleKind.CommonJS,
  target: ts.ScriptTarget.ES2022,
})
new Function('module', 'exports', compiled)(module, module.exports)
const { demoCases } = module.exports

test('the demo contains exactly the three distinct handwritten examples', () => {
  assert.deepEqual(demoCases.map(({ id }) => id), [
    'hard-minimum', 'staffing-preference', 'reply-pending',
  ])
})

test('only the explicit minimum is admitted, and only as a fixture', () => {
  const admitted = demoCases.filter(({ disposition }) => disposition === 'Fixture admission only')
  assert.equal(admitted.length, 1)
  assert.equal(admitted[0].evidence, 'QA must have at least 2 people.')
  assert.match(admitted[0].explanation, /does not establish an exact count, feasibility, or readiness/)
})

test('the located preference and unconfirmed reply keep their separate non-final statuses', () => {
  assert.equal(demoCases[1].disposition, 'Not a hard constraint')
  assert.match(demoCases[1].evidence, /^Prefer/)
  assert.equal(demoCases[2].disposition, 'Awaiting typed confirmation')
  assert.match(demoCases[2].explanation, /remains open/)
})

test('demo source uses only React, local fixtures, and read-only controls', () => {
  const ast = ts.createSourceFile(
    'AdvisorDemo.tsx', source('AdvisorDemo.tsx'), ts.ScriptTarget.ES2022, true, ts.ScriptKind.TSX,
  )
  const imports = ast.statements.filter(ts.isImportDeclaration).map((node) => node.moduleSpecifier.text)
  assert.deepEqual(imports, ['react', './fixtures'])
  const forbidden = new Set([
    'fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'sendBeacon',
    'localStorage', 'sessionStorage', 'indexedDB', 'cookie',
  ])
  const forbiddenTags = new Set(['form', 'input', 'textarea', 'iframe', 'script', 'object', 'img'])

  function visit(node) {
    if (ts.isIdentifier(node)) assert.ok(!forbidden.has(node.text), node.text)
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      assert.ok(!forbiddenTags.has(node.tagName.getText(ast)), node.tagName.getText(ast))
    }
    ts.forEachChild(node, visit)
  }

  visit(ast)
})
