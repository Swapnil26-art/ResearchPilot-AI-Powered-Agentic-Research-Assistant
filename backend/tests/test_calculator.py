"""Unit tests for the safe calculator tool."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.tools.base import ToolValidationError
from app.tools.calculator import (
    CalculatorArgs,
    CalculatorError,
    calculate,
    evaluate_expression,
    format_number,
)
from app.tools.registry import execute_tool


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2 + 3", 5),
        ("10 - 4.5", 5.5),
        ("6 * 7", 42),
        ("3 / 4", 0.75),
        ("(2 + 3) * 4", 20),
        ("-5 + 2", -3),
        ("+7 - 2", 5),
        ("2 ** 10", 1024),
        ("17 % 5", 2),
        ("17 // 5", 3),
        ("2 + 3 * 4", 14),
    ],
)
def test_basic_arithmetic(expression: str, expected: float) -> None:
    assert evaluate_expression(expression) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("percent_change(450, 600)", 100 / 3),
        ("percent_change(600, 450)", -25.0),
        ("percent_change(100, 50)", -50.0),
        ("percent_of(15, 200)", 30.0),
        ("percent_of(12.5, 80)", 10.0),
        ("round(33.333333, 2)", 33.33),
        ("round(2.5)", 2.0),
        ("sqrt(81)", 9.0),
        ("abs(-7)", 7.0),
        ("round(percent_change(450, 600), 2)", 33.33),
    ],
)
def test_percentage_and_helper_functions(expression: str, expected: float) -> None:
    assert evaluate_expression(expression) == pytest.approx(expected)


def test_calculate_returns_readable_result() -> None:
    result = calculate("percent_change(450, 600)")
    assert result.summary == "Result: 33.333333"
    assert "Expression: percent_change(450, 600)" in result.output
    assert "Result: 33.333333" in result.output
    assert result.metadata["result"] == pytest.approx(100 / 3)


def test_format_number_avoids_float_noise() -> None:
    assert format_number(100 / 3) == "33.333333"
    assert format_number(5.0) == "5"
    assert format_number(-0.0) == "0"
    assert format_number(0.5) == "0.5"
    assert format_number(30.0) == "30"
    assert format_number(1e-5) == "1e-05"


@pytest.mark.parametrize("expression", ["10 / 0", "5 // 0", "5 % 0", "1 / (3 - 3)", "2 ** -1000000"])
def test_division_by_zero_is_reported(expression: str) -> None:
    with pytest.raises(CalculatorError):
        evaluate_expression(expression)


def test_division_by_zero_message() -> None:
    with pytest.raises(CalculatorError, match="Division by zero"):
        calculate("10 / 0")


def test_percentage_change_with_zero_base_is_rejected() -> None:
    with pytest.raises(CalculatorError, match="starting value is zero"):
        evaluate_expression("percent_change(0, 50)")


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "   ",
        "2 +",
        "(2 + 3",
        "hello",
        "2 +* 3",
        "1..2 + 3",
        "2 $ 3",
        "round(1, 2, 3)",
        "percent_change(1)",
        "sqrt(1, 2)",
        "round(1.5, 100)",
        "sqrt(-4)",
        "1e400",
        "1 + " * 40 + "1",
    ],
)
def test_invalid_expressions_raise_calculator_error(expression: str) -> None:
    with pytest.raises(CalculatorError):
        evaluate_expression(expression)


def test_expression_length_limit() -> None:
    with pytest.raises(CalculatorError, match="too long"):
        evaluate_expression("1 + " * 100 + "1")


def test_non_string_expression_is_rejected() -> None:
    with pytest.raises(CalculatorError):
        evaluate_expression(None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('echo hacked')",
        "open('secret.txt').read()",
        "(1).__class__.__mro__",
        "[x for x in range(10)]",
        "lambda: 1",
        "1 if True else 2",
        "x + 1",
        "foo(1)",
        "round(1.234, ndigits=2)",
        "True + 1",
        "'a' * 3",
        "(1).real",
        "a[0]",
        "eval('1 + 1')",
        "exec('print(1)')",
        "2 ** 1000",
        "10 ** 101",
        "globals()",
        "().__class__.__bases__[0].__subclasses__()",
        "print(42)",
    ],
)
def test_unsafe_expressions_are_rejected(expression: str) -> None:
    with pytest.raises(CalculatorError):
        evaluate_expression(expression)


def test_large_results_are_rejected() -> None:
    with pytest.raises(CalculatorError, match="too large"):
        evaluate_expression("(10 ** 10) * (10 ** 10)")


def test_calculator_args_schema_validation() -> None:
    with pytest.raises(ValidationError):
        CalculatorArgs(expression="")
    with pytest.raises(ValidationError):
        CalculatorArgs(expression="1 + 1" * 100)
    with pytest.raises(ValidationError):
        CalculatorArgs()  # type: ignore[call-arg]


def test_registry_executes_calculator(settings_no_keys: Settings) -> None:
    result = execute_tool("calculator", {"expression": "percent_change(450, 600)"}, settings=settings_no_keys)
    assert result.summary == "Result: 33.333333"


def test_registry_reports_invalid_calculator_arguments(settings_no_keys: Settings) -> None:
    with pytest.raises(ToolValidationError, match="Invalid arguments for Calculator"):
        execute_tool("calculator", {}, settings=settings_no_keys)
    with pytest.raises(ToolValidationError, match="Invalid arguments for Calculator"):
        execute_tool("calculator", {"expression": ""}, settings=settings_no_keys)
