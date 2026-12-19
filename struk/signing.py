"""Hybrid receipt sealing: Ed25519 + ML-DSA-65 over a SHA-256 Merkle root.

Ed25519 is handled by ``cryptography``. ML-DSA-65 uses the OpenSSL 3.5 CLI
because the installed ``cryptography`` has no ML-DSA implementation. Both
signatures cover the 32-byte Merkle root; the root covers every receipt section
except ``integrity``. Private keys stay under the local data directory and are
never committed. The public manifest is committed as ``keys.json``.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from struk.jcs import canonicalize
from struk.settings import Settings

MANIFEST_VERSION = 1
ED_KEY_ID = "ed25519-2026-12"
ML_KEY_ID = "ml-dsa-65-2026-12"
ED_PRIVATE_FILE = "ed25519-2026-12.pem"
ML_PRIVATE_FILE = "ml-dsa-65-2026-12.pem"
ML_PUBLIC_FILE = "ml-dsa-65-2026-12.pub.pem"


class SigningError(RuntimeError):
    pass


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _run_openssl(args: list[str], *, input_bytes: bytes | None = None) -> bytes:
    try:
        completed = subprocess.run(
            ["openssl", *args],
            input=input_bytes,
            capture_output=True,
            check=False,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise SigningError("openssl CLI is not installed") from exc
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise SigningError(f"openssl {' '.join(args[:2])} failed: {detail}")
    return completed.stdout


def _merkle_root(leaves: list[bytes]) -> str:
    if not leaves:
        return hashlib.sha256(b"{}").hexdigest()
    level = list(leaves)
    while len(level) > 1:
        next_level: list[bytes] = []
        for index in range(0, len(level), 2):
            left = level[index]
            right = level[index + 1] if index + 1 < len(level) else left
            next_level.append(hashlib.sha256(left + right).digest())
        level = next_level
    return level[0].hex()


def receipt_merkle_root(payload: dict[str, Any]) -> tuple[str, int]:
    body = {key: value for key, value in payload.items() if key != "integrity"}
    leaves = [
        hashlib.sha256(canonicalize({key: value})).digest()
        for key, value in sorted(body.items())
    ]
    return _merkle_root(leaves), len(leaves)


def _key_id(settings: Settings) -> tuple[str, str]:
    return ED_KEY_ID, ML_KEY_ID


def _read_manifest(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def generate_manifest(settings: Settings) -> dict[str, Any]:
    """Create a fresh Ed25519 + ML-DSA-65 key pair and public manifest."""

    keys_dir = settings.receipt_keys_dir
    keys_dir.mkdir(parents=True, exist_ok=True)
    try:
        keys_dir.chmod(0o700)
    except OSError:
        pass
    ed_key_id, ml_key_id = _key_id(settings)
    created_at = datetime.now(UTC).isoformat()

    ed_private = Ed25519PrivateKey.generate()
    ed_private_path = keys_dir / ED_PRIVATE_FILE
    ed_private_bytes = ed_private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    ed_private_path.write_bytes(ed_private_bytes)
    try:
        ed_private_path.chmod(0o600)
    except OSError:
        pass
    ed_public_raw = ed_private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )

    ml_private_path = keys_dir / ML_PRIVATE_FILE
    ml_public_path = keys_dir / ML_PUBLIC_FILE
    _run_openssl(
        ["genpkey", "-algorithm", "ML-DSA-65", "-out", str(ml_private_path)]
    )
    _run_openssl(
        [
            "pkey",
            "-in",
            str(ml_private_path),
            "-pubout",
            "-out",
            str(ml_public_path),
        ]
    )
    try:
        ml_private_path.chmod(0o600)
    except OSError:
        pass
    ml_public_pem = ml_public_path.read_text(encoding="utf-8")

    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "generated_at": created_at,
        "keys": {
            ed_key_id: {
                "alg": "Ed25519",
                "status": "active",
                "created_at": created_at,
                "public_key_format": "raw-base64",
                "public_key": _b64(ed_public_raw),
            },
            ml_key_id: {
                "alg": "ML-DSA-65",
                "status": "active",
                "created_at": created_at,
                "public_key_format": "pem",
                "public_key": ml_public_pem,
            },
        },
    }
    settings.receipt_manifest.parent.mkdir(parents=True, exist_ok=True)
    settings.receipt_manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def ensure_manifest(settings: Settings, *, create: bool = False) -> dict[str, Any]:
    manifest = _read_manifest(settings.receipt_manifest)
    if manifest is not None:
        return manifest
    if not create:
        raise SigningError(
            f"key manifest not found at {settings.receipt_manifest}; run `python -m struk.signing --init`"
        )
    return generate_manifest(settings)


def _active_key(manifest: dict[str, Any], alg: str) -> tuple[str, dict[str, Any]]:
    for key_id, key in (manifest.get("keys") or {}).items():
        if isinstance(key, dict) and key.get("alg") == alg and key.get("status") == "active":
            return str(key_id), key
    raise SigningError(f"no active {alg} key in manifest")


def _private_key_path(settings: Settings, key_id: str) -> Path:
    if key_id == ED_KEY_ID:
        return settings.receipt_keys_dir / ED_PRIVATE_FILE
    if key_id == ML_KEY_ID:
        return settings.receipt_keys_dir / ML_PRIVATE_FILE
    raise SigningError(f"no private key path for key id {key_id!r}")


def sign_receipt(payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    manifest = ensure_manifest(settings, create=True)
    root_hex, leaf_count = receipt_merkle_root(payload)
    root_bytes = bytes.fromhex(root_hex)

    ed_key_id, _ = _active_key(manifest, "Ed25519")
    ed_private_path = _private_key_path(settings, ed_key_id)
    if not ed_private_path.exists():
        raise SigningError(f"missing Ed25519 private key at {ed_private_path}")
    ed_private = serialization.load_pem_private_key(
        ed_private_path.read_bytes(), password=None
    )
    if not isinstance(ed_private, Ed25519PrivateKey):
        raise SigningError("Ed25519 key file does not contain an Ed25519 private key")
    ed_signature = ed_private.sign(root_bytes)

    ml_key_id, _ = _active_key(manifest, "ML-DSA-65")
    ml_private_path = _private_key_path(settings, ml_key_id)
    if not ml_private_path.exists():
        raise SigningError(f"missing ML-DSA-65 private key at {ml_private_path}")
    with tempfile.TemporaryDirectory() as temp_dir:
        message_path = Path(temp_dir) / "root.bin"
        signature_path = Path(temp_dir) / "root.sig"
        message_path.write_bytes(root_bytes)
        _run_openssl(
            [
                "pkeyutl",
                "-sign",
                "-inkey",
                str(ml_private_path),
                "-rawin",
                "-in",
                str(message_path),
                "-out",
                str(signature_path),
            ]
        )
        ml_signature = signature_path.read_bytes()

    sealed = dict(payload)
    sealed["integrity"] = {
        "status": "signed",
        "canonicalization": "RFC8785-JCS",
        "hash": "SHA-256",
        "merkle_root_sha256": root_hex,
        "merkle_leaf_count": leaf_count,
        "signatures": [
            {
                "alg": "Ed25519",
                "key_id": ed_key_id,
                "sig": _b64(ed_signature),
            },
            {
                "alg": "ML-DSA-65",
                "key_id": ml_key_id,
                "sig": _b64(ml_signature),
            },
        ],
        "manifest_version": manifest.get("manifest_version", MANIFEST_VERSION),
    }
    return sealed


def seal_receipt(payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """Sign a receipt; if a backend is unavailable, record that honestly."""

    try:
        return sign_receipt(payload, settings)
    except Exception as exc:  # noqa: BLE001 - never pretend a receipt is signed
        failed = dict(payload)
        failed["integrity"] = {
            "status": "unsigned",
            "canonicalization": "RFC8785-JCS",
            "hash": "SHA-256",
            "merkle_root_sha256": None,
            "signatures": [],
            "manifest_version": None,
            "note": f"signing failed: {type(exc).__name__}: {exc}"[:300],
        }
        return failed


def _verify_ed25519(key: dict[str, Any], root_bytes: bytes, signature: bytes) -> None:
    public_key = Ed25519PublicKey.from_public_bytes(
        base64.b64decode(str(key.get("public_key") or ""))
    )
    public_key.verify(signature, root_bytes)


def _verify_mldsa(key: dict[str, Any], root_bytes: bytes, signature: bytes) -> None:
    public_pem = str(key.get("public_key") or "")
    if "BEGIN PUBLIC KEY" not in public_pem:
        raise SigningError("ML-DSA-65 public key is not a PEM public key")
    with tempfile.TemporaryDirectory() as temp_dir:
        pub_path = Path(temp_dir) / "public.pem"
        message_path = Path(temp_dir) / "root.bin"
        signature_path = Path(temp_dir) / "root.sig"
        pub_path.write_text(public_pem, encoding="utf-8")
        message_path.write_bytes(root_bytes)
        signature_path.write_bytes(signature)
        _run_openssl(
            [
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(pub_path),
                "-rawin",
                "-in",
                str(message_path),
                "-sigfile",
                str(signature_path),
            ]
        )


def verify_receipt(payload: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    signature_results: list[dict[str, Any]] = []
    if not isinstance(payload, dict):
        return {"ok": False, "reasons": ["receipt is not a JSON object"], "signatures": []}
    integrity = payload.get("integrity")
    if not isinstance(integrity, dict):
        return {"ok": False, "reasons": ["missing integrity block"], "signatures": []}
    if integrity.get("status") != "signed":
        reasons.append(f"receipt is not signed (status={integrity.get('status')!r})")
    if integrity.get("canonicalization") != "RFC8785-JCS":
        reasons.append("unexpected canonicalization declaration")
    try:
        computed_root, leaf_count = receipt_merkle_root(payload)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "reasons": [f"canonicalization failed: {exc}"],
            "signatures": [],
        }
    declared_root = str(integrity.get("merkle_root_sha256") or "")
    root_matches = computed_root == declared_root
    if not root_matches:
        reasons.append("merkle root mismatch: receipt content was altered")
    if int(integrity.get("merkle_leaf_count") or 0) != leaf_count:
        reasons.append("merkle leaf count mismatch")
    root_bytes = bytes.fromhex(computed_root)
    keys = manifest.get("keys") if isinstance(manifest, dict) else {}
    if not isinstance(keys, dict):
        keys = {}
    signatures = integrity.get("signatures")
    if not isinstance(signatures, list):
        signatures = []
    seen_algs: set[str] = set()
    for entry in signatures:
        if not isinstance(entry, dict):
            continue
        alg = str(entry.get("alg") or "")
        key_id = str(entry.get("key_id") or "")
        seen_algs.add(alg)
        result: dict[str, Any] = {"alg": alg, "key_id": key_id, "ok": False, "detail": ""}
        key = keys.get(key_id)
        if not isinstance(key, dict):
            result["detail"] = "key id not found in manifest"
            reasons.append(f"{alg} key {key_id!r} not found in manifest")
            signature_results.append(result)
            continue
        if str(key.get("alg") or "") != alg:
            result["detail"] = "manifest algorithm does not match signature"
            reasons.append(f"{alg} key {key_id!r} has wrong algorithm in manifest")
            signature_results.append(result)
            continue
        try:
            sig_bytes = base64.b64decode(str(entry.get("sig") or ""), validate=True)
            if alg == "Ed25519":
                _verify_ed25519(key, root_bytes, sig_bytes)
            elif alg == "ML-DSA-65":
                _verify_mldsa(key, root_bytes, sig_bytes)
            else:
                raise SigningError(f"unsupported signature algorithm {alg!r}")
            result["ok"] = True
            result["detail"] = "verified"
        except Exception as exc:  # noqa: BLE001
            result["detail"] = f"{type(exc).__name__}: {exc}"[:240]
            reasons.append(f"{alg} signature verification failed")
        signature_results.append(result)
    for required in ("Ed25519", "ML-DSA-65"):
        if required not in seen_algs:
            reasons.append(f"missing required {required} signature")
    ok = not reasons and all(item["ok"] for item in signature_results) and root_matches
    return {
        "ok": ok,
        "reasons": reasons,
        "merkle_root_sha256": declared_root,
        "computed_merkle_root_sha256": computed_root,
        "merkle_leaf_count": leaf_count,
        "signatures": signature_results,
        "manifest_version": manifest.get("manifest_version") if isinstance(manifest, dict) else None,
    }


def verify_receipt_with_settings(payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    manifest = ensure_manifest(settings, create=False)
    return verify_receipt(payload, manifest)


def _cli() -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Init receipt keys or verify a receipt")
    parser.add_argument("--init", action="store_true", help="generate keys.json and local private keys")
    parser.add_argument("--verify", metavar="RECEIPT_JSON", help="verify a receipt file")
    parser.add_argument("--manifest", default=None)
    args = parser.parse_args()
    settings = Settings_from_env()
    if args.init:
        manifest = generate_manifest(settings)
        print(json.dumps({"ok": True, "manifest": str(settings.receipt_manifest), "keys": list(manifest["keys"])}))
        return 0
    if args.verify:
        path = Path(args.manifest) if args.manifest else settings.receipt_manifest
        manifest = _read_manifest(path)
        if manifest is None:
            print(json.dumps({"ok": False, "reasons": [f"manifest not found: {path}"]}))
            return 2
        payload = json.loads(Path(args.verify).read_text(encoding="utf-8"))
        result = verify_receipt(payload, manifest)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["ok"] else 1
    parser.print_help()
    return 2


def Settings_from_env() -> Settings:
    from struk.settings import get_settings

    return get_settings()


if __name__ == "__main__":
    raise SystemExit(_cli())
