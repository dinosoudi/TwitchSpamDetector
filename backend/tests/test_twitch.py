import asyncio
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from app.modules.auth.sessions import SESSION_COOKIE, STATE_COOKIE
from app.modules.twitch.client import MANAGE_TIMEOUTS, READ_CHAT, READ_MODERATED
from app.modules.twitch.eventsub import EVENTSUB_URL, EventSub

ORIGIN = "http://test"
LOGIN = "/api/v1/auth/twitch/login"
CALLBACK = "/api/v1/auth/twitch/callback"


class FakeSocket:
    def __init__(self, name):
        self.name = name
        self.frames = asyncio.Queue()
        self.closed = False

    async def recv(self):
        return json.dumps(await self.frames.get())

    async def close(self):
        self.closed = True

    def send(self, kind, payload=None):
        self.frames.put_nowait(
            {"metadata": {"message_type": kind}, "payload": payload or {}}
        )

    def chat(
        self,
        broadcaster,
        message_id,
        *,
        user="42",
        badges=(),
        content="Visita evil.com",
    ):
        self.send(
            "notification",
            {
                "subscription": {"type": "channel.chat.message"},
                "event": {
                    "broadcaster_user_id": broadcaster,
                    "message_id": message_id,
                    "chatter_user_id": user,
                    "chatter_user_login": "viewer",
                    "message": {"text": content},
                    "badges": badges,
                },
            },
        )


class MockTwitch:
    def __init__(self):
        self.broadcaster = str(uuid4().int % (10**12))
        self.calls = []
        self.socket = FakeSocket("first")
        self.next_socket = FakeSocket("second")
        self.subscriptions = []
        self.timeouts = []
        self.revocations = []
        self.current_bans = {}
        self.active_access = "active-access"
        self.refresh_requested = []
        self.write_status = None
        self.revoked = set()

    async def open_socket(self, url):
        socket = self.socket if url == EVENTSUB_URL else self.next_socket
        return socket, socket.name, 5

    def install_sockets(self, monkeypatch):
        upstream = self

        async def open_socket(_receiver, url):
            return await upstream.open_socket(url)

        monkeypatch.setattr(EventSub, "open_socket", open_socket)

    def __call__(self, request):
        path = request.url.path
        access = request.headers.get("Authorization", "").split(" ")[-1]
        self.calls.append((request.method, path))
        if path == "/oauth2/token":
            grant = parse_qs(request.content.decode())
            if grant["grant_type"] == ["refresh_token"]:
                self.refresh_requested.append(grant["refresh_token"][0])
                token = "refreshed-access"
            elif grant.get("code") == ["upgrade"]:
                token = self.active_access
            elif grant.get("code") == ["wrong-account"]:
                token = "other-access"
            else:
                token = "read-access"
            return httpx.Response(
                200, json={"access_token": token, "refresh_token": f"refresh-{token}"}
            )
        if path == "/oauth2/validate":
            if access in self.revoked:
                return httpx.Response(401)
            scopes = [READ_CHAT]
            if access != "read-access":
                scopes += [MANAGE_TIMEOUTS, READ_MODERATED]
            return httpx.Response(
                200,
                json={
                    "client_id": "test-client",
                    "login": "teststream",
                    "user_id": "99999"
                    if access == "other-access"
                    else self.broadcaster,
                    "scopes": scopes,
                    "expires_in": 1000,
                },
            )
        if path == "/helix/users":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": self.broadcaster,
                            "login": "teststream",
                            "display_name": "Test Stream",
                        }
                    ]
                },
            )
        if path == "/helix/eventsub/subscriptions":
            self.subscriptions.append(json.loads(request.content))
            return httpx.Response(202, json={"data": [{"status": "enabled"}]})
        if path == "/helix/moderation/banned":
            user = request.url.params["user_id"]
            return httpx.Response(
                200,
                json={
                    "data": [self.current_bans[user]]
                    if user in self.current_bans
                    else []
                },
            )
        if path == "/helix/moderation/bans" and request.method == "POST":
            data = json.loads(request.content)["data"]
            self.timeouts.append(data)
            if self.write_status == "timeout":
                raise httpx.ReadTimeout("simulated timeout", request=request)
            if self.write_status:
                return httpx.Response(
                    self.write_status, headers={"Ratelimit-Reset": "1800000000"}
                )
            start = datetime.now(UTC)
            end = start + timedelta(seconds=data["duration"])
            self.current_bans[data["user_id"]] = {
                "user_id": data["user_id"],
                "moderator_id": self.broadcaster,
                "reason": data["reason"],
                "created_at": start.isoformat(),
                "expires_at": end.isoformat(),
            }
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "broadcaster_id": self.broadcaster,
                            "moderator_id": self.broadcaster,
                            "user_id": data["user_id"],
                            "created_at": start.isoformat(),
                            "end_time": end.isoformat(),
                        }
                    ]
                },
            )
        if path == "/helix/moderation/bans" and request.method == "DELETE":
            self.revocations.append(request.url.params["user_id"])
            if self.write_status == "timeout":
                raise httpx.ReadTimeout("simulated timeout", request=request)
            if self.write_status:
                return httpx.Response(self.write_status)
            return httpx.Response(204)
        raise AssertionError(f"Unexpected Twitch request: {request.method} {path}")


