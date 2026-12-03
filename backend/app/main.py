import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import engine
from app.core.exceptions import (
    AppError,
    app_error_handler,
    http_error_handler,
    unexpected_error_handler,
    validation_error_handler,
)
from app.core.redis import redis_client
from app.modules.catalogs.router import router as catalogs_router
from app.modules.history.router import router as history_router
from app.modules.moderation.router import router as moderation_router
from app.modules.sanctions.router import router as sanctions_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version=settings.app_version)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(HTTPException, http_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


@app.get("/health/ready", tags=["health"])
async def readiness():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    await redis_client.ping()
    return {"status": "ready"}


app.include_router(catalogs_router, prefix="/api/v1")
app.include_router(moderation_router, prefix="/api/v1")
app.include_router(sanctions_router, prefix="/api/v1")
app.include_router(history_router, prefix="/api/v1")
