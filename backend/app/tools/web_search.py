"""Tavily-backed web search tool."""

from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.tools.base import SourceItem, ToolConfigurationError, ToolError, ToolExecutionResult

MAX_SNIPPET_LENGTH = 600


class WebSearchArgs(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        max_length=300,
        description="A focused web search query, for example 'LangGraph vs CrewAI features comparison'.",
    )
    max_results: int = Field(
        default=4,
        ge=1,
        le=5,
        description="How many results to return (1-5). Keep this small unless more sources are needed.",
    )


class SearchClient(Protocol):
    """Minimal interface of tavily.TavilyClient that the tool depends on."""

    def search(self, query: str, **kwargs: Any) -> dict[str, Any]: ...


def _build_client(api_key: str) -> SearchClient:
    try:
        from tavily import TavilyClient
    except ImportError as exc:  # pragma: no cover - dependency is pinned in requirements.txt
        raise ToolConfigurationError("Web search is unavailable because the Tavily SDK is not installed.") from exc
    try:
        return TavilyClient(api_key=api_key)
    except Exception as exc:
        raise ToolConfigurationError(
            "Web search could not be initialised. Check TAVILY_API_KEY and the Tavily SDK installation."
        ) from exc


def _parse_results(response: Any, max_results: int) -> list[SourceItem]:
    if not isinstance(response, dict):
        return []
    raw_results = response.get("results")
    if not isinstance(raw_results, list):
        return []

    sources: list[SourceItem] = []
    seen_urls: set[str] = set()
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen_urls:
            continue
        title = " ".join(str(item.get("title") or url).split())[:300]
        snippet = " ".join(str(item.get("content") or "").split())[:MAX_SNIPPET_LENGTH]
        sources.append(SourceItem(title=title or url, url=url, snippet=snippet or None))
        seen_urls.add(url)
        if len(sources) >= max_results:
            break
    return sources


def web_search(
    query: str,
    max_results: int = 4,
    *,
    api_key: str | None = None,
    client: SearchClient | None = None,
) -> ToolExecutionResult:
    """Search the web with Tavily and return titled results with URLs.

    Raises ToolConfigurationError when no API key/client is available and
    ToolError when the external request fails. Never fabricates results.
    """
    cleaned_query = (query or "").strip()
    if len(cleaned_query) < 2:
        raise ToolError("The web search query must be at least 2 characters long.")

    active_client = client
    if active_client is None:
        if not api_key:
            raise ToolConfigurationError(
                "Web search is unavailable because TAVILY_API_KEY is not configured. "
                "Add it to backend/.env and restart the server."
            )
        active_client = _build_client(api_key)

    try:
        response = active_client.search(
            query=cleaned_query,
            max_results=max_results,
            search_depth="basic",
        )
    except Exception as exc:
        # Log the underlying cause on the server, but keep the LLM/user message clean.
        from app.utils.logging import get_logger

        get_logger(__name__).warning("Tavily search request failed: %s", type(exc).__name__)
        raise ToolError(
            "The web search request failed. Tavily may be temporarily unavailable or the API key may be invalid."
        ) from exc

    sources = _parse_results(response, max_results)
    if not sources:
        return ToolExecutionResult(
            output=(
                f'Web search for "{cleaned_query}" returned no results. '
                "Do not invent search results or URLs; tell the user that no results were found."
            ),
            summary="No results found.",
            metadata={"query": cleaned_query, "result_count": 0},
        )

    lines = [f'Web search results for "{cleaned_query}" ({len(sources)} results):', ""]
    for index, source in enumerate(sources, start=1):
        lines.append(f"{index}. {source.title}")
        lines.append(f"   URL: {source.url}")
        lines.append(f"   Snippet: {source.snippet or 'No snippet available.'}")
    lines.append("")
    lines.append("Cite only these URLs when referring to web information. Do not modify or invent URLs.")

    return ToolExecutionResult(
        output="\n".join(lines),
        summary=f"Found {len(sources)} result{'s' if len(sources) != 1 else ''}.",
        sources=sources,
        metadata={"query": cleaned_query, "result_count": len(sources)},
    )
