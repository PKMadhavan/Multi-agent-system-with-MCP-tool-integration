"""Business logic for the web_search tool.

Two modes:

* **Live** -- if `TAVILY_API_KEY` is configured, queries the Tavily search
  API and returns real results.
* **Offline** -- with no key configured (the default for local dev / CI /
  this sandbox), returns a clearly-labeled synthetic result instead of
  silently pretending to have live internet access. This is a deliberate
  failure-mode decision: a tool that can't do its job should say so in a
  structured way the caller can act on, not fabricate an answer.
"""
from __future__ import annotations

import httpx

TAVILY_ENDPOINT = "https://api.tavily.com/search"


class WebSearchError(Exception):
    """Raised when a live search request fails (network error, bad status,
    malformed response) after the tool has already committed to live mode."""


async def web_search(query: str, *, max_results: int = 5, tavily_api_key: str | None = None) -> str:
    if not query or not query.strip():
        raise ValueError("query must not be empty")
    max_results = max(1, min(max_results, 10))

    if not tavily_api_key:
        return _offline_result(query)

    payload = {"api_key": tavily_api_key, "query": query, "max_results": max_results}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(TAVILY_ENDPOINT, json=payload)
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise WebSearchError(f"live web search failed: {exc}") from exc

    results = data.get("results", [])[:max_results]
    if not results:
        return f"No live search results found for: {query!r}"

    lines = [f"Live web search results for {query!r}:"]
    for i, item in enumerate(results, start=1):
        title = item.get("title", "untitled")
        url = item.get("url", "")
        snippet = (item.get("content") or "")[:280]
        lines.append(f"{i}. {title} ({url}) -- {snippet}")
    return "\n".join(lines)


def _offline_result(query: str) -> str:
    return (
        f"[offline web_search] No TAVILY_API_KEY is configured, so this tool cannot reach the "
        f"live internet in this environment. In a deployment with a key configured this would "
        f"return live results for: {query!r}. Prefer the knowledge_base tool for questions "
        f"answerable from ingested reference material."
    )
