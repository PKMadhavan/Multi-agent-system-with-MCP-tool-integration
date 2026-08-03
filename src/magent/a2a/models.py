"""Data models for a lightweight, spec-inspired implementation of the A2A
(Agent-to-Agent) protocol's core concepts:

* **Agent Card** -- a machine-readable description of what an agent can do,
  published at `/.well-known/agent.json`, used for discovery.
* **Task** -- the unit of work sent between agents, with an explicit
  lifecycle (`submitted -> working -> completed | failed | input_required`)
  and an artifact list holding the result.

Scope note: this implements the *synchronous* subset of A2A -- a task is
processed and returned in a terminal state in one request/response, which
is sufficient for this system's specialist agents (each call resolves in
well under a second). The full A2A spec also defines JSON-RPC streaming
(`message/stream`) and asynchronous push notifications for long-running
tasks; those are documented as extension points in the README rather than
implemented here, since nothing in this system's task graph needs them.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


class TaskState(str, Enum):
    SUBMITTED = "submitted"
    WORKING = "working"
    COMPLETED = "completed"
    FAILED = "failed"
    INPUT_REQUIRED = "input_required"


class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class AgentCard(BaseModel):
    """Published at GET /.well-known/agent.json for discovery."""

    name: str
    description: str
    url: str
    version: str = "0.1.0"
    default_input_modes: list[str] = Field(default_factory=lambda: ["text/plain"])
    default_output_modes: list[str] = Field(default_factory=lambda: ["text/plain"])
    skills: list[AgentSkill] = Field(default_factory=list)


class Message(BaseModel):
    role: str  # "user" | "agent"
    content: str


class Artifact(BaseModel):
    name: str
    content: str


class TaskStatus(BaseModel):
    state: TaskState
    message: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: TaskStatus
    history: list[Message] = Field(default_factory=list)
    artifacts: list[Artifact] = Field(default_factory=list)
    source_agent: str | None = None


class SendTaskRequest(BaseModel):
    id: str | None = None
    message: Message
