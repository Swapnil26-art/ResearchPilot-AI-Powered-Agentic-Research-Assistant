import type { ComponentType, ReactNode } from 'react'
import {
  Activity,
  ArrowUpRight,
  CircleAlert,
  FileSearch,
  FileText,
  Gauge,
  Link2,
  LoaderCircle,
} from 'lucide-react'

import { formatDateTime, formatDuration, hostnameOf, toolLabel } from '../lib/format'
import type { Research } from '../types'
import { StatusBadge } from './StatusBadge'
import { MarkdownReport } from './MarkdownReport'

interface ResultPanelProps {
  research: Research | null
  opening: boolean
  maxIterations?: number | null
}

function TaskBlock({ task }: { task: string }) {
  return (
    <div className="rounded-xl border border-stone-200/80 bg-stone-50/70 px-4 py-3">
      <p className="eyebrow">Task</p>
      <p className="mt-1 line-clamp-3 text-sm leading-relaxed text-stone-700" title={task}>
        {task}
      </p>
    </div>
  )
}

function ResultSkeleton() {
  return (
    <div className="space-y-4" aria-hidden="true">
      <div className="skeleton h-8 w-1/2" />
      <div className="skeleton h-4 w-full" />
      <div className="skeleton h-4 w-11/12" />
      <div className="skeleton h-4 w-4/5" />
      <div className="skeleton mt-6 h-24 w-full" />
      <div className="skeleton h-4 w-2/3" />
      <div className="skeleton h-4 w-3/4" />
    </div>
  )
}