async def get_csrf(client):
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": me.json()["csrf_token"]})
    return me.json()


async def login(client):
    redirect = await client.get(LOGIN)
    assert redirect.status_code == 302
    params = httpx.URL(redirect.headers["Location"]).params
    assert set(params["scope"].split()) == {READ_CHAT}
    assert "client_secret" not in params
    response = await client.get(
        CALLBACK, params={"state": params["state"], "code": "read"}
    )
    assert response.status_code == 303, response.text
    assert response.headers["Location"] == "/channels/select"
    assert "HttpOnly" in response.headers["Set-Cookie"]
    return await get_csrf(client)


async def upgrade(client, code="upgrade"):
    response = await client.post("/api/v1/auth/twitch/authorize-moderation")
    assert response.status_code == 200, response.text
    params = httpx.URL(response.json()["authorization_url"]).params
    assert set(params["scope"].split()) == {READ_CHAT, MANAGE_TIMEOUTS, READ_MODERATED}
    return await client.get(CALLBACK, params={"state": params["state"], "code": code})


async def wait_for_value(read, condition):
    async with asyncio.timeout(4):
        while True:
            value = await read()
            if condition(value):
                return value
            await asyncio.sleep(0.015)


async def list_sanctions(client):
    response = await client.get("/api/v1/sanctions")
    assert response.status_code == 200, response.text
    return response.json()["items"]


async def start_live(client):
    resolved = await client.post(
        "/api/v1/channels/resolve", json={"channel": "https://www.twitch.tv/teststream"}
    )
    assert resolved.status_code == 200, resolved.text
    channel = resolved.json()
    started = await client.post(
        "/api/v1/monitoring-sessions", json={"channel_id": channel["id"]}
    )
    assert started.status_code == 201, started.text
    assert started.json()["mode"] == "OBSERVATION"
    path = f"/api/v1/monitoring-sessions/{started.json()['id']}"

    async def status():
        return (await client.get(path)).json()["connection_status"]

    await wait_for_value(status, lambda value: value == "CONNECTED")
    return path


