from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.twitch.client import (
    MANAGE_TIMEOUTS,
    READ_CHAT,
    READ_MODERATED,
    TwitchError,
)


async def linked_channel(db: AsyncSession, account: UUID, channel_id: UUID):
    result = await db.execute(
        text("""
        SELECT c.id,c.twitch_channel_id,c.login,c.display_name FROM channels c
        JOIN channel_settings cs ON cs.channel_id=c.id WHERE cs.account_id=:account AND c.id=:channel
    """),
        {"account": account, "channel": channel_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found", 404)
    return row


async def twitch_permissions(
    tokens, account: UUID, channel, *, force: bool = False
) -> tuple[dict, str, str]:
    access, identity = await tokens.credentials(account, force=force)
    broadcaster = channel["twitch_channel_id"]
    is_broadcaster = broadcaster == identity.user_id
    required = {READ_CHAT, MANAGE_TIMEOUTS}
    if not is_broadcaster:
        required.add(READ_MODERATED)
    missing = sorted(required - identity.scopes)
    is_moderator = False
    if not is_broadcaster and READ_MODERATED in identity.scopes:
        try:
            is_moderator = await tokens.twitch.moderates(
                access, identity.user_id, broadcaster
            )
        except TwitchError as error:
            if error.upstream_status not in {401, 403}:
                raise
            # A rejected permissions lookup cannot authorize an action.
            if error.upstream_status == 401:
                await tokens.credentials(account, force=True)
    can_activate = not missing and (is_broadcaster or is_moderator)
    return (
        {
            "channel_id": channel["id"],
            "can_read_chat": READ_CHAT in identity.scopes,
            "is_broadcaster": is_broadcaster,
            "is_moderator": is_moderator,
            "has_moderation_scope": MANAGE_TIMEOUTS in identity.scopes,
            "can_activate": can_activate,
            "missing_scopes": missing,
            "checked_at": datetime.now(UTC),
            "reason": None
            if can_activate
            else ("MISSING_SCOPES" if missing else "NOT_MODERATOR"),
        },
        access,
        identity.user_id,
    )
