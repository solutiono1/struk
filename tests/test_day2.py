from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from struk import routing, runtime, tools
from struk.grounding import Evidence, extract_tool_evidence, verify_reply
from struk.routing import TriageResult, TriageVerdict
from struk.settings import get_settings


def _settings(tmp_path: Path):
    return replace(
        get_settings(),
        data_dir=tmp_path,
        db_path=tmp_path / "struk.db",
        openminion_home=tmp_path / "om",
        openminion_data_root=tmp_path / "om",
        receipt_keys_dir=tmp_path / "keys",
        receipt_manifest=tmp_path / "keys.json",
    )


# ---------------------------------------------------------------- tools


def test_lookup_order_returns_observed_at_and_source() -> None:
    payload = tools.lookup_order("1042")
    assert payload["found"] is True
    assert payload["order"]["status"] == "delivered"
    assert payload["order"]["total"] == "84.50"
    assert payload["source"] == "demo_fixture"
    assert payload["observed_at"].endswith("+00:00")

    missing = tools.lookup_order("9999")
    assert missing["found"] is False
    assert "observed_at" in missing


def test_return_policy_tool_returns_policy_and_date_key() -> None:
    payload = tools.get_return_policy()
    assert "30 days" in payload["policy"]["policy"]
    assert payload["policy"]["returns_window_days"] == 30
    assert payload["observed_at"]


def test_issue_refund_tool_never_executes_in_loop() -> None:
    payload = tools.issue_refund("1042", 84.5, "damaged")
    assert payload["ok"] is False
    assert payload["error"] == "approval_required"


