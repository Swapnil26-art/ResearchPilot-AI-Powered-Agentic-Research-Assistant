"""Tool registry: LLM-facing definitions and validated execution."""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.tools import calculator, text_analyzer, web_search
from app.tools.base import ToolExecutionResult, ToolValidationError

WEB_SEARCH_DESCRIPTION = (
    "Search the web with Tavily for current or external information. Use this when the task needs facts, "
    "comparisons, documentation details, news, prices, or anything you cannot verify from the user's message "
    "alone. Do not use it for pure arithmetic or for analyzing text the user already provided. "
    "Returns titles, URLs and snippets. Cite only URLs returned by this tool and never invent sources."
)

CALCULATOR_DESCRIPTION = (
    "Safely evaluate a mathematical expression. Use this for arithmetic, percentages, percentage change, "
    "growth rates and numeric comparisons instead of doing the math yourself. Supports + - * / // % **, "
    "parentheses and the functions percent_change(old, new), percent_of(percent, value), round(value, digits), "
    "abs(value), sqrt(value). Example: percent_change(450, 600) returns the percentage increase from 450 to 600."
)

TEXT_ANALYZER_DESCRIPTION = (
    "Analyze a block of text locally without any external API call. Use this when the user provides text "
    "(for example an article, paragraph, review or notes) and asks for a summary, key points, word or sentence "
    "counts, or important terms. Pass the text to analyze in the 'text' argument."
)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    display_name: str
    description: str
    args_schema: type[BaseModel]
    definition: dict[str, Any]


def _build_spec(name: str, display_name: str, description: str, args_schema: type[BaseModel]) -> ToolSpec:
    definition = {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": args_schema.model_json_schema(),
        },
    }
    return ToolSpec(
        name=name,
        display_name=display_name,
        description=description,
        args_schema=args_schema,
        definition=definition,
    )


TOOL_SPECS: dict[str, ToolSpec] = {
    "web_search": _build_spec("web_search", "Web Search", WEB_SEARCH_DESCRIPTION, web_search.WebSearchArgs),
    "calculator": _build_spec("calculator", "Calculator", CALCULATOR_DESCRIPTION, calculator.CalculatorArgs),
    "text_analyzer": _build_spec(
        "text_analyzer", "Text Analyzer", TEXT_ANALYZER_DESCRIPTION, text_analyzer.TextAnalyzerArgs
    ),
}


def get_llm_tools() -> list[dict[str, Any]]:
    """Tool definitions in OpenAI-compatible function-calling format."""
    return [spec.definition for spec in TOOL_SPECS.values()]


def display_name_for(name: str) -> str:
    spec = TOOL_SPECS.get(name)
    return spec.display_name if spec else name


def _format_validation_errors(exc: ValidationError) -> str:
    messages = []
    for error in exc.errors()[:3]:
        location = ".".join(str(part) for part in error.get("loc", ())) or "arguments"
        messages.append(f"{location}: {error.get('msg', 'invalid value')}")
    return "; ".join(messages)


def execute_tool(
    name: str,
    arguments: dict[str, Any] | None,
    *,
    settings: Settings,
    search_client: web_search.SearchClient | None = None,
) -> ToolExecutionResult:
    """Validate LLM-generated arguments against the tool schema, then execute the tool.

    Raises ToolValidationError / ToolConfigurationError / ToolError on failure.
    """
    spec = TOOL_SPECS.get(name)
    if spec is None:
        raise ToolValidationError(
            f"Unknown tool '{name}'. Available tools: {', '.join(TOOL_SPECS)}."
        )

    raw_arguments = dict(arguments or {})
    if name == "web_search" and "max_results" not in raw_arguments:
        # Respect the configured default when the model does not choose a count.
        raw_arguments["max_results"] = settings.max_search_results

    try:
        validated = spec.args_schema.model_validate(raw_arguments)
    except ValidationError as exc:
        raise ToolValidationError(
            f"Invalid arguments for {spec.display_name}: {_format_validation_errors(exc)}"
        ) from exc

    if name == "web_search":
        assert isinstance(validated, web_search.WebSearchArgs)
        return web_search.web_search(
            validated.query,
            validated.max_results,
            api_key=settings.tavily_api_key,
            client=search_client,
        )

    if name == "calculator":
        assert isinstance(validated, calculator.CalculatorArgs)
        return calculator.calculate(validated.expression)

    assert isinstance(validated, text_analyzer.TextAnalyzerArgs)
    return text_analyzer.analyze_text(validated.text)
