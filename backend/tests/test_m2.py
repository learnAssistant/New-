from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.config import Settings
from app.db.session import create_database
from app.main import create_app

TOKEN = "test-only-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROOT = "/api/workspace"


def headers(key=None):
    return {**AUTH, "Idempotency-Key": key or str(uuid4())}


@pytest.fixture
def configuration(tmp_path):
    return Settings(
        _env_file=None, api_token=TOKEN, database_url=f"sqlite:///{tmp_path / 'workspace.db'}"
    )


@pytest.fixture
def client(configuration):
    with TestClient(create_app(configuration), base_url="http://localhost") as client:
        yield client


def create(client, kind="tasks", **fields):
    result = client.post(f"{ROOT}/{kind}", headers=headers(), json={"title": "Sample", **fields})
    assert result.status_code == 201, result.text
    return result.json()


def edit(client, record, **fields):
    payload = {
        key: record[key]
        for key in ("title", "body", "project", "status", "priority", "due_at", "pinned")
    }
    payload.update(expected_version=record["version"], **fields)
    return client.patch(f"{ROOT}/{record['kind']}/{record['id']}", headers=headers(), json=payload)


def test_upgrade_m1_database_preserves_settings(configuration):
    engine = create_database(configuration.database_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE runtime_settings (key VARCHAR(64) PRIMARY KEY, value VARCHAR(250) NOT NULL)"
            )
        )
        conn.execute(text("INSERT INTO runtime_settings VALUES ('request_timeout', '45')"))
    engine.dispose()
    with TestClient(create_app(configuration), base_url="http://localhost") as client:
        assert client.get("/api/health", headers=AUTH).json()["request_timeout"] == 45
        assert client.get(f"{ROOT}/tasks", headers=AUTH).status_code == 200
    engine = create_database(configuration.database_url)
    assert {
        "workspace_records",
        "record_versions",
        "mutation_receipts",
        "alembic_version",
    }.issubset(inspect(engine).get_table_names())
    engine.dispose()


def test_create_search_sort_page_and_filters(client):
    create(
        client, title="Alpha budget", project="Alpha", priority="high", due_at="2026-12-27T17:00"
    )
    create(client, title="Beacon review", project="Beacon", priority="medium")
    create(client, title="Alpha report", project="Alpha", status="done", priority="low")
    base = f"{ROOT}/tasks"
    page = client.get(
        base, headers=AUTH, params={"q": "alpha", "page_size": 1, "sort": "title_asc"}
    ).json()
    assert page["total"] == 2 and page["items"][0]["title"] == "Alpha budget"
    assert page["counts"]["all"] == 3 and page["counts"]["done"] == 1
    second = client.get(
        base, headers=AUTH, params={"q": "alpha", "page": 2, "page_size": 1, "sort": "title_asc"}
    ).json()
    assert second["items"][0]["title"] == "Alpha report"
    today = client.get(base, headers=AUTH, params={"view": "today", "today": "2026-12-27"}).json()
    assert today["total"] == 1 and today["items"][0]["title"] == "Alpha budget"
    done = client.get(base, headers=AUTH, params={"view": "done", "project": "Alpha"}).json()
    assert done["total"] == 1 and done["items"][0]["status"] == "done"
    assert client.get(base, headers=AUTH, params={"q": "%"}).json()["total"] == 0


def test_note_search_preview_and_full_detail(client):
    body = "intro " * 100 + "unique keyword" + " end" * 100
    record = create(client, kind="notes", body=body, pinned=True)
    page = client.get(
        f"{ROOT}/notes", headers=AUTH, params={"q": "unique keyword", "view": "pinned"}
    ).json()
    assert page["total"] == 1 and "unique keyword" in page["items"][0]["body"]
    assert len(page["items"][0]["body"]) <= 240
    assert client.get(f"{ROOT}/notes/{record['id']}", headers=AUTH).json()["body"] == body


def test_idempotent_create_and_mismatch(client):
    key = str(uuid4())
    a = client.post(f"{ROOT}/tasks", headers=headers(key), json={"title": "Once"})
    b = client.post(f"{ROOT}/tasks", headers=headers(key), json={"title": "Once"})
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert client.get(f"{ROOT}/tasks", headers=AUTH).json()["total"] == 1
    assert (
        client.post(f"{ROOT}/tasks", headers=headers(key), json={"title": "Different"}).json()[
            "error"
        ]["code"]
        == "IDEMPOTENCY_MISMATCH"
    )


def test_concurrent_create_same_key(client):
    key = str(uuid4())

    def post():
        return client.post(f"{ROOT}/notes", headers=headers(key), json={"title": "Concurrent note"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: post(), range(2)))
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


def test_conflict_and_retry(client):
    note = create(client, kind="notes", body="Original")
    first = edit(client, note, body="Elsewhere")
    assert first.status_code == 200 and first.json()["version"] == 2
    stale = edit(client, note, body="Mine")
    assert stale.status_code == 409
    conflict = stale.json()["error"]
    assert (
        conflict["code"] == "VERSION_CONFLICT"
        and conflict["details"]["current"]["body"] == "Elsewhere"
    )
    next_result = edit(client, conflict["details"]["current"], body="Combined").json()
    assert next_result["version"] == 3 and next_result["body"] == "Combined"


def test_parallel_updates_only_one_wins(client):
    note = create(client, kind="notes")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda value: edit(client, note, body=value), ["a", "b"]))
    assert sorted(response.status_code for response in results) == [200, 409]


def test_history_restore_creates_new_version(client):
    note = create(client, kind="notes", body="First")
    updated = edit(client, note, body="Second").json()
    history = client.get(f"{ROOT}/notes/{note['id']}/versions", headers=AUTH).json()
    assert [row["version"] for row in history] == [2, 1]
    key = headers()
    url = f"{ROOT}/notes/{note['id']}/versions/1/restore"
    restore = client.post(url, headers=key, json={"expected_version": updated["version"]})
    assert restore.status_code == 200
    assert restore.json()["version"] == 3 and restore.json()["body"] == "First"
    assert client.post(url, headers=key, json={"expected_version": 2}).json() == restore.json()
    assert len(client.get(f"{ROOT}/notes/{note['id']}/versions", headers=AUTH).json()) == 3


@pytest.mark.parametrize("kind", ["tasks", "notes"])
def test_archive_trash_restore(client, kind):
    record = create(client, kind=kind)
    url = f"{ROOT}/{kind}/{record['id']}/state"
    for action, view, version in [
        ("archive", "archived", 1),
        ("trash", "trashed", 2),
        ("restore", "all", 3),
    ]:
        result = client.post(
            url, headers=headers(), json={"action": action, "expected_version": version}
        )
        assert result.status_code == 200 and result.json()["version"] == version + 1
        assert (
            client.get(f"{ROOT}/{kind}", headers=AUTH, params={"view": view}).json()["total"] == 1
        )


def test_validation_permissions_and_record_kind(client):
    assert client.get(f"{ROOT}/tasks").status_code == 401
    for payload in [
        {"title": "   "},
        {"title": "X", "body": "x" * 2001},
        {"title": "X", "due_at": "2026-02-30T12:00"},
    ]:
        assert client.post(f"{ROOT}/tasks", headers=headers(), json=payload).status_code == 422
    assert client.post(f"{ROOT}/tasks", headers=AUTH, json={"title": "X"}).status_code == 422
    note = create(client, kind="notes")
    assert client.get(f"{ROOT}/tasks/{note['id']}", headers=AUTH).status_code == 404
