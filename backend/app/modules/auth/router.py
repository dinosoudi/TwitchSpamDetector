from hmac import compare_digest
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_web_session
from app.core.db import get_db_session
from app.core.exceptions import AppError
from app.modules.auth.sessions import SESSION_COOKIE, STATE_COOKIE, WebSession
from app.modules.auth.tokens import ACCOUNT
from app.modules.twitch.client import MODERATION_SCOPES, READ_CHAT

router = APIRouter(tags=["Auth"])
dev_router = APIRouter(tags=["Dev"])


def account_payload(row, session: WebSession) -> dict:
    return {
        **{
            key: row[key]
            for key in ("id", "twitch_user_id", "login", "display_name", "scopes")
        },
        "csrf_token": session.csrf,
        "expires_at": session.expires_at,
    }


@router.get("/auth/twitch/login", status_code=302)
async def login(request: Request):
    app = request.app.state
    app.tokens.cipher()
    response = RedirectResponse(
        "/", status_code=302, headers={"Cache-Control": "no-store"}
    )
    state = await app.sessions.create_state(response, {"upgrade": False})
    response.headers["Location"] = app.twitch.authorization_url(
        state, {READ_CHAT}, upgrade=False
    )
    return response


@router.post("/auth/twitch/authorize-moderation")
async def authorize(
    request: Request, response: Response, session: WebSession = Depends(get_web_session)
):
    if session.synthetic:
        raise AppError("TWITCH_ACCOUNT_REQUIRED", "A Twitch account is required", 403)
    app = request.app.state
    _, identity = await app.tokens.credentials(session.account_id)
    response.headers["Cache-Control"] = "no-store"
    state = await app.sessions.create_state(
        response,
        {
            "upgrade": True,
            "account": str(session.account_id),
            "session": session.key,
        },
    )
    return {
        "authorization_url": app.twitch.authorization_url(
            state,
            set(identity.scopes) | {READ_CHAT} | MODERATION_SCOPES,
            upgrade=True,
        )
    }


@router.get("/auth/twitch/callback", status_code=303)
async def callback(
    request: Request,
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
):
    app = request.app.state
    pending = await app.sessions.consume_state(request, state)
    app.tokens.cipher()
    if error or not code:
        raise AppError("OAUTH_DENIED", "Twitch authorization was not completed", 400)
    current = None
    if pending["upgrade"]:
        current = await app.sessions.read(request)
        if (
            current.key != pending["session"]
            or str(current.account_id) != pending["account"]
        ):
            raise AppError(
                "OAUTH_SESSION_CHANGED", "The original session has changed", 400
            )
    access, refresh = await app.twitch.token(
        grant_type="authorization_code",
        code=code,
        redirect_uri=app.twitch.settings.twitch_redirect_uri,
    )
    identity = await app.twitch.validate(access)
    if READ_CHAT not in identity.scopes or (
        current and not MODERATION_SCOPES <= identity.scopes
    ):
        raise AppError(
            "OAUTH_SCOPE_MISSING", "Required Twitch scopes were not granted", 400
        )
    profile = await app.twitch.user(access, id=identity.user_id)
    path = "/settings" if current else "/channels/select"
    response = RedirectResponse(
        path, status_code=303, headers={"Cache-Control": "no-store"}
    )
    response.delete_cookie(
        STATE_COOKIE, httponly=True, secure=app.sessions.settings.secure_cookies
    )
    await app.tokens.login(
        access,
        refresh,
        identity,
        profile["display_name"] if profile else identity.login,
        response,
        current.account_id if current else None,
        current.key if current else None,
    )
    return response


@router.get("/auth/me")
async def me(
    response: Response,
    session: WebSession = Depends(get_web_session),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        (await db.execute(ACCOUNT, {"id": session.account_id})).mappings().one_or_none()
    )
    if row is None:
        raise AppError("SESSION_REQUIRED", "A valid session is required", 401)
    response.headers["Cache-Control"] = "no-store"
    return account_payload(row, session)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, session: WebSession = Depends(get_web_session)):
    app = request.app.state
    if await app.tokens.logout(session.account_id, session.key):
        await app.monitoring.stop_account(session.account_id, "LOGOUT")
    response = Response(status_code=204)
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=app.sessions.settings.secure_cookies
    )
    return response


class DevSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: Literal["deterministic", "stub_ml", "real_ml"] = "deterministic"


@dev_router.post("/dev/session", status_code=201)
async def dev_session(
    request: Request,
    response: Response,
    payload: DevSessionCreate,
    x_dev_key: str = Header(default="", alias="X-Dev-Key"),
    db: AsyncSession = Depends(get_db_session),
):
    app = request.app.state
    settings = app.sessions.settings
    key = settings.dev_key.get_secret_value()
    host = request.client.host if request.client else ""
    if (
        not settings.development
        or not key
        or not compare_digest(key.encode(), x_dev_key.encode())
    ):
        raise AppError("DEV_FORBIDDEN", "Development sessions are disabled", 403)
    if not app.monitoring.is_dev_host(host):
        raise AppError(
            "DEV_FORBIDDEN",
            "Development sessions require a local or configured test network",
            403,
        )
    if payload.profile != "deterministic":
        raise AppError(
            "PROFILE_UNAVAILABLE", "Only the deterministic profile is available", 422
        )
    account_id, channel_id = uuid4(), uuid4()
    account = (
        (
            await db.execute(
                text("""
        INSERT INTO accounts (id,twitch_user_id,login,display_name)
        VALUES (:id,:external,'test_account','Test Account') RETURNING *
    """),
                {"id": account_id, "external": f"test-{account_id}"},
            )
        )
        .mappings()
        .one()
    )
    channel = (
        (
            await db.execute(
                text("""
        INSERT INTO channels (id,twitch_channel_id,login,display_name)
        VALUES (:id,:external,'test_channel','Test Channel')
        RETURNING id,twitch_channel_id,login,display_name
    """),
                {"id": channel_id, "external": f"test-{channel_id}"},
            )
        )
        .mappings()
        .one()
    )
    await db.execute(
        text("INSERT INTO channel_settings (account_id,channel_id) VALUES (:a,:c)"),
        {"a": account_id, "c": channel_id},
    )
    await db.commit()
    session = await app.sessions.issue(account_id, response, synthetic=True)
    return {
        "account": account_payload(account, session),
        "channel": dict(channel),
        "profile": payload.profile,
    }
