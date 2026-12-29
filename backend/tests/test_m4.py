import base64
import hashlib
import io
import time
import zipfile
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.db.migrations import migrate_database
from app.db.session import create_database, make_session_factory
from app.main import create_app
from app.models.jobs import Job, QueueControl, Schedule, UploadChunk
from app.repositories.jobs import claim, fail, immediate, new_job, recover
from app.services.schedules import following, schedule_tick
from app.services.uploads import CHUNK_BYTES

TOKEN = "m4-test-only-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ORIGIN = {"origin": "http://localhost:5173"}
ROOT = "/api/v1"


def settings(tmp_path):
    return Settings(
        _env_file=None,
        api_token=TOKEN,
        database_url=f"sqlite:///{tmp_path / 'db.sqlite'}",
        max_parallel_jobs=1,
    )


def key():
    return {**AUTH, "Idempotency-Key": str(uuid4())}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(settings(tmp_path)), base_url="http://localhost") as c:
        yield c


def post(client, path, data, headers=None, expected=200):
    resp = client.post(ROOT + path, headers=headers or key(), json=data)
    assert resp.status_code == expected, resp.text
    return resp.json()


def get(client, path):
    resp = client.get(ROOT + path, headers=AUTH)
    assert resp.status_code == 200, resp.text
    return resp.json()


def wait(client, path, predicate, timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        data = get(client, path)
        if predicate(data):
            return data
        time.sleep(0.075)
    raise AssertionError(f"Not reached: {path}: {data}")


def test_queue_pause_priority_and_real_briefing(client):
    assert client.get(ROOT + "/jobs").status_code == 401
    post(client, "/jobs/pause", {"paused": True})
    low = post(client, "/jobs", {"title": "Low", "priority": "low"}, expected=201)["id"]
    same_key = key()
    high = post(client, "/jobs", {"title": "High", "priority": "high"}, same_key, 201)["id"]
    assert post(client, "/jobs", {"title": "High", "priority": "high"}, same_key, 201)["id"] == high
    assert get(client, "/jobs")["counts"]["queued"] == 2
    post(client, "/jobs/pause", {"paused": False})
    wait(client, f"/jobs/{high}", lambda j: j["state"] == "running")
    assert get(client, f"/jobs/{low}")["state"] == "queued"
    done = wait(client, f"/jobs/{high}", lambda j: j["state"] == "succeeded")
    assert done["progress"] == 100 and "Open tasks:" in done["output"] and done["attempts"] == 1
    assert wait(client, f"/jobs/{low}", lambda j: j["state"] == "succeeded")["progress"] == 100


def test_retry_backoff_dead_list_and_recovery(tmp_path):
    engine = create_database(f"sqlite:///{tmp_path / 'queue.db'}")
    migrate_database(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        with immediate(db):
            j = new_job(db, "briefing", "Retry", max_attempts=3, now=100)
            job_id = j.id
        assert claim(db, 1, 100)[0] == job_id
        assert claim(db, 1, 100) is None
        with immediate(db):
            fail(db.get(Job, job_id), "Transient", 100)
        retry = db.get(Job, job_id)
        assert retry.state == "retry_wait" and retry.available_at == 110
        assert claim(db, 1, 109) is None
        assert claim(db, 1, 110)[0] == job_id
        recover(db, now=110)
        retry = db.get(Job, job_id)
        assert retry.available_at == 130 and retry.attempts == 2
        assert claim(db, 1, 130)[0] == job_id
        with immediate(db):
            fail(db.get(Job, job_id), "Again", 130)
        assert db.get(Job, job_id).state == "dead"
        assert claim(db, 1, 1000) is None
    engine.dispose()


def test_chat_stream_stop_continue_and_persistence(client):
    draft = {"text": "प्रोजेक्ट Alpha — local briefing 🚀"}
    k = key()
    result = post(client, "/chat/send", draft, k, 201)
    assert post(client, "/chat/send", draft, k, 201) == result
    id, conv = result["id"], result["conversation_id"]
    with client.websocket_connect("ws://localhost" + ROOT + "/stream", headers=ORIGIN) as ws:
        ws.send_json({"token": TOKEN, "job_id": id})
        for _ in range(50):
            item = ws.receive_json()
            if item["output"]:
                break
        assert item["state"] == "running" and item["output"]
        post(client, f"/jobs/{id}/action", {"action": "cancel"})
    stopped = get(client, f"/jobs/{id}")
    assert stopped["state"] == "cancelled" and stopped["output"].startswith(item["output"])
    post(client, f"/jobs/{id}/action", {"action": "continue"})
    with client.websocket_connect("ws://localhost" + ROOT + "/stream", headers=ORIGIN) as ws:
        ws.send_json({"token": TOKEN, "job_id": id})
        previous = stopped["output"]
        for _ in range(100):
            snapshot = ws.receive_json()
            assert snapshot["output"].startswith(previous)
            previous = snapshot["output"]
            if snapshot["state"] == "succeeded":
                break
        assert snapshot["state"] == "succeeded"
    history = get(client, f"/chat/conversations/{conv}")
    assert len(history["messages"]) == 2 and history["messages"][0]["text"] == draft["text"]
    assert history["messages"][1]["text"] == snapshot["output"]
    assert history["jobs"][0]["assistant_message_id"] == history["messages"][1]["id"]


def test_stream_rejects_cross_origin_and_wrong_token(client):
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            "ws://localhost" + ROOT + "/stream", headers={"origin": "http://evil.invalid"}
        ),
    ):
        pass
    with client.websocket_connect("ws://localhost" + ROOT + "/stream", headers=ORIGIN) as ws:
        ws.send_json({"token": "no", "job_id": 1})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_active_chat_guards_and_reconnect(client):
    post(client, "/jobs/pause", {"paused": True})
    first = post(client, "/chat/send", {"text": "First"}, expected=201)
    conflict = client.post(
        ROOT + "/chat/send",
        headers=key(),
        json={"text": "Second", "conversation_id": first["conversation_id"]},
    )
    assert conflict.status_code == 409
    with client.websocket_connect("ws://localhost" + ROOT + "/stream", headers=ORIGIN) as ws:
        ws.send_json({"token": TOKEN, "job_id": first["id"]})
        assert ws.receive_json()["state"] == "queued"
    # Disconnecting the UI does not cancel the durable backend job.
    post(client, "/jobs/pause", {"paused": False})
    wait(client, f"/jobs/{first['id']}", lambda j: j["state"] == "succeeded")
    with client.websocket_connect("ws://localhost" + ROOT + "/stream", headers=ORIGIN) as ws:
        ws.send_json({"token": TOKEN, "job_id": first["id"]})
        assert ws.receive_json()["state"] == "succeeded"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def chunk(data, offset):
    return {"offset": offset, "data": base64.b64encode(data).decode(), "sha256": digest(data)}


