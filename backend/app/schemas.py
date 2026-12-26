"""Pydantic request/response schemas for the ResearchPilot API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EventStatus = Literal["pending", "running", "completed", "failed"]


class ResearchRequest(BaseModel):
    """Body of POST /api/research."""

    model_config = ConfigDict(extra="forbid")

    task: str = Field(
        min_length=3,
        max_length=8000,
        description="The research task or question for the agent.",
        examples=["Research LangGraph and CrewAI, compare their main features and recommend one."],
    )

    @field_validator("task")
    @classmethod
    def _strip_and_validate(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("Task must contain at least 3 non-whitespace characters.")
        return stripped


class ExecutionEvent(BaseModel):
    """A single user-facing execution event emitted by the agent."""

    event_id: str
    type: str
    message: str
    tool_name: str | None = None
    status: EventStatus
    timestamp: datetime
    details: dict[str, Any] | None = None


class Source(BaseModel):
    """A web source returned by the search tool."""

    title: str
    url: str
    snippet: str | None = None


class ResearchResponse(BaseModel):
    """Full research record, including its live execution trace."""

    id: int
    user_task: str
    status: str
    final_answer: str | None = None
    execution_steps: list[ExecutionEvent] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class ResearchSummary(BaseModel):
    """Compact representation used by the history list."""

    id: int
    user_task: str
    status: str
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class LLMStatus(BaseModel):
    provider: str = "groq"
    model: str
    configured: bool
    timeout_seconds: float


class WebSearchStatus(BaseModel):
    provider: str = "tavily"
    configured: bool
    max_results: int


class HealthResponse(BaseModel):
    """Health and configuration status. Never contains secret values."""

    status: Literal["ok", "degraded"]
    app: str
    version: str
    llm: LLMStatus
    web_search: WebSearchStatus
    agent_operational: bool
    max_agent_iterations: int
