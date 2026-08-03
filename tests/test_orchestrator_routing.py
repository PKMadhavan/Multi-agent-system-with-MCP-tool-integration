import pytest

from magent.agents.orchestrator_agent import _route


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,expected",
    [
        ("What is a carbon tax?", "research_agent"),
        ("Explain the difference between Scope 1 and Scope 2 emissions.", "research_agent"),
        ("Calculate 1200 * 0.35", "data_agent"),
        ("What is 45000 - 45000 * 0.22?", "data_agent"),
    ],
)
async def test_mock_router_picks_expected_specialist(query, expected):
    assert await _route(query) == expected
