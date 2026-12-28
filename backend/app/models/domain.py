"""Durable records for the later calendar, chat, workflow and memory services."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DomainRecord(Base):
    __tablename__ = "domain_records"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('events','conversations','messages','workflows','memory')",
            name="ck_domain_kind",
        ),
        CheckConstraint("state IN ('active','archived','trashed')", name="ck_domain_state"),
        CheckConstraint("version >= 1", name="ck_domain_version"),
        CheckConstraint(
            "(kind = 'messages' AND parent_id IS NOT NULL) OR "
            "(kind != 'messages' AND parent_id IS NULL)",
            name="ck_domain_parent",
        ),
        Index("ix_domain_kind_state", "kind", "state", "updated_at"),
        Index("ix_domain_parent", "parent_id", "id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("domain_records.id", ondelete="CASCADE"), nullable=True
    )
    state: Mapped[str] = mapped_column(String(8), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String(35), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(35), nullable=False)


class DomainVersion(Base):
    __tablename__ = "domain_versions"
    record_id: Mapped[int] = mapped_column(
        ForeignKey("domain_records.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(35), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
