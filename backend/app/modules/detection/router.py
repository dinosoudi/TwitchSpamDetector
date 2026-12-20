from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.core.exceptions import AppError
from app.modules.detection.schemas import (
    MessageAcceptedResponse,
    SimulatedMessageRequest,
)
from app.modules.monitoring.service import fetch_session
from app.modules.twitch.eventsub import ChatMessage

router = APIRouter(prefix="/monitoring-sessions", tags=["Dev"])


@router.post(
    "/{session_id}/messages", response_model=MessageAcceptedResponse, status_code=202
)
async def enqueue_simulated_message(
    session_id: UUID,
    payload: SimulatedMessageRequest,
    request: Request,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    app = request.app.state
    if not app.sessions.settings.development:
        raise AppError("DEV_FORBIDDEN", "Simulated messages are disabled", 403)
    row = await fetch_session(db, session_id, account)
    if (
        row["source"] != "SIMULATED"
        or row["mode"] != "OBSERVATION"
        or row["status"] != "RUNNING"
    ):
        raise AppError(
            "SIMULATION_CONFLICT",
            "An open simulated Observation Mode session is required",
            409,
        )
    message = ChatMessage(
        payload.message_id,
        payload.twitch_user_id,
        payload.username,
        payload.message_content,
        False,
    )
    status = await app.monitoring.enqueue(row, message)
    return MessageAcceptedResponse(
        message_id=payload.message_id, session_id=session_id, status=status
    )
