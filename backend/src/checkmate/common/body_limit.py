"""Limit of the size of request bodies (NFR-SEC-16).

`FastAPI(max_body_size=...)` is not used: it answers a declared length over the limit in plain text
and outside CORS, so the browser could not read the error.
"""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from checkmate.common.errors import ErrorCode, error_response


def declared_length(scope: Scope) -> int:
    """Return the `Content-Length` of a request, or 0 if it has none that can be read."""
    try:
        return int(Headers(scope=scope).get("content-length", "0"))
    except ValueError:
        return 0


class BodyLimitMiddleware:
    """Answer 413 `REQUEST_TOO_LARGE` to a body over the limit. It goes inside CORS.

    The body is read here, before the application runs, so that the limit also holds for the paths
    that never read it. A declared length is used only to reject sooner, never trusted.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Read the body up to the limit and give it to the application in one message."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        too_large = error_response(ErrorCode.REQUEST_TOO_LARGE)
        if declared_length(scope) > self.max_bytes:
            await too_large(scope, receive, send)
            return

        # One buffer and not a list of messages, so that many tiny chunks take no more memory.
        body = bytearray()
        more_body = True
        while more_body:
            # Without a body, the server gives an empty message at once.
            message = await receive()
            if message["type"] == "http.disconnect":
                # Nobody waits for an answer, and an incomplete request must not be handled.
                return
            chunk: bytes = message.get("body", b"")
            if len(body) + len(chunk) > self.max_bytes:
                await too_large(scope, receive, send)
                return
            body += chunk
            more_body = message.get("more_body", False)

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                # What comes after the body: the disconnection of the client.
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
