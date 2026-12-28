from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_token
from app.api.dependencies.database import get_db

router = APIRouter(dependencies=[Depends(require_token)], tags=["Change hooks"])


@router.get("/changes")
def changes(
    db: Annotated[Session, Depends(get_db)],
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    rows = [
        dict(row)
        for row in db.execute(
            text("SELECT * FROM change_events WHERE id>:after ORDER BY id LIMIT :limit"),
            {"after": after, "limit": limit},
        ).mappings()
    ]
    return {"items": rows, "next": rows[-1]["id"] if rows else after}
