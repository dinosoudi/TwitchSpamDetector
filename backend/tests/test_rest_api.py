import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import yaml
from redis.exceptions import RedisError


@pytest.mark.parametrize("environment", ["test", "production"])
def test_versioned_routes_match_openapi(services, environment):
    contract = Path(__file__).resolve().parents[2] / "docs" / "openapi.yaml"
    spec = yaml.safe_load(contract.read_text(encoding="utf-8"))
    prefix = spec["servers"][0]["url"]
    expected = {
        (prefix + path, method)
        for path, operations in spec["paths"].items()
        for method, operation in operations.items()
        if environment == "test" or not operation.get("x-dev-only")
    }
    registered = services.app(environment=environment).openapi()["paths"]
    actual = {
        (path, method)
        for path, operations in registered.items()
        if path.startswith(prefix + "/")
        for method in operations
    }
    assert actual == expected


@pytest.mark.asyncio
async def test_readiness_and_private_catalog(services, monkeypatch):
    app = services.app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as browser:
        assert (await browser.get("/api/v1/health")).json() == {"status": "ok"}
        assert (await browser.get("/health/ready")).json() == {"status": "ready"}
        assert (await browser.get("/api/v1/catalogs/rules")).status_code == 401
        monkeypatch.setattr(services.redis, "ping", AsyncMock(side_effect=RedisError()))
        response = await browser.get("/api/v1/health")
        assert response.status_code == 503
        assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


@pytest.mark.asyncio
async def test_interleaved_repetition_and_user_history(simulated, app_under_test):
    client, data, state = simulated
    path = f"/api/v1/monitoring-sessions/{data['session_id']}"
    messages = [
        "saludo inicial",
        "azul",
        "verde claro",
        "azul",
        "verdes claro",
        "azul",
        "verde claro",
        "azul",
        "verde claro",
        "azul",
        "verde claro",
        "azul",
    ]
    for index, message in enumerate(messages, start=1):
        accepted = await client.post(
            f"{path}/messages",
            json={
                "message_id": str(index),
                "twitch_user_id": "123",
                "username": "FirstName" if index < 11 else "NewName",
                "message_content": message,
            },
        )
        assert accepted.status_code == 202
    await asyncio.wait_for(state.monitoring.queue.join(), 5)
    metrics = (await client.get(f"{path}/statistics")).json()
    assert metrics["messages_analyzed"] == metrics["unique_messages"] == 12
    assert metrics["cases_confirmed"] == metrics["sanctions_simulated"] == 4
    assert metrics["sanctions_real_applied_total"] == metrics["processing_errors"] == 0
    cases = (await client.get("/api/v1/moderation-cases")).json()["items"]
    assert {case["message_id"] for case in cases} == {"8", "10", "11", "12"}
    assert all([v["rule_id"] for v in case["violations"]] == [4] for case in cases)

    users = f"/api/v1/channels/{data['channel_id']}/users"
    source = {"source": "SIMULATED"}
    for query in ("123", "newname"):
        result = (await client.get(users, params={**source, "q": query})).json()
        assert result["total"] == len(result["items"]) == 1
        assert result["items"][0]["username_snapshot"] == "NewName"
    for query in ("name", "%"):
        result = (await client.get(users, params={**source, "q": query})).json()
        assert result["total"] == 0
    sanctions = f"{users}/123/sanctions"
    assert (await client.get(sanctions)).json()["total"] == 0
    first_page = await client.get(
        sanctions,
        params={
            **source,
            "status": "SIMULATED",
            "execution_mode": "OBSERVATION",
            "page_size": 2,
        },
    )
    assert first_page.json()["total"] == 4
    assert len(first_page.json()["items"]) == 2
    assert all(row["duration_seconds"] == 300 for row in first_page.json()["items"])
    assert (await client.get(sanctions, params={**source, "status": "FAILED"})).json()[
        "total"
    ] == 0
    assert (
        await client.get(sanctions, params={"status": "invalid"})
    ).status_code == 422
    assert (await client.get(f"{users}/456/sanctions", params=source)).json()[
        "total"
    ] == 0
    assert (await client.get(f"{users}/123/violations", params=source)).json()[
        "total"
    ] == 4

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_under_test), base_url="http://test"
    ) as other:
        dev = await other.post(
            "/api/v1/dev/session", headers={"X-Dev-Key": "development-fixture"}, json={}
        )
        assert dev.status_code == 201
        assert (await other.get(sanctions, params=source)).status_code == 404
        assert (await other.get(f"{path}/statistics")).status_code == 404
        await other.post(
            "/api/v1/auth/logout",
            headers={
                "Origin": "http://test",
                "X-CSRF-Token": dev.json()["account"]["csrf_token"],
            },
        )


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
    assert real_request.status_code == 202
    assert real_request.json()["status"] == "SIMULATED"
