"""Authorization boundary for MCP tool servers.

The MCP spec's native auth path (`AuthSettings` + `TokenVerifier` in the
`mcp` SDK) implements a full OAuth 2.1 *resource server* -- issuer
metadata, protected-resource discovery, scoped tokens -- which is the
right shape when untrusted third-party clients call your MCP server over
the public internet.

These tool servers are internal: they are only ever called by agents that
live inside the same trust boundary (same docker-compose network / same
deployment). For that case a lightweight shared-secret bearer check,
enforced as ASGI middleware in front of the MCP app, is the pragmatic
authorization boundary -- it still guarantees no un-authenticated caller
can invoke a tool, without standing up a full OAuth authorization server.
The OAuth path is noted in the README as the documented upgrade for
public-facing deployments.
"""
from __future__ import annotations

import hmac

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# Paths that must remain reachable without a token (health checks, etc.)
_PUBLIC_PATHS = {"/healthz"}


class BearerTokenMiddleware:
    """Rejects any request that doesn't present `Authorization: Bearer <token>`
    matching the server's configured secret, using a constant-time compare
    to avoid leaking the secret through timing."""

    def __init__(self, app: ASGIApp, expected_token: str) -> None:
        self.app = app
        self._expected_token = expected_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in _PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")

        if scheme.lower() != "bearer" or not token or not hmac.compare_digest(token, self._expected_token):
            response = JSONResponse(
                {"error": "unauthorized", "message": "missing or invalid bearer token"},
                status_code=401,
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


def with_auth_boundary(app: Starlette, expected_token: str) -> Starlette:
    """Wrap an MCP Starlette app with the bearer-token authorization boundary."""
    app.add_middleware(BearerTokenMiddleware, expected_token=expected_token)
    return app
