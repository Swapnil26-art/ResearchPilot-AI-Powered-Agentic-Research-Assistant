import { useCallback, useEffect, useState } from 'react'

import { api, getErrorMessage } from '../lib/api'
import type { HealthResponse, Research, ResearchSummary } from '../types'
import { isRunActive } from '../types'

const POLL_INTERVAL_MS = 700
const POLL_RETRY_MS = 1600

export interface UseResearchResult {
  health: HealthResponse | null
  healthError: string | null
  healthLoading: boolean
  history: ResearchSummary[]
  historyError: string | null
  historyLoading: boolean
  active: Research | null
  submitting: boolean
  openingId: number | null
  deletingId: number | null
  actionError: string | null
  pollError: string | null
  refreshHealth: () => Promise<void>
  refreshHistory: () => Promise<void>
  startResearch: (task: string) => Promise<boolean>
  openResearch: (id: number) => Promise<void>
  deleteResearch: (id: number) => Promise<void>
  dismissActionError: () => void
}

/**
 * Owns all research state: backend health, saved history, the active research
 * run and live polling of execution events while a run is in progress.
 */
export function useResearch(): UseResearchResult {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [healthLoading, setHealthLoading] = useState(true)

  const [history, setHistory] = useState<ResearchSummary[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [historyLoading, setHistoryLoading] = useState(true)

  const [active, setActive] = useState<Research | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [openingId, setOpeningId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [pollError, setPollError] = useState<string | null>(null)

  const refreshHealth = useCallback(async () => {
    setHealthLoading(true)
    try {
      const data = await api.getHealth()
      setHealth(data)
      setHealthError(null)
    } catch (error) {
      setHealthError(getErrorMessage(error))
    } finally {
      setHealthLoading(false)
    }
  }, [])

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true)
    try {
      const data = await api.listHistory()
      setHistory(data)
      setHistoryError(null)
    } catch (error) {
      setHistoryError(getErrorMessage(error))
    } finally {
      setHistoryLoading(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    const loadInitialHealth = async () => {
      try {
        const data = await api.getHealth()
        if (cancelled) return
        setHealth(data)
        setHealthError(null)
      } catch (error) {
        if (!cancelled) setHealthError(getErrorMessage(error))
      } finally {
        if (!cancelled) setHealthLoading(false)
      }
    }

    const loadInitialHistory = async () => {
      try {
        const data = await api.listHistory()
        if (cancelled) return
        setHistory(data)
        setHistoryError(null)
      } catch (error) {
        if (!cancelled) setHistoryError(getErrorMessage(error))
      } finally {
        if (!cancelled) setHistoryLoading(false)
      }
    }

    void loadInitialHealth()
    void loadInitialHistory()
    return () => {
      cancelled = true
    }
  }, [])

  const activeId = active?.id ?? null
  const activeStatus = active?.status

  // Poll the active research record until it reaches a terminal state.
  useEffect(() => {
    if (activeId === null || !isRunActive(activeStatus)) {
      return
    }

    let cancelled = false
    let timer: number | undefined

    const poll = async () => {
      try {
        const updated = await api.getResearch(activeId)
        if (cancelled) return
        setActive((previous) => (previous && previous.id === activeId ? updated : previous))
        setPollError(null)
        if (isRunActive(updated.status)) {
          timer = window.setTimeout(() => void poll(), POLL_INTERVAL_MS)
        } else {
          void refreshHistory()
        }
      } catch (error) {
        if (cancelled) return
        setPollError(getErrorMessage(error))
        timer = window.setTimeout(() => void poll(), POLL_RETRY_MS)
      }
    }

    timer = window.setTimeout(() => void poll(), 300)
    return () => {
      cancelled = true
      if (timer !== undefined) window.clearTimeout(timer)
    }
  }, [activeId, activeStatus, refreshHistory])

  const startResearch = useCallback(
    async (task: string): Promise<boolean> => {
      setSubmitting(true)
      setActionError(null)
      setPollError(null)
      try {
        const created = await api.startResearch(task)
        setActive(created)
        void refreshHistory()
        return true
      } catch (error) {
        setActionError(getErrorMessage(error))
        return false
      } finally {
        setSubmitting(false)
      }
    },
    [refreshHistory],
  )

  const openResearch = useCallback(async (id: number) => {
    setOpeningId(id)
    setActionError(null)
    setPollError(null)
    try {
      const record = await api.getResearch(id)
      setActive(record)
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setOpeningId(null)
    }
  }, [])

  const deleteResearch = useCallback(async (id: number) => {
    setDeletingId(id)
    setActionError(null)
    try {
      await api.deleteResearch(id)
      setHistory((previous) => previous.filter((item) => item.id !== id))
      setActive((previous) => (previous && previous.id === id ? null : previous))
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setDeletingId(null)
    }
  }, [])

  const dismissActionError = useCallback(() => setActionError(null), [])

  return {
    health,
    healthError,
    healthLoading,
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
  }
}
