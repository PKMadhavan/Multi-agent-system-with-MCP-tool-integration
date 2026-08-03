"""Shared plumbing for turning a `FastMCP` instance into a runnable,
authenticated HTTP service. Each tool server (calculator, web_search,
knowledge_base) uses this instead of repeating the auth-wiring and
health-check boilerplate.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from magent.mcp_tools.auth import with_auth_boundary


def build_app(mcp: FastMCP, *, auth_token: str) -> Starlette:
    """Wrap a FastMCP server's ASGI app with the authorization boundary and
    an unauthenticated `/healthz` route for container orchestration."""
    app = mcp.streamable_http_app()

    async def healthz(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "server": mcp.name})

    app.router.routes.insert(0, Route("/healthz", healthz, methods=["GET"]))
    return with_auth_boundary(app, expected_token=auth_token)


def run(app: Starlette, *, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")
