import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

function load(name) {
  const source = readFileSync(new URL(`../src/advisor-workspace/${name}.ts`, import.meta.url), 'utf8')
  const module = { exports: {} }
  const compiled = ts.transpile(source, { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 })
  new Function('module', 'exports', compiled)(module, module.exports)
  return module.exports
}

const { intakeStart, intakeUpdate, fieldOrder } = load('intake-state')
const { projectSyntheticDraft, toSyntheticIntakeEnvelope } = load('intake-envelope')
const fixtures = JSON.parse(readFileSync(new URL('./fixtures/guided-intake-bridge-v1.json', import.meta.url), 'utf8'))

for (const fixture of fixtures) {
  test(`the real guided reducer emits bridge wire fixture: ${fixture.id}`, () => {
    let state = intakeStart()
    for (const field of fieldOrder) {
      if (Object.hasOwn(fixture.answers, field)) {
        state = intakeUpdate(state, { type: 'RECORD', field, value: fixture.answers[field] })
        state = intakeUpdate(state, { type: 'APPLY' })
      }
    }
    if (fixture.confirm) state = intakeUpdate(state, { type: 'CONFIRM' })
    assert.deepEqual(toSyntheticIntakeEnvelope(state), fixture.envelope)
  })
}

test('a recorded reply is not transmitted before it is applied', () => {
  const initial = intakeStart()
  const recorded = intakeUpdate(initial, { type: 'RECORD', field: 'goal', value: 'coverage' })
  assert.deepEqual(toSyntheticIntakeEnvelope(recorded), toSyntheticIntakeEnvelope(initial))
})

test('a revised confirmed draft exports a new draft version without the previous confirmation', () => {
  const fixture = fixtures[0]
  let state = intakeStart()
  for (const field of fieldOrder) {
    state = intakeUpdate(state, { type: 'RECORD', field, value: fixture.answers[field] })
    state = intakeUpdate(state, { type: 'APPLY' })
  }
  state = intakeUpdate(state, { type: 'CONFIRM' })
  const previous = toSyntheticIntakeEnvelope(state)
  const revised = toSyntheticIntakeEnvelope(intakeUpdate(state, { type: 'REVISE_BOUND', field: 'minimum' }))
  assert.equal(previous.local_review, 'LOCAL_SYNTHETIC_CONFIRMED')
  assert.equal(revised.local_review, 'DRAFT')
  assert.equal(revised.draft_revision, previous.draft_revision + 1)
  assert.equal(revised.choices.minimum, null)
  assert.equal(revised.applied.includes('minimum'), false)
})

test('the preview distinguishes not applied, explicit unknown and known zero with source references', () => {
  const preview = (id) => {
    const item = fixtures.find((fixture) => fixture.id === id)
    return projectSyntheticDraft(item.envelope, item.confirm ? null : 'INCOMPLETE')
  }
  const row = (entry, field) => entry.rows.find((item) => item.field === field)
  const zero = preview('known-zero-soft')
  assert.deepEqual([zero.draftRevision, zero.specificationVersion, zero.confirmed], [5, 6, true])
  assert.deepEqual(row(zero, 'minimum'), {
    field: 'minimum', value: 0, sourceRef: 'synthetic-preset:minimum', step: 3, status: 'CONFIRMED_SYNTHETIC',
  })
  const unknown = row(preview('known-minimum-unknown-maximum'), 'maximum')
  assert.deepEqual([unknown.status, unknown.value, unknown.sourceRef], ['UNKNOWN', null, 'synthetic-preset:maximum'])
  const unapplied = row(preview('unapplied-bounds'), 'maximum')
  assert.deepEqual([unapplied.status, unapplied.value, unapplied.sourceRef], ['NOT_APPLIED', null, null])
})

test('a reported local confirmation cannot mask the conflict in the preview', () => {
  const fixture = fixtures.find((entry) => entry.id === 'conflicting-bounds')
  const envelope = { ...fixture.envelope, local_review: 'LOCAL_SYNTHETIC_CONFIRMED' }
  const preview = projectSyntheticDraft(envelope, 'MINIMUM_EXCEEDS_MAXIMUM')
  assert.equal(preview.confirmed, false)
  assert.equal(preview.hasConflict, true)
  for (const field of ['minimum', 'maximum']) {
    assert.equal(preview.rows.find((entry) => entry.field === field).status, 'CONFLICT')
  }
  assert.equal(preview.rows.find((entry) => entry.field === 'role').status, 'PENDING')
})
