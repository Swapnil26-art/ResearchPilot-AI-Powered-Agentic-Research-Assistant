import type { ExecutionEvent, RunStatus } from '../types'

const STATUS_LABELS: Record<RunStatus, string> = {
  pending: 'Queued',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
}

export function statusLabel(status: RunStatus): string {
  return STATUS_LABELS[status] ?? status
}

export function formatRelativeTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const diffSeconds = Math.max(0, Math.round((Date.now() - date.getTime()) / 1000))
  if (diffSeconds < 45) return 'just now'
  const minutes = Math.round(diffSeconds / 60)
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  if (days < 7) return `${days} d ago`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

export function formatClock(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  return date.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Human readable duration between two ISO timestamps (e.g. "4.2 s" or "1 m 12 s"). */
export function formatDuration(startIso: string, endIso: string | null): string | null {
  if (!endIso) return null
  const start = new Date(startIso).getTime()
  const end = new Date(endIso).getTime()
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) return null
  const ms = end - start
  if (ms < 1000) return `${ms} ms`
  const seconds = ms / 1000
  if (seconds < 60) return `${seconds.toFixed(1)} s`
  const minutes = Math.floor(seconds / 60)
  const remaining = Math.round(seconds % 60)
  return `${minutes} m ${remaining.toString().padStart(2, '0')} s`
}

export function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

const TOOL_LABELS: Record<string, string> = {
  web_search: 'Web Search',
  calculator: 'Calculator',
  text_analyzer: 'Text Analyzer',
}

export function toolLabel(event: ExecutionEvent): string | null {
  if (event.type !== 'tool') return null
  const fromDetails = event.details?.tool_label
  if (typeof fromDetails === 'string' && fromDetails.trim()) {
    return fromDetails
  }
  if (event.tool_name) {
    return TOOL_LABELS[event.tool_name] ?? event.tool_name
  }
  return 'Tool'
}

const EVENT_LABELS: Record<string, string> = {
  analysis: 'Request analysis',
  decision: 'Agent decision',
  tool: 'Tool execution',
  limit_reached: 'Execution limit',
  final_answer: 'Final report',
  error: 'Error',
}

export function eventLabel(event: ExecutionEvent): string {
  if (event.type === 'tool') {
    return toolLabel(event) ?? 'Tool'
  }
  return EVENT_LABELS[event.type] ?? event.type.replaceAll('_', ' ')
}

/**
 * A short, factual secondary line for tool events built only from stored tool
 * arguments (never generated text).
 */
export function eventDetail(event: ExecutionEvent): string | null {
  if (event.type !== 'tool' || !event.details) return null
  const args = event.details.arguments
  if (!args || typeof args !== 'object') return null
  const record = args as Record<string, unknown>

  if (typeof record.expression === 'string' && record.expression.trim()) {
    return record.expression.trim()
  }
  if (typeof record.query === 'string' && record.query.trim()) {
    return `"${record.query.trim()}"`
  }
  if (record.text && typeof record.text === 'object') {
    const preview = (record.text as { preview?: unknown }).preview
    if (typeof preview === 'string') {
      return preview
    }
  }
  return null
}

export function eventDuration(event: ExecutionEvent): string | null {
  const duration = event.details?.duration_ms
  if (typeof duration === 'number' && Number.isFinite(duration)) {
    return duration < 1000 ? `${duration} ms` : `${(duration / 1000).toFixed(2)} s`
  }
  return null
}
