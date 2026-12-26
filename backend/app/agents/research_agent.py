"""Public entry point for running the ResearchPilot agent."""

from dataclasses import dataclass, field
from typing import Any

from app.agents.graph import EventCallback, EventRecorder, build_research_graph
from app.config import Settings, get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AgentRunResult:
    """Outcome of one agent run."""

    status: str
    final_answer: str | None
    events: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    selected_tools: list[str] = field(default_factory=list)
    iterations: int = 0
    error: str | None = None


def build_chat_model(settings: Settings) -> Any | None:
    """Create the Groq chat model, or return None if no API key is configured."""
    if not settings.groq_api_key:
        return None
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        temperature=0,
        timeout=settings.groq_timeout_seconds,
        max_retries=settings.groq_max_retries,
    )


def run_research_agent(
    task: str,
    *,
    event_callback: EventCallback | None = None,
    llm: Any | None = None,
    settings: Settings | None = None,
    search_client: Any | None = None,
    max_iterations: int | None = None,
) -> AgentRunResult:
    """Execute the ResearchPilot agent graph for a single task.

    Args:
        task: The user's research task.
        event_callback: Optional callable invoked with every execution event update.
        llm: Optional chat model override (must implement bind_tools/invoke). Used by tests.
        settings: Optional settings override.
        search_client: Optional Tavily-compatible client override. Used by tests.
        max_iterations: Optional override for the maximum number of tool executions.
    """
    settings = settings or get_settings()
    cleaned_task = (task or "").strip()
    if len(cleaned_task) < 3:
        raise ValueError("Task must contain at least 3 characters.")

    limit = max_iterations if max_iterations is not None else settings.max_agent_iterations
    limit = max(1, int(limit))
    recorder = EventRecorder(event_callback)

    try:
        model = llm if llm is not None else build_chat_model(settings)
    except Exception:
        logger.exception("Failed to initialise the chat model")
        model = None
        message = "The AI model could not be initialised. Check the Groq configuration in backend/.env."
        recorder.emit(type="error", message=message, status="failed")
        return AgentRunResult(status="failed", final_answer=None, events=recorder.events, error=message)

    initial_state: dict[str, Any] = {
        "task": cleaned_task,
        "messages": [],
        "status": "pending",
        "selected_tools": [],
        "tool_results": [],
        "iterations": 0,
        "limit_reached": False,
        "final_answer": None,
        "error": None,
        "sources": [],
    }

    try:
        graph = build_research_graph(
            model,
            settings=settings,
            recorder=recorder,
            search_client=search_client,
            max_iterations=limit,
        )
        final_state = graph.invoke(
            initial_state,
            config={"recursion_limit": max(25, 2 * limit + 12)},
        )
    except Exception:
        logger.exception("Research agent execution failed unexpectedly")
        message = "The research agent stopped because of an unexpected error. Please try again."
        recorder.emit(type="error", message=message, status="failed")
        return AgentRunResult(
            status="failed",
            final_answer=None,
            events=recorder.events,
            error=message,
        )

    status = final_state.get("status") or "failed"
    if status not in ("completed", "failed"):
        status = "failed"

    return AgentRunResult(
        status=status,
        final_answer=final_state.get("final_answer"),
        events=recorder.events,
        sources=list(final_state.get("sources") or []),
        tool_results=list(final_state.get("tool_results") or []),
        selected_tools=list(final_state.get("selected_tools") or []),
        iterations=int(final_state.get("iterations") or 0),
        error=final_state.get("error"),
    )
