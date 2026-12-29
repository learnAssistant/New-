import hashlib
import json
import time

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.assistant import AssistantRecord, AuditEntry


def read(db, category, name, default=None):
    row = db.scalar(
        select(AssistantRecord).where(
            AssistantRecord.category == category, AssistantRecord.name == name
        )
    )
    return json.loads(row.data) if row else default


def write(db, category, name, data):
    row = db.scalar(
        select(AssistantRecord).where(
            AssistantRecord.category == category, AssistantRecord.name == name
        )
    )
    if row is None:
        row = AssistantRecord(
            category=category, name=name, version=1, updated_at=time.time(), data=""
        )
        db.add(row)
    else:
        row.version += 1
        row.updated_at = time.time()
    row.data = json.dumps(data, ensure_ascii=False, sort_keys=True)
    db.flush()
    return row


def records(db, category, limit=200):
    return [
        {
            "id": row.id,
            "name": row.name,
            "version": row.version,
            "updated_at": row.updated_at,
            "data": json.loads(row.data),
        }
        for row in db.scalars(
            select(AssistantRecord)
            .where(AssistantRecord.category == category)
            .order_by(AssistantRecord.updated_at.desc())
            .limit(limit)
        )
    ]


def audit_digest(previous, action, detail, created):
    return hashlib.sha256(
        json.dumps([previous, action, detail, created], separators=(",", ":")).encode()
    ).hexdigest()


def audit(db, action, detail):
    previous = (
        db.scalar(select(AuditEntry.digest).order_by(AuditEntry.id.desc()).limit(1)) or "0" * 64
    )
    created = time.time()
    text = json.dumps(detail, sort_keys=True, ensure_ascii=False)
    db.add(
        AuditEntry(
            action=action,
            detail=text,
            created_at=created,
            previous=previous,
            digest=audit_digest(previous, action, text, created),
        )
    )
    db.flush()


def verify_audit(db):
    previous = "0" * 64
    count = 0
    for row in db.scalars(select(AuditEntry).order_by(AuditEntry.id)):
        if row.previous != previous or row.digest != audit_digest(
            previous, row.action, row.detail, row.created_at
        ):
            return {"valid": False, "checked": count, "first_invalid": row.id}
        previous = row.digest
        count += 1
    return {"valid": True, "checked": count, "first_invalid": None}


def required(db, category, name):
    value = read(db, category, name)
    if value is None:
        raise AppError("NOT_FOUND", "Record not found.", 404)
    return value
