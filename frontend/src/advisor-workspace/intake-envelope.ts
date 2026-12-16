import type { Intake } from './intake-state'

// A fixture-only contract used by the local preview and the offline bridge tests.
const fields = ['goal', 'role', 'minimum', 'maximum', 'preference'] as const
const counts = [0, 1, 2, 3] as const

function choice<T extends string>(value: string | undefined, allowed: readonly T[]): T | null {
  return allowed.find((candidate) => candidate === value) ?? null
}

function count(value: string | undefined): typeof counts[number] | null {
  return counts.find((candidate) => String(candidate) === value) ?? null
}

export function toSyntheticIntakeEnvelope(state: Intake) {
  const { answers, revision } = state
  const currentLocalConfirmation = state.phase === 'CONFIRMED'
    && state.confirmation?.kind === 'SYNTHETIC_DRAFT_CONFIRMED'
    && state.confirmation.revision === revision

  return {
    contract_version: 1 as const,
    source: 'SYNTHETIC_PRESET' as const,
    draft_revision: revision,
    local_review: currentLocalConfirmation ? 'LOCAL_SYNTHETIC_CONFIRMED' as const : 'DRAFT' as const,
    applied: fields.filter((field) => Object.hasOwn(answers, field)),
    choices: {
      goal: choice(answers.goal, ['coverage', 'qualification'] as const),
      role: choice(answers.role, ['qa', 'build'] as const),
      minimum: count(answers.minimum),
      maximum: count(answers.maximum),
      preference: choice(answers.preference, ['prefer-two', 'none'] as const),
    },
  }
}

type Envelope = ReturnType<typeof toSyntheticIntakeEnvelope>

export function projectSyntheticDraft(envelope: Envelope, problem: string | null) {
  // Matches the offline bridge's local version convention; it is not a backend receipt.
  const specificationVersion = envelope.draft_revision + 1
  const hasConflict = problem === 'MINIMUM_EXCEEDS_MAXIMUM'
  const confirmed = problem === null && envelope.local_review === 'LOCAL_SYNTHETIC_CONFIRMED'
  const rows = fields.map((field, index) => {
    const applied = envelope.applied.includes(field)
    const value = applied ? envelope.choices[field] : null
    const sourceRef = applied ? `synthetic-preset:${field}` : null
    const step = index + 1
    if (!applied) return { field, value, sourceRef, step, status: 'NOT_APPLIED' as const }
    if (value === null) return { field, value, sourceRef, step, status: 'UNKNOWN' as const }
    if (hasConflict && (field === 'minimum' || field === 'maximum')) {
      return { field, value, sourceRef, step, status: 'CONFLICT' as const }
    }
    return {
      field, value, sourceRef, step,
      status: confirmed ? 'CONFIRMED_SYNTHETIC' as const : 'PENDING' as const,
    }
  })
  return { draftRevision: envelope.draft_revision, specificationVersion, confirmed, hasConflict, rows }
}
