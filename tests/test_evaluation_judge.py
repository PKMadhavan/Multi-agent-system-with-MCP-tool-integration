from magent.evaluation.judge import score_task


def test_score_task_passes_correct_data_answer():
    task = {"id": "data_01", "query": "Calculate 1200 * 0.35", "expected_agent": "data_agent", "expected_value": 420.0}
    answer = "[routed to data_agent]\n\nEvaluated '1200 * 0.35' = 420.0"
    result = score_task(task, answer)
    assert result.passed
    assert result.routed_agent == "data_agent"


def test_score_task_fails_wrong_numeric_value():
    task = {"id": "data_01", "query": "Calculate 1200 * 0.35", "expected_agent": "data_agent", "expected_value": 420.0}
    answer = "[routed to data_agent]\n\nEvaluated '1200 * 0.35' = 999.0"
    result = score_task(task, answer)
    assert not result.passed
    assert any("value mismatch" in r for r in result.reasons)


def test_score_task_fails_routing_mismatch():
    task = {"id": "research_01", "query": "What is a carbon tax?", "expected_agent": "research_agent", "expected_keywords": []}
    answer = "[routed to data_agent]\n\nEvaluated '1' = 1.0"
    result = score_task(task, answer)
    assert not result.passed
    assert any("routing mismatch" in r for r in result.reasons)


def test_score_task_passes_correct_research_answer():
    task = {
        "id": "research_01",
        "query": "What is a carbon tax?",
        "expected_agent": "research_agent",
        "expected_source": "carbon_pricing.md",
        "expected_keywords": ["carbon", "tax"],
    }
    answer = (
        "[routed to research_agent]\n\n[research_agent, offline mode] Retrieved context for "
        "'What is a carbon tax?':\n\nRetrieved context:\n[1] (source: carbon_pricing.md, "
        "distance: 0.5)\nA carbon tax puts a price on carbon emissions."
    )
    result = score_task(task, answer)
    assert result.passed


def test_score_task_fails_missing_keyword():
    task = {
        "id": "research_01",
        "query": "What is nuclear fusion?",
        "expected_agent": "research_agent",
        "expected_keywords": ["nuclear fusion"],
    }
    answer = "[routed to research_agent]\n\nSome unrelated answer about solar panels."
    result = score_task(task, answer)
    assert not result.passed
    assert any("expected keyword" in r for r in result.reasons)
