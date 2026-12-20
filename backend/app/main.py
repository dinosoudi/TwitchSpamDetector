import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.exceptions import (
    AppError,
    app_error_handler,
    http_error_handler,
    unexpected_error_handler,
    validation_error_handler,
)
from app.core.redis import redis_client
from app.modules.auth.router import dev_router as dev_auth_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.sessions import SessionStore
from app.modules.auth.tokens import TokenService
from app.modules.catalogs.router import router as catalogs_router
from app.modules.channels.router import router as channels_router
from app.modules.detection.router import router as detection_router
from app.modules.history.router import router as history_router
from app.modules.moderation.router import dev_router as dev_cases_router
from app.modules.moderation.router import router as moderation_router
from app.modules.monitoring.locks import SessionLocks
from app.modules.monitoring.router import router as monitoring_router
from app.modules.monitoring.service import MonitoringService
from app.modules.sanctions.router import router as sanctions_router
from app.modules.sanctions.service import SanctionService
from app.modules.twitch.client import TwitchClient


def make_app(
    settings=None, database=SessionFactory, redis=redis_client, transport=None
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(timeout=8, transport=transport) as http:
            app.state.twitch = TwitchClient(settings, http)
            app.state.tokens = TokenService(
                app.state.twitch, app.state.sessions, database
            )
            locks = SessionLocks()
            app.state.sanctions = SanctionService(redis, app.state.tokens, locks)
            app.state.monitoring = MonitoringService(
                settings,
                database,
                redis,
                app.state.tokens,
                app.state.sanctions,
                locks,
            )
            await app.state.monitoring.startup()
            try:
                yield
            finally:
                await app.state.monitoring.shutdown()

    app = FastAPI(
        title=settings.app_name, version=settings.app_version, lifespan=lifespan
    )
    app.state.sessions = SessionStore(redis, settings)

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)

    @app.exception_handler(RedisError)
    @app.exception_handler(OperationalError)
    async def infrastructure_unavailable(request: Request, exc: Exception):
        return await app_error_handler(
            request, AppError("DEPENDENCY_UNAVAILABLE", "Storage is unavailable", 503)
        )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        if request.url.path.startswith("/api/v1/auth/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.environment}

    @app.get("/api/v1/health", tags=["System"])
    async def check_dependencies():
        try:
            async with database() as db:
                await db.execute(text("SELECT 1"))
            await redis.ping()
        except (OSError, RedisError, SQLAlchemyError) as error:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE", "Storage is unavailable", 503
            ) from error
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def readiness():
        await check_dependencies()
        return {"status": "ready"}

    for router in (
        auth_router,
        catalogs_router,
        channels_router,
        moderation_router,
        sanctions_router,
        history_router,
        monitoring_router,
    ):
        app.include_router(router, prefix="/api/v1")
    if settings.development:
        for router in (dev_auth_router, dev_cases_router, detection_router):
            app.include_router(router, prefix="/api/v1")
    return app


app = make_app()
