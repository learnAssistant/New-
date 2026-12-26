from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Lumi"
    app_version: str = "1.0.0"
    app_env: Literal["development", "production", "test"] = "development"
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    database_url: str = "sqlite:///./data/lumi.db"
    api_token: SecretStr
    llm_api_key: SecretStr = SecretStr("")
    frontend_origin: str = "http://localhost:5173"
    request_timeout: int | None = Field(None, ge=1, le=120)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None
    daily_briefing_time: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    max_parallel_jobs: int | None = Field(None, ge=1, le=16)

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("api_token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()
        if len(token) < 32 or token != token.strip():
            raise ValueError("Generate a token with python -m app.bootstrap.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
