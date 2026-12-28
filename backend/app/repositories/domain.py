from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.domain import DomainRecord, DomainVersion


class DomainRepository:
    def __init__(self, db: Session):
        self.db = db

    def begin_write(self):
        self.db.execute(text("BEGIN IMMEDIATE"))

    def get(self, record_id: int):
        return self.db.get(DomainRecord, record_id)

    def add(self, record):
        self.db.add(record)
        self.db.flush()

    def list(self, kind, state, parent_id, offset, limit):
        conditions = [DomainRecord.kind == kind, DomainRecord.state == state]
        if parent_id is not None:
            conditions.append(DomainRecord.parent_id == parent_id)
        if kind == "messages":
            # A trashed conversation hides its children without changing their history.
            parent = DomainRecord.__table__.alias("parent")
            conditions.append(
                DomainRecord.parent_id.in_(select(parent.c.id).where(parent.c.state != "trashed"))
            )
        query = select(DomainRecord).where(*conditions)
        return (
            list(self.db.scalars(query.order_by(DomainRecord.id).offset(offset).limit(limit))),
            self.db.scalar(select(func.count()).select_from(DomainRecord).where(*conditions)),
        )

    def versions(self, record_id):
        return list(
            self.db.scalars(
                select(DomainVersion)
                .where(DomainVersion.record_id == record_id)
                .order_by(DomainVersion.version.desc())
            )
        )

    def version(self, record_id, version):
        return self.db.get(DomainVersion, (record_id, version))
