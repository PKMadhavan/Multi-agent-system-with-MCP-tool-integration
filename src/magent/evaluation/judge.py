"""Scoring logic for the evaluation harness.

Two layers, matching what's actually verifiable at each mode:

* **Structural scoring** (always runs, works offline): did the
  orchestrator route to the expected specialist, did the specialist
  return a non-empty guardrail-passing artifact, and -- task-type
  specific -- did the research agent retrieve the expected source
  document / keywords, or did the data agent compute the expected
  numeric value. This is what "task completion" means in this
  benchmark's default (mock LLM) mode, and it's exact and reproducible.

* **LLM-as-judge** (only runs with `LLM_PROVIDER=openai`): asks the
  configured LLM to rate final answer quality 1-5. This is additive,
  reported separately, and never required for "task completion" --
  free-text quality judging is inherently softer than the structural
  checks above.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from magent.llm import LLMProvider

_ROUTED_TO_RE = re.compile(r"\[routed to (\w+)")
_EVALUATED_RE = re.compile(r"=\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass
class TaskResult:
    task_id: str
    query: str
    expected_agent: str
    routed_agent: str | None
    passed: bool
    reasons: list[str] = field(default_factory=list)
    answer: str = ""
    llm_quality_score: float | None = None


def _parse_routed_agent(answer: str) -> str | None:
    match = _ROUTED_TO_RE.search(answer)
    return match.group(1) if match else None


def _parse_numeric_result(answer: str) -> float | None:
    match = _EVALUATED_RE.search(answer.strip())
    return float(match.group(1)) if match else None


def score_task(task: dict, answer: str) -> TaskResult:
    reasons: list[str] = []
    routed_agent = _parse_routed_agent(answer)
    expected_agent = task["expected_agent"]

    if routed_agent != expected_agent:
        reasons.append(f"routing mismatch: expected {expected_agent}, got {routed_agent}")

    if not answer.strip():
        reasons.append("empty answer")

    if expected_agent == "data_agent":
        expected_value = task["expected_value"]
        actual_value = _parse_numeric_result(answer)
        if actual_value is None:
            reasons.append("no numeric result found in answer")
        elif abs(actual_value - expected_value) > 1e-6:
            reasons.append(f"value mismatch: expected {expected_value}, got {actual_value}")
    else:
        expected_source = task.get("expected_source")
        if expected_source and expected_source not in answer:
            reasons.append(f"expected source '{expected_source}' not found in retrieved context")
        for keyword in task.get("expected_keywords", []):
            if keyword.lower() not in answer.lower():
                reasons.append(f"expected keyword '{keyword}' not found in answer")

    return TaskResult(
        task_id=task["id"],
        query=task["query"],
        expected_agent=expected_agent,
        routed_agent=routed_agent,
        passed=not reasons,
        reasons=reasons,
        answer=answer,
    )


_JUDGE_SYSTEM_PROMPT = (
    "You are grading an AI agent's answer for correctness and relevance on a scale of 1-5. "
    "Respond with only the integer score."
)


async def llm_judge_score(llm: LLMProvider, *, query: str, answer: str) -> float | None:
    try:
        response = await llm.complete(_JUDGE_SYSTEM_PROMPT, f"Question: {query}\n\nAnswer: {answer}")
        digits = re.findall(r"[1-5]", response.text)
        return float(digits[0]) if digits else None
    except Exception:  # noqa: BLE001 - judging is best-effort and additive
        return None
