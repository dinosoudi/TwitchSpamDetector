from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_web_session
from app.core.db import get_db_session
from app.core.exceptions import AppError
from app.modules.auth.sessions import WebSession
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
    session: WebSession = Depends(get_web_session),
    db: AsyncSession = Depends(get_db_session),
):
    app = request.app.state
    received_at, received_clock = datetime.now(UTC), monotonic()
    if not app.sessions.settings.development:
        raise AppError("DEV_FORBIDDEN", "Simulated messages are disabled", 403)
    row = await fetch_session(db, session_id, session.account_id)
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
    status = await app.monitoring.enqueue(
        row,
        message,
        profile=session.profile,
        received_at=received_at,
        received_clock=received_clock,
    )
    return MessageAcceptedResponse(
        message_id=payload.message_id, session_id=session_id, status=status
    )
