import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.config import Settings
from app.core.exceptions import AppError
from app.db.migrations import downgrade_database, migrate_database
from app.db.session import create_database, make_session_factory
from app.main import create_app
from app.repositories.domain import DomainRepository
from app.repositories.search import SearchRepository
from app.retention import retention
from app.schemas.domain import (
    ConversationInput,
    EventInput,
    MemoryInput,
    MessageInput,
    WorkflowInput,
)
from app.services.domain import DomainService

TOKEN = "fictional-test-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def key():
    return {**AUTH, "Idempotency-Key": str(uuid4())}


@pytest.fixture
def config(tmp_path):
    return Settings(
        _env_file=None, api_token=TOKEN, database_url=f"sqlite:///{tmp_path / 'test.db'}"
    )


@pytest.fixture
def engine(config):
    e = create_database(config.database_url)
    migrate_database(e)
    yield e
    e.dispose()


def test_settings_priority(tmp_path, monkeypatch):
    toml = tmp_path / "settings.toml"
    dotenv = tmp_path / ".env"
    toml.write_text("port = 8111\nretention_days = 25\n")
    dotenv.write_text("PORT=8222\n")

    class LocalSettings(Settings):
        model_config = {**Settings.model_config, "toml_file": toml}  # noqa: RUF012

    monkeypatch.delenv("PORT", raising=False)
    assert LocalSettings(_env_file=None, api_token=TOKEN).port == 8111
    assert LocalSettings(_env_file=dotenv, api_token=TOKEN).port == 8222
    monkeypatch.setenv("PORT", "8333")
    assert LocalSettings(_env_file=dotenv, api_token=TOKEN).port == 8333
    assert LocalSettings(_env_file=dotenv, api_token=TOKEN, port=8444).port == 8444


def test_structured_observability(config, tmp_path):
    with TestClient(create_app(config), base_url="http://localhost") as client:
        good = client.get("/api/health?something=secret-value", headers=AUTH)
        bad = client.get("/api/settings", headers={"Authorization": "Bearer invalid-private"})
    for result in [good, bad]:
        run_id = result.headers["X-Request-ID"]
        file = tmp_path / "observability" / run_id / "events.jsonl"
        raw = file.read_text()
        event = json.loads(raw)
        assert event["run_id"] == run_id
        assert event["status"] == result.status_code
        assert event["duration_ms"] >= 0 and event["cost"] is None
        assert event["timestamp"] and event["route"].startswith("/api/")
        assert not any(s in raw for s in [TOKEN, "secret-value", "invalid-private"])


def test_domain_storage_across_sessions(engine):
    factory = make_session_factory(engine)
    with factory() as db:
        service = DomainService(DomainRepository(db))
        event = service.create(
            EventInput(
                title="Overnight",
                start="2026-03-01T23:30:00+05:30",
                end="2026-03-02T00:30:00+05:30",
                timezone="Asia/Kolkata",
                recurrence="FREQ=WEEKLY",
            )
        )
        conversation = service.create(
            ConversationInput(title="Alpha session", learning_paused=True)
        )
        message = service.create(
            MessageInput(
                conversation_id=conversation.id, role="user", text="A useful résumé decision — नमस्ते"
            )
        )
        workflow = service.create(
            WorkflowInput(title="Weekly summary", definition={"steps": ["draft"]})
        )
        memory = service.create(
            MemoryInput(
                title="Preference",
                fact="Concise responses",
                source="Fictional conversation",
                confidence=0.9,
            )
        )
    with factory() as db:
        service = DomainService(DomainRepository(db))
        for record in [event, conversation, message, workflow, memory]:
            assert service.read(record.id) == record
        messages, total = service.list("messages", parent_id=conversation.id)
        assert messages == [message] and total == 1
        assert SearchRepository(db).search("résumé")[0]["conversation_id"] == conversation.id


def test_domain_history_conflict_and_private_conversations(engine):
    with make_session_factory(engine)() as db:
        svc = DomainService(DomainRepository(db))
        original = svc.create(ConversationInput(title="First"))
        second = svc.update(original.id, original.version, ConversationInput(title="Second"))
        assert second.version == 2
        with pytest.raises(AppError) as stale:
            svc.update(original.id, 1, ConversationInput(title="Stale"))
        assert stale.value.code == "VERSION_CONFLICT"
        restored = svc.restore(original.id, 1, 2)
        assert restored.version == 3 and restored.data.title == "First"
        assert [v.version for v in svc.versions(original.id)] == [3, 2, 1]
        with pytest.raises(AppError) as private:
            svc.create(ConversationInput(title="Private", incognito=True))
        assert private.value.code == "PRIVATE_CONVERSATION"
        assert svc.list("conversations")[1] == 1
        with pytest.raises(AppError):
            svc.create(MessageInput(conversation_id=999, role="user", text="Orphan"))


