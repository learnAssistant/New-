"""Complete backend M2 storage, task history and full-text index."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "domain_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("payload", sa.Text, nullable=False),
        sa.Column("parent_id", sa.Integer, sa.ForeignKey("domain_records.id", ondelete="CASCADE")),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String(35), nullable=False),
        sa.Column("updated_at", sa.String(35), nullable=False),
        sa.CheckConstraint(
            "kind IN ('events','conversations','messages','workflows','memory')",
            name="ck_domain_kind",
        ),
        sa.CheckConstraint("state IN ('active','archived','trashed')", name="ck_domain_state"),
        sa.CheckConstraint("version >= 1", name="ck_domain_version"),
        sa.CheckConstraint(
            "(kind = 'messages' AND parent_id IS NOT NULL) OR (kind != 'messages' AND parent_id IS NULL)",
            name="ck_domain_parent",
        ),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_domain_kind_state", "domain_records", ["kind", "state", "updated_at"])
    op.create_index("ix_domain_parent", "domain_records", ["parent_id", "id"])
    op.create_table(
        "domain_versions",
        sa.Column(
            "record_id",
            sa.Integer,
            sa.ForeignKey("domain_records.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer, primary_key=True),
        sa.Column("snapshot", sa.Text, nullable=False),
        sa.Column("created_at", sa.String(35), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
    )
    op.execute(
        "CREATE TABLE workspace_identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1), last_id INTEGER NOT NULL)"
    )
    op.execute(
        "INSERT INTO workspace_identity SELECT 1, COALESCE(MAX(id),0) FROM workspace_records"
    )
    op.add_column("mutation_receipts", sa.Column("record_id", sa.Integer, nullable=True))
    op.create_index("ix_receipts_record", "mutation_receipts", ["record_id"])
    op.execute(
        "UPDATE mutation_receipts SET record_id = json_extract(response, '$.id') WHERE json_valid(response)"
    )
    # Earlier task versions were not recorded; backfill only the current snapshot honestly.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT * FROM workspace_records WHERE kind = 'tasks'")).mappings()
    for row in rows:
        snapshot = dict(row)
        snapshot["pinned"] = bool(snapshot["pinned"])
        conn.execute(
            sa.text(
                "INSERT OR IGNORE INTO record_versions (record_id,version,snapshot,created_at,action) "
                "VALUES (:id,:version,:snapshot,:created_at,'migration baseline')"
            ),
            {
                "id": row["id"],
                "version": row["version"],
                "snapshot": json.dumps(snapshot),
                "created_at": row["updated_at"],
            },
        )

    op.execute(
        "CREATE VIRTUAL TABLE workspace_search USING fts5(kind UNINDEXED, title, content, tokenize='unicode61')"
    )
    op.execute(
        "INSERT INTO workspace_search(rowid,kind,title,content) SELECT id,kind,title,body FROM workspace_records WHERE state != 'trashed'"
    )
    for table, index_prefix, id_expr, body, condition in (
        ("workspace_records", "workspace_fts", "new.id", "new.body", "new.state != 'trashed'"),
        (
            "domain_records",
            "domain_fts",
            "-new.id",
            "new.content",
            "new.kind = 'messages' AND new.state != 'trashed'",
        ),
    ):
        old_id = "old.id" if table == "workspace_records" else "-old.id"
        insert = f"INSERT INTO workspace_search(rowid,kind,title,content) SELECT {id_expr},new.kind,new.title,{body} WHERE {condition};"
        op.execute(
            f"CREATE TRIGGER {index_prefix}_insert AFTER INSERT ON {table} BEGIN {insert} END"
        )
        op.execute(
            f"CREATE TRIGGER {index_prefix}_update AFTER UPDATE ON {table} BEGIN DELETE FROM workspace_search WHERE rowid={old_id}; {insert} END"
        )
        op.execute(
            f"CREATE TRIGGER {index_prefix}_delete AFTER DELETE ON {table} BEGIN DELETE FROM workspace_search WHERE rowid={old_id}; END"
        )


def downgrade():
    for prefix in ("workspace_fts", "domain_fts"):
        for action in ("insert", "update", "delete"):
            op.execute(f"DROP TRIGGER {prefix}_{action}")
    op.execute("DROP TABLE workspace_search")
    op.drop_index("ix_receipts_record", table_name="mutation_receipts")
    with op.batch_alter_table("mutation_receipts") as batch:
        batch.drop_column("record_id")
    # Receipt tombstones remain reserved; 0002 clients cannot retry purged records.
    op.execute("DROP TABLE workspace_identity")
    op.drop_table("domain_versions")
    op.drop_table("domain_records")
