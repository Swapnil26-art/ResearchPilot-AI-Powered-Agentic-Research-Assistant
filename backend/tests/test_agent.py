"""Agent graph tests using a scripted LLM and a fake search client.

No real Groq or Tavily API calls are made: the real LangGraph workflow, tool
registry, calculator, text analyzer and web search tool logic all execute, but
the LLM responses are scripted and the Tavily client is replaced by a fake.
"""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.agents.graph import EventRecorder, extract_text, friendly_llm_error
from app.agents.research_agent import AgentRunResult, run_research_agent
from app.config import Settings


class ScriptedLLM:
    """Deterministic stand-in for ChatGroq.

    Each script item is either an AIMessage to return or an Exception to raise.
    ``bind_tools`` returns a bound view sharing the same script queue, mirroring
    how the real chat model behaves.
    """

    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    def bind_tools(self, tools: list[Any], **_: Any) -> "BoundScriptedLLM":
        return BoundScriptedLLM(self, tools)

    def invoke(self, messages: list[Any], **_: Any) -> AIMessage:
        return self._next(messages, None)

    def _next(self, messages: list[Any], tools: list[Any] | None) -> AIMessage:
        self.calls.append({"messages": list(messages), "tools": tools})
        if not self.script:
            raise AssertionError("ScriptedLLM ran out of scripted responses")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    @property
    def bound_calls(self) -> list[dict[str, Any]]:
        return [call for call in self.calls if call["tools"] is not None]

    @property
    def unbound_calls(self) -> list[dict[str, Any]]:
        return [call for call in self.calls if call["tools"] is None]


class BoundScriptedLLM:
    def __init__(self, parent: ScriptedLLM, tools: list[Any]) -> None:
        self.parent = parent
        self.tools = tools

    def invoke(self, messages: list[Any], **kwargs: Any) -> AIMessage:
        return self.parent._next(messages, self.tools)


class FakeSearchClient:
    def __init__(self, results: list[dict[str, str]] | None = None, error: Exception | None = None) -> None:
        self.results = results if results is not None else []
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def search(self, query: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"query": query, **kwargs})
        if self.error is not None:
            raise self.error
        limit = kwargs.get("max_results", len(self.results))
        return {"query": query, "results": self.results[:limit]}


SEARCH_RESULTS = [
    {
        "title": "LangGraph documentation",
        "url": "https://langchain-ai.github.io/langgraph/",
        "content": "LangGraph is a low-level orchestration framework for stateful agents.",
    },
    {
        "title": "CrewAI documentation",
        "url": "https://docs.crewai.com/",
        "content": "CrewAI is a framework for orchestrating role-playing autonomous AI agents.",
    },
    {
        "title": "LangGraph vs CrewAI comparison",
        "url": "https://example.com/langgraph-vs-crewai",
        "content": "A practical comparison of control, observability and ease of use.",
    },
]


def ai(content: str) -> AIMessage:
    return AIMessage(content=content)


def tool_call(name: str, arguments: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": arguments, "id": call_id, "type": "tool_call"}],
    )


def tool_calls(*calls: tuple[str, dict[str, Any], str]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": arguments, "id": call_id, "type": "tool_call"}
            for name, arguments, call_id in calls
        ],
    )


@pytest.fixture
def agent_settings(settings_no_keys: Settings) -> Settings:
    return settings_no_keys


# ---------------------------------------------------------------------------
# Tool selection and final response
# ---------------------------------------------------------------------------


