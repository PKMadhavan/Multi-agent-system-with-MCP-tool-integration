"""Business logic for the calculator tool, kept independent of the MCP
transport layer so it can be unit tested directly and reused if the tool
is ever exposed a second way (e.g. a REST endpoint)."""
from __future__ import annotations

import math

from simpleeval import InvalidExpression, NameNotDefined, simple_eval

_ALLOWED_FUNCTIONS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "pow": pow,
}
_ALLOWED_NAMES = {"pi": math.pi, "e": math.e}


class CalculatorError(ValueError):
    """Raised for malformed or disallowed expressions."""


def safe_calculate(expression: str) -> float:
    """Evaluate a numeric expression using a restricted grammar (no
    attribute access, no imports, no arbitrary function calls) so this
    tool cannot be turned into an arbitrary-code-execution primitive by a
    crafted prompt or a compromised upstream LLM response.
    """
    if not expression or not expression.strip():
        raise CalculatorError("expression must not be empty")
    if len(expression) > 200:
        raise CalculatorError("expression too long")

    try:
        result = simple_eval(expression, functions=_ALLOWED_FUNCTIONS, names=_ALLOWED_NAMES)
    except (InvalidExpression, NameNotDefined, SyntaxError, ZeroDivisionError, TypeError) as exc:
        raise CalculatorError(f"could not evaluate expression: {exc}") from exc

    if not isinstance(result, (int, float)):
        raise CalculatorError("expression did not evaluate to a number")
    return float(result)