@pytest.mark.asyncio
async def test_oauth_browser_binding_csrf_rotation_refresh_and_revocation(services):
    upstream = MockTwitch()
    app = services.app(upstream)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as browser:
            redirect = await browser.get(LOGIN)
            state = httpx.URL(redirect.headers["Location"]).params["state"]
            async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as other:
                assert (
                    await other.get(CALLBACK, params={"code": "read", "state": state})
                ).status_code == 400
                assert (
                    await other.get(
                        "/api/v1/auth/me", headers={"X-Account-ID": str(uuid4())}
                    )
                ).status_code == 401
            response = await browser.get(
                CALLBACK, params={"code": "read", "state": state}
            )
            assert response.status_code == 303, response.text
            assert (
                await browser.get(CALLBACK, params={"code": "read", "state": state})
            ).status_code == 400
            assert browser.cookies.get(STATE_COOKIE) is None
            csrf_missing = await browser.post(
                "/api/v1/auth/twitch/authorize-moderation", headers={"Origin": ORIGIN}
            )
            assert csrf_missing.status_code == 403
            account = await get_csrf(browser)
            assert account["scopes"] == [READ_CHAT]
            wrong_origin = await browser.post(
                "/api/v1/auth/twitch/authorize-moderation",
                headers={"Origin": "https://untrusted.test"},
            )
            assert wrong_origin.status_code == 403
            original = browser.cookies.get(SESSION_COOKIE)
            assert (await upgrade(browser, "wrong-account")).status_code == 400
            assert browser.cookies.get(SESSION_COOKIE) == original
            assert (await upgrade(browser)).status_code == 303
            assert browser.cookies.get(SESSION_COOKIE) != original
            async with httpx.AsyncClient(
                transport=transport, base_url=ORIGIN, cookies={SESSION_COOKIE: original}
            ) as other:
                assert (await other.get("/api/v1/auth/me")).status_code == 401
            account = await get_csrf(browser)
            assert set(account["scopes"]) == {
                READ_CHAT,
                MANAGE_TIMEOUTS,
                READ_MODERATED,
            }
            upstream.revoked.add("active-access")
            async with services.db.begin() as db:
                encrypted = await db.scalar(
                    text(
                        "SELECT access_token_enc FROM accounts WHERE id=CAST(:id AS uuid)"
                    ),
                    {"id": account["id"]},
                )
                assert b"active-access" not in encrypted
                await db.execute(
                    text(
                        "UPDATE accounts SET token_expires_at=now()-interval '1 second' WHERE id=CAST(:id AS uuid)"
                    ),
                    {"id": account["id"]},
                )
            assert (
                await browser.post(
                    "/api/v1/channels/resolve", json={"channel": "teststream"}
                )
            ).status_code == 200
            assert upstream.refresh_requested == ["refresh-active-access"]
            upstream.revoked.add("refreshed-access")
            channel = (
                await browser.post(
                    "/api/v1/channels/resolve", json={"channel": "teststream"}
                )
            ).json()
            permissions = await browser.get(
                f"/api/v1/channels/{channel['id']}/permissions"
            )
            assert permissions.status_code == 401
            assert (await browser.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", ["CONFIRMED", "DISMISSED", "ML_FAILURE"])
async def test_active_ml_needs_explicit_action(
    services, monkeypatch, mock_ml, decision
):
    upstream = MockTwitch()
    upstream.install_sockets(monkeypatch)
    app = services.app(upstream)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN
        ) as client,
    ):
        app.state.sessions.settings.ml_live_toxicity_threshold = 0.49
        app.state.sessions.settings.ml_live_promotion_threshold = 0.80
        await login(client)
        path = await start_live(client)
        assert (await upgrade(client)).status_code == 303
        await get_csrf(client)
        assert (
            await client.patch(
                path + "/mode", json={"mode": "ACTIVE", "confirm_active": True}
            )
        ).status_code == 200
        if decision == "ML_FAILURE":

            def failed_prediction(_texts):
                raise RuntimeError("inference failure")

            monkeypatch.setattr(
                app.state.monitoring.ml.detectors[0], "predict_batch", failed_prediction
            )
        upstream.socket.chat(upstream.broadcaster, "mixed")

        async def cases():
            return (await client.get("/api/v1/moderation-cases")).json()["items"]

        (case,) = await wait_for_value(cases, bool)
        if decision == "ML_FAILURE":
            await app.state.monitoring.queue.join()
            assert case["context_snapshot"]["ml_failures"] == {"2": "error"}
            assert [v["rule_id"] for v in case["violations"]] == [1]
            assert not upstream.timeouts and not await list_sanctions(client)
            return
        assert case["status"] == "PENDING_REVIEW" and not case["can_request_timeout"]
        link, ml = case["violations"]
        assert ml["status"] == "PENDING_REVIEW"
        response = await client.patch(
            f"/api/v1/moderation-cases/{case['id']}/violations/{ml['id']}",
            json={"status": decision, "reason": "revisión manual"},
        )
        assert response.json()["can_request_timeout"]
        assert not upstream.timeouts and not await list_sanctions(client)
        result = await client.post("/api/v1/sanctions", json={"case_id": case["id"]})
        assert result.json()["status"] == "APPLIED"
        assert upstream.timeouts[0]["duration"] == (
            link["timeout_seconds"]
            + (ml["timeout_seconds"] if decision == "CONFIRMED" else 0)
        )


