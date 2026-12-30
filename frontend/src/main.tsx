import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { previewRoute } from './advisor-preview-route'
import { mcpOnboardingEnabled, isMcpOnboardingPath } from './mcp-onboarding/preview'
import './styles.css'

const root = createRoot(document.getElementById('root')!)
const route = previewRoute(window.location.pathname)

if (mcpOnboardingEnabled(import.meta.env.MODE, import.meta.env.VITE_MCP_ONBOARDING_PREVIEW) && isMcpOnboardingPath(window.location.pathname)) {
  const Onboarding = lazy(() => import('./mcp-onboarding/Onboarding'))
  root.render(
    <StrictMode>
      <Suspense fallback={<p role="status" className="p-6">Loading the setup guide…</p>}>
        <Onboarding />
      </Suspense>
    </StrictMode>,
  )
} else if (route !== null) {
  if (import.meta.env.MODE === 'cloudflare' && import.meta.env.VITE_SYNTHETIC_ADVISOR_DEMO === 'true') {
    const Preview = route === 'workspace'
      ? lazy(() => import('./advisor-workspace/AdvisorWorkspaceShell'))
      : lazy(() => import('./advisor-demo/AdvisorDemo'))
    root.render(
      <StrictMode>
        <Suspense fallback={<p role="status" className="p-6">Loading the synthetic demo…</p>}>
          <Preview />
        </Suspense>
      </StrictMode>,
    )
  } else {
    root.render(
      <StrictMode>
        <main className="mx-auto max-w-xl px-5 py-12">
          <h1 className="text-2xl font-semibold">
            {route === 'workspace' ? 'Advisor workspace prototype is not enabled' : 'Advisor demo is not enabled'}
          </h1>
          <p className="mt-3 text-slate-700">This build does not include the synthetic demo.</p>
        </main>
      </StrictMode>,
    )
  }
} else {
  const App = lazy(() => import('./App'))
  root.render(
    <StrictMode>
      <Suspense fallback={null}>
        <App />
      </Suspense>
    </StrictMode>,
  )
}
