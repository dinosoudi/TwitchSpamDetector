import os
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.db import get_db_session
from app.main import make_app
from app.modules.detection.ml import runtime

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://twitch:twitch@127.0.0.1:5432/twitch_spam_detector_test",
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
ORIGIN = "http://test"


class TestServices:
    def __init__(self, db, redis):
        self.db = db
        self.redis = redis

    def app(self, upstream=None, *, environment="test"):
        settings = Settings(
            _env_file=None,
            APP_ENVIRONMENT=environment,
            app_origin=ORIGIN if environment == "test" else "https://test",
            twitch_client_id="test-client",
            twitch_client_secret="test-secret",
            twitch_token_key=Fernet.generate_key().decode(),
            retention_hmac_key=uuid4().hex,
            dev_key="development-fixture",
            twitch_redirect_uri=f"{ORIGIN}/api/v1/auth/twitch/callback",
        )

        def no_upstream(request):
            raise AssertionError(
                f"Unexpected external request: {request.method} {request.url.path}"
            )

        app = make_app(
            settings, self.db, self.redis, httpx.MockTransport(upstream or no_upstream)
        )

        async def db_dependency():
            async with self.db() as session:
                yield session

        app.dependency_overrides[get_db_session] = db_dependency
        return app


@pytest_asyncio.fixture
async def services():
    engine = create_async_engine(TEST_DATABASE_URL)
    redis = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        yield TestServices(async_sessionmaker(engine, expire_on_commit=False), redis)
    finally:
        await redis.aclose()
        await engine.dispose()


@pytest_asyncio.fixture
async def app_under_test(services):
    return services.app()


@pytest.fixture
def mock_ml(monkeypatch):
    calls = []

    def score(classifier, model, texts, variant):
        calls.extend((model.rule_id, item) for item in texts)
        return [0.5] * len(texts)

    monkeypatch.setattr(runtime, "load_classifier", lambda model, device: model)
    monkeypatch.setattr(runtime, "score_batch", score)
    return calls


@pytest_asyncio.fixture
async def simulated(app_under_test, request):
    app = app_under_test
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN
        ) as client,
    ):
        response = await client.post(
            "/api/v1/dev/session",
            headers={"X-Dev-Key": "development-fixture"},
            json={"profile": getattr(request, "param", "deterministic")},
        )
        assert response.status_code == 201, response.text
        dev = response.json()
        headers = {"Origin": ORIGIN, "X-CSRF-Token": dev["account"]["csrf_token"]}
        client.headers.update(headers)
        started = await client.post(
            "/api/v1/monitoring-sessions",
            json={
                "channel_id": dev["channel"]["id"],
                "source": "SIMULATED",
            },
        )
        assert started.status_code == 201, started.text
        data = {
            "account_id": dev["account"]["id"],
            "channel_id": dev["channel"]["id"],
            "session_id": started.json()["id"],
        }
        try:
            yield client, data, app.state
        finally:
            await client.post("/api/v1/auth/logout")


@pytest_asyncio.fixture
async def rest_data(simulated):
    return simulated[1]


@pytest_asyncio.fixture
async def client(simulated):
    return simulated[0]
