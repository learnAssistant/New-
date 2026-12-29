"""Stage bounded chunks in private SQLite storage. Never execute or extract uploads."""

import base64
import binascii
import codecs
import hashlib
import stat
import time
import zipfile
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select

from app.core.exceptions import AppError
from app.models.jobs import Job, Upload, UploadChunk
from app.repositories.jobs import ACTIVE, new_job, require
from app.services.local_writes import mutate

CHUNK_BYTES = 512 * 1024
MAX_RESERVED = 512 * 1024 * 1024
TEXT = {".txt", ".md", ".csv", ".json", ".log"}
OFFICE = {".docx", ".xlsx", ".pptx"}
ALLOWED = TEXT | OFFICE | {".pdf", ".zip"}
BLOCKED = {
    ".exe",
    ".dll",
    ".msi",
    ".bat",
    ".cmd",
    ".ps1",
    ".sh",
    ".js",
    ".vbs",
    ".jar",
    ".com",
    ".scr",
    ".lnk",
    ".sys",
    ".hta",
    ".iso",
    ".py",
    ".html",
    ".svg",
    ".docm",
    ".xlsm",
    ".pptm",
}


def valid_name(name):
    if (
        name in {".", ".."}
        or name.endswith((".", " "))
        or any(c in name for c in "/\\:\x00")
        or any(ord(c) < 32 for c in name)
    ):
        raise AppError("UNSAFE_FILE", "Use a plain document filename.", 422)
    if PurePosixPath(name).suffix.lower() not in ALLOWED:
        raise AppError(
            "UNSAFE_FILE", "Unsupported file type. Choose text, PDF, Office or ZIP.", 422
        )


def upload_view(u):
    return {
        key: getattr(u, key)
        for key in (
            "id",
            "name",
            "size",
            "sha256",
            "received",
            "state",
            "reason",
            "created_at",
            "updated_at",
        )
    }


def discard(db, id, state="cancelled", reason=None):
    u = require(db, Upload, id)
    u.state, u.reason, u.updated_at = state, reason, time.time()
    db.execute(delete(UploadChunk).where(UploadChunk.upload_id == id))
    for row in db.scalars(select(Job).where(Job.upload_id == id, Job.state.in_(ACTIVE))):
        row.state, row.claim_token, row.updated_at = "cancelled", None, time.time()
    return u


class UploadService:
    def __init__(self, db, body_limit=1048576):
        self.db, self.body_limit = db, body_limit

    def list(self, offset, limit):
        return {
            "items": [
                upload_view(u)
                for u in self.db.scalars(
                    select(Upload).order_by(Upload.id.desc()).offset(offset).limit(limit)
                )
            ],
            "total": self.db.scalar(select(func.count()).select_from(Upload)),
            "chunk_bytes": CHUNK_BYTES,
        }

    def create(self, draft, key):
        def work():
            valid_name(draft.name)
            if self.body_limit < 700000:
                raise AppError(
                    "UPLOAD_BODY_LIMIT",
                    "Upload requires API_MAX_BODY_BYTES of at least 700000. Restart with the default 1 MiB limit.",
                    422,
                )
            reserved = self.db.scalar(
                select(func.coalesce(func.sum(Upload.size), 0)).where(
                    Upload.state.not_in(("cancelled", "rejected"))
                )
            )
            active_count = self.db.scalar(
                select(func.count())
                .select_from(Upload)
                .where(Upload.state.not_in(("cancelled", "rejected")))
            )
            if reserved + draft.size > MAX_RESERVED or active_count >= 200:
                raise AppError(
                    "STORAGE_LIMIT", "Staged upload quota reached. Remove uploads first.", 409
                )
            now = time.time()
            row = Upload(
                name=draft.name,
                size=draft.size,
                sha256=draft.sha256,
                received=0,
                state="uploading",
                reason=None,
                created_at=now,
                updated_at=now,
            )
            self.db.add(row)
            self.db.flush()
            return {"id": row.id}, row.id

        return mutate(self.db, key, "uploads", "create", draft.model_dump(), work)

    def chunk(self, id, draft, key):
        try:
            data = base64.b64decode(draft.data, validate=True)
        except (ValueError, binascii.Error):
            raise AppError("INVALID_CHUNK", "Chunk is not valid base64.", 422) from None
        if not 1 <= len(data) <= CHUNK_BYTES or hashlib.sha256(data).hexdigest() != draft.sha256:
            raise AppError("INVALID_CHUNK", "Chunk size or checksum is invalid.", 422)

        def work():
            row = require(self.db, Upload, id)
            if row.state != "uploading":
                raise AppError("INVALID_STATE", "Resume this upload before sending chunks.", 409)
            old = self.db.get(UploadChunk, (id, draft.offset))
            if old:
                if old.sha256 != draft.sha256:
                    raise AppError("CHUNK_CONFLICT", "Chunk conflicts with saved data.", 409)
            else:
                if draft.offset != row.received or len(data) != min(
                    CHUNK_BYTES, row.size - row.received
                ):
                    raise AppError(
                        "CHUNK_OFFSET", "Resume from the backend's saved byte offset.", 409
                    )
                self.db.add(
                    UploadChunk(upload_id=id, offset=draft.offset, data=data, sha256=draft.sha256)
                )
                row.received += len(data)
                row.updated_at = time.time()
            return {"id": id, "received": row.received}, id

        return mutate(self.db, key, "uploads", f"{id}:chunk", draft.model_dump(), work)

    def action(self, id, draft, key):
        def work():
            row = require(self.db, Upload, id)
            if draft.action == "cancel":
                discard(self.db, id)
            elif draft.action == "pause" and row.state in ("uploading", "paused"):
                row.state = "paused"
            elif draft.action == "resume" and row.state in ("uploading", "paused"):
                row.state = "uploading"
            elif draft.action == "finish" and row.state == "uploading" and row.received == row.size:
                row.state = "validating"
                new_job(self.db, "validate_upload", "Validate " + row.name[:140], upload_id=id)
            else:
                raise AppError(
                    "INVALID_STATE", "Upload is incomplete or cannot perform this action.", 409
                )
            row.updated_at = time.time()
            return {"id": id}, id

        return mutate(self.db, key, "uploads", f"{id}:{draft.action}", draft.model_dump(), work)