def test_calculator_tool_selection(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_call("calculator", {"expression": "percent_change(450, 600)"}),
            ai("The percentage increase from 450 to 600 is **33.33%**."),
        ]
    )
    live_events: list[dict[str, Any]] = []

    result = run_research_agent(
        "Calculate the percentage increase from 450 to 600.",
        llm=llm,
        settings=agent_settings,
        event_callback=live_events.append,
    )

    assert isinstance(result, AgentRunResult)
    assert result.status == "completed"
    assert result.error is None
    assert result.iterations == 1
    assert result.selected_tools == ["calculator"]
    assert result.final_answer == "The percentage increase from 450 to 600 is **33.33%**."
    assert result.sources == []

    # The LLM received the tool schemas and the system/user messages.
    assert len(llm.bound_calls) == 2
    assert llm.unbound_calls == []
    first_call = llm.bound_calls[0]
    bound_names = {tool["function"]["name"] for tool in first_call["tools"]}
    assert bound_names == {"web_search", "calculator", "text_analyzer"}
    assert isinstance(first_call["messages"][0], SystemMessage)
    assert isinstance(first_call["messages"][1], HumanMessage)
    assert first_call["messages"][1].content == "Calculate the percentage increase from 450 to 600."

    # The tool observation was handed back to the model before the final answer.
    second_call_messages = llm.bound_calls[1]["messages"]
    tool_messages = [message for message in second_call_messages if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].tool_call_id == "call_1"
    assert tool_messages[0].name == "calculator"
    assert "Result: 33.333333" in tool_messages[0].content

    # Execution events describe the real steps (and final events replace running ones).
    event_types = [event["type"] for event in result.events]
    assert event_types == ["analysis", "decision", "tool", "decision", "final_answer"]
    assert all(event["status"] == "completed" for event in result.events)
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["tool_name"] == "calculator"
    assert "Result: 33.333333" in tool_event["message"]
    assert tool_event["details"]["tool_label"] == "Calculator"
    assert tool_event["details"]["arguments"] == {"expression": "percent_change(450, 600)"}
    assert isinstance(tool_event["details"]["duration_ms"], int)

    # Live callbacks first saw the tool running, then completed with the same event id.
    running_tool_ids = [
        event["event_id"] for event in live_events if event["type"] == "tool" and event["status"] == "running"
    ]
    completed_tool_ids = [
        event["event_id"] for event in live_events if event["type"] == "tool" and event["status"] == "completed"
    ]
    assert len(running_tool_ids) == 1
    assert running_tool_ids == completed_tool_ids

    # Events are JSON serializable for storage.
    json.dumps(result.events)


def test_web_search_tool_selection_and_sources(agent_settings: Settings) -> None:
    search_client = FakeSearchClient(SEARCH_RESULTS)
    llm = ScriptedLLM(
        [
            tool_call(
                "web_search",
                {"query": "LangGraph vs CrewAI comparison", "max_results": 2},
                "search_1",
            ),
            ai(
                "## LangGraph vs CrewAI\n\nLangGraph offers low-level control while CrewAI focuses on "
                "role-based crews ([LangGraph docs](https://langchain-ai.github.io/langgraph/))."
            ),
        ]
    )

    result = run_research_agent(
        "Research the differences between LangGraph and CrewAI.",
        llm=llm,
        settings=agent_settings,
        search_client=search_client,
    )

    assert result.status == "completed"
    assert result.iterations == 1
    assert result.selected_tools == ["web_search"]
    assert search_client.calls == [
        {"query": "LangGraph vs CrewAI comparison", "max_results": 2, "search_depth": "basic"}
    ]
    assert [source["url"] for source in result.sources] == [
        "https://langchain-ai.github.io/langgraph/",
        "https://docs.crewai.com/",
    ]
    assert result.sources[0]["title"] == "LangGraph documentation"
    assert result.sources[0]["snippet"].startswith("LangGraph is a low-level")

    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "completed"
    assert tool_event["message"] == "Found 2 results."
    assert tool_event["details"]["arguments"] == {
        "query": "LangGraph vs CrewAI comparison",
        "max_results": 2,
    }

    # URLs from the search were provided to the model.
    tool_message = next(m for m in llm.bound_calls[1]["messages"] if isinstance(m, ToolMessage))
    assert "https://langchain-ai.github.io/langgraph/" in tool_message.content
    assert "https://docs.crewai.com/" in tool_message.content


def test_direct_answer_without_tools(agent_settings: Settings) -> None:
    search_client = FakeSearchClient(SEARCH_RESULTS)
    llm = ScriptedLLM([ai("An agent is a system that decides which actions to take to reach a goal.")])

    result = run_research_agent(
        "In one sentence, what is an AI agent?",
        llm=llm,
        settings=agent_settings,
        search_client=search_client,
    )

    assert result.status == "completed"
    assert result.iterations == 0
    assert result.selected_tools == []
    assert result.sources == []
    assert result.final_answer.startswith("An agent is a system")
    assert search_client.calls == []  # the agent decided no search was needed
    assert [event["type"] for event in result.events] == ["analysis", "decision", "final_answer"]
    assert len(llm.bound_calls) == 1
    assert llm.unbound_calls == []


