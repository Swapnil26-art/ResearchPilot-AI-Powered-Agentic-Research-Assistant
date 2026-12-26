import { CheckCircle2, CircleAlert, Clock3, LoaderCircle } from 'lucide-react'

import { statusLabel } from '../lib/format'
import type { RunStatus } from '../types'

const STYLES: Record<RunStatus, string> = {
  pending: 'border-stone-200 bg-stone-100 text-stone-600',
  running: 'border-indigo-200 bg-indigo-50 text-indigo-700',
  completed: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  failed: 'border-rose-200 bg-rose-50 text-rose-700',
}

const ICONS = {
  pending: Clock3,
  running: LoaderCircle,
  completed: CheckCircle2,
  failed: CircleAlert,
} as const

interface StatusBadgeProps {
  status: RunStatus
  size?: 'sm' | 'md'
}

/** Small pill showing the state of a research run. */
export function StatusBadge({ status, size = 'md' }: StatusBadgeProps) {
  const Icon = ICONS[status] ?? Clock3
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium ${STYLES[status] ?? STYLES.pending} ${
        size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'
      }`}
    >
      <Icon className={`h-3.5 w-3.5 ${status === 'running' ? 'animate-spin' : ''}`} aria-hidden="true" />
      {statusLabel(status)}
    </span>
  )
}
