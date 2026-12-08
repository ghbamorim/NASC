import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / os.getenv("NASC_ENV_FILE", ".env")
"""backend/.env for dev; integration tests set NASC_ENV_FILE=.env.test."""


class Settings(BaseSettings):
    pipeline_log_level: Literal["INFO", "DEBUG"] = "INFO"

    database_url: str
    database_pool_pre_ping: bool = False
    database_echo: bool = False
    database_pool_size: int = 5
    database_pool_max_overflow: int = 2
    database_echo_pool: None | bool | Literal["debug"] = False

    jwt_secret_key: SecretStr
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24 * 7

    auth_cookie_name: str = "access_token"
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] | None = "lax"

    telegram_bot_token: str
    channel_api_key: SecretStr
    telegram_bot_username: str
    channel_link_token_expire_minutes: int = 10
    telegram_voice_max_size_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    telegram_voice_max_duration_seconds: int = Field(default=300, gt=0)
    telegram_voice_download_timeout_seconds: int = Field(default=30, gt=0)
    channel_message_timeout_seconds: int = Field(default=420, gt=0)

    gemini_api_keys: Annotated[list[str], NoDecode] = Field(
        validation_alias="GEMINI_API_KEY", min_length=1
    )
    """One key, or a JSON array of keys tried in order."""
    gemini_cooldown_seconds: float = Field(default=60, gt=0)
    gemini_chat_models: list[str] = Field(min_length=1)
    gemini_chat_model_timeout_seconds: int = Field(default=60, gt=0)
    gemini_chat_timeout_seconds: int = Field(default=180, gt=0)

    gemini_transcription_models: list[str] = Field(min_length=1)
    gemini_transcription_model_timeout_seconds: int = Field(default=60, gt=0)
    gemini_transcription_timeout_seconds: int = Field(default=180, gt=0)

    # Audio synthesis
    gemini_tts_models: list[str] = Field(min_length=1)
    gemini_tts_voice: str

    gemini_tts_model_timeout_seconds: int = 30
    gemini_tts_timeout_seconds: int = 60

    # Audio conversion
    audio_conversion_timeout_seconds: int = 10
    audio_synthesis_max_duration_seconds: int = 300
    audio_synthesis_max_file_size_bytes: int = 5 * 1024 * 1024

    @field_validator("gemini_api_keys", mode="before")
    @classmethod
    def parse_api_keys(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            return json.loads(value) if value.startswith("[") else [value]
        return value

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore


settings = get_settings()
