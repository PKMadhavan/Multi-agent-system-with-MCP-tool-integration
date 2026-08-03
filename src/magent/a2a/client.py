"""A2A client: discovers agent cards and sends tasks to specialist agents.

Like the MCP client, this is where the network failure modes for
agent-to-agent calls live -- a specialist agent that's down or slow must
not take the orchestrator down with it.
"""
from __future__ import annotations

import httpx
import structlog

from magent.a2a.models import AgentCard, Message, SendTaskRequest, Task, TaskState

logger = structlog.get_logger()


class A2AError(Exception):
    """A task could not be sent to, or completed by, a remote agent."""


class A2AClient:
    def __init__(self, *, timeout_seconds: float = 15.0) -> None:
        self._timeout = timeout_seconds

    async def discover(self, base_url: str) -> AgentCard:
        url = base_url.rstrip("/") + "/.well-known/agent.json"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(url)
                response.raise_for_status()
                return AgentCard.model_validate(response.json())
        except httpx.HTTPError as exc:
            raise A2AError(f"could not discover agent at {base_url}: {exc}") from exc

    async def send_task(self, base_url: str, message: str) -> Task:
        url = base_url.rstrip("/") + "/a2a/tasks/send"
        payload = SendTaskRequest(message=Message(role="user", content=message)).model_dump()
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("a2a_send_task_transport_error", url=base_url, error=str(exc))
            raise A2AError(f"transport error sending task to {base_url}: {exc}") from exc

        task = Task.model_validate(response.json())
        if task.status.state == TaskState.FAILED:
            logger.warning("a2a_remote_task_failed", url=base_url, task_id=task.id, message=task.status.message)
            raise A2AError(f"remote agent at {base_url} failed the task: {task.status.message}")
        return task
