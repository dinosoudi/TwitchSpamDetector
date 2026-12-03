from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.modules.sanctions.schemas import SanctionCreate, SanctionPage, SanctionResponse

router = APIRouter(prefix="/sanctions", tags=["Sanctions"])


async def get_sanction(db: AsyncSession, account_id, sanction_id):
    result = await db.execute(
        text("""
        SELECT s.*, c.channel_id, c.source, c.twitch_user_id, c.username_snapshot
        FROM sanctions s
        JOIN moderation_cases c ON c.id=s.case_id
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
    data["can_revoke"] = row["status"] == "APPLIED"
    return SanctionResponse.model_validate(data)


@router.get("", response_model=SanctionPage)
async def list_sanctions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    channel_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    source: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    execution_mode: str | None = Query(default=None),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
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
        SELECT s.*, c.channel_id, c.source, c.twitch_user_id, c.username_snapshot
        FROM sanctions s
        JOIN moderation_cases c ON c.id=s.case_id
        WHERE {where}
        ORDER BY s.created_at DESC, s.id DESC
        LIMIT :limit OFFSET :offset
        """),
        params,
    )
    items = [sanction_response(row) for row in result.mappings().all()]
    return SanctionPage(items=items, page=page, page_size=page_size, total=total)


@router.get("/{sanction_id}", response_model=SanctionResponse)
async def get_sanction_detail(
    sanction_id: str,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = await get_sanction(db, account_id, sanction_id)
    return sanction_response(row)


@router.post("", response_model=SanctionResponse, status_code=202)
async def request_sanction(
    payload: SanctionCreate,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    result = await db.execute(
        text("""
        SELECT c.*, s.id AS sanction_id, s.status AS sanction_status
        FROM moderation_cases c
        LEFT JOIN sanctions s ON s.case_id=c.id
        WHERE c.id=:case_id AND c.account_id=:account_id
        """),
        {"case_id": payload.case_id, "account_id": account_id},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Moderation case not found")
    if row["sanction_id"] is not None:
        sanction_row = await get_sanction(db, account_id, row["sanction_id"])
        return sanction_response(sanction_row)

    if row["status"] != "CONFIRMED":
        raise HTTPException(status_code=409, detail="Case is not confirmed")

    raise HTTPException(
        status_code=501,
        detail="Real Twitch sanction dispatch is not implemented yet",
    )


@router.post("/{sanction_id}/revoke", response_model=SanctionResponse)
async def revoke_sanction(
    sanction_id: str,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = await get_sanction(db, account_id, sanction_id)
    if row["status"] == "REVOKED":
        return sanction_response(row)
    raise HTTPException(
        status_code=501,
        detail="External sanction revocation is not implemented yet",
    )
