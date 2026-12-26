import { useEffect, useRef } from 'react'
import {
  Activity,
  BrainCircuit,
  Calculator,
  CircleAlert,
  Clock3,
  FileCheck2,
  FileText,
  Gauge,
  LoaderCircle,
  Route,
  Search,
  Terminal,
  WifiOff,
  Wrench,
} from 'lucide-react'

import {
  eventDetail,
  eventDuration,
  eventLabel,
  formatClock,
} from '../lib/format'
import type { EventStatus, ExecutionEvent, Research, RunStatus } from '../types'

interface ExecutionPanelProps {
  research: Research | null
  submitting: boolean
  pollError: string | null
  maxIterations?: number | null
}

function EventGlyph({ event, className }: { event: ExecutionEvent; className?: string }) {
  if (event.status === 'running') {
    return <LoaderCircle className={className} aria-hidden="true" />
  }
  if (event.status === 'pending') {
    return <Clock3 className={className} aria-hidden="true" />
  }
  if (event.type === 'tool') {
    switch (event.tool_name) {
      case 'web_search':
        return <Search className={className} aria-hidden="true" />
      case 'calculator':
        return <Calculator className={className} aria-hidden="true" />
      case 'text_analyzer':
        return <FileText className={className} aria-hidden="true" />
      default:
        return <Wrench className={className} aria-hidden="true" />
    }
  }
  switch (event.type) {
    case 'analysis':
      return <BrainCircuit className={className} aria-hidden="true" />
    case 'decision':
      return <Route className={className} aria-hidden="true" />
    case 'limit_reached':
      return <Gauge className={className} aria-hidden="true" />
    case 'final_answer':
      return <FileCheck2 className={className} aria-hidden="true" />
    case 'error':
      return <CircleAlert className={className} aria-hidden="true" />
    default:
      return <Activity className={className} aria-hidden="true" />
  }
}

const EVENT_STATUS_LABEL: Record<EventStatus, string> = {
  pending: 'Pending',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
}

const EVENT_TONES: Record<EventStatus, { circle: string; dot: string; text: string }> = {
  pending: {
    circle: 'border-white/10 bg-white/5 text-stone-400',
    dot: 'bg-stone-500',
    text: 'text-stone-400',
  },
  running: {
    circle: 'border-indigo-400/50 bg-indigo-500/15 text-indigo-300',
    dot: 'bg-indigo-400 animate-pulse-soft',
    text: 'text-indigo-300',
  },
  completed: {
    circle: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300',
    dot: 'bg-emerald-400',
    text: 'text-emerald-300',
  },
  failed: {
    circle: 'border-rose-400/40 bg-rose-500/15 text-rose-300',
    dot: 'bg-rose-400',
    text: 'text-rose-300',
  },
}

const RUN_BADGES: Record<RunStatus, { label: string; className: string; dot: string }> = {
  pending: { label: 'Queued', className: 'border-white/10 bg-white/5 text-stone-300', dot: 'bg-stone-400' },
  running: {
    label: 'Running',
    className: 'border-indigo-400/40 bg-indigo-500/15 text-indigo-200',
    dot: 'bg-indigo-400 animate-pulse-soft',
  },
  completed: {
    label: 'Completed',
    className: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  failed: { label: 'Failed', className: 'border-rose-400/40 bg-rose-500/15 text-rose-200', dot: 'bg-rose-400' },
}

function EventRow({ event, isLast }: { event: ExecutionEvent; isLast: boolean }) {
  const tone = EVENT_TONES[event.status] ?? EVENT_TONES.pending
  const detail = eventDetail(event)
  const duration = eventDuration(event)

  return (
    <li className="relative flex animate-rise-in gap-3 pb-5 last:pb-0">
      {!isLast && (
        <span aria-hidden="true" className="absolute top-8 bottom-0 left-[15px] w-px bg-gradient-to-b from-white/15 to-white/5" />
      )}
      <span
        className={`relative z-10 mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${tone.circle}`}
      >
        <EventGlyph
          event={event}
          className={`h-4 w-4 ${event.status === 'running' ? 'animate-spin' : ''}`}
        />
      </span>
      <div className="min-w-0 flex-1 pt-0.5">
        <div className="flex items-start justify-between gap-3">
          <p
            className={`text-sm leading-5 ${
              event.status === 'failed'
                ? 'text-rose-200'
                : event.status === 'running'
                  ? 'text-white'
                  : 'text-stone-200'
            }`}
          >
            {event.message}
          </p>
          <time
            dateTime={event.timestamp}
            className="mt-0.5 shrink-0 font-mono text-[10px] text-stone-500"
            title={new Date(event.timestamp).toLocaleString()}
          >
            {formatClock(event.timestamp)}
          </time>
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
          <span className="rounded-md border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[10px] tracking-wide text-stone-400 uppercase">
            {eventLabel(event)}
          </span>
          <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${tone.text}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} aria-hidden="true" />
            {EVENT_STATUS_LABEL[event.status] ?? event.status}
          </span>
          {duration && <span className="font-mono text-[10px] text-stone-500">{duration}</span>}
        </div>
        {detail && (
          <p
            className="mt-2 truncate rounded-lg border border-white/5 bg-black/25 px-2.5 py-1.5 font-mono text-[11px] text-stone-400"
            title={detail}
          >
            {detail}
          </p>
        )}
      </div>
    </li>
  )
}

