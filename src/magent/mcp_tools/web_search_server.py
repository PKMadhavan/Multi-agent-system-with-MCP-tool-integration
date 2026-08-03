"""MCP server exposing a single `web_search` tool.

Run directly: `python -m magent.mcp_tools.web_search_server`
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from magent.config import get_settings
from magent.logging_config import configure_logging
from magent.mcp_tools.server_factory import build_app, run
from magent.mcp_tools.web_search_logic import WebSearchError, web_search as web_search_impl

settings = get_settings()
logger = configure_logging("mcp-web-search")

mcp = FastMCP(
    "web_search",
    instructions="Searches the live web for current information. Falls back to a labeled "
    "offline notice if no search API key is configured.",
    host=settings.mcp_web_search_host,
    port=settings.mcp_web_search_port,
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
async def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for `query` and return up to `max_results` results
    with title, URL, and a short snippet for each."""
    try:
        return await web_search_impl(query, max_results=max_results, tavily_api_key=settings.tavily_api_key)
    except WebSearchError as exc:
        logger.warning("web_search_tool_error", query=query, error=str(exc))
        raise
    except ValueError as exc:
        logger.warning("web_search_bad_input", query=query, error=str(exc))
        raise


app = build_app(mcp, auth_token=settings.mcp_auth_token)

if __name__ == "__main__":
    run(app, host=settings.mcp_web_search_host, port=settings.mcp_web_search_port)
