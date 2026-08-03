"""Data agent: answers numeric questions by extracting an arithmetic
expression and evaluating it via the calculator MCP tool. Exposed as an
A2A agent.

Run directly: `python -m magent.agents.data_agent`
"""
from __future__ import annotations

import re

import structlog

from magent.a2a import AgentCard, AgentSkill, build_a2a_app
from magent.agents.base import guarded_handler
from magent.config import get_settings
from magent.guardrails import ToolCallBudget
from magent.logging_config import configure_logging
from magent.mcp_tools import MCPCircuitOpenError, MCPToolClient, MCPToolError

settings = get_settings()
logger = configure_logging("agent-data")
mcp_client = MCPToolClient(
    auth_token=settings.mcp_auth_token,
    timeout_seconds=settings.mcp_call_timeout_seconds,
    max_retries=settings.mcp_max_retries,
    circuit_threshold=settings.mcp_circuit_breaker_threshold,
    circuit_cooldown_seconds=settings.mcp_circuit_breaker_cooldown_seconds,
)

AGENT_NAME = "data_agent"

# Matches runs of digits/operators/parens, plus the specific function
# names and constants the calculator tool supports (so "sqrt(144) + 10"
# extracts as one expression instead of losing the "sqrt" and silently
# evaluating "(144) + 10"). This agent evaluates clean arithmetic
# expressions embedded in a question, not open-ended natural-language math
# word problems; that scoping is documented in the README.
_KNOWN_IDENTIFIERS = r"(?:sqrt|abs|round|min|max|pow|pi|e)"
_IDENT_TOKEN = rf"\b{_KNOWN_IDENTIFIERS}\b"  # \b avoids matching e.g. the trailing "e" in "Calculate"
_EXPR_TOKEN = rf"(?:{_IDENT_TOKEN}|[0-9()+\-*/^.,\s])"
_EXPR_RE = re.compile(rf"{_EXPR_TOKEN}{{3,}}")


class ExpressionNotFoundError(ValueError):
    pass


def extract_expression(query: str) -> str:
    candidates = [c.strip(" .") for c in _EXPR_RE.findall(query)]
    candidates = [c for c in candidates if any(ch.isdigit() for ch in c) and any(op in c for op in "+-*/^")]
    if not candidates:
        raise ExpressionNotFoundError(f"no arithmetic expression found in: {query!r}")
    return max(candidates, key=len)


async def _core(query: str, budget: ToolCallBudget) -> str:
    try:
        expression = extract_expression(query)
    except ExpressionNotFoundError as exc:
        return f"[data_agent] {exc}. Please include an explicit arithmetic expression."

    budget.spend()
    try:
        result = await mcp_client.call_tool(settings.mcp_calculator_url, "calculate", {"expression": expression})
    except (MCPToolError, MCPCircuitOpenError) as exc:
        logger.warning("calculator_unavailable", error=str(exc))
        return f"[data_agent] Could not evaluate '{expression}': the calculator tool is unavailable ({exc})."

    return f"Evaluated '{expression}' = {result}"


async def handle(query: str) -> str:
    return await guarded_handler(query, settings=settings, agent_name=AGENT_NAME, core=_core)


agent_card = AgentCard(
    name=AGENT_NAME,
    description="Evaluates arithmetic expressions embedded in a question using a sandboxed "
    "calculator tool.",
    url=settings.data_agent_url,
    skills=[
        AgentSkill(
            id="numeric_qa",
            name="Numeric Q&A",
            description="Extract and safely evaluate arithmetic expressions from a question.",
            tags=["math", "calculator", "data"],
        )
    ],
)

app = build_a2a_app(agent_card=agent_card, handler=handle)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.data_agent_host, port=settings.data_agent_port)