class UnsafeUpload(Exception):
    pass


def inspect_content(name, stream):
    """Format sanity checks, NOT a malware scan. No archive extraction."""
    suffix = PurePosixPath(name).suffix.lower()
    stream.seek(0)
    if suffix in TEXT:
        try:
            decoder = codecs.getincrementaldecoder("utf-8-sig")()
            while chunk := stream.read(CHUNK_BYTES):
                if "\x00" in decoder.decode(chunk):
                    raise UnicodeError
            if "\x00" in decoder.decode(b"", final=True):
                raise UnicodeError
        except UnicodeError:
            raise UnsafeUpload("Text file is not valid UTF-8.") from None
    elif suffix == ".pdf":
        header = stream.read(5)
        size = stream.seek(0, 2)
        stream.seek(max(0, size - 2048))
        if header != b"%PDF-" or b"%%EOF" not in stream.read(2048):
            raise UnsafeUpload("Invalid PDF signature or end marker.")
    else:
        try:
            with zipfile.ZipFile(stream) as archive:
                entries = archive.infolist()
                if not entries or len(entries) > 2000:
                    raise UnsafeUpload("Archive entry limit exceeded.")
                names = set()
                total = 0
                for entry in entries:
                    path = PurePosixPath(entry.filename)
                    if (
                        path.is_absolute()
                        or "\\" in entry.filename
                        or ":" in entry.filename
                        or ".." in path.parts
                        or entry.flag_bits & 1
                        or stat.S_ISLNK(entry.external_attr >> 16)
                        or path.suffix.lower() in BLOCKED
                        or "vbaproject" in entry.filename.lower()
                    ):
                        raise UnsafeUpload("Archive contains an unsafe, encrypted or active entry.")
                    total += entry.file_size
                    if total > 250 * 1024 * 1024 or entry.file_size > 1000 * max(
                        1, entry.compress_size
                    ):
                        raise UnsafeUpload("Archive expansion limit exceeded.")
                    names.add(entry.filename)
                if suffix in OFFICE:
                    root = {
                        ".docx": "word/document.xml",
                        ".xlsx": "xl/workbook.xml",
                        ".pptx": "ppt/presentation.xml",
                    }[suffix]
                    if "[Content_Types].xml" not in names or root not in names:
                        raise UnsafeUpload("Office package does not match the file extension.")
        except (zipfile.BadZipFile, ValueError, NotImplementedError):
            raise UnsafeUpload("Invalid ZIP or Office package.") from None
