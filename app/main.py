"""Struk FastAPI app.

Routes keep the legacy shape used by the reused ledger UI:
`POST /api/auth/verify`, `POST /api/chat`, `GET /api/usage`, `GET /api/health`.
Receipt, approval, verification and legal routes are additive.
"""

from __future__ import annotations

import json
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
from struk.approvals import ApprovalError, execute_approved
from struk.receipt import (
    build_action_receipt,
    build_cache_receipt,
    build_receipt,
)
from struk.routing import classify
from struk.runtime import (
    RuntimeFailure,
    TENANT_LABELS,
    Turn,
    configure_environment,
    failure_turn,
    run_turn,
)
from struk.settings import ensure_local_dirs, get_settings
from struk.signing import ensure_manifest, seal_receipt, verify_receipt

settings = get_settings()
ensure_local_dirs(settings)
configure_environment(settings)
store.init_db(settings.db_path)

app = FastAPI(title="Struk", version="0.1.0")

TENANT_QUICK_PROMPTS: dict[str, list[str]] = {
    "retail": [
        "Where is order 1042?",
        "What is your return policy?",
        "Please refund order 1042 for $84.50 because it arrived damaged.",
    ],
    "cortensor": [
        "What is the Cortensor network status right now?",
        "Which Cortensor model pools have capacity?",
        "Change the gateway config for me.",
    ],
}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    tenant: Literal["retail", "cortensor"] = "retail"


class VerifyRequest(BaseModel):
    credential: str = Field(min_length=10)
    consent: bool = False
    age_confirmed: bool = False


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "deny"]


class VerifyPayload(BaseModel):
    receipt: dict[str, Any]


def _manifest_or_none() -> dict[str, Any] | None:
    try:
        return ensure_manifest(settings, create=False)
    except Exception:  # noqa: BLE001 - health/reporting only
        return None


@app.get("/api/health")
def health() -> dict[str, Any]:
    manifest = _manifest_or_none()
    return {
        "ok": True,
        "service": "struk",
        "runtime": "openminion",
        "runtime_version": openminion.__version__,
        "model": settings.model,
        "triage": {"enabled": settings.triage_enabled, "model": settings.triage_model},
        "google_auth_configured": bool(settings.google_client_id),
        "signing": {
            "configured": manifest is not None,
            "manifest_keys": sorted((manifest or {}).get("keys", {}).keys()),
            "algorithms": ["Ed25519", "ML-DSA-65"],
            "canonicalization": "RFC8785-JCS",
        },
    }


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    return {
        "google_client_id": settings.google_client_id,
        "tenants": [
            {
                "id": key,
                "label": label,
                "quick_prompts": TENANT_QUICK_PROMPTS.get(key, []),
            }
            for key, label in TENANT_LABELS.items()
        ],
        "default_tenant": "retail",
        "version": "0.1.0",
        "triage_enabled": settings.triage_enabled,
        "pricing_configured": (
            settings.input_usd_per_mtok is not None
            and settings.output_usd_per_mtok is not None
        ),
    }


