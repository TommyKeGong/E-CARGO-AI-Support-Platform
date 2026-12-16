import { useEffect, useReducer, useRef } from 'react'
import { blockMessages, cases, draftView, phaseLabels, replies, replyText, start, update } from './workspace'

const buttonClass = 'min-h-11 rounded-lg border px-3 py-2 text-left text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700'
const advanceClass = `${buttonClass} border-indigo-800 bg-indigo-800 text-white hover:bg-indigo-950`

function FactGroup({ title, facts }: { title: string; facts: string[] }) {
  return (
    <section className="border-t border-slate-200 pt-3">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      {facts.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-relaxed text-slate-700">
          {facts.map((fact) => <li key={fact}>{fact}</li>)}
        </ul>
      ) : <p className="mt-2 text-sm text-slate-600">None</p>}
    </section>
  )
}

export default function WorkspacePrototype() {
  const [state, dispatch] = useReducer(update, undefined, () => start())
  const current = cases[state.caseId]
  const draft = draftView(state)
  const next = useRef<HTMLButtonElement>(null)
  const outcome = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    if (state.phase === 'REPLY_RECORDED' || state.phase === 'APPLIED_PENDING') next.current?.focus()
    if (state.phase === 'CONFIRMED' || state.phase === 'BLOCKED') outcome.current?.focus()
  }, [state.phase])

  return (
    <main className="min-h-full bg-slate-50 px-4 py-7 text-slate-950 sm:px-8 sm:py-12">
      <div className="mx-auto max-w-6xl">
        <header className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-800">
            E-CARGO / Synthetic workspace prototype
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-5xl">
            Solution Advisor workspace
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-700 sm:text-base">
            Try a scripted staffing conversation. The examples are fixed, nothing is saved,
            and confirmation is only for the example. No model is called and no problem is solved.
          </p>
        </header>

        <div aria-label="Choose a synthetic scenario" role="group" className="mt-5 flex flex-wrap gap-2">
          {Object.entries(cases).map(([id, item]) => (
            <button
              key={id}
              type="button"
              aria-pressed={state.caseId === id}
              className={`${buttonClass} ${state.caseId === id
                ? 'border-indigo-400 bg-indigo-50 text-indigo-950'
                : 'border-slate-300 bg-white text-slate-800 hover:border-slate-500'}`}
              onClick={() => dispatch({ type: 'SELECT', caseId: id as keyof typeof cases })}
            >
              {item.title}
            </button>
          ))}
          <button
            type="button"
            className={`${buttonClass} border-slate-300 bg-white text-slate-800 hover:border-slate-500`}
            onClick={() => dispatch({ type: 'SELECT', caseId: state.caseId })}
          >
            Restart example
          </button>
        </div>

        <div className="mt-5 grid gap-5 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <section aria-labelledby="workspace-chat" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
            <h2 id="workspace-chat" className="text-xl font-semibold">Guided chat</h2>
            <ol className="mt-4 space-y-3 text-sm leading-relaxed">
              <li className="rounded-xl bg-indigo-50 p-3">
                <p className="font-semibold text-indigo-950">User · preset</p>
                <p className="mt-1">{current.prompt}</p>
              </li>
              <li className="rounded-xl bg-slate-100 p-3">
                <p className="font-semibold">Advisor · scripted</p>
                <p className="mt-1">What exact headcount should QA have?</p>
              </li>
              {'reply' in state && (
                <li className="rounded-xl bg-indigo-50 p-3">
                  <p className="font-semibold text-indigo-950">User · reply recorded</p>
                  <p className="mt-1">{replyText(state.reply)}</p>
                </li>
              )}
              {state.phase !== 'ASKING' && (
                <li className="rounded-xl bg-slate-100 p-3">
                  <p className="font-semibold">Advisor · scripted</p>
                  {state.phase === 'REPLY_RECORDED' && <p className="mt-1">I recorded the reply. Nothing in the draft has been updated yet.</p>}
                  {state.phase === 'APPLIED_PENDING' && <p className="mt-1">I added the value to the draft. Check it, then confirm it explicitly.</p>}
                  {state.phase === 'CONFIRMED' && (
                    <p ref={outcome} tabIndex={-1} className="mt-1">
                      This one staffing field is confirmed in the example. The full model is not ready.
                    </p>
                  )}
                  {state.phase === 'BLOCKED' && (
                    <p ref={outcome} tabIndex={-1} className="mt-1 font-medium text-amber-950">{blockMessages[state.reason]}</p>
                  )}
                </li>
              )}
            </ol>

            <div className="mt-4 flex flex-wrap gap-2">
              {state.phase === 'ASKING' && replies.map((choice) => (
                <button
                  key={choice.label}
                  type="button"
                  className={`${buttonClass} border-slate-300 bg-white hover:border-indigo-400`}
                  onClick={() => dispatch({ type: 'RECORD', reply: choice.value })}
                >
                  {choice.label}
                </button>
              ))}
              {state.phase === 'REPLY_RECORDED' && (
                <button ref={next} type="button" className={advanceClass} onClick={() => dispatch({ type: 'APPLY' })}>
                  Apply reply to draft
                </button>
              )}
              {state.phase === 'APPLIED_PENDING' && (
                <button ref={next} type="button" className={advanceClass} onClick={() => dispatch({ type: 'CONFIRM' })}>
                  Confirm staffing field
                </button>
              )}
            </div>
          </section>

          <section aria-labelledby="workspace-model" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
            <h2 id="workspace-model" className="text-xl font-semibold">Model draft</h2>
            <p aria-live="polite" className="mt-3 rounded-lg bg-slate-100 p-3 text-sm font-semibold text-slate-800">
              Status: {phaseLabels[state.phase]}
            </p>
            <div className="mt-4 space-y-4">
              <FactGroup title="Confirmed in this example" facts={draft.confirmed} />
              <FactGroup title="Candidates and source bounds" facts={draft.candidates} />
              <FactGroup title="Unknown" facts={draft.unknown} />
            </div>
            <p className="mt-5 border-t border-slate-200 pt-3 text-sm font-medium text-slate-800">
              Model not ready to solve
            </p>
          </section>
        </div>
      </div>
    </main>
  )
}
