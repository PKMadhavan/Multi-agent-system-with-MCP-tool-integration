"""Orchestrator (planner) agent.

Receives a task, decides which specialist agent should handle it, sends
the task over A2A, and returns the specialist's artifact with provenance
attached. If the chosen specialist fails or is unreachable, it falls back
to the other specialist once before giving up -- a task should not fail
just because the first routing guess was wrong.

Run directly: `python -m magent.agents.orchestrator_agent`
"""
from __future__ import annotations

import structlog

from magent.a2a import A2AClient, A2AError, AgentCard, AgentSkill, build_a2a_app
from magent.agents.base import guarded_handler
from magent.config import get_settings
from magent.guardrails import GuardrailViolation, ToolCallBudget
from magent.llm import build_llm_provider
from magent.logging_config import configure_logging

settings = get_settings()
logger = configure_logging("agent-orchestrator")
llm = build_llm_provider(settings)
a2a_client = A2AClient(timeout_seconds=settings.task_timeout_seconds)

AGENT_NAME = "orchestrator"

_SPECIALISTS = {
    "research_agent": settings.research_agent_url,
    "data_agent": settings.data_agent_url,
}

_ROUTING_SYSTEM_PROMPT = (
    "You are the orchestrator. Route the following task to the correct specialist agent. "
    "Respond with exactly one of: research_agent, data_agent."
)


async def _route(query: str) -> str:
    response = await llm.complete(_ROUTING_SYSTEM_PROMPT, query)
    text = response.text.lower()
    if "data_agent" in text:
        return "data_agent"
    if "research_agent" in text:
        return "research_agent"
    logger.warning("routing_defaulted", raw_response=response.text)
    return "research_agent"


async def _send_to_specialist(agent_name: str, query: str) -> str:
    url = _SPECIALISTS[agent_name]
    task = await a2a_client.send_task(url, query)
    if not task.artifacts:
        raise A2AError(f"{agent_name} returned no artifacts")
    return task.artifacts[0].content


async def _core(query: str, budget: ToolCallBudget) -> str:
    primary = await _route(query)
    fallback = "data_agent" if primary == "research_agent" else "research_agent"

    budget.spend()
    try:
        answer = await _send_to_specialist(primary, query)
        return f"[routed to {primary}]\n\n{answer}"
    except A2AError as exc:
        logger.warning("primary_specialist_failed", specialist=primary, error=str(exc))

    if budget.remaining <= 0:
        raise GuardrailViolation("tool_call_budget_exceeded", "no budget remaining for fallback routing")

    budget.spend()
    try:
        answer = await _send_to_specialist(fallback, query)
        return f"[routed to {primary}, fell back to {fallback} after a failure]\n\n{answer}"
    except A2AError as exc:
        logger.error("fallback_specialist_failed", specialist=fallback, error=str(exc))
        raise


async def handle(query: str) -> str:
    return await guarded_handler(query, settings=settings, agent_name=AGENT_NAME, core=_core)


agent_card = AgentCard(
    name=AGENT_NAME,
    description="Routes incoming tasks to the research or data specialist agent and returns "
    "the result, with automatic fallback if the first choice fails.",
    url=settings.orchestrator_url,
    skills=[
        AgentSkill(
            id="orchestrate",
            name="Task Orchestration",
            description="Classify a task and delegate it to the appropriate specialist agent "
            "over A2A.",
            tags=["orchestration", "routing", "a2a"],
        )
    ],
)

app = build_a2a_app(agent_card=agent_card, handler=handle)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.orchestrator_host, port=settings.orchestrator_port)
