type Case = {
  id: string
  title: string
  evidence: string
  disposition: 'Fixture admission only' | 'Not a hard constraint' | 'Awaiting typed confirmation'
  explanation: string
}

export const demoCases = [
  {
    id: 'hard-minimum',
    title: 'Explicit minimum',
    evidence: 'QA must have at least 2 people.',
    disposition: 'Fixture admission only',
    explanation: 'The handwritten example specifies a hard lower bound. It does not establish an exact count, feasibility, or readiness to solve.',
  },
  {
    id: 'staffing-preference',
    title: 'Staffing preference',
    evidence: 'Prefer at least 2 people for QA.',
    disposition: 'Not a hard constraint',
    explanation: 'The wording is a preference. The quote can be located, but it must not activate a mandatory staffing rule.',
  },
  {
    id: 'reply-pending',
    title: 'Reply received',
    evidence: 'Question: How many people must fill QA?\nRecorded reply: 2',
    disposition: 'Awaiting typed confirmation',
    explanation: 'A recorded reply is not confirmation. The item remains open and no trusted confirmation has been recorded.',
  },
] as const satisfies readonly [Case, ...Case[]]
