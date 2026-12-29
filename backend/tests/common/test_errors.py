"""Tests of the common error responses, CORS and the limit of the body."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from pydantic import BaseModel

from checkmate.common.request_id import request_id
from checkmate.main import create_app

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:5173"
LIMIT = 262_144
TOO_LARGE = {"error": "Request body too large", "code": "REQUEST_TOO_LARGE"}


class Text(BaseModel):
    """Body of the endpoint added by the tests."""

    text: str


def app_with_test_endpoints() -> FastAPI:
    """Add an endpoint that reads a body."""
    app = create_app()

    @app.post("/api/length")
    async def length(body: Text) -> int:
        return len(body.text)

    return app


async def request(app: FastAPI, method: str, path: str, **kwargs: object) -> Response:
    """Send a request from the origin of the frontend."""
    # The errors must be answered inside the application, so the transport hides none.
    transport = ASGITransport(app=app)
    headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
    async with AsyncClient(transport=transport, base_url="http://test", headers=headers) as client:
        return await client.request(method, path, **kwargs)  # type: ignore[arg-type]  # httpx options


def json_of(size: int) -> bytes:
    """Build a valid JSON body of an exact size."""
    return b'{"text": "%s"}' % (b"a" * (size - len(b'{"text": ""}')))


async def chunks(content: bytes) -> AsyncIterator[bytes]:
    """Give a body in parts. HTTPX sends it without `Content-Length`."""
    for start in range(0, len(content), 65_536):
        yield content[start : start + 65_536]


@pytest.mark.parametrize("path", ["/api/unknown", "/api/health/", "/"])
async def test_unknown_path(path: str) -> None:
    """Section 7.2: a path that does not exist, also by a final slash, answers `NOT_FOUND`."""
    response = await request(create_app(), "GET", path)

    assert (response.status_code, response.json()) == (
        404,
        {"error": "Not found", "code": "NOT_FOUND"},
    )
    # The identifier of the request does not outlive it (NFR-REL-03).
    assert request_id.get() == "-"


@pytest.mark.parametrize(
    ("method", "path", "allowed"),
    [("GET", "/api/test-stockfish", "POST"), ("POST", "/api/health", "GET")],
)
async def test_method_not_allowed(method: str, path: str, allowed: str) -> None:
    """Section 7.2: `METHOD_NOT_ALLOWED` tells the allowed methods."""
    response = await request(create_app(), method, path)

    assert (response.status_code, response.json()) == (
        405,
        {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"},
    )
    assert response.headers["allow"] == allowed


@pytest.mark.parametrize("chunked", [False, True], ids=["content-length", "chunked"])
async def test_body_over_the_limit(chunked: bool) -> None:
    """NFR-SEC-16: 413 with the common body and CORS, with and without `Content-Length`."""
    content = json_of(LIMIT + 1)

    response = await request(
        app_with_test_endpoints(),
        "POST",
        "/api/length",
        content=chunks(content) if chunked else content,
    )

    assert ("content-length" in response.request.headers) is not chunked
    assert (response.status_code, response.json()) == (413, TOO_LARGE)
    assert response.headers["content-type"] == "application/json"
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("chunked", [False, True], ids=["content-length", "chunked"])
async def test_body_of_exactly_the_limit(chunked: bool) -> None:
    """NFR-SEC-16: `api.max-body-bytes` is the largest size accepted."""
    content = json_of(LIMIT)

    response = await request(
        app_with_test_endpoints(),
        "POST",
        "/api/length",
        content=chunks(content) if chunked else content,
    )

    assert response.status_code == 200


@pytest.mark.parametrize("declared", ["1", "many", "9" * 5000])
async def test_false_length_does_not_avoid_the_limit(declared: str) -> None:
    """NFR-SEC-16: the bytes received are counted, whatever the request declares."""
    response = await request(
        app_with_test_endpoints(),
        "POST",
        "/api/length",
        content=json_of(LIMIT + 1),
        headers={"Content-Length": declared},
    )

    assert (response.status_code, response.json()) == (413, TOO_LARGE)
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize(("method", "path"), [("POST", "/api/unknown"), ("GET", "/api/health")])
async def test_declared_length_is_checked_on_every_path(method: str, path: str) -> None:
    """NFR-SEC-16: the limit does not depend on the endpoint."""
    response = await request(create_app(), method, path, content=b"a" * (LIMIT + 1))

    assert (response.status_code, response.json()) == (413, TOO_LARGE)
    assert response.headers["access-control-allow-origin"] == ORIGIN


async def test_cors_of_the_frontend() -> None:
    """API-03: the browser may call the API from the configured origin."""
    app = create_app()

    preflight = await request(
        app,
        "OPTIONS",
        "/api/test-stockfish",
        headers={
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    response = await request(app, "GET", "/api/health")

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


async def test_cors_of_another_origin() -> None:
    """API-03: any other origin is not allowed."""
    other = {"Origin": "http://localhost:5174", "Access-Control-Request-Method": "POST"}
    app = create_app()

    preflight = await request(app, "OPTIONS", "/api/test-stockfish", headers=other)
    response = await request(app, "GET", "/api/health", headers=other)

    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-origin" not in response.headers
