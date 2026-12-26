import { Compass, Cpu } from 'lucide-react'

import type { HealthResponse } from '../types'

interface HeaderProps {
  health: HealthResponse | null
  healthError: string | null
}

interface PillState {
  label: string
  title: string
  tone: string
  dot: string
  live?: boolean
}

function pillState(health: HealthResponse | null, healthError: string | null): PillState {
  if (healthError && !health) {
    return {
      label: 'Backend offline',
      title: healthError,
      tone: 'border-rose-200 bg-rose-50 text-rose-700',
      dot: 'bg-rose-500',
    }
  }
  if (!health) {
    return {
      label: 'Connecting…',
      title: 'Checking backend status',
      tone: 'border-stone-200 bg-white/70 text-stone-600',
      dot: 'bg-stone-400 animate-pulse-soft',
    }
  }
  if (health.llm.configured && health.web_search.configured) {
    return {
      label: 'Agent ready',
      title: 'Groq and Tavily are configured',
      tone: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      dot: 'bg-emerald-500',
      live: true,
    }
  }
  if (health.llm.configured) {
    return {
      label: 'Limited mode',
      title: 'The AI model is configured, but web search is not',
      tone: 'border-amber-200 bg-amber-50 text-amber-800',
      dot: 'bg-amber-500',
    }
  }
  return {
    label: 'Setup required',
    title: 'GROQ_API_KEY is not configured',
    tone: 'border-amber-200 bg-amber-50 text-amber-800',
    dot: 'bg-amber-500',
  }
}

export function Header({ health, healthError }: HeaderProps) {
  const pill = pillState(health, healthError)

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200/70 bg-canvas/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <a href="#top" className="group flex items-center gap-2.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-md shadow-indigo-600/25 transition group-hover:shadow-lg">
            <Compass className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="flex flex-col leading-none">
            <span className="text-[17px] font-semibold tracking-tight text-stone-900">ResearchPilot</span>
            <span className="mt-1 hidden font-mono text-[10px] tracking-[0.18em] text-stone-500 uppercase sm:block">
              Agentic research
            </span>
          </span>
        </a>

        <div className="flex items-center gap-2 sm:gap-3">
          {health && (
            <span
              className="hidden items-center gap-2 rounded-full border border-stone-200 bg-white/70 px-3 py-1.5 font-mono text-[11px] text-stone-600 md:inline-flex"
              title={`Configured Groq model: ${health.llm.model}`}
            >
              <Cpu className="h-3.5 w-3.5 text-stone-400" aria-hidden="true" />
              <span className="max-w-[200px] truncate">{health.llm.model}</span>
            </span>
          )}
          <span
            role="status"
            title={pill.title}
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${pill.tone}`}
          >
            <span className="relative flex h-2 w-2" aria-hidden="true">
              {pill.live && (
                <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${pill.dot}`} />
              )}
              <span className={`relative inline-flex h-2 w-2 rounded-full ${pill.dot}`} />
            </span>
            {pill.label}
          </span>
        </div>
      </div>
    </header>
  )
}
