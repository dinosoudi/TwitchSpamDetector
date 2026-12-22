from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id, get_web_session
from app.core.db import get_db_session
from app.core.exceptions import AppError
from app.modules.auth.sessions import WebSession
from app.modules.channels.service import linked_channel
from app.modules.monitoring.service import fetch_session

router = APIRouter(prefix="/monitoring-sessions", tags=["Monitoring"])
Mode = Literal["OBSERVATION", "ACTIVE"]
Source = Literal["TWITCH", "SIMULATED"]
SessionStatus = Literal["RUNNING", "STOPPED", "FAILED"]
SESSION_FIELDS = (
    "id",
    "channel_id",
    "source",
    "mode",
    "mode_epoch",
    "status",
    "connection_status",
    "started_at",
    "ended_at",
    "stop_reason",
)


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: UUID
    source: Source = "TWITCH"
    mode: Mode = "OBSERVATION"


class ModeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Mode
    confirm_active: bool = False


def session_body(row):
    return {key: row[key] for key in SESSION_FIELDS}


@router.post("", status_code=201)
async def start(
    payload: SessionCreate,
    request: Request,
    session: WebSession = Depends(get_web_session),
    db: AsyncSession = Depends(get_db_session),
):
    app = request.app.state
    channel = await linked_channel(db, session.account_id, payload.channel_id)
    if payload.mode == "ACTIVE":
        raise AppError(
            "OBSERVATION_REQUIRED",
            "Start in Observation Mode before activating Active Mode",
            422,
        )
    if payload.source == "SIMULATED":
        if not app.sessions.settings.development:
            raise AppError("DEV_FORBIDDEN", "Simulated sessions are disabled", 403)
        connection = "CONNECTED"
    else:
        if (
            session.synthetic
            or not channel["twitch_channel_id"].isascii()
            or not channel["twitch_channel_id"].isdecimal()
        ):
            raise AppError(
                "TWITCH_ACCOUNT_REQUIRED",
                "A Twitch account and channel are required",
                403,
            )
        if len(app.sessions.settings.retention_hmac_key.get_secret_value()) < 32:
            raise AppError(
                "LIVE_NOT_CONFIGURED", "Live chat retention must be configured", 503
            )
        await app.tokens.credentials(session.account_id)
        if app.sessions.settings.live_ml:
            await app.monitoring.prepare_ml()
        connection = "CONNECTING"
    try:
        row = (
            (
                await db.execute(
                    text("""
            INSERT INTO monitoring_sessions (id,account_id,channel_id,source,status,connection_status)
            VALUES (:id,:account,:channel,:source,'RUNNING',:connection) RETURNING *
        """),
                    {
                        "id": uuid4(),
                        "account": session.account_id,
                        "channel": payload.channel_id,
                        "source": payload.source,
                        "connection": connection,
                    },
                )
            )
            .mappings()
            .one()
        )
        await db.commit()
    except IntegrityError as error:
        raise AppError(
            "MONITORING_ALREADY_RUNNING",
            "There is already a running monitoring session",
            409,
        ) from error
    if payload.source == "TWITCH":
        await app.monitoring.start_eventsub(row, channel["twitch_channel_id"])
    return session_body(row)


@router.get("")
async def list_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    channel_id: UUID | None = None,
    source: Source | None = None,
    status: SessionStatus | None = None,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    where = ["account_id=:account"]
    params: dict = {"account": account}
    for key, value in (
        ("channel_id", channel_id),
        ("source", source),
        ("status", status),
    ):
        if value is not None:
            where.append(f"{key}=:{key}")
            params[key] = value
    condition = " AND ".join(where)
    total = await db.scalar(
        text(f"SELECT COUNT(*) FROM monitoring_sessions WHERE {condition}"), params
    )
    rows = await db.execute(
        text(f"""
        SELECT * FROM monitoring_sessions WHERE {condition} ORDER BY started_at DESC,id DESC
        LIMIT :limit OFFSET :offset
    """),
        {**params, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return {
        "items": [session_body(row) for row in rows.mappings()],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


@router.get("/{session_id}")
async def detail(
    session_id: UUID,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    return session_body(await fetch_session(db, session_id, account))


@router.post("/{session_id}/stop")
async def stop(
    session_id: UUID, request: Request, account: UUID = Depends(get_account_id)
):
    return session_body(
        await request.app.state.monitoring.stop(session_id, account, "USER_STOPPED")
    )


@router.patch("/{session_id}/mode")
async def update_mode(
    session_id: UUID,
    payload: ModeUpdate,
    request: Request,
    session: WebSession = Depends(get_web_session),
):
    try:
        row = await request.app.state.monitoring.change_mode(
            session_id,
            session.account_id,
            payload.mode,
            payload.confirm_active,
            session.synthetic,
        )
    except IntegrityError as error:
        raise AppError(
            "CHANNEL_ALREADY_ACTIVE",
            "This channel already has an Active Mode session",
            409,
        ) from error
    return session_body(row)


@router.get("/{session_id}/statistics")
async def statistics(
    session_id: UUID,
    request: Request,
    account: UUID = Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = await fetch_session(db, session_id, account)
    metrics = await request.app.state.monitoring.metrics(db, row)
    unique = metrics["messages_received"] - metrics["duplicate_messages"]
    params = {"session": session_id}
    cases = (
        await db.execute(
            text("""
        SELECT status, count(*) AS total FROM moderation_cases WHERE session_id=:session GROUP BY status
    """),
            params,
        )
    ).all()
    case_counts: dict[str, int] = dict(cases)
    sanction_rows = (
        (
            await db.execute(
                text("""
        SELECT s.status, count(*) AS total, count(s.executed_at) AS executed
        FROM sanctions s JOIN moderation_cases c ON c.id=s.case_id WHERE c.session_id=:session GROUP BY s.status
    """),
                params,
            )
        )
        .mappings()
        .all()
    )
    sanctions = {record["status"]: record["total"] for record in sanction_rows}
    rules = (
        (
            await db.execute(
                text("""
        SELECT r.id AS rule_id,COUNT(v.id) AS detected,
            COUNT(*) FILTER (WHERE v.status='CONFIRMED') AS confirmed,
            COUNT(*) FILTER (WHERE v.status='DISMISSED') AS dismissed,
            COUNT(*) FILTER (WHERE v.status='PENDING_REVIEW') AS pending_review
        FROM rules r LEFT JOIN (
            violations v JOIN moderation_cases c ON c.id=v.case_id AND c.session_id=:session
        ) ON v.rule_id=r.id GROUP BY r.id ORDER BY r.id
    """),
                params,
            )
        )
        .mappings()
        .all()
    )
    return {
        "session_id": session_id,
        **metrics,
        "unique_messages": unique,
        "pending_messages": max(
            0,
            unique
            - metrics["messages_analyzed"]
            - metrics["processing_errors"]
            - metrics["dropped_messages"],
        ),
        "cases_detected": sum(case_counts.values()),
        "cases_pending_review": case_counts.get("PENDING_REVIEW", 0),
        "cases_confirmed": case_counts.get("CONFIRMED", 0),
        "cases_dismissed": case_counts.get("DISMISSED", 0),
        "sanctions_simulated": sanctions.get("SIMULATED", 0),
        "sanctions_by_status": sanctions,
        "sanctions_real_applied_total": sum(
            record["executed"] for record in sanction_rows
        ),
        "rule_counts": [dict(rule) for rule in rules],
        "metrics_partial": row["stop_reason"] == "PROCESS_RESTART",
        "as_of": datetime.now(UTC),
    }
