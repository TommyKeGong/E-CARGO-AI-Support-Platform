import { useState } from 'react'
import { demoCases } from './fixtures'

type DemoCase = typeof demoCases[number]

export default function AdvisorDemo() {
  const [selected, setSelected] = useState<DemoCase>(demoCases[0])

  return (
    <main className="min-h-full bg-slate-50 px-4 py-8 text-slate-950 sm:px-8 sm:py-14">
      <div className="mx-auto max-w-5xl">
        <header className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-800">
            E-CARGO / Synthetic demo
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-5xl">
            Solution Advisor
          </h1>
          <p className="mt-3 text-base leading-relaxed text-slate-700">
            See how three handwritten staffing examples differ. The examples are fixed:
            no model is called, no problem is solved, and no information is submitted.
          </p>
        </header>

        <div className="mt-8 grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <section aria-labelledby="demo-case-list">
            <h2 id="demo-case-list" className="mb-3 text-sm font-semibold text-slate-700">
              Choose an example
            </h2>
            <ul className="space-y-2">
              {demoCases.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    aria-pressed={selected.id === item.id}
                    aria-controls="demo-case-detail"
                    className={`w-full rounded-xl border px-4 py-3 text-left text-sm font-medium
                      focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2
                      focus-visible:outline-indigo-700 ${selected.id === item.id
                        ? 'border-indigo-400 bg-indigo-50 text-indigo-950'
                        : 'border-slate-300 bg-white text-slate-800 hover:border-slate-500'}`}
                    onClick={() => setSelected(item)}
                  >
                    {item.title}
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <section
            id="demo-case-detail"
            aria-labelledby="demo-case-title"
            className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7"
          >
            <h2 id="demo-case-title" className="text-xl font-semibold">{selected.title}</h2>
            <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-600">
              Synthetic source text
            </p>
            <blockquote className="mt-2 whitespace-pre-line break-words border-l-4 border-indigo-200 pl-4 leading-relaxed">
              {selected.evidence}
            </blockquote>
            <div aria-live="polite" aria-atomic="true" className="mt-6 border-t border-slate-200 pt-4">
              <p className="text-sm font-semibold text-indigo-900">Status: {selected.disposition}</p>
              <p className="mt-2 text-sm leading-relaxed text-slate-700">{selected.explanation}</p>
            </div>
          </section>
        </div>
      </div>
    </main>
  )
}
