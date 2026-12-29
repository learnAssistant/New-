"""One local scheduler dispatches a bounded thread pool; job state stays in SQLite."""

import hashlib
import json
import logging
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import delete, select

from app.core.exceptions import AppError
from app.models.domain import DomainRecord
from app.models.jobs import Job, Upload, UploadChunk
from app.repositories.jobs import claim, fail, immediate, recover
from app.schemas.domain import MessageInput
from app.services.jobs import domain_add, local_briefing
from app.services.schedules import schedule_tick
from app.services.uploads import UnsafeUpload, inspect_content

logger = logging.getLogger("lumi")


class Interrupted(Exception):
    """Cancelled or no longer the active claim."""


class Worker:
    def __init__(self, factory, concurrency, recorder=None, config=None):
        self.factory = factory
        self.config = config
        self.recorder = recorder
        self.concurrency = concurrency
        self.stopping = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="lumi-job")
        self.thread = threading.Thread(target=self.loop, name="lumi-scheduler", daemon=True)

    def start(self):
        with self.factory() as db:
            recover(db)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join()
        self.pool.shutdown(wait=True)
        # Claims interrupted by a normal shutdown use the same durable recovery as a crash.
        with self.factory() as db:
            recover(db)

    def loop(self):
        running = set()
        while not self.stopping.is_set():
            running = {future for future in running if not future.done()}
            try:
                with self.factory() as db:
                    schedule_tick(db)
            except Exception:  # noqa: BLE001 - worker boundary, sanitize errors.
                logger.warning("Local scheduler deferred a tick.")
            try:
                # Even a failed schedule tick must not starve the existing queue.
                while len(running) < self.concurrency and not self.stopping.is_set():
                    with self.factory() as db:
                        picked = claim(db, self.concurrency)
                    if not picked:
                        break
                    running.add(self.pool.submit(self.run, *picked))
            except Exception:  # noqa: BLE001 - worker boundary, sanitize errors.
                # Never log raw exception content, file paths or prompts.
                logger.warning("Local queue deferred a claim.")
            self.stopping.wait(0.25)

    def owned(self, db, id, token):
        job = db.get(Job, id)
        if (
            self.stopping.is_set()
            or job is None
            or job.state != "running"
            or job.claim_token != token
        ):
            raise Interrupted
        return job

    def checkpoint(self, id, token, *, output=None, progress=None):
        with self.factory() as db, immediate(db):
            job = self.owned(db, id, token)
            if output is not None:
                job.output = output
            if progress is not None:
                job.progress = progress
            job.updated_at = time.time()

    def run(self, id, token):
        started, status = time.monotonic(), 200
        try:
            with self.factory() as db:
                job = self.owned(db, id, token)
                kind, upload_id = job.kind, job.upload_id
                payload = json.loads(job.payload)
            if kind == "validate_upload":
                self.validate(id, token, upload_id)
            elif kind == "index":
                from app.services.knowledge import index_folder

                index_folder(self, id, token, self.config, **payload)
            elif kind == "assistant_run":
                from app.services.assistant_runs import execute_run

                execute_run(self, id, token, self.config, payload)
            else:
                self.stream_text(id, token)
        except Interrupted:
            status = 499
            return
        except AppError as exc:
            status = exc.status_code
            self.failure(id, token, exc.message, permanent=False)
        except UnsafeUpload as exc:
            status = 422
            self.failure(id, token, str(exc), permanent=True)
        except Exception:  # noqa: BLE001 - worker boundary, sanitize errors.
            status = 500
            self.failure(id, token, "Local job failed. Retry or inspect the input.")
        finally:
            if self.recorder is not None:
                self.recorder.record(
                    token, "job", duration_ms=(time.monotonic() - started) * 1000, status=status
                )

    def failure(self, id, token, reason, permanent=False):
        try:
            with self.factory() as db, immediate(db):
                job = self.owned(db, id, token)
                fail(job, reason, permanent=permanent)
                if job.state == "dead" and job.upload_id is not None:
                    u = db.get(Upload, job.upload_id)
                    u.state, u.reason, u.updated_at = (
                        ("rejected" if permanent else "validation_failed"),
                        reason,
                        time.time(),
                    )
                    if permanent:
                        db.execute(delete(UploadChunk).where(UploadChunk.upload_id == u.id))
        except Interrupted:
            pass
        except Exception:  # noqa: BLE001 - worker boundary, sanitize errors.
            logger.warning("Could not persist a job failure; recovery is required.")

    def stream_text(self, id, token):
        with self.factory() as db:
            job = self.owned(db, id, token)
            payload = json.loads(job.payload)
            model_chat = (
                job.kind == "chat"
                and payload.get("assistant", "local") != "local"
                and "target" not in payload
            )
            if model_chat:
                rows = list(
                    db.scalars(
                        select(DomainRecord)
                        .where(
                            DomainRecord.parent_id == job.conversation_id,
                            DomainRecord.id <= job.user_message_id,
                            DomainRecord.state == "active",
                        )
                        .order_by(DomainRecord.id.desc())
                        .limit(20)
                    )
                )
                messages = [
                    (json.loads(row.payload)["role"], row.content[:8000]) for row in reversed(rows)
                ]
        if model_chat:
            from app.services.assistant_runs import route
            from app.services.gateway import generate

            assistant = payload["assistant"]
            if assistant == "auto":
                with self.factory() as db:
                    assistant, reason = route(db, messages[-1][1])
                payload["route_reason"] = reason

            def check():
                with self.factory() as db:
                    self.owned(db, id, token)

            target = generate(
                self.factory, self.config, id, assistant, messages, payload.get("model", ""), check
            )
            payload["target"] = target
            payload["resolved_assistant"] = assistant
            with self.factory() as db, immediate(db):
                job = self.owned(db, id, token)
                job.payload = json.dumps(payload, ensure_ascii=False)
        with self.factory() as db, immediate(db):
            job = self.owned(db, id, token)
            payload = json.loads(job.payload)
            if "target" not in payload:
                if job.kind == "reminder":
                    target = "Reminder: " + job.title
                elif job.kind in ("chat", "briefing"):
                    target = local_briefing(db, question="chat" if job.kind == "chat" else "")
                else:
                    raise UnsafeUpload("Unknown job type.")
                payload["target"] = target
                job.payload = json.dumps(payload, ensure_ascii=False)
            target, output = payload["target"], job.output
            if not target.startswith(output):
                raise UnsafeUpload("Saved reply checkpoint is inconsistent.")
        # Real cumulative checkpoints allow any reconnecting client to render only saved text.
        # Small batches pace the local (non-LLM) provider for observable streaming.
        for position in range(len(output), len(target), 18):
            if self.stopping.wait(0.075):
                raise Interrupted
            end = min(len(target), position + 18)
            self.checkpoint(
                id, token, output=target[:end], progress=min(99, end * 100 // len(target))
            )
        with self.factory() as db, immediate(db):
            job = self.owned(db, id, token)
            if job.kind == "chat" and job.assistant_message_id is None:
                row = domain_add(
                    db,
                    MessageInput(
                        role="assistant", conversation_id=job.conversation_id, text=target
                    ),
                )
                job.assistant_message_id = row.id
            job.output, job.progress, job.state = target, 100, "succeeded"
            job.claim_token, job.updated_at = None, time.time()

    def validate(self, id, token, upload_id):
        with self.factory() as db:
            self.owned(db, id, token)
            u = db.get(Upload, upload_id)
            if not u or u.state != "validating":
                raise Interrupted
            size, name, expected = u.size, u.name, u.sha256
        received = 0
        digest = hashlib.sha256()
        # Use an automatically cleaned temporary handle for validation rather than
        # keeping a large upload in RAM. We never extract or execute its contents.
        with tempfile.TemporaryFile(mode="w+b") as stream:
            while received < size:
                with self.factory() as db:
                    self.owned(db, id, token)
                    part = db.get(UploadChunk, (upload_id, received))
                    if part is None:
                        raise UnsafeUpload("Upload is incomplete.")
                    chunk = part.data
                    if hashlib.sha256(chunk).hexdigest() != part.sha256:
                        raise UnsafeUpload("Stored chunk checksum mismatch.")
                received += len(chunk)
                if received > size:
                    raise UnsafeUpload("Uploaded size mismatch.")
                stream.write(chunk)
                digest.update(chunk)
                self.checkpoint(id, token, progress=min(90, received * 90 // size))
            if digest.hexdigest() != expected:
                raise UnsafeUpload("Uploaded file checksum does not match.")
            inspect_content(name, stream)
        with self.factory() as db, immediate(db):
            job = self.owned(db, id, token)
            u = db.get(Upload, upload_id)
            if u.state != "validating":
                raise Interrupted
            u.state, u.reason, u.updated_at = "ready", None, time.time()
            job.state, job.progress, job.claim_token = "succeeded", 100, None
            job.output = "Validated and staged locally. Choose an allowed folder in Documents to index local files."
            job.updated_at = time.time()
