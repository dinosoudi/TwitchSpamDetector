import asyncio
import ipaddress
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.exceptions import AppError
from app.modules.channels.service import linked_channel, twitch_permissions
from app.modules.detection.contract import DetectionContext
from app.modules.detection.ml.models import Profile
from app.modules.detection.ml.runtime import Evaluation, MLRuntime
from app.modules.detection.pipeline import DetectionPipeline
from app.modules.detection.repetition import register_delivery
from app.modules.twitch.client import TwitchError
from app.modules.twitch.eventsub import ChatMessage, EventSub

logger = logging.getLogger(__name__)
SELECT_SESSION = text(
    "SELECT * FROM monitoring_sessions WHERE id=:id AND account_id=:account"
)
COUNTERS = (
    "messages_received",
    "duplicate_messages",
    "messages_analyzed",
    "processing_errors",
    "dropped_messages",
    "ml_skipped_messages",
)
METRICS_TTL = 86_400


async def fetch_session(db: AsyncSession, session_id: UUID, account: UUID):
    row = (
        (await db.execute(SELECT_SESSION, {"id": session_id, "account": account}))
        .mappings()
        .one_or_none()
    )
    if not row:
        raise AppError("MONITORING_NOT_FOUND", "Monitoring session not found", 404)
    return row


