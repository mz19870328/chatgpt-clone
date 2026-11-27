import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from garmin_connector.gate import SecretPathGate, validate_secret

SECRET = "a" * 40


def inner_app():
    async def mcp(request):
        return PlainTextResponse(f"mcp:{request.url.path}")

    async def health(request):
        return PlainTextResponse("ok")

    return Starlette(routes=[Route("/mcp", mcp, methods=["GET", "POST"]), Route("/healthz", health)])


@pytest.fixture
def client():
    return TestClient(SecretPathGate(inner_app(), SECRET), follow_redirects=False)


def test_secret_path_reaches_mcp(client):
    r = client.post(f"/{SECRET}/mcp")
    assert r.status_code == 200 and r.text == "mcp:/mcp"
    assert client.post(f"/{SECRET}/mcp/").text == "mcp:/mcp"


@pytest.mark.parametrize("path", [
    "/mcp", "/", "/readyz", f"/{SECRET}", f"/{SECRET}/", f"/{SECRET}/other",
    f"/{'b' * 40}/mcp", f"/{SECRET[:-1]}/mcp", "/.well-known/oauth-protected-resource",
    f"/{SECRET}/mcp/extra",
])
def test_everything_else_is_404(client, path):
    assert client.post(path).status_code == 404
    assert client.get(path).status_code == 404


def test_healthz_open(client):
    assert client.get("/healthz").text == "ok"


@pytest.mark.parametrize("bad", ["", "kort", "x" * 31, "a" * 31 + "!", "a/b" * 20])
def test_weak_secrets_rejected(bad):
    with pytest.raises(ValueError):
        validate_secret(bad)


def test_lifespan_passes_through():
    events = []

    async def app(scope, receive, send):
        events.append(scope["type"])

    import asyncio
    asyncio.run(SecretPathGate(app, SECRET)({"type": "lifespan"}, None, None))
    assert events == ["lifespan"]
