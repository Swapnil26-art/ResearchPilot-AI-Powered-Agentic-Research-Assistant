import type { HealthResponse, Research, ResearchSummary } from '../types'

/**
 * Base URL of the backend API.
 * Defaults to "/api", which the Vite dev server proxies to http://localhost:8000.
 */
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/+$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object' || !('detail' in payload)) {
    return fallback
  }
  const detail = (payload as { detail: unknown }).detail
  if (typeof detail === 'string' && detail.trim()) {
    return detail
  }
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: unknown } | undefined
    if (first && typeof first.msg === 'string') {
      return first.msg.replace(/^Value error,\s*/i, '')
    }
  }
  return fallback
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers ?? {}),
      },
    })
  } catch {
    throw new ApiError(
      'Could not reach the ResearchPilot API. Check that the backend is running on port 8000 and try again.',
      0,
    )
  }

  if (!response.ok) {
    let payload: unknown = null
    try {
      payload = await response.json()
    } catch {
      // Non-JSON error body; fall through to the generic message.
    }
    throw new ApiError(
      extractErrorMessage(payload, `The request failed with status ${response.status}.`),
      response.status,
    )
  }

  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

export const api = {
  getHealth: (): Promise<HealthResponse> => request<HealthResponse>('/health'),

  /** Starts a research run in the background (HTTP 202) so it can be polled live. */
  startResearch: (task: string): Promise<Research> =>
    request<Research>('/research?wait=false', {
      method: 'POST',
      body: JSON.stringify({ task }),
    }),

  getResearch: (id: number): Promise<Research> => request<Research>(`/history/${id}`),

  listHistory: (limit = 25): Promise<ResearchSummary[]> =>
    request<ResearchSummary[]>(`/history?limit=${limit}`),

  deleteResearch: (id: number): Promise<void> =>
    request<void>(`/history/${id}`, { method: 'DELETE' }),
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error instanceof Error && error.message) {
    return error.message
  }
  return 'Something went wrong. Please try again.'
}
