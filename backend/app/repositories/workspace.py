from datetime import UTC, datetime

from sqlalchemy import case, func, or_, select, text
from sqlalchemy.orm import Session

from app.models.workspace import MutationReceipt, RecordVersion, WorkspaceRecord
from app.schemas.workspace import Counts, Kind, Sort, View


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class WorkspaceRepository:
    def __init__(self, db: Session):
        self.db = db

    def begin_write(self) -> None:
        # SQLite serializes writers before reads of version or idempotency receipt.
        self.db.execute(text("BEGIN IMMEDIATE"))

    def next_id(self) -> int:
        # Never reuse a purged ID: stale clients must not edit a different record.
        return self.db.execute(
            text(
                "UPDATE workspace_identity SET last_id = max(last_id, "
                "(SELECT COALESCE(MAX(id),0) FROM workspace_records)) + 1 "
                "WHERE singleton=1 RETURNING last_id"
            )
        ).scalar_one()

    def get(self, kind: Kind, record_id: int) -> WorkspaceRecord | None:
        return self.db.scalar(
            select(WorkspaceRecord).where(
                WorkspaceRecord.id == record_id, WorkspaceRecord.kind == kind
            )
        )

    def find_page(
        self,
        kind: Kind,
        view: View,
        query: str,
        project: str,
        sort: Sort,
        page: int,
        size: int,
        today: str,
    ):
        table = WorkspaceRecord
        filters = [table.kind == kind]
        if view in ("archived", "trashed"):
            filters.append(table.state == view)
        else:
            filters.append(table.state == "active")
            if view in ("open", "done"):
                filters.append(table.status == view)
            if view == "today":
                filters.extend([table.status == "open", func.substr(table.due_at, 1, 10) == today])
            if view == "pinned":
                filters.append(table.pinned.is_(True))
        if project:
            filters.append(table.project == project)
        if query:
            # autoescape prevents user % and _ from becoming wildcard operators.
            filters.append(
                or_(
                    table.title.icontains(query, autoescape=True),
                    table.body.icontains(query, autoescape=True),
                    table.project.icontains(query, autoescape=True),
                )
            )
        orders = {
            "updated_desc": [table.updated_at.desc()],
            "created_desc": [table.created_at.desc()],
            "title_asc": [func.lower(table.title).asc()],
            "due_asc": [table.due_at.is_(None), table.due_at.asc()],
            "priority_desc": [
                case((table.priority == "high", 3), (table.priority == "medium", 2), else_=1).desc()
            ],
        }
        order = orders[sort] + [table.id.asc()]
        total = self.db.scalar(select(func.count()).select_from(table).where(*filters)) or 0
        # DB computes a small preview; never materialize entire note bodies in list results.
        columns = [
            getattr(table, col.name) for col in table.__table__.columns if col.name != "body"
        ]
        preview_start = (
            func.max(1, func.instr(func.lower(table.body), query.lower()) - 60) if query else 1
        )
        statement = (
            select(*columns, func.substr(table.body, preview_start, 240).label("body"))
            .where(*filters)
            .order_by(*order)
            .offset((page - 1) * size)
            .limit(size)
        )
        return [dict(row) for row in self.db.execute(statement).mappings()], total

    def counts(self, kind: Kind, today: str) -> Counts:
        t = WorkspaceRecord
        active = t.state == "active"
        conditions = {
            "all": active,
            "open": active & (t.status == "open"),
            "done": active & (t.status == "done"),
            "today": active & (t.status == "open") & (func.substr(t.due_at, 1, 10) == today),
            "pinned": active & t.pinned.is_(True),
            "archived": t.state == "archived",
            "trashed": t.state == "trashed",
        }
        row = (
            self.db.execute(
                select(
                    *(
                        func.count(case((condition, 1))).label(key)
                        for key, condition in conditions.items()
                    )
                ).where(t.kind == kind)
            )
            .mappings()
            .one()
        )
        return Counts(**row)

    def projects(self, kind: Kind) -> list[str]:
        t = WorkspaceRecord
        return list(
            self.db.scalars(
                select(t.project)
                .where(t.kind == kind, t.project != "")
                .distinct()
                .order_by(t.project)
            )
        )

    def versions(self, record_id: int):
        return list(
            self.db.scalars(
                select(RecordVersion)
                .where(RecordVersion.record_id == record_id)
                .order_by(RecordVersion.version.desc())
            )
        )

    def version(self, record_id: int, version: int):
        return self.db.get(RecordVersion, (record_id, version))

    def receipt(self, key: str):
        return self.db.get(MutationReceipt, key)
