"""Error responses: every error has the body of section 7.2 of the requirements."""

import logging
from enum import Enum
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)


class ErrorCode(Enum):
    """Codes of section 7.2, each with its status and its message for the logs."""

    VALIDATION_ERROR = (HTTPStatus.BAD_REQUEST, "Invalid fields")
    MALFORMED_REQUEST = (HTTPStatus.BAD_REQUEST, "Malformed request")
    NOT_FOUND = (HTTPStatus.NOT_FOUND, "Not found")
    METHOD_NOT_ALLOWED = (HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed")
    REQUEST_TOO_LARGE = (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body too large")
    INTERNAL_ERROR = (HTTPStatus.INTERNAL_SERVER_ERROR, "Internal error")
    ENGINE_UNAVAILABLE = (HTTPStatus.SERVICE_UNAVAILABLE, "Engine unavailable")

    def __init__(self, status: HTTPStatus, message: str) -> None:
        self.status = status
        self.message = message


class FieldCode(Enum):
    """Codes of the fields of a `VALIDATION_ERROR`."""

    REQUIRED = "REQUIRED"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    INVALID = "INVALID"


class ErrorBody(BaseModel):
    """Body of every error. `fields` is present only in `VALIDATION_ERROR`."""

    error: str
    code: str
    fields: dict[str, FieldCode] | None = None


class ApiError(Exception):
    """Error of the application with a code of section 7.2."""

    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code.message)
        self.code = code


# Errors of the framework: unknown path, method not allowed, unreadable body.
FRAMEWORK_ERRORS = {
    HTTPStatus.BAD_REQUEST: ErrorCode.MALFORMED_REQUEST,
    HTTPStatus.NOT_FOUND: ErrorCode.NOT_FOUND,
    HTTPStatus.METHOD_NOT_ALLOWED: ErrorCode.METHOD_NOT_ALLOWED,
}

# Pydantic error types. Those of a wrong type end in one of these suffixes or are in the set; the
# rest are broken rules.
WRONG_TYPE_SUFFIXES = ("_type", "_parsing")
WRONG_TYPES = {"json_invalid", "string_unicode", "int_from_float"}
RANGE_TYPES = {"greater_than", "greater_than_equal", "less_than", "less_than_equal"}


def error_response(
    code: ErrorCode,
    fields: dict[str, FieldCode] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the response of an error."""
    body = ErrorBody(error=code.message, code=code.name, fields=fields)
    return JSONResponse(
        body.model_dump(mode="json", exclude_none=True), status_code=code.status, headers=headers
    )


def field_codes(error: RequestValidationError) -> dict[str, FieldCode] | None:
    """Return the code of each field that breaks a rule, or None if the request is malformed."""
    fields: dict[str, FieldCode] = {}
    for detail in error.errors():
        kind: str = detail["type"]
        # ("body",) is the body itself, and ("body", "fen") one of its fields.
        location: tuple[int | str, ...] = detail["loc"]
        if len(location) < 2 or kind in WRONG_TYPES or kind.endswith(WRONG_TYPE_SUFFIXES):
            return None
        if kind == "missing":
            code = FieldCode.REQUIRED
        elif kind in RANGE_TYPES:
            code = FieldCode.OUT_OF_RANGE
        else:
            code = FieldCode.INVALID
        fields.setdefault(str(location[1]), code)
    return fields


def register_error_handlers(app: FastAPI) -> None:
    """Make the application answer its errors and those of the framework with the common body."""

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(error.code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        fields = field_codes(error)
        if fields is None:
            return error_response(ErrorCode.MALFORMED_REQUEST)
        return error_response(ErrorCode.VALIDATION_ERROR, fields=fields)

    @app.exception_handler(HTTPException)
    async def handle_framework_error(request: Request, error: HTTPException) -> JSONResponse:
        code = FRAMEWORK_ERRORS.get(HTTPStatus(error.status_code))
        if code is None:
            # Not in the contract: `UnexpectedErrorMiddleware` logs it and answers 500.
            raise error
        # The headers include `Allow` when the method is not allowed.
        headers = dict(error.headers) if error.headers else None
        return error_response(code, headers=headers)


class UnexpectedErrorMiddleware:
    """Log every unexpected error and answer 500 `INTERNAL_ERROR` without details (NFR-REL-03).

    Starlette answers unexpected errors outside every middleware of the application, so without
    the CORS headers. This one goes inside CORS, and the browser can read the response.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the application and handle what it does not."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def watched_send(message: Message) -> None:
            nonlocal response_started
            response_started = response_started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, watched_send)
        except Exception:
            # The path is left out: it is text of the client.
            logger.exception("Unexpected error in a %s request", scope["method"])
            if response_started:
                # Too late for another response: the server closes the connection.
                raise
            await error_response(ErrorCode.INTERNAL_ERROR)(scope, receive, send)
