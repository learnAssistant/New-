import json
import time
from datetime import UTC, datetime

from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.models.domain import DomainRecord
from app.models.jobs import Job, QueueControl
from app.models.workspace import WorkspaceRecord
from app.repositories.domain import DomainRepository
from app.repositories.jobs import ACTIVE, available_slots, job_view, new_job, require
from app.repositories.workspace import utc_now
from app.schemas.domain import ConversationInput, MessageInput
from app.services.domain import DomainService
from app.services.local_writes import mutate


def domain_add(db, data):
    """Reuse M2 fields, FTS triggers and version snapshots in the caller's transaction."""
    svc = DomainService(DomainRepository(db))
    now = utc_now()
    row = DomainRecord(
        kind=data.kind,
        state="active",
        version=1,
        created_at=now,
        updated_at=now,
        **svc.fields(data),
    )
    svc.repository.add(row)
    svc.snapshot(row, "created")
    return row


def local_briefing(db, question=""):
    """Real local queries, no model, no invented answer or billing."""
    active = WorkspaceRecord.state == "active"
    open_tasks = (active, WorkspaceRecord.kind == "tasks", WorkspaceRecord.status == "open")
    total = db.scalar(select(func.count()).select_from(WorkspaceRecord).where(*open_tasks))
    notes = db.scalar(
        select(func.count())
        .select_from(WorkspaceRecord)
        .where(active, WorkspaceRecord.kind == "notes")
    )
    events = db.scalar(
        select(func.count())
        .select_from(DomainRecord)
        .where(DomainRecord.kind == "events", DomainRecord.state == "active")
    )
    tasks = list(
        db.scalars(
            select(WorkspaceRecord)
            .where(*open_tasks)
            .order_by(WorkspaceRecord.due_at.is_(None), WorkspaceRecord.due_at, WorkspaceRecord.id)
            .limit(5)
        )
    )
    lines = [
        "Local workspace briefing (no LLM).",
        "",
        f"Open tasks: {total}",
        f"Active notes: {notes}",
        f"Calendar event records: {events}",
    ]
    if tasks:
        lines += ["", "Next tasks:"] + [
            f"• {t.title}" + (f" — due {t.due_at}" if t.due_at else "") for t in tasks
        ]
    if question:
        lines += [
            "",
            "This offline briefing uses your local data. Choose a model assistant for language-model replies.",
        ]
    return "\n".join(lines)


class JobsService:
    def __init__(self, db):
        self.db = db

    def list(self, limit, offset, state):
        filters = []
        if state == "waiting":
            filters.append(Job.state.in_(("queued", "retry_wait")))
        elif state == "finished":
            filters.append(Job.state.in_(("succeeded", "cancelled")))
        elif state != "all":
            filters.append(Job.state == state)
        query = select(Job).where(*filters)
        rows = list(self.db.scalars(query.order_by(Job.id.desc()).offset(offset).limit(limit)))
        totals = dict(self.db.execute(select(Job.state, func.count()).group_by(Job.state)).all())
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        return {
            "items": [job_view(j) for j in rows],
            "total": self.db.scalar(select(func.count()).select_from(Job).where(*filters)),
            "counts": totals,
            "finished_today": self.db.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.state == "succeeded", Job.updated_at >= today)
            ),
            "paused": self.db.get(QueueControl, 1).paused,
        }

    def read(self, id):
        return job_view(require(self.db, Job, id))

    def enqueue(self, draft, key):
        def work():
            job = new_job(
                self.db,
                "briefing",
                draft.title,
                priority=draft.priority,
                max_attempts=draft.max_attempts,
            )
            return {"id": job.id}, job.id

        return mutate(self.db, key, "jobs", "enqueue", draft.model_dump(mode="json"), work)

    def pause(self, payload, key):
        def work():
            self.db.get(QueueControl, 1).paused = payload.paused
            return {"paused": payload.paused}, None

        return mutate(self.db, key, "jobs", "pause", payload.model_dump(), work)

    def action(self, id, payload, key):
        def work():
            job = require(self.db, Job, id)
            now = time.time()
            if payload.action == "cancel":
                if job.state not in ACTIVE and job.state != "cancelled":
                    raise AppError("INVALID_STATE", "Only active jobs can be cancelled.", 409)
                if job.upload_id is not None:
                    from app.services.uploads import discard

                    discard(self.db, job.upload_id)
                job.state, job.claim_token = "cancelled", None
            elif payload.action in ("retry", "continue"):
                if job.state not in ("dead", "cancelled", "retry_wait"):
                    raise AppError("INVALID_STATE", "This job cannot be retried now.", 409)
                if job.state not in ACTIVE and not available_slots(self.db):
                    raise AppError(
                        "QUEUE_FULL", "The queue is full. Cancel or finish some work first.", 409
                    )
                if not job_view(job)["retryable"]:
                    raise AppError("INVALID_STATE", "This job cannot be retried.", 409)
                if job.conversation_id is not None:
                    other = self.db.scalar(
                        select(Job.id)
                        .where(
                            Job.conversation_id == job.conversation_id,
                            Job.id != job.id,
                            Job.state.in_(ACTIVE),
                        )
                        .limit(1)
                    )
                    if other:
                        raise AppError("CHAT_BUSY", "Stop or finish the current reply first.", 409)
                if payload.action == "continue" and job.kind != "chat":
                    raise AppError("INVALID_STATE", "Continue is available for chat replies.", 409)
                if job.upload_id is not None:
                    from app.models.jobs import Upload

                    upload = require(self.db, Upload, job.upload_id)
                    if upload.state not in ("validating", "validation_failed"):
                        raise AppError("INVALID_STATE", "This upload cannot be retried.", 409)
                    upload.state, upload.reason, upload.updated_at = "validating", None, now
                job.state, job.attempts, job.available_at, job.error, job.claim_token = (
                    "queued",
                    0,
                    now,
                    None,
                    None,
                )
                if payload.action == "retry":
                    job.output, job.progress = "", 0
                    if job.kind == "chat":
                        payload_data = json.loads(job.payload)
                        payload_data.pop("target", None)
                        job.payload = json.dumps(payload_data)
            job.updated_at = now
            return {"id": job.id}, job.id

        return mutate(self.db, key, "jobs", f"{id}:{payload.action}", payload.model_dump(), work)


