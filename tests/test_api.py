from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

import app.main as main
from app import store
from struk.routing import TriageResult, TriageVerdict
from struk.runtime import PhaseCost, Turn


def _fake_turn(**overrides) -> Turn:
    base = dict(
        reply="Order 1042 was delivered on 2026-12-10.",
        tenant="retail",
        status="ROUTED",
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
            "tool_calls": 1,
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
    base.update(overrides)
    return Turn(**base)


def _triage(status: str = "ok", intent: str = "order_status") -> TriageResult:
    return TriageResult(
        status=status,
        verdict=TriageVerdict(
            intent=intent, confidence=0.9, sensitive=intent == "refund_request", reason="test"
        ),
        model="triage-test",
        latency_ms=10,
    )


def _client(tmp_path: Path, monkeypatch, account: dict | None = None) -> TestClient:
    settings = replace(
        main.settings,
        data_dir=tmp_path,
        db_path=tmp_path / "struk.db",
        receipt_keys_dir=tmp_path / "keys",
        receipt_manifest=tmp_path / "keys.json",
    )
    monkeypatch.setattr(main, "settings", settings)
    monkeypatch.setattr(main, "classify", lambda **kwargs: _triage())
    store.init_db(settings.db_path)
    if account is None:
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
    assert health["signing"]["algorithms"] == ["Ed25519", "ML-DSA-65"]
    config = client.get("/api/config").json()
    assert config["default_tenant"] == "retail"
    assert {tenant["id"] for tenant in config["tenants"]} == {"retail", "cortensor"}


def test_chat_creates_signed_receipt_and_usage(tmp_path: Path, monkeypatch) -> None:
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
    assert payload["integrity"]["status"] == "signed"

    verified = client.get(f"/api/receipts/{data['receipt_id']}/verify")
    assert verified.status_code == 200
    assert verified.json()["ok"] is True

    # Re-posting the receipt to /api/verify works; a tampered copy fails.
    posted = client.post("/api/verify", json={"receipt": payload}).json()
    assert posted["ok"] is True
    tampered = json.loads(json.dumps(payload))
    tampered["status"] = "ESCALATED"
    assert client.post("/api/verify", json={"receipt": tampered}).json()["ok"] is False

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
    assert "provider timeout" in data["reply"]
    assert data["receipt_id"].startswith("rcpt_")
    # A held turn is never cached.
    assert store.get_cache_entry(
        main.settings.db_path,
        account_id=store.get_account_by_google_sub(main.settings.db_path, "google-test")["id"],
        tenant="retail",
        question="hello",
    ) is None


def test_triage_hold_never_calls_runtime(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(
        main,
        "classify",
        lambda **kwargs: TriageResult(
            status="low_confidence",
            verdict=None,
            model="triage-test",
            latency_ms=5,
            reason="confidence 0.20 is below 0.55",
        ),
    )
    seen: dict = {}

    def run(**kwargs):
        seen.update(kwargs)
        return _fake_turn(
            reply="held for a human",
            status="HELD",
            decision={"triage_status": "low_confidence", "route": "hold", "intent": "unknown"},
        )

    monkeypatch.setattr(main, "run_turn", run)
    response = client.post("/api/chat", json={"message": "do my taxes"})
    data = response.json()
    assert data["status"] == "HELD"
    assert seen["triage"].status == "low_confidence"
    assert data["decision"]["triage_status"] == "low_confidence"
    receipt = client.get(f"/api/receipts/{data['receipt_id']}").json()
    assert receipt["decision"]["triage_status"] == "low_confidence"
    assert receipt["integrity"]["status"] == "signed"


def test_exact_cache_hit_skips_model_and_survives_restart(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    calls = {"n": 0}

    def run(**kwargs):
        calls["n"] += 1
        return _fake_turn()

    monkeypatch.setattr(main, "run_turn", run)
    first = client.post("/api/chat", json={"message": "Where is order 1042?"}).json()
    second = client.post("/api/chat", json={"message": "  where is   ORDER 1042? "}).json()
    assert calls["n"] == 1
    assert second["status"] == "CACHE_HIT"
    assert second["reply"] == first["reply"]
    assert second["cost"] == 0.0
    assert second["cache"]["of_receipt_id"] == first["receipt_id"]
    assert second["receipt_id"] != first["receipt_id"]

    # A fresh client against the same SQLite file still hits the persistent cache.
    client2 = _client(tmp_path, monkeypatch)
    third = client2.post("/api/chat", json={"message": "Where is order 1042?"}).json()
    assert calls["n"] == 1
    assert third["status"] == "CACHE_HIT"
    assert third["cache"]["of_receipt_id"] == first["receipt_id"]

    # Same question in a different tenant is not a cache hit.
    monkeypatch.setattr(main, "run_turn", lambda **kwargs: _fake_turn(tenant="cortensor"))
    fourth = client2.post(
        "/api/chat", json={"message": "Where is order 1042?", "tenant": "cortensor"}
    ).json()
    assert fourth["status"] == "ROUTED"
    assert calls["n"] == 1


def test_cache_is_scoped_per_account(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "run_turn", lambda **kwargs: _fake_turn())
    client.post("/api/chat", json={"message": "Where is order 1042?"})

    other = store.upsert_account(
        main.settings.db_path,
        google_sub="google-other",
        email="other@example.com",
        name="Other",
        picture=None,
        consent=True,
        age_confirmed=True,
    )
    client2 = _client(tmp_path, monkeypatch, account=other)
    second = client2.post("/api/chat", json={"message": "Where is order 1042?"}).json()
    assert second["status"] == "ROUTED"


def test_approval_flow_is_bound_idempotent_and_signed(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    approval = {
        "tool_name": "issue_refund",
        "args": {"order_id": "1042", "amount": 84.5, "reason": "arrived damaged"},
        "sdk_approval_id": "call_test_1",
        "invocation_hash": "b" * 64,
    }

    def propose(**kwargs):
        return _fake_turn(
            reply="Refund requires approval.",
            status="APPROVAL_REQUIRED",
            approval=approval,
        )

    monkeypatch.setattr(main, "run_turn", propose)
    proposed = client.post(
        "/api/chat",
        json={"message": "Please refund order 1042 for $84.50 because it arrived damaged."},
    ).json()
    assert proposed["status"] == "APPROVAL_REQUIRED"
    approval_id = proposed["approval"]["id"]
    assert approval_id.startswith("apr_")
    assert len(client.get("/api/approvals").json()["approvals"]) == 1

    # Pending approval is not cached and cannot be approved by another account.
    other = {"id": "someone-else", "email": "x@example.com"}
    client.app.dependency_overrides[main.require_account] = lambda: other
    assert client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).status_code == 404
    client.app.dependency_overrides[main.require_account] = lambda: store.get_account_by_google_sub(
        main.settings.db_path, "google-test"
    )

    decided = client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).json()
    assert decided["ok"] is True
    assert decided["result"]["status"] == "issued"
    assert decided["result"]["amount"] == "84.50"
    assert decided["result"]["order_id"] == "1042"
    refund_id = decided["result"]["refund_id"]

    replay = client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).json()
    assert replay["ok"] is True
    assert replay["result"]["refund_id"] == refund_id
    assert replay["receipt_id"] == decided["receipt_id"]
    assert client.get("/api/approvals").json()["approvals"] == []

    action_receipt = client.get(f"/api/receipts/{decided['receipt_id']}").json()
    assert action_receipt["kind"] == "action"
    assert action_receipt["status"] == "APPROVED"
    assert action_receipt["integrity"]["status"] == "signed"
    assert client.get(f"/api/receipts/{decided['receipt_id']}/verify").json()["ok"] is True

    # A second chat turn does not re-propose the same approval; fixture is intact.
    conn = store.connect(main.settings.db_path)
    try:
        rows = conn.execute("SELECT COUNT(*) AS n FROM refunds").fetchone()
        assert rows["n"] == 1
    finally:
        conn.close()


def test_denied_approval_executes_nothing(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    approval = {
        "tool_name": "issue_refund",
        "args": {"order_id": "1042", "amount": 84.5, "reason": "changed mind"},
        "sdk_approval_id": "call_test_2",
        "invocation_hash": "c" * 64,
    }
    monkeypatch.setattr(
        main,
        "run_turn",
        lambda **kwargs: _fake_turn(status="APPROVAL_REQUIRED", approval=approval),
    )
    proposed = client.post("/api/chat", json={"message": "refund please"}).json()
    approval_id = proposed["approval"]["id"]
    denied = client.post(f"/api/approvals/{approval_id}", json={"decision": "deny"}).json()
    assert denied["ok"] is False
    assert denied["status"] == "denied"
    assert "refund_id" not in (denied["result"] or {})

    # A later approve cannot flip a denied approval.
    again = client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).json()
    assert again["ok"] is False
    assert again["status"] == "denied"
    receipt = client.get(f"/api/receipts/{denied['receipt_id']}").json()
    assert receipt["status"] == "DENIED"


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
    assert client.get(f"/api/receipts/{receipt_id}/verify").status_code == 404


def test_legal_pages_and_account_delete(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    for page in ("terms", "privacy", "cookies"):
        response = client.get(f"/legal/{page}")
        assert response.status_code == 200
        assert "Struk" in response.text
    assert client.get("/legal/nope").status_code == 404
    font = client.get("/fonts/ibm-plex-mono-400.woff2")
    assert font.status_code == 200
    assert font.headers["content-type"].startswith("font/woff2")
    assert client.get("/fonts/does-not-exist.woff2").status_code == 404
    account_id = store.get_account_by_google_sub(main.settings.db_path, "google-test")["id"]
    monkeypatch.setattr(main, "run_turn", lambda **kwargs: _fake_turn())
    chat = client.post("/api/chat", json={"message": "hello"}).json()
    assert chat["receipt_id"]
    assert client.delete("/api/account").json()["deleted"] is True
    assert store.get_account(main.settings.db_path, account_id) is None
    assert store.get_receipt(
        main.settings.db_path, account_id=account_id, receipt_id=chat["receipt_id"]
    ) is None


def test_auth_verify_requires_consent_for_new_account(tmp_path: Path, monkeypatch) -> None:
    settings = replace(
        main.settings,
        data_dir=tmp_path,
        db_path=tmp_path / "struk.db",
        receipt_keys_dir=tmp_path / "keys",
        receipt_manifest=tmp_path / "keys.json",
    )
    monkeypatch.setattr(main, "settings", settings)
    store.init_db(settings.db_path)
    monkeypatch.setattr(
        main,
        "verify_google_credential",
        lambda credential, client_id: {
            "sub": "google-new",
            "email": "new@example.com",
            "name": "New",
            "email_verified": True,
        },
    )
    main.app.dependency_overrides.pop(main.require_account, None)
    client = TestClient(main.app)
    denied = client.post(
        "/api/auth/verify",
        json={"credential": "x" * 20, "consent": False, "age_confirmed": False},
    )
    assert denied.status_code == 403
    created = client.post(
        "/api/auth/verify",
        json={"credential": "x" * 20, "consent": True, "age_confirmed": True},
    )
    assert created.status_code == 200, created.text
    payload = created.json()
    assert payload["verified"] is True and payload["consent"] is True
    assert store.get_account_by_google_sub(settings.db_path, "google-new") is not None