def init_upload(c, data, name="notes.txt"):
    return post(
        c, "/uploads", {"name": name, "size": len(data), "sha256": digest(data)}, expected=201
    )["id"]


def test_resumable_upload_survives_restart(tmp_path):
    cfg = settings(tmp_path)
    data = b"a" * CHUNK_BYTES + "hello दुनिया".encode()
    with TestClient(create_app(cfg), base_url="http://localhost") as c:
        id = init_upload(c, data)
        k = key()
        first = post(c, f"/uploads/{id}/chunk", chunk(data[:CHUNK_BYTES], 0), k)
        assert first["received"] == CHUNK_BYTES
        assert post(c, f"/uploads/{id}/chunk", chunk(data[:CHUNK_BYTES], 0), k) == first
        post(c, f"/uploads/{id}/action", {"action": "pause"})
    with TestClient(create_app(cfg), base_url="http://localhost") as c:
        row = get(c, f"/uploads/{id}")
        assert row["state"] == "paused" and row["received"] == CHUNK_BYTES
        post(c, f"/uploads/{id}/action", {"action": "resume"})
        post(c, f"/uploads/{id}/chunk", chunk(data[CHUNK_BYTES:], CHUNK_BYTES))
        post(c, f"/uploads/{id}/action", {"action": "finish"})
        ready = wait(c, f"/uploads/{id}", lambda r: r["state"] == "ready")
        assert ready["received"] == len(data) and ready["sha256"] == digest(data)
        with c.app.state.session_factory() as db:
            assert (
                b"".join(
                    db.scalars(
                        select(UploadChunk.data)
                        .where(UploadChunk.upload_id == id)
                        .order_by(UploadChunk.offset)
                    )
                )
                == data
            )
        post(c, f"/uploads/{id}/action", {"action": "cancel"})
        assert get(c, f"/uploads/{id}")["state"] == "cancelled"
        with c.app.state.session_factory() as db:
            assert (
                db.scalar(
                    select(func.count()).select_from(UploadChunk).where(UploadChunk.upload_id == id)
                )
                == 0
            )


