from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.api.routes.workspace import Key
from app.core.exceptions import AppError
from app.schemas.calendar import (
    CalendarPage,
    EventDraft,
    EventEdit,
    EventState,
    OccurrenceState,
    PhraseInput,
    PhraseResult,
)
from app.schemas.domain import DomainDetail
from app.services.calendar import CalendarService
from app.services.calendar_time import NAMES, WEEKDAYS, parse_phrase

router = APIRouter(dependencies=[Depends(require_token)], tags=["Calendar"])


def service(db: Annotated[Session, Depends(get_db)]):
    return CalendarService(db)


Svc = Annotated[CalendarService, Depends(service)]


@router.get("/calendar/events", response_model=CalendarPage)
def calendar_events(start: datetime, end: datetime, svc: Svc):
    return svc.list(start, end)


@router.post("/calendar/events", status_code=201, response_model=DomainDetail)
def create_event(payload: EventDraft, key: Key, svc: Svc):
    return svc.create(payload, key)


@router.get("/calendar/events/{record_id}", response_model=DomainDetail)
def read_event(record_id: int, svc: Svc):
    return svc.read(record_id)


@router.patch("/calendar/events/{record_id}", response_model=DomainDetail)
def update_event(record_id: int, payload: EventEdit, key: Key, svc: Svc):
    return svc.update(record_id, payload, key)


@router.post("/calendar/events/{record_id}/state", response_model=DomainDetail)
def change_state(record_id: int, payload: EventState, key: Key, svc: Svc):
    return svc.change_state(record_id, payload, key)


@router.post("/calendar/events/{record_id}/occurrence", response_model=DomainDetail)
def occurrence_state(record_id: int, payload: OccurrenceState, key: Key, svc: Svc):
    return svc.occurrence_state(record_id, payload, key)


@router.post("/calendar/parse-date", response_model=PhraseResult)
def parse_date(payload: PhraseInput):
    reference = payload.reference or datetime.now(UTC)
    if reference.utcoffset() is None:
        raise AppError("INVALID_TIME", "Reference time must have an offset.", 422)
    phrase = payload.phrase.strip().lower()
    recurrence = None
    if phrase.startswith("every "):
        phrase = phrase.removeprefix("every ")
        day = phrase.split()[0] if phrase else ""
        if day not in NAMES:
            raise AppError("INVALID_PHRASE", "Try every Monday 9am.", 422)
        recurrence = "FREQ=WEEKLY;BYDAY=" + WEEKDAYS[NAMES.index(day)]
    value = parse_phrase(phrase, payload.timezone, reference)
    return {
        "local": value.strftime("%Y-%m-%dT%H:%M"),
        "instant": value.isoformat(),
        "timezone": payload.timezone,
        "recurrence": recurrence,
    }
