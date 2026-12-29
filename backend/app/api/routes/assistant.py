"""Authenticated M5–M10 API; all state is local."""

import json
import time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.api.routes.workspace import Key
from app.core.exceptions import AppError
from app.models.assistant import AssistantRecord, AuditEntry, KnowledgeDocument, ModelAttempt
from app.models.domain import DomainRecord
from app.models.jobs import Job
from app.models.local import FolderGrant
from app.models.workspace import WorkspaceRecord
from app.repositories.domain import DomainRepository
from app.repositories.jobs import immediate, job_view, new_job, require
from app.schemas.assistant import (
    CustomAssistant,
    Decision,
    EraseConfirmation,
    GatewaySettings,
    IndexDraft,
    ModelDraft,
    QualityCase,
    Question,
    RouteCorrection,
    RuleDraft,
    RunDraft,
    TaskProposal,
    WorkflowDraft,
)
from app.schemas.calendar import EventDraft
from app.schemas.domain import MemoryInput
from app.services import assistant_store as store
from app.services.assistant_runs import expand_workflow, route
from app.services.domain import DomainService
from app.services.gateway import catalog, settings, total_picos, validate_default
from app.services.knowledge import retrieve
from app.services.local_writes import mutate
from app.services.trust import approvals, decide, propose, propose_event, rules

router = APIRouter(prefix="/assistant", dependencies=[Depends(require_token)], tags=["Assistant"])
Db = Annotated[Session, Depends(get_db)]


@router.get("/models")
def models(db: Db, request: Request):
    return {"items": catalog(db, request.app.state.config), "settings": settings(db)}


@router.post("/models")
def add_model(draft: ModelDraft, db: Db):
    with immediate(db):
        store.write(db, "model", draft.name, draft.model_dump())
        store.audit(db, "model_saved", {"name": draft.name})
    return {"saved": True}


@router.post("/models/settings")
def model_settings(draft: GatewaySettings, db: Db, request: Request):
    with immediate(db):
        validate_default(db, request.app.state.config, draft)
        store.write(db, "settings", "gateway", draft.model_dump(exclude={"confirm_expensive"}))
        store.audit(db, "gateway_configured", {"default": draft.default})
    return {"saved": True}