def test_upload_rejects_unsafe_type_offset_checksum_and_archive(client):
    unsafe = client.post(
        ROOT + "/uploads",
        headers=key(),
        json={"name": "a.exe", "size": 3, "sha256": digest(b"abc")},
    )
    assert unsafe.status_code == 422
    data = b"abc"
    id = init_upload(client, data)
    assert (
        client.post(ROOT + f"/uploads/{id}/chunk", headers=key(), json=chunk(data, 1)).status_code
        == 409
    )
    invalid = chunk(data, 0)
    invalid["sha256"] = "0" * 64
    assert (
        client.post(ROOT + f"/uploads/{id}/chunk", headers=key(), json=invalid).status_code == 422
    )
    assert (
        client.post(
            ROOT + f"/uploads/{id}/action", headers=key(), json={"action": "finish"}
        ).status_code
        == 409
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../outside.txt", "unsafe traversal")
    archive = buf.getvalue()
    zip_id = init_upload(client, archive, "archive.zip")
    post(client, f"/uploads/{zip_id}/chunk", chunk(archive, 0))
    post(client, f"/uploads/{zip_id}/action", {"action": "finish"})
    rejected = wait(client, f"/uploads/{zip_id}", lambda r: r["state"] == "rejected")
    assert "unsafe" in rejected["reason"]
    with client.app.state.session_factory() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(UploadChunk).where(UploadChunk.upload_id == zip_id)
            )
            == 0
        )


def test_schedule_catchup_and_timezone(tmp_path):
    engine = create_database(f"sqlite:///{tmp_path / 'schedule.db'}")
    migrate_database(engine)
    factory = make_session_factory(engine)
    now = datetime(2026, 3, 10, 12, tzinfo=UTC).timestamp()
    first = now - 3 * 86400
    with factory() as db:
        with immediate(db):
            db.get(QueueControl, 1).paused = True
            for policy in ("late", "merge", "drop"):
                db.add(
                    Schedule(
                        title=policy,
                        kind="reminder",
                        timezone="UTC",
                        first_run=first,
                        next_run=first,
                        repeat="daily",
                        missed=policy,
                        active=True,
                        last_run=None,
                        last_note="",
                    )
                )
        schedule_tick(db, now=now + 120)
        rows = list(db.scalars(select(Job)))
        assert sum(j.title == "late" for j in rows) == 4
        assert sum(j.title == "merge" for j in rows) == 1
        assert sum(j.title == "drop" for j in rows) == 0
        schedule_tick(db, now=now + 120)
        assert db.scalar(select(func.count()).select_from(Job)) == 5
        start = datetime.fromisoformat("2026-03-07T09:00:00-05:00").timestamp()
        sample = Schedule(first_run=start, repeat="daily", timezone="America/New_York")
        assert following(sample, start) - start == 23 * 3600
    engine.dispose()


def test_schedule_api_and_persisted_pause(client):
    post(client, "/jobs/pause", {"paused": True})
    date = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    result = post(
        client,
        "/schedules",
        {"title": "Budget reminder", "first_run": date, "timezone": "UTC", "missed": "late"},
        expected=201,
    )
    wait(client, "/jobs", lambda view: any(j["schedule_id"] == result["id"] for j in view["items"]))
    assert get(client, "/jobs")["paused"]
    schedule = get(client, "/schedules")["items"][0]
    assert not schedule["active"] and schedule["next_run"] is None


