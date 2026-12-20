import re
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id, get_web_session
from app.core.db import get_db_session
from app.core.exceptions import AppError
from app.modules.auth.sessions import WebSession
from app.modules.channels.service import linked_channel, twitch_permissions
from app.modules.detection.links import normalize_domain, normalize_url
from app.modules.twitch.client import (
    MANAGE_TIMEOUTS,
    READ_CHAT,
    READ_MODERATED,
    TwitchError,
)

router = APIRouter(prefix="/channels", tags=["Channels"])
LOGIN = re.compile(r"[a-z0-9_]{1,25}")
FIELDS = ("id", "twitch_channel_id", "login", "display_name")


class ChannelResolve(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str = Field(min_length=1, max_length=2048)


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    moderation_context: str | None = Field(default=None, max_length=2000)
    contextual_terms: (
        list[Annotated[str, Field(min_length=1, max_length=100)]] | None
    ) = Field(default=None, max_length=100)
    allowed_domains: (
        list[Annotated[str, Field(min_length=1, max_length=253)]] | None
    ) = Field(default=None, max_length=100)
    allowed_urls: list[Annotated[str, Field(min_length=1, max_length=2048)]] | None = (
        Field(default=None, max_length=100)
    )

    @model_validator(mode="after")
    def validate_patch(self):
        values = self.model_dump(exclude_unset=True)
        if not values or any(value is None for value in values.values()):
            raise ValueError("Supply at least one setting with a non-null value")
        for name, normalizer in (
            ("allowed_domains", normalize_domain),
            ("allowed_urls", normalize_url),
            ("contextual_terms", str.strip),
        ):
            if name in values:
                normalized = [normalizer(value) for value in values[name]]
                if not all(normalized):
                    raise ValueError(f"Invalid {name}")
                setattr(self, name, list(dict.fromkeys(normalized)))
        return self


def channel_login(value: str) -> str:
    value = value.strip().lower()
    if "://" in value:
        try:
            parts = urlsplit(value)
            if parts.scheme in {"http", "https"} and parts.netloc in {
                "twitch.tv",
                "www.twitch.tv",
            }:
                value = parts.path.strip("/")
        except ValueError:
            pass
    if not LOGIN.fullmatch(value):
        raise AppError("CHANNEL_INVALID", "Enter a Twitch channel login or URL", 422)
    return value


@router.post("/resolve")
async def resolve(
    payload: ChannelResolve,
    request: Request,
    session: WebSession = Depends(get_web_session),
    db: AsyncSession = Depends(get_db_session),
):
    if session.synthetic:
        raise AppError("TWITCH_ACCOUNT_REQUIRED", "A Twitch account is required", 403)
    login = channel_login(payload.channel)
    app = request.app.state
    access, _ = await app.tokens.credentials(session.account_id)
    try:
        result = await app.twitch.user(access, login=login)
    except TwitchError as error:
        if error.upstream_status != 401:
            raise
        access, _ = await app.tokens.credentials(session.account_id, force=True)
        result = await app.twitch.user(access, login=login)
    if not result:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found", 404)
    channel = (
        (
            await db.execute(
                text("""
        INSERT INTO channels (id,twitch_channel_id,login,display_name)
        VALUES (:id,:external,:login,:name)
        ON CONFLICT (twitch_channel_id) DO UPDATE SET login=EXCLUDED.login,
            display_name=EXCLUDED.display_name, updated_at=now()
        RETURNING id,twitch_channel_id,login,display_name
    """),
                {
                    "id": uuid4(),
                    "external": result["id"],
                    "login": result["login"],
                    "name": result["display_name"],
                },
            )
        )
        .mappings()
        .one()
    )
    await db.execute(
        text("""
        INSERT INTO channel_settings (account_id,channel_id) VALUES (:account,:channel)
        ON CONFLICT DO NOTHING
    """),
        {"account": session.account_id, "channel": channel["id"]},
    )
    await db.commit()
    return dict(channel)


@router.get("/{channel_id}/permissions")
async def permissions(
    channel_id: UUID,
    request: Request,
    session: WebSession = Depends(get_web_session),
    db: AsyncSession = Depends(get_db_session),
):
    channel = await linked_channel(db, session.account_id, channel_id)
    if session.synthetic:
        return {
            "channel_id": channel_id,
            "can_read_chat": False,
            "is_broadcaster": False,
            "is_moderator": False,
            "has_moderation_scope": False,
            "can_activate": False,
            "missing_scopes": sorted({READ_CHAT, MANAGE_TIMEOUTS, READ_MODERATED}),
            "checked_at": datetime.now(UTC),
            "reason": "SYNTHETIC_SESSION",
        }
    result, _, _ = await twitch_permissions(
        request.app.state.tokens, session.account_id, channel, force=True
    )
    return result


@router.get("/{channel_id}/settings")
async def settings(
    channel_id: UUID,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = (
        (
            await db.execute(
                text("""
        SELECT channel_id,moderation_context,contextual_terms,allowed_domains,allowed_urls,updated_at
        FROM channel_settings WHERE account_id=:account AND channel_id=:channel
    """),
                {"account": account, "channel": channel_id},
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found", 404)
    return dict(row)


@router.patch("/{channel_id}/settings")
async def patch_settings(
    channel_id: UUID,
    payload: SettingsPatch,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    patch = payload.model_dump(exclude_unset=True)
    assignments = ", ".join(f"{column}=:{column}" for column in patch)
    stmt = text(f"""
        UPDATE channel_settings SET {assignments}, updated_at=now()
        WHERE account_id=:account AND channel_id=:channel
    """).bindparams(
        *(bindparam(key, type_=JSONB) for key in patch if key != "moderation_context")
    )
    await db.execute(stmt, {"account": account, "channel": channel_id, **patch})
    await db.commit()
    return await settings(channel_id, account, db)
