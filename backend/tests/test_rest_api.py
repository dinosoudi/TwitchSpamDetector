from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.db import get_db_session
from app.main import app

DATABASE_URL = "postgresql://twitch:twitch@127.0.0.1:5432/twitch_spam_detector"


@pytest_asyncio.fixture
async def rest_data():
    account_id = uuid4()
    channel_id = uuid4()
    session_id = uuid4()
    conn = await asyncpg.connect(DATABASE_URL)

    await conn.execute(
        """
        INSERT INTO accounts(id,twitch_user_id,login,display_name)
        VALUES($1,$2,'test_account','Test Account')
        """,
        account_id,
        f"test-{account_id}",
    )
    await conn.execute(
        """
        INSERT INTO channels(id,twitch_channel_id,login,display_name)
        VALUES($1,$2,'test_channel','Test Channel')
        """,
        channel_id,
        f"channel-{channel_id}",
    )
    await conn.execute(
        """
        INSERT INTO channel_settings(account_id,channel_id)
        VALUES($1,$2)
        """,
        account_id,
        channel_id,
    )
    await conn.execute(
        """
        INSERT INTO monitoring_sessions
        (id,account_id,channel_id,source,mode,mode_epoch,status,connection_status)
        VALUES($1,$2,$3,'SIMULATED','OBSERVATION',1,'RUNNING','CONNECTED')
        """,
        session_id,
        account_id,
        channel_id,
    )

    yield {
        "account_id": str(account_id),
        "channel_id": str(channel_id),
        "session_id": str(session_id),
    }

    await conn.execute(
        "DELETE FROM sanctions WHERE case_id IN (SELECT id FROM moderation_cases WHERE account_id=$1)",
        account_id,
    )
    await conn.execute(
        "DELETE FROM violations WHERE case_id IN (SELECT id FROM moderation_cases WHERE account_id=$1)",
        account_id,
    )
    await conn.execute("DELETE FROM moderation_cases WHERE account_id=$1", account_id)
    await conn.execute(
        "DELETE FROM monitoring_sessions WHERE account_id=$1", account_id
    )
    await conn.execute("DELETE FROM channel_settings WHERE account_id=$1", account_id)
    await conn.execute("DELETE FROM channels WHERE id=$1", channel_id)
    await conn.execute("DELETE FROM accounts WHERE id=$1", account_id)
    await conn.close()


@pytest_asyncio.fixture
async def client(rest_data):
    test_engine = create_async_engine(
        "postgresql+asyncpg://twitch:twitch@127.0.0.1:5432/twitch_spam_detector",
        poolclass=NullPool,
    )
    test_sessions = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_db_session():
        async with test_sessions() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    headers = {
        "X-Account-ID": rest_data["account_id"],
        "X-Environment": "development",
    }
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", headers=headers
    ) as http:
        yield http

    app.dependency_overrides.pop(get_db_session, None)
    await test_engine.dispose()


@pytest.mark.asyncio
async def test_rules_catalog(client):
    response = await client.get("/api/v1/catalogs/rules")
    assert response.status_code == 200
    rules = response.json()
    assert [rule["id"] for rule in rules] == [1, 2, 3, 4]


@pytest.mark.asyncio
async def test_dev_case_list_detail_and_history(client, rest_data):
    create = await client.post(
        "/api/v1/moderation-cases",
        json={
            "session_id": rest_data["session_id"],
            "message_id": "message-001",
            "twitch_user_id": "user-123",
            "username": "tester",
            "message_content": "hola mundo",
            "violated_rule_ids": [1, 4],
        },
    )
    assert create.status_code == 201
    case = create.json()

    detail = await client.get(f"/api/v1/moderation-cases/{case['id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "CONFIRMED"

    listing = await client.get(
        "/api/v1/moderation-cases", params={"source": "SIMULATED"}
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    history = await client.get(
        f"/api/v1/channels/{rest_data['channel_id']}/users/user-123/history",
        params={"source": "SIMULATED"},
    )
    assert history.status_code == 200
    assert history.json()["confirmed_violations"] == 2


@pytest.mark.asyncio
async def test_sanctions_are_listed_without_external_dispatch(client, rest_data):
    create = await client.post(
        "/api/v1/moderation-cases",
        json={
            "session_id": rest_data["session_id"],
            "message_id": "message-002",
            "twitch_user_id": "user-456",
            "username": "tester2",
            "message_content": "mensaje sintético",
            "violated_rule_ids": [2],
        },
    )
    assert create.status_code == 201
    case = create.json()

    listing = await client.get("/api/v1/sanctions")
    assert listing.status_code == 200
    sanctions = listing.json()["items"]
    assert len(sanctions) == 1
    assert sanctions[0]["status"] == "SIMULATED"

    real_request = await client.post(
        "/api/v1/sanctions",
        json={"case_id": case["id"]},
    )
    assert real_request.status_code == 202 or real_request.status_code == 501
