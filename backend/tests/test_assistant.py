"""Offline coverage of the integrated M5–M10 core."""

import time
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.gateway import ProviderFailure

TOKEN = "assistant-test-" + "x" * 32
AUTH = {"Authorization": "Bearer " + TOKEN}
ROOT = "/api/v1/assistant"


def client(tmp_path):
    cfg = Settings(
        _env_file=None,
        api_token=TOKEN,
        llm_api_key="fake-provider-key",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        max_parallel_jobs=1,
    )
    return TestClient(create_app(cfg), base_url="http://localhost")


def post(c, path, data, status=200):
    r = c.post(path, json=data, headers={**AUTH, "Idempotency-Key": str(uuid4())})
    assert r.status_code == status, r.text
    return r.json()


def get(c, path):
    r = c.get(path, headers=AUTH)
    assert r.status_code == 200, r.text
    return r.json()


def wait(c, id):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        result = get(c, f"/api/v1/jobs/{id}")
        if result["state"] in ("succeeded", "dead", "cancelled"):
            return result
        time.sleep(0.1)
    raise AssertionError(result)


def test_gateway_retry_fallback_cost_and_redaction(tmp_path, monkeypatch):
    calls = []

    def mock(_config, model, messages, _timeout):
        calls.append(model["name"])
        assert "fake-provider-key" not in str(messages)
        assert "alice@example.com" not in str(messages)
        if model["name"] == "first":
            raise ProviderFailure("timeout", True)
        return "Fallback reply.", 10, 20

    monkeypatch.setattr("app.services.gateway.invoke_provider", mock)
    with client(tmp_path) as c:
        assert c.get(ROOT + "/models").status_code == 401
        for name in ["first", "second"]:
            post(
                c,
                ROOT + "/models",
                {
                    "name": name,
                    "provider": "openai",
                    "model": name,
                    "input_price": 1000000,
                    "output_price": 2000000,
                },
            )
        post(c, ROOT + "/models/settings", {"default": "unknown"}, 422)
        post(
            c, ROOT + "/models/settings", {"default": "first", "fallbacks": ["second"], "delay": 0}
        )
        job = post(
            c,
            "/api/v1/chat/send",
            {"text": "alice@example.com fake-provider-key", "assistant": "general"},
            201,
        )
        result = wait(c, job["id"])
        assert result["state"] == "succeeded", result
        assert result["output"] == "Fallback reply."
        assert calls == ["first", "first", "second"]
        usage = get(c, ROOT + "/usage")
        assert usage["total_picos"] == 50000000
        assert len(usage["items"]) == 3
        assert "fake-provider-key" not in str(usage)


def test_knowledge_revoke_and_incremental(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "alpha.txt").write_text("The Alpha project budget is USD 100000.", encoding="utf8")
    # Database directory must be separate from permitted workspace.
    dbdir = tmp_path / "state"
    dbdir.mkdir()
    with client(dbdir) as c:
        grant = post(c, "/api/v1/files/folders", {"label": "Research", "path": str(folder)}, 201)
        for _ in range(2):
            j = post(c, ROOT + "/knowledge/index", {"grant_id": grant["id"]})
            result = wait(c, j["id"])
            assert result["state"] == "succeeded", result
        assert "1 unchanged" in result["output"]
        answer = post(c, ROOT + "/knowledge/ask", {"text": "Alpha budget"})
        assert answer["found"] and answer["sources"][0]["path"] == "alpha.txt"
        post(c, "/api/v1/files/folders/" + str(grant["id"]) + "/revoke", {"expected_version": 1})
        assert not post(c, ROOT + "/knowledge/ask", {"text": "Alpha budget"})["found"]


def test_approval_dry_run_and_idempotent_apply(tmp_path):
    with client(tmp_path) as c:
        post(c, ROOT + "/rules", {"dry_run": True})
        item = post(c, ROOT + "/approvals", {"title": "Preview"})
        assert item["state"] == "preview"
        assert get(c, "/api/v1/workspace/tasks")["total"] == 0
        post(c, ROOT + "/rules", {"dry_run": False})
        item = post(c, ROOT + "/approvals", {"title": "Approved task"})
        assert item["state"] == "pending"
        for _ in range(2):
            result = post(c, ROOT + "/approvals/" + item["name"], {"approve": True})
            assert result["record_id"]
        assert get(c, "/api/v1/workspace/tasks")["total"] == 1
        assert get(c, ROOT + "/audit")["valid"]


