from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import pytest

from struk.receipt import (
    RECEIPT_VERSION,
    account_ref,
    build_action_receipt,
    build_receipt,
    build_cache_receipt,
)
from struk.runtime import PhaseCost, Turn

ROOT = Path(__file__).resolve().parent.parent


def _turn(**overrides) -> Turn:
    base = dict(
        reply="Order 1042 was delivered.",
        tenant="retail",
        status="ROUTED",
        model="gemini-test",
        provider="openai",
        run_id="run-1",
        session_id="session-1",
        thread_id="thread-1",
        run_state="completed",
        stats={
            "input_tokens": 11051,
            "output_tokens": 104,
            "cache_read_tokens": 0,
            "llm_calls": 1,
            "tool_calls": 0,
            "duration_ms": 23523,
        },
        metadata={"model": "gemini-test", "llm_call_counts_by_purpose": '{"entry": 1}'},
        phases=[
            PhaseCost(
                name="answer",
                model="gemini-test",
                input_tokens=11051,
                output_tokens=104,
                calls=1,
                cost_usd=None,
                cost_is_estimate=False,
                source="openminion.stats.aggregate",
            )
        ],
    )
    base.update(overrides)
    return Turn(**base)


def test_receipt_is_runtime_derived_and_never_contains_raw_message() -> None:
    receipt = build_receipt(account_id="acct-123", message="Where is order 1042?", turn=_turn())
    assert receipt["version"] == RECEIPT_VERSION == "struk.receipt/1"
    assert receipt["run"]["run_id"] == "run-1"
    assert receipt["usage"]["input_tokens"] == 11051
    assert receipt["request"]["message_chars"] == 20
    assert "Where is order" not in json.dumps(receipt)
    assert receipt["answer"]["sha256"]
    assert receipt["integrity"]["status"] == "unsigned"
    assert receipt["llm_call_counts_by_purpose"] == {"entry": 1}


def test_cli_verify_reports_missing_files(tmp_path: Path, capsys) -> None:
    from struk.cli import main

    code = main(
        [
            "verify",
            str(tmp_path / "missing.json"),
            "--manifest",
            str(ROOT / "keys.json"),
        ]
    )
    assert code == 2
    assert "could not read receipt" in capsys.readouterr().out


def test_account_ref_is_pseudonymous_and_stable() -> None:
    first = account_ref("acct-123")
    second = account_ref("acct-123")
    other = account_ref("acct-456")
    assert first == second
    assert first != other
    assert first.startswith("acct_")
    assert len(first) == len("acct_") + 24


def test_cache_and_action_receipts_reference_originals() -> None:
    cache_receipt = build_cache_receipt(
        account_id="acct-123",
        tenant="retail",
        message="Where is order 1042?",
        cache_entry={
            "reply": "Order 1042 was delivered.",
            "status": "ROUTED",
            "model": "gemini-test",
            "original_receipt_id": "rcpt_original",
        },
    )
    assert cache_receipt["status"] == "CACHE_HIT"
    assert cache_receipt["cache"]["of_receipt_id"] == "rcpt_original"

    action = build_action_receipt(
        account_id="acct-123",
        tenant="retail",
        approval={
            "id": "apr_1",
            "tool_name": "issue_refund",
            "invocation_hash": "a" * 64,
            "sdk_approval_id": "call_1",
            "args_json": json.dumps({"order_id": "1042", "amount": 84.5, "reason": "damaged"}),
        },
        result={"ok": True, "refund_id": "rf_1"},
        decision="approved",
        decided_at="2026-12-17T00:00:00+00:00",
    )
    assert action["status"] == "APPROVED"
    assert action["action"]["tool_name"] == "issue_refund"
    assert action["approval"]["status"] == "approved"


def test_receipt_signing_and_tamper_detection(tmp_path: Path) -> None:
    cryptography = pytest.importorskip("cryptography")
    assert cryptography  # imported for availability check
    from dataclasses import replace

    from struk.settings import get_settings
    from struk.signing import seal_receipt, verify_receipt_with_settings

    base = get_settings()
    settings = replace(
        base,
        receipt_keys_dir=tmp_path / "keys",
        receipt_manifest=tmp_path / "keys.json",
    )
    payload = build_receipt(account_id="acct-123", message="hello", turn=_turn())
    sealed = seal_receipt(payload, settings)
    assert sealed["integrity"]["status"] == "signed"
    assert {sig["alg"] for sig in sealed["integrity"]["signatures"]} == {
        "Ed25519",
        "ML-DSA-65",
    }
    result = verify_receipt_with_settings(sealed, settings)
    assert result["ok"] is True, result

    tampered = json.loads(json.dumps(sealed))
    tampered["status"] = "ESCALATED"
    bad = verify_receipt_with_settings(tampered, settings)
    assert bad["ok"] is False
    assert any("merkle root mismatch" in reason for reason in bad["reasons"])

    # Independent backend check: verify the OpenSSL-produced ML-DSA-65
    # signature with PQClean via pqcrypto, when the optional extra is installed.
    ml_dsa_65 = pytest.importorskip("pqcrypto.sign.ml_dsa_65")
    from struk.signing import receipt_merkle_root

    manifest = json.loads((tmp_path / "keys.json").read_text(encoding="utf-8"))
    ml_sig = next(s for s in sealed["integrity"]["signatures"] if s["alg"] == "ML-DSA-65")
    ml_key = manifest["keys"][ml_sig["key_id"]]
    pem_body = "".join(
        line for line in ml_key["public_key"].splitlines() if not line.startswith("-----")
    )
    raw_public = base64.b64decode(pem_body)[-ml_dsa_65.PUBLIC_KEY_SIZE :]
    root, _ = receipt_merkle_root(sealed)
    signature = base64.b64decode(ml_sig["sig"])
    ml_dsa_65.verify(raw_public, bytes.fromhex(root), signature)
    tampered_root, _ = receipt_merkle_root(tampered)
    with pytest.raises(Exception):
        ml_dsa_65.verify(raw_public, bytes.fromhex(tampered_root), signature)

    # Manifest is public-only: no private key material.
    manifest_text = (tmp_path / "keys.json").read_text(encoding="utf-8")
    assert "BEGIN PRIVATE KEY" not in manifest_text
    assert "BEGIN PUBLIC KEY" in manifest_text
    assert os.path.exists(tmp_path / "keys" / "ed25519-2026-12.pem")

    # Offline CLI works against the same receipt + manifest.
    from struk.verify import main as verify_main

    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(sealed), encoding="utf-8")
    assert verify_main([str(receipt_path), "--manifest", str(tmp_path / "keys.json")]) == 0
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
    assert verify_main([str(tampered_path), "--manifest", str(tmp_path / "keys.json")]) == 1