def test_multiple_tools_in_one_task(agent_settings: Settings) -> None:
    search_client = FakeSearchClient(SEARCH_RESULTS)
    llm = ScriptedLLM(
        [
            tool_call("web_search", {"query": "LangGraph framework features"}, "call_search"),
            tool_call("calculator", {"expression": "percent_change(450, 600)"}, "call_calc"),
            ai("Combined report with sources and the 33.33% calculation."),
        ]
    )

    result = run_research_agent(
        "Research LangGraph and calculate the percentage increase from 450 to 600.",
        llm=llm,
        settings=agent_settings,
        search_client=search_client,
    )

    assert result.status == "completed"
    assert result.iterations == 2
    assert result.selected_tools == ["web_search", "calculator"]
    assert len(result.sources) == 3  # the fake search client returns three results
    assert [entry["status"] for entry in result.tool_results] == ["completed", "completed"]
    assert result.tool_results[0]["tool"] == "web_search"
    assert result.tool_results[1]["summary"] == "Result: 33.333333"
    assert len(llm.bound_calls) == 3
    assert result.final_answer == "Combined report with sources and the 33.33% calculation."

    # The calculator decision was made after observing the web search result.
    third_call_messages = llm.bound_calls[2]["messages"]
    tool_message_ids = [m.tool_call_id for m in third_call_messages if isinstance(m, ToolMessage)]
    assert tool_message_ids == ["call_search", "call_calc"]
    tool_events = [event for event in result.events if event["type"] == "tool"]
    assert [event["tool_name"] for event in tool_events] == ["web_search", "calculator"]
    assert all(event["status"] == "completed" for event in tool_events)


def test_text_analyzer_tool_selection(agent_settings: Settings) -> None:
    text = (
        "LangGraph models agent workflows as stateful graphs. It provides checkpointing and "
        "human-in-the-loop approval. LangGraph gives teams fine-grained control over agent state. "
        "Small teams often value observability and predictable execution when building agents."
    )
    llm = ScriptedLLM(
        [
            tool_call("text_analyzer", {"text": text}, "call_text"),
            ai("Key points: stateful graphs, checkpointing, fine-grained control; 39 words, 4 sentences."),
        ]
    )

    result = run_research_agent(
        f"Analyze this text and extract the important points: {text}",
        llm=llm,
        settings=agent_settings,
    )

    assert result.status == "completed"
    assert result.iterations == 1
    assert result.selected_tools == ["text_analyzer"]
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "completed"
    assert "words" in tool_event["message"]
    assert "sentences" in tool_event["message"]
    assert "key points extracted." in tool_event["message"]
    # Long input text is summarized in the event instead of being stored in full.
    stored_argument = tool_event["details"]["arguments"]["text"]
    assert stored_argument["length"] == len(text)
    assert len(stored_argument["preview"]) <= 121
    tool_message = next(m for m in llm.bound_calls[1]["messages"] if isinstance(m, ToolMessage))
    assert "Local text analysis" in tool_message.content
    assert "Key points:" in tool_message.content


# ---------------------------------------------------------------------------
# Failure handling
# ---------------------------------------------------------------------------


def test_web_search_failure_is_reported_and_agent_continues(agent_settings: Settings) -> None:
    search_client = FakeSearchClient(error=RuntimeError("upstream secret detail"))
    llm = ScriptedLLM(
        [
            tool_call("web_search", {"query": "current AI API prices"}),
            ai("I could not search the web right now, so I cannot verify current prices."),
        ]
    )

    result = run_research_agent(
        "Research the current prices of three AI API providers.",
        llm=llm,
        settings=agent_settings,
        search_client=search_client,
    )

    assert result.status == "completed"
    assert result.error is None
    assert result.iterations == 1
    assert result.tool_results[0]["status"] == "failed"
    assert result.sources == []

    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "failed"
    assert "web search request failed" in tool_event["message"].lower()
    assert "upstream secret detail" not in tool_event["message"]
    assert "upstream secret detail" not in json.dumps(result.events)

    # The LLM was told the tool failed and that it must not invent data.
    tool_message = next(m for m in llm.bound_calls[1]["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content.startswith("TOOL ERROR:")
    assert "Do not invent" in tool_message.content
    assert "upstream secret detail" not in tool_message.content
    assert "cannot verify current prices" in result.final_answer


def test_web_search_without_api_key_fails_but_agent_still_answers(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_call("web_search", {"query": "LangGraph vs CrewAI"}),
            ai("Web search is unavailable because the Tavily API key is not configured, so I cannot cite sources."),
        ]
    )

    result = run_research_agent(
        "Research LangGraph vs CrewAI.",
        llm=llm,
        settings=agent_settings,
        search_client=None,
    )

    assert result.status == "completed"
    assert result.selected_tools == ["web_search"]
    assert result.sources == []
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "failed"
    assert "TAVILY_API_KEY" in tool_event["message"]
    assert "Web search is unavailable" in result.final_answer


def test_unsafe_calculator_arguments_are_rejected_safely(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_call("calculator", {"expression": "__import__('os').system('echo pwned')"}),
            ai("That calculation could not be performed."),
        ]
    )

    result = run_research_agent("Calculate this.", llm=llm, settings=agent_settings)

    assert result.status == "completed"
    assert result.iterations == 1
    assert result.tool_results[0]["status"] == "failed"
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "failed"
    assert "not allowed" in tool_event["message"].lower()
    tool_message = next(m for m in llm.bound_calls[1]["messages"] if isinstance(m, ToolMessage))
    assert "TOOL ERROR:" in tool_message.content
    assert result.final_answer == "That calculation could not be performed."


