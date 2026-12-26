"""Tests for the text analyzer, web search and tool registry."""

import re
from typing import Any

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.tools.base import ToolConfigurationError, ToolError, ToolValidationError
from app.tools.registry import (
    TOOL_SPECS,
    display_name_for,
    execute_tool,
    get_llm_tools,
)
from app.tools.text_analyzer import TextAnalyzerArgs, TextAnalysisError, analyze_text
from app.tools.web_search import WebSearchArgs, web_search

SAMPLE_TEXT = (
    "Agentic AI systems plan and execute tasks using external tools. "
    "LangGraph models agent workflows as stateful graphs and gives developers fine-grained control. "
    "CrewAI focuses on role-based multi-agent collaboration and rapid prototyping. "
    "LangGraph provides durable execution, checkpointing and human-in-the-loop approval. "
    "CrewAI provides a simpler API for building crews of specialised agents. "
    "For small projects, the choice depends on how much control and observability the team needs. "
    "Both frameworks support tool calling with large language models."
)


# ---------------------------------------------------------------------------
# Text analyzer
# ---------------------------------------------------------------------------


def test_text_analyzer_returns_statistics_terms_and_key_points() -> None:
    result = analyze_text(SAMPLE_TEXT)

    assert result.metadata["sentence_count"] == 7
    assert result.metadata["word_count"] == len(
        re.findall(r"[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*", SAMPLE_TEXT)
    )
    assert result.metadata["word_count"] > 60
    assert 1 <= len(result.metadata["key_points"]) <= 4
    assert result.metadata["character_count"] == len(SAMPLE_TEXT)

    terms = [item["term"] for item in result.metadata["important_terms"]]
    assert "langgraph" in terms
    assert "crewai" in terms
    assert "the" not in terms  # stop words are excluded

    assert "Words:" in result.output
    assert "Sentences: 7" in result.output
    assert "Important terms:" in result.output
    assert "Key points:" in result.output
    for point in result.metadata["key_points"]:
        assert point in result.output
    assert "words" in result.summary and "sentences" in result.summary and "key points" in result.summary


def test_text_analyzer_keeps_key_points_in_original_order() -> None:
    result = analyze_text(SAMPLE_TEXT)
    points = result.metadata["key_points"]
    indices = [SAMPLE_TEXT.index(point.rstrip("\u2026")) for point in points]
    assert indices == sorted(indices)


def test_text_analyzer_works_without_api_keys(settings_no_keys: Settings) -> None:
    result = execute_tool("text_analyzer", {"text": SAMPLE_TEXT}, settings=settings_no_keys)
    assert "Local text analysis" in result.output


def test_text_analyzer_handles_long_sentences() -> None:
    long_sentence = "Agents use tools. " + ("LangGraph " * 60).strip() + "."
    result = analyze_text(long_sentence)
    for point in result.metadata["key_points"]:
        assert len(point) <= 240


def test_text_analyzer_rejects_text_without_words() -> None:
    with pytest.raises(TextAnalysisError):
        analyze_text("!!! ??? ...")


def test_text_analyzer_rejects_empty_text() -> None:
    with pytest.raises(TextAnalysisError):
        analyze_text("   ")


def test_text_analyzer_args_schema() -> None:
    with pytest.raises(ValidationError):
        TextAnalyzerArgs(text="short")
    with pytest.raises(ValidationError):
        TextAnalyzerArgs(text="word " * 5000)
    with pytest.raises(ValidationError):
        TextAnalyzerArgs()  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# Web search
# ---------------------------------------------------------------------------


class FakeTavilyClient:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def search(self, query: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"query": query, **kwargs})
        if self.error is not None:
            raise self.error
        return self.response


def _tavily_response(count: int = 3) -> dict[str, Any]:
    return {
        "query": "langgraph",
        "results": [
            {
                "title": f"Result {index}",
                "url": f"https://example.com/article-{index}",
                "content": f"Snippet content for result {index}.",
                "score": 0.9 - index * 0.1,
            }
            for index in range(count)
        ],
    }


def test_web_search_returns_titles_urls_and_snippets() -> None:
    client = FakeTavilyClient(_tavily_response(3))
    result = web_search("LangGraph vs CrewAI", 2, client=client)  # type: ignore[arg-type]

    assert result.summary == "Found 2 results."
    assert [source.url for source in result.sources] == [
        "https://example.com/article-0",
        "https://example.com/article-1",
    ]
    assert result.sources[0].title == "Result 0"
    assert result.sources[0].snippet == "Snippet content for result 0."
    assert "https://example.com/article-0" in result.output
    assert "https://example.com/article-2" not in result.output
    assert result.metadata == {"query": "LangGraph vs CrewAI", "result_count": 2}
    assert client.calls == [
        {"query": "LangGraph vs CrewAI", "max_results": 2, "search_depth": "basic"}
    ]


