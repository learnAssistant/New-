from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, TomlConfigSettingsSource
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Lumi"
    app_version: str = "1.0.0"
    app_env: Literal["development", "production", "test"] = "development"
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    database_url: str = "sqlite:///./data/lumi.db"
    api_rate_limit: int = Field(600, ge=1, le=100000)
    api_max_body_bytes: int = Field(1048576, ge=1024, le=16777216)
    retention_days: int = Field(30, ge=1, le=3650)
    api_token: SecretStr
    llm_provider: Literal["openai", "gemini"] = "openai"
    llm_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    frontend_origin: str = "http://localhost:5173"
    request_timeout: int | None = Field(None, ge=1, le=120)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None
    daily_briefing_time: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    max_parallel_jobs: int | None = Field(None, ge=1, le=16)

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        toml_file=BASE_DIR / "config.toml",
        hide_input_in_errors=True,
    )

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            TomlConfigSettingsSource(settings_cls),
        )

    @field_validator("database_url")
    @classmethod
    def validate_database(cls, value: str) -> str:
        try:
            url = make_url(value)
            if url.get_backend_name() != "sqlite" or url.host or url.username or url.password:
                raise ValueError
        except (ArgumentError, ValueError):
            raise ValueError("Database URL must locate a local SQLite file.") from None
        return value

    @field_validator("frontend_origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        try:
            url = urlsplit(value)
            allowed = (
                url.scheme in {"http", "https"}
                and url.hostname in {"localhost", "127.0.0.1"}
                and not (url.username or url.password or url.path or url.query or url.fragment)
            )
            _ = url.port
        except ValueError:
            allowed = False
        if not allowed:
            raise ValueError("Frontend origin must be a local HTTP(S) origin with no path.")
        return value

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
