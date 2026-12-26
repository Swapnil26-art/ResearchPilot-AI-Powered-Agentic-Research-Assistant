export type RunStatus = 'pending' | 'running' | 'completed' | 'failed'
export type EventStatus = 'pending' | 'running' | 'completed' | 'failed'

export interface ExecutionEvent {
  event_id: string
  type: string
  message: string
  tool_name: string | null
  status: EventStatus
  timestamp: string
  details?: Record<string, unknown> | null
}

export interface Source {
  title: string
  url: string
  snippet?: string | null
}

export interface Research {
  id: number
  user_task: string
  status: RunStatus
  final_answer: string | null
  execution_steps: ExecutionEvent[]
  sources: Source[]
  error: string | null
  created_at: string
  completed_at: string | null
}

export interface ResearchSummary {
  id: number
  user_task: string
  status: RunStatus
  error: string | null
  created_at: string
  completed_at: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  app: string
  version: string
  llm: {
    provider: string
    model: string
    configured: boolean
    timeout_seconds: number
  }
  web_search: {
    provider: string
    configured: boolean
    max_results: number
  }
  agent_operational: boolean
  max_agent_iterations: number
}

export const isRunActive = (status: RunStatus | undefined): boolean =>
  status === 'pending' || status === 'running'