def test_web_search_filters_invalid_and_duplicate_urls() -> None:
    client = FakeTavilyClient(
        {
            "results": [
                {"title": "Bad scheme", "url": "javascript:alert(1)", "content": "x"},
                {"title": "Valid", "url": "https://example.com/ok", "content": "Good content"},
                {"title": "Duplicate", "url": "https://example.com/ok", "content": "Again"},
                {"title": "", "url": "https://example.com/second", "content": ""},
                "not-a-dict",
            ]
        }
    )
    result = web_search("query", 4, client=client)  # type: ignore[arg-type]
    assert [source.url for source in result.sources] == [
        "https://example.com/ok",
        "https://example.com/second",
    ]
    assert result.sources[1].title == "https://example.com/second"
    assert result.sources[1].snippet is None


def test_web_search_empty_results_does_not_fabricate_sources() -> None:
    client = FakeTavilyClient({"results": []})
    result = web_search("very obscure query", 4, client=client)  # type: ignore[arg-type]
    assert result.sources == []
    assert result.summary == "No results found."
    assert result.metadata["result_count"] == 0
    assert "Do not invent search results" in result.output


def test_web_search_unexpected_response_shape_is_empty() -> None:
    client = FakeTavilyClient({"unexpected": "payload"})
    result = web_search("query", 4, client=client)  # type: ignore[arg-type]
    assert result.sources == []


def test_web_search_api_failure_is_wrapped_without_leaking_details() -> None:
    client = FakeTavilyClient(error=RuntimeError("upstream secret detail tvly-secret"))
    with pytest.raises(ToolError) as exc_info:
        web_search("query", 4, client=client)  # type: ignore[arg-type]
    message = str(exc_info.value)
    assert "web search request failed" in message.lower()
    assert "secret" not in message.lower()


def test_web_search_missing_api_key_is_reported_clearly() -> None:
    with pytest.raises(ToolConfigurationError, match="TAVILY_API_KEY"):
        web_search("query", 4, api_key=None)


def test_web_search_requires_a_meaningful_query() -> None:
    client = FakeTavilyClient(_tavily_response(1))
    with pytest.raises(ToolError):
        web_search(" ", 4, client=client)  # type: ignore[arg-type]


def test_web_search_args_schema() -> None:
    with pytest.raises(ValidationError):
        WebSearchArgs(query="x")
    with pytest.raises(ValidationError):
        WebSearchArgs(query="x" * 301)
    with pytest.raises(ValidationError):
        WebSearchArgs(query="valid query", max_results=6)
    with pytest.raises(ValidationError):
        WebSearchArgs(query="valid query", max_results=0)


def test_registry_uses_configured_default_result_count(
    settings_no_keys: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeTavilyClient(_tavily_response(5))
    settings = settings_no_keys.model_copy(update={"tavily_api_key": "tvly-test-key", "max_search_results": 2})
    # Passing the fake client bypasses client construction, but the API key is
    # still required for the registry to treat web search as configured.
    monkeypatch.setattr("app.tools.web_search._build_client", lambda api_key: client)
    result = execute_tool("web_search", {"query": "langgraph"}, settings=settings)
    assert client.calls[0]["max_results"] == 2
    assert len(result.sources) == 2


def test_registry_web_search_without_key_raises_configuration_error(settings_no_keys: Settings) -> None:
    with pytest.raises(ToolConfigurationError, match="TAVILY_API_KEY"):
        execute_tool("web_search", {"query": "langgraph"}, settings=settings_no_keys)


def test_registry_rejects_unknown_tool(settings_no_keys: Settings) -> None:
    with pytest.raises(ToolValidationError, match="Unknown tool 'shell'"):
        execute_tool("shell", {"command": "rm -rf /"}, settings=settings_no_keys)


def test_registry_rejects_invalid_web_search_arguments(settings_no_keys: Settings) -> None:
    with pytest.raises(ToolValidationError, match="Invalid arguments for Web Search"):
        execute_tool("web_search", {"query": "x"}, settings=settings_no_keys)


def test_registry_exposes_three_tools_to_the_llm() -> None:
    definitions = get_llm_tools()
    names = [item["function"]["name"] for item in definitions]
    assert names == ["web_search", "calculator", "text_analyzer"]
    assert set(TOOL_SPECS) == {"web_search", "calculator", "text_analyzer"}
    for definition in definitions:
        assert definition["type"] == "function"
        assert definition["function"]["description"]
        assert definition["function"]["parameters"]["type"] == "object"
        assert definition["function"]["parameters"]["properties"]
    assert display_name_for("calculator") == "Calculator"
    assert display_name_for("custom") == "custom"
