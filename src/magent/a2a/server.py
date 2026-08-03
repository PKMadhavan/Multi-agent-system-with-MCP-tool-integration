"""Turns any async `handler(query: str) -> str` into a compliant A2A agent
service: agent-card discovery + the synchronous task-send endpoint +
a health check. Every agent in this system (orchestrator, research_agent,
data_agent) is built with this so the A2A surface is identical across all
three -- only the handler and the agent card differ.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, HTTPException

from magent.a2a.models import AgentCard, Artifact, Message, SendTaskRequest, Task, TaskState, TaskStatus

logger = structlog.get_logger()

TaskHandler = Callable[[str], Awaitable[str]]


def build_a2a_app(*, agent_card: AgentCard, handler: TaskHandler) -> FastAPI:
    app = FastAPI(title=agent_card.name, description=agent_card.description, version=agent_card.version)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok", "agent": agent_card.name}

    @app.get("/.well-known/agent.json", response_model=AgentCard)
    async def get_agent_card() -> AgentCard:
        return agent_card

    @app.post("/a2a/tasks/send", response_model=Task)
    async def send_task(request: SendTaskRequest) -> Task:
        task = Task(
            id=request.id or Task.model_fields["id"].default_factory(),
            status=TaskStatus(state=TaskState.WORKING),
            history=[request.message],
            source_agent=agent_card.name,
        )
        logger.info("a2a_task_received", agent=agent_card.name, task_id=task.id)

        try:
            result_text = await handler(request.message.content)
        except Exception as exc:  # noqa: BLE001 - convert any handler failure into a failed Task, not a 500
            logger.error("a2a_task_failed", agent=agent_card.name, task_id=task.id, error=str(exc))
            task.status = TaskStatus(state=TaskState.FAILED, message=str(exc))
            return task

        task.status = TaskStatus(state=TaskState.COMPLETED)
        task.artifacts = [Artifact(name=f"{agent_card.name}_response", content=result_text)]
        task.history.append(Message(role="agent", content=result_text))
        logger.info("a2a_task_completed", agent=agent_card.name, task_id=task.id)
        return task

    @app.get("/a2a/tasks/{task_id}")
    async def get_task(task_id: str) -> None:
        # This implementation resolves tasks synchronously inside send_task,
        # so there is nothing to poll for. A persistent task store keyed by
        # task_id is the natural extension point for long-running tasks.
        raise HTTPException(status_code=404, detail="tasks are resolved synchronously; nothing to poll")

    return app
