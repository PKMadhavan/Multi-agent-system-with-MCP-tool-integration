"""LLM provider abstraction.

Every agent talks to an LLM through this interface instead of calling
`langchain_openai.ChatOpenAI` directly. That gives us two things a
production system needs:

1. A single place to swap models/providers.
2. A `MockLLMProvider` that makes the entire system (routing, specialist
   reasoning, evaluation) runnable and testable with zero network access
   and zero API cost -- which is what makes the CI pipeline and the
   `make eval` benchmark reproducible for anyone cloning the repo without
   an OpenAI key.

Set `LLM_PROVIDER=openai` with `OPENAI_API_KEY` for real answers; the
system defaults to `LLM_PROVIDER=mock` so it works out of the box.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from magent.config import Settings


@dataclass
class LLMResponse:
    text: str
    provider: str


class LLMProvider(ABC):
    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Return a single-turn completion."""


class OpenAILLMProvider(LLMProvider):
    """Wraps `langchain_openai.ChatOpenAI` (GPT-4o-mini by default)."""

    def __init__(self, settings: Settings) -> None:
        from langchain_openai import ChatOpenAI  # local import: optional dependency at runtime

        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")

        self._model = ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0.1,
            timeout=30,
        )
        self._model_name = settings.openai_model

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        from langchain_core.messages import HumanMessage, SystemMessage

        result = await self._model.ainvoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        return LLMResponse(text=str(result.content), provider=f"openai:{self._model_name}")


class MockLLMProvider(LLMProvider):
    """Deterministic, rule-based stand-in for a real LLM.

    It is intentionally simple (keyword routing + templated answers) rather
    than a statistical model, because its job is to make control flow
    (routing, tool selection, guardrails, retries) exercisable and testable
    without an external API -- not to produce high-quality free text.
    """

    _MATH_PATTERN = re.compile(r"[-+*/^().\d\s]{3,}")

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        text = self._route_or_answer(system_prompt, user_prompt)
        return LLMResponse(text=text, provider="mock")

    def _route_or_answer(self, system_prompt: str, user_prompt: str) -> str:
        lowered = user_prompt.lower()

        if "route the following task" in system_prompt.lower():
            return self._route(lowered)

        if "you are the data agent" in system_prompt.lower():
            return "Use the calculator tool to evaluate the numeric expression in the task."

        if "you are the research agent" in system_prompt.lower():
            return "Use the knowledge_base tool to retrieve relevant context, then answer from it."

        return "I don't have enough context to answer without invoking a tool."

    def _route(self, lowered: str) -> str:
        math_signals = ("calculate", "compute", "what is", "%", "co2", "reduction", "sum", "+", "-", "*", "/")
        research_signals = ("explain", "what are", "policy", "regulation", "definition", "describe", "overview")

        has_digit = any(ch.isdigit() for ch in lowered)
        if has_digit and any(sig in lowered for sig in math_signals):
            return "data_agent"
        if any(sig in lowered for sig in research_signals):
            return "research_agent"
        # Default: most domain questions in this benchmark are research questions.
        return "research_agent"


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_is_live:
        return OpenAILLMProvider(settings)
    return MockLLMProvider()
