from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

TOKEN = "test-only-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
EVENTS = "/api/v1/calendar/events"
FILES = "/api/v1/files/folders"


def key():
    return {**AUTH, "Idempotency-Key": str(uuid4())}


def settings(tmp_path, **kwargs):
    return Settings(
        _env_file=None,
        api_token=TOKEN,
        database_url=f"sqlite:///{tmp_path / 'db' / 'test.db'}",
        **kwargs,
    )


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(settings(tmp_path)), base_url="http://localhost") as client:
        yield client


def draft(**kwargs):
    return {
        "title": "Weekly sync",
        "start_local": "2026-03-02T09:00",
        "end_local": "2026-03-02T10:00",
        "timezone": "America/New_York",
        "recurrence": "FREQ=WEEKLY;BYDAY=MO",
        **kwargs,
    }


def create(client, payload=None, headers=None):
    response = client.post(EVENTS, headers=headers or key(), json=payload or draft())
    assert response.status_code == 201, response.text
    return response.json()


def list_events(client, start="2026-03-01T00:00:00Z", end="2026-04-01T00:00:00Z"):
    result = client.get(EVENTS, headers=AUTH, params={"start": start, "end": end})
    assert result.status_code == 200, result.text
    return result.json()["items"]


def test_weekly_dst_and_overnight(client):
    create(client)
    create(
        client,
        draft(
            title="Overnight flight",
            start_local="2026-03-06T23:30",
            end_local="2026-03-07T06:10",
            timezone="Asia/Kolkata",
            end_timezone="Europe/Zurich",
            recurrence=None,
        ),
    )
    items = list_events(client)
    sync = [e for e in items if e["title"] == "Weekly sync"]
    assert len(sync) == 5
    assert sync[0]["start"] == "2026-03-02T09:00:00-05:00"
    assert sync[1]["start"] == "2026-03-09T09:00:00-04:00"
    flight = next(e for e in items if e["title"] == "Overnight flight")
    assert flight["end_timezone"] == "Europe/Zurich"
    assert flight["end"].startswith("2026-03-07T06:10")


def test_dst_gap_and_ambiguous_fold(client):
    gap = client.post(
        EVENTS,
        headers=key(),
        json=draft(start_local="2026-03-08T02:30", end_local="2026-03-08T04:00", recurrence=None),
    )
    assert gap.status_code == 422 and gap.json()["error"]["code"] == "NONEXISTENT_TIME"
    one = create(
        client,
        draft(
            start_local="2026-11-01T01:30",
            end_local="2026-11-01T02:30",
            recurrence=None,
            start_fold=0,
        ),
    )
    two = create(
        client,
        draft(
            start_local="2026-11-01T01:30",
            end_local="2026-11-01T02:30",
            recurrence=None,
            start_fold=1,
        ),
    )
    assert datetime.fromisoformat(two["data"]["start"]).astimezone(UTC) - datetime.fromisoformat(
        one["data"]["start"]
    ).astimezone(UTC) == __import__("datetime").timedelta(hours=1)


