from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

DomainKind = Literal["events", "conversations", "messages", "workflows", "memory"]
DomainState = Literal["active", "archived", "trashed"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EventOverride(Input):
    original: datetime
    title: str = Field(min_length=1, max_length=160)
    description: str = Field("", max_length=50000)
    start: datetime
    end: datetime
    timezone: str = Field(min_length=1, max_length=80)
    end_timezone: str | None = None
    all_day: bool = False
    location: str = Field("", max_length=500)


class EventInput(Input):
    kind: Literal["events"] = "events"
    title: str = Field(min_length=1, max_length=160)
    description: str = Field("", max_length=50000)
    start: datetime
    end: datetime
    timezone: str = Field(min_length=1, max_length=80)
    end_timezone: str | None = Field(None, max_length=80)
    all_day: bool = False
    recurrence: str | None = Field(None, max_length=1000)
    exceptions: list[datetime] = Field(default_factory=list, max_length=1000)
    overrides: list[EventOverride] = Field(default_factory=list, max_length=1000)
    series_end_before: datetime | None = None
    location: str = Field("", max_length=500)

    @model_validator(mode="after")
    def validate_time(self):
        if any(x.utcoffset() is None for x in [self.start, self.end, *self.exceptions]):
            raise ValueError("Calendar timestamps must include an offset.")
        if self.end.astimezone(UTC) <= self.start.astimezone(UTC):
            raise ValueError("End must be after start.")
        return self


class ConversationInput(Input):
    kind: Literal["conversations"] = "conversations"
    title: str = Field(min_length=1, max_length=160)
    scope: str = Field("", max_length=100)
    learning_paused: bool = False
    incognito: bool = False


class MessageInput(Input):
    kind: Literal["messages"] = "messages"
    conversation_id: int = Field(ge=1)
    role: Literal["user", "assistant", "system", "tool"]
    text: str = Field(min_length=1, max_length=200000)
    sent_at: datetime | None = None

    @model_validator(mode="after")
    def validate_time(self):
        if self.sent_at is not None and self.sent_at.utcoffset() is None:
            raise ValueError("Message time must include an offset.")
        return self


class WorkflowInput(Input):
    kind: Literal["workflows"] = "workflows"
    title: str = Field(min_length=1, max_length=160)
    description: str = Field("", max_length=50000)
    definition: dict
    enabled: bool = False


class MemoryInput(Input):
    kind: Literal["memory"] = "memory"
    title: str = Field(min_length=1, max_length=160)
    fact: str = Field(min_length=1, max_length=50000)
    source: str = Field(min_length=1, max_length=500)
    confidence: float = Field(ge=0, le=1)


DomainInput = Annotated[
    EventInput | ConversationInput | MessageInput | WorkflowInput | MemoryInput,
    Field(discriminator="kind"),
]
domain_input = TypeAdapter(DomainInput)


class DomainDetail(BaseModel):
    id: int
    kind: DomainKind
    state: DomainState
    version: int
    parent_id: int | None
    created_at: str
    updated_at: str
    data: DomainInput


class DomainHistory(BaseModel):
    version: int
    action: str
    record: DomainDetail
