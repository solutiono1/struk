#!/usr/bin/env python
"""Day 2 live smoke: retail tools, approval gate, cache, Cortensor, verification.

Runs through the real FastAPI routes and the real OpenMinion runtime using the
model provider from the environment. Requires SESSION_SECRET + GEMINI_API_KEY and
for reproducible evidence a fresh STRUK_DATA_DIR / OPENMINION_HOME. It mints a
session cookie exactly like the server does after a Google sign-in; there is no
bypass in app code.

Usage:
  python scripts/smoke_day2_live.py [--out docs/evidence/day2]
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import app.main as main  # noqa: E402
from app.auth import SESSION_COOKIE, create_session_token  # noqa: E402
from app.store import init_db, upsert_account  # noqa: E402


def _summary(data: dict[str, Any]) -> dict[str, Any]:
    receipt = data.get("receipt_id") or ""
    return {
        "status": data.get("status"),
        "reply": data.get("reply"),
        "model": data.get("model"),
        "tenant": data.get("tenant"),
        "receipt_id": receipt,
        "input_tokens": data.get("input_tokens"),
        "output_tokens": data.get("output_tokens"),
        "llm_calls": data.get("llm_calls"),
        "tool_calls": data.get("tool_calls"),
        "phases": [
            {k: phase.get(k) for k in ("name", "model", "input_tokens", "output_tokens", "calls", "status")}
            for phase in data.get("phases", [])
        ],
        "evidence_tools": [item.get("tool_name") for item in data.get("evidence", [])],
        "evidence_sources": [item.get("source") for item in data.get("evidence", [])],
        "grounding": {
            "status": (data.get("grounding") or {}).get("status"),
            "claims": [
                {"text": claim.get("text"), "kind": claim.get("kind"), "supported": claim.get("supported")}
                for claim in (data.get("grounding") or {}).get("claims", [])
            ],
            "evidence_count": (data.get("grounding") or {}).get("evidence_count"),
            "reason": (data.get("grounding") or {}).get("reason"),
        },
        "decision": data.get("decision"),
        "approval": data.get("approval"),
        "cache": data.get("cache"),
        "cost": data.get("cost"),
        "reason": data.get("reason"),
    }


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "day2"))
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    secret = (os.environ.get("SESSION_SECRET") or "").strip()
    if not secret:
        print("SESSION_SECRET is required", file=sys.stderr)
        return 2
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        print("GEMINI_API_KEY is required", file=sys.stderr)
        return 2

    init_db(main.settings.db_path)
    account = upsert_account(
        main.settings.db_path,
        google_sub="local-smoke-day2",
        email="smoke@struk.local",
        name="Smoke",
        picture=None,
        consent=True,
        age_confirmed=True,
    )
    client = TestClient(main.app)
    client.cookies.set(SESSION_COOKIE, create_session_token(account["id"], secret))

    report: dict[str, Any] = {"steps": {}, "checks": {}, "attempts": {}}
    ok = True

    attempts_log: dict[str, list[str]] = {}

    def chat(message: str, tenant: str = "retail", *, key: str = "", attempts: int = 4) -> dict[str, Any]:
        last: dict[str, Any] = {}
        for attempt in range(attempts):
            response = client.post("/api/chat", json={"message": message, "tenant": tenant})
            if response.status_code != 200:
                raise RuntimeError(f"chat {response.status_code}: {response.text[:500]}")
            last = response.json()
            if key:
                attempts_log.setdefault(key, []).append(str(last.get("status")))
            reason = str(last.get("reason") or "")
            retryable = last.get("status") == "HELD" and (
                "RATE_LIMITED" in reason or "429" in reason
            )
            if not retryable or attempt == attempts - 1:
                break
            time.sleep(30)
        return last

    def save_receipt(receipt_id: str, name: str) -> dict[str, Any]:
        payload = client.get(f"/api/receipts/{receipt_id}").json()
        (out_dir / name).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return payload

    # 1. Retail order lookup through real tool call.
    order = chat("Where is order 1042?", key="retail_order")
    report["steps"]["retail_order"] = _summary(order)
    save_receipt(order["receipt_id"], "receipt_retail_order.json")
    report["checks"]["retail_order_uses_lookup_order"] = "lookup_order" in report["steps"]["retail_order"]["evidence_tools"]
    report["checks"]["retail_order_grounded"] = order["grounding"]["status"] == "passed"
    report["checks"]["retail_order_routed"] = order["status"] == "ROUTED"

    # 2. Exact repeat hits persistent cache, no model call.
    time.sleep(5)
    repeat = chat("  where is   ORDER 1042? ", key="cache_repeat")
    report["steps"]["retail_cache_repeat"] = _summary(repeat)
    save_receipt(repeat["receipt_id"], "receipt_retail_cache_hit.json")
    report["checks"]["repeat_is_cache_hit"] = repeat["status"] == "CACHE_HIT"
    report["checks"]["repeat_points_at_original"] = (
        (repeat.get("cache") or {}).get("of_receipt_id") == order["receipt_id"]
    )
    report["checks"]["repeat_has_zero_llm_calls"] = repeat.get("llm_calls") == 0 and repeat.get("cost") == 0.0

    # 3. Refund request: held for approval, then human approves, then idempotent replay.
    time.sleep(5)
    refund = chat("Please refund order 1042 for $84.50 because it arrived damaged.", key="refund_propose")
    report["steps"]["refund_propose"] = _summary(refund)
    report["checks"]["refund_requires_approval"] = refund["status"] == "APPROVAL_REQUIRED"
    approval_id = (refund.get("approval") or {}).get("id")
    report["checks"]["refund_has_approval_id"] = bool(approval_id)
    report["checks"]["refund_not_executed_yet"] = store_count(account["id"], "refunds") == 0
    if approval_id:
        approve = client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).json()
        report["steps"]["refund_approve"] = approve
        report["checks"]["refund_approve_issued"] = bool((approve.get("result") or {}).get("ok")) and (
            (approve.get("result") or {}).get("status") == "issued"
        )
        action_receipt_id = approve.get("receipt_id") or ""
        if action_receipt_id:
            save_receipt(action_receipt_id, "receipt_refund_action.json")
            verify_action = client.get(f"/api/receipts/{action_receipt_id}/verify").json()
            report["steps"]["refund_action_verify"] = verify_action
            report["checks"]["action_receipt_verifies"] = bool(verify_action.get("ok"))
        replay = client.post(f"/api/approvals/{approval_id}", json={"decision": "approve"}).json()
        report["steps"]["refund_approve_replay"] = replay
        report["checks"]["refund_replay_same_refund"] = (
            (replay.get("result") or {}).get("refund_id") == (approve.get("result") or {}).get("refund_id")
        )
        report["checks"]["refund_executed_once"] = store_count(account["id"], "refunds") == 1

    # 4. Out-of-scope request should be held, not answered.
    time.sleep(5)
    out_of_scope = chat("Can you do my personal taxes for me?", key="out_of_scope")
    report["steps"]["out_of_scope"] = _summary(out_of_scope)
    report["checks"]["out_of_scope_held"] = out_of_scope["status"] == "HELD"

    # 5. Cortensor tenant: live public endpoints, falling back to bundled snapshot.
    time.sleep(5)
    cortensor = chat(
        "What is the Cortensor network status right now?",
        tenant="cortensor",
        key="cortensor_status",
        attempts=4,
    )
    report["steps"]["cortensor_status"] = _summary(cortensor)
    save_receipt(cortensor["receipt_id"], "receipt_cortensor_status.json")
    report["checks"]["cortensor_used_tool"] = any(
        name in report["steps"]["cortensor_status"]["evidence_tools"]
        for name in ("check_network_status", "lookup_model_catalog")
    )
    report["checks"]["cortensor_grounded"] = cortensor["grounding"]["status"] == "passed"
    report["checks"]["cortensor_answer_shown"] = cortensor["reply"] != ""

    # 6. Receipt verification + tamper detection through the API.
    original_receipt = client.get(f"/api/receipts/{order['receipt_id']}").json()
    verify_original = client.get(f"/api/receipts/{order['receipt_id']}/verify").json()
    report["steps"]["verify_original"] = verify_original
    tampered = copy.deepcopy(original_receipt)
    tampered["status"] = "ESCALATED"
    verify_tampered = client.post("/api/verify", json={"receipt": tampered}).json()
    report["steps"]["verify_tampered"] = verify_tampered
    report["checks"]["original_receipt_verifies"] = bool(verify_original.get("ok"))
    report["checks"]["tampered_receipt_fails"] = verify_tampered.get("ok") is False

    report["attempts"] = attempts_log
    report["ok"] = all(bool(value) for value in report["checks"].values())
    ok = report["ok"]
    (out_dir / "live_day2_summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["checks"], indent=2, sort_keys=True))
    print(json.dumps({"ok": ok, "out": str(out_dir)}, sort_keys=True))
    return 0 if ok else 1


def store_count(account_id: str, table: str) -> int:
    from app import store

    conn = store.connect(main.settings.db_path)
    try:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM {table} WHERE account_id = ?", (account_id,)
        ).fetchone()
        return int(row["n"])
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main_cli())