def test_issue_refund_impl_is_validated_and_idempotent(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    from app import store

    store.init_db(settings.db_path)
    account = store.upsert_account(
        settings.db_path, google_sub="g", email="a@example.com", name="A", picture=None
    )
    kwargs = dict(
        db_path=settings.db_path,
        account_id=account["id"],
        tenant="retail",
        approval_id="apr_x",
        order_id="1042",
        amount=84.5,
        reason="arrived damaged",
        idempotency_key="hash-1",
    )
    first = tools.issue_refund_impl(**kwargs)
    assert first["ok"] is True and first["status"] == "issued"
    assert first["amount"] == "84.50"
    second = tools.issue_refund_impl(**kwargs)
    assert second["refund_id"] == first["refund_id"]
    assert second["idempotent_replay"] is True

    for order_id, amount in (("9999", 10.0), ("1042", 90.0), ("3300", 5.0)):
        with pytest.raises(tools.RefundError):
            tools.issue_refund_impl(**{**kwargs, "order_id": order_id, "amount": amount, "idempotency_key": f"k-{order_id}-{amount}"})


def test_two_accounts_can_refund_same_order_and_args(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    from app import store

    store.init_db(settings.db_path)
    accounts = [
        store.upsert_account(
            settings.db_path,
            google_sub=f"g-{i}",
            email=f"a{i}@example.com",
            name=f"A{i}",
            picture=None,
        )
        for i in range(2)
    ]
    results = []
    for index, account in enumerate(accounts):
        results.append(
            tools.issue_refund_impl(
                db_path=settings.db_path,
                account_id=account["id"],
                tenant="retail",
                approval_id=f"apr_{index}",
                order_id="1042",
                amount=84.5,
                reason="arrived damaged",
                idempotency_key="same-invocation-hash",
            )
        )
    assert results[0]["refund_id"] != results[1]["refund_id"]
    assert results[0]["ok"] and results[1]["ok"]

    replay = tools.issue_refund_impl(
        db_path=settings.db_path,
        account_id=accounts[1]["id"],
        tenant="retail",
        approval_id="apr_retry",
        order_id="1042",
        amount=84.5,
        reason="arrived damaged",
        idempotency_key="same-invocation-hash",
    )
    assert replay["refund_id"] == results[1]["refund_id"]
    assert replay["idempotent_replay"] is True


def test_old_refunds_schema_is_migrated_per_account(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    from app import store

    db_path = settings.db_path
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE refunds (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            tenant TEXT NOT NULL,
            approval_id TEXT,
            order_id TEXT NOT NULL,
            amount TEXT NOT NULL,
            reason TEXT,
            idempotency_key TEXT NOT NULL UNIQUE,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.close()
    store.init_db(db_path)
    conn = sqlite3.connect(db_path)
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'refunds'"
    ).fetchone()[0]
    conn.close()
    assert "UNIQUE(account_id, idempotency_key)" in sql

    a1 = store.upsert_account(db_path, google_sub="g1", email="a1@e.com", name="A1", picture=None)
    a2 = store.upsert_account(db_path, google_sub="g2", email="a2@e.com", name="A2", picture=None)
    for account in (a1, a2):
        result = tools.issue_refund_impl(
            db_path=db_path,
            account_id=account["id"],
            tenant="retail",
            approval_id="apr",
            order_id="1042",
            amount=84.5,
            reason="damaged",
            idempotency_key="same-key",
        )
        assert result["ok"] is True


def test_cortensor_tools_fall_back_to_bundled_snapshot(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("struk.tools.cortensor._fetch_json", lambda url: (_ for _ in ()).throw(OSError("offline")))
    status = tools.check_network_status()
    assert status["source"] == "bundled_snapshot"
    assert status["health_source"] == "bundled_snapshot"
    assert status["captured_at"]
    assert status["errors"]
    catalog = tools.lookup_model_catalog()
    assert catalog["source"] == "bundled_snapshot"
    assert {model["alias"] for model in catalog["models"]} >= {"gemma4", "oss-20b", "qwen"}


def test_cortensor_live_source_is_labelled(monkeypatch) -> None:
    health = {
        "service": "cortensor-api-gateway",
        "environment": "prod",
        "status": "ok",
        "maintenance_mode": "off",
        "router_capacity": {"tracked_session_count": 3},
        "router_pools": ["gemma4"],
        "models": [{"alias": "gemma4", "session_count": 3, "capacity_state": "active_capacity"}],
    }
    stats = {
        "window": {"label": "Last 24 hours"},
        "summary": {"requests_total": 10, "requests_completed": 9, "requests_failed": 1, "success_rate": 0.9, "p50_latency_ms": 1500, "p95_latency_ms": 4000},
        "status": {"state": "ok", "headline": "Healthy"},
        "generated_at": "2026-12-17T00:00:00Z",
    }
    monkeypatch.setattr(
        "struk.tools.cortensor._fetch_json",
        lambda url: health if url.endswith("/health") else stats,
    )
    payload = tools.check_network_status()
    assert payload["source"] == "live"
    assert payload["stats"]["success_rate_pct"] == 90.0
    assert payload["stats"]["p50_latency_s"] == 1.5


# ---------------------------------------------------------------- grounding


def _evidence(payload: dict) -> Evidence:
    result = {
        "tool_name": "lookup_order",
        "call_id": "call_1",
        "ok": True,
        "source": "demo_fixture",
        "data": payload,
    }
    extracted = extract_tool_evidence({"tool_results": json.dumps([result])})
    assert len(extracted) == 1
    return extracted[0]


def test_extract_evidence_handles_dict_tool_data_and_sources() -> None:
    item = _evidence(
        {
            "order": {"order_id": "1042", "status": "delivered", "delivered_on": "2026-12-10"},
            "observed_at": "2026-12-17T00:00:00+00:00",
        }
    )
    assert item.tool_name == "lookup_order"
    assert item.ok is True
    assert item.source == "demo_fixture"
    assert item.observed_at == "2026-12-17T00:00:00+00:00"


def test_extract_evidence_handles_legacy_nested_json_string() -> None:
    result = {
        "tool_name": "lookup_order",
        "call_id": "call_2",
        "ok": True,
        "data": {
            "ok": True,
            "data": json.dumps(
                {"order": {"order_id": "1042"}, "observed_at": "2026-12-17T00:00:00+00:00", "source": "demo_fixture"}
            ),
        },
    }
    extracted = extract_tool_evidence({"tool_calls_cumulative": json.dumps([result])})
    assert extracted[0].source == "demo_fixture"
    assert extracted[0].observed_at == "2026-12-17T00:00:00+00:00"


def test_grounding_passes_supported_claims_and_fails_invented_ones() -> None:
    item = _evidence(
        {"order": {"order_id": "1042", "status": "delivered", "delivered_on": "2026-12-10", "total": "84.50"}, "observed_at": "2026-12-17T00:00:00+00:00"}
    )
    good = verify_reply("Order 1042 was delivered on 2026-12-10 for $84.50.", [item])
    assert good.status == "passed", good.as_dict()
    assert any(claim.kind == "date" and claim.supported for claim in good.claims)

    bad = verify_reply("Order 1042 was shipped on 2026-12-11.", [item])
    assert bad.status == "failed"
    unsupported = {claim.text for claim in bad.claims if not claim.supported}
    assert "shipped" in unsupported
    assert "20261211" in unsupported


def test_grounding_matches_iso_timestamp_date_and_time_parts() -> None:
    item = _evidence(
        {
            "source": "live",
            "observed_at": "2026-12-17T00:21:36.960107+00:00",
            "stats": {"success_rate_pct": 46.87, "headline": "Partial service disruption"},
        }
    )
    good = verify_reply(
        "Checked at 2026-12-17 00:21:36 UTC: the success rate is 46.87%.",
        [item],
    )
    assert good.status == "passed", good.as_dict()

    bad = verify_reply(
        "Checked at 2026-12-17 00:21:37 UTC: the success rate is 46.87%.",
        [item],
    )
    assert bad.status == "failed"
    assert "37" in {claim.text for claim in bad.claims if not claim.supported}


def test_grounding_fails_numbers_with_no_evidence() -> None:
    result = verify_reply("It was delivered on 2026-12-10.", [])
    assert result.status == "failed"
    assert result.evidence_count == 0


# ---------------------------------------------------------------- triage


def test_triage_validates_pydantic_schema_and_tenant_allowlist(monkeypatch) -> None:
    settings = replace(_settings(Path("/tmp/struk-test-routing")), triage_enabled=True)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": json.dumps({"intent": "order_status", "confidence": 0.91, "sensitive": False, "reason": "asks about order"})}}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 30},
            }

    monkeypatch.setattr(routing.httpx, "post", lambda *args, **kwargs: Response())
    ok = routing.classify(settings=settings, tenant="retail", message="Where is order 1042?")
    assert ok.status == "ok"
    assert ok.intent == "order_status"
    assert ok.input_tokens == 300
    assert ok.phase()["name"] == "triage"

    class WrongTenant(Response):
        def json(self):
            return {
                "choices": [{"message": {"content": json.dumps({"intent": "network_status", "confidence": 0.95, "sensitive": False, "reason": "x"})}}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 30},
            }

    monkeypatch.setattr(routing.httpx, "post", lambda *args, **kwargs: WrongTenant())
    bad = routing.classify(settings=settings, tenant="retail", message="network?")
    assert bad.status == "invalid"


def test_triage_unavailable_degrades_instead_of_blocking(monkeypatch) -> None:
    settings = replace(_settings(Path("/tmp/struk-test-routing")), triage_enabled=True)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def boom(*args, **kwargs):
        raise TimeoutError("provider timeout")

    monkeypatch.setattr(routing.httpx, "post", boom)
    result = routing.classify(settings=settings, tenant="retail", message="hi")
    assert result.status == "unavailable"
    assert result.degraded is True
    assert result.verdict is None


# ---------------------------------------------------------------- runtime short-circuit


def test_runtime_holds_without_agent_when_triage_low_confidence(tmp_path: Path, monkeypatch) -> None:
    settings = _settings(tmp_path)
    triage = TriageResult(
        status="low_confidence",
        verdict=TriageVerdict(intent="order_status", confidence=0.1, sensitive=False, reason="unsure"),
        model="triage-test",
        latency_ms=12,
        input_tokens=100,
        output_tokens=10,
        cost_usd=0.0001,
        cost_is_estimate=True,
    )

    class ExplodingAgent:
        def __init__(self, *args, **kwargs):
            raise AssertionError("Agent must not start for a low-confidence triage")

    monkeypatch.setattr(runtime, "Agent", ExplodingAgent)
    turn = runtime.run_turn(
        settings=settings,
        tenant="retail",
        message="hmm",
        session_id="s",
        account_id="a",
        triage=triage,
    )
    assert turn.status == "HELD"
    assert turn.decision["triage_status"] == "low_confidence"
    assert turn.phases and turn.phases[0].name == "triage"
    assert turn.input_tokens == 100
    assert "No action was taken" in turn.reply


def test_runtime_sensitive_triage_selects_strong_model(tmp_path: Path, monkeypatch) -> None:
    settings = replace(_settings(tmp_path), strong_model="strong-model")
    captured: dict = {}

    class FakeResult:
        text = '{"respond": {"answer": "Refund requires approval."}}'
        metadata = {"model": "brain-orchestrator"}
        stats = {"input_tokens": 10, "output_tokens": 5, "llm_calls": 1, "tool_calls": 0}
        run_id = "run"
        session_id = "s"
        thread_id = "t"
        run_state = "completed"
        raw = {}

    class FakeAgent:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, message, **kwargs):
            return FakeResult()

    monkeypatch.setattr(runtime, "Agent", FakeAgent)
    triage = TriageResult(
        status="ok",
        verdict=TriageVerdict(intent="order_status", confidence=0.9, sensitive=True, reason="sensitive"),
        model="triage-test",
        latency_ms=10,
    )
    turn = runtime.run_turn(
        settings=settings,
        tenant="retail",
        message="refund?",
        session_id="s",
        account_id="a",
        triage=triage,
    )
    assert captured["model"] == "strong-model"
    assert captured["tools"] == tools.RETAIL_TOOLS
    assert turn.status == "ESCALATED"
