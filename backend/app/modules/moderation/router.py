from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.modules.moderation.schemas import (
    CasePageResponse,
    CaseResponse,
    DevCaseCreate,
    ViolationReviewRequest,
)

router = APIRouter(prefix="/moderation-cases", tags=["Cases"])


async def get_case(db: AsyncSession, account_id, case_id):
    result = await db.execute(
        text("""
        SELECT c.*
        FROM moderation_cases c
        WHERE c.id = :case_id AND c.account_id = :account_id
        """),
        {"case_id": case_id, "account_id": account_id},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Moderation case not found")
    return row


async def get_violations(db: AsyncSession, case_id):
    result = await db.execute(
        text("""
        SELECT id, rule_id, status, timeout_seconds, detection_method,
               confidence_score, evidence, model_version, reviewed_by,
               reviewed_at, review_reason, created_at
        FROM violations
        WHERE case_id = :case_id
        ORDER BY rule_id
        """),
        {"case_id": case_id},
    )
    return [dict(row) for row in result.mappings().all()]


async def build_case(db: AsyncSession, account_id, case_row) -> CaseResponse:
    violations = await get_violations(db, case_row["id"])
    confirmed = sum(
        v["timeout_seconds"] for v in violations if v["status"] == "CONFIRMED"
    )
    potential = sum(
        v["timeout_seconds"] for v in violations if v["status"] != "DISMISSED"
    )
    sanction = await db.execute(
        text("SELECT id FROM sanctions WHERE case_id = :case_id"),
        {"case_id": case_row["id"]},
    )
    sanction_id = sanction.scalar_one_or_none()
    return CaseResponse(
        **dict(case_row),
        violations=violations,
        confirmed_duration_seconds=confirmed,
        potential_duration_seconds=potential,
        sanction_id=sanction_id,
        can_request_timeout=(
            case_row["status"] == "CONFIRMED"
            and case_row["source"] == "TWITCH"
            and case_row["mode_at_detection"] == "ACTIVE"
            and sanction_id is None
        ),
    )


@router.get("", response_model=CasePageResponse)
async def list_cases(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    channel_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    source: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    rule_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = Query(default=None),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if status is not None and status not in {
        "PENDING_REVIEW",
        "CONFIRMED",
        "DISMISSED",
    }:
        raise HTTPException(status_code=422, detail="Invalid case status")
    if source is not None and source not in {"TWITCH", "SIMULATED"}:
        raise HTTPException(status_code=422, detail="Invalid source")

    conditions = ["c.account_id = :account_id"]
    params: dict = {"account_id": account_id}
    if channel_id:
        conditions.append("c.channel_id = CAST(:channel_id AS uuid)")
        params["channel_id"] = channel_id
    if session_id:
        conditions.append("c.session_id = CAST(:session_id AS uuid)")
        params["session_id"] = session_id
    if source:
        conditions.append("c.source = :source")
        params["source"] = source
    if user_id:
        conditions.append("c.twitch_user_id = :user_id")
        params["user_id"] = user_id
    if rule_id:
        conditions.append(
            "EXISTS (SELECT 1 FROM violations v WHERE v.case_id=c.id AND v.rule_id=:rule_id)"
        )
        params["rule_id"] = rule_id
    if status:
        conditions.append("c.status = :status")
        params["status"] = status
    if from_:
        conditions.append("c.received_at >= :from_at")
        params["from_at"] = from_
    if to:
        conditions.append("c.received_at < :to_at")
        params["to_at"] = to

    where = " AND ".join(conditions)
    count = await db.execute(
        text(f"SELECT COUNT(*) FROM moderation_cases c WHERE {where}"), params
    )
    total = int(count.scalar_one())
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    result = await db.execute(
        text(f"""
        SELECT c.* FROM moderation_cases c
        WHERE {where}
        ORDER BY c.received_at DESC, c.id DESC
        LIMIT :limit OFFSET :offset
        """),
        params,
    )
    items = [await build_case(db, account_id, row) for row in result.mappings().all()]
    return CasePageResponse(items=items, page=page, page_size=page_size, total=total)


@router.get("/{case_id}", response_model=CaseResponse)
async def get_moderation_case(
    case_id: str,
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    row = await get_case(db, account_id, case_id)
    return await build_case(db, account_id, row)


@router.patch("/{case_id}/violations/{violation_id}", response_model=CaseResponse)
async def review_violation(
    case_id: str,
    violation_id: str,
    payload: ViolationReviewRequest,
    x_account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if payload.status not in {"CONFIRMED", "DISMISSED"}:
        raise HTTPException(status_code=422, detail="Invalid review status")
    case_row = await get_case(db, x_account_id, case_id)
    result = await db.execute(
        text(
            "SELECT * FROM violations WHERE id=CAST(:id AS uuid) AND case_id=CAST(:case_id AS uuid)"
        ),
        {"id": violation_id, "case_id": case_id},
    )
    violation = result.mappings().first()
    if violation is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    if violation["status"] != "PENDING_REVIEW":
        if violation["status"] == payload.status:
            return await build_case(db, x_account_id, case_row)
        raise HTTPException(
            status_code=409, detail="Violation decision cannot be changed"
        )

    await db.execute(
        text("""
        UPDATE violations
        SET status=:status, reviewed_by=:account_id, reviewed_at=:now, review_reason=:reason
        WHERE id=CAST(:id AS uuid)
        """),
        {
            "status": payload.status,
            "account_id": x_account_id,
            "now": datetime.now(UTC),
            "reason": payload.reason,
            "id": violation_id,
        },
    )
    unresolved = await db.execute(
        text(
            "SELECT EXISTS(SELECT 1 FROM violations WHERE case_id=CAST(:case_id AS uuid) AND status='PENDING_REVIEW')"
        ),
        {"case_id": case_id},
    )
    if not unresolved.scalar_one():
        confirmed = await db.execute(
            text(
                "SELECT EXISTS(SELECT 1 FROM violations WHERE case_id=CAST(:case_id AS uuid) AND status='CONFIRMED')"
            ),
            {"case_id": case_id},
        )
        await db.execute(
            text(
                "SELECT EXISTS(SELECT 1 FROM violations WHERE case_id=CAST(:case_id AS uuid) AND status='DISMISSED')"
            ),
            {"case_id": case_id},
        )
        case_status = "CONFIRMED" if confirmed.scalar_one() else "DISMISSED"
        await db.execute(
            text(
                "UPDATE moderation_cases SET status=:status, updated_at=:now WHERE id=CAST(:case_id AS uuid)"
            ),
            {"status": case_status, "now": datetime.now(UTC), "case_id": case_id},
        )
    await db.commit()
    row = await get_case(db, x_account_id, case_id)
    return await build_case(db, x_account_id, row)


@router.post("", response_model=CaseResponse, status_code=201)
async def create_dev_case(
    payload: DevCaseCreate,
    environment: str = Header(default="development", alias="X-Environment"),
    account_id=Depends(get_account_id),
    db: AsyncSession = Depends(get_db_session),
):
    if environment != "development" and environment != "test":
        raise HTTPException(status_code=403, detail="Development cases are disabled")

    session = await db.execute(
        text("""
        SELECT * FROM monitoring_sessions
        WHERE id=:session_id AND account_id=:account_id
          AND source='SIMULATED' AND mode='OBSERVATION'
        """),
        {"session_id": payload.session_id, "account_id": account_id},
    )
    session_row = session.mappings().first()
    if session_row is None:
        raise HTTPException(
            status_code=404, detail="Simulated monitoring session not found"
        )

    duplicate = await db.execute(
        text("""
        SELECT id FROM moderation_cases
        WHERE account_id=:account_id AND channel_id=:channel_id
          AND source='SIMULATED' AND message_id=:message_id
        """),
        {
            "account_id": account_id,
            "channel_id": session_row["channel_id"],
            "message_id": payload.message_id,
        },
    )
    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Message already exists")

    now = datetime.now(UTC)
    case_id = uuid4()
    await db.execute(
        text("""
        INSERT INTO moderation_cases
        (id,session_id,account_id,channel_id,source,message_id,twitch_user_id,
         username_snapshot,message_content,context_snapshot,mode_at_detection,
         mode_epoch,status,received_at,created_at,updated_at)
        VALUES
        (:id,:session_id,:account_id,:channel_id,'SIMULATED',:message_id,:twitch_user_id,
         :username,:message_content,'{}','OBSERVATION',:mode_epoch,'CONFIRMED',:now,:now,:now)
        """),
        {
            "id": case_id,
            "session_id": payload.session_id,
            "account_id": account_id,
            "channel_id": session_row["channel_id"],
            "message_id": payload.message_id,
            "twitch_user_id": payload.twitch_user_id,
            "username": payload.username,
            "message_content": payload.message_content,
            "mode_epoch": session_row["mode_epoch"],
            "now": now,
        },
    )

    rule_result = await db.execute(
        text(
            "SELECT id, timeout_seconds FROM rules WHERE id=ANY(:ids) AND enabled=true"
        ),
        {"ids": payload.violated_rule_ids},
    )
    rules = list(rule_result.mappings().all())
    if len(rules) != len(set(payload.violated_rule_ids)):
        await db.rollback()
        raise HTTPException(
            status_code=422, detail="One or more rules are invalid or disabled"
        )
    for rule in rules:
        await db.execute(
            text("""
            INSERT INTO violations
            (id,case_id,rule_id,status,timeout_seconds,detection_method,
             confidence_score,evidence,model_version,created_at)
            VALUES (:id,:case_id,:rule_id,'CONFIRMED',:timeout_seconds,
                    'DETERMINISTIC',1.0,'{}',NULL,:now)
            """),
            {
                "id": uuid4(),
                "case_id": case_id,
                "rule_id": rule["id"],
                "timeout_seconds": rule["timeout_seconds"],
                "now": now,
            },
        )

    duration = sum(rule["timeout_seconds"] for rule in rules)
    await db.execute(
        text("""
        INSERT INTO sanctions
        (id,case_id,type,execution_mode,duration_seconds,status,reason,
         previous_violations_count,created_at)
        VALUES (:id,:case_id,'TIMEOUT','OBSERVATION',:duration,'SIMULATED',
                'Synthetic development case',0,:now)
        """),
        {"id": uuid4(), "case_id": case_id, "duration": duration, "now": now},
    )
    await db.commit()
    row = await get_case(db, account_id, case_id)
    return await build_case(db, account_id, row)
