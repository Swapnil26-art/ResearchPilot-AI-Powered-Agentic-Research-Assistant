"""LangGraph workflow for the ResearchPilot agent.

Graph shape::

    START -> analyze -> agent --(tool calls?)--> tools --(limit reached?)--> finalize -> END
                          |                          |
                          +----(no tool calls)-------+--> finalize

- ``analyze`` prepares the conversation and emits the first execution event.
- ``agent`` asks the LLM (with tools bound) for the next action. The LLM decides
  whether to call tools or to answer directly.
- ``tools`` validates arguments, executes each selected tool, feeds the result
  back as a ToolMessage and records execution events.
- ``finalize`` produces the final report from the model's answer, or asks the
  model for a best-effort synthesis when the tool limit stopped the loop.

Only user-facing execution events are emitted. Hidden model reasoning is never
returned to the client.
"""

import re
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app.agents.prompts import build_finalize_instruction, build_system_prompt
from app.agents.state import AgentState
from app.config import Settings
from app.tools.base import ToolError
from app.tools.registry import display_name_for, execute_tool, get_llm_tools
from app.utils.logging import get_logger

logger = get_logger(__name__)

EventCallback = Callable[[dict[str, Any]], None]

_SAFE_TOOL_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
_THINK_BLOCK = re.compile(r"<\s*think\s*>.*?<\s*/\s*think\s*>", re.DOTALL | re.IGNORECASE)
_THINK_CLOSING = re.compile(r"^.*?<\s*/\s*think\s*>", re.DOTALL | re.IGNORECASE)


