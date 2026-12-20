from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

SanctionStatus = Literal[
    "SIMULATED",
    "PENDING",
    "APPLIED",
    "FAILED",
    "UNKNOWN",
    "EXPIRED",
    "REVOKED",
    "CANCELLED",
]


class SanctionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: UUID


class SanctionResponse(BaseModel):
    id: UUID
    case_id: UUID
    channel_id: UUID
    source: str
    twitch_user_id: str
    username_snapshot: str
    type: str
    execution_mode: str
    duration_seconds: int
    status: str
    reason: str
    previous_violations_count: int
    created_at: datetime
    dispatched_at: datetime | None
    executed_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    error_code: str | None
    can_revoke: bool


class SanctionPage(BaseModel):
    items: list[SanctionResponse]
    page: int
    page_size: int
    total: int
