from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from magent.mcp_tools.auth import with_auth_boundary


def _build_test_app() -> Starlette:
    async def protected(_request):
        return JSONResponse({"ok": True})

    async def healthz(_request):
        return JSONResponse({"status": "ok"})

    app = Starlette(routes=[Route("/protected", protected), Route("/healthz", healthz)])
    return with_auth_boundary(app, expected_token="secret-token")


def test_missing_auth_header_rejected():
    client = TestClient(_build_test_app())
    response = client.get("/protected")
    assert response.status_code == 401


def test_wrong_token_rejected():
    client = TestClient(_build_test_app())
    response = client.get("/protected", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401


def test_correct_token_allowed():
    client = TestClient(_build_test_app())
    response = client.get("/protected", headers={"Authorization": "Bearer secret-token"})
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_healthz_does_not_require_auth():
    client = TestClient(_build_test_app())
    response = client.get("/healthz")
    assert response.status_code == 200
