import asyncio
from dataclasses import replace
from uuid import uuid4

import pytest

from app.modules.detection.contract import DetectionContext
from app.modules.detection.links import (
    UnauthorizedLinkDetector,
    extract_urls,
    is_allowed,
    normalize_url,
)
from app.modules.detection.repetition import (
    MessageRepetitionDetector,
    normalize_message,
    register_delivery,
)


def context(**changes):
    initial = DetectionContext(
        account_id=str(uuid4()),
        channel_id=str(uuid4()),
        session_id=str(uuid4()),
        source="SIMULATED",
        twitch_user_id="user",
        username="tester",
        message_id="message",
        message_content="Hola chat",
    )
    return replace(initial, **changes)


@pytest.mark.asyncio
async def test_unauthorized_link_detects_bare_and_http_urls():
    entry = context(message_content="visita evil.com y https://bad.example/x")
    result = await UnauthorizedLinkDetector().detect(entry)
    assert result.detected
    assert result.rule_id == 1
    assert result.evidence["urls"] == ["evil.com", "https://bad.example/x"]


def test_allowed_domain_is_exact_not_subdomain_or_prefix():
    allowed = ("example.com",)
    assert is_allowed("example.com", allowed, ())
    assert is_allowed("https://EXAMPLE.com./page", allowed, ())
    assert is_allowed("https://example.com:443/page", (), ("https://example.com/page",))
    assert not is_allowed("evil-example.com", allowed, ())
    assert not is_allowed("sub.example.com", allowed, ())
    assert not is_allowed("https://example.com@evil.com", allowed, ())
    assert not is_allowed(
        "https://example.com/page/", (), ("https://example.com/page",)
    )
    assert not is_allowed("https://example.com/?q=1", (), ("https://example.com/?q=2",))
    assert not is_allowed("https://faß.de", ("fass.de",), ())
    assert is_allowed("https://faß.de", ("xn--fa-hia.de",), ())


def test_normalize_url_and_message():
    assert normalize_url("WWW.Example.COM/page/") == "https://www.example.com/page/"
    assert normalize_message("  Hola\tMUY   Repetido  ") == "hola muy repetido"
    assert normalize_message("ＡＢＣ") == "abc"
    assert extract_urls("correo persona@host.com versión v1.23 texto.unido") == []
    assert extract_urls(
        "Mira (https://bad.test/a(b)), https://allowed.com@evil.com."
    ) == [
        "https://bad.test/a(b)",
        "https://allowed.com@evil.com",
    ]
    assert extract_urls("www.example.com?arg=test https://example.com:99999/") == [
        "www.example.com?arg=test"
    ]
    assert extract_urls("visita ejemplo。com") == ["ejemplo。com"]


@pytest.mark.asyncio
async def test_repetition_window_and_isolation(services):
    detector = MessageRepetitionDetector(services.redis)
    base = context(received_clock=100)
    for i, time in enumerate((100, 119, 130, 159.9)):
        result = await detector.detect(
            replace(base, message_id=str(i), received_clock=time)
        )
        assert result.detected is (i == 3)
    result = await detector.detect(replace(base, message_id="3", received_clock=159.9))
    assert result.evidence["count_in_window"] == 4
    at_boundary = await detector.detect(
        replace(base, received_clock=160, message_id="4")
    )
    assert at_boundary.evidence["count_in_window"] == 4
    for change in (
        {"twitch_user_id": "other"},
        {"session_id": str(uuid4())},
        {"channel_id": str(uuid4())},
        {"account_id": str(uuid4())},
        {"source": "TWITCH"},
    ):
        result = await detector.detect(replace(base, received_clock=160, **change))
        assert result.evidence["count_in_window"] == 1
    after = await detector.detect(replace(base, message_id="next", received_clock=220))
    assert not after.detected and after.evidence["count_in_window"] == 1
    keys = [
        key
        async for key in services.redis.scan_iter(
            match=f"repeat:{base.account_id}:{base.channel_id}:*"
        )
    ]
    assert keys and all(
        ttl > 0
        for ttl in await asyncio.gather(*(services.redis.ttl(key) for key in keys))
    )


@pytest.mark.asyncio
async def test_redis_claim_is_atomic_and_spans_sessions(services):
    base = context()
    claims = await asyncio.gather(
        *(register_delivery(services.redis, base, 300) for _ in range(10))
    )
    assert claims.count(True) == 1
    assert not await register_delivery(
        services.redis, replace(base, session_id=str(uuid4())), 300
    )
    assert await register_delivery(services.redis, replace(base, source="TWITCH"), 300)


@pytest.mark.asyncio
async def test_simulated_pipeline_deduplicates_and_sums_catalog_rules(simulated):
    client, data, state = simulated
    path = f"/api/v1/monitoring-sessions/{data['session_id']}"
    for index in range(4):
        payload = {
            "message_id": str(index),
            "twitch_user_id": "1234",
            "username": "viewer",
            "message_content": "    Visita example.com    "
            if index == 0
            else "visita example.com",
        }
        response = await client.post(f"{path}/messages", json=payload)
        assert response.status_code == 202, response.text
        assert response.json()["status"] == "QUEUED"
    duplicate = await client.post(f"{path}/messages", json=payload)
    assert duplicate.status_code == 202 and duplicate.json()["status"] == "DUPLICATE"
    await asyncio.wait_for(state.monitoring.queue.join(), timeout=3)
    cases = (await client.get("/api/v1/moderation-cases")).json()["items"]
    assert len(cases) == 4
    assert [violation["rule_id"] for violation in cases[0]["violations"]] == [1, 4]
    assert cases[0]["confirmed_duration_seconds"] == 1200
    sanctions = (await client.get("/api/v1/sanctions")).json()["items"]
    assert {row["status"] for row in sanctions} == {"SIMULATED"}
    assert sanctions[0]["duration_seconds"] == 1200
    metrics_response = await client.get(f"{path}/statistics")
    assert metrics_response.status_code == 200, metrics_response.text
    metrics = metrics_response.json()
    assert metrics["messages_received"] == 5
    assert metrics["duplicate_messages"] == 1
    assert metrics["messages_analyzed"] == 4
    assert metrics["pending_messages"] == 0
    assert (
        await client.patch(
            f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
        )
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/sanctions/{sanctions[0]['id']}/revoke")
    ).status_code == 409
    repeated = await client.post("/api/v1/sanctions", json={"case_id": cases[0]["id"]})
    assert repeated.status_code == 202 and repeated.json()["status"] == "SIMULATED"