@pytest.mark.asyncio
async def test_real_pipeline_observation_eventsub_reconnect_active_and_revoke(
    services, monkeypatch
):
    upstream = MockTwitch()
    upstream.install_sockets(monkeypatch)
    app = services.app(upstream)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN
        ) as client,
    ):
        await login(client)
        path = await start_live(client)
        assert upstream.subscriptions[0]["condition"] == {
            "broadcaster_user_id": upstream.broadcaster,
            "user_id": upstream.broadcaster,
        }
        assert upstream.subscriptions[0]["transport"]["session_id"] == "first"
        denied = await client.patch(
            f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
        )
        assert denied.status_code == 403
        upstream.socket.send("session_keepalive")
        upstream.socket.chat(upstream.broadcaster, "obs")
        (obs,) = await wait_for_value(
            lambda: list_sanctions(client), lambda items: len(items) == 1
        )
        assert obs["status"] == "SIMULATED"
        assert not upstream.timeouts

        upstream.socket.send(
            "session_reconnect",
            {"session": {"reconnect_url": f"{EVENTSUB_URL}?reconnect=1"}},
        )
        await wait_for_value(
            lambda: asyncio.sleep(0, result=upstream.socket.closed), bool
        )
        upstream.next_socket.chat(upstream.broadcaster, "obs")
        assert len(upstream.subscriptions) == 1

        assert (await upgrade(client)).status_code == 303
        await get_csrf(client)
        response = await client.patch(
            f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
        )
        assert response.status_code == 200, response.text
        assert response.json()["mode_epoch"] == 2
        assert (
            await client.post("/api/v1/sanctions", json={"case_id": obs["case_id"]})
        ).json()["status"] == "SIMULATED"
        upstream.next_socket.chat(
            upstream.broadcaster,
            "protected",
            user="50",
            badges=[{"set_id": "moderator"}],
        )
        upstream.next_socket.chat(upstream.broadcaster, "active", user="42")
        applied = await wait_for_value(
            lambda: list_sanctions(client),
            lambda items: any(item["status"] == "APPLIED" for item in items),
        )
        own = next(item for item in applied if item["status"] == "APPLIED")
        assert len(upstream.timeouts) == 1
        assert upstream.timeouts[0] == {
            "user_id": "42",
            "duration": 900,
            "reason": "UNAUTHORIZED_LINK",
        }
        assert any(item["error_code"] == "PROTECTED_TARGET" for item in applied)
        upstream.next_socket.chat(upstream.broadcaster, "active", user="42")
        assert (
            await client.post("/api/v1/sanctions", json={"case_id": own["case_id"]})
        ).json()["id"] == own["id"]

        upstream.current_bans["42"]["reason"] = "external timeout"
        revoke_url = f"/api/v1/sanctions/{own['id']}/revoke"
        assert (await client.post(revoke_url)).status_code == 409
        assert not upstream.revocations
        upstream.current_bans["42"]["reason"] = "UNAUTHORIZED_LINK"
        assert (
            await client.patch(f"{path}/mode", json={"mode": "OBSERVATION"})
        ).status_code == 200
        assert (await client.post(revoke_url)).status_code == 409
        assert not upstream.revocations
        assert (
            await client.patch(
                f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
            )
        ).status_code == 200
        assert (await client.post(revoke_url)).json()["status"] == "REVOKED"
        assert (await client.post(revoke_url)).json()["status"] == "REVOKED"
        assert upstream.revocations == ["42"]
        assert len(upstream.timeouts) == 1
        history = await client.get(
            f"/api/v1/channels/{own['channel_id']}/users/42/history"
        )
        assert history.json()["real_timeouts_applied_total"] == 1

        upstream.next_socket.send(
            "revocation", {"subscription": {"status": "authorization_revoked"}}
        )

        async def session():
            return (await client.get(path)).json()

        stopped = await wait_for_value(session, lambda item: item["status"] == "FAILED")
        assert stopped["stop_reason"] == "SUBSCRIPTION_REVOKED"
        await client.post("/api/v1/auth/logout")


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (429, ("FAILED", "TWITCH_HTTP_429")),
        (403, ("FAILED", "TWITCH_HTTP_403")),
        ("timeout", ("UNKNOWN", "APPLY_UNKNOWN")),
        (503, ("UNKNOWN", "APPLY_UNKNOWN")),
    ],
)
@pytest.mark.asyncio
async def test_failed_or_uncertain_timeout_is_not_retried(
    services, monkeypatch, failure, expected
):
    upstream = MockTwitch()
    upstream.write_status = failure
    upstream.install_sockets(monkeypatch)
    app = services.app(upstream)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN
        ) as client,
    ):
        await login(client)
        assert (await upgrade(client)).status_code == 303
        await get_csrf(client)
        path = await start_live(client)
        assert (
            await client.patch(
                f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
            )
        ).status_code == 200
        upstream.socket.chat(upstream.broadcaster, "fail")
        (result,) = await wait_for_value(
            lambda: list_sanctions(client),
            lambda items: items and items[0]["status"] != "PENDING",
        )
        assert (result["status"], result["error_code"]) == expected
        assert result["dispatched_at"]
        repeated = await client.post(
            "/api/v1/sanctions", json={"case_id": result["case_id"]}
        )
        assert repeated.status_code == 202
        assert repeated.json()["id"] == result["id"]
        assert len(upstream.timeouts) == 1
        if failure == 429:
            upstream.socket.chat(upstream.broadcaster, "rate-limit", user="51")
            rows = await wait_for_value(
                lambda: list_sanctions(client),
                lambda items: len(items) == 2 and items[0]["status"] == "FAILED",
            )
            assert rows[0]["dispatched_at"] is None
            assert len(upstream.timeouts) == 1
        if failure == 403:
            assert (await client.get(path)).json()["mode"] == "OBSERVATION"
        await client.post("/api/v1/auth/logout")


