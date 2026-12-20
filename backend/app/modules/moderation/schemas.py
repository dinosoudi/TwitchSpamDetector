from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ViolationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_id: int
    status: str
    timeout_seconds: int
    detection_method: str
    confidence_score: float | None
    evidence: dict[str, Any]
    model_version: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    review_reason: str | None
    created_at: datetime


class CaseResponse(BaseModel):
    id: UUID
    session_id: UUID
    channel_id: UUID
    source: str
    message_id: str
    twitch_user_id: str
    username_snapshot: str
    message_content: str
    context_snapshot: dict[str, Any]
    mode_at_detection: str
    mode_epoch: int
    status: str
    received_at: datetime
    created_at: datetime
    updated_at: datetime
    violations: list[ViolationResponse]
    confirmed_duration_seconds: int
    potential_duration_seconds: int
    sanction_id: UUID | None
    can_request_timeout: bool


class CasePageResponse(BaseModel):
    items: list[CaseResponse]
    page: int
    page_size: int
    total: int


class ViolationReviewRequest(BaseModel):
    status: str
    reason: str = Field(min_length=1, max_length=500)


class DevCaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    message_id: str = Field(min_length=1, max_length=128)
    twitch_user_id: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=100)
    message_content: str = Field(min_length=1, max_length=4000)
    violated_rule_ids: list[Annotated[int, Field(ge=1, le=4)]] = Field(
        min_length=1, max_length=4
    )
