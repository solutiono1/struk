from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

import app.main as main
from app import store
from struk.runtime import PhaseCost, Turn


def _fake_turn() -> Turn:
    return Turn(
        reply="Order 1042 was delivered on 2026-12-10.",
        tenant="retail",
        model="gemini-test",
        provider="openai",
        run_id="run-test",
        session_id="session-test",
        thread_id="thread-test",
        run_state="completed",
        stats={
            "input_tokens": 11051,
            "output_tokens": 104,
            "cache_read_tokens": 0,
            "llm_calls": 1,
            "tool_calls": 0,
            "duration_ms": 1000,
        },
        metadata={"model": "gemini-test"},
        phases=[
            PhaseCost(
                name="answer",
                model="gemini-test",
                input_tokens=11051,
                output_tokens=104,
                calls=1,
                cost_usd=None,
                cost_is_estimate=False,
            )
        ],
    )


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    settings = replace(
        main.settings,
        data_dir=tmp_path,
        db_path=tmp_path / "struk.db",
    )
    monkeypatch.setattr(main, "settings", settings)
    store.init_db(settings.db_path)
    account = store.upsert_account(
        settings.db_path,
        google_sub="google-test",
        email="test@example.com",
        name="Test",
        picture=None,
        consent=True,
        age_confirmed=True,
    )
    main.app.dependency_overrides[main.require_account] = lambda: account
    return TestClient(main.app)


def test_health_and_public_config(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    health = client.get("/api/health").json()
    assert health["ok"] is True
    assert health["runtime"] == "openminion"
    config = client.get("/api/config").json()
    assert config["default_tenant"] == "retail"
    assert {tenant["id"] for tenant in config["tenants"]} == {"retail", "cortensor"}


def test_chat_creates_receipt_and_usage(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "run_turn", lambda **kwargs: _fake_turn())
    response = client.post("/api/chat", json={"message": "Where is order 1042?"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "ROUTED"
    assert data["reply"].startswith("Order 1042")
    assert data["receipt_id"].startswith("rcpt_")
    assert data["input_tokens"] == 11051
    assert data["model"] == "gemini-test"

    receipt = client.get(f"/api/receipts/{data['receipt_id']}")
    assert receipt.status_code == 200
    payload = receipt.json()
    assert payload["run"]["run_id"] == "run-test"
    assert payload["usage"]["input_tokens"] == 11051
    assert payload["integrity"]["status"] == "unsigned"

    usage = client.get("/api/usage").json()
    assert usage["request_count"] == 1
    assert usage["input_tokens"] == 11051


def test_chat_hold_is_honest_when_runtime_fails(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)

    def fail(**kwargs):
        raise main.RuntimeFailure("provider timeout")

    monkeypatch.setattr(main, "run_turn", fail)
    response = client.post("/api/chat", json={"message": "hello"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "HELD"
    assert "provider timeout" in data["reason"]
    assert data["receipt_id"] is None


def test_unknown_receipt_is_404_for_other_account(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "run_turn", lambda **kwargs: _fake_turn())
    response = client.post("/api/chat", json={"message": "hello"})
    receipt_id = response.json()["receipt_id"]
    client.app.dependency_overrides[main.require_account] = lambda: {
        "id": "someone-else",
        "email": "other@example.com",
    }
    assert client.get(f"/api/receipts/{receipt_id}").status_code == 404