@router.get("/usage")
def usage(db: Db, job_id: int | None = None):
    query = select(ModelAttempt)
    if job_id is not None:
        query = query.where(ModelAttempt.job_id == job_id)
    rows = list(db.scalars(query.order_by(ModelAttempt.id.desc()).limit(200)))
    total = (
        total_picos(db)
        if job_id is None
        else db.scalar(
            select(func.coalesce(func.sum(ModelAttempt.cost_picos), 0)).where(
                ModelAttempt.job_id == job_id
            )
        )
    )
    last30 = db.scalar(
        select(func.coalesce(func.sum(ModelAttempt.cost_picos), 0)).where(
            ModelAttempt.created_at >= time.time() - 30 * 86400
        )
    )
    return {
        "total_picos": total,
        "last_30_days_picos": last30,
        "forecast_90_days_picos": last30 * 3,
        "items": [
            {
                "id": r.id,
                "job_id": r.job_id,
                "model": r.model,
                "status": r.status,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "cost_picos": r.cost_picos,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


@router.get("/usage/{job_id}")
def usage_job(job_id: int, db: Db):
    return usage(db, job_id)


@router.get("/knowledge")
def knowledge(db: Db):
    rows = db.execute(
        select(KnowledgeDocument.grant_id, func.count())
        .join(FolderGrant, FolderGrant.id == KnowledgeDocument.grant_id)
        .where(FolderGrant.active.is_(True))
        .group_by(KnowledgeDocument.grant_id)
    ).all()
    return {
        "folders": [
            {"id": g.id, "label": g.label, "indexed": dict(rows).get(g.id, 0)}
            for g in db.scalars(select(FolderGrant).where(FolderGrant.active.is_(True)))
        ]
    }


@router.post("/knowledge/index")
def index(draft: IndexDraft, db: Db, key: Key):
    def work():
        grant = require(db, FolderGrant, draft.grant_id)
        if not grant.active:
            raise AppError("PATH_FORBIDDEN", "Folder access revoked.", 403)
        job = new_job(db, "index", "Index allowed folder", payload=draft.model_dump())
        store.audit(db, "index_queued", {"job_id": job.id, "grant_id": grant.id})
        return {"id": job.id}, job.id

    return mutate(db, key, "assistant", "index", draft.model_dump(), work)


@router.post("/knowledge/ask")
def ask(draft: Question, db: Db, request: Request):
    return retrieve(db, request.app.state.config, draft.text, draft.grant_id)


@router.get("/runs")
def runs(db: Db):
    rows = db.scalars(
        select(Job).where(Job.kind == "assistant_run").order_by(Job.id.desc()).limit(100)
    )
    return {"items": [{**job_view(job), "run": json.loads(job.payload)} for job in rows]}


@router.post("/runs")
def start_run(draft: RunDraft, db: Db, key: Key):
    payload = draft.model_dump()

    def work():
        if draft.parent_id:
            parent = require(db, Job, draft.parent_id)
            if parent.kind != "assistant_run":
                raise AppError("INVALID_RUN", "Parent must be an assistant run.", 422)
        if draft.kind == "workflow":
            flow = store.required(db, "workflow", draft.text)
            payload["steps"] = expand_workflow(db, flow["steps"], (draft.text,))
        job = new_job(db, "assistant_run", draft.kind.title() + " assistant", payload=payload)
        store.audit(db, "run_queued", {"job_id": job.id, "kind": draft.kind})
        return {"id": job.id}, job.id

    return mutate(db, key, "assistant", "run", draft.model_dump(), work)


@router.get("/memory")
def memory(db: Db):
    rows, total = DomainService(DomainRepository(db)).list("memory", limit=200)
    return {"items": [r.model_dump(mode="json") for r in rows], "total": total}


@router.post("/memory")
def add_memory(draft: MemoryInput, db: Db):
    existing = db.scalar(
        select(DomainRecord).where(
            DomainRecord.kind == "memory",
            DomainRecord.state == "active",
            DomainRecord.title == draft.title,
        )
    )
    svc = DomainService(DomainRepository(db))
    if existing:
        return svc.update(existing.id, existing.version, draft)
    return svc.create(draft)


@router.post("/memory/{id}/delete")
def delete_memory(id: int, db: Db):
    with immediate(db):
        row = require(db, DomainRecord, id)
        if row.kind != "memory":
            raise AppError("NOT_FOUND", "Memory not found.", 404)
        db.delete(row)
        store.audit(db, "memory_removed", {"id": id})
    return {"deleted": True}


@router.get("/rules")
def get_rules(db: Db):
    return rules(db)


@router.post("/rules")
def save_rules(draft: RuleDraft, db: Db):
    with immediate(db):
        store.write(db, "settings", "rules", draft.model_dump())
        store.audit(db, "rules_changed", draft.model_dump())
    return {"saved": True}


@router.get("/approvals")
def get_approvals(db: Db):
    return {"items": approvals(db)}


@router.post("/approvals")
def new_proposal(draft: TaskProposal, db: Db):
    return propose(db, draft.title, draft.body)


@router.post("/approvals/event")
def new_event_proposal(draft: EventDraft, db: Db):
    return propose_event(db, draft)


@router.post("/approvals/{name}")
def decide_proposal(name: str, draft: Decision, db: Db):
    return decide(db, name, draft.approve)


@router.get("/audit")
def audit_log(db: Db):
    return {
        "items": [
            {
                "id": r.id,
                "action": r.action,
                "detail": json.loads(r.detail),
                "created_at": r.created_at,
                "digest": r.digest,
            }
            for r in db.scalars(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(200))
        ],
        **store.verify_audit(db),
    }


@router.get("/assistants")
def assistants(db: Db):
    return {"items": store.records(db, "custom_assistant")}


@router.post("/assistants")
def add_assistant(draft: CustomAssistant, db: Db):
    if draft.name in ("local", "auto", "general", "personal", "calendar", "task"):
        raise AppError("RESERVED_NAME", "Choose another name.", 422)
    with immediate(db):
        store.write(db, "custom_assistant", draft.name, draft.model_dump())
    return {"saved": True}


@router.post("/route")
def route_text(draft: Question, db: Db):
    name, reason = route(db, draft.text)
    return {"assistant": name, "reason": reason}


@router.post("/route/correction")
def correct_route(draft: RouteCorrection, db: Db):
    with immediate(db):
        store.write(db, "routing", draft.text.strip().casefold()[:200], draft.assistant)
    return {"saved": True}


@router.get("/workflows")
def workflows(db: Db):
    return {"items": store.records(db, "workflow")}


@router.post("/workflows")
def save_workflow(draft: WorkflowDraft, db: Db):
    with immediate(db):
        current = db.scalar(
            select(AssistantRecord).where(
                AssistantRecord.category == "workflow", AssistantRecord.name == draft.title
            )
        )
        if (current.version if current else 0) != draft.expected_version:
            raise AppError("VERSION_CONFLICT", "Reload the latest workflow before editing.", 409)
        payload = draft.model_dump(exclude={"expected_version"})
        expand_workflow(db, payload["steps"], (draft.title,))
        row = store.write(db, "workflow", draft.title, payload)
        store.write(db, "workflow_version", f"{draft.title}:{row.version}", payload)
        store.audit(db, "workflow_saved", {"name": draft.title, "version": row.version})
    return {"version": row.version}


@router.get("/quality")
def quality(db: Db):
    return {
        "cases": store.records(db, "quality_case"),
        "results": store.records(db, "quality_result"),
    }


@router.post("/quality/cases")
def add_case(draft: QualityCase, db: Db):
    with immediate(db):
        store.write(db, "quality_case", uuid4().hex, draft.model_dump())
    return {"saved": True}


@router.post("/quality/evaluate")
def evaluate(db: Db, request: Request):
    cases = store.records(db, "quality_case")
    results = []
    for case in cases:
        data = case["data"]
        answer = retrieve(db, request.app.state.config, data["question"])
        passed = any(
            data["expected"].casefold() in source["passage"].casefold()
            for source in answer["sources"]
        )
        results.append({"question": data["question"], "passed": passed})
    result = {
        "score": sum(r["passed"] for r in results) / len(results) if results else None,
        "count": len(results),
        "results": results,
    }
    with immediate(db):
        store.write(db, "quality_result", uuid4().hex, result)
    return result


@router.get("/privacy/export")
def export(db: Db):
    # Explicit export; never return keys or filesystem content outside stored user records.
    return {
        "workspace": [
            {"id": r.id, "kind": r.kind, "title": r.title, "body": r.body}
            for r in db.scalars(select(WorkspaceRecord))
        ],
        "domain": [
            {"id": r.id, "kind": r.kind, "data": json.loads(r.payload)}
            for r in db.scalars(select(DomainRecord))
        ],
        "assistant": [
            {"category": r.category, "name": r.name, "data": json.loads(r.data)}
            for r in db.scalars(select(AssistantRecord))
        ],
    }


@router.post("/privacy/erase")
def erase(draft: EraseConfirmation, db: Db):
    """Clear app-managed primary database, never user source files or external backups."""
    from sqlalchemy import text

    from app.repositories.jobs import ACTIVE

    tables = (
        "jobs",
        "upload_chunks",
        "uploads",
        "job_schedules",
        "domain_versions",
        "domain_records",
        "record_versions",
        "workspace_records",
        "mutation_receipts",
        "local_write_receipts",
        "change_events",
        "knowledge_documents",
        "folder_grants",
        "model_attempts",
        "assistant_records",
        "assistant_audit",
    )
    with immediate(db):
        if db.scalar(select(func.count()).select_from(Job).where(Job.state.in_(ACTIVE))):
            raise AppError("JOBS_ACTIVE", "Stop or finish all active jobs before erasing.", 409)
        db.execute(text("PRAGMA secure_delete=ON"))
        for table in tables:
            db.execute(text(f"DELETE FROM {table}"))
        counts = {table: db.scalar(text(f"SELECT COUNT(*) FROM {table}")) for table in tables}
    return {
        "verified_empty": all(value == 0 for value in counts.values()),
        "remaining": counts,
        "notice": "Primary database records cleared; source files, external backups, exports and metadata logs were not erased.",
    }


@router.get("/workflow-versions")
def workflow_versions(db: Db):
    return {"items": store.records(db, "workflow_version")}


@router.get("/run-trace/{id}")
def trace(id: int, db: Db):
    job = require(db, Job, id)
    return {
        "items": [
            {
                "id": job.id,
                "kind": job.kind,
                "status": job.state,
                "attempts": job.attempts,
                "created_at": job.created_at,
                "updated_at": job.updated_at,
                "duration_ms": round((job.updated_at - job.created_at) * 1000),
                "model_attempts": usage(db, id)["items"],
            }
        ]
    }
