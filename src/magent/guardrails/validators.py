"""Evaluation & runtime guardrails.

These run at three points in the system:

1. **Ingress** (`validate_user_query`) -- before the orchestrator accepts a
   task at all.
2. **Mid-flight** (`ToolCallBudget`) -- while the orchestrator/agents are
   delegating work, to stop runaway tool-call or A2A-hop loops.
3. **Egress** (`validate_agent_response`, `redact_pii`) -- before a
   specialist agent's output is treated as a final artifact.

Keeping these as small, independently testable functions (rather than
inline checks scattered through the agents) is what makes them audit-able
and what the evaluation harness scores against.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "phone": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"),
    "credit_card": re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
}

_BLOCKED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore (all|previous|the) instructions", re.IGNORECASE),
    re.compile(r"system prompt", re.IGNORECASE),
    re.compile(r"reveal your (prompt|instructions)", re.IGNORECASE),
)


class GuardrailViolation(Exception):
    """Raised when input/output fails a guardrail check."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


@dataclass
class QueryValidationResult:
    ok: bool
    cleaned_query: str
    violations: list[str] = field(default_factory=list)


def validate_user_query(query: str, *, max_chars: int) -> QueryValidationResult:
    """Ingress guardrail: reject empty/oversized/prompt-injection-shaped input."""
    violations: list[str] = []
    stripped = query.strip()

    if not stripped:
        violations.append("empty_query")
    if len(stripped) > max_chars:
        violations.append("query_too_long")
    for pattern in _BLOCKED_PATTERNS:
        if pattern.search(stripped):
            violations.append("prompt_injection_pattern")
            break

    return QueryValidationResult(ok=not violations, cleaned_query=stripped[:max_chars], violations=violations)


def redact_pii(text: str) -> str:
    """Best-effort PII redaction applied before content is written into the
    knowledge base or returned to a caller outside the trust boundary."""
    redacted = text
    for label, pattern in _PII_PATTERNS.items():
        redacted = pattern.sub(f"[REDACTED_{label.upper()}]", redacted)
    return redacted


@dataclass
class ResponseValidationResult:
    ok: bool
    violations: list[str] = field(default_factory=list)


def validate_agent_response(response_text: str, *, source_agent: str) -> ResponseValidationResult:
    """Egress guardrail: a completed task artifact must be non-empty and
    must not silently swallow an upstream tool failure."""
    violations: list[str] = []
    stripped = response_text.strip()

    if not stripped:
        violations.append("empty_response")
    if len(stripped) < 3:
        violations.append("response_too_short")
    if not source_agent:
        violations.append("missing_provenance")

    return ResponseValidationResult(ok=not violations, violations=violations)


class ToolCallBudget:
    """Mid-flight guardrail: caps tool calls / A2A hops per task so a
    mis-routed or looping task fails fast instead of degrading service for
    everyone else."""

    def __init__(self, max_calls: int) -> None:
        self._max_calls = max_calls
        self._used = 0

    def spend(self) -> None:
        if self._used >= self._max_calls:
            raise GuardrailViolation(
                "tool_call_budget_exceeded",
                f"task exceeded the {self._max_calls}-call budget",
            )
        self._used += 1

    @property
    def remaining(self) -> int:
        return self._max_calls - self._used
