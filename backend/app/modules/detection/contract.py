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

    def can_batch_with(self, other: "DetectionContext") -> bool:
        return (
            self.profile == other.profile == "real_ml"
            and self.session_id == other.session_id
            and self.account_id == other.account_id
            and self.channel_id == other.channel_id
            and self.source == other.source
            and self.mode_epoch == other.mode_epoch
            and self.mode == other.mode
        )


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
