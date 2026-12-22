from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from redis.asyncio import Redis
from redis.exceptions import LockError, RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.channels.service import twitch_permissions
from app.modules.twitch.client import MANAGE_TIMEOUTS, MAX_TIMEOUT, TwitchError

ELIGIBILITY = timedelta(minutes=5)
CASE = text("""
    SELECT c.*,m.mode,m.mode_epoch AS current_epoch,m.status AS session_status,m.connection_status,
           ch.twitch_channel_id
    FROM moderation_cases c
    JOIN monitoring_sessions m ON m.id=c.session_id
    JOIN channels ch ON ch.id=c.channel_id
    WHERE c.id=:case_id AND c.account_id=:account
""")
SANCTION = text("SELECT id FROM sanctions WHERE case_id=:case_id")
UPDATE = text("""
    UPDATE sanctions SET status=:status, error_code=:error, executed_at=:executed, expires_at=:expires
    WHERE id=:id
""")


def eligible(case, now: datetime) -> bool:
    return (
        case["source"] == "TWITCH"
        and case["status"] == "CONFIRMED"
        and case["mode_at_detection"] == "ACTIVE"
        and case["mode"] == "ACTIVE"
        and case["mode_epoch"] == case["current_epoch"]
        and case["session_status"] == "RUNNING"
        and case["connection_status"] == "CONNECTED"
        and now - case["received_at"] <= ELIGIBILITY
    )


async def sanction_summary(db: AsyncSession, case) -> tuple[int, str, int, bool]:
    rows = (
        (
            await db.execute(
                text("""
        SELECT v.timeout_seconds,r.code,v.reviewed_by,v.status FROM violations v JOIN rules r ON r.id=v.rule_id
        WHERE v.case_id=:id ORDER BY v.rule_id
    """),
                {"id": case["id"]},
            )
        )
        .mappings()
        .all()
    )
    previous = await db.scalar(
        text("""
        SELECT COUNT(*) FROM violations v JOIN moderation_cases c ON c.id=v.case_id
        WHERE c.account_id=:account AND c.channel_id=:channel AND c.source=:source
          AND c.twitch_user_id=:user AND (c.received_at,c.id)<(:received,:id) AND v.status='CONFIRMED'
    """),
        {
            "id": case["id"],
            "account": case["account_id"],
            "channel": case["channel_id"],
            "source": case["source"],
            "user": case["twitch_user_id"],
            "received": case["received_at"],
        },
    )
    confirmed = [row for row in rows if row["status"] == "CONFIRMED"]
    return (
        sum(row["timeout_seconds"] for row in confirmed),
        ", ".join(row["code"] for row in confirmed),
        int(previous or 0),
        any(row["reviewed_by"] is not None for row in rows),
    )


async def insert_sanction(
    db: AsyncSession,
    case_id: UUID,
    duration: int,
    reason: str,
    previous: int,
    *,
    simulated: bool,
) -> UUID | None:
    if not 1 <= duration <= MAX_TIMEOUT:
        return None
    result = await db.execute(
        text("""
        INSERT INTO sanctions (id,case_id,type,execution_mode,duration_seconds,status,reason,previous_violations_count)
        VALUES (:id,:case_id,'TIMEOUT',:mode,:duration,:status,:reason,:previous)
        ON CONFLICT (case_id) DO NOTHING RETURNING id
    """),
        {
            "id": uuid4(),
            "case_id": case_id,
            "mode": "OBSERVATION" if simulated else "ACTIVE",
            "duration": duration,
            "status": "SIMULATED" if simulated else "PENDING",
            "reason": reason,
            "previous": previous,
        },
    )
    return result.scalar_one_or_none()


