import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.detection.contract import DetectionContext, Detector
from app.modules.detection.links import UnauthorizedLinkDetector
from app.modules.detection.repetition import MessageRepetitionDetector
from app.modules.moderation.service import persist_findings


class DetectionPipeline:
    def __init__(
        self,
        redis: Redis,
        detectors: Sequence[Detector] | None = None,
        retention_key: str = "",
    ):
        self.detectors = (
            detectors
            if detectors is not None
            else (
                UnauthorizedLinkDetector(),
                MessageRepetitionDetector(redis),
            )
        )
        self.retention_key = retention_key

    async def process(self, db: AsyncSession, context: DetectionContext) -> UUID | None:
        result = await db.execute(
            text("""
                SELECT cs.* FROM monitoring_sessions s
                JOIN channel_settings cs ON (cs.account_id, cs.channel_id) = (s.account_id, s.channel_id)
                WHERE s.id=:session AND s.account_id=:account AND s.channel_id=:channel
                  AND s.source=:source AND s.status='RUNNING'
            """),
            {
                "session": UUID(context.session_id),
                "account": UUID(context.account_id),
                "channel": UUID(context.channel_id),
                "source": context.source,
            },
        )
        settings = result.mappings().first()
        if settings is None:
            return None
        known = await db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM moderation_cases WHERE account_id=:account
              AND channel_id=:channel AND source=:source AND message_id=:message)
        """),
            {
                "account": UUID(context.account_id),
                "channel": UUID(context.channel_id),
                "source": context.source,
                "message": context.message_id,
            },
        )
        if known:
            return None
        if context.source == "TWITCH":
            if not self.retention_key:
                return None
            subject = hmac.new(
                self.retention_key.encode(),
                context.twitch_user_id.encode(),
                hashlib.sha256,
            ).hexdigest()
            excluded = await db.scalar(
                text(
                    "SELECT EXISTS(SELECT 1 FROM retention_exclusions WHERE subject_key=:subject)"
                ),
                {"subject": subject},
            )
            if excluded:
                return None
        context = replace(
            context,
            allowed_domains=tuple(settings["allowed_domains"]),
            allowed_urls=tuple(settings["allowed_urls"]),
        )
        findings = []
        for detector in self.detectors:
            finding = await detector.detect(context)
            if finding.detected:
                findings.append(finding)
        return await persist_findings(
            db,
            context,
            findings,
            {
                "moderation_context": settings["moderation_context"],
                "contextual_terms": settings["contextual_terms"],
                "protected_sender": context.is_moderator,
            },
        )
