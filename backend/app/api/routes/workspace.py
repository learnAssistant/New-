from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.repositories.workspace import WorkspaceRepository
from app.schemas.workspace import (
    Kind,
    RecordDetail,
    RecordInput,
    RecordPage,
    RecordUpdate,
    Sort,
    StateChange,
    VersionEntry,
    VersionRestore,
    View,
)
from app.services.workspace import WorkspaceService

router = APIRouter(prefix="/api", dependencies=[Depends(require_token)], tags=["Workspace"])
Key = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
    ),
]


def service(db: Annotated[Session, Depends(get_db)]) -> WorkspaceService:
    return WorkspaceService(WorkspaceRepository(db))


Svc = Annotated[WorkspaceService, Depends(service)]


@router.get("/workspace/{kind}", response_model=RecordPage)
def list_records(
    kind: Kind,
    svc: Svc,
    view: View = "all",
    q: Annotated[str, Query(max_length=200)] = "",
    project: Annotated[str, Query(max_length=80)] = "",
    sort: Sort = "updated_desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    today: date | None = None,
):
    return svc.find_page(
        kind, view, q.strip(), project, sort, page, page_size, (today or date.today()).isoformat()
    )


@router.post("/workspace/{kind}", response_model=RecordDetail, status_code=201)
def create_record(kind: Kind, payload: RecordInput, key: Key, svc: Svc):
    return svc.create(kind, payload, key)


@router.get("/workspace/{kind}/{record_id}", response_model=RecordDetail)
def read_record(kind: Kind, record_id: int, svc: Svc):
    return svc.read(kind, record_id)


@router.patch("/workspace/{kind}/{record_id}", response_model=RecordDetail)
def update_record(kind: Kind, record_id: int, payload: RecordUpdate, key: Key, svc: Svc):
    return svc.update(kind, record_id, payload, key)


@router.post("/workspace/{kind}/{record_id}/state", response_model=RecordDetail)
def change_state(kind: Kind, record_id: int, payload: StateChange, key: Key, svc: Svc):
    return svc.change_state(kind, record_id, payload, key)


@router.get("/workspace/{kind}/{record_id}/versions", response_model=list[VersionEntry])
def history(kind: Kind, record_id: int, svc: Svc):
    return svc.versions(record_id, kind)


@router.post(
    "/workspace/{kind}/{record_id}/versions/{version}/restore", response_model=RecordDetail
)
def restore_version(
    kind: Kind, record_id: int, version: int, payload: VersionRestore, key: Key, svc: Svc
):
    return svc.restore_version(record_id, version, payload, key, kind)