class EventRecorder:
    """Collects execution events and forwards each update to a callback.

    Events are keyed by ``event_id``. Emitting the same id again replaces the
    earlier event, which lets a step move from ``running`` to ``completed`` or
    ``failed`` in place (both in the final list and in live polling).
    """

    def __init__(self, callback: EventCallback | None = None) -> None:
        self.events: list[dict[str, Any]] = []
        self._callback = callback

    def emit(
        self,
        *,
        type: str,
        message: str,
        status: str,
        event_id: str | None = None,
        tool_name: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event: dict[str, Any] = {
            "event_id": event_id or f"evt_{uuid.uuid4().hex[:12]}",
            "type": type,
            "message": message,
            "tool_name": tool_name,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": details,
        }
        for index, existing in enumerate(self.events):
            if existing["event_id"] == event["event_id"]:
                self.events[index] = event
                break
        else:
            self.events.append(event)

        if self._callback is not None:
            try:
                self._callback(dict(event))
            except Exception:  # pragma: no cover - persistence problems must not crash the agent
                logger.exception("Execution event callback failed")
        return event


def extract_text(message: Any) -> str:
    """Return clean answer text from an AI message, stripping any think blocks."""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        text = "\n".join(parts)
    else:
        text = ""
    text = _THINK_BLOCK.sub("", text)
    text = _THINK_CLOSING.sub("", text)
    return text.strip()


def friendly_llm_error(exc: Exception) -> str:
    """Map provider exceptions to a concise, user-safe message (no raw traces)."""
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "ratelimit" in name or "rate_limit" in name or "rate limit" in text or "429" in text:
        return "The AI model rate limit was reached. Please wait a moment and try again."
    if (
        "authentication" in name
        or "permission" in name
        or "401" in text
        or "invalid api key" in text
        or "invalid_api_key" in text
    ):
        return "The AI model rejected the API key. Check GROQ_API_KEY in backend/.env."
    if "timeout" in name or "timed out" in text or "timeout" in text:
        return "The AI model request timed out. Please try again."
    if "connection" in name or "connection" in text or "connect" in text:
        return "Could not connect to the AI model provider. Check your network connection and try again."
    return "The AI model request failed. Please check the backend logs and try again."


def _trim(value: str, limit: int) -> str:
    cleaned = " ".join(str(value).split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "\u2026"


def _summarize_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    """Keep events compact: long strings (e.g. article text) are stored as previews."""
    summary: dict[str, Any] = {}
    for key, value in arguments.items():
        if isinstance(value, str) and len(value) > 160:
            summary[key] = {"preview": _trim(value, 120), "length": len(value)}
        elif isinstance(value, (str, int, float, bool)) or value is None:
            summary[key] = value
        else:
            summary[key] = _trim(str(value), 120)
    return summary


def tool_start_message(name: str, arguments: dict[str, Any]) -> str:
    """Short user-facing description of what a tool call is about to do."""
    if name == "web_search":
        query = arguments.get("query")
        if isinstance(query, str) and query.strip():
            return f'Searching the web for "{_trim(query, 120)}".'
        return "Searching the web."
    if name == "calculator":
        expression = arguments.get("expression")
        if isinstance(expression, str) and expression.strip():
            return f"Calculating {_trim(expression, 120)}."
        return "Running a calculation."
    if name == "text_analyzer":
        return "Analyzing the provided text locally."
    return f"Running tool: {name or 'unknown'}."


def build_research_graph(
    model: Any | None,
    *,
    settings: Settings,
    recorder: EventRecorder,
    search_client: Any | None = None,
    max_iterations: int | None = None,
):
    """Build and compile the LangGraph workflow.

    ``model`` must support ``bind_tools`` and ``invoke`` (e.g. ChatGroq). It may
    be None when the LLM is not configured; the graph then fails gracefully
    with a clear error event.
    """
    limit = max_iterations or settings.max_agent_iterations
    tool_bound_model = model.bind_tools(get_llm_tools()) if model is not None else None

    def analyze_node(state: AgentState) -> dict[str, Any]:
        task = state["task"]
        analysis_event = recorder.emit(
            type="analysis",
            message="Analyzing your research request.",
            status="running",
        )
        recorder.emit(
            event_id=analysis_event["event_id"],
            type="analysis",
            message="Request analyzed. Deciding which tools, if any, are needed.",
            status="completed",
            details={"task_length": len(task), "max_tool_calls": limit},
        )
        return {
            "messages": [
                SystemMessage(content=build_system_prompt(limit)),
                HumanMessage(content=task),
            ],
            "status": "running",
            "selected_tools": [],
            "tool_results": [],
            "sources": [],
            "iterations": 0,
            "limit_reached": False,
            "final_answer": None,
            "error": None,
        }

    def agent_node(state: AgentState) -> dict[str, Any]:
        if tool_bound_model is None:
            message = "The AI model is not configured. Add GROQ_API_KEY to backend/.env and restart the server."
            recorder.emit(type="error", message=message, status="failed")
            return {"status": "failed", "error": message}

        decision_event = recorder.emit(type="decision", message="Deciding the next step.", status="running")
        try:
            response = tool_bound_model.invoke(state["messages"])
        except Exception as exc:
            logger.exception("LLM invocation failed")
            message = friendly_llm_error(exc)
            recorder.emit(
                event_id=decision_event["event_id"],
                type="error",
                message=message,
                status="failed",
            )
            return {"status": "failed", "error": message}

        if not isinstance(response, AIMessage):
            response = AIMessage(content=extract_text(response))

        tool_calls = list(getattr(response, "tool_calls", None) or [])
        if tool_calls:
            names = [display_name_for(str(call.get("name") or "unknown")) for call in tool_calls]
            labels = ", ".join(names)
            message = f"Agent selected tool: {labels}." if len(names) == 1 else f"Agent selected tools: {labels}."
            recorder.emit(
                event_id=decision_event["event_id"],
                type="decision",
                message=message,
                status="completed",
                tool_name=str(tool_calls[0].get("name") or "") or None,
                details={"tools": [str(call.get("name") or "") for call in tool_calls]},
            )
        else:
            if not extract_text(response):
                message = "The AI model returned an empty response."
                recorder.emit(
                    event_id=decision_event["event_id"],
                    type="error",
                    message=message,
                    status="failed",
                )
                return {"status": "failed", "error": message}
            recorder.emit(
                event_id=decision_event["event_id"],
                type="decision",
                message="Information gathered. Preparing the final answer.",
                status="completed",
            )
        return {"messages": [response]}

    def tools_node(state: AgentState) -> dict[str, Any]:
        messages = state.get("messages") or []
        last_message = messages[-1] if messages else None
        tool_calls = list(getattr(last_message, "tool_calls", None) or [])

        iterations = int(state.get("iterations", 0))
        selected_tools = list(state.get("selected_tools", []))
        tool_results = list(state.get("tool_results", []))
        sources = list(state.get("sources", []))
        seen_urls = {source.get("url") for source in sources}
        new_messages: list[ToolMessage] = []

        for call in tool_calls:
            name = str(call.get("name") or "")
            raw_arguments = call.get("args")
            arguments = raw_arguments if isinstance(raw_arguments, dict) else {}
            call_id = str(call.get("id") or f"call_{uuid.uuid4().hex[:8]}")
            message_name = name if _SAFE_TOOL_NAME.match(name) else None
            display_name = display_name_for(name)

            if iterations >= limit:
                # The LLM asked for more calls than allowed: answer them as skipped so
                # the message history stays valid and the model knows no data exists.
                new_messages.append(
                    ToolMessage(
                        content=(
                            "SKIPPED: the maximum number of tool calls was reached before this call could run. "
                            "No data was returned. Do not claim this tool produced any result."
                        ),
                        tool_call_id=call_id,
                        name=message_name,
                    )
                )
                continue

            started = time.perf_counter()
            tool_event = recorder.emit(
                type="tool",
                message=tool_start_message(name, arguments),
                status="running",
                tool_name=name or "unknown",
                details={"tool_label": display_name},
            )
            iterations += 1
            selected_tools.append(name or "unknown")
            summarized_args = _summarize_arguments(arguments)

            try:
                result = execute_tool(name, arguments, settings=settings, search_client=search_client)
            except ToolError as exc:
                duration_ms = int((time.perf_counter() - started) * 1000)
                error_message = str(exc)
                logger.warning("Tool %s failed: %s", name, error_message)
                recorder.emit(
                    event_id=tool_event["event_id"],
                    type="tool",
                    message=error_message,
                    status="failed",
                    tool_name=name or "unknown",
                    details={
                        "tool_label": display_name,
                        "arguments": summarized_args,
                        "error": error_message,
                        "duration_ms": duration_ms,
                    },
                )
                output = (
                    f"TOOL ERROR: {error_message} No usable data was returned. "
                    "Do not invent the missing information; clearly explain the limitation to the user."
                )
                tool_results.append(
                    {
                        "tool": name or "unknown",
                        "arguments": summarized_args,
                        "status": "failed",
                        "error": error_message,
                        "duration_ms": duration_ms,
                    }
                )
            except Exception:
                duration_ms = int((time.perf_counter() - started) * 1000)
                logger.exception("Unexpected error while executing tool %s", name)
                error_message = f"{display_name} failed unexpectedly. The error has been logged on the server."
                recorder.emit(
                    event_id=tool_event["event_id"],
                    type="tool",
                    message=error_message,
                    status="failed",
                    tool_name=name or "unknown",
                    details={
                        "tool_label": display_name,
                        "arguments": summarized_args,
                        "error": error_message,
                        "duration_ms": duration_ms,
                    },
                )
                output = (
                    f"TOOL ERROR: {error_message} No usable data was returned. "
                    "Do not invent the missing information; clearly explain the limitation to the user."
                )
                tool_results.append(
                    {
                        "tool": name or "unknown",
                        "arguments": summarized_args,
                        "status": "failed",
                        "error": error_message,
                        "duration_ms": duration_ms,
                    }
                )
            else:
                duration_ms = int((time.perf_counter() - started) * 1000)
                for source in result.sources:
                    if source.url not in seen_urls:
                        seen_urls.add(source.url)
                        sources.append(source.model_dump())
                recorder.emit(
                    event_id=tool_event["event_id"],
                    type="tool",
                    message=result.summary,
                    status="completed",
                    tool_name=name or "unknown",
                    details={
                        "tool_label": display_name,
                        "arguments": summarized_args,
                        "summary": result.summary,
                        "duration_ms": duration_ms,
                    },
                )
                output = result.output
                tool_results.append(
                    {
                        "tool": name or "unknown",
                        "arguments": summarized_args,
                        "status": "completed",
                        "summary": result.summary,
                        "duration_ms": duration_ms,
                    }
                )

            new_messages.append(
                ToolMessage(content=output, tool_call_id=call_id, name=message_name)
            )

        return {
            "messages": new_messages,
            "iterations": iterations,
            "selected_tools": selected_tools,
            "tool_results": tool_results,
            "sources": sources,
            "limit_reached": iterations >= limit,
        }

    def route_after_agent(state: AgentState) -> Literal["tools", "finalize"]:
        if state.get("status") == "failed" or state.get("error"):
            return "finalize"
        messages = state.get("messages") or []
        last_message = messages[-1] if messages else None
        if last_message is not None and getattr(last_message, "tool_calls", None):
            return "tools"
        return "finalize"

    def route_after_tools(state: AgentState) -> Literal["agent", "finalize"]:
        if state.get("limit_reached") or state.get("status") == "failed" or state.get("error"):
            return "finalize"
        return "agent"

    def finalize_node(state: AgentState) -> dict[str, Any]:
        if state.get("status") == "failed" or state.get("error"):
            return {"status": "failed"}

        messages = list(state.get("messages") or [])
        last_message = messages[-1] if messages else None

        if state.get("limit_reached"):
            # Emit the limit notice before the final-answer step so event order matches reality.
            recorder.emit(
                type="limit_reached",
                message=(
                    f"Maximum of {limit} tool executions reached. "
                    "Preparing the final answer from the information gathered so far."
                ),
                status="completed",
                details={"max_tool_calls": limit},
            )

        final_event = recorder.emit(
            type="final_answer",
            message="Preparing your final report.",
            status="running",
        )

        if state.get("limit_reached"):
            if model is None:
                message = "The AI model is not configured. Add GROQ_API_KEY to backend/.env and restart the server."
                recorder.emit(event_id=final_event["event_id"], type="error", message=message, status="failed")
                return {"status": "failed", "error": message}
            try:
                synthesis_messages = messages + [HumanMessage(content=build_finalize_instruction(limit))]
                response = model.invoke(synthesis_messages)
                final_answer = extract_text(response)
            except Exception as exc:
                logger.exception("Final synthesis LLM call failed")
                message = friendly_llm_error(exc)
                recorder.emit(event_id=final_event["event_id"], type="error", message=message, status="failed")
                return {"status": "failed", "error": message}
        else:
            final_answer = extract_text(last_message) if last_message is not None else ""

        if not final_answer:
            message = "The AI model returned an empty final response."
            recorder.emit(event_id=final_event["event_id"], type="error", message=message, status="failed")
            return {"status": "failed", "error": message}

        recorder.emit(
            event_id=final_event["event_id"],
            type="final_answer",
            message="Final answer generated.",
            status="completed",
            details={"answer_length": len(final_answer)},
        )
        return {"status": "completed", "final_answer": final_answer, "error": None}

    workflow = StateGraph(AgentState)
    workflow.add_node("analyze", analyze_node)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tools_node)
    workflow.add_node("finalize", finalize_node)
    workflow.add_edge(START, "analyze")
    workflow.add_edge("analyze", "agent")
    workflow.add_conditional_edges(
        "agent", route_after_agent, {"tools": "tools", "finalize": "finalize"}
    )
    workflow.add_conditional_edges(
        "tools", route_after_tools, {"agent": "agent", "finalize": "finalize"}
    )
    workflow.add_edge("finalize", END)
    return workflow.compile()
