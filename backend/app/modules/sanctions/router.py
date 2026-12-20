from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.modules.sanctions.queries import (
    find_sanctions,
    get_sanction,
    sanction_response,
)
from app.modules.sanctions.schemas import (
    SanctionCreate,
    SanctionPage,
    SanctionResponse,
    SanctionStatus,
)

router = APIRouter(prefix="/sanctions", tags=["Sanctions"])


@router.get("", response_model=SanctionPage)
async def list_sanctions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    channel_id: UUID | None = None,
    session_id: UUID | None = None,
    source: Literal["TWITCH", "SIMULATED"] | None = None,
    user_id: str | None = Query(default=None, min_length=1, max_length=128),
    status: SanctionStatus | None = None,
    execution_mode: Literal["ACTIVE", "OBSERVATION"] | None = None,
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = Query(default=None),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    return await find_sanctions(
        db,
        account_id,
        page=page,
        page_size=page_size,
        channel_id=channel_id,
        session_id=session_id,
        source=source,
        user_id=user_id,
        status=status,
        execution_mode=execution_mode,
        from_=from_,
        to=to,
    )


@router.get("/{sanction_id}", response_model=SanctionResponse)
async def get_sanction_detail(
    sanction_id: UUID,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = await get_sanction(db, account_id, sanction_id)
    return sanction_response(row)


@router.post("", response_model=SanctionResponse, status_code=202)
async def request_sanction(
    payload: SanctionCreate,
    request: Request,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    sanction = await request.app.state.sanctions.decide(
        db, account_id, payload.case_id, manual=True
    )
    if sanction is None:
        raise HTTPException(status_code=409, detail="Case has no eligible timeout")
    return sanction_response(await get_sanction(db, account_id, sanction))


@router.post("/{sanction_id}/revoke", response_model=SanctionResponse)
async def revoke_sanction(
    sanction_id: UUID,
    request: Request,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    await request.app.state.sanctions.revoke(db, account_id, sanction_id)
    return sanction_response(await get_sanction(db, account_id, sanction_id))
