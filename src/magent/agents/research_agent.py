"""Research agent: answers questions by retrieving context via the
knowledge_base MCP tool, falling back to web_search when the knowledge
base has nothing relevant, then (with a live LLM configured) synthesizing
an answer from that context. Exposed as an A2A agent.

Run directly: `python -m magent.agents.research_agent`
"""
from __future__ import annotations

import structlog

from magent.a2a import AgentCard, AgentSkill, build_a2a_app
from magent.agents.base import guarded_handler
from magent.config import get_settings
from magent.guardrails import ToolCallBudget
from magent.llm import build_llm_provider
from magent.logging_config import configure_logging
from magent.mcp_tools import MCPCircuitOpenError, MCPToolClient, MCPToolError

settings = get_settings()
logger = configure_logging("agent-research")
llm = build_llm_provider(settings)
mcp_client = MCPToolClient(
    auth_token=settings.mcp_auth_token,
    timeout_seconds=settings.mcp_call_timeout_seconds,
    max_retries=settings.mcp_max_retries,
    circuit_threshold=settings.mcp_circuit_breaker_threshold,
    circuit_cooldown_seconds=settings.mcp_circuit_breaker_cooldown_seconds,
)

AGENT_NAME = "research_agent"

_NO_RESULTS_MARKERS = ("no relevant documents", "unavailable")


async def _gather_context(query: str, budget: ToolCallBudget) -> str:
    budget.spend()
    try:
        kb_result = await mcp_client.call_tool(
            settings.mcp_knowledge_base_url, "kb_search", {"query": query, "top_k": 4}
        )
    except (MCPToolError, MCPCircuitOpenError) as exc:
        logger.warning("kb_search_unavailable", error=str(exc))
        kb_result = f"[knowledge_base unavailable: {exc}]"

    needs_fallback = any(marker in kb_result.lower() for marker in _NO_RESULTS_MARKERS)
    if not needs_fallback or budget.remaining <= 0:
        return kb_result

    budget.spend()
    try:
        web_result = await mcp_client.call_tool(
            settings.mcp_web_search_url, "web_search", {"query": query, "max_results": 3}
        )
    except (MCPToolError, MCPCircuitOpenError) as exc:
        logger.warning("web_search_unavailable", error=str(exc))
        web_result = f"[web_search unavailable: {exc}]"

    return f"{kb_result}\n\n{web_result}"


async def _core(query: str, budget: ToolCallBudget) -> str:
    context = await _gather_context(query, budget)

    if settings.llm_is_live:
        system_prompt = (
            "You are the research agent. Answer the user's question concisely and accurately "
            "using only the provided context. If the context does not contain the answer, say so "
            "plainly rather than guessing."
        )
        response = await llm.complete(system_prompt, f"Question: {query}\n\nContext:\n{context}")
        return response.text

    # Offline/mock mode: no LLM is available to synthesize prose, so return
    # the retrieved, guardrail-checked context directly as an extractive
    # answer. This keeps the agent's behavior honest about what it did.
    return f"[research_agent, offline mode] Retrieved context for {query!r}:\n\n{context}"


async def handle(query: str) -> str:
    return await guarded_handler(query, settings=settings, agent_name=AGENT_NAME, core=_core)


agent_card = AgentCard(
    name=AGENT_NAME,
    description="Answers research and policy questions by retrieving context from a curated "
    "knowledge base, falling back to live web search when nothing relevant is found.",
    url=settings.research_agent_url,
    skills=[
        AgentSkill(
            id="research_qa",
            name="Research Q&A",
            description="Answer open-ended questions using retrieval-augmented generation over "
            "a domain knowledge base, with a live-web fallback.",
            tags=["research", "rag", "knowledge_base", "policy"],
        )
    ],
)

app = build_a2a_app(agent_card=agent_card, handler=handle)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.research_agent_host, port=settings.research_agent_port)
