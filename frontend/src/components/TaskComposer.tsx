import type { ComponentType } from 'react'
import { useRef, useState } from 'react'
import {
  ArrowUpRight,
  CircleAlert,
  CircleDollarSign,
  FileText,
  GitCompareArrows,
  LoaderCircle,
  Percent,
  Sparkles,
} from 'lucide-react'

interface ExampleTask {
  label: string
  task: string
  Icon: ComponentType<{ className?: string }>
}

const EXAMPLES: ExampleTask[] = [
  {
    label: 'Compare frameworks',
    Icon: GitCompareArrows,
    task: 'Research LangGraph and CrewAI, compare their main features and recommend which one is more suitable for a small AI project.',
  },
  {
    label: 'Percentage increase',
    Icon: Percent,
    task: 'Calculate the percentage increase from 450 to 600.',
  },
  {
    label: 'Analyze a paragraph',
    Icon: FileText,
    task: 'Analyze this text and extract the important points: Agentic AI systems combine large language models with tools, memory and planning loops. Unlike a simple chatbot, an agent decides which actions to take, observes the results and adapts its plan to finish multi-step tasks. Good agent design balances autonomy with clear limits and observability.',
  },
  {
    label: 'Multi-tool research',
    Icon: CircleDollarSign,
    task: 'Research the current prices of three AI API providers and calculate the percentage difference between the highest and lowest prices.',
  },
]

const MAX_TASK_LENGTH = 8000

interface TaskComposerProps {
  onSubmit: (task: string) => Promise<boolean>
  busy: boolean
}

export function TaskComposer({ onSubmit, busy }: TaskComposerProps) {
  const [task, setTask] = useState('')
  const [error, setError] = useState<string | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const handleSubmit = async () => {
    const cleaned = task.trim()
    if (cleaned.length < 3) {
      setError('Enter a research task of at least 3 characters.')
      textareaRef.current?.focus()
      return
    }
    setError(null)
    const started = await onSubmit(cleaned)
    if (started) {
      setTask('')
    }
  }

  const applyExample = (example: ExampleTask) => {
    setTask(example.task)
    setError(null)
    textareaRef.current?.focus()
  }

  return (
    <section
      aria-labelledby="hero-heading"
      className="relative overflow-hidden rounded-3xl border border-stone-200/80 bg-white/90 p-6 shadow-[0_1px_2px_rgba(28,25,23,0.04),0_24px_60px_-32px_rgba(79,70,229,0.28)] backdrop-blur-sm sm:p-9 sm:px-10"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-28 -right-24 h-72 w-72 rounded-full bg-gradient-to-br from-indigo-200/70 via-violet-200/50 to-transparent blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-0 left-0 h-px w-full bg-gradient-to-r from-transparent via-indigo-300/70 to-transparent"
      />

      <div className="relative">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200/80 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Agentic research workspace
          </span>
          <span className="font-mono text-[11px] tracking-wide text-stone-500">LangGraph · Groq · Tavily</span>
        </div>

        <h1
          id="hero-heading"
          className="mt-5 max-w-3xl font-serif text-[2.65rem] leading-[1.04] font-normal tracking-tight text-stone-900 sm:text-6xl"
        >
          Research, reasoned{' '}
          <span className="bg-gradient-to-r from-indigo-600 via-violet-600 to-indigo-500 bg-clip-text text-transparent italic">
            step by step.
          </span>
        </h1>
        <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-stone-600 sm:text-base">
          Ask a question and ResearchPilot decides which tools to use — web search, a safe calculator or local text
          analysis. It observes the results, keeps going when needed and writes a sourced report. Every step is shown
          live.
        </p>

        <form
          className="mt-7"
          onSubmit={(event) => {
            event.preventDefault()
            void handleSubmit()
          }}
        >
          <div className="rounded-2xl border border-stone-200 bg-white p-2 shadow-sm transition focus-within:border-indigo-300 focus-within:ring-4 focus-within:ring-indigo-100">
            <label htmlFor="task-input" className="sr-only">
              Research task
            </label>
            <textarea
              id="task-input"
              ref={textareaRef}
              value={task}
              onChange={(event) => {
                setTask(event.target.value)
                if (error) setError(null)
              }}
              onKeyDown={(event) => {
                if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
                  event.preventDefault()
                  if (!busy) void handleSubmit()
                }
              }}
              rows={4}
              maxLength={MAX_TASK_LENGTH}
              disabled={busy}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'task-error' : 'task-hint'}
              placeholder="e.g. Research LangGraph and CrewAI, compare their main features and recommend which one is better for a small AI project."
              className="block min-h-[112px] w-full resize-y rounded-xl bg-transparent px-3 py-2.5 text-[15px] leading-relaxed text-stone-900 placeholder:text-stone-400 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
            />
            <div className="flex flex-col gap-3 border-t border-stone-100 px-2 pt-3 sm:flex-row sm:items-center sm:justify-between">
              <div id="task-hint" className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-stone-500">
                <span className="font-mono text-[11px] tabular-nums">
                  {task.length.toLocaleString()} / {MAX_TASK_LENGTH.toLocaleString()}
                </span>
                <span className="text-stone-300" aria-hidden="true">
                  ·
                </span>
                <span>The agent picks its own tools.</span>
                <span className="hidden items-center gap-1 md:inline-flex">
                  <kbd className="rounded border border-stone-200 bg-stone-50 px-1.5 py-0.5 font-mono text-[10px] text-stone-500">
                    Ctrl
                  </kbd>
                  <span>+</span>
                  <kbd className="rounded border border-stone-200 bg-stone-50 px-1.5 py-0.5 font-mono text-[10px] text-stone-500">
                    Enter
                  </kbd>
                </span>
              </div>
              <button
                type="submit"
                disabled={busy}
                aria-busy={busy}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition hover:from-indigo-500 hover:to-violet-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 disabled:shadow-none"
              >
                {busy ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                )}
                {busy ? 'Agent is working…' : 'Start research'}
              </button>
            </div>
          </div>
          {error && (
            <p id="task-error" role="alert" className="mt-2 flex items-center gap-1.5 text-xs font-medium text-rose-600">
              <CircleAlert className="h-3.5 w-3.5" aria-hidden="true" />
              {error}
            </p>
          )}
        </form>

        <div className="mt-5">
          <p className="eyebrow">Try an example</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <button
                key={example.label}
                type="button"
                disabled={busy}
                title={example.task}
                onClick={() => applyExample(example)}
                className="inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-600 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <example.Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {example.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
