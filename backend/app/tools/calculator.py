"""Safe arithmetic calculator tool.

Expressions are parsed with Python's ``ast`` module and evaluated by walking
only an explicit allow-list of node types. ``eval`` is never used, so
expressions cannot execute code or access objects.
"""

import ast
import math
import operator
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import ToolError, ToolExecutionResult

MAX_EXPRESSION_LENGTH = 200
MAX_NODES = 60
MAX_ABS_LITERAL = 1e15
MAX_ABS_RESULT = 1e18
MAX_EXPONENT = 100


class CalculatorError(ToolError):
    """Raised for invalid, unsafe or uncomputable expressions."""


class CalculatorArgs(BaseModel):
    expression: str = Field(
        ...,
        min_length=1,
        max_length=MAX_EXPRESSION_LENGTH,
        description=(
            "Mathematical expression to evaluate. Supports + - * / // % ** and parentheses. "
            "Allowed functions: percent_change(old, new), percent_of(percent, value), "
            "round(value, digits), abs(value), sqrt(value). "
            "Example: percent_change(450, 600) for percentage increase from 450 to 600."
        ),
    )


def _percent_change(old: float, new: float) -> float:
    if old == 0:
        raise CalculatorError("Percentage change is undefined when the starting value is zero.")
    return (new - old) / abs(old) * 100.0


def _percent_of(percent: float, value: float) -> float:
    return percent / 100.0 * value


def _round(value: float, digits: float = 0) -> float:
    if abs(digits) > 10 or digits != int(digits):
        raise CalculatorError("round() accepts a whole number of digits between -10 and 10.")
    return float(round(value, int(digits)))


def _sqrt(value: float) -> float:
    if value < 0:
        raise CalculatorError("Cannot take the square root of a negative number.")
    return math.sqrt(value)


# name -> (function, min_args, max_args)
_FUNCTIONS: dict[str, tuple[Callable[..., float], int, int]] = {
    "percent_change": (_percent_change, 2, 2),
    "percent_of": (_percent_of, 2, 2),
    "round": (_round, 1, 2),
    "abs": (abs, 1, 1),
    "sqrt": (_sqrt, 1, 1),
}

_BINARY_OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPERATORS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _check_number(value: Any) -> float:
    """Validate an intermediate or final numeric result."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CalculatorError("The expression did not produce a number.")
    number = float(value)
    if not math.isfinite(number):
        raise CalculatorError("The result is not a finite number.")
    if abs(number) > MAX_ABS_RESULT:
        raise CalculatorError("The result is too large to compute safely.")
    return number


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise CalculatorError("Only numeric literals are allowed.")
        if abs(node.value) > MAX_ABS_LITERAL:
            raise CalculatorError("Numeric literals are limited to 1e15 in absolute value.")
        return float(node.value)

    if isinstance(node, ast.UnaryOp):
        unary = _UNARY_OPERATORS.get(type(node.op))
        if unary is None:
            raise CalculatorError("Only unary + and - are allowed.")
        return _check_number(unary(_eval_node(node.operand)))

    if isinstance(node, ast.BinOp):
        binary = _BINARY_OPERATORS.get(type(node.op))
        if binary is None:
            raise CalculatorError("Operator not allowed. Use + - * / // % ** only.")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise CalculatorError(f"Exponents are limited to {MAX_EXPONENT} in absolute value.")
            if right < 0 and left == 0:
                raise CalculatorError("Division by zero is not allowed.")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise CalculatorError("Division by zero is not allowed.")
        try:
            result = binary(left, right)
        except ZeroDivisionError as exc:
            raise CalculatorError("Division by zero is not allowed.") from exc
        except (OverflowError, ValueError) as exc:
            raise CalculatorError("The calculation produced a number that is too large or invalid.") from exc
        return _check_number(result)

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            allowed = ", ".join(sorted(_FUNCTIONS))
            raise CalculatorError(f"Function not allowed. Allowed functions: {allowed}.")
        if node.keywords:
            raise CalculatorError("Keyword arguments are not allowed.")
        function, min_args, max_args = _FUNCTIONS[node.func.id]
        args = [_eval_node(arg) for arg in node.args]
        if not (min_args <= len(args) <= max_args):
            if min_args == max_args:
                raise CalculatorError(f"{node.func.id}() expects {min_args} argument(s).")
            raise CalculatorError(f"{node.func.id}() expects between {min_args} and {max_args} arguments.")
        try:
            result = function(*args)
        except CalculatorError:
            raise
        except ZeroDivisionError as exc:
            raise CalculatorError("Division by zero is not allowed.") from exc
        except (OverflowError, ValueError) as exc:
            raise CalculatorError(f"{node.func.id}() could not compute a valid result.") from exc
        return _check_number(result)

    raise CalculatorError(
        "Unsupported expression. Only numbers, + - * / // % **, parentheses and the allowed functions may be used."
    )


def evaluate_expression(expression: str) -> float:
    """Safely evaluate a restricted arithmetic expression and return a float."""
    if not isinstance(expression, str):
        raise CalculatorError("Expression must be a string.")
    expr = expression.strip()
    if not expr:
        raise CalculatorError("Expression cannot be empty.")
    if len(expr) > MAX_EXPRESSION_LENGTH:
        raise CalculatorError(f"Expression is too long (maximum {MAX_EXPRESSION_LENGTH} characters).")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise CalculatorError("Invalid expression: check the syntax.") from exc
    except (ValueError, MemoryError) as exc:
        raise CalculatorError("Invalid expression.") from exc

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_NODES:
        raise CalculatorError("Expression is too complex.")

    result = _eval_node(tree)
    # Normalize -0.0 to 0.0 for cleaner display.
    return 0.0 if result == 0 else result


def format_number(value: float) -> str:
    """Format a float without floating point noise (33.333333, not 33.33333333333333)."""
    if value == 0:
        return "0"
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return str(int(round(value)))
    if abs(value) >= 1e-4:
        formatted = f"{value:.6f}".rstrip("0").rstrip(".")
        return formatted if formatted not in ("", "-0") else "0"
    return f"{value:.6g}"


def calculate(expression: str) -> ToolExecutionResult:
    """Evaluate an expression and return a ToolExecutionResult."""
    value = evaluate_expression(expression)
    formatted = format_number(value)
    output = f"Calculator result\nExpression: {expression.strip()}\nResult: {formatted}"
    return ToolExecutionResult(
        output=output,
        summary=f"Result: {formatted}",
        metadata={"expression": expression.strip(), "result": value, "formatted": formatted},
    )