def test_workflow_simulate_presentation_memory(tmp_path):
    with client(tmp_path) as c:
        draft = {
            "title": "Routine",
            "steps": [
                {"kind": "text", "value": "first"},
                {"kind": "task", "value": "Review report"},
            ],
        }
        assert post(c, ROOT + "/workflows", draft)["version"] == 1
        post(c, ROOT + "/workflows", draft, 409)
        run = post(c, ROOT + "/runs", {"kind": "workflow", "text": "Routine", "simulate": True})
        result = wait(c, run["id"])
        assert result["state"] == "succeeded", result
        assert "preview" in result["output"]
        assert get(c, "/api/v1/workspace/tasks")["total"] == 0
        run = post(c, ROOT + "/runs", {"kind": "presentation", "text": "<script>alert(1)</script>"})
        result = wait(c, run["id"])
        assert result["state"] == "succeeded", result
        assert "<script>" not in result["output"] and "&lt;script&gt;" in result["output"]
        memory = post(
            c,
            ROOT + "/memory",
            {"title": "Style", "fact": "Short answers", "source": "User stated", "confidence": 1},
        )
        assert get(c, ROOT + "/memory")["total"] == 1
        post(c, ROOT + "/memory/" + str(memory["id"]) + "/delete", {})
        assert get(c, ROOT + "/memory")["total"] == 0


def test_event_approval_gate_and_primary_erase(tmp_path):
    with client(tmp_path) as c:
        event = post(
            c,
            ROOT + "/approvals/event",
            {
                "title": "Planning meeting",
                "start_local": "2026-12-29T10:00",
                "end_local": "2026-12-29T11:00",
                "timezone": "Asia/Kolkata",
            },
        )
        result = post(c, ROOT + "/approvals/" + event["name"], {"approve": True})
        assert result["state"] == "approved" and result["record_id"]
        post(
            c,
            ROOT + "/workflows",
            {
                "title": "Gated",
                "steps": [
                    {"kind": "approval", "value": "Proceed?"},
                    {"kind": "task", "value": "Next step"},
                ],
            },
        )
        job = post(c, ROOT + "/runs", {"kind": "workflow", "text": "Gated"})
        assert wait(c, job["id"])["state"] == "cancelled"
        item = next(a for a in get(c, ROOT + "/approvals")["items"] if a.get("action") == "gate")
        post(c, ROOT + "/approvals/" + item["name"], {"approve": True})
        post(c, f"/api/v1/jobs/{job['id']}/action", {"action": "retry"})
        assert wait(c, job["id"])["state"] == "succeeded"
        assert any(a["title"] == "Next step" for a in get(c, ROOT + "/approvals")["items"])
        post(c, ROOT + "/privacy/erase", {"confirmation": "wrong"}, 422)
        result = post(c, ROOT + "/privacy/erase", {"confirmation": "ERASE LOCAL DATA"})
        assert result["verified_empty"]
        assert get(c, ROOT + "/approvals")["items"] == []


def test_all_models_fail_and_price_warning(tmp_path, monkeypatch):
    def mock(*args):
        raise ProviderFailure("rate_limit", True)

    monkeypatch.setattr("app.services.gateway.invoke_provider", mock)
    with client(tmp_path) as c:
        for name, price in [("cheap", 1000000), ("costly", 4000000)]:
            post(
                c,
                ROOT + "/models",
                {
                    "name": name,
                    "provider": "openai",
                    "model": name,
                    "input_price": price,
                    "output_price": price,
                },
            )
        post(c, ROOT + "/models/settings", {"default": "cheap", "retries": 0, "delay": 0})
        post(c, ROOT + "/models/settings", {"default": "costly", "retries": 0, "delay": 0}, 409)
        post(
            c,
            ROOT + "/models/settings",
            {"default": "costly", "retries": 0, "delay": 0, "confirm_expensive": True},
        )
        job = post(c, "/api/v1/chat/send", {"text": "Hello", "assistant": "general"}, 201)
        result = wait(c, job["id"])
        assert result["state"] == "dead" and "All models failed" in result["error"]
