from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import create_database
from app.main import create_app

TOKEN = "test-only-" + "x" * 32
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def config(path: Path, **kwargs):
    return Settings(_env_file=None, api_token=TOKEN, database_url=f"sqlite:///{path}", **kwargs)


@pytest.fixture
def client(tmp_path):
    with TestClient(
        create_app(config(tmp_path / "test.db")), base_url="http://localhost"
    ) as client:
        yield client


def test_authenticated_health(client):
    response = client.get("/api/health", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["llm_key_configured"] is False
    assert response.json()["request_timeout"] == 30
    assert len(response.headers["x-request-id"]) == 32
    assert response.headers["cache-control"] == "no-store"
    assert TOKEN not in response.text


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer incorrect"}])
def test_invalid_token(client, headers):
    response = client.get("/api/settings", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


def test_settings_persist_and_restart(tmp_path):
    configuration = config(tmp_path / "persist.db")
    with TestClient(create_app(configuration), base_url="http://localhost") as client:
        result = client.patch(
            "/api/settings", headers=HEADERS, json={"request_timeout": 45, "max_parallel_jobs": 7}
        )
        assert result.status_code == 200
        values = {row["key"]: row for row in result.json()["settings"]}
        assert values["request_timeout"]["value"] == 45
        assert values["request_timeout"]["active_value"] == 45
        assert values["max_parallel_jobs"]["restart_pending"]
        assert values["max_parallel_jobs"]["active_value"] == 4
    with TestClient(create_app(configuration), base_url="http://localhost") as client:
        values = {
            row["key"]: row
            for row in client.get("/api/settings", headers=HEADERS).json()["settings"]
        }
        assert values["max_parallel_jobs"]["value"] == 7
        assert values["max_parallel_jobs"]["active_value"] == 7
        assert not values["max_parallel_jobs"]["restart_pending"]


@pytest.mark.parametrize(
    "payload",
    [
        {"max_parallel_jobs": 17},
        {"request_timeout": 0},
        {"log_level": "invalid"},
        {"api_token": "secret"},
    ],
)
def test_invalid_settings_no_raw_input(client, payload):
    response = client.patch("/api/settings", headers=HEADERS, json=payload)
    assert response.status_code == 422
    assert "VALIDATION_ERROR" in response.text
    assert "secret" not in response.text
    assert client.get("/api/health", headers=HEADERS).json()["request_timeout"] == 30


def test_environment_override_is_read_only(tmp_path):
    with TestClient(
        create_app(config(tmp_path / "override.db", request_timeout=20)),
        base_url="http://localhost",
    ) as client:
        values = {
            row["key"]: row
            for row in client.get("/api/settings", headers=HEADERS).json()["settings"]
        }
        assert values["request_timeout"]["value"] == 20
        assert not values["request_timeout"]["editable"]
        result = client.patch(
            "/api/settings", headers=HEADERS, json={"request_timeout": 45, "log_level": "ERROR"}
        )
        assert result.status_code == 409
        values = {
            row["key"]: row
            for row in client.get("/api/settings", headers=HEADERS).json()["settings"]
        }
        assert values["log_level"]["value"] == "INFO"


def test_cors_allows_only_configured_origin(client):
    headers = {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization",
    }
    response = client.options("/api/health", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    response = client.options(
        "/api/health", headers={**headers, "Origin": "https://outside.example"}
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_host_header_rejected(client):
    assert (
        client.get("/api/health", headers={**HEADERS, "Host": "outside.example"}).status_code == 400
    )


def test_sqlite_foreign_keys_and_timeout():
    engine = create_database("sqlite:///:memory:")
    try:
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
            assert connection.execute(text("PRAGMA busy_timeout")).scalar() == 5000
    finally:
        engine.dispose()


def test_configured_key_not_exposed(tmp_path):
    with TestClient(
        create_app(config(tmp_path / "key.db", llm_api_key="test-key-not-for-output")),
        base_url="http://localhost",
    ) as client:
        response = client.get("/api/health", headers=HEADERS)
        assert response.json()["llm_key_configured"]
        assert "test-key-not-for-output" not in response.text


def test_request_logs_do_not_include_secret_or_query(client, caplog):
    with caplog.at_level("INFO", logger="lumi"):
        response = client.get("/api/health?secret=private-query-value", headers=HEADERS)
    assert response.status_code == 200
    assert TOKEN not in caplog.text
    assert "private-query-value" not in caplog.text
    assert "/api/health" in caplog.text
