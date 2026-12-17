"""Receipt construction.

A receipt is derived from runtime facts, not from UI copy. The payload is built
here, then ``struk.signing.seal_receipt`` canonicalizes it with RFC 8785 JCS,
computes a SHA-256 Merkle root over the receipt sections, and adds hybrid
Ed25519 + ML-DSA-65 signatures.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from struk.runtime import Turn

RECEIPT_VERSION = "struk.receipt/1"


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def account_ref(account_id: str) -> str:
    """Pseudonymous account reference; never the raw email in the receipt."""

    return "acct_" + sha256_hex(account_id)[:24]


def _parse_counts(raw: Any) -> dict[str, int]:
    if isinstance(raw, dict):
        return {str(key): int(value or 0) for key, value in raw.items()}
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return {str(key): int(value or 0) for key, value in parsed.items()}
    return {}


def _new_receipt_id() -> str:
    return "rcpt_" + uuid.uuid4().hex


def _base_payload(*, receipt_id: str, kind: str, tenant: str, account_id: str) -> dict[str, Any]:
    return {
        "version": RECEIPT_VERSION,
        "receipt_id": receipt_id,
        "kind": kind,
        "status": "UNKNOWN",
        "created_at": datetime.now(UTC).isoformat(),
        "tenant": tenant,
        "account_ref": account_ref(account_id),
        "run": None,
        "request": None,
        "decision": {},
        "phases": [],
        "usage": {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "llm_calls": 0,
            "tool_calls": 0,
            "duration_ms": 0,
        },
        "llm_call_counts_by_purpose": {},
        "evidence": [],
        "approval": None,
        "grounding": {"status": "not_required", "claims": [], "evidence_count": 0, "reason": ""},
        "answer": {"sha256": None, "chars": 0},
        "cache": None,
        "action": None,
        "reason": None,
        "integrity": {
            "status": "unsigned",
            "canonicalization": None,
            "merkle_root_sha256": None,
            "signatures": [],
            "manifest_version": None,
        },
    }


def build_receipt(
    *,
    account_id: str,
    message: str,
    turn: Turn,
    approval: dict[str, Any] | None = None,
) -> dict[str, Any]:
    receipt_id = _new_receipt_id()
    payload = _base_payload(
        receipt_id=receipt_id, kind="chat", tenant=turn.tenant, account_id=account_id
    )
    payload.update(
        {
            "status": turn.status,
            "run": {
                "run_id": turn.run_id,
                "session_id": turn.session_id,
                "thread_id": turn.thread_id,
                "run_state": turn.run_state,
                "model_requested": turn.model,
                "model_reported": turn.metadata.get("model"),
                "provider": turn.provider,
            },
            "request": {
                "message_sha256": sha256_hex(message),
                "message_chars": len(message),
            },
            "decision": turn.decision,
            "phases": [phase.as_dict() for phase in turn.phases],
            "usage": {
                "input_tokens": turn.input_tokens,
                "output_tokens": turn.output_tokens,
                "cache_read_tokens": int(turn.stats.get("cache_read_tokens", 0) or 0),
                "llm_calls": turn.llm_calls,
                "tool_calls": turn.tool_calls,
                "duration_ms": int(turn.stats.get("duration_ms", 0) or 0),
            },
            "llm_call_counts_by_purpose": _parse_counts(
                turn.metadata.get("llm_call_counts_by_purpose")
            ),
            "evidence": [item.as_dict() for item in turn.evidence],
            "approval": approval or turn.approval,
            "grounding": turn.grounding.as_dict(),
            "answer": {
                "sha256": sha256_hex(turn.reply),
                "chars": len(turn.reply),
                **(
                    {"candidate_sha256": sha256_hex(turn.candidate_reply)}
                    if turn.candidate_reply is not None
                    else {}
                ),
            },
            "reason": turn.reason,
        }
    )
    return payload


def build_cache_receipt(
    *,
    account_id: str,
    tenant: str,
    message: str,
    cache_entry: dict[str, Any],
) -> dict[str, Any]:
    receipt_id = _new_receipt_id()
    payload = _base_payload(
        receipt_id=receipt_id, kind="cache_hit", tenant=tenant, account_id=account_id
    )
    reply = str(cache_entry.get("reply") or "")
    original_status = str(cache_entry.get("status") or "ROUTED")
    status = "CACHE_HIT_ESCALATED" if original_status == "ESCALATED" else "CACHE_HIT"
    payload.update(
        {
            "status": status,
            "request": {
                "message_sha256": sha256_hex(message),
                "message_chars": len(message),
            },
            "decision": {
                "route": "cache",
                "intent": "repeat",
                "confidence": 1.0,
                "sensitive": original_status == "ESCALATED",
                "triage_status": "skipped",
                "triage_reason": "exact normalized question already answered",
                "triage_degraded": False,
                "model": cache_entry.get("model"),
            },
            "grounding": {
                "status": "cached",
                "claims": [],
                "evidence_count": 0,
                "reason": "exact cache hit; see the original receipt for evidence",
            },
            "answer": {"sha256": sha256_hex(reply), "chars": len(reply)},
            "cache": {
                "hit": True,
                "of_receipt_id": cache_entry.get("original_receipt_id"),
                "original_status": original_status,
                "original_model": cache_entry.get("model"),
            },
        }
    )
    return payload


def build_action_receipt(
    *,
    account_id: str,
    tenant: str,
    approval: dict[str, Any],
    result: dict[str, Any],
    decision: str,
    decided_at: str | None,
) -> dict[str, Any]:
    receipt_id = _new_receipt_id()
    payload = _base_payload(
        receipt_id=receipt_id, kind="action", tenant=tenant, account_id=account_id
    )
    payload.update(
        {
            "status": "APPROVED" if decision == "approved" else "DENIED",
            "request": {
                "approval_id": approval.get("id"),
                "tool_name": approval.get("tool_name"),
                "invocation_hash": approval.get("invocation_hash"),
                "args_sha256": sha256_hex(str(approval.get("args_json") or "{}")),
            },
            "decision": {
                "route": "approval",
                "intent": "refund_request",
                "confidence": 1.0,
                "sensitive": True,
                "triage_status": "not_run",
                "triage_reason": "execution of a human-approved action",
                "triage_degraded": False,
                "model": None,
            },
            "approval": {
                "id": approval.get("id"),
                "tool_name": approval.get("tool_name"),
                "invocation_hash": approval.get("invocation_hash"),
                "sdk_approval_id": approval.get("sdk_approval_id"),
                "status": decision,
                "decided_at": decided_at,
                "actor_ref": account_ref(account_id),
                "args": json.loads(str(approval.get("args_json") or "{}")),
            },
            "grounding": {
                "status": "passed" if decision == "approved" else "not_required",
                "claims": [],
                "evidence_count": 1 if decision == "approved" else 0,
                "reason": (
                    "approved action executed by the domain function"
                    if decision == "approved"
                    else "human denied the action; nothing was executed"
                ),
            },
            "answer": {
                "sha256": sha256_hex(json.dumps(result, sort_keys=True)),
                "chars": len(json.dumps(result, sort_keys=True)),
            },
            "action": {
                "tool_name": approval.get("tool_name"),
                "result_sha256": sha256_hex(json.dumps(result, sort_keys=True)),
                "result": result,
            },
        }
    )
    return payload
