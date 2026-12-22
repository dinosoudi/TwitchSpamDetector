from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import monotonic
from typing import Protocol

from app.modules.detection.ml.models import Profile


@dataclass(frozen=True)
class DetectionContext:
    account_id: str
    channel_id: str
    session_id: str
    source: str
    twitch_user_id: str
    username: str
    message_id: str
    message_content: str
    allowed_domains: tuple[str, ...] = ()
    allowed_urls: tuple[str, ...] = ()
    mode: str = "OBSERVATION"
    mode_epoch: int = 1
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    received_clock: float = field(default_factory=monotonic)
    is_moderator: bool = False
    profile: Profile = "deterministic"


@dataclass(frozen=True)
class DetectionResult:
    rule_id: int
    detected: bool
    evidence: dict
    detected_by: str
    confidence_score: float | None = None
    model_version: str | None = None


class Detector(Protocol):
    async def detect(self, context: DetectionContext) -> DetectionResult: ...
