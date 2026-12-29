from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.domain import Input

Priority = Literal["low", "normal", "high"]


class JobInput(Input):
    title: str = Field("Workspace briefing", min_length=1, max_length=160)
    priority: Priority = "normal"
    max_attempts: int = Field(5, ge=1, le=5)


class JobAction(Input):
    action: Literal["cancel", "retry", "continue"]


class QueuePause(Input):
    paused: bool


class ChatInput(Input):
    text: str = Field(min_length=1, max_length=50000)
    conversation_id: int | None = Field(None, ge=1)
    assistant: str = Field("local", max_length=80)
    model: str = Field("", max_length=100)


class ScheduleInput(Input):
    title: str = Field(min_length=1, max_length=160)
    kind: Literal["reminder", "briefing"] = "reminder"
    first_run: datetime
    timezone: str = Field(min_length=1, max_length=80)
    repeat: Literal["once", "daily", "weekly", "monthly"] = "once"
    missed: Literal["late", "merge", "drop"] = "late"


class ScheduleAction(Input):
    active: bool


class UploadInput(Input):
    name: str = Field(min_length=1, max_length=160)
    size: int = Field(ge=1, le=250 * 1024 * 1024)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ChunkInput(Input):
    offset: int = Field(ge=0)
    data: str = Field(min_length=4, max_length=700000)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class UploadAction(Input):
    action: Literal["pause", "resume", "finish", "cancel"]


class IdResult(BaseModel):
    id: int


class PauseResult(BaseModel):
    paused: bool


class JobView(BaseModel):
    assistant: str = "local"
    route_reason: str | None = None
    id: int
    kind: Literal["briefing", "reminder", "chat", "validate_upload", "index", "assistant_run"]
    title: str
    priority: Priority
    state: Literal["queued", "running", "retry_wait", "succeeded", "cancelled", "dead"]
    progress: int = Field(ge=0, le=100)
    attempts: int
    max_attempts: int
    available_at: float
    created_at: float
    updated_at: float
    output: str
    error: str | None
    retryable: bool
    conversation_id: int | None
    user_message_id: int | None
    assistant_message_id: int | None
    schedule_id: int | None
    upload_id: int | None


class JobList(BaseModel):
    items: list[JobView]
    total: int
    counts: dict[str, int]
    finished_today: int
    paused: bool
    max_parallel: int


class ConversationSummary(BaseModel):
    id: int
    title: str
    updated_at: str


class Conversations(BaseModel):
    items: list[ConversationSummary]
    total: int


class ChatMessage(BaseModel):
    id: int
    role: Literal["user", "assistant", "system", "tool"]
    text: str
    created_at: str


class ConversationView(BaseModel):
    id: int
    title: str
    messages: list[ChatMessage]
    jobs: list[JobView]
    older_messages: bool


class SendResult(IdResult):
    conversation_id: int


class ScheduleView(BaseModel):
    id: int
    title: str
    kind: Literal["reminder", "briefing"]
    timezone: str
    first_run: float
    next_run: float | None
    repeat: Literal["once", "daily", "weekly", "monthly"]
    missed: Literal["late", "merge", "drop"]
    active: bool
    last_run: float | None
    last_note: str


class Schedules(BaseModel):
    items: list[ScheduleView]


class UploadView(BaseModel):
    id: int
    name: str
    size: int
    sha256: str
    received: int
    state: Literal[
        "uploading", "paused", "validating", "validation_failed", "ready", "rejected", "cancelled"
    ]
    reason: str | None
    created_at: float
    updated_at: float


class UploadList(BaseModel):
    items: list[UploadView]
    total: int
    chunk_bytes: int


class ChunkResult(IdResult):
    received: int