@pytest.mark.asyncio
async def test_message_uses_mode_and_epoch_at_receipt(services, monkeypatch):
    upstream = MockTwitch()
    upstream.install_sockets(monkeypatch)
    app = services.app(upstream)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN
        ) as client,
    ):
        await login(client)
        assert (await upgrade(client)).status_code == 303
        await get_csrf(client)
        path = await start_live(client)
        pipeline = app.state.monitoring.pipeline
        original = pipeline.process
        received = asyncio.Queue()
        proceed = asyncio.Event()

        async def gated(db, context, evaluation=None):
            await received.put((context.mode, context.mode_epoch))
            await proceed.wait()
            return await original(db, context, evaluation)

        monkeypatch.setattr(pipeline, "process", gated)
        active = {"mode": "ACTIVE", "confirm_active": True}
        upstream.socket.chat(upstream.broadcaster, "old-observation")
        assert await asyncio.wait_for(received.get(), 4) == ("OBSERVATION", 1)
        assert (await client.patch(f"{path}/mode", json=active)).status_code == 200
        proceed.set()
        await asyncio.wait_for(app.state.monitoring.queue.join(), 4)
        proceed.clear()
        upstream.socket.chat(upstream.broadcaster, "old-active")
        assert await asyncio.wait_for(received.get(), 4) == ("ACTIVE", 2)
        assert (
            await client.patch(f"{path}/mode", json={"mode": "OBSERVATION"})
        ).status_code == 200
        assert (await client.patch(f"{path}/mode", json=active)).status_code == 200
        proceed.set()
        await asyncio.wait_for(app.state.monitoring.queue.join(), 4)
        cases = (await client.get("/api/v1/moderation-cases")).json()["items"]
        assert {(case["mode_at_detection"], case["mode_epoch"]) for case in cases} == {
            ("OBSERVATION", 1),
            ("ACTIVE", 2),
        }
        assert [row["status"] for row in await list_sanctions(client)] == [
            "SIMULATED",
            "SIMULATED",
        ]
        assert upstream.timeouts == []
        await client.post("/api/v1/auth/logout")


