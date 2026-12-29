from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.domain import DomainRecord
from app.repositories.domain import DomainRepository
from app.repositories.workspace import utc_now
from app.schemas.domain import EventInput, EventOverride
from app.services.calendar_time import dates, parse_rule, utc_key, wall, zone
from app.services.domain import DomainService
from app.services.local_writes import mutate


def event_data(draft):
    start = wall(draft.start_local, draft.timezone, draft.start_fold)
    end_zone = draft.end_timezone or draft.timezone
    end = wall(draft.end_local, end_zone, draft.end_fold)
    if end.astimezone(UTC) <= start.astimezone(UTC):
        raise AppError("INVALID_TIME", "Event end must be after the start.", 422)
    if draft.all_day and (
        start.hour or start.minute or end.hour or end.minute or end_zone != draft.timezone
    ):
        raise AppError(
            "INVALID_TIME", "All-day events use midnight boundaries in the same zone.", 422
        )
    parse_rule(draft.recurrence)
    return EventInput(
        title=draft.title,
        description=draft.description,
        location=draft.location,
        start=start,
        end=end,
        timezone=draft.timezone,
        end_timezone=end_zone,
        all_day=draft.all_day,
        recurrence=draft.recurrence,
    )


def originals(event, until):
    start_zone = zone(event.timezone)
    end_zone = zone(event.end_timezone or event.timezone)
    base_start = event.start.astimezone(start_zone)
    base_end = event.end.astimezone(end_zone)
    offset = (base_end.date() - base_start.date()).days
    rule = parse_rule(event.recurrence)
    if not rule:
        if event.start.astimezone(UTC) <= until:
            yield event.start, event.end, 1
        return
    _, _, _, count, rule_until = rule
    stop = until.astimezone(start_zone).date()
    ordinal = 0
    for d in dates(base_start.date(), rule, stop):
        local_start = datetime.combine(d, base_start.time().replace(tzinfo=None))
        local_end = datetime.combine(
            d + timedelta(days=offset), base_end.time().replace(tzinfo=None)
        )
        try:
            start = wall(local_start, event.timezone, base_start.fold)
            end = wall(local_end, end_zone.key, base_end.fold)
        except AppError as exc:
            if exc.code == "NONEXISTENT_TIME":
                continue
            raise
        instant = start.astimezone(UTC)
        if instant < event.start.astimezone(UTC):
            continue
        if (
            instant > until
            or (rule_until and instant > rule_until)
            or (event.series_end_before and instant >= event.series_end_before.astimezone(UTC))
        ):
            break
        ordinal += 1
        if count is not None and ordinal > count:
            break
        if end.astimezone(UTC) > instant:
            yield start, end, ordinal


def carry_exceptions(old, updated, first_ordinal=1, after=None):
    """Re-anchor exception identity by series ordinal; never silently discard future edits."""
    wanted = {x.astimezone(UTC) for x in old.exceptions}
    wanted.update(x.original.astimezone(UTC) for x in old.overrides)
    if after is not None:
        wanted = {x for x in wanted if x > after}
    if not wanted:
        return updated
    if not updated.recurrence:
        raise AppError(
            "EXCEPTIONS_NOT_MAPPABLE",
            "Restore existing exceptions before removing the repeat rule.",
            422,
        )
    ordinals = {}
    for start, _, ordinal in originals(old, max(wanted)):
        instant = start.astimezone(UTC)
        if instant in wanted:
            ordinals[ordinal - first_ordinal + 1] = instant
    if len(ordinals) != len(wanted):
        raise AppError(
            "EXCEPTIONS_NOT_MAPPABLE",
            "Review existing exceptions before changing this series.",
            422,
        )
    destination = {}
    maximum = max(ordinals)
    try:
        until = updated.start.astimezone(UTC) + timedelta(days=365 * 149)
    except OverflowError:
        until = datetime.max.replace(tzinfo=UTC) - timedelta(days=2)
    for start, _, ordinal in originals(updated, until):
        if ordinal in ordinals:
            destination[ordinals[ordinal]] = start.astimezone(UTC)
        if ordinal >= maximum:
            break
    if len(destination) != len(wanted):
        raise AppError(
            "EXCEPTIONS_NOT_MAPPABLE",
            "The new repeat rule cannot retain all exceptions. Restore them first or extend the series.",
            422,
        )
    return updated.model_copy(
        update={
            "exceptions": [
                destination[x.astimezone(UTC)]
                for x in old.exceptions
                if x.astimezone(UTC) in destination
            ],
            "overrides": [
                x.model_copy(update={"original": destination[x.original.astimezone(UTC)]})
                for x in old.overrides
                if x.original.astimezone(UTC) in destination
            ],
        }
    )


