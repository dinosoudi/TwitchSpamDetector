from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sanctions.schemas import SanctionPage, SanctionResponse

SANCTION_SELECT = """
SELECT s.*, c.channel_id, c.source, c.twitch_user_id, c.username_snapshot,
       EXISTS (
           SELECT 1 FROM monitoring_sessions m JOIN accounts a ON a.id=m.account_id
           JOIN channels ch ON ch.id=m.channel_id
           WHERE m.channel_id=c.channel_id AND m.account_id=c.account_id AND m.source='TWITCH'
             AND m.status='RUNNING' AND m.mode='ACTIVE' AND m.connection_status='CONNECTED'
             AND a.twitch_user_id=ch.twitch_channel_id
       ) AS active_owner
FROM sanctions s
JOIN moderation_cases c ON c.id=s.case_id
"""


async def get_sanction(db: AsyncSession, account_id, sanction_id):
    result = await db.execute(
        text(f"""
        {SANCTION_SELECT}
        WHERE s.id=CAST(:sanction_id AS uuid) AND c.account_id=:account_id
        """),
        {"sanction_id": sanction_id, "account_id": account_id},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Sanction not found")
    return row


def sanction_response(row) -> SanctionResponse:
    data = dict(row)
    data["can_revoke"] = (
        row["status"] == "APPLIED"
        and row["source"] == "TWITCH"
        and row["error_code"] != "REVOKE_PENDING"
        and row["active_owner"]
        and row["expires_at"] > datetime.now(UTC)
    )
    return SanctionResponse.model_validate(data)


async def find_sanctions(
    db: AsyncSession,
    account_id: UUID,
    *,
    page: int,
    page_size: int,
    channel_id: UUID | None,
    user_id: str | None,
    source: str | None,
    status: str | None,
    execution_mode: str | None,
    session_id: UUID | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
) -> SanctionPage:
    conditions = ["c.account_id=:account_id"]
    params: dict = {"account_id": account_id}
    if channel_id:
        conditions.append("c.channel_id=CAST(:channel_id AS uuid)")
        params["channel_id"] = channel_id
    if session_id:
        conditions.append("c.session_id=CAST(:session_id AS uuid)")
        params["session_id"] = session_id
    if source:
        conditions.append("c.source=:source")
        params["source"] = source
    if user_id:
        conditions.append("c.twitch_user_id=:user_id")
        params["user_id"] = user_id
    if status:
        conditions.append("s.status=:status")
        params["status"] = status
    if execution_mode:
        conditions.append("s.execution_mode=:execution_mode")
        params["execution_mode"] = execution_mode

    if from_ is not None:
        conditions.append("s.created_at>=:from_at")
        params["from_at"] = from_
    if to is not None:
        conditions.append("s.created_at<:to_at")
        params["to_at"] = to
    where = " AND ".join(conditions)
    count_result = await db.execute(
        text(f"""
        SELECT COUNT(*)
        FROM sanctions s
        JOIN moderation_cases c ON c.id=s.case_id
        WHERE {where}
        """),
        params,
    )
    total = int(count_result.scalar_one())

    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    result = await db.execute(
        text(f"""
        {SANCTION_SELECT}
        WHERE {where}
        ORDER BY s.created_at DESC, s.id DESC
        LIMIT :limit OFFSET :offset
        """),
        params,
    )
    items = [sanction_response(row) for row in result.mappings().all()]
    return SanctionPage(items=items, page=page, page_size=page_size, total=total)
