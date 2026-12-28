"""Versioned calendar writes, allowed folder grants and durable change hooks."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "local_write_receipts",
        sa.Column("key", sa.String(36), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("response", sa.Text, nullable=False),
        sa.Column("record_id", sa.Integer, nullable=True),
        sa.Column("scope", sa.String(16), nullable=False),
    )
    op.create_index("ix_local_receipt_record", "local_write_receipts", ["scope", "record_id"])
    op.create_table(
        "folder_grants",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "change_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("record_id", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("timestamp", sa.String(35), nullable=False),
        sqlite_autoincrement=True,
    )
    for table, name, kind in (
        ("workspace_records", "task", "tasks"),
        ("domain_records", "event", "events"),
    ):
        for action in ("insert", "update", "delete"):
            row = "old" if action == "delete" else "new"
            condition = f"{row}.kind='{kind}'"
            if action == "update":
                condition += " AND new.version != old.version"
            op.execute(
                f"CREATE TRIGGER hook_{name}_{action} AFTER {action.upper()} ON {table} "
                f"WHEN {condition} BEGIN INSERT INTO change_events(kind,record_id,version,state,action,timestamp) "
                f"VALUES ({row}.kind,{row}.id,{row}.version,{row}.state,'{action}',strftime('%Y-%m-%dT%H:%M:%fZ','now')); END"
            )


def downgrade():
    for name in ("task", "event"):
        for action in ("insert", "update", "delete"):
            op.execute(f"DROP TRIGGER hook_{name}_{action}")
    op.drop_table("change_events")
    op.drop_table("folder_grants")
    op.drop_index("ix_local_receipt_record", table_name="local_write_receipts")
    op.drop_table("local_write_receipts")