def test_repeated_calendar_split_preserves_cutoff(client):
    original = {
        "title": "Weekly usual",
        "start_local": "2026-03-02T09:00",
        "end_local": "2026-03-02T10:00",
        "timezone": "America/New_York",
        "recurrence": "FREQ=WEEKLY;BYDAY=MO",
    }
    path = "/calendar/events"
    event = post(client, path, original, expected=201)

    def list_events():
        return get(client, path + "?start=2026-03-01T00:00:00Z&end=2026-04-01T00:00:00Z")["items"]

    for day, version, title in [
        ("2026-03-23", 1, "Later segment"),
        ("2026-03-09", 2, "Earlier segment"),
    ]:
        item = next(
            x for x in list_events() if x["id"] == event["id"] and x["start"].startswith(day)
        )
        response = client.patch(
            ROOT + path + "/" + str(event["id"]),
            headers=key(),
            json={
                "expected_version": version,
                "scope": "following",
                "original": item["original"],
                "draft": {
                    **original,
                    "title": title,
                    "start_local": day + "T11:00",
                    "end_local": day + "T12:00",
                },
            },
        )
        assert response.status_code == 200, response.text
    rows = list_events()
    assert len(rows) == 5
    assert sum(x["title"] == "Earlier segment" for x in rows) == 2


def test_queue_process_lock_released_after_shutdown(tmp_path):
    from app.core.queue_lock import queue_lock

    path = str(tmp_path / "same.db")
    with (
        queue_lock(path),
        pytest.raises(RuntimeError, match="Another Lumi backend"),
        queue_lock(path),
    ):
        pass
    with queue_lock(path):
        pass


def test_upload_250_mib_reservation_and_body_limit(client, tmp_path):
    big = {"name": "large.zip", "size": 240 * 1024 * 1024, "sha256": "a" * 64}
    id = post(client, "/uploads", big, expected=201)["id"]
    assert get(client, f"/uploads/{id}")["size"] == big["size"]
    assert get(client, "/uploads")["chunk_bytes"] == CHUNK_BYTES
    tiny = Settings(
        _env_file=None,
        api_token=TOKEN,
        database_url=f"sqlite:///{tmp_path / 'small.db'}",
        api_max_body_bytes=1024,
    )
    with TestClient(create_app(tiny), base_url="http://localhost") as c:
        resp = c.post(ROOT + "/uploads", headers=key(), json=big)
        assert resp.status_code == 422 and resp.json()["error"]["code"] == "UPLOAD_BODY_LIMIT"


def test_worker_transient_failure_and_retry(client, monkeypatch):
    import app.services.worker as worker_module

    original = worker_module.local_briefing
    calls = 0

    def once(db, question=""):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("synthetic transient failure")
        return original(db, question)

    monkeypatch.setattr(worker_module, "local_briefing", once)
    id = post(client, "/jobs", {"title": "Transient fixture"}, expected=201)["id"]
    first = wait(client, f"/jobs/{id}", lambda j: j["state"] == "retry_wait")
    assert first["attempts"] == 1 and first["available_at"] - first["updated_at"] == 10
    # Advance eligibility without sleeping ten seconds; real worker claims it on the next tick.
    with client.app.state.session_factory() as db, immediate(db):
        db.get(Job, id).available_at = time.time()
    done = wait(client, f"/jobs/{id}", lambda j: j["state"] == "succeeded")
    assert done["attempts"] == 2


def test_full_queue_does_not_lose_due_schedule(tmp_path, monkeypatch):
    import app.repositories.jobs as repo

    monkeypatch.setattr(repo, "MAX_PENDING", 1)
    engine = create_database(f"sqlite:///{tmp_path / 'full.db'}")
    migrate_database(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        with immediate(db):
            job = new_job(db, "briefing", "Existing", now=100)
            schedule = Schedule(
                title="Due",
                kind="reminder",
                timezone="UTC",
                first_run=100,
                next_run=100,
                repeat="once",
                missed="late",
                active=True,
                last_run=None,
                last_note="",
            )
            db.add(schedule)
        id = job.id
        schedule_tick(db, 100)
        assert db.get(Schedule, schedule.id).next_run == 100
        assert claim(db, 1, 100)[0] == id
        with immediate(db):
            db.get(Job, id).state = "succeeded"
        schedule_tick(db, 101)
        assert db.get(Schedule, schedule.id).next_run is None
        assert db.scalar(select(func.count()).select_from(Job)) == 2
    engine.dispose()
