"""Calendar arithmetic; no recurrence or date-parsing library."""

import calendar
import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import AppError

WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise AppError("INVALID_TIMEZONE", "Choose a valid IANA timezone.", 422) from None


def wall(value, name, fold=0):
    """Resolve a local timestamp, round-trip rejecting spring-forward gaps."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise AppError("INVALID_TIME", "Enter a local date and time.", 422) from None
    if value.tzinfo is not None:
        raise AppError("INVALID_TIME", "Use a local time without an offset.", 422)
    tz = zone(name)
    candidates = [value.replace(tzinfo=tz, fold=f) for f in (0, 1)]
    valid = [
        v for v in candidates if v.astimezone(UTC).astimezone(tz).replace(tzinfo=None) == value
    ]
    if not valid:
        raise AppError(
            "NONEXISTENT_TIME",
            "This local time does not exist because clocks change. Choose another time.",
            422,
        )
    return valid[min(fold, len(valid) - 1)]


def utc_key(value):
    return value.astimezone(UTC).isoformat()


def parse_rule(rule):
    if not rule:
        return None
    try:
        parts = rule.upper().removeprefix("RRULE:").split(";")
        result = dict(part.split("=", 1) for part in parts)
        if len(result) != len(parts) or set(result) - {
            "FREQ",
            "INTERVAL",
            "BYDAY",
            "COUNT",
            "UNTIL",
        }:
            raise ValueError
        freq = result["FREQ"]
        if freq not in ("DAILY", "WEEKLY", "MONTHLY"):
            raise ValueError
        interval = int(result.get("INTERVAL", 1))
        count = int(result["COUNT"]) if "COUNT" in result else None
        if not 1 <= interval <= 365 or (count is not None and not 1 <= count <= 10000):
            raise ValueError
        days = result.get("BYDAY", "").split(",") if "BYDAY" in result else []
        if days and (freq != "WEEKLY" or any(d not in WEEKDAYS for d in days)):
            raise ValueError
        until = None
        if "UNTIL" in result:
            u = result["UNTIL"]
            if re.fullmatch(r"\d{8}T\d{6}Z", u):
                until = datetime.strptime(u, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            elif re.fullmatch(r"\d{8}", u):
                until = datetime.combine(datetime.strptime(u, "%Y%m%d").date(), time.max, UTC)
            else:
                until = datetime.fromisoformat(u)
                if until.tzinfo is None:
                    raise ValueError
        if count is not None and until is not None:
            raise ValueError
        return freq, interval, days, count, until
    except (ValueError, KeyError, OverflowError):
        raise AppError(
            "INVALID_RECURRENCE",
            "Use daily, weekly or monthly repeats with optional interval, weekly days, count or until.",
            422,
        ) from None


def dates(start, rule, stop):
    """Yield candidate dates in local wall time; skip impossible monthly dates."""
    if not rule:
        yield start
        return
    freq, interval, days, _, _ = rule
    if stop < start:
        return
    if (stop - start).days > 366 * 150:
        raise AppError("RANGE_TOO_LARGE", "The event series is too old to expand safely.", 422)
    if freq == "DAILY":
        d = start
        while d <= stop:
            yield d
            d += timedelta(days=interval)
    elif freq == "WEEKLY":
        weekdays = sorted({WEEKDAYS.index(x) for x in days}) if days else [start.weekday()]
        monday = start - timedelta(days=start.weekday())
        while monday <= stop:
            for i in weekdays:
                d = monday + timedelta(days=i)
                if start <= d <= stop:
                    yield d
            monday += timedelta(weeks=interval)
    else:
        serial = start.year * 12 + start.month - 1
        while True:
            year, month0 = divmod(serial, 12)
            month = month0 + 1
            if year > stop.year or date(year, month, 1) > stop:
                break
            if start.day <= calendar.monthrange(year, month)[1]:
                d = date(year, month, start.day)
                if d <= stop:
                    yield d
            serial += interval


def parse_phrase(phrase, timezone, reference):
    """Interpret ISO local dates and common English relative day + time phrases."""
    base = reference.astimezone(zone(timezone))
    value = phrase.strip().lower()
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return wall(parsed, timezone)
    except ValueError:
        pass
    match = re.fullmatch(
        r"(today|tomorrow|next\s+[a-z]+|[a-z]+)(?:\s+at)?\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
        value,
    )
    if not match:
        raise AppError(
            "INVALID_PHRASE",
            "Try 'tomorrow 5pm', 'next Friday 17:00', or an ISO local date/time.",
            422,
        )
    day, raw_hr, raw_min, meridiem = match.groups()
    hour, minute = int(raw_hr), int(raw_min or 0)
    if meridiem:
        if not 1 <= hour <= 12:
            raise AppError("INVALID_PHRASE", "Use 1–12 for am/pm.", 422)
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    if hour > 23 or minute > 59:
        raise AppError("INVALID_PHRASE", "Enter a valid time.", 422)
    chosen = base.date()
    if day == "tomorrow":
        chosen += timedelta(days=1)
    elif day != "today":
        plain = day.removeprefix("next ")
        if plain not in NAMES:
            raise AppError("INVALID_PHRASE", "Use a weekday, today or tomorrow.", 422)
        delta = (NAMES.index(plain) - chosen.weekday()) % 7
        if delta == 0 and (
            day.startswith("next ") or time(hour, minute) <= base.time().replace(tzinfo=None)
        ):
            delta = 7
        chosen += timedelta(days=delta)
    return wall(datetime.combine(chosen, time(hour, minute)), timezone)