/**
 * Dark "console" panel that renders the real execution events received from
 * the backend. Nothing here is pre-filled: with no active run it shows an
 * idle state, and every row comes from stored execution_steps.
 */
export function ExecutionPanel({ research, submitting, pollError, maxIterations }: ExecutionPanelProps) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const events = research?.execution_steps ?? []
  const eventCount = events.length
  const lastEventId = events[eventCount - 1]?.event_id

  useEffect(() => {
    const node = scrollRef.current
    if (node) {
      node.scrollTop = node.scrollHeight
    }
  }, [eventCount, lastEventId])

  const badge = research ? RUN_BADGES[research.status] : null
  const toolEvents = events.filter((event) => event.type === 'tool')
  const failedTools = toolEvents.filter((event) => event.status === 'failed').length
  const limitReached = events.some((event) => event.type === 'limit_reached')

  return (
    <section
      aria-label="Agent execution"
      className="overflow-hidden rounded-2xl border border-white/10 bg-ink text-stone-100 shadow-[0_24px_60px_-28px_rgba(20,22,26,0.7)]"
    >
      <div className="flex items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-indigo-300">
            <Activity className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-white">Agent execution</h2>
            <p className="text-[11px] text-stone-400">Actual steps recorded during the run</p>
          </div>
        </div>
        {research && badge ? (
          <span
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${badge.className}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${badge.dot}`} aria-hidden="true" />
            {badge.label}
          </span>
        ) : (
          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-medium text-stone-400">
            <span className="h-1.5 w-1.5 rounded-full bg-stone-500" aria-hidden="true" />
            Idle
          </span>
        )}
      </div>

      {research && (
        <div className="border-b border-white/10 px-5 py-3">
          <p className="font-mono text-[10px] tracking-[0.16em] text-stone-500 uppercase">Task</p>
          <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-stone-300" title={research.user_task}>
            {research.user_task}
          </p>
        </div>
      )}

      <div ref={scrollRef} className="dark-scroll max-h-[430px] overflow-y-auto px-5 py-4">
        {!research && submitting && (
          <div className="flex min-h-[200px] flex-col items-center justify-center gap-3 text-center">
            <LoaderCircle className="h-5 w-5 animate-spin text-indigo-300" aria-hidden="true" />
            <p className="text-sm text-stone-300">Starting the agent…</p>
          </div>
        )}

        {!research && !submitting && (
          <div className="flex min-h-[210px] flex-col items-center justify-center rounded-xl border border-dashed border-white/10 bg-white/[0.02] px-4 py-8 text-center">
            <Terminal className="h-6 w-6 text-stone-500" aria-hidden="true" />
            <p className="mt-3 text-sm text-stone-300">Waiting for a research task</p>
            <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-stone-500">
              When you start a run, each tool selection and result appears here live — nothing is scripted or
              pre-filled.
            </p>
          </div>
        )}

        {research && events.length === 0 && (
          <div className="flex min-h-[160px] flex-col items-center justify-center gap-3 text-center">
            <LoaderCircle className="h-5 w-5 animate-spin text-indigo-300" aria-hidden="true" />
            <p className="text-sm text-stone-300">Starting the agent…</p>
          </div>
        )}

        {events.length > 0 && (
          <ol className="relative" aria-live="polite" aria-label="Execution timeline">
            {events.map((event, index) => (
              <EventRow key={event.event_id} event={event} isLast={index === events.length - 1} />
            ))}
          </ol>
        )}
      </div>

      {pollError && (
        <div className="flex items-start gap-2 border-t border-amber-400/20 bg-amber-400/10 px-5 py-2.5 text-[11px] leading-relaxed text-amber-200">
          <WifiOff className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Connection problem while refreshing progress. Retrying… {pollError}</span>
        </div>
      )}

      {research && events.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-white/10 bg-black/20 px-5 py-3 font-mono text-[10px] tracking-wide text-stone-400 uppercase">
          <span>
            Tool calls: {toolEvents.length}
            {typeof maxIterations === 'number' && maxIterations > 0 ? ` / ${maxIterations}` : ''}
          </span>
          <span>Events: {events.length}</span>
          {research.sources.length > 0 && <span>Sources: {research.sources.length}</span>}
          {failedTools > 0 && <span className="text-rose-300">Failed tools: {failedTools}</span>}
          {limitReached && <span className="text-amber-300">Limit reached</span>}
        </div>
      )}
    </section>
  )
}
