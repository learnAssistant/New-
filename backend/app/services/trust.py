"""Explicit, narrow mutation capabilities. Content never becomes executable code."""

import time
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.assistant import AssistantRecord
from app.repositories.jobs import immediate
from app.repositories.workspace import WorkspaceRepository
from app.schemas.calendar import EventDraft
from app.schemas.workspace import RecordInput
from app.services.assistant_store import audit, read, write
from app.services.calendar import CalendarService, event_data
from app.services.workspace import WorkspaceService

DEFAULT_RULES = {
    "dry_run": False,
    "task_create": "approval",
    "event_create": "approval",
    "redact": True,
}


def rules(db):
    return {**DEFAULT_RULES, **read(db, "settings", "rules", {})}


def propose(db, title, body, *, dry_run=False, name=None, gate=False):
    name = name or uuid4().hex
    draft = RecordInput(title=title, body=body)
    with immediate(db):
        existing = read(db, "approval", name)
        if existing:
            return {"name": name, **existing}
        policy = rules(db)
        state = (
            "preview"
            if dry_run or policy["dry_run"]
            else ("denied" if policy["task_create"] == "deny" else "pending")
        )
        # All persistent assistant mutations require explicit human confirmation, even under allow.
        data = {
            "action": "gate" if gate else "task",
            "title": draft.title,
            "body": draft.body,
            "state": state,
            "expires_at": time.time() + 900,
            "record_id": None,
        }
        write(db, "approval", name, data)
        audit(db, "task_proposed", {"id": name, "state": state})
        return {"name": name, **data}


def propose_event(db, draft):
    event_data(draft)
    name = uuid4().hex
    with immediate(db):
        policy = rules(db)
        state = (
            "preview"
            if policy["dry_run"]
            else "denied"
            if policy["event_create"] == "deny"
            else "pending"
        )
        data = {
            "action": "event",
            "title": draft.title,
            "body": f"{draft.start_local} – {draft.end_local} ({draft.timezone})",
            "draft": draft.model_dump(mode="json"),
            "state": state,
            "expires_at": time.time() + 900,
            "record_id": None,
        }
        write(db, "approval", name, data)
        audit(db, "event_proposed", {"id": name, "state": state})
    return {"name": name, **data}


def decide(db, name, approve):
    with immediate(db):
        data = read(db, "approval", name)
        if data is None:
            raise AppError("NOT_FOUND", "Approval not found.", 404)
        if data["state"] not in ("pending", "approved"):
            raise AppError("INVALID_STATE", "This approval is not pending.", 409)
        if data["state"] == "approved" and not approve:
            raise AppError("INVALID_STATE", "This approval was already approved.", 409)
        if data["state"] == "pending":
            policy = rules(db)
            if data["expires_at"] < time.time():
                data["state"] = "expired"
            elif (
                not approve
                or policy["event_create" if data.get("action") == "event" else "task_create"]
                == "deny"
            ):
                data["state"] = "denied"
            elif policy["dry_run"]:
                data["state"] = "preview"
            else:
                data["state"] = "approved"
            write(db, "approval", name, data)
            audit(db, "approval_decision", {"id": name, "state": data["state"]})
    if (
        data["state"] == "approved"
        and data["record_id"] is None
        and data.get("action", "task") != "gate"
    ):
        key = str(uuid5(NAMESPACE_URL, "lumi-approval-" + name))
        if data.get("action") == "event":
            result = CalendarService(db).create(EventDraft.model_validate(data["draft"]), key)
            record_id = result["id"]
        else:
            result = WorkspaceService(WorkspaceRepository(db)).create(
                "tasks", RecordInput(title=data["title"], body=data["body"]), key
            )
            record_id = result.id
        with immediate(db):
            latest = read(db, "approval", name)
            latest["record_id"] = record_id
            write(db, "approval", name, latest)
            audit(
                db,
                "record_created",
                {"id": name, "record_id": record_id, "action": data.get("action", "task")},
            )
            data = latest
    return {"name": name, **data}


def approvals(db):
    rows = db.scalars(
        select(AssistantRecord)
        .where(AssistantRecord.category == "approval")
        .order_by(AssistantRecord.id.desc())
        .limit(200)
    )
    import json

    result = []
    for row in rows:
        data = json.loads(row.data)
        if data["state"] == "pending" and data["expires_at"] < time.time():
            data["state"] = "expired"
        result.append({"name": row.name, **data})
    return result
