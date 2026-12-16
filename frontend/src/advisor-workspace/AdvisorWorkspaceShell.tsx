import { useState } from 'react'
import GuidedIntake from './GuidedIntake'
import WorkspacePrototype from './WorkspacePrototype'

function buttonStyle(selected: boolean) {
  return `min-h-11 rounded-lg border px-3 py-2 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700 ${selected
    ? 'border-indigo-500 bg-indigo-50 text-indigo-950'
    : 'border-slate-300 bg-white text-slate-800'}`
}

export default function AdvisorWorkspaceShell() {
  const [guided, setGuided] = useState(true)

  return (
    <div className="min-h-full bg-slate-50">
      <nav aria-label="Advisor workspace mode" className="mx-auto flex max-w-6xl flex-wrap gap-2 px-4 pt-4 sm:px-8">
        <button type="button" aria-pressed={guided} className={buttonStyle(guided)} onClick={() => setGuided(true)}>
          Guided intake
        </button>
        <button type="button" aria-pressed={!guided} className={buttonStyle(!guided)} onClick={() => setGuided(false)}>
          Fixed examples
        </button>
      </nav>
      {guided ? <GuidedIntake /> : <WorkspacePrototype />}
    </div>
  )
}
