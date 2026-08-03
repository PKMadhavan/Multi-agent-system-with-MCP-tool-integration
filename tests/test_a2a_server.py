from fastapi.testclient import TestClient

from magent.a2a import AgentCard, AgentSkill, build_a2a_app


def _card() -> AgentCard:
    return AgentCard(
        name="echo_agent",
        description="Echoes back the input for testing.",
        url="http://localhost:9999",
        skills=[AgentSkill(id="echo", name="Echo", description="Echoes input.", tags=["test"])],
    )


def test_agent_card_is_discoverable():
    async def handler(query: str) -> str:
        return query

    client = TestClient(build_a2a_app(agent_card=_card(), handler=handler))
    response = client.get("/.well-known/agent.json")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "echo_agent"
    assert body["skills"][0]["id"] == "echo"


def test_send_task_success_produces_completed_task_with_artifact():
    async def handler(query: str) -> str:
        return f"echo: {query}"

    client = TestClient(build_a2a_app(agent_card=_card(), handler=handler))
    response = client.post("/a2a/tasks/send", json={"message": {"role": "user", "content": "hello"}})
    assert response.status_code == 200
    task = response.json()
    assert task["status"]["state"] == "completed"
    assert task["artifacts"][0]["content"] == "echo: hello"


def test_send_task_handler_failure_produces_failed_task_not_500():
    async def failing_handler(query: str) -> str:
        raise RuntimeError("boom")

    client = TestClient(build_a2a_app(agent_card=_card(), handler=failing_handler))
    response = client.post("/a2a/tasks/send", json={"message": {"role": "user", "content": "hello"}})
    assert response.status_code == 200  # A2A failures are terminal task states, not HTTP errors
    task = response.json()
    assert task["status"]["state"] == "failed"
    assert "boom" in task["status"]["message"]


def test_healthz():
    async def handler(query: str) -> str:
        return query

    client = TestClient(build_a2a_app(agent_card=_card(), handler=handler))
    assert client.get("/healthz").status_code == 200