def test_missing_tool_arguments_are_rejected_with_validation_error(agent_settings: Settings) -> None:
    llm = ScriptedLLM([tool_call("calculator", {}), ai("The calculator arguments were invalid.")])

    result = run_research_agent("Calculate something.", llm=llm, settings=agent_settings)

    assert result.status == "completed"
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "failed"
    assert "Invalid arguments for Calculator" in tool_event["message"]
    assert "expression" in tool_event["message"]


def test_unknown_tool_name_is_rejected(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_call("database_query", {"sql": "DROP TABLE research_history"}),
            ai("The requested tool is not available."),
        ]
    )

    result = run_research_agent("Query the database.", llm=llm, settings=agent_settings)

    assert result.status == "completed"
    assert result.tool_results[0]["status"] == "failed"
    tool_event = next(event for event in result.events if event["type"] == "tool")
    assert tool_event["status"] == "failed"
    assert "Unknown tool 'database_query'" in tool_event["message"]


def test_max_iterations_stops_agent_and_synthesizes_final_answer(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_call("calculator", {"expression": "1 + 1"}, "call_1"),
            tool_call("calculator", {"expression": "2 + 2"}, "call_2"),
            # After the second tool call the limit is reached, so the next unbound
            # model call is the forced final synthesis (not another tool decision).
            ai("Best-effort final answer after reaching the limit."),
        ]
    )

    result = run_research_agent(
        "Keep calculating until told to stop.",
        llm=llm,
        settings=agent_settings,
        max_iterations=2,
    )

    assert result.status == "completed"
    assert result.iterations == 2
    assert len(result.selected_tools) == 2
    assert result.final_answer == "Best-effort final answer after reaching the limit."
    assert len(llm.bound_calls) == 2  # the agent was never asked for a third tool decision
    assert len(llm.unbound_calls) == 1
    synthesis_messages = llm.unbound_calls[0]["messages"]
    assert isinstance(synthesis_messages[-1], HumanMessage)
    assert "maximum of 2 tool calls" in synthesis_messages[-1].content

    limit_events = [event for event in result.events if event["type"] == "limit_reached"]
    assert len(limit_events) == 1
    assert limit_events[0]["status"] == "completed"
    assert "Maximum of 2 tool executions reached" in limit_events[0]["message"]
    assert result.events[-1]["type"] == "final_answer"
    assert result.events[-1]["status"] == "completed"


def test_tool_calls_beyond_limit_in_same_turn_are_skipped(agent_settings: Settings) -> None:
    llm = ScriptedLLM(
        [
            tool_calls(
                ("calculator", {"expression": "1 + 1"}, "p1"),
                ("calculator", {"expression": "2 + 2"}, "p2"),
                ("calculator", {"expression": "3 + 3"}, "p3"),
            ),
            ai("Final answer using the two available calculations."),
        ]
    )

    result = run_research_agent(
        "Run three calculations.",
        llm=llm,
        settings=agent_settings,
        max_iterations=2,
    )

    assert result.status == "completed"
    assert result.iterations == 2
    assert len(result.tool_results) == 2
    assert result.final_answer == "Final answer using the two available calculations."
    assert len(llm.bound_calls) == 1
    assert len(llm.unbound_calls) == 1

    # Every tool call id received a ToolMessage; the skipped one explicitly says so.
    synthesis_messages = llm.unbound_calls[0]["messages"]
    skipped = [m for m in synthesis_messages if isinstance(m, ToolMessage) and m.tool_call_id == "p3"]
    assert len(skipped) == 1
    assert skipped[0].content.startswith("SKIPPED:")
    tool_events = [event for event in result.events if event["type"] == "tool"]
    assert len(tool_events) == 2
    assert all(event["status"] == "completed" for event in tool_events)


