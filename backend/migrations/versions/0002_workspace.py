"""Tasks, notes, immutable versions and idempotency receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(5), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("project", sa.String(80), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("priority", sa.String(6), nullable=False),
        sa.Column("due_at", sa.String(16), nullable=True),
        sa.Column("pinned", sa.Boolean, nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String(35), nullable=False),
        sa.Column("updated_at", sa.String(35), nullable=False),
        sa.CheckConstraint("kind IN ('tasks', 'notes')", name="ck_workspace_kind"),
        sa.CheckConstraint("state IN ('active', 'archived', 'trashed')", name="ck_workspace_state"),
        sa.CheckConstraint("status IN ('open', 'done')", name="ck_workspace_status"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high')", name="ck_workspace_priority"),
        sa.CheckConstraint("version >= 1", name="ck_workspace_version"),
    )
    op.create_index(
        "ix_workspace_kind_state_updated", "workspace_records", ["kind", "state", "updated_at"]
    )
    op.create_index("ix_workspace_kind_state_due", "workspace_records", ["kind", "state", "due_at"])
    op.create_index(
        "ix_workspace_kind_state_project", "workspace_records", ["kind", "state", "project"]
    )
    op.create_table(
        "record_versions",
        sa.Column(
            "record_id",
            sa.Integer,
            sa.ForeignKey("workspace_records.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer, primary_key=True),
        sa.Column("snapshot", sa.Text, nullable=False),
        sa.Column("created_at", sa.String(35), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
    )
    op.create_table(
        "mutation_receipts",
        sa.Column("key", sa.String(36), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("response", sa.Text, nullable=False),
    )


def downgrade():
    op.drop_table("mutation_receipts")
    op.drop_table("record_versions")
    op.drop_table("workspace_records")