@app.post("/api/auth/verify")
def verify_auth(payload: VerifyRequest, response: Response) -> dict[str, Any]:
    try:
        claims = verify_google_credential(payload.credential, settings.google_client_id)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - network/JWKS failures are auth failures here
        raise HTTPException(status_code=401, detail=f"google verification failed: {exc}") from exc
    google_sub = str(claims["sub"])
    existing = store.get_account_by_google_sub(settings.db_path, google_sub)
    if existing is None and not (payload.consent and payload.age_confirmed):
        raise HTTPException(
            status_code=403,
            detail="consent and age confirmation are required to create an account",
        )
    account = store.upsert_account(
        settings.db_path,
        google_sub=google_sub,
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


def _phase_costs(phases: list[dict[str, Any]]) -> tuple[float | None, float | None, bool]:
    routing_cost = None
    generation_cost = None
    generation_estimate = False
    for phase in phases:
        if phase.get("name") == "triage" and phase.get("cost_usd") is not None:
            routing_cost = phase.get("cost_usd")
        if phase.get("name") == "answer" and phase.get("cost_usd") is not None:
            generation_cost = phase.get("cost_usd")
            generation_estimate = bool(phase.get("cost_is_estimate"))
    return routing_cost, generation_cost, generation_estimate


def _chat_response(
    *,
    turn_reply: str,
    turn: Turn | None,
    status: str,
    receipt_id: str,
    tenant: str,
    model: str | None,
    reason: str | None,
    phases: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    grounding: dict[str, Any],
    decision: dict[str, Any],
    approval: dict[str, Any] | None,
    run_id: str | None,
    session_id: str | None,
    cost: float | None,
    cost_is_estimate: bool,
    input_tokens: int,
    output_tokens: int,
    llm_calls: int,
    tool_calls: int,
    cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    routing_cost, generation_cost, generation_estimate = _phase_costs(phases)
    return {
        "reply": turn_reply,
        "model": model or "—",
        "status": status,
        "reason": reason,
        "cost": cost,
        "costIsEstimate": cost_is_estimate,
        "routingCost": routing_cost,
        "generationCost": generation_cost,
        "generationCostIsEstimate": generation_estimate,
        "criticCost": 0.0,
        "receipt_id": receipt_id,
        "verify_url": f"/api/receipts/{receipt_id}/verify",
        "run_id": run_id,
        "session_id": session_id,
        "tenant": tenant,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "llm_calls": llm_calls,
        "tool_calls": tool_calls,
        "phases": phases,
        "evidence": evidence,
        "grounding": grounding,
        "decision": decision,
        "approval": approval,
        "cache": cache,
    }


@app.post("/api/chat")
def chat(payload: ChatRequest, account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")
    tenant = payload.tenant
    account_id = account["id"]
    store.add_message(
        settings.db_path,
        account_id=account_id,
        tenant=tenant,
        role="user",
        content=message,
    )

    # Persistent exact cache: same normalized question, same account and tenant.
    cache_entry = store.get_cache_entry(
        settings.db_path, account_id=account_id, tenant=tenant, question=message
    )
    if cache_entry is not None:
        receipt = seal_receipt(
            build_cache_receipt(
                account_id=account_id,
                tenant=tenant,
                message=message,
                cache_entry=cache_entry,
            ),
            settings,
        )
        receipt_id = receipt["receipt_id"]
        store.add_receipt(
            settings.db_path,
            account_id=account_id,
            tenant=tenant,
            run_id=None,
            receipt_id=receipt_id,
            payload=receipt,
        )
        store.add_message(
            settings.db_path,
            account_id=account_id,
            tenant=tenant,
            role="assistant",
            content=cache_entry["reply"],
            status=receipt["status"],
            receipt_id=receipt_id,
        )
        store.add_ledger(
            settings.db_path,
            account_id=account_id,
            tenant=tenant,
            run_id=None,
            receipt_id=receipt_id,
            status=receipt["status"],
            model=cache_entry.get("model"),
            cost=0.0,
            cost_json={
                "cache_hit": True,
                "of_receipt_id": cache_entry.get("original_receipt_id"),
            },
            input_tokens=0,
            output_tokens=0,
        )
        return _chat_response(
            turn_reply=cache_entry["reply"],
            turn=None,
            status=receipt["status"],
            receipt_id=receipt_id,
            tenant=tenant,
            model=cache_entry.get("model"),
            reason="exact cache hit; no model call was made",
            phases=[],
            evidence=[],
            grounding=receipt["grounding"],
            decision=receipt["decision"],
            approval=None,
            run_id=None,
            session_id=None,
            cost=0.0,
            cost_is_estimate=False,
            input_tokens=0,
            output_tokens=0,
            llm_calls=0,
            tool_calls=0,
            cache=receipt["cache"],
        )

    triage = classify(settings=settings, tenant=tenant, message=message)
    session_id = f"struk-{account_id[:16]}-{tenant}"
    try:
        turn = run_turn(
            settings=settings,
            tenant=tenant,
            message=message,
            session_id=session_id,
            account_id=account_id,
            triage=triage,
        )
    except Exception as exc:  # noqa: BLE001 - unexpected failures become held turns
        turn = failure_turn(
            settings=settings,
            tenant=tenant,
            reason=f"{type(exc).__name__}: {exc}",
            triage=triage,
        )

    approval_payload: dict[str, Any] | None = None
    if turn.status == "APPROVAL_REQUIRED" and turn.approval is not None:
        proposal = turn.approval
        row = store.add_approval(
            settings.db_path,
            account_id=account_id,
            tenant=tenant,
            run_id=turn.run_id,
            tool_name=str(proposal["tool_name"]),
            invocation_hash=str(proposal["invocation_hash"]),
            args=dict(proposal["args"]),
            sdk_approval_id=proposal.get("sdk_approval_id"),
            ttl_seconds=settings.approval_ttl_seconds,
        )
        approval_payload = {
            "id": row["id"],
            "tool_name": row["tool_name"],
            "args": json.loads(row["args_json"]),
            "invocation_hash": row["invocation_hash"],
            "sdk_approval_id": row["sdk_approval_id"],
            "status": row["status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }
        turn.approval = approval_payload

    receipt = seal_receipt(
        build_receipt(
            account_id=account_id,
            message=message,
            turn=turn,
            approval=approval_payload,
        ),
        settings,
    )
    receipt_id = receipt["receipt_id"]
    store.add_receipt(
        settings.db_path,
        account_id=account_id,
        tenant=tenant,
        run_id=turn.run_id,
        receipt_id=receipt_id,
        payload=receipt,
    )
    store.add_message(
        settings.db_path,
        account_id=account_id,
        tenant=tenant,
        role="assistant",
        content=turn.reply,
        status=turn.status,
        receipt_id=receipt_id,
    )
    store.add_ledger(
        settings.db_path,
        account_id=account_id,
        tenant=tenant,
        run_id=turn.run_id,
        receipt_id=receipt_id,
        status=turn.status,
        model=turn.model,
        cost=turn.total_cost,
        cost_json={"phases": [phase.as_dict() for phase in turn.phases]},
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
    )
    if turn.status in {"ROUTED", "ESCALATED"} and approval_payload is None:
        store.put_cache_entry(
            settings.db_path,
            account_id=account_id,
            tenant=tenant,
            question=message,
            reply=turn.reply,
            status=turn.status,
            model=turn.model,
            original_receipt_id=receipt_id,
        )

    return _chat_response(
        turn_reply=turn.reply,
        turn=turn,
        status=turn.status,
        receipt_id=receipt_id,
        tenant=tenant,
        model=turn.model,
        reason=turn.reason,
        phases=[phase.as_dict() for phase in turn.phases],
        evidence=[item.as_dict() for item in turn.evidence],
        grounding=turn.grounding.as_dict(),
        decision=turn.decision,
        approval=approval_payload,
        run_id=turn.run_id,
        session_id=turn.session_id,
        cost=turn.total_cost,
        cost_is_estimate=turn.cost_is_estimate,
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
        llm_calls=turn.llm_calls,
        tool_calls=turn.tool_calls,
    )


@app.get("/api/approvals")
def approvals(account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    rows = store.list_pending_approvals(settings.db_path, account["id"])
    return {
        "approvals": [
            {
                "id": row["id"],
                "tenant": row["tenant"],
                "tool_name": row["tool_name"],
                "args": json.loads(row["args_json"]),
                "invocation_hash": row["invocation_hash"],
                "status": row["status"],
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
            }
            for row in rows
        ]
    }


@app.post("/api/approvals/{approval_id}")
def decide(
    approval_id: str,
    payload: ApprovalDecision,
    account: dict[str, Any] = Depends(require_account),
) -> dict[str, Any]:
    account_id = account["id"]
    row = store.get_approval(
        settings.db_path, account_id=account_id, approval_id=approval_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="approval not found")
    desired = "approved" if payload.decision == "approve" else "denied"
    updated = store.decide_approval(
        settings.db_path, account_id=account_id, approval_id=approval_id, decision=desired
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="approval not found")
    if updated["status"] == "expired":
        raise HTTPException(status_code=409, detail="approval expired; nothing was executed")

    # Idempotent replay: return the stored result if this approval was already executed.
    if updated["status"] == desired and updated.get("result_receipt_id") and updated.get("result_json"):
        try:
            stored_result = json.loads(updated["result_json"])
        except json.JSONDecodeError:
            stored_result = {}
        return {
            "ok": updated["status"] == "approved",
            "status": updated["status"],
            "result": stored_result,
            "receipt_id": updated["result_receipt_id"],
            "approval": {
                "id": updated["id"],
                "status": updated["status"],
                "decided_at": updated["decided_at"],
            },
        }
    if updated["status"] != desired:
        # Another decision already won; report it without executing anything.
        return {
            "ok": updated["status"] == "approved",
            "status": updated["status"],
            "result": None,
            "receipt_id": updated.get("result_receipt_id"),
            "approval": {
                "id": updated["id"],
                "status": updated["status"],
                "decided_at": updated["decided_at"],
            },
        }

    if desired == "denied":
        result: dict[str, Any] = {
            "ok": False,
            "status": "denied",
            "message": "Human denied the action. Nothing was executed.",
        }
        action_status = "DENIED"
    else:
        try:
            result = execute_approved(
                settings, account_id=account_id, approval=updated
            )
        except ApprovalError as exc:
            store.set_approval_status(
                settings.db_path,
                account_id=account_id,
                approval_id=approval_id,
                status="execution_failed",
            )
            result = {"ok": False, "status": "execution_failed", "error": str(exc)}
            action_status = "FAILED"
        else:
            action_status = "APPROVED"

    action_receipt = seal_receipt(
        build_action_receipt(
            account_id=account_id,
            tenant=updated["tenant"],
            approval=updated,
            result=result,
            decision="denied" if desired == "denied" else "approved",
            decided_at=updated["decided_at"],
        ),
        settings,
    )
    if action_status == "FAILED":
        action_receipt["status"] = "FAILED"
    action_receipt_id = action_receipt["receipt_id"]
    store.add_receipt(
        settings.db_path,
        account_id=account_id,
        tenant=updated["tenant"],
        run_id=None,
        receipt_id=action_receipt_id,
        payload=action_receipt,
    )
    store.set_approval_result(
        settings.db_path,
        account_id=account_id,
        approval_id=approval_id,
        result_receipt_id=action_receipt_id,
        result=result,
    )
    store.add_ledger(
        settings.db_path,
        account_id=account_id,
        tenant=updated["tenant"],
        run_id=None,
        receipt_id=action_receipt_id,
        status=f"ACTION_{action_status}",
        model=None,
        cost=0.0,
        cost_json={"approval_id": approval_id, "action_status": action_status},
        input_tokens=0,
        output_tokens=0,
    )
    if desired == "approved" and result.get("ok"):
        summary = (
            f"Refund {result.get('refund_id')} of ${result.get('amount')} for order "
            f"{result.get('order_id')} was approved and issued."
        )
    else:
        summary = "The approval-gated action was not executed."
    store.add_message(
        settings.db_path,
        account_id=account_id,
        tenant=updated["tenant"],
        role="assistant",
        content=summary,
        status=f"ACTION_{action_status}",
        receipt_id=action_receipt_id,
    )
    return {
        "ok": bool(result.get("ok")),
        "status": updated["status"] if action_status != "FAILED" else "execution_failed",
        "result": result,
        "receipt_id": action_receipt_id,
        "approval": {
            "id": updated["id"],
            "status": updated["status"] if action_status != "FAILED" else "execution_failed",
            "decided_at": updated["decided_at"],
        },
    }


@app.get("/api/usage")
def usage(account: dict[str, Any] = Depends(require_account)) -> dict[str, Any]:
    row = store.usage_for_account(settings.db_path, account["id"])
    request_count = int(row.get("request_count", 0) or 0)
    total_cost = row.get("total_cost", 0)
    return {
        "request_count": request_count,
        "success_count": int(row.get("success_count", 0) or 0),
        "held_count": int(row.get("held_count", 0) or 0),
        "cache_tiers": {"exact_response": int(row.get("cache_hits", 0) or 0), "semantic": 0},
        "avg_latency_ms": None,
        "customer_saved": None,
        "benchmark_direct_cost": None,
        "actual_upstream_cost": total_cost,
        "total_cost": total_cost,
        "cost_is_estimate": True,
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


def _verify_payload(payload: dict[str, Any]) -> dict[str, Any]:
    manifest = _manifest_or_none()
    if manifest is None:
        return {
            "ok": False,
            "reasons": ["key manifest is not configured; cannot verify signatures"],
        }
    return verify_receipt(payload, manifest)


@app.get("/api/receipts/{receipt_id}/verify")
def verify_stored_receipt(
    receipt_id: str, account: dict[str, Any] = Depends(require_account)
) -> dict[str, Any]:
    payload = store.get_receipt(
        settings.db_path, account_id=account["id"], receipt_id=receipt_id
    )
    if payload is None:
        raise HTTPException(status_code=404, detail="receipt not found")
    return _verify_payload(payload)


@app.post("/api/verify")
def verify_payload(
    body: VerifyPayload, account: dict[str, Any] = Depends(require_account)
) -> dict[str, Any]:
    return _verify_payload(body.receipt)


@app.delete("/api/account")
def delete_account(
    response: Response, account: dict[str, Any] = Depends(require_account)
) -> dict[str, Any]:
    store.delete_account_data(settings.db_path, account["id"])
    clear_session_cookie(response)
    return {"ok": True, "deleted": True}


@app.get("/keys.json")
def public_key_manifest() -> FileResponse:
    path = settings.receipt_manifest
    if not path.exists():
        raise HTTPException(status_code=404, detail="key manifest not configured")
    return FileResponse(path, media_type="application/json")


@app.get("/legal/{page}")
def legal(page: str) -> FileResponse:
    allowed = {"terms", "privacy", "cookies"}
    if page not in allowed:
        raise HTTPException(status_code=404, detail="legal page not found")
    path = settings.web_dir / "legal" / f"{page}.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="legal page not found")
    return FileResponse(path, media_type="text/html")


@app.get("/fonts/{name}")
def font_file(name: str) -> FileResponse:
    # Only the bundled IBM Plex files are exposed; no path traversal.
    allowed = {
        "ibm-plex-mono-400.woff2",
        "ibm-plex-mono-500.woff2",
        "ibm-plex-mono-600.woff2",
        "ibm-plex-sans-var.woff2",
    }
    if name not in allowed:
        raise HTTPException(status_code=404, detail="font not found")
    path = settings.web_dir / "fonts" / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="font not found")
    return FileResponse(
        path,
        media_type="font/woff2",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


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
