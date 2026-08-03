#!/usr/bin/env python3
"""CLI client: sends a query to the running orchestrator over A2A and
prints the result. This is itself just an A2A client -- the same
`send_task` call the orchestrator uses to reach specialist agents.

Usage: python scripts/ask.py "What is a carbon tax?"
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from magent.a2a import A2AClient, A2AError  # noqa: E402
from magent.config import get_settings  # noqa: E402


async def main() -> None:
    if len(sys.argv) < 2:
        print('Usage: python scripts/ask.py "your question"')
        sys.exit(1)

    query = " ".join(sys.argv[1:])
    settings = get_settings()
    client = A2AClient(timeout_seconds=settings.task_timeout_seconds)

    try:
        task = await client.send_task(settings.orchestrator_url, query)
    except A2AError as exc:
        print(f"error: {exc}")
        sys.exit(1)

    if task.artifacts:
        print(task.artifacts[0].content)
    else:
        print(f"task ended with no artifact (status: {task.status.state})")


if __name__ == "__main__":
    asyncio.run(main())
