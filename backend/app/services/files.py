"""Read-only local file capability; every operation starts from a live folder grant."""

import os
import stat
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.engine import make_url

from app.core.config import BASE_DIR
from app.core.exceptions import AppError
from app.models.local import FolderGrant, LocalWriteReceipt
from app.services.local_writes import mutate

PREVIEW_BYTES = 65536
MAX_ENTRIES = 10000
DENIED = {".git", ".env", ".venv", "node_modules", "observability"}
TEXT_SUFFIXES = {
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".log",
    ".py",
    ".ts",
    ".tsx",
    ".html",
    ".xml",
    ".yaml",
    ".yml",
    ".ics",
    ".toml",
    ".sql",
}


def forbidden():
    return AppError(
        "PATH_FORBIDDEN", "That path is outside an allowed folder or is not safe to open.", 403
    )


def safe_part(part):
    return (
        part not in ("", ".", "..")
        and part.lower() not in DENIED
        and not part.lower().startswith(".env.")
        and not any(c in part for c in ("\\", ":", "\0"))
        and not part.endswith((" ", "."))
    )


def relative_parts(path):
    if not path:
        return []
    parts = path.split("/")
    if len(parts) > 100 or not all(safe_part(x) for x in parts):
        raise forbidden()
    return parts


def safe_stat(info):
    return not (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
    )


def verify_windows(path):
    # Deny every reparse point, not just the final path (includes junctions).
    for ancestor in [*reversed(path.parents), path]:
        if not safe_stat(ancestor.lstat()):
            raise forbidden()


