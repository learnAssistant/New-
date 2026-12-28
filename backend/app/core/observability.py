"""Local, metadata-only observability shared by requests and later jobs/agents."""

import json
import logging
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy.engine import make_url

from app.core.config import BASE_DIR

logger = logging.getLogger("lumi")


class Observability:
    def __init__(self, folder: Path | None):
        self.folder = folder
        self.lock = threading.Lock()

    @classmethod
    def for_database(cls, database_url: str):
        database = make_url(database_url).database
        return cls(
            None
            if database in (None, "", ":memory:")
            else (BASE_DIR / Path(database)).resolve().parent / "observability"
        )

    @staticmethod
    def new_run() -> str:
        return uuid4().hex

    def record(
        self,
        run_id: str,
        event: Literal["request", "startup", "job", "model", "retention"],
        *,
        duration_ms: float,
        status: int,
        cost: float | None = None,
        method: str | None = None,
        route: str | None = None,
    ) -> None:
        """Only pass trusted template paths and system-generated metadata, never raw content."""
        if self.folder is None:
            return
        try:
            run = UUID(run_id).hex
            entry = {
                "run_id": run,
                "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
                "event": event,
                "duration_ms": round(max(0, duration_ms), 3),
                "status": status,
                "cost": cost,
            }
            if method in {"GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS", "HEAD"}:
                entry["method"] = method
            if route is not None:
                entry["route"] = route
            with self.lock:
                path = self.folder / run
                path.mkdir(parents=True, exist_ok=True)
                with (path / "events.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
        except (OSError, ValueError):
            # Telemetry failure must not convert a committed write to an API failure.
            logger.warning("Local observability write failed")
