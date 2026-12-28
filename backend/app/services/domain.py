"""Independent data services for future agents; no HTTP or model calls."""

from contextlib import contextmanager

from app.core.exceptions import AppError
from app.models.domain import DomainRecord, DomainVersion
from app.repositories.domain import DomainRepository
from app.repositories.workspace import utc_now
from app.schemas.domain import (
    ConversationInput,
    DomainDetail,
    DomainHistory,
    DomainInput,
    MessageInput,
    domain_input,
)


class DomainService:
    def __init__(self, repository: DomainRepository):
        self.repository = repository
        self.db = repository.db

    @contextmanager
    def write(self):
        # End prior read-only transactions before locking; this service owns its unit of work.
        if self.db.in_transaction():
            self.db.rollback()
        self.repository.begin_write()
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def detail(self, record):
        return DomainDetail(
            id=record.id,
            kind=record.kind,
            state=record.state,
            version=record.version,
            parent_id=record.parent_id,
            created_at=record.created_at,
            updated_at=record.updated_at,
            data=domain_input.validate_json(record.payload),
        )

    def require(self, record_id):
        record = self.repository.get(record_id)
        if record is None:
            raise AppError("NOT_FOUND", "Record does not exist.", 404)
        return record

    def read(self, record_id):
        return self.detail(self.require(record_id))

    def list(self, kind, *, state="active", parent_id=None, offset=0, limit=50):
        if offset < 0 or not 1 <= limit <= 200:
            raise AppError("INVALID_PAGE", "Page size must be between 1 and 200.", 422)
        rows, total = self.repository.list(kind, state, parent_id, offset, limit)
        return [self.detail(row) for row in rows], total

    def fields(self, data: DomainInput):
        if isinstance(data, ConversationInput) and data.incognito:
            raise AppError("PRIVATE_CONVERSATION", "Private conversations are not persisted.", 422)
        parent_id = None
        if isinstance(data, MessageInput):
            parent = self.require(data.conversation_id)
            if parent.kind != "conversations" or parent.state != "active":
                raise AppError("INVALID_PARENT", "An active conversation is required.", 422)
            parent_id = parent.id
        payload = data.model_dump_json()
        if len(payload.encode("utf-8")) > 1_000_000:
            raise AppError("RECORD_TOO_LARGE", "Record exceeds storage limit.", 422)
        return {
            "title": getattr(data, "title", getattr(data, "role", "")),
            "content": getattr(
                data, "text", getattr(data, "fact", getattr(data, "description", ""))
            ),
            "parent_id": parent_id,
            "payload": payload,
        }

    def check_version(self, record, expected):
        if record.version != expected:
            raise AppError(
                "VERSION_CONFLICT",
                "Record changed elsewhere.",
                409,
                details={"current": self.detail(record).model_dump(mode="json")},
            )

    def snapshot(self, record, action):
        detail = self.detail(record)
        self.db.add(
            DomainVersion(
                record_id=record.id,
                version=record.version,
                snapshot=detail.model_dump_json(),
                created_at=record.updated_at,
                action=action,
            )
        )
        return detail

    def create(self, data: DomainInput):
        with self.write():
            now = utc_now()
            record = DomainRecord(
                kind=data.kind,
                state="active",
                version=1,
                created_at=now,
                updated_at=now,
                **self.fields(data),
            )
            self.repository.add(record)
            result = self.snapshot(record, "created")
        return result

    def update(self, record_id, expected_version, data: DomainInput):
        with self.write():
            record = self.require(record_id)
            self.check_version(record, expected_version)
            if record.state != "active" or record.kind != data.kind:
                raise AppError("INVALID_UPDATE", "Record must be active and retain its kind.", 409)
            fields = self.fields(data)
            if fields["parent_id"] != record.parent_id:
                raise AppError("INVALID_PARENT", "Messages cannot move between conversations.", 422)
            for name, value in fields.items():
                setattr(record, name, value)
            record.version += 1
            record.updated_at = utc_now()
            result = self.snapshot(record, "edited")
        return result

    def change_state(self, record_id, expected_version, state):
        if state not in {"active", "archived", "trashed"}:
            raise AppError("INVALID_STATE", "Invalid record state.", 422)
        with self.write():
            record = self.require(record_id)
            self.check_version(record, expected_version)
            if (
                record.parent_id is not None
                and state == "active"
                and self.require(record.parent_id).state != "active"
            ):
                raise AppError("INVALID_PARENT", "Restore the conversation first.", 409)
            if state != record.state:
                record.state = state
                record.version += 1
                record.updated_at = utc_now()
                result = self.snapshot(record, state)
            else:
                result = self.detail(record)
        return result

    def versions(self, record_id):
        self.require(record_id)
        return [
            DomainHistory(
                version=v.version,
                action=v.action,
                record=DomainDetail.model_validate_json(v.snapshot),
            )
            for v in self.repository.versions(record_id)
        ]

    def restore(self, record_id, version, expected_version):
        with self.write():
            record = self.require(record_id)
            self.check_version(record, expected_version)
            if record.state != "active":
                raise AppError("RECORD_INACTIVE", "Restore the record first.", 409)
            old = self.repository.version(record_id, version)
            if old is None:
                raise AppError("NOT_FOUND", "Version does not exist.", 404)
            data = DomainDetail.model_validate_json(old.snapshot).data
            for name, value in self.fields(data).items():
                setattr(record, name, value)
            record.version += 1
            record.updated_at = utc_now()
            result = self.snapshot(record, f"restored v{version}")
        return result