@contextmanager
def open_posix(root, parts, directory):
    """Anchor each step to an open directory descriptor; never follow a symlink."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    current = os.open(root.anchor, flags)
    try:
        names = [*root.parts[1:], *parts]
        for i, part in enumerate(names):
            last = i == len(names) - 1
            use_flags = (
                flags if not last or directory else os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            )
            child = os.open(part, use_flags, dir_fd=current)
            os.close(current)
            current = child
        info = os.fstat(current)
        if (directory and not stat.S_ISDIR(info.st_mode)) or (
            not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)
        ):
            raise forbidden()
        yield current, info
    finally:
        os.close(current)


class FileService:
    def __init__(self, db, config):
        self.db = db
        self.config = config

    def grant_detail(self, g):
        return {
            "id": g.id,
            "label": g.label,
            "path": g.path,
            "active": g.active,
            "version": g.version,
        }

    def grants(self):
        return {
            "items": [
                self.grant_detail(g)
                for g in self.db.scalars(
                    select(FolderGrant)
                    .where(FolderGrant.active.is_(True))
                    .order_by(FolderGrant.label)
                )
            ]
        }

    def require(self, grant_id):
        grant = self.db.get(FolderGrant, grant_id)
        if grant is None or not grant.active:
            raise forbidden()
        return grant

    def protect(self, path):
        database = make_url(self.config.database_url).database
        protected = [BASE_DIR / ".env", BASE_DIR / "config.toml"]
        if database not in (None, "", ":memory:"):
            protected.append((BASE_DIR / Path(database)).resolve().parent)
        for item in protected:
            item = item.resolve()
            if path == item or path.is_relative_to(item) or item.is_relative_to(path):
                raise forbidden()

    def add(self, payload, key):
        def work():
            path = Path(payload.path)
            if (
                not path.is_absolute()
                or path == Path(path.anchor)
                or not all(safe_part(part) for part in path.parts[1:])
            ):
                raise forbidden()
            # Reject UNC shares/device namespaces; local drive paths only.
            if str(path).startswith(("//", "\\\\")):
                raise forbidden()
            try:
                if os.name == "nt":
                    verify_windows(path)
                else:
                    with open_posix(path, [], True):
                        pass
                root = path.resolve(strict=True)
                if not root.is_dir():
                    raise forbidden()
                self.protect(root)
            except OSError:
                raise forbidden() from None
            existing = self.db.scalar(
                select(FolderGrant).where(
                    FolderGrant.active.is_(True), FolderGrant.path == str(root)
                )
            )
            if existing:
                return self.grant_detail(existing), existing.id
            g = FolderGrant(label=payload.label, path=str(root), active=True, version=1)
            self.db.add(g)
            self.db.flush()
            return self.grant_detail(g), g.id

        return mutate(self.db, key, "folders", "add", payload.model_dump(mode="json"), work)

    def revoke(self, grant_id, payload, key):
        def work():
            g = self.require(grant_id)
            if g.version != payload.expected_version:
                raise AppError(
                    "VERSION_CONFLICT", "Folder permissions changed. Refresh and try again.", 409
                )
            g.active = False
            g.version += 1
            # Old grant retries must not re-enable permission or expose the old path.
            self.db.execute(
                update(LocalWriteReceipt)
                .where(
                    LocalWriteReceipt.scope == "folders", LocalWriteReceipt.record_id == grant_id
                )
                .values(response="")
            )
            return {"id": g.id, "active": False, "version": g.version}, g.id

        return mutate(
            self.db, key, "folders", f"revoke:{grant_id}", payload.model_dump(mode="json"), work
        )

    @contextmanager
    def opened(self, grant_id, relative, directory):
        g = self.require(grant_id)
        root = Path(g.path)
        parts = relative_parts(relative)
        target = root.joinpath(*parts)
        self.protect(target)
        try:
            if os.name == "nt":
                verify_windows(target)
                canonical = target.resolve(strict=True)
                if not canonical.is_relative_to(root) or canonical != target:
                    raise forbidden()
                info = target.stat()
                if (
                    directory
                    and not stat.S_ISDIR(info.st_mode)
                    or not directory
                    and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)
                ):
                    raise forbidden()
                yield target, info
                verify_windows(target)
            else:
                with open_posix(root, parts, directory) as pair:
                    yield pair
        except (OSError, ValueError):
            raise forbidden() from None

    def listing(self, grant_id, relative, offset, limit):
        rows = []
        with self.opened(grant_id, relative, True) as (target, _), os.scandir(target) as entries:
            for entry in entries:
                if not safe_part(entry.name):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not safe_stat(info):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    kind = "folder"
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    kind = "file"
                else:
                    continue
                rows.append(
                    {
                        "name": entry.name,
                        "kind": kind,
                        "size": info.st_size if kind == "file" else None,
                    }
                )
                if len(rows) > MAX_ENTRIES:
                    raise AppError(
                        "DIRECTORY_TOO_LARGE",
                        "This directory has too many entries. Use a narrower allowed folder.",
                        422,
                    )
        rows.sort(
            key=lambda item: (item["kind"] != "folder", item["name"].casefold(), item["name"])
        )
        return {"path": relative, "items": rows[offset : offset + limit], "total": len(rows)}

    def preview(self, grant_id, relative):
        if Path(relative).suffix.lower() not in TEXT_SUFFIXES:
            raise AppError("PREVIEW_UNAVAILABLE", "Preview supports local text files only.", 422)
        with self.opened(grant_id, relative, False) as (target, info):
            if info.st_size > PREVIEW_BYTES:
                raise AppError(
                    "PREVIEW_UNAVAILABLE",
                    "This file is too large for a text preview (64 KiB).",
                    422,
                )
            if os.name == "nt":
                with target.open("rb") as stream:
                    # Validate opened handle path before reading, including reparse targets.
                    import ctypes
                    import msvcrt
                    from ctypes import wintypes

                    handle = msvcrt.get_osfhandle(stream.fileno())
                    fn = ctypes.windll.kernel32.GetFinalPathNameByHandleW
                    fn.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
                    fn.restype = wintypes.DWORD
                    buf = ctypes.create_unicode_buffer(32768)
                    length = fn(handle, buf, len(buf), 0)
                    final = buf.value.removeprefix("\\\\?\\")
                    if not length or length >= len(buf) or Path(final) != target:
                        raise forbidden()
                    opened_info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(opened_info.st_mode) or opened_info.st_nlink != 1:
                        raise forbidden()
                    raw = stream.read(PREVIEW_BYTES + 1)
            else:
                with os.fdopen(os.dup(target), "rb") as stream:
                    raw = stream.read(PREVIEW_BYTES + 1)
            if len(raw) > PREVIEW_BYTES or b"\x00" in raw:
                raise AppError(
                    "PREVIEW_UNAVAILABLE", "File is binary or too large for preview.", 422
                )
            try:
                content = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise AppError(
                    "PREVIEW_UNAVAILABLE", "Only valid UTF-8 text can be previewed.", 422
                ) from None
        return {"path": relative, "content": content}
