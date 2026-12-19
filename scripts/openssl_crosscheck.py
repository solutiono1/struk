#!/usr/bin/env python3
"""Cross-check receipt signatures with stock OpenSSL CLI commands.

This does not use struk.verify or struk.signing.verify_receipt. It recomputes
the Merkle root from the receipt body (using the repo's JCS + Merkle helper)
and then verifies the raw signature bytes directly with `openssl pkeyutl`:

- Ed25519: manifest stores a raw base64 public key; wrap it in an SPKI PEM.
- ML-DSA-65: manifest stores a PEM public key.

Usage:
  .venv/bin/python scripts/openssl_crosscheck.py \
      docs/evidence/day2/receipt_retail_order.json --manifest keys.json
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from struk.signing import receipt_merkle_root  # noqa: E402

ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def der_to_pem(der: bytes, label: str) -> str:
    body = base64.b64encode(der).decode("ascii")
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n"


def run_openssl(args: list[str], *, label: str) -> bool:
    proc = subprocess.run(["openssl", *args], capture_output=True, text=True)
    ok = proc.returncode == 0
    output = (proc.stdout + proc.stderr).strip().replace("\n", " | ")
    print(f"{label}: {'VERIFIED' if ok else 'FAILED'} (openssl exit {proc.returncode}) {output}")
    return ok


def check(receipt: dict, manifest: dict, label: str) -> bool:
    computed_root, leaf_count = receipt_merkle_root(receipt)
    integrity = receipt.get("integrity") or {}
    declared_root = integrity.get("merkle_root_sha256")
    root_match = declared_root == computed_root
    print(f"[{label}] computed root {computed_root} ({leaf_count} leaves)")
    print(f"[{label}] declared root {declared_root} match={root_match}")
    root_bytes = bytes.fromhex(computed_root)
    declared_bytes = bytes.fromhex(declared_root) if declared_root else b""
    sigs = {s.get("alg"): s for s in integrity.get("signatures", [])}
    keys = manifest["keys"]
    all_ok = root_match
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        (tmpdir / "root.bin").write_bytes(root_bytes)
        (tmpdir / "declared.bin").write_bytes(declared_bytes)

        ed_sig = sigs["Ed25519"]
        ed_key = keys[ed_sig["key_id"]]
        ed_raw_pub = base64.b64decode(ed_key["public_key"])
        ed_pem = der_to_pem(ED25519_SPKI_PREFIX + ed_raw_pub, "PUBLIC KEY")
        (tmpdir / "ed_pub.pem").write_text(ed_pem, encoding="utf-8")
        (tmpdir / "ed.sig").write_bytes(base64.b64decode(ed_sig["sig"]))
        # Verify against the root recomputed from the receipt body.
        ed_ok = run_openssl(
            [
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(tmpdir / "ed_pub.pem"),
                "-rawin",
                "-in",
                str(tmpdir / "root.bin"),
                "-sigfile",
                str(tmpdir / "ed.sig"),
            ],
            label=f"[{label}] Ed25519 (recomputed root)",
        )
        all_ok = all_ok and ed_ok

        ml_sig = sigs["ML-DSA-65"]
        ml_key = keys[ml_sig["key_id"]]
        (tmpdir / "ml_pub.pem").write_text(ml_key["public_key"], encoding="utf-8")
        (tmpdir / "ml.sig").write_bytes(base64.b64decode(ml_sig["sig"]))
        ml_ok = run_openssl(
            [
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(tmpdir / "ml_pub.pem"),
                "-rawin",
                "-in",
                str(tmpdir / "root.bin"),
                "-sigfile",
                str(tmpdir / "ml.sig"),
            ],
            label=f"[{label}] ML-DSA-65 (recomputed root)",
        )
        all_ok = all_ok and ml_ok
    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "receipt", nargs="?", default="docs/evidence/day2/receipt_retail_order.json"
    )
    parser.add_argument("--manifest", default="keys.json")
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    original = json.loads(Path(args.receipt).read_text(encoding="utf-8"))

    ok_original = check(original, manifest, "original")

    tampered = copy.deepcopy(original)
    tampered["status"] = "ESCALATED"
    ok_tampered = check(tampered, manifest, "tampered-status")

    print(
        json.dumps(
            {
                "original_verified": ok_original,
                "tampered_rejected": not ok_tampered,
                "ok": ok_original and not ok_tampered,
            },
            indent=2,
        )
    )
    return 0 if (ok_original and not ok_tampered) else 1


if __name__ == "__main__":
    raise SystemExit(main())