def test_llm_failure_produces_friendly_error(agent_settings: Settings) -> None:
    llm = ScriptedLLM([RuntimeError("secret internal provider detail")])

    result = run_research_agent("Research something.", llm=llm, settings=agent_settings)

    assert result.status == "failed"
    assert result.final_answer is None
    assert result.error
    assert "secret internal" not in result.error
    assert "secret internal" not in json.dumps(result.events)
    error_events = [event for event in result.events if event["type"] == "error"]
    assert len(error_events) == 1
    assert error_events[0]["status"] == "failed"
    assert error_events[0]["message"] == result.error


def test_final_synthesis_failure_marks_run_failed(agent_settings: Settings) -> None:
    class FakeTimeoutError(Exception):
        pass

    llm = ScriptedLLM(
        [
            tool_call("calculator", {"expression": "1 + 1"}, "call_1"),
            tool_call("calculator", {"expression": "2 + 2"}, "call_2"),
            FakeTimeoutError("request timed out"),
        ]
    )

    result = run_research_agent(
        "Keep calculating.",
        llm=llm,
        settings=agent_settings,
        max_iterations=2,
    )

    assert result.status == "failed"
    assert result.final_answer is None
    assert "timed out" in result.error.lower()
    assert result.iterations == 2
    assert [event["type"] for event in result.events][-2:] == ["limit_reached", "error"]
    assert result.events[-1]["status"] == "failed"


def test_missing_groq_key_fails_gracefully(agent_settings: Settings) -> None:
    result = run_research_agent("Research LangGraph and CrewAI.", settings=agent_settings)

    assert result.status == "failed"
    assert result.final_answer is None
    assert result.iterations == 0
    assert result.error is not None
    assert "GROQ_API_KEY" in result.error
    assert [event["type"] for event in result.events] == ["analysis", "error"]
    assert result.events[0]["status"] == "completed"
    assert result.events[-1]["status"] == "failed"


def test_empty_llm_response_is_treated_as_failure(agent_settings: Settings) -> None:
    llm = ScriptedLLM([ai("   ")])

    result = run_research_agent("Research something.", llm=llm, settings=agent_settings)

    assert result.status == "failed"
    assert result.error == "The AI model returned an empty response."


def test_think_blocks_are_stripped_from_final_answer(agent_settings: Settings) -> None:
    open_tag, close_tag = chr(60) + "think" + chr(62), chr(60) + "/think" + chr(62)
    llm = ScriptedLLM([ai(f"{open_tag}private reasoning{close_tag}\nVisible answer.")])

    result = run_research_agent("Explain something.", llm=llm, settings=agent_settings)

    assert result.status == "completed"
    assert result.final_answer == "Visible answer."
    assert "private reasoning" not in json.dumps(result.events)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def test_friendly_llm_error_mapping() -> None:
    class RateLimitError(Exception):
        pass

    class AuthenticationError(Exception):
        pass

    class APITimeoutError(Exception):
        pass

    class APIConnectionError(Exception):
        pass

    assert "rate limit" in friendly_llm_error(RateLimitError("429")).lower()
    assert "rejected the API key" in friendly_llm_error(AuthenticationError("401"))
    assert "timed out" in friendly_llm_error(APITimeoutError("slow")).lower()
    assert "could not connect" in friendly_llm_error(APIConnectionError("offline")).lower()
    generic = friendly_llm_error(ValueError("raw provider detail that should not leak"))
    assert "raw provider detail" not in generic
    assert "model request failed" in generic.lower()


def test_extract_text_handles_structured_content() -> None:
    assert extract_text(AIMessage(content=[{"type": "text", "text": "Part one."}, {"type": "text", "text": "Part two."}])) == (
        "Part one.\nPart two."
    )
    assert extract_text(SimpleNamespace(content=None)) == ""
    assert extract_text(SimpleNamespace(content=[{"type": "image", "data": "..."}, "plain"])) == "plain"
    assert extract_text(SimpleNamespace(content=None)) == ""


def test_event_recorder_replaces_events_by_id() -> None:
    received: list[dict[str, Any]] = []
    recorder = EventRecorder(received.append)

    first = recorder.emit(type="tool", message="Running.", status="running", tool_name="calculator")
    recorder.emit(
        event_id=first["event_id"],
        type="tool",
        message="Done.",
        status="completed",
        tool_name="calculator",
    )

    assert len(recorder.events) == 1
    assert recorder.events[0]["status"] == "completed"
    assert recorder.events[0]["message"] == "Done."
    assert [event["status"] for event in received] == ["running", "completed"]
    assert received[0]["event_id"] == received[1]["event_id"]
