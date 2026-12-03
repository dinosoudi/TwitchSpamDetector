from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class UserSummary(BaseModel):
    twitch_user_id: str
    username_snapshot: str
    source: str
    last_seen_at: datetime


class UserSummaryPage(BaseModel):
    items: list[UserSummary]
    page: int
    page_size: int
    total: int


class HistoryResponse(BaseModel):
    channel_id: UUID
    twitch_user_id: str
    username_snapshot: str
    source: str
    confirmed_violations: int
    dismissed_violations: int
    pending_violations: int
    confirmed_cases: int
    dismissed_cases: int
    pending_cases: int
    simulated_timeouts: int
    real_timeouts_applied_total: int
    last_case_at: datetime | None


class HistoryViolation(BaseModel):
    case_id: UUID
    channel_id: UUID
    received_at: datetime
    violation: dict


class HistoryViolationPage(BaseModel):
    items: list[HistoryViolation]
    page: int
    page_size: int
    total: int
