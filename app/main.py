"""Struk FastAPI app.

Routes intentionally keep the legacy shape used by the reused ledger UI:
`POST /api/auth/verify`, `POST /api/chat`, `GET /api/usage`, `GET /api/health`.
New receipt fields are additive.
"""

from __future__ import annotations

import os
from typing import Any, Literal

import openminion
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import store
from app.auth import (
    AuthError,
    clear_session_cookie,
    require_account,
    set_session_cookie,
    verify_google_credential,
)
from struk.receipt import build_receipt_v0
from struk.runtime import RuntimeFailure, TENANT_LABELS, configure_environment, run_turn
from struk.settings import ensure_local_dirs, get_settings

settings = get_settings()
ensure_local_dirs(settings)
configure_environment(settings)
store.init_db(settings.db_path)

app = FastAPI(title="Struk", version="0.1.0")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    tenant: Literal["retail", "cortensor"] = "retail"


class VerifyRequest(BaseModel):
    credential: str = Field(min_length=10)
    consent: bool = False
    age_confirmed: bool = False


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "struk",
        "runtime": "openminion",
        "runtime_version": openminion.__version__,
        "model": settings.model,
        "google_auth_configured": bool(settings.google_client_id),
    }


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    return {
        "google_client_id": settings.google_client_id,
        "tenants": [{"id": key, "label": label} for key, label in TENANT_LABELS.items()],
        "default_tenant": "retail",
        "version": "0.1.0",
    }


@app.post("/api/auth/verify")
def verify_auth(payload: VerifyRequest, response: Response) -> dict[str, Any]:
    try:
        claims = verify_google_credential(payload.credential, settings.google_client_id)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - network/JWKS failures are auth failures here
        raise HTTPException(status_code=401, detail=f"google verification failed: {exc}") from exc
    account = store.upsert_account(
        settings.db_path,
        google_sub=str(claims["sub"]),
        email=str(claims.get("email") or ""),
        name=claims.get("name"),
        picture=claims.get("picture"),
        consent=payload.consent,
        age_confirmed=payload.age_confirmed,
    )
    set_session_cookie(response, settings, account["id"])
    return {
        "verified": True,
        "name": account["name"] or account["email"],
        "email": account["email"],
        "picture": account["picture"],
        "consent": bool(account["consent_at"]),
        "age_confirmed": bool(account["age_confirmed_at"]),
    }


