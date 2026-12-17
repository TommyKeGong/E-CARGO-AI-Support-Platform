type Phase = 'COLLECT' | 'RECORDED' | 'REVIEW' | 'CONFIRMED'
type Field = 'goal' | 'role' | 'minimum' | 'maximum' | 'preference'
type Answer = string

const staffing = [0, 1, 2, 3].map((n) => ({ value: String(n), label: n === 1 ? '1 person' : `${n} people` }))
const unknown = { value: 'unknown', label: 'Still unknown' }

export const prompts: Record<Field, { title: string; ask: string; choices: { value: Answer; label: string }[] }> = {
  goal: {
    title: 'Objective',
    ask: 'What should this synthetic plan prioritize?',
    choices: [
      { value: 'coverage', label: 'Cover the selected role' },
      { value: 'qualification', label: 'Maximize qualification score' },
      unknown,
    ],
  },
  role: {
    title: 'Role',
    ask: 'Which synthetic role are we planning for?',
    choices: [{ value: 'qa', label: 'QA' }, { value: 'build', label: 'Build' }, unknown],
  },
  minimum: {
    title: 'Hard minimum',
    ask: 'What is the mandatory minimum headcount for that role?',
    choices: [...staffing, unknown],
  },
  maximum: {
    title: 'Hard maximum',
    ask: 'What is the mandatory maximum headcount for that role?',
    choices: [...staffing, unknown],
  },
  preference: {
    title: 'Preference',
    ask: 'Apart from the hard bounds, is two people a preference?',
    choices: [
      { value: 'prefer-two', label: 'Prefer 2 people' },
      { value: 'none', label: 'No preference' },
      unknown,
    ],
  },
}

export const fieldOrder: readonly Field[] = ['goal', 'role', 'minimum', 'maximum', 'preference']
type Answers = Partial<Record<Field, Answer>>
type Confirmation = { kind: 'SYNTHETIC_DRAFT_CONFIRMED'; revision: number }

export type Intake = {
  phase: Phase
  answers: Answers
  field: Field
  revision: number
  recorded?: Answer
  confirmation?: Confirmation
}

export type IntakeAction =
  | { type: 'RECORD'; field: Field; value: Answer }
  | { type: 'APPLY' }
  | { type: 'CONFIRM' }
  | { type: 'REVISE_BOUND'; field: 'minimum' | 'maximum' }
  | { type: 'RESET' }

export function intakeStart(): Intake {
  return { phase: 'COLLECT', answers: {}, field: 'goal', revision: 0 }
}

export function answerLabel(field: Field, value: Answer): string {
  return prompts[field].choices.find((option) => option.value === value)?.label ?? 'Not provided'
}

export function intakeDraft(state: Intake) {
  const value = (field: Field) => {
    const answer = state.answers[field]
    return prompts[field].choices.some((option) => option.value === answer && answer !== 'unknown')
      ? answer
      : undefined
  }
  const count = (field: 'minimum' | 'maximum') => {
    const answer = value(field)
    return answer === undefined ? null : Number(answer)
  }
  const minimum = count('minimum')
  const maximum = count('maximum')
  const unknown = fieldOrder.filter((field) => value(field) === undefined)
  const conflict = minimum !== null && maximum !== null && minimum > maximum
  const problem = conflict ? 'MINIMUM_EXCEEDS_MAXIMUM' : unknown.length ? 'INCOMPLETE' : null
  const reviewed = problem === null && state.phase === 'CONFIRMED'
    && state.confirmation?.kind === 'SYNTHETIC_DRAFT_CONFIRMED'
    && state.confirmation.revision === state.revision

  return {
    goal: value('goal') ?? null,
    role: value('role') ?? null,
    minimum,
    maximum,
    preference: value('preference') ?? null,
    unknown,
    problem,
    mayConfirm: state.phase === 'REVIEW' && problem === null,
    reviewed,
    mathematicalModelReady: false as const,
    solverReady: false as const,
  }
}

export function intakeUpdate(state: Intake, action: IntakeAction): Intake {
  if (action.type === 'RESET') return intakeStart()
  if (action.type === 'RECORD' && state.phase === 'COLLECT' && action.field === state.field
    && prompts[state.field].choices.some((option) => option.value === action.value)) {
    return { ...state, phase: 'RECORDED', recorded: action.value }
  }
  if (action.type === 'APPLY' && state.phase === 'RECORDED' && state.recorded !== undefined) {
    const answers = { ...state.answers, [state.field]: state.recorded }
    const next = fieldOrder.find((field) => answers[field] === undefined)
    return {
      phase: next === undefined ? 'REVIEW' : 'COLLECT',
      answers,
      field: next ?? state.field,
      revision: state.revision + 1,
    }
  }
  if (action.type === 'CONFIRM' && intakeDraft(state).mayConfirm) {
    return { ...state, phase: 'CONFIRMED', confirmation: { kind: 'SYNTHETIC_DRAFT_CONFIRMED', revision: state.revision } }
  }
  if (action.type === 'REVISE_BOUND' && (state.phase === 'REVIEW' || state.phase === 'CONFIRMED')) {
    const answers = { ...state.answers }
    delete answers[action.field]
    return { phase: 'COLLECT', answers, field: action.field, revision: state.revision + 1 }
  }
  return state
}