def test_edit_one_split_and_idempotency(client):
    key1 = key()
    series = create(client, headers=key1)
    assert create(client, headers=key1) == series
    original = list_events(client)[1]["original"]
    result = client.patch(
        f"{EVENTS}/{series['id']}",
        headers=key(),
        json={
            "expected_version": 1,
            "scope": "one",
            "original": original,
            "draft": draft(
                title="Moved sync", start_local="2026-03-10T10:00", end_local="2026-03-10T11:00"
            ),
        },
    )
    assert result.status_code == 200, result.text
    items = list_events(client)
    moved = next(e for e in items if e["title"] == "Moved sync")
    assert (
        moved["exception"]
        and moved["original"] == original
        and moved["start"].startswith("2026-03-10")
    )
    target = next(e for e in items if e["start"].startswith("2026-03-16"))
    split_key = key()
    payload = {
        "expected_version": 2,
        "scope": "following",
        "original": target["original"],
        "draft": draft(
            title="New series", start_local="2026-03-16T11:00", end_local="2026-03-16T12:00"
        ),
    }
    split = client.patch(f"{EVENTS}/{series['id']}", headers=split_key, json=payload)
    assert split.status_code == 200, split.text
    replay = client.patch(f"{EVENTS}/{series['id']}", headers=split_key, json=payload)
    assert replay.json() == split.json()
    result = list_events(client)
    assert len(result) == 5 and sum(e["title"] == "New series" for e in result) == 3
    assert any(e["title"] == "Moved sync" for e in result)
    stale = client.patch(f"{EVENTS}/{series['id']}", headers=key(), json=payload)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_clashes_and_phrase(client):
    create(client, draft(recurrence=None))
    create(
        client,
        draft(
            title="Overlap",
            start_local="2026-03-02T09:30",
            end_local="2026-03-02T10:30",
            recurrence=None,
        ),
    )
    create(
        client,
        draft(
            title="Touches",
            start_local="2026-03-02T10:30",
            end_local="2026-03-02T11:30",
            recurrence=None,
        ),
    )
    items = list_events(client)
    assert [e["clash"] for e in items] == [True, True, False]
    res = client.post(
        "/api/v1/calendar/parse-date",
        headers=AUTH,
        json={
            "phrase": "next Friday 5pm",
            "timezone": "Asia/Kolkata",
            "reference": "2026-03-02T12:00:00Z",
        },
    )
    assert res.status_code == 200 and res.json()["local"] == "2026-03-06T17:00"


def test_event_and_task_change_hooks_and_versions(client):
    event = create(client)
    client.patch(
        f"{EVENTS}/{event['id']}",
        headers=key(),
        json={"draft": draft(title="Edited"), "expected_version": 1, "scope": "all"},
    )
    task = client.post("/api/v1/workspace/tasks", headers=key(), json={"title": "Task"}).json()
    client.patch(
        f"/api/workspace/tasks/{task['id']}",
        headers=key(),
        json={"title": "Task", "status": "done", "expected_version": 1},
    )
    result = client.get("/api/v1/changes", headers=AUTH).json()
    assert [(r["kind"], r["version"]) for r in result["items"]] == [
        ("events", 1),
        ("events", 2),
        ("tasks", 1),
        ("tasks", 2),
    ]
    assert (
        client.get("/api/v1/changes", headers=AUTH, params={"after": result["next"]}).json()[
            "items"
        ]
        == []
    )
    assert client.get("/api/health", headers=AUTH).status_code == 200
    assert client.get("/api/v1/health", headers=AUTH).status_code == 200
    assert client.get(EVENTS).status_code == 401
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert (
        EVENTS in spec["paths"]
        and "/api/v1/workspace/tasks" not in spec["paths"]
        and "/api/v1/workspace/{kind}" in spec["paths"]
    )


def test_calendar_concurrent_update(client):
    event = create(client)

    def write(title):
        return client.patch(
            f"{EVENTS}/{event['id']}",
            headers=key(),
            json={"draft": draft(title=title), "expected_version": 1, "scope": "all"},
        ).status_code

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(write, ["A", "B"])) == [200, 409]