@app.get("/api/auth/me")
def me(account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    return {
        "verified": True,
        "name": account["name"] or account["email"],
        "email": account["email"],
        "picture": account["picture"],
        "consent": bool(account["consent_at"]),
        "age_confirmed": bool(account["age_confirmed_at"]),
    }


@app.post("/api/auth/logout")
def logout(response: Response) -> dict[str, Any]:
    clear_session_cookie(response)
    return {"ok": True}


@app.post("/api/chat")
def chat(payload: ChatRequest, account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")
    tenant = payload.tenant
    session_id = f"struk-{account['id'][:16]}-{tenant}"
    store.add_message(
        settings.db_path,
        account_id=account["id"],
        tenant=tenant,
        role="user",
        content=message,
    )
    try:
        turn = run_turn(
            settings=settings,
            tenant=tenant,
            message=message,
            session_id=session_id,
        )
    except RuntimeFailure as exc:
        reason = str(exc)
        reply = (
            "I could not complete that turn reliably, so I am holding it for a human. "
            f"Runtime error: {reason}"
        )
        store.add_message(
            settings.db_path,
            account_id=account["id"],
            tenant=tenant,
            role="assistant",
            content=reply,
            status="HELD",
        )
        store.add_ledger(
            settings.db_path,
            account_id=account["id"],
            tenant=tenant,
            run_id=None,
            receipt_id=None,
            status="HELD",
            model=None,
            cost=None,
            cost_json={"reason": reason},
        )
        return {
            "reply": reply,
            "model": "—",
            "status": "HELD",
            "reason": reason,
            "cost": None,
            "costIsEstimate": True,
            "routingCost": None,
            "generationCost": None,
            "generationCostIsEstimate": True,
            "criticCost": 0,
            "receipt_id": None,
            "run_id": None,
            "tenant": tenant,
        }

    receipt = build_receipt_v0(
        account_id=account["id"],
        message=message,
        turn=turn,
    )
    store.add_receipt(
        settings.db_path,
        account_id=account["id"],
        tenant=tenant,
        run_id=turn.run_id,
        receipt_id=receipt["receipt_id"],
        payload=receipt,
    )
    store.add_message(
        settings.db_path,
        account_id=account["id"],
        tenant=tenant,
        role="assistant",
        content=turn.reply,
        status="ROUTED",
        receipt_id=receipt["receipt_id"],
    )
    store.add_ledger(
        settings.db_path,
        account_id=account["id"],
        tenant=tenant,
        run_id=turn.run_id,
        receipt_id=receipt["receipt_id"],
        status="ROUTED",
        model=turn.model,
        cost=turn.total_cost,
        cost_json={"phases": [phase.as_dict() for phase in turn.phases]},
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
    )
    return {
        "reply": turn.reply,
        "model": turn.model,
        "status": "ROUTED",
        "reason": None,
        "cost": turn.total_cost,
        "costIsEstimate": turn.cost_is_estimate,
        "routingCost": None,
        "generationCost": turn.total_cost,
        "generationCostIsEstimate": turn.cost_is_estimate,
        "criticCost": 0,
        "receipt_id": receipt["receipt_id"],
        "run_id": turn.run_id,
        "session_id": turn.session_id,
        "tenant": tenant,
        "input_tokens": turn.input_tokens,
        "output_tokens": turn.output_tokens,
        "llm_calls": int(turn.stats.get("llm_calls", 0) or 0),
        "tool_calls": turn.tool_calls,
        "phases": [phase.as_dict() for phase in turn.phases],
    }


@app.get("/api/usage")
def usage(account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    row = store.usage_for_account(settings.db_path, account["id"])
    request_count = int(row.get("request_count", 0) or 0)
    return {
        "request_count": request_count,
        "success_count": request_count,
        "cache_tiers": {"exact_response": int(row.get("cache_hits", 0) or 0), "semantic": 0},
        "avg_latency_ms": None,
        "customer_saved": 0,
        "benchmark_direct_cost": None,
        "actual_upstream_cost": row.get("total_cost", 0),
        "input_tokens": int(row.get("input_tokens", 0) or 0),
        "output_tokens": int(row.get("output_tokens", 0) or 0),
    }


@app.get("/api/receipts/{receipt_id}")
def receipt(
    receipt_id: str, account: dict[str, Any] = Depends(require_account)
) -> dict[str, Any]:
    payload = store.get_receipt(
        settings.db_path, account_id=account["id"], receipt_id=receipt_id
    )
    if payload is None:
        raise HTTPException(status_code=404, detail="receipt not found")
    return payload


@app.delete("/api/account")
def delete_account(
    response: Response, account: dict[str, Any] = Depends(require_account)
) -> dict[str, Any]:
    store.delete_account_data(settings.db_path, account["id"])
    clear_session_cookie(response)
    return {"ok": True, "deleted": True}


@app.get("/favicon.svg")
def favicon() -> FileResponse:
    path = settings.web_dir / "favicon.svg"
    if not path.exists():
        raise HTTPException(status_code=404, detail="missing favicon")
    return FileResponse(path, media_type="image/svg+xml")


@app.get("/")
def index() -> FileResponse:
    path = settings.web_dir / "index.html"
    if not path.exists():
        return JSONResponse({"error": "web/index.html not built"}, status_code=500)
    return FileResponse(path, media_type="text/html")


@app.middleware("http")
async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response
