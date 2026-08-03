"""Shared scaffolding every agent's task handler goes through: ingress
validation, a per-task tool-call budget, and egress validation. Keeping
this in one place means the guardrail behavior is identical across the
orchestrator and every specialist agent.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

import structlog

from magent.config import Settings
from magent.guardrails import GuardrailViolation, ToolCallBudget, validate_agent_response, validate_user_query

logger = structlog.get_logger()

CoreHandler = Callable[[str, ToolCallBudget], Awaitable[str]]


async def guarded_handler(
    query: str,
    *,
    settings: Settings,
    agent_name: str,
    core: CoreHandler,
) -> str:
    """Run `core(query, budget)` behind ingress/egress guardrails.

    `core` is the agent-specific logic (call the right MCP tools, call the
    LLM, compose an answer). This wrapper does not know what the agent
    does -- only that its input must be sane and its output must be a
    real, attributable answer.
    """
    validation = validate_user_query(query, max_chars=settings.max_query_chars)
    if not validation.ok:
        logger.warning("guardrail_rejected_input", agent=agent_name, violations=validation.violations)
        raise GuardrailViolation("input_rejected", f"query failed guardrails: {validation.violations}")

    budget = ToolCallBudget(settings.max_tool_calls_per_task)

    try:
        answer = await core(validation.cleaned_query, budget)
    except GuardrailViolation:
        raise
    except Exception as exc:  # noqa: BLE001 - degrade gracefully rather than 500
        logger.error("agent_core_failed", agent=agent_name, error=str(exc))
        return (
            f"The {agent_name} could not complete this task due to an internal error "
            f"({exc.__class__.__name__}). Please retry, or rephrase the request."
        )

    result = validate_agent_response(answer, source_agent=agent_name)
    if not result.ok:
        logger.warning("guardrail_rejected_output", agent=agent_name, violations=result.violations)
        return f"The {agent_name} produced an incomplete response and it was withheld by a guardrail."

    return answer
