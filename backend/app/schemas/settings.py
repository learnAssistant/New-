from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_timeout: int | None = Field(None, ge=1, le=120)
    log_level: LogLevel | None = None
    daily_briefing_time: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    max_parallel_jobs: int | None = Field(None, ge=1, le=16)


class SettingValue(BaseModel):
    key: str
    value: int | str
    active_value: int | str
    source: Literal["environment", "database", "default"]
    editable: bool
    requires_restart: bool
    restart_pending: bool


class SettingsResponse(BaseModel):
    settings: list[SettingValue]


class HealthResponse(BaseModel):
    name: str
    version: str
    status: Literal["running"] = "running"
    llm_key_configured: bool
    request_timeout: int