def test_fts_updates_across_tasks_notes_messages(config, engine):
    with make_session_factory(engine)() as db:
        service = DomainService(DomainRepository(db))
        parent = service.create(ConversationInput(title="Conversation"))
        msg = service.create(
            MessageInput(conversation_id=parent.id, role="user", text="orchid decision")
        )
    with TestClient(create_app(config), base_url="http://localhost") as client:
        task = client.post(
            "/api/workspace/tasks", headers=key(), json={"title": "orchid task"}
        ).json()
        client.post(
            "/api/workspace/notes", headers=key(), json={"title": "Note", "body": "orchid note"}
        )
        assert {
            x["kind"] for x in client.get("/api/search?q=orchid", headers=AUTH).json()["items"]
        } == {"tasks", "notes", "messages"}
        assert client.get("/api/search?q=orchid").status_code == 401
        resp = client.post(
            f"/api/workspace/tasks/{task['id']}/state",
            headers=key(),
            json={"expected_version": 1, "action": "trash"},
        )
        assert resp.status_code == 200
        assert {
            x["kind"] for x in client.get("/api/search?q=orchid", headers=AUTH).json()["items"]
        } == {"notes", "messages"}
    with make_session_factory(engine)() as db:
        svc = DomainService(DomainRepository(db))
        svc.update(
            msg.id, 1, MessageInput(conversation_id=parent.id, role="user", text="changed decision")
        )
        assert not any(r["kind"] == "messages" for r in SearchRepository(db).search("orchid"))
        assert SearchRepository(db).search("changed")[0]["kind"] == "messages"
        svc.change_state(parent.id, 1, "trashed")
        assert SearchRepository(db).search("changed") == []
        assert svc.list("messages", parent_id=parent.id)[1] == 0
        svc.change_state(parent.id, 2, "active")
        assert SearchRepository(db).search("changed")[0]["kind"] == "messages"


def test_task_history_and_restore(config):
    with TestClient(create_app(config), base_url="http://localhost") as client:
        root = "/api/workspace/tasks"
        created = client.post(root, headers=key(), json={"title": "Original"}).json()
        detail = f"{root}/{created['id']}"
        changed = client.patch(
            detail,
            headers=key(),
            json={"title": "New title", "status": "done", "expected_version": 1},
        )
        assert changed.status_code == 200
        assert [r["version"] for r in client.get(detail + "/versions", headers=AUTH).json()] == [
            2,
            1,
        ]
        restore = client.post(
            detail + "/versions/1/restore", headers=key(), json={"expected_version": 2}
        )
        assert restore.json()["title"] == "Original" and restore.json()["status"] == "open"


def test_retention_preview_and_apply(config, engine):
    with TestClient(create_app(config), base_url="http://localhost") as client:
        root = "/api/workspace/tasks"
        original_key = key()
        payload = {"title": "Expired confidential demo"}
        task = client.post(root, headers=original_key, json=payload).json()
        active = client.post(root, headers=key(), json={"title": "Protected active"}).json()
        client.post(
            f"{root}/{task['id']}/state",
            headers=key(),
            json={"expected_version": 1, "action": "trash"},
        )
        with make_session_factory(engine)() as db:
            svc = DomainService(DomainRepository(db))
            conversation = svc.create(ConversationInput(title="Old conversation"))
            svc.create(
                MessageInput(conversation_id=conversation.id, role="user", text="expired child")
            )
            svc.change_state(conversation.id, 1, "trashed")
        now = datetime.now(UTC) + timedelta(days=45)
        preview = retention(engine, 30, now=now)
        assert (
            preview["workspace_records"] == 1 and preview["domain_records_including_children"] == 2
        )
        assert client.get(f"{root}/{task['id']}", headers=AUTH).status_code == 200
        result = retention(engine, 30, apply=True, now=now)
        assert result["workspace_records"] == 1
        assert client.get(f"{root}/{task['id']}", headers=AUTH).status_code == 404
        assert client.get(f"{root}/{active['id']}", headers=AUTH).status_code == 200
        assert client.post(root, headers=original_key, json=payload).status_code == 410
        new = client.post(root, headers=key(), json={"title": "New"}).json()
        assert new["id"] > max(task["id"], active["id"])
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM domain_records")).scalar_one() == 0
            assert conn.execute(text("SELECT count(*) FROM domain_versions")).scalar_one() == 0
            assert (
                conn.execute(
                    text("SELECT response FROM mutation_receipts WHERE key=:key"),
                    {"key": original_key["Idempotency-Key"]},
                ).scalar_one()
                == ""
            )


def test_upgrade_existing_revision_0002(tmp_path):
    engine = create_database(f"sqlite:///{tmp_path / 'previous.db'}")
    migrate_database(engine, "0002")
    with engine.begin() as conn:
        conn.exec_driver_sql("""INSERT INTO workspace_records
        (id,kind,title,body,project,status,priority,due_at,pinned,state,version,created_at,updated_at)
        VALUES (42,'tasks','Legacy task','Legacy body','','open','medium',NULL,0,'active',3,'2026-03-01','2026-03-02')""")
    migrate_database(engine)
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT version FROM record_versions WHERE record_id=42")
            ).scalar_one()
            == 3
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM workspace_search WHERE workspace_search MATCH 'Legacy'")
            ).scalar_one()
            == 1
        )
    downgrade_database(engine, "0002")
    assert "domain_records" not in inspect(engine).get_table_names()
    migrate_database(engine)
    with engine.connect() as conn:
        assert (
            conn.execute(text("SELECT title FROM workspace_records WHERE id=42")).scalar_one()
            == "Legacy task"
        )
        assert (
            conn.execute(
                text("SELECT version FROM record_versions WHERE record_id=42")
            ).scalar_one()
            == 3
        )
    engine.dispose()


def test_synthetic_demo_refuses_overwrite(tmp_path):
    from app.demo_backend import build_demo

    path = tmp_path / "demo.db"
    build_demo(path)
    with pytest.raises(FileExistsError):
        build_demo(path)
    engine = create_database(f"sqlite:///{path}")
    with make_session_factory(engine)() as db:
        kinds = {row["kind"] for row in SearchRepository(db).search("orchid")}
        assert kinds == {"tasks", "notes", "messages"}
        assert DomainService(DomainRepository(db)).list("events")[1] == 1
    engine.dispose()
