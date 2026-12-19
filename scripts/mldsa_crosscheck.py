#!/usr/bin/env python3
"""Verify the receipt's ML-DSA-65 signature with an independent implementation.

Struk signs ML-DSA-65 with the OpenSSL 3.5 CLI. This script verifies the raw
signature with `pqcrypto` (PQClean/liboqs bindings) instead of OpenSSL, so a
signature produced by one backend is checked by another.

Usage:
  .venv/bin/python scripts/mldsa_crosscheck.py \
      docs/evidence/day2/receipt_retail_order.json --manifest keys.json
"""

from __future__ import annotations

import base64
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from struk.signing import receipt_merkle_root  # noqa: E402


def raw_ml_dsa_public_key(pem: str, key_size: int) -> bytes:
    body = "".join(line for line in pem.splitlines() if not line.startswith("-----"))
    der = base64.b64decode(body)
    # SPKI DER ends with the raw public key bytes for ML-DSA.
    return der[-key_size:]


def check(receipt: dict, manifest: dict, label: str, ml_dsa_65) -> bool:
    root_hex, _ = receipt_merkle_root(receipt)
    sig = next(
        s for s in receipt["integrity"]["signatures"] if s["alg"] == "ML-DSA-65"
    )
    key = manifest["keys"][sig["key_id"]]
    public_key = raw_ml_dsa_public_key(key["public_key"], ml_dsa_65.PUBLIC_KEY_SIZE)
    signature = base64.b64decode(sig["sig"])
    try:
        ml_dsa_65.verify(public_key, bytes.fromhex(root_hex), signature)
        print(f"[{label}] PQClean ML-DSA-65: VERIFIED")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[{label}] PQClean ML-DSA-65: FAILED ({type(exc).__name__}: {exc})")
        return False


def main() -> int:
    try:
        from pqcrypto.sign import ml_dsa_65
    except ImportError:
        print("pqcrypto is not installed; run: uv pip install pqcrypto")
        return 2

    manifest_path = Path("keys.json")
    receipt_path = Path("docs/evidence/day2/receipt_retail_order.json")
    args = sys.argv[1:]
    if args:
        receipt_path = Path(args[0])
    if "--manifest" in args:
        manifest_path = Path(args[args.index("--manifest") + 1])

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    original = json.loads(receipt_path.read_text(encoding="utf-8"))
    tampered = copy.deepcopy(original)
    tampered["status"] = "ESCALATED"

    ok_original = check(original, manifest, "original", ml_dsa_65)
    ok_tampered = check(tampered, manifest, "tampered-status", ml_dsa_65)
    result = {
        "original_verified": ok_original,
        "tampered_rejected": not ok_tampered,
        "ok": ok_original and not ok_tampered,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
