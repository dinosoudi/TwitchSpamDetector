from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.modules.history.schemas import (
    HistoryResponse,
    HistoryViolation,
    HistoryViolationPage,
    UserSummary,
    UserSummaryPage,
)

router = APIRouter(prefix="/channels", tags=["History"])


@router.get("/{channel_id}/users", response_model=UserSummaryPage)
async def search_users(
    channel_id: str,
    q: str = Query(min_length=1, max_length=128),
    source: str = Query(default="TWITCH"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if source not in {"TWITCH", "SIMULATED"}:
        raise HTTPException(status_code=422, detail="Invalid source")
    params = {
        "account_id": account_id,
        "channel_id": channel_id,
        "q": f"%{q.lower()}%",
        "source": source,
    }
    count = await db.execute(
        text("""
        SELECT COUNT(*) FROM (
            SELECT DISTINCT twitch_user_id
            FROM moderation_cases
            WHERE account_id=:account_id
              AND channel_id=CAST(:channel_id AS uuid)
              AND source=:source
              AND (lower(twitch_user_id)=lower(:q) OR lower(username_snapshot) LIKE :q)
        ) users
        """),
        params,
    )
    total = int(count.scalar_one())
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    result = await db.execute(
        text("""
        SELECT twitch_user_id, username_snapshot, source, MAX(received_at) AS last_seen_at
        FROM moderation_cases
        WHERE account_id=:account_id
          AND channel_id=CAST(:channel_id AS uuid)
          AND source=:source
          AND (lower(twitch_user_id)=lower(:q) OR lower(username_snapshot) LIKE :q)
        GROUP BY twitch_user_id, username_snapshot, source
        ORDER BY last_seen_at DESC, twitch_user_id
        LIMIT :limit OFFSET :offset
        """),
        params,
    )
    items = [
        UserSummary.model_validate(row, from_attributes=True)
        for row in result.mappings().all()
    ]
    return UserSummaryPage(items=items, page=page, page_size=page_size, total=total)


@router.get("/{channel_id}/users/{user_id}/history", response_model=HistoryResponse)
async def get_history(
    channel_id: str,
    user_id: str,
    source: str = Query(default="TWITCH"),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if source not in {"TWITCH", "SIMULATED"}:
        raise HTTPException(status_code=422, detail="Invalid source")
    result = await db.execute(
        text("""
        WITH base AS (
            SELECT c.*
            FROM moderation_cases c
            WHERE c.account_id=:account_id
              AND c.channel_id=CAST(:channel_id AS uuid)
              AND c.twitch_user_id=:user_id
              AND c.source=:source
        ), violations AS (
            SELECT v.status, v.case_id
            FROM violations v JOIN base b ON b.id=v.case_id
        ), sanctions AS (
            SELECT s.status, s.execution_mode
            FROM sanctions s JOIN base b ON b.id=s.case_id
        )
        SELECT
            CAST(:channel_id AS uuid) AS channel_id,
            :user_id AS twitch_user_id,
            COALESCE((SELECT username_snapshot FROM base ORDER BY received_at DESC LIMIT 1), '') AS username_snapshot,
            :source AS source,
            (SELECT COUNT(*) FROM violations WHERE status='CONFIRMED') AS confirmed_violations,
            (SELECT COUNT(*) FROM violations WHERE status='DISMISSED') AS dismissed_violations,
            (SELECT COUNT(*) FROM violations WHERE status='PENDING_REVIEW') AS pending_violations,
            (SELECT COUNT(*) FROM base WHERE status='CONFIRMED') AS confirmed_cases,
            (SELECT COUNT(*) FROM base WHERE status='DISMISSED') AS dismissed_cases,
            (SELECT COUNT(*) FROM base WHERE status='PENDING_REVIEW') AS pending_cases,
            (SELECT COUNT(*) FROM sanctions WHERE status='SIMULATED') AS simulated_timeouts,
            (SELECT COUNT(*) FROM sanctions WHERE status='APPLIED') AS real_timeouts_applied_total,
            (SELECT MAX(received_at) FROM base) AS last_case_at
        """),
        {
            "account_id": account_id,
            "channel_id": channel_id,
            "user_id": user_id,
            "source": source,
        },
    )
    row = result.mappings().first()
    if row is None or row["last_case_at"] is None:
        raise HTTPException(status_code=404, detail="User history not found")
    return HistoryResponse.model_validate(dict(row))


@router.get(
    "/{channel_id}/users/{user_id}/violations", response_model=HistoryViolationPage
)
async def list_user_violations(
    channel_id: str,
    user_id: str,
    source: str = Query(default="TWITCH"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    rule_id: int | None = Query(default=None),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if source not in {"TWITCH", "SIMULATED"}:
        raise HTTPException(status_code=422, detail="Invalid source")
    conditions = [
        "c.account_id=:account_id",
        "c.channel_id=CAST(:channel_id AS uuid)",
        "c.twitch_user_id=:user_id",
        "c.source=:source",
    ]
    params: dict = {
        "account_id": account_id,
        "channel_id": channel_id,
        "user_id": user_id,
        "source": source,
    }
    if status:
        conditions.append("v.status=:status")
        params["status"] = status
    if rule_id:
        conditions.append("v.rule_id=:rule_id")
        params["rule_id"] = rule_id
    where = " AND ".join(conditions)
    count = await db.execute(
        text(
            f"SELECT COUNT(*) FROM moderation_cases c JOIN violations v ON v.case_id=c.id WHERE {where}"
        ),
        params,
    )
    total = int(count.scalar_one())
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    result = await db.execute(
        text(f"""
        SELECT c.id AS case_id, c.channel_id, c.received_at,
               jsonb_build_object(
                   'id',v.id,'rule_id',v.rule_id,'status',v.status,
                   'timeout_seconds',v.timeout_seconds,'detection_method',v.detection_method,
                   'confidence_score',v.confidence_score,'evidence',v.evidence,
                   'model_version',v.model_version,'reviewed_by',v.reviewed_by,
                   'reviewed_at',v.reviewed_at,'review_reason',v.review_reason,
                   'created_at',v.created_at
               ) AS violation
        FROM moderation_cases c JOIN violations v ON v.case_id=c.id
        WHERE {where}
        ORDER BY c.received_at DESC, v.rule_id
        LIMIT :limit OFFSET :offset
        """),
        params,
    )
    items = [
        HistoryViolation.model_validate(dict(row), from_attributes=True)
        for row in result.mappings().all()
    ]
    return HistoryViolationPage(
        items=items, page=page, page_size=page_size, total=total
    )
