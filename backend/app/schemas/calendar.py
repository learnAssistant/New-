from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EventDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field("", max_length=50000)
    location: str = Field("", max_length=500)
    start_local: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    end_local: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    timezone: str = Field(min_length=1, max_length=80)
    end_timezone: str | None = Field(None, max_length=80)
    start_fold: Literal[0, 1] = 0
    end_fold: Literal[0, 1] = 0
    all_day: bool = False
    recurrence: str | None = Field(None, max_length=1000)


class EventEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: EventDraft
    expected_version: int = Field(ge=1)
    scope: Literal["one", "following", "all"] = "all"
    original: datetime | None = None


class EventState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    state: Literal["active", "archived", "trashed"]


class PhraseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phrase: str = Field(min_length=1, max_length=120)
    timezone: str = Field(min_length=1, max_length=80)
    reference: datetime | None = None


class OccurrenceState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    original: datetime
    action: Literal["skip", "restore"]


class CalendarOccurrence(BaseModel):
    id: int
    version: int
    title: str
    description: str
    location: str
    start: str
    end: str
    timezone: str
    end_timezone: str
    all_day: bool
    recurrence: str | None
    original: str
    exception: bool
    clash: bool


class CalendarPage(BaseModel):
    items: list[CalendarOccurrence]


class PhraseResult(BaseModel):
    local: str
    instant: str
    timezone: str
    recurrence: str | None
