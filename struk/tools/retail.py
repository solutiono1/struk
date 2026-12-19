"""Retail tenant tools.

Read tools return plain JSON-serializable dicts with an ISO ``observed_at`` key.
Returning a dict (not a JSON string) matters: OpenMinion's tool runtime keeps
top-level keys visible in its structured tool_results record, which is where the
SDK's freshness verifier looks for dated evidence. A JSON string would hide the
date one level down. Write actions never execute inside the model loop:
OpenMinion calls the approval callback first and our callback records the exact
invocation, denies the in-loop execution, and the approval endpoint executes the
domain function after a human decision.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openminion import tool

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tenants" / "fixtures"


def _fixtures_dir() -> Path:
    """Bundled demo fixtures, or a directory pointed to by STRUK_FIXTURES_DIR.

    The JSON shape is the same, so an operator can export a real catalog and
    mount it without code changes. The receipt source field says which one ran.
    """

    raw = (os.environ.get("STRUK_FIXTURES_DIR") or "").strip()
    if not raw:
        return FIXTURES
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else (ROOT / candidate).resolve()


def _fixture_source() -> str:
    return "demo_fixture" if _fixtures_dir() == FIXTURES else "local_fixture"


def observed_now() -> str:
    return datetime.now(UTC).isoformat()


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((_fixtures_dir() / name).read_text(encoding="utf-8"))


def _orders() -> dict[str, Any]:
    return _load_json("retail_orders.json").get("orders", {})


def _order(order_id: str) -> dict[str, Any] | None:
    return _orders().get(str(order_id).strip().lstrip("#"))


@tool(min_scope="READ_ONLY", idempotent=True)
def lookup_order(order_id: str) -> dict[str, Any]:
    """Look up one demo order by its numeric order id."""

    order = _order(order_id)
    if order is None:
        return {
            "found": False,
            "order_id": str(order_id),
            "observed_at": observed_now(),
            "source": _fixture_source(),
            "message": "No order with that id exists in the demo ledger.",
        }
    return {
        "found": True,
        "order": order,
        "observed_at": observed_now(),
        "source": _fixture_source(),
        "fixture_version": _load_json("retail_orders.json").get("fixture_version"),
    }


@tool(min_scope="READ_ONLY", idempotent=True)
def get_return_policy(topic: str = "returns") -> dict[str, Any]:
    """Return the demo store's return and refund policy for a topic."""

    policy = _load_json("return_policy.json")
    return {
        "topic": topic,
        "policy": policy,
        "observed_at": observed_now(),
        "source": _fixture_source(),
    }


@tool(min_scope="WRITE_SAFE", idempotent=True)
def issue_refund(order_id: str, amount: float, reason: str) -> dict[str, Any]:
    """Propose a refund. It only runs after a human approves the exact invocation."""

    # This handler is a guard, not the execution path. Our approval callback
    # returns False for in-loop calls, so OpenMinion never reaches this body.
    # If a future configuration bypasses the callback, the handler still fails
    # closed instead of moving money.
    return {
        "ok": False,
        "error": "approval_required",
        "order_id": str(order_id),
        "amount": str(amount),
        "message": (
            "Refund tools do not execute inside the model loop. "
            "A human must approve the exact invocation."
        ),
        "observed_at": observed_now(),
    }


class RefundError(ValueError):
    """Raised when an approved refund cannot be executed safely."""


def issue_refund_impl(
    *,
    db_path: Path,
    account_id: str,
    tenant: str,
    approval_id: str,
    order_id: str,
    amount: float,
    reason: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Execute an already-approved refund exactly once.

    The approval endpoint is the only caller. Idempotency is keyed by the
    approval's invocation hash, so a retried HTTP request returns the original
    result instead of issuing twice.
    """

    from app import store

    existing = store.get_refund_by_key(
        db_path, account_id=account_id, key=idempotency_key
    )
    if existing is not None:
        result = json.loads(existing["result_json"])
        result["idempotent_replay"] = True
        return result

    order = _order(order_id)
    if order is None:
        raise RefundError(f"order {order_id!r} was not found in the demo ledger")
    if str(order.get("status")) == "cancelled":
        raise RefundError(f"order {order_id!r} is cancelled and cannot be refunded")
    try:
        requested = Decimal(str(amount)).quantize(Decimal("0.01"))
        total = Decimal(str(order.get("total"))).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError) as exc:
        raise RefundError("amount is not a valid decimal value") from exc
    if requested <= 0:
        raise RefundError("refund amount must be greater than zero")
    if requested > total:
        raise RefundError(
            f"refund amount {requested} exceeds the order total {total}"
        )
    if not str(reason).strip():
        raise RefundError("a refund reason is required")

    issued_at = observed_now()
    result = {
        "ok": True,
        "refund_id": "rf_" + uuid.uuid4().hex,
        "order_id": str(order_id),
        "amount": f"{requested:.2f}",
        "currency": order.get("currency", "USD"),
        "reason": str(reason).strip(),
        "status": "issued",
        "issued_at": issued_at,
        "observed_at": issued_at,
        "source": "demo_fixture_ledger",
        "mode": os.environ.get("STRUK_REFUND_MODE", "fixture"),
    }
    stored = store.add_refund(
        db_path,
        account_id=account_id,
        tenant=tenant,
        approval_id=approval_id,
        order_id=str(order_id),
        amount=f"{requested:.2f}",
        reason=str(reason).strip(),
        idempotency_key=idempotency_key,
        result=result,
    )
    stored_result = json.loads(stored["result_json"])
    if stored_result.get("refund_id") != result["refund_id"]:
        stored_result["idempotent_replay"] = True
    return stored_result
