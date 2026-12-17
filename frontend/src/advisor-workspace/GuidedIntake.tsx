import { useEffect, useReducer, useRef } from 'react'
import { projectSyntheticDraft, toSyntheticIntakeEnvelope } from './intake-envelope'
import { answerLabel, fieldOrder, intakeDraft, intakeStart, intakeUpdate, prompts } from './intake-state'

const baseButton = 'min-h-11 rounded-lg border px-3 py-2 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700'
const choiceButton = `${baseButton} border-slate-300 bg-white text-slate-900 hover:border-indigo-500`
const nextButton = `${baseButton} border-indigo-800 bg-indigo-800 text-white hover:bg-indigo-950`

export default function GuidedIntake() {
  const [state, dispatch] = useReducer(intakeUpdate, undefined, intakeStart)
  const draft = intakeDraft(state)
  const preview = projectSyntheticDraft(toSyntheticIntakeEnvelope(state), draft.problem)
  const prompt = prompts[state.field]
  const action = useRef<HTMLButtonElement>(null)
  const result = useRef<HTMLParagraphElement>(null)
  const focusOnChange = useRef(false)

  useEffect(() => {
    if (!focusOnChange.current) return
    if (action.current) action.current.focus()
    else result.current?.focus()
  }, [state.phase, state.field])

  const stateLabel = state.phase === 'COLLECT' ? 'Waiting for a choice'
    : state.phase === 'RECORDED' ? 'Reply recorded, not applied'
    : state.phase === 'CONFIRMED' ? 'Synthetic draft confirmed'
    : draft.problem === null ? 'Review draft, not confirmed' : 'Draft blocked'
  const reviewable = state.phase === 'REVIEW' || state.phase === 'CONFIRMED'

  return (
    <main className="min-h-full bg-slate-50 px-4 py-7 text-slate-950 sm:px-8 sm:py-10">
      <div className="mx-auto max-w-6xl">
        <header className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-800">E-CARGO / Synthetic guided intake</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-5xl">Build a staffing draft</h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-700 sm:text-base">
            Use preset choices to build and review a synthetic draft. Choices stay on this page,
            are not saved, and never run a model or a solver.
          </p>
        </header>

        <div className="mt-6 grid gap-5 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <section aria-labelledby="intake-conversation" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
            <h2 id="intake-conversation" className="text-xl font-semibold">Guided conversation</h2>
            <ol className="mt-4 space-y-2 text-sm">
              {fieldOrder.filter((field) => state.answers[field] !== undefined).map((field) => (
                <li key={field} className="rounded-lg bg-indigo-50 p-3">
                  <span className="font-semibold">{prompts[field].title}</span>
                  {' · applied: '}{answerLabel(field, state.answers[field] ?? 'unknown')}
                </li>
              ))}
            </ol>

            {!reviewable && (
              <div className="mt-4 rounded-xl bg-slate-100 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                  Advisor · Step {fieldOrder.indexOf(state.field) + 1} of {fieldOrder.length}
                </p>
                <p className="mt-1 font-semibold">{prompt.ask}</p>
                {state.phase === 'RECORDED' && state.recorded !== undefined && (
                  <p className="mt-2 text-sm text-slate-800">
                    Your recorded reply: {answerLabel(state.field, state.recorded)}. The draft has not changed.
                  </p>
                )}
              </div>
            )}

            <p ref={result} tabIndex={-1} aria-live="polite" className="mt-4 text-sm font-semibold text-indigo-950">
              Status: {stateLabel}
            </p>
            {reviewable && draft.problem === 'MINIMUM_EXCEEDS_MAXIMUM' && (
              <p className="mt-2 text-sm font-medium text-amber-950">
                The hard minimum is greater than the hard maximum. Revise a bound before confirming.
              </p>
            )}
            {reviewable && draft.problem === 'INCOMPLETE' && (
              <p className="mt-2 text-sm text-slate-700">Some choices are unknown. Revise a staffing bound or restart to change another field.</p>
            )}
            {state.phase === 'CONFIRMED' && (
              <p className="mt-2 text-sm text-slate-700">This confirms only your synthetic selections, not a verified model or real review.</p>
            )}

            <div className="mt-4 flex flex-wrap gap-2">
              {state.phase === 'COLLECT' && prompt.choices.map((option, index) => (
                <button
                  ref={index === 0 ? action : undefined}
                  key={option.value}
                  type="button"
                  className={choiceButton}
                  onClick={() => { focusOnChange.current = true; dispatch({ type: 'RECORD', field: state.field, value: option.value }) }}
                >
                  {option.label}
                </button>
              ))}
              {state.phase === 'RECORDED' && (
                <button ref={action} className={nextButton} type="button" onClick={() => dispatch({ type: 'APPLY' })}>
                  Apply choice to draft
                </button>
              )}
              {draft.mayConfirm && (
                <button ref={action} className={nextButton} type="button" onClick={() => dispatch({ type: 'CONFIRM' })}>
                  Confirm synthetic draft
                </button>
              )}
              {reviewable && (['minimum', 'maximum'] as const).map((field) => (
                <button
                  key={field}
                  className={choiceButton}
                  type="button"
                  onClick={() => dispatch({ type: 'REVISE_BOUND', field })}
                >
                  Revise {field}
                </button>
              ))}
              <button
                className={choiceButton}
                type="button"
                onClick={() => { focusOnChange.current = true; dispatch({ type: 'RESET' }) }}
              >
                Restart intake
              </button>
            </div>
          </section>

          <section aria-labelledby="intake-draft" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
            <h2 id="intake-draft" className="text-xl font-semibold">Structured draft</h2>
            <p className="mt-2 text-xs font-medium text-slate-600">
              Draft revision {preview.draftRevision} · Preview specification version {preview.specificationVersion}
            </p>
            <p className="mt-1 text-sm text-slate-700">{preview.confirmed ? 'Confirmed for this example' : 'Candidate values only'}</p>
            <dl className="mt-4 space-y-3 text-sm">
              {preview.rows.map((row) => (
                <div key={row.field} className="border-t border-slate-200 pt-3">
                  <dt className="font-semibold">{prompts[row.field].title}</dt>
                  <dd className="mt-1 break-words text-slate-800">
                    {row.status === 'NOT_APPLIED' ? 'Not applied'
                      : answerLabel(row.field, row.value === null ? 'unknown' : String(row.value))}
                  </dd>
                  {row.sourceRef !== null && (
                    <>
                      <dd className={`mt-1 text-xs font-medium ${row.status === 'CONFLICT' ? 'text-amber-950' : 'text-slate-700'}`}>
                        {row.status === 'UNKNOWN' ? 'Explicitly unknown'
                          : row.status === 'CONFLICT' ? 'Conflicting hard bound'
                          : row.status === 'CONFIRMED_SYNTHETIC' ? 'Confirmed in this example'
                          : 'Applied, awaiting draft confirmation'}
                      </dd>
                      <dd className="mt-1 break-words text-xs text-slate-600">
                        Source: preset step {row.step} · <code>{row.sourceRef}</code>
                      </dd>
                    </>
                  )}
                </div>
              ))}
            </dl>
            <section aria-labelledby="intake-why-blocked" className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-3">
              <h3 id="intake-why-blocked" className="text-sm font-semibold">Why this cannot be solved yet</h3>
              {preview.hasConflict ? (
                <p className="mt-2 text-sm font-medium text-amber-950">Correct the conflicting minimum and maximum first.</p>
              ) : (
                <p className="mt-2 text-sm text-slate-700">
                  {preview.rows.some((row) => row.status === 'NOT_APPLIED' || row.status === 'UNKNOWN')
                    ? 'Some choices have not been applied or are still unknown.'
                    : preview.confirmed ? 'Only the preset choices were confirmed.'
                    : 'The applied choices still await explicit draft confirmation.'}
                </p>
              )}
              <p className="mt-2 text-sm text-slate-700">People, qualifications, trusted review and an approved solver are outside this preview.</p>
              <p className="mt-2 text-xs text-slate-600">This is a browser preview. Python validation did not run here.</p>
              <p className="mt-2 text-sm font-semibold">Model not ready to solve</p>
            </section>
          </section>
        </div>
      </div>
    </main>
  )
}
