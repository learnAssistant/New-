"""SQLite queue primitives; mutations must share a transaction."""

import json
import time
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import func, select, text

from app.core.exceptions import AppError
from app.models.jobs import Job, QueueControl, Upload

PRIORITY = {"low": 0, "normal": 1, "high": 2}
ACTIVE = ("queued", "running", "retry_wait")
TERMINAL = ("succeeded", "cancelled", "dead")
MAX_PENDING = 1000


@contextmanager
def immediate(db):
    if db.in_transaction():
        db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))
    try:
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def require(db, model, record_id):
    row = db.get(model, record_id)
    if row is None:
        raise AppError("NOT_FOUND", "Record not found.", 404)
    return row


def available_slots(db):
    pending = db.scalar(select(func.count()).select_from(Job).where(Job.state.in_(ACTIVE)))
    return max(0, MAX_PENDING - pending)


def new_job(
    db, kind, title, *, priority="normal", max_attempts=5, payload=None, now=None, **related
):
    now = time.time() if now is None else now
    if not available_slots(db):
        raise AppError("QUEUE_FULL", "The queue is full. Cancel or finish some work first.", 409)
    row = Job(
        kind=kind,
        title=title,
        priority=PRIORITY[priority],
        max_attempts=max_attempts,
        state="queued",
        progress=0,
        attempts=0,
        available_at=now,
        created_at=now,
        updated_at=now,
        payload=json.dumps(payload or {}, ensure_ascii=False),
        output="",
        error=None,
        claim_token=None,
        **related,
    )
    db.add(row)
    db.flush()
    return row


def job_view(job):
    payload = json.loads(job.payload)
    return {
        "assistant": payload.get("resolved_assistant", payload.get("assistant", "local")),
        "route_reason": payload.get("route_reason"),
        "id": job.id,
        "kind": job.kind,
        "title": job.title,
        "priority": next(key for key, value in PRIORITY.items() if value == job.priority),
        "state": job.state,
        "progress": job.progress,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "available_at": job.available_at,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "output": job.output,
        "error": job.error,
        "retryable": not json.loads(job.payload).get("permanent_failure", False)
        and (job.upload_id is None or job.state != "cancelled"),
        "conversation_id": job.conversation_id,
        "user_message_id": job.user_message_id,
        "assistant_message_id": job.assistant_message_id,
        "schedule_id": job.schedule_id,
        "upload_id": job.upload_id,
    }


def claim(db, max_parallel, now=None):
    now = time.time() if now is None else now
    with immediate(db):
        if db.get(QueueControl, 1).paused:
            return None
        running = db.scalar(select(func.count()).select_from(Job).where(Job.state == "running"))
        if running >= max_parallel:
            return None
        validating = db.scalar(
            select(Job.id).where(Job.state == "running", Job.kind == "validate_upload").limit(1)
        )
        ready = select(Job).where(Job.state.in_(("queued", "retry_wait")), Job.available_at <= now)
        # Only one document validator at a time, bounding temporary disk use and IO.
        if validating is not None:
            ready = ready.where(Job.kind != "validate_upload")
        job = db.scalar(ready.order_by(Job.priority.desc(), Job.available_at, Job.id).limit(1))
        if job is None:
            return None
        job.state, job.attempts, job.error = "running", job.attempts + 1, None
        job.updated_at, job.claim_token = now, str(uuid4())
        return job.id, job.claim_token


def fail(job, message, now=None, *, permanent=False):
    now = time.time() if now is None else now
    job.error, job.updated_at, job.claim_token = message, now, None
    if permanent:
        payload = json.loads(job.payload)
        payload["permanent_failure"] = True
        job.payload = json.dumps(payload, ensure_ascii=False)
    if permanent or job.attempts >= job.max_attempts:
        job.state = "dead"
    else:
        job.state = "retry_wait"
        job.available_at = now + min(300, 10 * 2 ** (job.attempts - 1))


def recover(db, now=None):
    """One local process owns the queue. Requeue claims left by a crash."""
    with immediate(db):
        for job in db.scalars(select(Job).where(Job.state == "running")):
            fail(job, "Backend restarted during this attempt.", now)
            if job.state == "dead" and job.upload_id is not None:
                upload = db.get(Upload, job.upload_id)
                if upload and upload.state == "validating":
                    upload.state, upload.reason = "validation_failed", job.error
