"""Tests of the error responses with a real Uvicorn server on the loopback interface.

A transport inside the process cannot show what a server does with a body that is still arriving.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
import uvicorn
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from checkmate.common.config import ApiSettings, Settings
from checkmate.common.request_id import RequestIdFilter
from checkmate.main import create_app

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:5173"
LIMIT = 262_144
TOO_LARGE = {"error": "Request body too large", "code": "REQUEST_TOO_LARGE"}
URL = "/api/test-stockfish"
JSON_TYPE = "Content-Type: application/json"
WAIT_S = 20


class Recorder:
    """Keep the headers of each request as the server gives them to the application."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.headers: list[dict[bytes, bytes]] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            self.headers.append(dict(scope["headers"]))
        await self.app(scope, receive, send)


@asynccontextmanager
async def serving(app: ASGIApp) -> AsyncIterator[int]:
    """Serve an application on a free port, without its lifespan: no engine is needed."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_config=None)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(WAIT_S):
            while not server.started:  # noqa: ASYNC110  # Uvicorn has no event for it
                await asyncio.sleep(0.01)
        yield server.servers[0].sockets[0].getsockname()[1]
    finally:
        server.should_exit = True
        server.force_exit = True
        async with asyncio.timeout(WAIT_S):
            await task


async def exchange(
    port: int, request_line: str, headers: list[str], parts: list[bytes]
) -> tuple[int, dict[str, str], bytes]:
    """Send a request byte by byte and read the whole response."""
    async with asyncio.timeout(WAIT_S):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        try:
            head = [request_line, "Host: test", f"Origin: {ORIGIN}", *headers, "", ""]
            writer.write("\r\n".join(head).encode())
            for part in parts:
                writer.write(part)
            await writer.drain()
            status = int((await reader.readline()).split()[1])
            answer: dict[str, str] = {}
            while line := (await reader.readline()).rstrip(b"\r\n"):
                name, _, value = line.decode("latin-1").partition(":")
                answer[name.lower()] = value.strip()
            body = await reader.readexactly(int(answer["content-length"]))
        finally:
            writer.close()
    return status, answer, body


def chunked(size: int) -> list[bytes]:
    """Encode a body of some size in chunks, with its end."""
    parts = []
    while size:
        length = min(size, 65_536)
        parts.append(b"%x\r\n%s\r\n" % (length, b"a" * length))
        size -= length
    return [*parts, b"0\r\n\r\n"]


def assert_too_large(status: int, headers: dict[str, str], body: bytes) -> None:
    """Check the whole 413 of the contract, as the browser receives it."""
    assert status == 413
    assert headers["content-type"] == "application/json"
    assert headers["access-control-allow-origin"] == ORIGIN
    assert json.loads(body) == TOO_LARGE


async def test_declared_length_over_the_limit_is_rejected_before_the_body() -> None:
    """NFR-SEC-16: with `Content-Length`, the 413 comes before a single byte of the body."""
    app = Recorder(create_app())
    async with serving(app) as port:
        response = await exchange(
            port, f"POST {URL} HTTP/1.1", [JSON_TYPE, f"Content-Length: {LIMIT + 1}"], []
        )

    assert app.headers[0][b"content-length"] == str(LIMIT + 1).encode()
    assert_too_large(*response)


async def test_chunked_body_over_the_limit_is_rejected() -> None:
    """NFR-SEC-16: without `Content-Length`, the bytes are counted as they arrive."""
    app = Recorder(create_app())
    async with serving(app) as port:
        response = await exchange(
            port,
            f"POST {URL} HTTP/1.1",
            [JSON_TYPE, "Transfer-Encoding: chunked"],
            chunked(LIMIT + 1),
        )

    assert b"content-length" not in app.headers[0]
    assert app.headers[0][b"transfer-encoding"] == b"chunked"
    assert_too_large(*response)


async def test_chunked_body_over_the_limit_is_rejected_without_its_end() -> None:
    """NFR-SEC-16: the answer does not wait for the end of a body over the limit."""
    async with serving(create_app()) as port:
        response = await exchange(
            port,
            f"POST {URL} HTTP/1.1",
            [JSON_TYPE, "Transfer-Encoding: chunked"],
            chunked(LIMIT + 1)[:-1],
        )

    assert_too_large(*response)


async def test_false_length_beside_a_chunked_body_does_not_avoid_the_limit() -> None:
    """NFR-SEC-16: `Content-Length: 1` with a chunked body over the limit is still 413."""
    app = Recorder(create_app())
    async with serving(app) as port:
        response = await exchange(
            port,
            f"POST {URL} HTTP/1.1",
            [JSON_TYPE, "Content-Length: 1", "Transfer-Encoding: chunked"],
            chunked(LIMIT + 1),
        )

    assert app.headers[0][b"content-length"] == b"1"
    assert app.headers[0][b"transfer-encoding"] == b"chunked"
    assert_too_large(*response)


@pytest.mark.parametrize("framing", ["content-length", "chunked"])
async def test_client_that_leaves_halfway_through_the_body(framing: str) -> None:
    """NFR-SEC-16: an incomplete body never reaches the application, and nothing is answered."""
    app = create_app()
    handled: list[str] = []
    sent: list[Message] = []
    arrived = asyncio.Event()
    ended = asyncio.Event()

    # It reads no body, so only the middleware stands between it and half a request.
    @app.post("/api/spy")
    async def spy() -> None:
        handled.append("spy")

    async def probe(scope: Scope, receive: Receive, send: Send) -> None:
        async def watched_receive() -> Message:
            message = await receive()
            if message.get("body"):
                arrived.set()
            return message

        async def watched_send(message: Message) -> None:
            sent.append(message)
            await send(message)

        try:
            await app(scope, watched_receive, watched_send)
        finally:
            ended.set()

    if framing == "chunked":
        header, half = "Transfer-Encoding: chunked", b"5\r\nhello\r\n"
    else:
        header, half = "Content-Length: 10", b"hello"
    async with serving(probe) as port:
        async with asyncio.timeout(WAIT_S):
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            head = f"POST /api/spy HTTP/1.1\r\nHost: test\r\n{header}\r\n\r\n"
            writer.write(head.encode() + half)
            await arrived.wait()
            writer.close()
            await ended.wait()

    assert handled == []
    assert sent == []


@pytest.mark.parametrize("framing", ["content-length", "chunked"])
@pytest.mark.parametrize(("size", "too_large"), [(64, False), (65, True)])
async def test_configured_limit(framing: str, size: int, too_large: bool) -> None:
    """NFR-SEC-16: the limit and one byte more, with a small `api.max-body-bytes`."""
    app = create_app(Settings(api=ApiSettings(max_body_bytes=64)))
    async with serving(app) as port:
        if framing == "chunked":
            headers, parts = ["Transfer-Encoding: chunked"], chunked(size)
        else:
            headers, parts = [f"Content-Length: {size}"], [b"a" * size]
        status, answer, body = await exchange(
            port, f"POST {URL} HTTP/1.1", [JSON_TYPE, *headers], parts
        )

    if too_large:
        assert_too_large(status, answer, body)
    else:
        # Within the limit: the body is read, and it is not JSON.
        assert (status, json.loads(body)["code"]) == (400, "MALFORMED_REQUEST")


async def test_unexpected_error_on_the_server(caplog: pytest.LogCaptureFixture) -> None:
    """NFR-REL-03: 500 and CORS without details; the log has them and each identifier."""
    caplog.set_level(logging.ERROR)
    caplog.handler.addFilter(RequestIdFilter())
    caplog.handler.setFormatter(logging.Formatter("[%(request_id)s] %(message)s"))
    app = create_app()

    @app.get("/api/failure")
    async def failure() -> None:
        raise LookupError("secret detail")

    async with serving(app) as port:
        status, headers, body = await exchange(port, "GET /api/failure HTTP/1.1", [], [])
        await exchange(port, "GET /api/failure HTTP/1.1", [], [])

    assert status == 500
    assert headers["access-control-allow-origin"] == ORIGIN
    assert json.loads(body) == {"error": "Internal error", "code": "INTERNAL_ERROR"}
    identifiers = [
        line.split("]")[0].lstrip("[")
        for line in caplog.text.splitlines()
        if "Unexpected error in a GET request" in line
    ]
    # A different identifier for each request.
    assert [len(identifier) for identifier in identifiers] == [32, 32]
    assert len(set(identifiers)) == 2
    assert "secret detail" in caplog.text


@pytest.mark.parametrize(
    "request_line", ["POST /api/unknown", "GET /api/health", "GET /api/test-stockfish"]
)
async def test_chunked_body_over_the_limit_on_a_path_that_reads_no_body(
    request_line: str,
) -> None:
    """NFR-SEC-16: a body over the limit is rejected, whether or not its length is declared."""
    async with serving(create_app()) as port:
        response = await exchange(
            port,
            f"{request_line} HTTP/1.1",
            ["Transfer-Encoding: chunked"],
            chunked(LIMIT + 1),
        )

    assert_too_large(*response)