class ChatService:
    def __init__(self, db):
        self.db = db

    def conversations(self, offset, limit):
        query = select(DomainRecord).where(
            DomainRecord.kind == "conversations", DomainRecord.state == "active"
        )
        rows = self.db.scalars(
            query.order_by(DomainRecord.updated_at.desc(), DomainRecord.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return {
            "items": [
                {"id": row.id, "title": row.title, "updated_at": row.updated_at} for row in rows
            ],
            "total": self.db.scalar(
                select(func.count())
                .select_from(DomainRecord)
                .where(DomainRecord.kind == "conversations", DomainRecord.state == "active")
            ),
        }

    def conversation(self, id):
        row = require(self.db, DomainRecord, id)
        if row.kind != "conversations" or row.state != "active":
            raise AppError("NOT_FOUND", "Conversation not found.", 404)
        messages = list(
            self.db.scalars(
                select(DomainRecord)
                .where(DomainRecord.parent_id == id, DomainRecord.state == "active")
                .order_by(DomainRecord.id.desc())
                .limit(200)
            )
        )
        ids = [m.id for m in messages]
        jobs = list(
            self.db.scalars(
                select(Job)
                .where(Job.conversation_id == id, Job.user_message_id.in_(ids))
                .order_by(Job.id)
            )
        )
        return {
            "id": id,
            "title": row.title,
            "messages": [
                {
                    "id": m.id,
                    "role": json.loads(m.payload)["role"],
                    "text": m.content,
                    "created_at": m.created_at,
                }
                for m in reversed(messages)
            ],
            "jobs": [job_view(j) for j in jobs],
            "older_messages": self.db.scalar(
                select(func.count())
                .select_from(DomainRecord)
                .where(DomainRecord.parent_id == id, DomainRecord.state == "active")
            )
            > len(messages),
        }

    def send(self, draft, key):
        def work():
            if draft.conversation_id is None:
                title = " ".join(draft.text.split())[:80]
                conversation = domain_add(self.db, ConversationInput(title=title))
            else:
                conversation = require(self.db, DomainRecord, draft.conversation_id)
                if conversation.kind != "conversations" or conversation.state != "active":
                    raise AppError("NOT_FOUND", "Conversation not found.", 404)
                existing = self.db.scalar(
                    select(Job.id)
                    .where(Job.conversation_id == conversation.id, Job.state.in_(ACTIVE))
                    .limit(1)
                )
                if existing:
                    raise AppError("CHAT_BUSY", "Stop or finish the active reply first.", 409)
            user = domain_add(
                self.db, MessageInput(conversation_id=conversation.id, role="user", text=draft.text)
            )
            conversation.updated_at = utc_now()
            job = new_job(
                self.db,
                "chat",
                "Local chat reply" if draft.assistant == "local" else "Model assistant reply",
                conversation_id=conversation.id,
                user_message_id=user.id,
                priority="high",
                payload={"assistant": draft.assistant, "model": draft.model},
                max_attempts=5 if draft.assistant == "local" else 1,
            )
            return {"id": job.id, "conversation_id": conversation.id}, conversation.id

        return mutate(self.db, key, "chat", "send", draft.model_dump(mode="json"), work)
