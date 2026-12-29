from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.api.routes.workspace import Key
from app.schemas.files import (
    EntryList,
    FolderInput,
    FolderList,
    FolderRead,
    FolderRevoked,
    RevokeInput,
    TextPreview,
)
from app.services.files import FileService

router = APIRouter(dependencies=[Depends(require_token)], tags=["Files"])


def service(request: Request, db: Annotated[Session, Depends(get_db)]):
    return FileService(db, request.app.state.config)


Svc = Annotated[FileService, Depends(service)]


@router.get("/files/folders", response_model=FolderList)
def folders(svc: Svc):
    return svc.grants()


@router.post("/files/folders", status_code=201, response_model=FolderRead)
def grant(payload: FolderInput, key: Key, svc: Svc):
    return svc.add(payload, key)


@router.post("/files/folders/{grant_id}/revoke", response_model=FolderRevoked)
def revoke(grant_id: int, payload: RevokeInput, key: Key, svc: Svc):
    return svc.revoke(grant_id, payload, key)


@router.get("/files/folders/{grant_id}/entries", response_model=EntryList)
def entries(
    grant_id: int,
    svc: Svc,
    path: Annotated[str, Query(max_length=4096)] = "",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    return svc.listing(grant_id, path, offset, limit)


@router.get("/files/folders/{grant_id}/preview", response_model=TextPreview)
def preview(grant_id: int, svc: Svc, path: Annotated[str, Query(min_length=1, max_length=4096)]):
    return svc.preview(grant_id, path)