function EmptyResult({ maxIterations }: { maxIterations?: number | null }) {
  const features: { Icon: ComponentType<{ className?: string }>; title: string; text: string }[] = [
    { Icon: Activity, title: 'Live trace', text: 'Every tool call shown' },
    { Icon: Link2, title: 'Sourced', text: 'Only real search URLs' },
    { Icon: Gauge, title: 'Bounded', text: `Max ${maxIterations ?? 6} tool calls per task` },
  ]

  return (
    <div className="flex flex-col items-center justify-center px-2 py-8 text-center sm:py-14">
      <div className="relative">
        <div
          aria-hidden="true"
          className="absolute inset-0 rounded-2xl bg-gradient-to-br from-indigo-400/40 to-violet-400/40 blur-xl"
        />
        <div className="relative flex h-14 w-14 items-center justify-center rounded-2xl border border-indigo-100 bg-white text-indigo-600 shadow-sm">
          <FileSearch className="h-6 w-6" aria-hidden="true" />
        </div>
      </div>
      <h3 className="mt-5 font-serif text-2xl tracking-tight text-stone-900 sm:text-[1.7rem]">
        Your research report will appear here
      </h3>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-stone-500">
        Start with a question above. ResearchPilot decides which tools it needs, reports each step live and returns a
        report with clickable sources.
      </p>
      <div className="mt-7 grid w-full max-w-lg grid-cols-1 gap-2.5 text-left sm:grid-cols-3">
        {features.map(({ Icon, title, text }) => (
          <div key={title} className="rounded-xl border border-stone-200/80 bg-stone-50/60 p-3">
            <Icon className="h-4 w-4 text-indigo-500" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-stone-800">{title}</p>
            <p className="mt-0.5 text-[11px] leading-snug text-stone-500">{text}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="rounded-xl border border-stone-200/80 bg-stone-50/60 px-3.5 py-3">
      <dt className="font-mono text-[10px] tracking-[0.14em] text-stone-500 uppercase">{label}</dt>
      <dd className="mt-1 text-lg leading-none font-semibold tracking-tight text-stone-900">{value}</dd>
      <dd className="mt-1.5 text-[11px] leading-snug text-stone-500">{hint}</dd>
    </div>
  )
}

function SourcesSection({ research }: { research: Research }) {
  if (research.sources.length === 0) {
    return null
  }
  return (
    <section className="mt-7 border-t border-stone-100 pt-5" aria-label="Sources">
      <div className="flex flex-wrap items-center gap-2">
        <Link2 className="h-4 w-4 text-indigo-500" aria-hidden="true" />
        <h3 className="text-sm font-semibold text-stone-900">Sources</h3>
        <span className="rounded-full bg-stone-100 px-2 py-0.5 font-mono text-[11px] font-medium text-stone-600">
          {research.sources.length}
        </span>
      </div>
      <p className="mt-1 text-xs text-stone-500">Links returned by the web search tool during this run.</p>
      <ol className="mt-3 space-y-2">
        {research.sources.map((source, index) => (
          <li key={`${source.url}-${index}`}>
            <a
              href={source.url}
              target="_blank"
              rel="noopener noreferrer nofollow"
              className="group flex gap-3 rounded-xl border border-stone-200 bg-white p-3 transition hover:border-indigo-300 hover:bg-indigo-50/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-stone-100 font-mono text-[11px] font-medium text-stone-500 transition group-hover:bg-indigo-100 group-hover:text-indigo-700">
                {index + 1}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-start justify-between gap-2">
                  <span className="line-clamp-2 text-sm font-medium text-stone-800 transition group-hover:text-indigo-800">
                    {source.title || hostnameOf(source.url)}
                  </span>
                  <ArrowUpRight
                    className="mt-0.5 h-4 w-4 shrink-0 text-stone-400 transition group-hover:text-indigo-600"
                    aria-hidden="true"
                  />
                </span>
                <span className="mt-0.5 block truncate font-mono text-[11px] text-indigo-600">
                  {hostnameOf(source.url)}
                </span>
                {source.snippet && (
                  <span className="mt-1.5 line-clamp-2 block text-xs leading-relaxed text-stone-500">
                    {source.snippet}
                  </span>
                )}
              </span>
            </a>
          </li>
        ))}
      </ol>
    </section>
  )
}

function ExecutionSummary({ research }: { research: Research }) {
  const toolEvents = research.execution_steps.filter((event) => event.type === 'tool')
  const completedTools = toolEvents.filter((event) => event.status === 'completed').length
  const failedTools = toolEvents.filter((event) => event.status === 'failed').length
  const labels = Array.from(
    new Set(toolEvents.map((event) => toolLabel(event)).filter((label): label is string => Boolean(label))),
  )
  const duration = formatDuration(research.created_at, research.completed_at)
  const toolHint =
    toolEvents.length === 0
      ? 'No tools were needed'
      : `${completedTools} completed${failedTools > 0 ? ` · ${failedTools} failed` : ''}`

  return (
    <section className="mt-7 border-t border-stone-100 pt-5" aria-label="Execution summary">
      <div className="flex items-center gap-2">
        <Gauge className="h-4 w-4 text-indigo-500" aria-hidden="true" />
        <h3 className="text-sm font-semibold text-stone-900">Execution summary</h3>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <Metric label="Tool calls" value={String(toolEvents.length)} hint={toolHint} />
        <Metric
          label="Sources"
          value={String(research.sources.length)}
          hint={research.sources.length > 0 ? 'From web search' : 'No web sources used'}
        />
        <Metric
          label="Steps"
          value={String(research.execution_steps.length)}
          hint="Recorded execution events"
        />
        <Metric label="Duration" value={duration ?? '—'} hint={formatDateTime(research.created_at)} />
      </dl>
      {labels.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-stone-500">
          <span>Tools used:</span>
          {labels.map((label) => (
            <span
              key={label}
              className="rounded-md border border-stone-200 bg-stone-50 px-2 py-0.5 font-mono text-[11px] text-stone-600"
            >
              {label}
            </span>
          ))}
        </div>
      )}
    </section>
  )
}

function PendingResult({ research }: { research: Research }) {
  const latest = research.execution_steps[research.execution_steps.length - 1]
  const headline = research.status === 'pending' ? 'Research queued…' : 'The agent is working on your task…'
  const detail =
    latest?.message ??
    'Waiting for the agent to report its first step. Progress appears in the execution panel as it happens.'

  return (
    <div className="animate-fade-in">
      <TaskBlock task={research.user_task} />
      <div className="mt-5 flex items-start gap-3 rounded-2xl border border-indigo-100 bg-indigo-50/60 p-4">
        <LoaderCircle className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-indigo-600" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-sm font-medium text-indigo-950">{headline}</p>
          <p className="mt-1 text-xs leading-relaxed text-indigo-800/80" aria-live="polite">
            {detail}
          </p>
        </div>
      </div>
      <div className="mt-6" aria-hidden="true">
        <ResultSkeleton />
      </div>
      <p className="mt-6 text-xs text-stone-500">
        You can keep this tab open — the report appears here the moment the agent finishes.
      </p>
    </div>
  )
}

function FailedResult({ research }: { research: Research }) {
  return (
    <div className="animate-fade-in">
      <TaskBlock task={research.user_task} />
      <div className="mt-5 rounded-2xl border border-rose-200 bg-rose-50/70 p-5" role="alert">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose-100 text-rose-600">
            <CircleAlert className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-rose-900">Research could not be completed</h3>
            <p className="mt-1 text-sm leading-relaxed text-rose-800">
              {research.error ?? 'The agent stopped before producing a final answer.'}
            </p>
            <p className="mt-2.5 text-xs leading-relaxed text-rose-700/90">
              The execution panel shows exactly how far the agent got. Nothing was fabricated to fill the gap. Fix the
              cause and start a new run.
            </p>
          </div>
        </div>
      </div>
      {research.final_answer && (
        <div className="mt-6">
          <MarkdownReport content={research.final_answer} />
        </div>
      )}
      <SourcesSection research={research} />
    </div>
  )
}

function CompletedResult({ research }: { research: Research }) {
  return (
    <div className="animate-fade-in">
      <TaskBlock task={research.user_task} />
      <div className="mt-6">
        {research.final_answer ? (
          <MarkdownReport content={research.final_answer} />
        ) : (
          <p className="text-sm text-stone-500">The agent completed without returning any text.</p>
        )}
      </div>
      <SourcesSection research={research} />
      <ExecutionSummary research={research} />
      <p className="mt-6 flex items-start gap-2 text-[11px] leading-relaxed text-stone-500">
        <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        AI-generated report based on the tool results above. Verify critical facts and figures before relying on them.
      </p>
    </div>
  )
}

export function ResultPanel({ research, opening, maxIterations }: ResultPanelProps) {
  let body: ReactNode
  if (opening) {
    body = <ResultSkeleton />
  } else if (!research) {
    body = <EmptyResult maxIterations={maxIterations} />
  } else if (research.status === 'pending' || research.status === 'running') {
    body = <PendingResult research={research} />
  } else if (research.status === 'failed') {
    body = <FailedResult research={research} />
  } else {
    body = <CompletedResult research={research} />
  }

  return (
    <section aria-label="Research report" className="surface overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 px-5 py-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <FileText className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-stone-900">Research report</h2>
            <p className="text-[11px] text-stone-500">Final answer, sources and run summary</p>
          </div>
        </div>
        {research && !opening && <StatusBadge status={research.status} />}
      </div>
      <div className="p-5 sm:p-6">{body}</div>
    </section>
  )
}
