import { RefreshCw, ServerOff, TriangleAlert } from 'lucide-react'

import type { HealthResponse } from '../types'

interface ConfigBannerProps {
  health: HealthResponse | null
  healthError: string | null
  onRetry: () => void
}

const CODE = 'rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[11px] font-medium text-amber-950'

/**
 * Clearly separates "API running" from "external services configured".
 * Secrets are never shown; only configuration status from /api/health.
 */
export function ConfigBanner({ health, healthError, onRetry }: ConfigBannerProps) {
  if (healthError && !health) {
    return (
      <div
        role="alert"
        className="flex flex-col gap-4 rounded-2xl border border-rose-200 bg-rose-50/90 p-4 text-sm text-rose-900 sm:flex-row sm:items-center sm:justify-between sm:p-5"
      >
        <div className="flex items-start gap-3">
          <ServerOff className="mt-0.5 h-5 w-5 shrink-0 text-rose-500" aria-hidden="true" />
          <div className="min-w-0">
            <p className="font-semibold">Backend API unreachable</p>
            <p className="mt-0.5 text-rose-800/90">{healthError}</p>
            <p className="mt-2 text-rose-800/90">
              Start it from the{' '}
              <code className="rounded bg-rose-100 px-1.5 py-0.5 font-mono text-xs">backend</code> folder:{' '}
              <code className="rounded bg-rose-100 px-1.5 py-0.5 font-mono text-xs">
                uvicorn app.main:app --reload --port 8000
              </code>
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-rose-300 bg-white px-3 py-2 text-xs font-semibold text-rose-800 transition hover:bg-rose-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400 sm:self-center"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry connection
        </button>
      </div>
    )
  }

  if (!health) {
    return null
  }

  const missingLlm = !health.llm.configured
  const missingSearch = !health.web_search.configured
  if (!missingLlm && !missingSearch) {
    return null
  }

  return (
    <div role="status" className="rounded-2xl border border-amber-200 bg-amber-50/90 p-4 text-sm text-amber-950 sm:p-5">
      <div className="flex items-start gap-3">
        <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-500" aria-hidden="true" />
        <div className="min-w-0">
          <p className="font-semibold">{missingLlm ? 'Agent setup required' : 'Limited mode: web search is disabled'}</p>
          <ul className="mt-1.5 space-y-1.5 text-amber-900">
            {missingLlm && (
              <li>
                <strong className="font-semibold">AI model not configured.</strong> Add <code className={CODE}>GROQ_API_KEY</code>{' '}
                to <code className={CODE}>backend/.env</code> and restart the API. Until then, research runs fail with a
                configuration error.
              </li>
            )}
            {missingSearch && (
              <li>
                <strong className="font-semibold">Web search unavailable.</strong> Add <code className={CODE}>TAVILY_API_KEY</code>{' '}
                to <code className={CODE}>backend/.env</code> and restart the API. Calculator and text analysis still
                work, but the agent cannot research external topics or cite sources.
              </li>
            )}
          </ul>
          <p className="mt-2 text-xs text-amber-800">
            The API is running and saved history is available. This status reflects configuration only — no key values
            are exposed.
          </p>
        </div>
      </div>
    </div>
  )
}
