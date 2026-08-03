"""MCP server exposing a single `calculate` tool.

Run directly: `python -m magent.mcp_tools.calculator_server`
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from magent.config import get_settings
from magent.logging_config import configure_logging
from magent.mcp_tools.calculator_logic import CalculatorError, safe_calculate
from magent.mcp_tools.server_factory import build_app, run

settings = get_settings()
logger = configure_logging("mcp-calculator")

mcp = FastMCP(
    "calculator",
    instructions="Evaluates arithmetic expressions safely. Use for any numeric computation.",
    host=settings.mcp_calculator_host,
    port=settings.mcp_calculator_port,
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
def calculate(expression: str) -> str:
    """Evaluate a numeric expression (e.g. "1200 * 0.35 - 40") and return the result.

    Supports +, -, *, /, **, parentheses, and the functions abs, round,
    min, max, sqrt, pow, plus the constants pi and e. Does not support
    variables, imports, or attribute access.
    """
    try:
        result = safe_calculate(expression)
    except CalculatorError as exc:
        logger.warning("calculator_tool_error", expression=expression, error=str(exc))
        raise
    logger.info("calculator_tool_call", expression=expression, result=result)
    return str(result)


app = build_app(mcp, auth_token=settings.mcp_auth_token)

if __name__ == "__main__":
    run(app, host=settings.mcp_calculator_host, port=settings.mcp_calculator_port)
