"""Build an isolated, clearly fictional M2 database for backend demonstrations."""

import argparse
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.db.migrations import migrate_database
from app.db.session import create_database, make_session_factory
from app.repositories.domain import DomainRepository
from app.repositories.workspace import WorkspaceRepository
from app.schemas.domain import (
    ConversationInput,
    EventInput,
    MemoryInput,
    MessageInput,
    WorkflowInput,
)
from app.schemas.workspace import RecordInput
from app.services.domain import DomainService
from app.services.workspace import WorkspaceService


def build_demo(path: Path):
    path = path.resolve()
    if path.suffix != ".db":
        raise ValueError("Choose a new path with a .db extension.")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation ensures this command cannot overwrite an existing user database.
    with path.open("xb"):
        pass
    engine = create_database(f"sqlite:///{path.as_posix()}")
    try:
        migrate_database(engine)
        factory = make_session_factory(engine)
        with factory() as db:
            svc = WorkspaceService(WorkspaceRepository(db))
            svc.create(
                "tasks",
                RecordInput(title="Demo: orchid budget", body="Confirm figures.", project="Demo"),
                str(uuid5(NAMESPACE_URL, "lumi:fixture:task")),
            )
            svc.create(
                "notes",
                RecordInput(
                    title="Demo: project orchid",
                    body="A fictional decision — café, हिन्दी.",
                    project="Demo",
                ),
                str(uuid5(NAMESPACE_URL, "lumi:fixture:note")),
            )
        with factory() as db:
            svc = DomainService(DomainRepository(db))
            svc.create(
                EventInput(
                    title="Demo: overnight handover",
                    start="2026-03-01T23:45:00+05:30",
                    end="2026-03-02T00:15:00+05:30",
                    timezone="Asia/Kolkata",
                )
            )
            conversation = svc.create(ConversationInput(title="Demo: planning"))
            svc.create(
                MessageInput(
                    conversation_id=conversation.id,
                    role="user",
                    text="The orchid project uses local files.",
                )
            )
            svc.create(WorkflowInput(title="Demo: weekly digest", definition={"steps": ["draft"]}))
            svc.create(
                MemoryInput(
                    title="Demo: preference",
                    fact="Concise status reports",
                    source="Synthetic fixture",
                    confidence=0.8,
                )
            )
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new .db file; must not exist")
    args = parser.parse_args()
    try:
        build_demo(args.output)
    except (ValueError, FileExistsError):
        parser.error("Choose a new .db file; existing databases are never overwritten.")
    print("Isolated fictional demo database created.")


if __name__ == "__main__":
    main()
