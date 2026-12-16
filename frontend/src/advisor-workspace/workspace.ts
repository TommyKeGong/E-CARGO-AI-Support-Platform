type CaseId = 'open-qa' | 'conflicting-qa'
type Reply = 2 | 3 | null
type BlockReason = 'source-conflict' | 'missing-count'

export const cases = {
  'open-qa': {
    title: 'Open QA staffing',
    prompt: 'We need a QA staffing plan. QA is a role, but its headcount is not stated.',
    bounds: null,
  },
  'conflicting-qa': {
    title: 'Conflicting QA bounds',
    prompt: 'QA must have at least 3 people and at most 1 person.',
    bounds: { minimum: 3, maximum: 1 },
  },
} as const

export const replies = [
  { value: 2, label: 'Record 2 people' },
  { value: 3, label: 'Record 3 people' },
  { value: null, label: 'Record “still unknown”' },
] as const

export type Session =
  | { caseId: CaseId; phase: 'ASKING' }
  | { caseId: CaseId; phase: 'REPLY_RECORDED'; reply: Reply }
  | { caseId: CaseId; phase: 'APPLIED_PENDING' | 'CONFIRMED'; reply: Exclude<Reply, null> }
  | { caseId: CaseId; phase: 'BLOCKED'; reply: Reply; reason: BlockReason }

export type Action =
  | { type: 'SELECT'; caseId: CaseId }
  | { type: 'RECORD'; reply: Reply }
  | { type: 'APPLY' }
  | { type: 'CONFIRM' }

export function start(caseId: CaseId = 'open-qa'): Session {
  return { caseId, phase: 'ASKING' }
}

export function update(state: Session, action: Action): Session {
  if (action.type === 'SELECT') return start(action.caseId)
  if (action.type === 'RECORD' && state.phase === 'ASKING') {
    return { caseId: state.caseId, phase: 'REPLY_RECORDED', reply: action.reply }
  }
  if (action.type === 'APPLY' && state.phase === 'REPLY_RECORDED') {
    const bounds = cases[state.caseId].bounds
    if (bounds && bounds.minimum > bounds.maximum) {
      return { ...state, phase: 'BLOCKED', reason: 'source-conflict' }
    }
    if (state.reply === null) return { ...state, phase: 'BLOCKED', reason: 'missing-count' }
    return { ...state, phase: 'APPLIED_PENDING', reply: state.reply }
  }
  if (action.type === 'CONFIRM' && state.phase === 'APPLIED_PENDING') {
    return { ...state, phase: 'CONFIRMED' }
  }
  return state
}

export function replyText(reply: Reply): string {
  return reply === null ? 'Still unknown' : `${reply} people`
}

export const phaseLabels: Record<Session['phase'], string> = {
  ASKING: 'Awaiting a reply',
  REPLY_RECORDED: 'Reply recorded',
  APPLIED_PENDING: 'Applied, awaiting confirmation',
  CONFIRMED: 'Staffing field confirmed in this example',
  BLOCKED: 'Blocked',
}

export const blockMessages: Record<BlockReason, string> = {
  'source-conflict': 'The source bounds contradict each other. No staffing value was applied or confirmed.',
  'missing-count': 'The staffing count is still unknown. No value was applied or confirmed.',
}

export function draftView(state: Session) {
  const bounds = cases[state.caseId].bounds
  const candidates = bounds ? [
    `Source lower bound: ${bounds.minimum} people`,
    `Source upper bound: ${bounds.maximum} person`,
  ] : []
  if (state.phase === 'REPLY_RECORDED') candidates.push(`Recorded reply: ${replyText(state.reply)} (not applied)`)
  if (state.phase === 'APPLIED_PENDING') candidates.push(`Exact QA staffing: ${replyText(state.reply)} (unconfirmed)`)
  if (state.phase === 'BLOCKED') candidates.push(`Recorded reply: ${replyText(state.reply)} (not applied)`)

  const confirmed = ['Role: QA (fixed fixture premise)']
  const unknown = ['Available people', 'Qualification scores']
  if (state.phase === 'CONFIRMED') confirmed.push(`Exact QA staffing: ${replyText(state.reply)}`)
  else if (state.phase !== 'APPLIED_PENDING') unknown.unshift('Exact QA staffing')

  return { confirmed, candidates, unknown, modelReady: false as const }
}
