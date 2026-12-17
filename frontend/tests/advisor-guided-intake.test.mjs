import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')
const source = read('../src/advisor-workspace/intake-state.ts')
const module = { exports: {} }
new Function('module', 'exports', ts.transpile(source, {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
}))(module, module.exports)
const { fieldOrder, intakeStart, intakeUpdate, intakeDraft } = module.exports
const vectors = JSON.parse(read('./fixtures/advisor-guided-intake-parity.json'))
const apply = (s) => intakeUpdate(s, { type: 'APPLY' })
const confirm = (s) => intakeUpdate(s, { type: 'CONFIRM' })
const record = (s, field, value) => intakeUpdate(s, { type: 'RECORD', field, value })
const run = (vector) => fieldOrder.reduce((state, field) => apply(record(state, field, vector[field])), intakeStart())

for (const vector of vectors) {
  test(`bounded intake: ${vector.id}`, () => {
    const state = run(vector)
    const draft = intakeDraft(state)
    const { minimum, maximum, problem, mayConfirm } = draft
    const x = vector.expected
    assert.deepEqual({ minimum, maximum, problem, mayConfirm }, {
      minimum: x.minimum, maximum: x.maximum, problem: x.problem, mayConfirm: x.confirm,
    })
    assert.equal(draft.preference, vector.preference)
    assert.equal(draft.mathematicalModelReady, false)
    assert.equal(draft.solverReady, false)
    const result = confirm(state)
    assert.equal(intakeDraft(result).reviewed, x.confirm)
    if (x.confirm) {
      assert.deepEqual(result.confirmation, { kind: 'SYNTHETIC_DRAFT_CONFIRMED', revision: state.revision })
    } else {
      assert.equal(result, state)
      assert.equal(result.confirmation, undefined)
    }
  })
}

test('out-of-order, arbitrary values, and a mere reply cannot update or confirm the draft', () => {
  const start = intakeStart()
  assert.equal(record(start, 'role', 'qa'), start)
  assert.equal(record(start, 'goal', 'unapproved-value'), start)
  assert.equal(apply(start), start)
  assert.equal(confirm(start), start)
  const pending = record(start, 'goal', 'coverage')
  assert.equal(pending.phase, 'RECORDED')
  assert.deepEqual(pending.answers, {})
  assert.equal(confirm(pending), pending)
  assert.equal(apply(pending).answers.goal, 'coverage')
})

test('changing a reviewed staffing field invalidates confirmation and must pass validation again', () => {
  const reviewed = confirm(run(vectors[0]))
  const edited = intakeUpdate(reviewed, { type: 'REVISE_BOUND', field: 'minimum' })
  assert.equal(intakeDraft(edited).reviewed, false)
  assert.equal(edited.confirmation, undefined)
  assert.equal(intakeDraft(edited).minimum, null)
  const repaired = apply(record(edited, 'minimum', '1'))
  assert.equal(intakeDraft(repaired).minimum, 1)
  assert.equal(intakeDraft(repaired).reviewed, false)
  assert.ok(confirm(repaired).revision > reviewed.revision)
})

test('the guided UI uses only React, local intake, and its pure envelope preview', () => {
  const ast = ts.createSourceFile('GuidedIntake.tsx', read('../src/advisor-workspace/GuidedIntake.tsx'),
    ts.ScriptTarget.ES2022, true, ts.ScriptKind.TSX)
  const imports = ast.statements.filter(ts.isImportDeclaration).map(n => n.moduleSpecifier.text)
  assert.deepEqual(imports, ['react', './intake-envelope', './intake-state'])
  const unsafe = new Set(['fetch', 'XMLHttpRequest', 'WebSocket', 'sendBeacon', 'localStorage', 'sessionStorage', 'indexedDB'])
  function visit(node) {
    if (ts.isIdentifier(node)) assert.ok(!unsafe.has(node.text), node.text)
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      assert.ok(!['input', 'textarea', 'form', 'iframe'].includes(node.tagName.getText(ast)))
    }
    ts.forEachChild(node, visit)
  }
  visit(ast)
})
