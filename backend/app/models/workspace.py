from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WorkspaceRecord(Base):
    __tablename__ = "workspace_records"
    __table_args__ = (
        CheckConstraint("kind IN ('tasks', 'notes')", name="ck_workspace_kind"),
        CheckConstraint("state IN ('active', 'archived', 'trashed')", name="ck_workspace_state"),
        CheckConstraint("status IN ('open', 'done')", name="ck_workspace_status"),
        CheckConstraint("priority IN ('low', 'medium', 'high')", name="ck_workspace_priority"),
        CheckConstraint("version >= 1", name="ck_workspace_version"),
        Index("ix_workspace_kind_state_updated", "kind", "state", "updated_at"),
        Index("ix_workspace_kind_state_due", "kind", "state", "due_at"),
        Index("ix_workspace_kind_state_project", "kind", "state", "project"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(5), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    project: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    priority: Mapped[str] = mapped_column(String(6), nullable=False)
    due_at: Mapped[str | None] = mapped_column(String(16), nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False)
    state: Mapped[str] = mapped_column(String(8), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String(35), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(35), nullable=False)


class RecordVersion(Base):
    __tablename__ = "record_versions"

    record_id: Mapped[int] = mapped_column(
        ForeignKey("workspace_records.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(35), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)


class MutationReceipt(Base):
    __tablename__ = "mutation_receipts"
    __table_args__ = (Index("ix_receipts_record", "record_id"),)

    record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    key: Mapped[str] = mapped_column(String(36), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    response: Mapped[str] = mapped_column(Text, nullable=False)
