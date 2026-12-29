"""M4 persistent queue, scheduling and staged upload records."""

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_claim", "state", "available_at", "priority", "id"),
        Index("ix_jobs_conversation", "conversation_id", "id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(160))
    priority: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16))
    progress: Mapped[int] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer)
    max_attempts: Mapped[int] = mapped_column(Integer)
    available_at: Mapped[float] = mapped_column(Float)
    created_at: Mapped[float] = mapped_column(Float)
    updated_at: Mapped[float] = mapped_column(Float)
    payload: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(String(300))
    claim_token: Mapped[str | None] = mapped_column(String(36))
    conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey("domain_records.id", ondelete="CASCADE")
    )
    user_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("domain_records.id", ondelete="CASCADE")
    )
    assistant_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("domain_records.id", ondelete="SET NULL")
    )
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("job_schedules.id"))
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("uploads.id"))


class QueueControl(Base):
    __tablename__ = "queue_control"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paused: Mapped[bool] = mapped_column(Boolean)


class Schedule(Base):
    __tablename__ = "job_schedules"
    __table_args__ = (
        Index("ix_schedule_due", "active", "next_run"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))
    timezone: Mapped[str] = mapped_column(String(80))
    first_run: Mapped[float] = mapped_column(Float)
    next_run: Mapped[float | None] = mapped_column(Float)
    repeat: Mapped[str] = mapped_column(String(12))
    missed: Mapped[str] = mapped_column(String(12))
    active: Mapped[bool] = mapped_column(Boolean)
    last_run: Mapped[float | None] = mapped_column(Float)
    last_note: Mapped[str] = mapped_column(String(240))


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = ({"sqlite_autoincrement": True},)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    received: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[float] = mapped_column(Float)
    updated_at: Mapped[float] = mapped_column(Float)


class UploadChunk(Base):
    __tablename__ = "upload_chunks"
    upload_id: Mapped[int] = mapped_column(
        ForeignKey("uploads.id", ondelete="CASCADE"), primary_key=True
    )
    offset: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(String(64))
