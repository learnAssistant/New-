"""Prevent two backend processes from recovering and claiming the same SQLite jobs."""

import os
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def queue_lock(database_path):
    if database_path in (None, "", ":memory:"):
        raise RuntimeError("M4 requires a persistent SQLite database file.")
    path = Path(str(database_path) + ".worker.lock")
    with path.open("a+b") as lock:
        if lock.seek(0, 2) == 0:
            lock.write(b"\x00")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                "Another Lumi backend is using this database. Stop it first."
            ) from None
        # Closing the handle releases the OS lock, including after an abnormal exit.
        yield
