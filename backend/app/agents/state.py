"""LangGraph state definition for the ResearchPilot agent."""

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    """State passed between LangGraph nodes.

    Attributes:
        task: The user's original task, unchanged.
        messages: Full conversation (system prompt, user task, AI decisions, tool observations).
            ``add_messages`` appends and de-duplicates messages by id.
        status: pending | running | completed | failed.
        selected_tools: Names of tools executed so far, in execution order.
        tool_results: Structured records of every tool execution (including failures).
        iterations: Number of tool executions performed so far.
        limit_reached: True once the maximum number of tool executions has been reached.
        final_answer: Markdown final report produced at the end of the run.
        error: User-safe error message for unrecoverable failures.
        sources: Web sources actually returned by successful searches (deduplicated by URL).
    """

    task: str
    messages: Annotated[list[AnyMessage], add_messages]
    status: str
    selected_tools: list[str]
    tool_results: list[dict[str, Any]]
    iterations: int
    limit_reached: bool
    final_answer: str | None
    error: str | None
    sources: list[dict[str, str]]
