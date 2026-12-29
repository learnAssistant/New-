from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.api.routes.workspace import Key
from app.models.jobs import Upload
from app.repositories.jobs import require
from app.schemas.jobs import (
    ChatInput,
    ChunkInput,
    ChunkResult,
    Conversations,
    ConversationView,
    IdResult,
    JobAction,
    JobInput,
    JobList,
    JobView,
    PauseResult,
    QueuePause,
    ScheduleAction,
    ScheduleInput,
    Schedules,
    SendResult,
    UploadAction,
    UploadInput,
    UploadList,
    UploadView,
)
from app.services.jobs import ChatService, JobsService
from app.services.schedules import ScheduleService
from app.services.uploads import UploadService, upload_view

router = APIRouter(dependencies=[Depends(require_token)], tags=["Jobs, chat and uploads"])
Db = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/jobs", response_model=JobList)
def jobs(
    request: Request,
    db: Db,
    limit: Limit = 50,
    offset: Offset = 0,
    state: Literal["all", "running", "waiting", "retry_wait", "finished", "dead"] = "all",
):
    return {
        **JobsService(db).list(limit, offset, state),
        "max_parallel": request.app.state.active_jobs,
    }


@router.post("/jobs", response_model=IdResult, status_code=201)
def enqueue(payload: JobInput, key: Key, db: Db):
    return JobsService(db).enqueue(payload, key)


@router.post("/jobs/pause", response_model=PauseResult)
def queue_pause(payload: QueuePause, key: Key, db: Db):
    return JobsService(db).pause(payload, key)


@router.get("/jobs/{id}", response_model=JobView)
def job(id: int, db: Db):
    return JobsService(db).read(id)


@router.post("/jobs/{id}/action", response_model=IdResult)
def job_action(id: int, payload: JobAction, key: Key, db: Db):
    return JobsService(db).action(id, payload, key)


@router.get("/chat/conversations", response_model=Conversations)
def conversations(db: Db, offset: Offset = 0, limit: Limit = 50):
    return ChatService(db).conversations(offset, limit)


@router.get("/chat/conversations/{id}", response_model=ConversationView)
def conversation(id: int, db: Db):
    return ChatService(db).conversation(id)


@router.post("/chat/send", response_model=SendResult, status_code=201)
def send_chat(payload: ChatInput, key: Key, db: Db):
    return ChatService(db).send(payload, key)


@router.get("/schedules", response_model=Schedules)
def schedules(db: Db):
    return ScheduleService(db).list()


@router.post("/schedules", response_model=IdResult, status_code=201)
def create_schedule(payload: ScheduleInput, key: Key, db: Db):
    return ScheduleService(db).create(payload, key)


@router.post("/schedules/{id}/active", response_model=IdResult)
def schedule_active(id: int, payload: ScheduleAction, key: Key, db: Db):
    return ScheduleService(db).set_active(id, payload, key)


@router.get("/uploads", response_model=UploadList)
def uploads(db: Db, offset: Offset = 0, limit: Limit = 100):
    return UploadService(db).list(offset, limit)


@router.post("/uploads", response_model=IdResult, status_code=201)
def create_upload(payload: UploadInput, key: Key, db: Db, request: Request):
    return UploadService(db, request.app.state.config.api_max_body_bytes).create(payload, key)


@router.get("/uploads/{id}", response_model=UploadView)
def read_upload(id: int, db: Db):
    return upload_view(require(db, Upload, id))


@router.post("/uploads/{id}/chunk", response_model=ChunkResult)
def upload_chunk(id: int, payload: ChunkInput, key: Key, db: Db):
    return UploadService(db).chunk(id, payload, key)


@router.post("/uploads/{id}/action", response_model=IdResult)
def upload_action(id: int, payload: UploadAction, key: Key, db: Db):
    return UploadService(db).action(id, payload, key)