class SanctionService:
    def __init__(self, redis: Redis, tokens, locks):
        self.redis = redis
        self.tokens = tokens
        self.locks = locks

    async def decide(
        self,
        db: AsyncSession,
        account: UUID,
        case_id: UUID,
        *,
        manual: bool = False,
        moderator_message: bool = False,
    ) -> UUID | None:
        case = (
            (await db.execute(CASE, {"account": account, "case_id": case_id}))
            .mappings()
            .one_or_none()
        )
        if not case:
            raise AppError("CASE_NOT_FOUND", "Moderation case not found", 404)
        async with self.locks[case["session_id"]]:
            # Refresh mutable session state after acquiring the dispatch lock.
            case = (
                (await db.execute(CASE, {"account": account, "case_id": case_id}))
                .mappings()
                .one_or_none()
            )
            if not case:
                raise AppError("CASE_NOT_FOUND", "Moderation case not found", 404)
            existing = await db.scalar(SANCTION, {"case_id": case_id})
            if existing:
                return existing
            if case["status"] != "CONFIRMED":
                if manual:
                    raise AppError("CASE_NOT_CONFIRMED", "Case is not confirmed", 409)
                return None
            duration, reason, previous, reviewed = await sanction_summary(db, case)
            if not eligible(case, datetime.now(UTC)):
                if manual:
                    raise AppError(
                        "CASE_NOT_ELIGIBLE",
                        "Case is no longer eligible for a real timeout",
                        409,
                    )
                result = await insert_sanction(
                    db, case_id, duration, reason, previous, simulated=True
                )
                await db.commit()
                return result or await db.scalar(SANCTION, {"case_id": case_id})
            if (reviewed or case["context_snapshot"].get("ml_failures")) and not manual:
                return None
            sanction = await insert_sanction(
                db, case_id, duration, reason, previous, simulated=False
            )
            await db.commit()
            if not sanction:
                return await db.scalar(SANCTION, {"case_id": case_id})
            try:
                await self.dispatch(
                    db, case, sanction, duration, reason, moderator_message
                )
            except RedisError:
                await db.execute(
                    text("""
                    UPDATE sanctions SET status=CASE WHEN dispatched_at IS NULL THEN 'FAILED' ELSE 'UNKNOWN' END,
                        error_code=CASE WHEN dispatched_at IS NULL THEN 'REDIS_UNAVAILABLE' ELSE 'APPLY_UNKNOWN' END
                    WHERE id=:id AND status='PENDING'
                """),
                    {"id": sanction},
                )
                await db.commit()
                if manual:
                    raise
            return sanction

    async def finish(
        self,
        db: AsyncSession,
        sanction: UUID,
        status: str,
        error: str | None = None,
        *,
        executed: datetime | None = None,
        expires: datetime | None = None,
    ):
        await db.execute(
            UPDATE,
            {
                "id": sanction,
                "status": status,
                "error": error,
                "executed": executed,
                "expires": expires,
            },
        )
        await db.commit()

    async def dispatch(
        self,
        db: AsyncSession,
        case,
        sanction: UUID,
        duration: int,
        reason: str,
        moderator_message: bool,
    ):
        broadcaster, user = case["twitch_channel_id"], case["twitch_user_id"]
        protected = moderator_message or case["context_snapshot"].get(
            "protected_sender"
        )
        if (
            not (
                broadcaster.isascii()
                and broadcaster.isdecimal()
                and user.isascii()
                and user.isdecimal()
            )
            or user == broadcaster
            or protected
        ):
            await self.finish(db, sanction, "CANCELLED", "PROTECTED_TARGET")
            return
        guard = self.redis.lock(
            f"sanction:guard:{case['channel_id']}:{user}", timeout=120, blocking=False
        )
        attempted = False
        try:
            if not await guard.acquire():
                await self.finish(db, sanction, "CANCELLED", "TARGET_BUSY")
                return
            async with release_guard(guard):
                permissions, access, moderator = await twitch_permissions(
                    self.tokens,
                    case["account_id"],
                    {"id": case["channel_id"], "twitch_channel_id": broadcaster},
                    force=True,
                )
                if not permissions["can_activate"]:
                    await self.finish(db, sanction, "CANCELLED", "PERMISSIONS_LOST")
                    await self.disable_active(db, case["session_id"])
                    return
                if user == moderator:
                    await self.finish(db, sanction, "CANCELLED", "PROTECTED_TARGET")
                    return
                conflict = await db.scalar(
                    text("""
                    SELECT EXISTS(SELECT 1 FROM sanctions s JOIN moderation_cases c ON c.id=s.case_id
                    WHERE c.channel_id=:channel AND c.source='TWITCH' AND c.twitch_user_id=:user
                      AND s.id<>:id AND ((s.status='APPLIED' AND s.expires_at>now()) OR
                          (s.status='UNKNOWN' AND COALESCE(s.expires_at,
                            s.dispatched_at + s.duration_seconds * interval '1 second')>now())))
                """),
                    {"channel": case["channel_id"], "user": user, "id": sanction},
                )
                if not conflict and permissions["is_broadcaster"]:
                    conflict = (
                        await self.tokens.twitch.existing_ban(access, broadcaster, user)
                        is not None
                    )
                if conflict:
                    await self.finish(db, sanction, "CANCELLED", "EXISTING_SANCTION")
                    return
                if not eligible(
                    case, datetime.now(UTC)
                ) or not await self.tokens.sessions.active(case["account_id"]):
                    await self.finish(db, sanction, "CANCELLED", "DISPATCH_EXPIRED")
                    return
                self.tokens.twitch.require_moderation_budget(broadcaster)
                await guard.extend(120, replace_ttl=True)
                await db.execute(
                    text("UPDATE sanctions SET dispatched_at=now() WHERE id=:id"),
                    {"id": sanction},
                )
                await db.commit()
                attempted = True
                result = await self.tokens.twitch.apply_timeout(
                    access,
                    broadcaster,
                    moderator,
                    user,
                    duration,
                    reason,
                )
                await self.finish(
                    db,
                    sanction,
                    "APPLIED",
                    executed=result.created_at,
                    expires=result.expires_at,
                )
        except AppError as error:
            uncertain = attempted and isinstance(error, TwitchError) and error.uncertain
            code = "APPLY_UNKNOWN" if uncertain else twitch_error_code(error)
            await self.finish(db, sanction, "UNKNOWN" if uncertain else "FAILED", code)
            if (
                attempted
                and isinstance(error, TwitchError)
                and error.upstream_status == 403
            ) or error.status_code == 401:
                await self.disable_active(db, case["session_id"])
            if isinstance(error, TwitchError) and error.upstream_status == 401:
                try:
                    await self.tokens.credentials(case["account_id"], force=True)
                except AppError:
                    pass

    async def disable_active(self, db: AsyncSession, session_id: UUID) -> None:
        epoch = await db.scalar(
            text("""
            UPDATE monitoring_sessions SET mode='OBSERVATION',mode_epoch=mode_epoch+1
            WHERE id=:id AND status='RUNNING' AND mode='ACTIVE' RETURNING mode_epoch
        """),
            {"id": session_id},
        )
        await db.commit()
        if epoch is not None and session_id in self.locks.receipt_modes:
            self.locks.receipt_modes[session_id] = ("OBSERVATION", epoch)

    async def revoke(self, db: AsyncSession, account: UUID, sanction_id: UUID) -> None:
        query = text("""
            SELECT s.*,c.session_id,c.channel_id,c.twitch_user_id,c.source,ch.twitch_channel_id
            FROM sanctions s JOIN moderation_cases c ON c.id=s.case_id JOIN channels ch ON ch.id=c.channel_id
            WHERE s.id=:id AND c.account_id=:account
        """)
        params = {"id": sanction_id, "account": account}
        first = (await db.execute(query, params)).mappings().one_or_none()
        if not first:
            raise AppError("SANCTION_NOT_FOUND", "Sanction not found", 404)
        if first["status"] == "REVOKED":
            return
        active = text("""
            SELECT id FROM monitoring_sessions WHERE account_id=:account AND channel_id=:channel
              AND source='TWITCH' AND status='RUNNING' AND mode='ACTIVE' AND connection_status='CONNECTED'
        """)
        scope = {"account": account, "channel": first["channel_id"]}
        active_id = await db.scalar(active, scope)
        if not active_id:
            raise AppError(
                "REVOCATION_CONFLICT",
                "Revocation requires a current Active Mode session",
                409,
            )
        async with self.locks[active_id]:
            if await db.scalar(active, scope) != active_id:
                raise AppError(
                    "REVOCATION_CONFLICT",
                    "Revocation requires a current Active Mode session",
                    409,
                )
            row = (await db.execute(query, params)).mappings().one_or_none()
            if not row:
                raise AppError("SANCTION_NOT_FOUND", "Sanction not found", 404)
            if row["status"] == "REVOKED":
                return
            if (
                row["source"] != "TWITCH"
                or row["status"] != "APPLIED"
                or row["expires_at"] <= datetime.now(UTC)
                or row["error_code"] == "REVOKE_PENDING"
            ):
                raise AppError(
                    "REVOCATION_CONFLICT",
                    "Only a verified, current Twitch timeout can be revoked",
                    409,
                )
            broadcaster, user = row["twitch_channel_id"], row["twitch_user_id"]
            guard = self.redis.lock(
                f"sanction:guard:{row['channel_id']}:{user}",
                timeout=120,
                blocking=False,
            )
            if not await guard.acquire():
                raise AppError(
                    "REVOCATION_CONFLICT",
                    "Another moderation action is in progress",
                    409,
                )
            async with release_guard(guard):
                access, moderator = await self.tokens.credentials(account, force=True)
                if (
                    moderator.user_id != broadcaster
                    or MANAGE_TIMEOUTS not in moderator.scopes
                ):
                    raise AppError(
                        "REVOCATION_CONFLICT",
                        "Verify and manage this timeout in Twitch",
                        409,
                    )
                try:
                    current = await self.tokens.twitch.existing_ban(
                        access, broadcaster, user
                    )
                    matches = (
                        current
                        and current["moderator_id"] == moderator.user_id
                        and current["reason"] == row["reason"]
                        and datetime.fromisoformat(current["expires_at"])
                        == row["expires_at"]
                        and datetime.fromisoformat(current["created_at"])
                        == row["executed_at"]
                    )
                except (KeyError, TypeError, ValueError, TwitchError) as error:
                    if isinstance(error, TwitchError) and error.upstream_status == 429:
                        raise
                    matches = False
                if not matches:
                    raise AppError(
                        "REVOCATION_CONFLICT",
                        "Verify and manage this timeout in Twitch",
                        409,
                    )
                if row["expires_at"] <= datetime.now(
                    UTC
                ) or not await self.tokens.sessions.active(account):
                    raise AppError(
                        "REVOCATION_CONFLICT",
                        "The timeout or authorization expired",
                        409,
                    )
                self.tokens.twitch.require_moderation_budget(broadcaster)
                await guard.extend(120, replace_ttl=True)

                await db.execute(
                    text(
                        "UPDATE sanctions SET error_code='REVOKE_PENDING' WHERE id=:id"
                    ),
                    params,
                )
                await db.commit()
                try:
                    await self.tokens.twitch.revoke_timeout(
                        access, broadcaster, moderator.user_id, user
                    )
                except TwitchError as error:
                    await db.execute(
                        text("""
                        UPDATE sanctions SET status=:status, error_code=:error WHERE id=:id
                    """),
                        {
                            **params,
                            "status": "UNKNOWN" if error.uncertain else "APPLIED",
                            "error": "REVOKE_UNKNOWN"
                            if error.uncertain
                            else twitch_error_code(error),
                        },
                    )
                    await db.commit()
                    raise
                await db.execute(
                    text("""
                    UPDATE sanctions SET status='REVOKED',revoked_at=now(),error_code=NULL WHERE id=:id
                """),
                    params,
                )
                await db.commit()


@asynccontextmanager
async def release_guard(guard):
    try:
        yield
    finally:
        try:
            await guard.release()
        except LockError:
            pass


def twitch_error_code(error: AppError) -> str:
    if isinstance(error, TwitchError) and error.upstream_status:
        return f"TWITCH_HTTP_{error.upstream_status}"
    return error.code
