"""Optional, clearly labelled demo rows for manual testing; never run automatically."""

import argparse
from datetime import date, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.core.config import get_settings
from app.db.migrations import migrate_database
from app.db.session import create_database, make_session_factory
from app.repositories.workspace import WorkspaceRepository
from app.schemas.workspace import RecordInput
from app.services.workspace import WorkspaceService


def seed(tasks: int, notes: int) -> None:
    engine = create_database(get_settings().database_url)
    try:
        migrate_database(engine)
        factory = make_session_factory(engine)
        for kind, count in (("tasks", tasks), ("notes", notes)):
            for number in range(1, count + 1):
                key = str(uuid5(NAMESPACE_URL, f"lumi:m2:demo:{kind}:{number}"))
                project = ("Demo Alpha", "Demo Beacon", "Demo Personal")[number % 3]
                payload = RecordInput(
                    title=f"Demo {kind[:-1]} {number:04d} — {project}",
                    body=f"Synthetic sample {number} for testing search, paging and editing.",
                    project=project,
                    status="done" if kind == "tasks" and number % 4 == 0 else "open",
                    priority=("high", "medium", "low")[number % 3],
                    due_at=(date(2026, 12, 27) + timedelta(days=number % 14)).isoformat() + "T17:00"
                    if kind == "tasks"
                    else None,
                    pinned=kind == "notes" and number % 5 == 0,
                )
                with factory() as db:
                    WorkspaceService(WorkspaceRepository(db)).create(kind, payload, key)
        print(
            f"Demo seed ready: {tasks} tasks, {notes} notes. Re-running same counts does not duplicate rows."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=int, default=20)
    parser.add_argument("--notes", type=int, default=10)
    args = parser.parse_args()
    if not (0 <= args.tasks <= 10000 and 0 <= args.notes <= 10000):
        parser.error("Counts must be between 0 and 10000.")
    seed(args.tasks, args.notes)
