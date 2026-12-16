"""Receipt construction.

Day 1 produces a runtime-derived, unsigned receipt (v0). Day 3 adds RFC 8785
canonicalization, a SHA-256 Merkle root, and hybrid Ed25519 + ML-DSA-65
signatures. Keeping the shape stable now means the UI and verifier can be
built against real run facts instead of UI assertions.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from struk.runtime import Turn

RECEIPT_VERSION = "struk.receipt/0"


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def account_ref(account_id: str) -> str:
    """Pseudonymous account reference; never the raw email in the receipt."""

    return "acct_" + _sha256_hex(account_id)[:24]


def build_receipt_v0(
    *,
    account_id: str,
    message: str,
    turn: Turn,
) -> dict[str, Any]:
    receipt_id = "rcpt_" + uuid.uuid4().hex
    created_at = datetime.now(UTC).isoformat()
    payload: dict[str, Any] = {
        "version": RECEIPT_VERSION,
        "receipt_id": receipt_id,
        "created_at": created_at,
        "tenant": turn.tenant,
        "account_ref": account_ref(account_id),
        "run": {
            "run_id": turn.run_id,
            "session_id": turn.session_id,
            "thread_id": turn.thread_id,
            "run_state": turn.run_state,
            "model": turn.model,
            "provider": turn.provider,
        },
        "request": {
            "message_sha256": _sha256_hex(message),
            "message_chars": len(message),
        },
        "phases": [phase.as_dict() for phase in turn.phases],
        "usage": {
            "input_tokens": turn.input_tokens,
            "output_tokens": turn.output_tokens,
            "cache_read_tokens": int(turn.stats.get("cache_read_tokens", 0) or 0),
            "llm_calls": int(turn.stats.get("llm_calls", 0) or 0),
            "tool_calls": turn.tool_calls,
            "duration_ms": int(turn.stats.get("duration_ms", 0) or 0),
        },
        "llm_call_counts_by_purpose": _parse_counts(turn.metadata.get("llm_call_counts_by_purpose")),
        "evidence": [],
        "approval": None,
        "grounding": {"status": "not_run", "claims": []},
        "answer": {"sha256": _sha256_hex(turn.reply)},
        "integrity": {
            "status": "unsigned",
            "canonicalization": None,
            "merkle_root_sha256": None,
            "signatures": [],
            "note": "Hybrid Ed25519 + ML-DSA-65 signing lands in Day 3.",
        },
    }
    return payload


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
