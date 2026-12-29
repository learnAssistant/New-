"""Preview or explicitly apply local retention; never purge active or archived records."""

import argparse
import json
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.config import get_settings
from app.core.observability import Observability
from app.db.migrations import migrate_database
from app.db.session import create_database

WORKSPACE = "SELECT id FROM workspace_records WHERE state='trashed' AND updated_at < :cutoff"
DOMAIN = "SELECT id FROM domain_records WHERE state='trashed' AND updated_at < :cutoff"
# Include children of expired conversations; do not double-count independently expired messages.
DOMAIN_ALL = f"SELECT id FROM domain_records WHERE id IN ({DOMAIN}) OR parent_id IN ({DOMAIN})"


def retention(engine: Engine, days: int, *, apply: bool = False, now: datetime | None = None):
    if not 1 <= days <= 3650:
        raise ValueError("Retention days must be between 1 and 3650.")
    clock = now or datetime.now(UTC)
    if clock.utcoffset() is None:
        raise ValueError("Retention time must be timezone-aware.")
    cutoff = (clock.astimezone(UTC) - timedelta(days=days)).isoformat(timespec="milliseconds")
    params = {"cutoff": cutoff}
    with engine.connect() as conn:
        if apply:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            conn.exec_driver_sql("BEGIN")
        result = {
            "mode": "applied" if apply else "preview",
            "cutoff_utc": cutoff,
            "workspace_records": conn.execute(
                text(f"SELECT count(*) FROM ({WORKSPACE})"), params
            ).scalar_one(),
            "domain_records_including_children": conn.execute(
                text(f"SELECT count(*) FROM ({DOMAIN_ALL})"), params
            ).scalar_one(),
        }
        if apply:
            # Redact the successful response before deleting the record. Keep key/fingerprint
            # to reject replay (410) and prevent an old create from resurrecting deleted data.
            conn.execute(
                text(f"UPDATE mutation_receipts SET response='' WHERE record_id IN ({WORKSPACE})"),
                params,
            )
            conn.execute(text(f"DELETE FROM workspace_records WHERE id IN ({WORKSPACE})"), params)
            conn.execute(
                text(
                    f"UPDATE local_write_receipts SET response='' WHERE scope='events' AND record_id IN ({DOMAIN})"
                ),
                params,
            )
            conn.execute(
                text(
                    f"UPDATE local_write_receipts SET response='' WHERE scope='chat' AND record_id IN ({DOMAIN})"
                ),
                params,
            )
            conn.execute(
                text(
                    f"UPDATE local_write_receipts SET response='' WHERE scope='jobs' AND record_id IN (SELECT id FROM jobs WHERE conversation_id IN ({DOMAIN}) OR user_message_id IN ({DOMAIN_ALL}))"
                ),
                params,
            )
            conn.execute(text(f"DELETE FROM domain_records WHERE id IN ({DOMAIN})"), params)
            conn.commit()
        else:
            conn.rollback()
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="permanently purge eligible trash")
    parser.add_argument(
        "--days", type=int, help="override configured trash grace period for this run"
    )
    args = parser.parse_args()
    config = get_settings()
    days = args.days if args.days is not None else config.retention_days
    if not 1 <= days <= 3650:
        parser.error("Retention days must be between 1 and 3650.")
    engine = create_database(config.database_url)
    recorder = Observability.for_database(config.database_url)
    started = time.perf_counter()
    try:
        migrate_database(engine)
        report = retention(engine, days, apply=args.apply)
        print(json.dumps(report, indent=2))
        recorder.record(
            recorder.new_run(),
            "retention",
            duration_ms=(time.perf_counter() - started) * 1000,
            status=200,
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
