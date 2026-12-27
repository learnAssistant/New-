from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Kind = Literal["tasks", "notes"]
State = Literal["active", "archived", "trashed"]
Status = Literal["open", "done"]
Priority = Literal["low", "medium", "high"]
View = Literal["all", "open", "today", "done", "pinned", "archived", "trashed"]
Sort = Literal["updated_desc", "created_desc", "title_asc", "due_asc", "priority_desc"]


class RecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(default="", max_length=50000)
    project: str = Field(default="", max_length=80)
    status: Status = "open"
    priority: Priority = "medium"
    due_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    pinned: bool = False

    @field_validator("title", "project")
    @classmethod
    def trim(cls, value: str) -> str:
        return value.strip()

    @field_validator("title")
    @classmethod
    def verify_title(cls, value: str) -> str:
        if not value:
            raise ValueError("Title is required.")
        return value

    @field_validator("due_at")
    @classmethod
    def verify_due(cls, value: str | None) -> str | None:
        if value:
            datetime.fromisoformat(value)
        return value


class RecordUpdate(RecordInput):
    expected_version: int = Field(ge=1)


class StateChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)
    action: Literal["archive", "trash", "restore"]


class VersionRestore(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)


class RecordSummary(RecordInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: Kind
    state: State
    version: int
    created_at: str
    updated_at: str


class RecordDetail(RecordSummary):
    """Full record body; list endpoint instead returns limited excerpts."""


class Counts(BaseModel):
    all: int = 0
    open: int = 0
    today: int = 0
    done: int = 0
    pinned: int = 0
    archived: int = 0
    trashed: int = 0


class RecordPage(BaseModel):
    items: list[RecordSummary]
    total: int
    page: int
    page_size: int
    counts: Counts
    projects: list[str]


class VersionEntry(BaseModel):
    version: int
    created_at: str
    action: str
    record: RecordDetail