def occurrence(detail, source, start, end, original, exception):
    return {
        "id": detail.id,
        "version": detail.version,
        "title": source.title,
        "description": source.description,
        "location": source.location,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "timezone": source.timezone,
        "end_timezone": source.end_timezone or source.timezone,
        "all_day": source.all_day,
        "recurrence": detail.data.recurrence,
        "original": utc_key(original),
        "exception": exception,
        "clash": False,
    }


def overlaps(start, end, lower, upper):
    return start.astimezone(UTC) < upper and end.astimezone(UTC) > lower


class CalendarService:
    def __init__(self, db):
        self.db = db
        self.domain = DomainService(DomainRepository(db))

    def require(self, record_id):
        record = self.domain.require(record_id)
        if record.kind != "events":
            raise AppError("NOT_FOUND", "Calendar event not found.", 404)
        return record

    def read(self, record_id):
        return self.domain.detail(self.require(record_id)).model_dump(mode="json")

    def add(self, data):
        now = utc_now()
        record = DomainRecord(
            kind="events",
            state="active",
            version=1,
            created_at=now,
            updated_at=now,
            **self.domain.fields(data),
        )
        self.domain.repository.add(record)
        return self.domain.snapshot(record, "created")

    def revise(self, record, data, action):
        for key, value in self.domain.fields(data).items():
            setattr(record, key, value)
        record.version += 1
        record.updated_at = utc_now()
        return self.domain.snapshot(record, action)

    def create(self, draft, key):
        def work():
            result = self.add(event_data(draft))
            return result.model_dump(mode="json"), result.id

        return mutate(self.db, key, "events", "create", draft.model_dump(mode="json"), work)

    def update(self, record_id, edit, key):
        def work():
            record = self.require(record_id)
            self.domain.check_version(record, edit.expected_version)
            if record.state != "active":
                raise AppError("RECORD_INACTIVE", "Restore the event before editing.", 409)
            old = self.domain.detail(record).data
            updated = event_data(edit.draft)
            if edit.scope == "all":
                # A prior split remains a boundary even if this older series is edited.
                updated = updated.model_copy(update={"series_end_before": old.series_end_before})
                if old.series_end_before and updated.start.astimezone(
                    UTC
                ) >= old.series_end_before.astimezone(UTC):
                    raise AppError(
                        "INVALID_TIME", "The series start must precede its split boundary.", 422
                    )
                # Preserve exception records, remapping their occurrence identity if schedule changes.
                if (old.start, old.end, old.timezone, old.end_timezone, old.recurrence) == (
                    updated.start,
                    updated.end,
                    updated.timezone,
                    updated.end_timezone,
                    updated.recurrence,
                ):
                    updated = updated.model_copy(
                        update={
                            "exceptions": old.exceptions,
                            "overrides": old.overrides,
                            "series_end_before": old.series_end_before,
                        }
                    )
                else:
                    updated = carry_exceptions(old, updated)
                result = self.revise(record, updated, "edited series")
            else:
                if not old.recurrence or edit.original is None or edit.original.utcoffset() is None:
                    raise AppError("INVALID_OCCURRENCE", "Choose a recurring occurrence.", 422)
                target = edit.original.astimezone(UTC)
                original = next(
                    (
                        (s, e, n)
                        for s, e, n in originals(old, target)
                        if s.astimezone(UTC) == target
                    ),
                    None,
                )
                if original is None:
                    raise AppError(
                        "INVALID_OCCURRENCE",
                        "This occurrence no longer belongs to the series.",
                        409,
                    )
                if edit.scope == "one":
                    override = EventOverride(
                        original=target,
                        **updated.model_dump(
                            exclude={
                                "kind",
                                "recurrence",
                                "exceptions",
                                "overrides",
                                "series_end_before",
                            }
                        ),
                    )
                    exceptions = [x for x in old.exceptions if x.astimezone(UTC) != target] + [
                        target
                    ]
                    overrides = [
                        x for x in old.overrides if x.original.astimezone(UTC) != target
                    ] + [override]
                    if len(exceptions) > 1000 or len(overrides) > 1000:
                        raise AppError(
                            "TOO_MANY_EXCEPTIONS", "This series has too many exceptions.", 422
                        )
                    result = self.revise(
                        record,
                        old.model_copy(update={"exceptions": exceptions, "overrides": overrides}),
                        "edited occurrence",
                    )
                else:
                    previous = [x for x in old.exceptions if x.astimezone(UTC) < target]
                    overrides = [x for x in old.overrides if x.original.astimezone(UTC) < target]
                    self.revise(
                        record,
                        old.model_copy(
                            update={
                                "series_end_before": target,
                                "exceptions": previous,
                                "overrides": overrides,
                            }
                        ),
                        "split series",
                    )
                    # If repeating with a fixed count, use only the remaining count.
                    old_rule = parse_rule(old.recurrence)
                    if old_rule and old_rule[3] and updated.recurrence == old.recurrence:
                        remaining = old_rule[3] - original[2] + 1
                        updated = updated.model_copy(
                            update={
                                "recurrence": ";".join(
                                    f"COUNT={remaining}"
                                    if part.upper().startswith("COUNT=")
                                    else part
                                    for part in updated.recurrence.split(";")
                                )
                            }
                        )
                    updated = updated.model_copy(
                        update={"series_end_before": old.series_end_before}
                    )
                    if old.series_end_before and updated.start.astimezone(
                        UTC
                    ) >= old.series_end_before.astimezone(UTC):
                        raise AppError(
                            "INVALID_TIME",
                            "The new series must start before the existing segment cutoff.",
                            422,
                        )
                    updated = carry_exceptions(
                        old, updated, first_ordinal=original[2], after=target
                    )
                    result = self.add(updated)
            return result.model_dump(mode="json"), result.id

        return mutate(
            self.db, key, "events", f"update:{record_id}", edit.model_dump(mode="json"), work
        )

    def occurrence_state(self, record_id, payload, key):
        def work():
            record = self.require(record_id)
            self.domain.check_version(record, payload.expected_version)
            event = self.domain.detail(record).data
            if (
                record.state != "active"
                or not event.recurrence
                or payload.original.utcoffset() is None
            ):
                raise AppError("INVALID_OCCURRENCE", "An active repeating event is required.", 422)
            original = payload.original.astimezone(UTC)
            if not any(
                start.astimezone(UTC) == original for start, _, _ in originals(event, original)
            ):
                raise AppError(
                    "INVALID_OCCURRENCE", "This occurrence no longer belongs to the series.", 409
                )
            exceptions = [x for x in event.exceptions if x.astimezone(UTC) != original]
            overrides = [x for x in event.overrides if x.original.astimezone(UTC) != original]
            if payload.action == "skip":
                exceptions.append(original)
            if len(exceptions) > 1000:
                raise AppError("TOO_MANY_EXCEPTIONS", "This series has too many exceptions.", 422)
            result = self.revise(
                record,
                event.model_copy(update={"exceptions": exceptions, "overrides": overrides}),
                payload.action + " occurrence",
            )
            return result.model_dump(mode="json"), result.id

        return mutate(
            self.db, key, "events", f"occurrence:{record_id}", payload.model_dump(mode="json"), work
        )

    def change_state(self, record_id, payload, key):
        def work():
            record = self.require(record_id)
            self.domain.check_version(record, payload.expected_version)
            if record.state != payload.state:
                record.state = payload.state
                record.version += 1
                record.updated_at = utc_now()
                result = self.domain.snapshot(record, payload.state)
            else:
                result = self.domain.detail(record)
            return result.model_dump(mode="json"), result.id

        return mutate(
            self.db, key, "events", f"state:{record_id}", payload.model_dump(mode="json"), work
        )

    def list(self, lower, upper):
        if lower.utcoffset() is None or upper.utcoffset() is None:
            raise AppError("INVALID_RANGE", "Use timestamps with timezone offsets.", 422)
        lower, upper = lower.astimezone(UTC), upper.astimezone(UTC)
        if upper <= lower or upper - lower > timedelta(days=65):
            raise AppError("INVALID_RANGE", "Choose a date range of at most 65 days.", 422)
        records = self.db.scalars(
            select(DomainRecord).where(
                DomainRecord.kind == "events", DomainRecord.state == "active"
            )
        ).all()
        items = []
        for record in records:
            detail = self.domain.detail(record)
            event = detail.data
            skip = {utc_key(x) for x in event.exceptions} | {
                utc_key(x.original) for x in event.overrides
            }
            for start, end, _ in originals(event, upper):
                if utc_key(start) not in skip and overlaps(start, end, lower, upper):
                    items.append(occurrence(detail, event, start, end, start, False))
            for override in event.overrides:
                if overlaps(override.start, override.end, lower, upper):
                    items.append(
                        occurrence(
                            detail, override, override.start, override.end, override.original, True
                        )
                    )
            if len(items) > 5000:
                raise AppError(
                    "RANGE_TOO_LARGE", "Too many occurrences. Choose a shorter date range.", 422
                )
        items.sort(key=lambda x: datetime.fromisoformat(x["start"]).astimezone(UTC))
        # Track prior overlapping occurrences (touching endpoints are not clashes).
        active = []
        for item in items:
            start = datetime.fromisoformat(item["start"]).astimezone(UTC)
            active = [(end, other) for end, other in active if end > start]
            if active:
                item["clash"] = True
                for _, other in active:
                    other["clash"] = True
            active.append((datetime.fromisoformat(item["end"]).astimezone(UTC), item))
        return {"items": items}
