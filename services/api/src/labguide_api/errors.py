import logging
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


logger = logging.getLogger(__name__)


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    trace_id = str(uuid4())
    logger.warning("api_error code=%s trace_id=%s", code, trace_id)
    headers = {"Cache-Control": "no-store"}
    if code == "request_in_progress":
        headers["Retry-After"] = "1"
    return JSONResponse(status_code=status, headers=headers, content={
        "error": {"code": code, "message": message, "trace_id": trace_id},
    })


async def api_error_handler(request: Request, error: APIError) -> JSONResponse:
    return error_response(error.status, error.code, error.message)


async def validation_error_handler(request: Request, error: RequestValidationError) -> JSONResponse:
    # Pydantic errors include the submitted value. Do not echo source code or raw bodies.
    return error_response(422, "invalid_request", "Check the request fields, code size and Idempotency-Key.")


async def database_error_handler(request: Request, error: Exception) -> JSONResponse:
    return error_response(503, "database_unavailable", "Database is not ready.")
