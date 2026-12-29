"""Timezone-aware local scheduler; advancing and enqueuing share one SQLite write."""

import calendar
import time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.jobs import Schedule
from app.repositories.jobs import available_slots, immediate, new_job, require
from app.services.local_writes import mutate


def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise AppError("INVALID_TIMEZONE", "Choose a valid IANA time zone.", 422) from None


def schedule_view(s):
    return {
        key: getattr(s, key)
        for key in (
            "id",
            "title",
            "kind",
            "timezone",
            "first_run",
            "next_run",
            "repeat",
            "missed",
            "active",
            "last_run",
            "last_note",
        )
    }


def following(s, instant):
    if s.repeat == "once":
        return None
    tz = zone(s.timezone)
    start = datetime.fromtimestamp(s.first_run, tz)
    current = datetime.fromtimestamp(instant, tz)
    if s.repeat in ("daily", "weekly"):
        date = current.date() + timedelta(days=1 if s.repeat == "daily" else 7)
    else:
        year, month = current.year + (current.month == 12), current.month % 12 + 1
        date = current.date().replace(
            year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1])
        )
    local = datetime.combine(date, start.timetz()).replace(fold=start.fold)
    # A clock-gap time rolls forward to its actual round-tripped local time.
    return local.astimezone(UTC).timestamp()


def schedule_tick(db, now=None):
    now = time.time() if now is None else now
    with immediate(db):
        slots = available_slots(db)
        if not slots:
            return
        due = list(
            db.scalars(
                select(Schedule)
                .where(Schedule.active.is_(True), Schedule.next_run <= now)
                .order_by(Schedule.next_run)
                .limit(20)
            )
        )
        for s in due:
            if not slots:
                break
            instant = s.next_run
            newest = None
            missed = 0
            emitted = 0
            # Bound time spent in one transaction; a later tick continues from next_run.
            for _ in range(3700):
                if instant is None or instant > now:
                    break
                tz = zone(s.timezone)
                local = datetime.fromtimestamp(instant, tz)
                noon = local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
                too_late = s.kind == "briefing" and now >= noon and local.hour < 12
                if too_late or (s.missed == "drop" and now - instant > 60):
                    missed += 1
                elif s.missed == "merge":
                    newest = instant
                else:
                    new_job(
                        db,
                        s.kind,
                        s.title,
                        schedule_id=s.id,
                        now=now,
                        payload={"scheduled_for": instant},
                    )
                    s.last_run = instant
                    emitted += 1
                    slots -= 1
                instant = following(s, instant)
                if emitted >= 30 or not slots:
                    break
            if newest is not None:
                new_job(
                    db,
                    s.kind,
                    s.title,
                    schedule_id=s.id,
                    now=now,
                    payload={"scheduled_for": newest},
                )
                s.last_run = newest
                emitted += 1
                slots -= 1
            s.next_run, s.active = instant, instant is not None
            s.last_note = f"Queued {emitted}; skipped {missed} missed occurrence(s)." + (
                " Missed occurrences merged." if newest is not None else ""
            )


class ScheduleService:
    def __init__(self, db):
        self.db = db

    def list(self):
        return {
            "items": [
                schedule_view(s)
                for s in self.db.scalars(select(Schedule).order_by(Schedule.id.desc()).limit(200))
            ]
        }

    def create(self, draft, key):
        def work():
            zone(draft.timezone)
            if draft.first_run.utcoffset() is None:
                raise AppError("INVALID_TIME", "Scheduled time needs a UTC offset.", 422)
            start = draft.first_run.timestamp()
            if abs(start - time.time()) > 5 * 366 * 86400:
                raise AppError("INVALID_TIME", "Choose a time within five years.", 422)
            if draft.kind == "briefing" and draft.repeat != "daily":
                raise AppError("INVALID_SCHEDULE", "Daily briefing must repeat daily.", 422)
            if self.db.query(Schedule).count() >= 200:
                raise AppError("SCHEDULE_LIMIT", "Schedule limit reached.", 409)
            row = Schedule(
                title=draft.title,
                kind=draft.kind,
                timezone=draft.timezone,
                first_run=start,
                next_run=start,
                repeat=draft.repeat,
                missed=draft.missed,
                active=True,
                last_run=None,
                last_note="Not yet queued.",
            )
            self.db.add(row)
            self.db.flush()
            return {"id": row.id}, row.id

        return mutate(self.db, key, "schedules", "create", draft.model_dump(mode="json"), work)

    def set_active(self, id, payload, key):
        def work():
            row = require(self.db, Schedule, id)
            if payload.active and row.next_run is None:
                raise AppError("INVALID_STATE", "This one-time schedule has finished.", 409)
            row.active = payload.active
            return {"id": row.id}, row.id

        return mutate(self.db, key, "schedules", f"{id}:active", payload.model_dump(), work)
