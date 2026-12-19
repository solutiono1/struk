"""Offline receipt verification CLI.

Usage:
  python -m struk.verify receipt.json --manifest keys.json

Exit codes: 0 valid, 1 invalid, 2 usage/manifest error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from struk.signing import _read_manifest, verify_receipt


def verify_file(receipt_path: Path, manifest_path: Path) -> dict[str, Any]:
    manifest = _read_manifest(manifest_path)
    if manifest is None:
        return {"ok": False, "reasons": [f"manifest not found: {manifest_path}"]}
    try:
        payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "reasons": [f"could not read receipt: {exc}"]}
    return verify_receipt(payload, manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a Struk receipt offline")
    parser.add_argument("receipt", help="path to receipt JSON")
    parser.add_argument("--manifest", default="keys.json", help="path to public key manifest")
    args = parser.parse_args(argv)
    result = verify_file(Path(args.receipt), Path(args.manifest))
    print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("ok"):
        return 0
    if any("manifest not found" in str(reason) or "could not read receipt" in str(reason) for reason in result.get("reasons", [])):
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