class MonitoringService:
    def __init__(
        self,
        settings: Settings,
        db: async_sessionmaker,
        redis: Redis,
        tokens,
        sanctions,
        locks,
    ):
        self.settings = settings
        self.db = db
        self.redis = redis
        self.tokens = tokens
        self.sanctions = sanctions
        self.locks = locks
        self.ml = MLRuntime(settings)
        self.pipeline = DetectionPipeline(
            redis,
            retention_key=settings.retention_hmac_key.get_secret_value(),
            ml=self.ml,
        )
        self.queue: asyncio.Queue[DetectionContext] = asyncio.Queue(maxsize=1000)
        self.worker: asyncio.Task | None = None
        self.maintenance: asyncio.Task | None = None
        self.eventsub: dict[UUID, asyncio.Task] = {}
        self.intake_lock = asyncio.Lock()
        self.on_decision: Callable[[float], None] | None = None

    async def prepare_ml(self) -> None:
        try:
            await self.ml.prepare()
        except (ImportError, OSError, ValueError, RuntimeError) as error:
            raise AppError(
                "ML_UNAVAILABLE",
                "Check the ML dependencies, local weights and device",
                503,
            ) from error

    def is_dev_host(self, host: str) -> bool:
        try:
            address = ipaddress.ip_address(host)
            return address.is_loopback or any(
                address in ipaddress.ip_network(network, strict=False)
                for network in self.settings.dev_networks.split(",")
                if network.strip()
            )
        except ValueError:
            return False

    async def startup(self) -> None:
        async with self.db.begin() as db:
            await db.execute(
                text("""
                UPDATE monitoring_sessions SET status='FAILED',connection_status='DISCONNECTED',
                    ended_at=now(),stop_reason='PROCESS_RESTART',mode_epoch=mode_epoch+1
                WHERE status='RUNNING'
            """)
            )
            await db.execute(
                text("""
                UPDATE sanctions SET status=CASE WHEN dispatched_at IS NULL THEN 'CANCELLED' ELSE 'UNKNOWN' END,
                    error_code=CASE WHEN dispatched_at IS NULL THEN 'PROCESS_RESTART' ELSE 'APPLY_UNKNOWN' END
                WHERE status='PENDING'
            """)
            )
            await db.execute(
                text("""
                UPDATE sanctions SET status='UNKNOWN',error_code='REVOKE_UNKNOWN' WHERE error_code='REVOKE_PENDING'
            """)
            )
        self.worker = asyncio.create_task(self.work())
        self.maintenance = asyncio.create_task(self.maintain())

    async def shutdown(self) -> None:
        tasks = [
            task
            for task in [self.maintenance, self.worker, *self.eventsub.values()]
            if task
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.eventsub.clear()
        self.ml.close()

    async def start_eventsub(self, row, broadcaster: str) -> None:
        session_id, account = row["id"], row["account_id"]
        if session_id not in self.eventsub:
            self.locks.receipt_modes[session_id] = (row["mode"], row["mode_epoch"])
            self.eventsub[session_id] = asyncio.create_task(
                self.stream(session_id, account, broadcaster)
            )

    async def stream(self, session_id: UUID, account: UUID, broadcaster: str) -> None:
        async def subscribe(socket_id: str) -> None:
            async with self.db() as db:
                row = await fetch_session(db, session_id, account)
                if row["status"] != "RUNNING":
                    raise AppError(
                        "MONITORING_STOPPED", "Monitoring session is not running", 401
                    )
            access, identity = await self.tokens.credentials(account)
            try:
                await self.tokens.twitch.subscribe_chat(
                    access, identity.user_id, broadcaster, socket_id
                )
            except TwitchError as error:
                if error.upstream_status != 401:
                    raise
                access, identity = await self.tokens.credentials(account, force=True)
                await self.tokens.twitch.subscribe_chat(
                    access, identity.user_id, broadcaster, socket_id
                )

        async def on_status(status: str) -> None:
            async with self.locks[session_id], self.db.begin() as db:
                await db.execute(
                    text("""
                    UPDATE monitoring_sessions SET connection_status=:status WHERE id=:id AND status='RUNNING'
                """),
                    {"id": session_id, "status": status},
                )

        async def receive(message: ChatMessage) -> None:
            received_at, received_clock = datetime.now(UTC), monotonic()
            snapshot = self.locks.receipt_modes.get(session_id)
            if snapshot is None:
                return
            if not await self.tokens.sessions.active(account):
                raise AppError(
                    "SESSION_REQUIRED", "Twitch authorization has expired", 401
                )
            async with self.db() as db:
                row = await fetch_session(db, session_id, account)
            if row["status"] != "RUNNING":
                return
            try:
                mode, epoch = snapshot
                await self.enqueue(
                    {**row, "mode": mode, "mode_epoch": epoch},
                    message,
                    live=True,
                    received_at=received_at,
                    received_clock=received_clock,
                )
            except AppError as error:
                if error.status_code != 429:
                    raise

        try:
            reason = await EventSub(subscribe, broadcaster, receive, on_status).run()
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - isolate the background connection.
            logger.warning(
                "EventSub stopped (session %s, %s)", session_id, type(error).__name__
            )
            reason = "EVENTSUB_ERROR"
        try:
            await self.stop(session_id, account, reason, failed=True)
        finally:
            self.eventsub.pop(session_id, None)

    async def stop(
        self, session_id: UUID, account: UUID, reason: str, *, failed: bool = False
    ):
        async with self.locks[session_id], self.db.begin() as db:
            row = await fetch_session(db, session_id, account)
            if row["status"] != "RUNNING":
                return row
            await db.execute(
                text("""
                UPDATE monitoring_sessions SET status=:status, connection_status='DISCONNECTED',
                    stop_reason=:reason, ended_at=now(), mode_epoch=mode_epoch+1 WHERE id=:id
            """),
                {
                    "id": session_id,
                    "status": "FAILED" if failed else "STOPPED",
                    "reason": reason,
                },
            )
            await db.execute(
                text("""
                UPDATE sanctions SET status='CANCELLED',error_code=:reason WHERE status='PENDING'
                  AND dispatched_at IS NULL AND case_id IN (SELECT id FROM moderation_cases WHERE session_id=:id)
            """),
                {"id": session_id, "reason": reason},
            )
            row = await fetch_session(db, session_id, account)
        task = self.eventsub.pop(session_id, None)
        self.locks.receipt_modes.pop(session_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return row

    async def stop_account(self, account: UUID, reason: str) -> None:
        async with self.db() as db:
            ids = (
                await db.scalars(
                    text("""
                SELECT id FROM monitoring_sessions WHERE account_id=:account AND status='RUNNING'
            """),
                    {"account": account},
                )
            ).all()
        for session in ids:
            await self.stop(session, account, reason, failed=reason != "LOGOUT")

    async def change_mode(
        self,
        session_id: UUID,
        account: UUID,
        mode: str,
        confirmed: bool,
        synthetic: bool,
    ):

        async with self.locks[session_id], self.db.begin() as db:
            row = await fetch_session(db, session_id, account)
            if row["status"] != "RUNNING":
                raise AppError(
                    "MONITORING_STOPPED", "Monitoring session is not running", 409
                )
            if mode == "ACTIVE":
                if synthetic or row["source"] != "TWITCH" or not confirmed:
                    raise AppError(
                        "ACTIVE_FORBIDDEN",
                        "Active Mode requires a Twitch session and explicit confirmation",
                        403,
                    )
                if row["connection_status"] != "CONNECTED":
                    raise AppError(
                        "TWITCH_DISCONNECTED",
                        "Connect to Twitch chat before activating Active Mode",
                        409,
                    )
                channel = await linked_channel(db, account, row["channel_id"])
                permissions, _, _ = await twitch_permissions(
                    self.tokens, account, channel, force=True
                )
                if not permissions["can_activate"]:
                    raise AppError(
                        "MODERATION_PERMISSION_REQUIRED",
                        "Twitch moderation permissions are required",
                        403,
                    )
            if row["mode"] != mode:
                await db.execute(
                    text("""
                    UPDATE monitoring_sessions SET mode=:mode,mode_epoch=mode_epoch+1 WHERE id=:id
                """),
                    {"id": session_id, "mode": mode},
                )
                await db.execute(
                    text("""
                    UPDATE sanctions SET status='CANCELLED',error_code='MODE_CHANGED'
                    WHERE status='PENDING' AND dispatched_at IS NULL
                      AND case_id IN (SELECT id FROM moderation_cases WHERE session_id=:id)
                """),
                    {"id": session_id},
                )
            updated = await fetch_session(db, session_id, account)
            await db.commit()
            if session_id in self.locks.receipt_modes:
                self.locks.receipt_modes[session_id] = (
                    updated["mode"],
                    updated["mode_epoch"],
                )
            return updated

    async def enqueue(
        self,
        row,
        message: ChatMessage,
        *,
        live: bool = False,
        profile: Profile = "deterministic",
        received_at: datetime | None = None,
        received_clock: float | None = None,
    ) -> str:
        async with self.intake_lock:
            if row["source"] == "TWITCH":
                profile = "real_ml" if self.settings.live_ml else "deterministic"
            return await self._enqueue(
                row, message, live, received_at, received_clock, profile
            )

    async def _enqueue(
        self,
        row,
        message: ChatMessage,
        live: bool,
        received_at: datetime | None,
        received_clock: float | None,
        profile: Profile,
    ) -> str:
        context = DetectionContext(
            account_id=str(row["account_id"]),
            channel_id=str(row["channel_id"]),
            session_id=str(row["id"]),
            source=row["source"],
            twitch_user_id=message.user_id,
            username=message.username,
            message_id=message.message_id,
            message_content=message.content,
            mode=row["mode"],
            mode_epoch=row["mode_epoch"],
            is_moderator=message.protected,
            profile=profile,
            received_at=received_at or datetime.now(UTC),
            received_clock=received_clock
            if received_clock is not None
            else monotonic(),
        )
        if self.worker is None or self.worker.done():
            raise AppError(
                "WORKER_UNAVAILABLE", "The detection worker is unavailable", 503
            )
        state = await register_delivery(
            self.redis,
            context,
            METRICS_TTL,
            queue_full=self.queue.full(),
            live=live,
        )
        if state == -1:
            raise AppError("QUEUE_FULL", "The detection queue is full", 429)
        if not state:
            return "DUPLICATE"
        self.queue.put_nowait(context)
        return "QUEUED"

    async def count(self, session: str, field: str, *, ml_skipped: bool) -> None:
        async with self.redis.pipeline(transaction=True) as pipe:
            key = f"metrics:{session}"
            pipe.hincrby(key, field, 1)
            if field == "messages_analyzed" and ml_skipped:
                pipe.hincrby(key, "ml_skipped_messages", 1)
            pipe.expire(key, METRICS_TTL)
            await pipe.execute()

    async def work(self) -> None:
        while True:
            first = await self.queue.get()
            contexts = [first]
            if first.profile == "real_ml":
                # Never delay an isolated message. Stop at the first FIFO boundary.
                while len(contexts) < self.ml.batch_size and not self.queue.empty():
                    item = self.queue.get_nowait()
                    contexts.append(item)
                    if not first.can_batch_with(item):
                        break
            remaining = len(contexts)
            try:
                evaluations = await self._precompute(contexts) if remaining > 1 else {}
                for index, context in enumerate(contexts):
                    remaining -= 1
                    await self._process_one(context, evaluations.get(index))
            finally:
                # The active item is accounted for in _process_one, even on shutdown.
                for pending in contexts[len(contexts) - remaining :]:
                    await self._finish(pending, "dropped_messages", True)

    async def _precompute(
        self, contexts: list[DetectionContext]
    ) -> dict[int, Evaluation]:
        first = contexts[0]
        batch = contexts if first.can_batch_with(contexts[-1]) else contexts[:-1]
        if len(batch) < 2:
            return {}
        # Check exclusions before inference. Recheck all guards per message after
        # inference, keeping Redis repetition, commits and sanctions strictly FIFO.
        try:
            if not await self.tokens.sessions.active(UUID(first.account_id)):
                return {}
            async with self.db() as db:
                for context in batch:
                    if await self.pipeline.eligible_settings(db, context) is None:
                        return {}
            return dict(enumerate(await self.ml.evaluate_batch(batch)))
        except Exception as error:  # noqa: BLE001 - isolate unexpected batch errors.
            logger.warning("ML batch unavailable (%s)", type(error).__name__)
            return {}

    async def _process_one(
        self, context: DetectionContext, evaluation: Evaluation | None
    ) -> None:
        field = "messages_analyzed"
        ml_skipped = True
        try:
            account = UUID(context.account_id)
            async with self.db() as db:
                row = await fetch_session(db, UUID(context.session_id), account)
                if row["status"] != "RUNNING" or not await self.tokens.sessions.active(
                    account
                ):
                    field = "dropped_messages"
                else:
                    decision = await self.pipeline.process(db, context, evaluation)
                    ml_skipped = decision.ml_skipped
                    await db.commit()
                    if decision.case_id:
                        await self.sanctions.decide(
                            db,
                            account,
                            decision.case_id,
                            moderator_message=context.is_moderator,
                        )
                    if self.on_decision is not None and context.source == "SIMULATED":
                        self.on_decision(monotonic() - context.received_clock)
        except asyncio.CancelledError:
            field = "dropped_messages"
            raise
        except Exception as error:  # noqa: BLE001 - keep the queue worker alive.
            logger.warning(
                "Detection failed (session %s, %s)",
                context.session_id,
                type(error).__name__,
            )
            field = "processing_errors"
        finally:
            await self._finish(context, field, ml_skipped)

    async def _finish(
        self, context: DetectionContext, field: str, ml_skipped: bool
    ) -> None:
        try:
            await self.count(context.session_id, field, ml_skipped=ml_skipped)
        except RedisError:
            logger.warning(
                "Detection metrics unavailable (session %s)", context.session_id
            )
        finally:
            self.queue.task_done()

    async def metrics(self, db: AsyncSession, row) -> dict[str, int]:
        data = await self.redis.hgetall(f"metrics:{row['id']}")
        return {name: max(int(data.get(name, 0)), row[name]) for name in COUNTERS}

    async def flush_metrics(self, db: AsyncSession) -> None:
        async for key in self.redis.scan_iter(match="metrics:*"):
            session_id = UUID(key.removeprefix("metrics:"))
            data = await self.redis.hgetall(key)
            assignments = ", ".join(
                f"{name}=GREATEST({name}, :{name})" for name in COUNTERS
            )
            await db.execute(
                text(f"UPDATE monitoring_sessions SET {assignments} WHERE id=:id"),
                {
                    "id": session_id,
                    **{name: int(data.get(name, 0)) for name in COUNTERS},
                },
            )

    async def maintain(self) -> None:
        while True:
            try:
                await self.tokens.maintain()
                async with self.db.begin() as db:
                    await self.flush_metrics(db)
                    await db.execute(
                        text("""
                        UPDATE sanctions SET status='EXPIRED' WHERE status='APPLIED'
                          AND expires_at<=now() AND error_code IS DISTINCT FROM 'REVOKE_PENDING'
                    """)
                    )
                    if self.settings.retention_hmac_key.get_secret_value():
                        await db.execute(
                            text("""
                            DELETE FROM moderation_cases WHERE source='TWITCH' AND received_at<now()-interval '7 days'
                        """)
                        )
                    active = (
                        await db.execute(
                            text("""
                        SELECT id,account_id FROM monitoring_sessions WHERE status='RUNNING' AND source='TWITCH'
                    """)
                        )
                    ).all()
                    unevaluated = (
                        await db.execute(
                            text("""
                        SELECT c.id,c.account_id FROM moderation_cases c
                        JOIN monitoring_sessions m ON m.id=c.session_id
                        WHERE c.status='CONFIRMED' AND NOT EXISTS (SELECT 1 FROM sanctions s WHERE s.case_id=c.id)
                          AND (c.mode_at_detection='OBSERVATION' OR c.source='SIMULATED' OR m.status<>'RUNNING'
                               OR c.mode_epoch<>m.mode_epoch OR c.received_at<now()-interval '5 minutes')
                        LIMIT 100
                    """)
                        )
                    ).all()
                for session_id, account in active:
                    if not await self.tokens.sessions.active(account):
                        await self.stop(
                            session_id, account, "TWITCH_REAUTH_REQUIRED", failed=True
                        )
                for case_id, account in unevaluated:
                    async with self.db() as db:
                        await self.sanctions.decide(db, account, case_id)
            except Exception as error:  # noqa: BLE001 - retry maintenance after a failed sweep.
                logger.warning(
                    "Monitoring maintenance failed (%s)", type(error).__name__
                )
            await asyncio.sleep(15)
