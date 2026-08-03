"""MCP client wrapper for agents.

This is the single place agents go through to call any MCP tool server, and
it is where the three failure modes a production deployment needs are
implemented, so individual agents don't each have to reinvent them:

1. **Timeout** -- a hung tool server cannot hang the calling agent forever.
2. **Bounded retry with backoff** -- transient network blips are retried a
   fixed number of times with exponential backoff, not indefinitely.
3. **Circuit breaker** -- if a server fails repeatedly, we stop hammering
   it for a cooldown window and fail fast instead, so one unhealthy tool
   server can't drag down latency for every task that touches it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import structlog
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.types import TextContent
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = structlog.get_logger()


class MCPToolError(Exception):
    """A tool call failed after retries, or the tool itself reported an error."""


class MCPCircuitOpenError(MCPToolError):
    """The circuit breaker for this server is open; the call was rejected
    without attempting the network at all."""


@dataclass
class _CircuitState:
    consecutive_failures: int = 0
    opened_at: float | None = None


def _extract_text(content: list[Any]) -> str:
    parts = [block.text for block in content if isinstance(block, TextContent)]
    return "\n".join(parts) if parts else ""


class MCPToolClient:
    """Thread-unsafe, single-process client. One instance should be shared
    per agent process so circuit-breaker state accumulates correctly across
    calls to the same tool server."""

    def __init__(
        self,
        *,
        auth_token: str,
        timeout_seconds: float = 8.0,
        max_retries: int = 2,
        circuit_threshold: int = 3,
        circuit_cooldown_seconds: float = 30.0,
    ) -> None:
        self._auth_token = auth_token
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._circuit_threshold = circuit_threshold
        self._circuit_cooldown = circuit_cooldown_seconds
        self._circuits: dict[str, _CircuitState] = {}

    def _circuit_for(self, server_url: str) -> _CircuitState:
        return self._circuits.setdefault(server_url, _CircuitState())

    def _check_circuit(self, server_url: str) -> None:
        circuit = self._circuit_for(server_url)
        if circuit.opened_at is None:
            return
        elapsed = time.monotonic() - circuit.opened_at
        if elapsed < self._circuit_cooldown:
            raise MCPCircuitOpenError(
                f"circuit open for {server_url} ({circuit.consecutive_failures} consecutive "
                f"failures); retry in {self._circuit_cooldown - elapsed:.1f}s"
            )
        # Cooldown elapsed: half-open. Let one probe call through; a fresh
        # failure will re-open the circuit via _record_failure below.
        circuit.opened_at = None

    def _record_success(self, server_url: str) -> None:
        if server_url in self._circuits:
            self._circuits[server_url] = _CircuitState()

    def _record_failure(self, server_url: str) -> None:
        circuit = self._circuit_for(server_url)
        circuit.consecutive_failures += 1
        if circuit.consecutive_failures >= self._circuit_threshold and circuit.opened_at is None:
            circuit.opened_at = time.monotonic()
            logger.warning(
                "mcp_circuit_opened", server=server_url, failures=circuit.consecutive_failures
            )

    async def call_tool(self, server_url: str, tool_name: str, arguments: dict[str, Any]) -> str:
        """Call `tool_name` on `server_url` and return its text content.
        Raises `MCPCircuitOpenError` or `MCPToolError` on failure -- callers
        (agents) are expected to catch these and degrade gracefully rather
        than let an exception bubble up as a 500 to the end user.
        """
        self._check_circuit(server_url)

        try:
            result = await self._call_with_retries(server_url, tool_name, arguments)
        except MCPToolError:
            self._record_failure(server_url)
            raise
        else:
            self._record_success(server_url)
            return result

    async def _call_with_retries(
        self, server_url: str, tool_name: str, arguments: dict[str, Any]
    ) -> str:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(self._max_retries + 1),
            wait=wait_exponential(multiplier=0.3, min=0.3, max=4),
            retry=retry_if_exception_type(MCPToolError),
            reraise=True,
        ):
            with attempt:
                return await self._do_call(server_url, tool_name, arguments)
        raise MCPToolError(f"exhausted retries calling {tool_name} on {server_url}")  # pragma: no cover

    async def _do_call(self, server_url: str, tool_name: str, arguments: dict[str, Any]) -> str:
        url = server_url.rstrip("/") + "/mcp"
        headers = {"Authorization": f"Bearer {self._auth_token}"}

        try:
            async with streamablehttp_client(url, headers=headers, timeout=self._timeout) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments)
        except MCPToolError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize every transport failure
            raise MCPToolError(f"transport error calling {tool_name} on {server_url}: {exc}") from exc

        text = _extract_text(result.content)
        if result.isError:
            raise MCPToolError(f"tool '{tool_name}' reported an error: {text or 'unknown error'}")
        return text
