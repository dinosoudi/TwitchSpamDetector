from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @property
    def development(self) -> bool:
        return self.environment in {"development", "test"}

    @property
    def secure_cookies(self) -> bool:
        return urlsplit(self.app_origin).scheme == "https" or not self.development


@lru_cache
def get_settings() -> Settings:
    return Settings()
