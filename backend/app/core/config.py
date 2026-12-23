from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.modules.detection.ml.models import Device, Variant


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Twitch Spam Detector API"
    app_version: str = "0.1.0"
    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENVIRONMENT", "ENVIRONMENT"),
    )
    debug: bool = Field(default=False, validation_alias="APP_DEBUG")

    database_url: str = (
        "postgresql+asyncpg://twitch:twitch@localhost:5432/twitch_spam_detector"
    )
    redis_url: str = "redis://localhost:6379/0"
    app_origin: str = "http://localhost:8000"
    twitch_client_id: str = ""
    twitch_client_secret: SecretStr = SecretStr("")
    twitch_redirect_uri: str = "http://localhost:8000/api/v1/auth/twitch/callback"
    twitch_token_key: SecretStr = SecretStr("")
    retention_hmac_key: SecretStr = SecretStr("")
    dev_key: SecretStr = SecretStr("")
    dev_networks: str = ""
    ml_device: Device = "auto"
    ml_batch_size: int = Field(default=4, ge=1, le=4)
    ml_timeout_seconds: float = Field(default=2.0, gt=0, le=120)
    ml_promotion_variant: Variant = "original"
    ml_toxicity_threshold: float = Field(default=0.50, ge=0, le=1)
    ml_promotion_threshold: float = Field(default=0.50, ge=0, le=1)
    ml_live_toxicity_threshold: float | None = Field(default=None, ge=0, le=1)
    ml_live_promotion_threshold: float | None = Field(default=None, ge=0, le=1)

    @field_validator(
        "ml_live_toxicity_threshold", "ml_live_promotion_threshold", mode="before"
    )
    @classmethod
    def empty_threshold(cls, value):
        return None if value == "" else value

    def ml_threshold(self, rule_id: int, *, live: bool) -> float | None:
        if rule_id == 2:
            return (
                self.ml_live_toxicity_threshold if live else self.ml_toxicity_threshold
            )
        if rule_id == 3:
            return (
                self.ml_live_promotion_threshold
                if live
                else self.ml_promotion_threshold
            )
        raise ValueError("Unknown ML rule")

    @property
    def live_ml(self) -> bool:
        return (
            self.ml_live_toxicity_threshold is not None
            and self.ml_live_promotion_threshold is not None
        )

    @property
    def development(self) -> bool:
        return self.environment in {"development", "test"}

    @property
    def secure_cookies(self) -> bool:
        return urlsplit(self.app_origin).scheme == "https" or not self.development


@lru_cache
def get_settings() -> Settings:
    return Settings()
