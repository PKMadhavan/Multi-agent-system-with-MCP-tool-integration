"""Runs the benchmark against the live orchestrator (must already be
running, along with the specialist agents and MCP tool servers -- see
`make run-all` or `docker compose up`) and prints a scored report.

Run: `python -m magent.evaluation.run_eval`
"""
from __future__ import annotations

import asyncio
import json
import sys
from importlib import resources
from pathlib import Path

from magent.a2a import A2AClient, A2AError
from magent.config import get_settings
from magent.evaluation.judge import TaskResult, llm_judge_score, score_task
from magent.llm import build_llm_provider
from magent.logging_config import configure_logging

logger = configure_logging("evaluation")


def _load_benchmark() -> dict:
    with resources.files("magent.evaluation").joinpath("benchmark.json").open("r") as f:
        return json.load(f)


async def _run_task(client: A2AClient, orchestrator_url: str, task: dict) -> TaskResult:
    try:
        remote_task = await client.send_task(orchestrator_url, task["query"])
        answer = remote_task.artifacts[0].content if remote_task.artifacts else ""
    except A2AError as exc:
        return TaskResult(
            task_id=task["id"],
            query=task["query"],
            expected_agent=task["expected_agent"],
            routed_agent=None,
            passed=False,
            reasons=[f"orchestrator call failed: {exc}"],
        )
    return score_task(task, answer)


async def run_eval() -> list[TaskResult]:
    settings = get_settings()
    benchmark = _load_benchmark()
    client = A2AClient(timeout_seconds=settings.task_timeout_seconds)

    results = [await _run_task(client, settings.orchestrator_url, task) for task in benchmark["tasks"]]

    if settings.llm_is_live:
        llm = build_llm_provider(settings)
        for result in results:
            result.llm_quality_score = await llm_judge_score(llm, query=result.query, answer=result.answer)

    return results


def print_report(results: list[TaskResult]) -> bool:
    passed = sum(r.passed for r in results)
    total = len(results)

    print(f"\n{'TASK':<12} {'EXPECTED':<15} {'ROUTED':<15} {'RESULT':<6} REASONS")
    print("-" * 90)
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        reasons = "; ".join(r.reasons) if r.reasons else ""
        print(f"{r.task_id:<12} {r.expected_agent:<15} {str(r.routed_agent):<15} {status:<6} {reasons}")

    quality_scores = [r.llm_quality_score for r in results if r.llm_quality_score is not None]
    print("-" * 90)
    print(f"Task completion (structural): {passed}/{total} ({100 * passed / total:.0f}%)")
    if quality_scores:
        avg = sum(quality_scores) / len(quality_scores)
        print(f"LLM-as-judge average quality: {avg:.2f}/5 (n={len(quality_scores)})")
    print()

    return passed == total


def main() -> None:
    results = asyncio.run(run_eval())
    all_passed = print_report(results)

    report_path = Path("eval_report.json")
    report_path.write_text(
        json.dumps([r.__dict__ for r in results], indent=2, default=str), encoding="utf-8"
    )
    print(f"Full report written to {report_path.resolve()}")

    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
