"""Persistent local job queue, schedules and safe staged uploads."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "queue_control",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("paused", sa.Boolean, nullable=False),
    )
    op.execute("INSERT INTO queue_control (id, paused) VALUES (1, 0)")
    op.create_table(
        "job_schedules",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("timezone", sa.String(80), nullable=False),
        sa.Column("first_run", sa.Float, nullable=False),
        sa.Column("next_run", sa.Float),
        sa.Column("repeat", sa.String(12), nullable=False),
        sa.Column("missed", sa.String(12), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("last_run", sa.Float),
        sa.Column("last_note", sa.String(240), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_schedule_due", "job_schedules", ["active", "next_run"])
    op.create_table(
        "uploads",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("received", sa.Integer, nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(300)),
        sa.Column("created_at", sa.Float, nullable=False),
        sa.Column("updated_at", sa.Float, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "upload_chunks",
        sa.Column(
            "upload_id",
            sa.Integer,
            sa.ForeignKey("uploads.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("offset", sa.Integer, primary_key=True),
        sa.Column("data", sa.LargeBinary, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("priority", sa.Integer, nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("progress", sa.Integer, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("max_attempts", sa.Integer, nullable=False),
        sa.Column("available_at", sa.Float, nullable=False),
        sa.Column("created_at", sa.Float, nullable=False),
        sa.Column("updated_at", sa.Float, nullable=False),
        sa.Column("payload", sa.Text, nullable=False),
        sa.Column("output", sa.Text, nullable=False),
        sa.Column("error", sa.String(300)),
        sa.Column("claim_token", sa.String(36)),
        sa.Column(
            "conversation_id", sa.Integer, sa.ForeignKey("domain_records.id", ondelete="CASCADE")
        ),
        sa.Column(
            "user_message_id", sa.Integer, sa.ForeignKey("domain_records.id", ondelete="CASCADE")
        ),
        sa.Column(
            "assistant_message_id",
            sa.Integer,
            sa.ForeignKey("domain_records.id", ondelete="SET NULL"),
        ),
        sa.Column("schedule_id", sa.Integer, sa.ForeignKey("job_schedules.id")),
        sa.Column("upload_id", sa.Integer, sa.ForeignKey("uploads.id")),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_jobs_claim", "jobs", ["state", "available_at", "priority", "id"])
    op.create_index("ix_jobs_conversation", "jobs", ["conversation_id", "id"])


def downgrade():
    for table in ("jobs", "upload_chunks", "uploads", "job_schedules", "queue_control"):
        op.drop_table(table)
