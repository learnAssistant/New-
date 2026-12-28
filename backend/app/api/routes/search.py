from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db
from app.repositories.search import SearchRepository

router = APIRouter(prefix="/api", dependencies=[Depends(require_token)], tags=["Search"])


@router.get("/search")
def search(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return {"items": SearchRepository(db).search(q, limit, offset)}
