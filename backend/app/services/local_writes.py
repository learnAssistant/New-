"""Atomic retry receipts for local services that share a SQLAlchemy session."""

import hashlib
import json

from sqlalchemy import text

from app.core.exceptions import AppError
from app.models.local import LocalWriteReceipt


def mutate(db, key, scope, operation, payload, work):
    fingerprint = hashlib.sha256(
        json.dumps([scope, operation, payload], sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    if db.in_transaction():
        db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))
    try:
        receipt = db.get(LocalWriteReceipt, key)
        if receipt:
            if receipt.fingerprint != fingerprint:
                raise AppError(
                    "IDEMPOTENCY_MISMATCH",
                    "This request key already belongs to another operation.",
                    409,
                )
            if not receipt.response:
                raise AppError("RECORD_EXPIRED", "The record has expired.", 410)
            result = json.loads(receipt.response)
        else:
            result, record_id = work()
            db.add(
                LocalWriteReceipt(
                    key=key,
                    fingerprint=fingerprint,
                    scope=scope,
                    record_id=record_id,
                    response=json.dumps(result, ensure_ascii=False),
                )
            )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