@pytest.mark.asyncio
async def test_unexpected_eventsub_disconnect_resubscribes_once(monkeypatch):
    second = FakeSocket("restored")

    class Disconnected(FakeSocket):
        async def recv(self):
            if self.frames.empty():
                raise OSError("socket lost")
            return await super().recv()

    first = Disconnected("disconnected")
    for socket in (first, second):
        socket.send(
            "session_welcome",
            {"session": {"id": socket.name, "keepalive_timeout_seconds": 10}},
        )
    second.send("session_keepalive")
    second.send("revocation", {"subscription": {"status": "authorization_revoked"}})
    sockets = iter((first, second))
    subscriptions, states = [], []

    async def connect(url, **_kwargs):
        assert url == EVENTSUB_URL
        return next(sockets)

    async def subscribe(session_id):
        subscriptions.append(session_id)

    async def status(value):
        states.append(value)

    async def message(_value):
        pytest.fail("No chat notifications were queued")

    monkeypatch.setattr("app.modules.twitch.eventsub.connect", connect)
    assert (
        await asyncio.wait_for(EventSub(subscribe, "1", message, status).run(), 4)
        == "SUBSCRIPTION_REVOKED"
    )
    assert subscriptions == ["disconnected", "restored"]
    assert states == ["CONNECTED", "RECONNECTING", "CONNECTED"]
    assert first.closed and second.closed


@pytest.mark.asyncio
async def test_restart_recovers_an_already_dispatched_timeout_as_unknown(
    services, monkeypatch
):
    upstream = MockTwitch()
    upstream.install_sockets(monkeypatch)
    app = services.app(upstream)
    marked = asyncio.Event()
    hold = asyncio.Event()

    async def pending_dispatch(db, _case, sanction, _duration, _reason, _protected):
        await db.execute(
            text("UPDATE sanctions SET dispatched_at=now() WHERE id=:id"),
            {"id": sanction},
        )
        await db.commit()
        marked.set()
        await hold.wait()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN
    ) as client:
        async with app.router.lifespan_context(app):
            await login(client)
            assert (await upgrade(client)).status_code == 303
            await get_csrf(client)
            path = await start_live(client)
            active = await client.patch(
                f"{path}/mode", json={"mode": "ACTIVE", "confirm_active": True}
            )
            assert active.status_code == 200
            monkeypatch.setattr(app.state.sanctions, "dispatch", pending_dispatch)
            upstream.socket.chat(upstream.broadcaster, "interrupted")
            await asyncio.wait_for(marked.wait(), 4)
            (result,) = await list_sanctions(client)
            assert result["status"] == "PENDING"
        async with app.router.lifespan_context(app):
            stopped = (await client.get(path)).json()
            assert (stopped["status"], stopped["stop_reason"]) == (
                "FAILED",
                "PROCESS_RESTART",
            )
            (recovered,) = await list_sanctions(client)
            assert (recovered["status"], recovered["error_code"]) == (
                "UNKNOWN",
                "APPLY_UNKNOWN",
            )
            repeated = await client.post(
                "/api/v1/sanctions", json={"case_id": recovered["case_id"]}
            )
            assert repeated.status_code == 202 and repeated.json()["id"] == result["id"]
            assert upstream.timeouts == []
            await client.post("/api/v1/auth/logout")
