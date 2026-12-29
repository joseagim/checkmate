"""Identifier of the current request, shown in every line of the log (NFR-REL-03)."""

import logging
from contextvars import ContextVar
from uuid import uuid4

from starlette.types import ASGIApp, Receive, Scope, Send

# "-": the message does not belong to a request.
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Add the identifier of the current request to each record, as `request_id`."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Keep every record."""
        record.request_id = request_id.get()
        return True


class RequestIdMiddleware:
    """Give each request a new identifier. The client neither chooses it nor sees it."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the application with an identifier of its own."""
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        token = request_id.set(uuid4().hex)
        try:
            await self.app(scope, receive, send)
        finally:
            request_id.reset(token)
