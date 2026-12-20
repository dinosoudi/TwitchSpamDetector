from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self, code: str, message: str, status_code: int = 400, details: Any = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def error_payload(
    code: str, message: str, request_id: str, details: Any = None
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if details is not None:
        payload["details"] = details
    return payload


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    app_exc = (
        exc
        if isinstance(exc, AppError)
        else AppError("INTERNAL_ERROR", "Internal server error", 500)
    )
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=app_exc.status_code,
        content=error_payload(
            app_exc.code, app_exc.message, request_id, app_exc.details
        ),
    )


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    http_exc = (
        exc
        if isinstance(exc, HTTPException)
        else HTTPException(status_code=500, detail="Internal server error")
    )
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=http_exc.status_code,
        content=error_payload("HTTP_ERROR", str(http_exc.detail), request_id),
    )


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    validation_exc = (
        exc if isinstance(exc, RequestValidationError) else RequestValidationError([])
    )
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=422,
        content=error_payload(
            "VALIDATION_ERROR",
            "Request validation failed",
            request_id,
            [
                {"loc": item["loc"], "type": item["type"], "msg": item["msg"]}
                for item in validation_exc.errors()
            ],
        ),
    )


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=500,
        content=error_payload("INTERNAL_ERROR", "Internal server error", request_id),
    )
