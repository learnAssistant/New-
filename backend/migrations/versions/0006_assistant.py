"""Assistant catalog, usage ledger, knowledge and audit."""

from alembic import op

from app.models.assistant import AssistantRecord, AuditEntry, KnowledgeDocument, ModelAttempt

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    for model in (AssistantRecord, ModelAttempt, KnowledgeDocument, AuditEntry):
        model.__table__.create(op.get_bind(), checkfirst=False)


def downgrade():
    for model in (AuditEntry, KnowledgeDocument, ModelAttempt, AssistantRecord):
        model.__table__.drop(op.get_bind())