def test_files_grant_traversal_revoke(client, tmp_path):
    root = tmp_path / "workspace"
    outside = tmp_path / "workspace-old"
    root.mkdir()
    outside.mkdir()
    (root / "note café.txt").write_text("Fictional local content", encoding="utf-8")
    (root / ".env").write_text("secret", encoding="utf-8")
    (outside / "private.txt").write_text("Outside", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    (root / "linked.txt").symlink_to(outside / "private.txt")
    h = key()
    payload = {"label": "Demo work", "path": str(root)}
    response = client.post(FILES, headers=h, json=payload)
    assert response.status_code == 201, response.text
    grant = response.json()
    assert client.post(FILES, headers=h, json=payload).json() == grant
    base = f"{FILES}/{grant['id']}"
    listed = client.get(base + "/entries", headers=AUTH).json()
    assert {e["name"] for e in listed["items"]} == {"note café.txt", "sub"}
    preview = client.get(base + "/preview", headers=AUTH, params={"path": "note café.txt"})
    assert preview.json()["content"] == "Fictional local content"
    for path in [
        "../workspace-old/private.txt",
        "/etc/passwd",
        "link/private.txt",
        "linked.txt",
        "sub/../../workspace-old/private.txt",
        "C:\\private.txt",
        ".env",
    ]:
        result = client.get(
            base + "/entries" if path == "/etc/passwd" or path == ".env" else base + "/preview",
            headers=AUTH,
            params={"path": path},
        )
        assert result.status_code == 403, (path, result.text)
    assert client.get(FILES).status_code == 401
    revoke_key = key()
    revoke = client.post(base + "/revoke", headers=revoke_key, json={"expected_version": 1})
    assert revoke.status_code == 200
    assert (
        client.post(base + "/revoke", headers=revoke_key, json={"expected_version": 1}).json()
        == revoke.json()
    )
    assert client.get(base + "/entries", headers=AUTH).status_code == 403
    assert client.post(FILES, headers=h, json=payload).status_code == 410
    assert (root / "note café.txt").exists()


def test_request_limits(tmp_path):
    with TestClient(
        create_app(settings(tmp_path, api_rate_limit=3, api_max_body_bytes=1024)),
        base_url="http://localhost",
    ) as client:
        large = client.post(EVENTS, headers=key(), json=draft(description="x" * 1500))
        assert large.status_code == 413
        assert client.get("/api/v1/health", headers=AUTH).status_code == 200
        assert client.get("/api/v1/health", headers=AUTH).status_code == 200
        rated = client.get("/api/v1/health", headers=AUTH)
        assert rated.status_code == 429 and rated.headers["retry-after"] == "60"


def test_skip_and_restore_occurrence_and_recurring_phrase(client):
    series = create(client)
    first = list_events(client)[0]
    url = f"{EVENTS}/{series['id']}/occurrence"
    action = {"expected_version": 1, "original": first["original"], "action": "skip"}
    h = key()
    result = client.post(url, headers=h, json=action)
    assert result.status_code == 200, result.text
    assert client.post(url, headers=h, json=action).json() == result.json()
    assert len(list_events(client)) == 4
    restored = client.post(
        url, headers=key(), json={**action, "expected_version": 2, "action": "restore"}
    )
    assert restored.status_code == 200
    assert len(list_events(client)) == 5
    parsed = client.post(
        "/api/v1/calendar/parse-date",
        headers=AUTH,
        json={
            "phrase": "every Monday 9am",
            "timezone": "Europe/Zurich",
            "reference": "2026-03-03T12:00:00Z",
        },
    )
    assert parsed.status_code == 200
    assert parsed.json()["recurrence"] == "FREQ=WEEKLY;BYDAY=MO"
    assert parsed.json()["local"] == "2026-03-09T09:00"


def test_reject_file_grant_private_and_root(client, tmp_path):
    for path in [str(tmp_path), str(tmp_path / "db"), "/"]:
        result = client.post(FILES, headers=key(), json={"label": "private", "path": path})
        assert result.status_code == 403, result.text


def test_edit_series_preserves_moved_exception(client):
    series = create(client)
    original = list_events(client)[1]["original"]
    path = f"{EVENTS}/{series['id']}"
    moved = client.patch(
        path,
        headers=key(),
        json={
            "expected_version": 1,
            "scope": "one",
            "original": original,
            "draft": draft(
                title="Preserved override",
                start_local="2026-03-10T10:00",
                end_local="2026-03-10T11:00",
            ),
        },
    )
    assert moved.status_code == 200
    changed = client.patch(
        path,
        headers=key(),
        json={
            "expected_version": 2,
            "scope": "all",
            "draft": draft(start_local="2026-03-02T11:00", end_local="2026-03-02T12:00"),
        },
    )
    assert changed.status_code == 200, changed.text
    items = list_events(client)
    exception = next(e for e in items if e["title"] == "Preserved override")
    assert exception["exception"] and exception["original"] != original
    assert exception["start"].startswith("2026-03-10T10:00")
    assert len(items) == 5
