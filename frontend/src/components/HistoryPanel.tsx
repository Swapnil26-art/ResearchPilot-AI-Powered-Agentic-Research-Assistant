import { History as HistoryIcon, LoaderCircle, RefreshCw, Trash2 } from 'lucide-react'

import { formatDateTime, formatRelativeTime, statusLabel } from '../lib/format'
import type { ResearchSummary, RunStatus } from '../types'

interface HistoryPanelProps {
  items: ResearchSummary[]
  loading: boolean
  error: string | null
  activeId: number | null
  openingId: number | null
  deletingId: number | null
  onOpen: (id: number) => void
  onDelete: (id: number) => void
  onRefresh: () => void
}

const DOT_STYLES: Record<RunStatus, string> = {
  pending: 'bg-stone-400',
  running: 'bg-indigo-500 animate-pulse-soft',
  completed: 'bg-emerald-500',
  failed: 'bg-rose-500',
}

const TEXT_STYLES: Record<RunStatus, string> = {
  pending: 'text-stone-500',
  running: 'text-indigo-600',
  completed: 'text-emerald-700',
  failed: 'text-rose-600',
}

export function HistoryPanel({
  items,
  loading,
  error,
  activeId,
  openingId,
  deletingId,
  onOpen,
  onDelete,
  onRefresh,
}: HistoryPanelProps) {
  return (
    <section aria-label="Recent research" className="surface overflow-hidden">
      <div className="flex items-center justify-between gap-3 border-b border-stone-100 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-stone-100 text-stone-600">
            <HistoryIcon className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-stone-900">Recent research</h2>
            <p className="text-[11px] text-stone-500">Saved tasks — open one to revisit its report</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {items.length > 0 && (
            <span className="rounded-full bg-stone-100 px-2 py-0.5 font-mono text-[11px] font-medium text-stone-600">
              {items.length}
            </span>
          )}
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Refresh research history"
            title="Refresh history"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-stone-500 transition hover:bg-stone-100 hover:text-stone-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="dark-scroll max-h-[380px] overflow-y-auto p-2">
        {loading && items.length === 0 && (
          <div className="space-y-2 p-1" aria-hidden="true">
            {[0, 1, 2].map((row) => (
              <div key={row} className="rounded-xl border border-stone-100 p-3">
                <div className="skeleton h-4 w-11/12" />
                <div className="skeleton mt-2 h-3 w-1/3" />
              </div>
            ))}
          </div>
        )}

        {!loading && error && items.length === 0 && (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-rose-200 bg-rose-50/50 px-4 py-8 text-center">
            <p className="text-sm font-medium text-rose-800">Could not load research history</p>
            <p className="max-w-xs text-xs leading-relaxed text-rose-700/90">{error}</p>
            <button
              type="button"
              onClick={onRefresh}
              className="mt-1 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-800 transition hover:bg-rose-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
            >
              Try again
            </button>
          </div>
        )}

        {!loading && !error && items.length === 0 && (
          <div className="flex flex-col items-center gap-1.5 rounded-xl border border-dashed border-stone-200 px-4 py-8 text-center">
            <HistoryIcon className="h-5 w-5 text-stone-400" aria-hidden="true" />
            <p className="text-sm font-medium text-stone-700">No saved research yet</p>
            <p className="max-w-xs text-xs leading-relaxed text-stone-500">
              Completed and failed runs are saved here automatically so you can reopen them later.
            </p>
          </div>
        )}

        {error && items.length > 0 && (
          <p className="mx-1 mb-2 rounded-lg border border-rose-100 bg-rose-50 px-3 py-2 text-[11px] leading-relaxed text-rose-700">
            {error}
          </p>
        )}

        {items.length > 0 && (
          <ul className="space-y-0.5">
            {items.map((item) => {
              const isActive = activeId === item.id
              const isOpening = openingId === item.id
              const isDeleting = deletingId === item.id
              return (
                <li
                  key={item.id}
                  className={`group flex items-start gap-0.5 rounded-xl border transition ${
                    isActive
                      ? 'border-indigo-200 bg-indigo-50/70'
                      : 'border-transparent hover:border-stone-200 hover:bg-stone-50/80'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onOpen(item.id)}
                    disabled={isOpening || isDeleting}
                    aria-current={isActive ? 'true' : undefined}
                    className="flex min-w-0 flex-1 items-start gap-3 rounded-xl px-3 py-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-60"
                  >
                    <span className="mt-1.5 flex h-2 w-2 shrink-0 items-center justify-center" aria-hidden="true">
                      <span className={`h-2 w-2 rounded-full ${DOT_STYLES[item.status] ?? DOT_STYLES.pending}`} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-2 text-sm leading-snug font-medium text-stone-800">
                        {item.user_task}
                      </span>
                      <span className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px]">
                        <span className={`font-medium ${TEXT_STYLES[item.status] ?? TEXT_STYLES.pending}`}>
                          {isOpening ? 'Opening…' : statusLabel(item.status)}
                        </span>
                        <span className="text-stone-300" aria-hidden="true">
                          ·
                        </span>
                        <time dateTime={item.created_at} title={formatDateTime(item.created_at)} className="text-stone-500">
                          {formatRelativeTime(item.created_at)}
                        </time>
                        {item.status === 'failed' && item.error && (
                          <span className="line-clamp-1 w-full text-rose-600/90">{item.error}</span>
                        )}
                      </span>
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(item.id)}
                    disabled={isDeleting}
                    aria-label={`Delete research: ${item.user_task.slice(0, 60)}`}
                    title="Delete this research entry"
                    className="mt-1.5 mr-1.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-stone-400 transition hover:bg-rose-50 hover:text-rose-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400 disabled:opacity-50"
                  >
                    {isDeleting ? (
                      <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </section>
  )
}
