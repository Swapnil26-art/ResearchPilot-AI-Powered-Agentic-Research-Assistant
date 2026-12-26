import { CircleAlert, X } from 'lucide-react'

import { ConfigBanner } from './components/ConfigBanner'
import { ExecutionPanel } from './components/ExecutionPanel'
import { Header } from './components/Header'
import { HistoryPanel } from './components/HistoryPanel'
import { ResultPanel } from './components/ResultPanel'
import { TaskComposer } from './components/TaskComposer'
import { useResearch } from './hooks/useResearch'
import { isRunActive } from './types'

export default function App() {
  const {
    health,
    healthError,
    history,
    historyError,
    historyLoading,
    active,
    submitting,
    openingId,
    deletingId,
    actionError,
    pollError,
    refreshHealth,
    refreshHistory,
    startResearch,
    openResearch,
    deleteResearch,
    dismissActionError,
  } = useResearch()

  const handleSubmit = async (task: string): Promise<boolean> => {
    const started = await startResearch(task)
    if (started) {
      document.getElementById('workspace')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
    return started
  }

  const maxIterations = health?.max_agent_iterations ?? null
  const versionLabel = health ? `API v${health.version}` : null
  // Keep the composer locked for the whole run, not only while the POST is in flight,
  // so a second task cannot replace the run that is being streamed into the panels.
  const runInProgress = submitting || isRunActive(active?.status)

  return (
    <div id="top" className="page-backdrop min-h-screen">
      <Header health={health} healthError={healthError} />

      <main className="mx-auto w-full max-w-7xl space-y-5 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        <ConfigBanner health={health} healthError={healthError} onRetry={() => void refreshHealth()} />

        <TaskComposer onSubmit={handleSubmit} busy={runInProgress} />

        {actionError && (
          <div
            role="alert"
            className="flex items-start justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <div className="flex min-w-0 items-start gap-2.5">
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" aria-hidden="true" />
              <p className="leading-relaxed break-words">{actionError}</p>
            </div>
            <button
              type="button"
              onClick={dismissActionError}
              aria-label="Dismiss error"
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-rose-500 transition hover:bg-rose-100 hover:text-rose-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        <section
          id="workspace"
          aria-label="Research workspace"
          className="grid scroll-mt-24 grid-cols-1 gap-5 xl:grid-cols-12 xl:gap-6"
        >
          {/* On mobile the report comes first; on desktop the execution trace sits on the left. */}
          <div className="order-2 flex flex-col gap-5 xl:order-1 xl:col-span-5 xl:gap-6">
            <ExecutionPanel
              research={active}
              submitting={submitting}
              pollError={pollError}
              maxIterations={maxIterations}
            />
            <HistoryPanel
              items={history}
              loading={historyLoading}
              error={historyError}
              activeId={active?.id ?? null}
              openingId={openingId}
              deletingId={deletingId}
              onOpen={(id) => void openResearch(id)}
              onDelete={(id) => void deleteResearch(id)}
              onRefresh={() => void refreshHistory()}
            />
          </div>
          <div className="order-1 xl:order-2 xl:col-span-7">
            <ResultPanel research={active} opening={openingId !== null} maxIterations={maxIterations} />
          </div>
        </section>

        <footer className="flex flex-col items-center justify-between gap-2 border-t border-stone-200/70 pt-6 pb-4 text-center text-xs text-stone-500 sm:flex-row sm:text-left">
          <p>
            <span className="font-medium text-stone-700">ResearchPilot</span> — agentic research with a visible
            execution trace. No hidden chain-of-thought is shown.
          </p>
          <p className="font-mono text-[11px] tracking-wide text-stone-500">
            LangGraph · Groq · Tavily{versionLabel ? ` · ${versionLabel}` : ''}
          </p>
        </footer>
      </main>
    </div>
  )
}
