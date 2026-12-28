import hashlib
import json
from collections.abc import Callable

from app.core.exceptions import AppError
from app.models.workspace import MutationReceipt, RecordVersion, WorkspaceRecord
from app.repositories.workspace import WorkspaceRepository, utc_now
from app.schemas.workspace import (
    Kind,
    RecordDetail,
    RecordInput,
    RecordPage,
    RecordSummary,
    RecordUpdate,
    Sort,
    StateChange,
    VersionEntry,
    VersionRestore,
    View,
)


class WorkspaceService:
    def __init__(self, repository: WorkspaceRepository):
        self.repository = repository
        self.db = repository.db

    def find_page(
        self,
        kind: Kind,
        view: View,
        query: str,
        project: str,
        sort: Sort,
        page: int,
        size: int,
        today: str,
    ) -> RecordPage:
        if (kind == "notes" and view in ("open", "today", "done")) or (
            kind == "tasks" and view == "pinned"
        ):
            raise AppError(
                "INVALID_VIEW", "This filter is not available for this record type.", 422
            )
        rows, total = self.repository.find_page(kind, view, query, project, sort, page, size, today)
        return RecordPage(
            items=[RecordSummary.model_validate(row) for row in rows],
            total=total,
            page=page,
            page_size=size,
            counts=self.repository.counts(kind, today),
            projects=self.repository.projects(kind),
        )

    def require(self, kind: Kind, record_id: int) -> WorkspaceRecord:
        record = self.repository.get(kind, record_id)
        if not record:
            raise AppError("NOT_FOUND", "This record no longer exists.", 404)
        return record

    def read(self, kind: Kind, record_id: int) -> RecordDetail:
        return RecordDetail.model_validate(self.require(kind, record_id))

    def check_version(self, record: WorkspaceRecord, expected: int):
        if record.version != expected:
            raise AppError(
                "VERSION_CONFLICT",
                "This record changed elsewhere. Compare both versions before saving.",
                409,
                details={"current": RecordDetail.model_validate(record).model_dump(mode="json")},
            )

    def fields(self, kind: Kind, payload: RecordInput) -> dict:
        data = payload.model_dump(exclude={"expected_version"})
        if kind == "tasks":
            if len(payload.body) > 2000:
                raise AppError(
                    "VALIDATION_ERROR", "Task notes are limited to 2000 characters.", 422
                )
            data["pinned"] = False
        else:
            data.update(status="open", priority="medium", due_at=None)
        return data

    def snapshot(self, record: WorkspaceRecord, action: str) -> RecordDetail:
        self.db.flush()
        detail = RecordDetail.model_validate(record)
        self.db.add(
            RecordVersion(
                record_id=record.id,
                version=record.version,
                snapshot=detail.model_dump_json(),
                created_at=record.updated_at,
                action=action,
            )
        )
        return detail

    def mutate(
        self, key: str, operation: str, payload, work: Callable[[], RecordDetail]
    ) -> RecordDetail:
        serialized = json.dumps(
            {"operation": operation, "payload": payload.model_dump(mode="json")},
            sort_keys=True,
            ensure_ascii=False,
        )
        fingerprint = hashlib.sha256(serialized.encode()).hexdigest()
        if self.db.in_transaction():
            self.db.rollback()
        self.repository.begin_write()
        try:
            receipt = self.repository.receipt(key)
            if receipt:
                if receipt.fingerprint != fingerprint:
                    raise AppError(
                        "IDEMPOTENCY_MISMATCH",
                        "This save key belongs to another operation. Review and try again.",
                        409,
                    )
                self.db.commit()
                if not receipt.response:
                    raise AppError(
                        "RECORD_EXPIRED", "This record has expired under the retention policy.", 410
                    )
                return RecordDetail.model_validate_json(receipt.response)
            result = work()
            self.db.add(
                MutationReceipt(
                    key=key,
                    fingerprint=fingerprint,
                    response=result.model_dump_json(),
                    record_id=result.id,
                )
            )
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def create(self, kind: Kind, payload: RecordInput, key: str):
        def work():
            now = utc_now()
            record = WorkspaceRecord(
                id=self.repository.next_id(),
                kind=kind,
                **self.fields(kind, payload),
                state="active",
                version=1,
                created_at=now,
                updated_at=now,
            )
            self.db.add(record)
            return self.snapshot(record, "created")

        return self.mutate(key, f"create:{kind}", payload, work)

    def update(self, kind: Kind, record_id: int, payload: RecordUpdate, key: str):
        def work():
            record = self.require(kind, record_id)
            self.check_version(record, payload.expected_version)
            if record.state != "active":
                raise AppError("RECORD_INACTIVE", "Restore this record before editing it.", 409)
            data = self.fields(kind, payload)
            if all(getattr(record, field) == value for field, value in data.items()):
                return RecordDetail.model_validate(record)
            for field, value in data.items():
                setattr(record, field, value)
            record.version += 1
            record.updated_at = utc_now()
            return self.snapshot(record, "edited")

        return self.mutate(key, f"update:{kind}:{record_id}", payload, work)

    def change_state(self, kind: Kind, record_id: int, payload: StateChange, key: str):
        def work():
            record = self.require(kind, record_id)
            self.check_version(record, payload.expected_version)
            target = {"archive": "archived", "trash": "trashed", "restore": "active"}[
                payload.action
            ]
            if record.state == target:
                return RecordDetail.model_validate(record)
            record.state = target
            record.version += 1
            record.updated_at = utc_now()
            return self.snapshot(record, payload.action)

        return self.mutate(key, f"state:{kind}:{record_id}", payload, work)

    def versions(self, record_id: int, kind: Kind = "notes"):
        self.require(kind, record_id)
        return [
            VersionEntry(
                version=row.version,
                created_at=row.created_at,
                action=row.action,
                record=RecordDetail.model_validate_json(row.snapshot),
            )
            for row in self.repository.versions(record_id)
        ]

    def restore_version(
        self, record_id: int, version: int, payload: VersionRestore, key: str, kind: Kind = "notes"
    ):
        def work():
            record = self.require(kind, record_id)
            self.check_version(record, payload.expected_version)
            if record.state != "active":
                raise AppError(
                    "RECORD_INACTIVE", "Restore the record from archive or trash first.", 409
                )
            old = self.repository.version(record_id, version)
            if not old:
                raise AppError("NOT_FOUND", "This record version does not exist.", 404)
            snapshot = RecordDetail.model_validate_json(old.snapshot)
            for field in ("title", "body", "project", "pinned", "status", "priority", "due_at"):
                setattr(record, field, getattr(snapshot, field))
            record.version += 1
            record.updated_at = utc_now()
            return self.snapshot(record, f"restored v{version}")

        return self.mutate(key, f"restore-version:{record_id}:{version}", payload, work)
