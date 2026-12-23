import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.detection.contract import DetectionContext, Detector
from app.modules.detection.links import UnauthorizedLinkDetector
from app.modules.detection.ml.runtime import Evaluation, MLRuntime
from app.modules.detection.repetition import MessageRepetitionDetector
from app.modules.moderation.service import persist_findings


@dataclass(frozen=True)
class Decision:
    case_id: UUID | None = None
    ml_skipped: bool = True


class DetectionPipeline:
    def __init__(
        self,
        redis: Redis,
        detectors: Sequence[Detector] | None = None,
        retention_key: str = "",
        ml: MLRuntime | None = None,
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
        self.ml = ml

    async def eligible_settings(self, db: AsyncSession, context: DetectionContext):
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
        return settings

    async def process(
        self,
        db: AsyncSession,
        context: DetectionContext,
        evaluation: Evaluation | None = None,
    ) -> Decision:
        settings = await self.eligible_settings(db, context)
        if settings is None:
            return Decision()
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
        snapshot = {
            "moderation_context": settings["moderation_context"],
            "contextual_terms": settings["contextual_terms"],
            "protected_sender": context.is_moderator,
        }
        skipped = True
        if self.ml is not None and context.profile != "deterministic":
            ml_findings, failures = (
                evaluation
                if evaluation is not None
                else await self.ml.evaluate(context)
            )
            findings.extend(ml_findings)
            skipped = context.profile == "stub_ml" or bool(failures)
            if failures:
                snapshot["ml_failures"] = failures
        case_id = await persist_findings(
            db,
            context,
            findings,
            snapshot,
        )
        return Decision(case_id, skipped)
