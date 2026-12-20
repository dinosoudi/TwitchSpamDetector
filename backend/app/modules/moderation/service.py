from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.detection.contract import DetectionContext, DetectionResult

RULES = text("""
    SELECT id, code, timeout_seconds FROM rules WHERE id = ANY(:ids) AND enabled
""")


async def enabled_rules(db: AsyncSession, ids: list[int]) -> dict:
    result = await db.execute(RULES, {"ids": ids})
    return {row["id"]: row for row in result.mappings()}


async def persist_findings(
    db: AsyncSession,
    context: DetectionContext,
    findings: list[DetectionResult],
    snapshot: dict,
) -> UUID | None:
    unique = {finding.rule_id: finding for finding in findings}
    if not unique:
        return None
    rules = await enabled_rules(db, list(unique))
    if not rules:
        return None
    pending = any(unique[rule_id].detected_by != "DETERMINISTIC" for rule_id in rules)
    now = datetime.now(UTC)
    result = await db.execute(
        text("""
            INSERT INTO moderation_cases
              (id, session_id, account_id, channel_id, source, message_id, twitch_user_id,
               username_snapshot, message_content, context_snapshot, mode_at_detection,
               mode_epoch, status, received_at, created_at, updated_at)
            VALUES (:id, :session, :account, :channel, :source, :message, :user_id,
                    :username, :content, :snapshot, :mode, :epoch, :status, :received, :now, :now)
            ON CONFLICT (account_id, channel_id, source, message_id) DO NOTHING
            RETURNING id
        """).bindparams(bindparam("snapshot", type_=JSONB)),
        {
            "id": uuid4(),
            "session": UUID(context.session_id),
            "account": UUID(context.account_id),
            "channel": UUID(context.channel_id),
            "source": context.source,
            "message": context.message_id,
            "user_id": context.twitch_user_id,
            "username": context.username,
            "content": context.message_content,
            "snapshot": snapshot,
            "mode": context.mode,
            "epoch": context.mode_epoch,
            "status": "PENDING_REVIEW" if pending else "CONFIRMED",
            "received": context.received_at,
            "now": now,
        },
    )
    case_id = result.scalar_one_or_none()
    if case_id is None:
        return None
    await db.execute(
        text("""
            INSERT INTO violations
              (id, case_id, rule_id, status, timeout_seconds, detection_method,
               confidence_score, evidence, model_version, created_at)
            VALUES (:id, :case_id, :rule, :status, :duration, :method,
                    :confidence, :evidence, :version, :now)
        """).bindparams(bindparam("evidence", type_=JSONB)),
        [
            {
                "id": uuid4(),
                "case_id": case_id,
                "rule": rule_id,
                "duration": rule["timeout_seconds"],
                "status": "CONFIRMED"
                if unique[rule_id].detected_by == "DETERMINISTIC"
                else "PENDING_REVIEW",
                "method": unique[rule_id].detected_by,
                "confidence": unique[rule_id].confidence_score,
                "evidence": unique[rule_id].evidence,
                "version": unique[rule_id].model_version,
                "now": now,
            }
            for rule_id, rule in rules.items()
        ],
    )
    return case_id
